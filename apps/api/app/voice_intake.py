import hashlib
from pathlib import Path
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from .db import get_db, set_request_context
from .main import current_claims
from .object_storage import delete_object, load_object, store_object
from .malware import MalwareDetected, MalwareScannerUnavailable, scan_upload
from .speech_to_text import SpeechToTextUnavailable, speech_to_text_configured, transcribe_audio
from .retention_policy import retention_deadline
from .operations import TicketCreate, create_ticket

router = APIRouter(prefix="/api/v1", tags=["voice-intake"])
MAX_AUDIO_BYTES = 25 * 1024 * 1024
ALLOWED_AUDIO_TYPES = {
    "audio/webm", "audio/wav", "audio/x-wav", "audio/mpeg",
    "audio/mp4", "audio/ogg", "audio/aac", "audio/flac",
}


class TranscriptInput(BaseModel):
    transcript: str = Field(min_length=8, max_length=12000)


class VoiceTicketInput(BaseModel):
    title: str = Field(min_length=4, max_length=160)
    category: str = Field(min_length=2, max_length=60)
    priority: str = "P2"
    location_scope: str = "flat"
    location_label: str | None = Field(default=None, max_length=160)


def safe_audio_name(name: str) -> str:
    value = Path(name or "voice-complaint").name
    cleaned = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in value)
    return cleaned.strip("._")[:180] or "voice-complaint"


def matches_audio_signature(content_type: str, data: bytes) -> bool:
    """Check common container/frame signatures instead of trusting browser MIME."""
    if content_type in {"audio/wav", "audio/x-wav"}:
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    if content_type == "audio/webm":
        return data.startswith(b"\x1a\x45\xdf\xa3")
    if content_type == "audio/ogg":
        return data.startswith(b"OggS")
    if content_type == "audio/flac":
        return data.startswith(b"fLaC")
    if content_type == "audio/mp4":
        return len(data) >= 12 and data[4:8] == b"ftyp"
    if content_type == "audio/mpeg":
        return data.startswith(b"ID3") or (len(data) >= 2 and data[0] == 0xff and data[1] & 0xe0 == 0xe0)
    if content_type == "audio/aac":
        return len(data) >= 2 and data[0] == 0xff and data[1] & 0xf6 == 0xf0
    return False


@router.post("/voice-intakes", status_code=201)
async def create_voice_intake(file: UploadFile = File(...),
                              consent_to_transcribe: bool = Form(default=False),
                              claims: dict = Depends(current_claims),
                              db: Session = Depends(get_db)):
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                        role=claims["role"], flat_id=claims.get("flat_id"))
    content_type = (file.content_type or "").split(";")[0].lower()
    if content_type not in ALLOWED_AUDIO_TYPES:
        raise HTTPException(status_code=415, detail="Upload a supported audio recording")
    data = await file.read(MAX_AUDIO_BYTES + 1)
    if not data:
        raise HTTPException(status_code=422, detail="The audio recording is empty")
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio recording exceeds 25 MB")
    if not matches_audio_signature(content_type, data):
        raise HTTPException(status_code=415, detail="The file contents do not match a supported audio format")
    try:
        scan_upload(data)
    except MalwareDetected as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except MalwareScannerUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    key = uuid4().hex
    store_object("voice", key, data, content_type)
    try:
        row = db.execute(text("""
          insert into voice_intakes(society_id,submitted_by,storage_key,original_filename,
                                    content_type,byte_size,sha256_hex,transcription_consent_at,retention_until)
          values(:sid,:uid,:key,:filename,:type,:size,:digest,
                 case when :consent then now() else null::timestamptz end,:retention_until)
          returning id::text,original_filename,content_type,byte_size,transcription_status,
                    transcription_consent_at,retention_until,created_at
        """), {"sid":claims["society_id"],"uid":claims["sub"],"key":key,
               "filename":safe_audio_name(file.filename or "voice-complaint"),
               "type":content_type,"size":len(data),
               "digest":hashlib.sha256(data).hexdigest(),
               "consent":consent_to_transcribe,
               "retention_until":retention_deadline("BEAMLINE_VOICE_RETENTION_DAYS")}).mappings().one()
        db.commit()
    except Exception:
        db.rollback()
        delete_object("voice", key)
        raise
    response_row = dict(row)
    transcription_note = "Automatic transcription was not requested. Enter or review the transcript manually."
    if consent_to_transcribe and not speech_to_text_configured():
        transcription_note = "Automatic transcription is not configured. Enter or review the transcript manually."
    if consent_to_transcribe and speech_to_text_configured():
        try:
            # The insert commit ends the previous transaction, so restore tenant context
            # before the owner-only transcript update.
            set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                                role=claims["role"], flat_id=claims.get("flat_id"))
            transcript = await transcribe_audio(data, response_row["original_filename"], content_type)
            if transcript:
                updated = db.execute(text("""
                  update voice_intakes set transcript=:transcript,
                    transcription_status='transcribed',updated_at=now()
                  where id=cast(:id as uuid) and submitted_by=cast(:uid as uuid)
                  returning transcript,transcription_status
                """), {"transcript":transcript,"id":response_row["id"],"uid":claims["sub"]}).mappings().first()
                db.commit()
                if updated:
                    response_row.update(dict(updated))
                    transcription_note = "Automatic transcript generated. Review and correct it before creating the ticket."
        except SpeechToTextUnavailable:
            db.rollback()
            set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                                role=claims["role"], flat_id=claims.get("flat_id"))
            db.execute(text("""
              update voice_intakes set transcription_status='failed',updated_at=now()
              where id=cast(:id as uuid) and submitted_by=cast(:uid as uuid)
            """), {"id":response_row["id"],"uid":claims["sub"]})
            db.commit()
            response_row["transcription_status"] = "failed"
            transcription_note = "Automatic transcription could not process this recording. Enter or correct the transcript manually."
    return {"data":response_row, "meta":{"transcription":transcription_note}}


@router.get("/voice-intakes")
def list_voice_intakes(claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                        role=claims["role"], flat_id=claims.get("flat_id"))
    rows = db.execute(text("""
      select id::text,original_filename,content_type,byte_size,transcript,
             transcription_status,ticket_id::text,created_at,updated_at
      from voice_intakes order by created_at desc limit 100
    """)).mappings().all()
    return {"data":[dict(row) for row in rows]}


@router.put("/voice-intakes/{intake_id}/transcript")
def save_voice_transcript(intake_id: UUID, payload: TranscriptInput,
                          claims: dict = Depends(current_claims),
                          db: Session = Depends(get_db)):
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                        role=claims["role"], flat_id=claims.get("flat_id"))
    row = db.execute(text("""
      update voice_intakes set transcript=:transcript,transcription_status='transcribed',updated_at=now()
      where id=:id and submitted_by=:uid and ticket_id is null
      returning id::text,transcript,transcription_status,updated_at
    """), {"transcript":payload.transcript.strip(),"id":intake_id,"uid":claims["sub"]}).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Editable voice intake not found")
    db.commit()
    return {"data":dict(row)}


@router.post("/voice-intakes/{intake_id}/ticket", status_code=201)
def convert_voice_intake_to_ticket(intake_id: UUID, payload: VoiceTicketInput,
                                   claims: dict = Depends(current_claims),
                                   db: Session = Depends(get_db)):
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                        role=claims["role"], flat_id=claims.get("flat_id"))
    # Atomically claim the intake. A stale claim can be recovered after a process crash.
    intake = db.execute(text("""
      update voice_intakes
      set conversion_started_at=now(),updated_at=now()
      where id=:id and submitted_by=:uid and ticket_id is null
        and transcript is not null
        and (conversion_started_at is null or conversion_started_at < now()-interval '10 minutes')
      returning id::text,transcript
    """), {"id": intake_id, "uid": claims["sub"]}).mappings().first()
    if not intake:
        existing = db.execute(text("""
          select ticket_id::text,transcript from voice_intakes
          where id=:id and submitted_by=:uid
        """), {"id": intake_id, "uid": claims["sub"]}).mappings().first()
        if not existing:
            db.rollback()
            raise HTTPException(status_code=404, detail="Voice intake not found")
        db.rollback()
        if existing["ticket_id"]:
            # Replaying an already-linked intake must return the same ticket, not a
            # conflict or a second ticket. Require the committed idempotency response;
            # older legacy rows without one remain a conflict rather than duplicating.
            set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                                role=claims["role"], flat_id=claims.get("flat_id"))
            cached = db.execute(text("""
              select 1 from idempotency_keys
              where society_id=cast(:sid as uuid) and actor_user_id=cast(:uid as uuid)
                and idempotency_key=:key and response_body is not null
            """), {"sid":claims["society_id"],"uid":claims["sub"],
                   "key":f"voice-intake-{intake_id}"}).first()
            db.rollback()
            if not cached or not existing["transcript"]:
                raise HTTPException(status_code=409, detail="This voice intake was linked before retry replay was available")
            set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                                role=claims["role"], flat_id=claims.get("flat_id"))
            replay_payload = TicketCreate(
                title=payload.title,
                description="Voice complaint transcript:\n\n" + existing["transcript"],
                category=payload.category,
                priority=payload.priority,
                location_scope=payload.location_scope,
                location_label=payload.location_label,
                source_channel="voice",
            )
            replay = create_ticket(replay_payload, claims, db, f"voice-intake-{intake_id}")
            return {"data":{"voice_intake_id":str(intake_id),"ticket":replay["data"]},
                    "meta":{"replayed":True}}
        if not existing["transcript"]:
            raise HTTPException(status_code=422, detail="Add or review the transcript before creating a ticket")
        raise HTTPException(status_code=409, detail="This voice intake is already being converted; retry shortly")
    db.commit()

    description = "Voice complaint transcript:\n\n" + intake["transcript"]
    ticket_payload = TicketCreate(title=payload.title, description=description,
        category=payload.category, priority=payload.priority,
        location_scope=payload.location_scope, location_label=payload.location_label,
        source_channel="voice")
    try:
        result = create_ticket(ticket_payload, claims, db, f"voice-intake-{intake_id}")
    except Exception:
        # Release the claim when ticket creation failed, allowing a safe retry.
        db.rollback()
        set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                            role=claims["role"], flat_id=claims.get("flat_id"))
        db.execute(text("""
          update voice_intakes set conversion_started_at=null,updated_at=now()
          where id=:id and submitted_by=:uid and ticket_id is null
        """), {"id": intake_id, "uid": claims["sub"]})
        db.commit()
        raise

    ticket_id = result["data"]["id"]
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                        role=claims["role"], flat_id=claims.get("flat_id"))
    db.execute(text("""
      update voice_intakes set ticket_id=cast(:ticket as uuid),
        conversion_started_at=null,updated_at=now()
      where id=:id and submitted_by=:uid and ticket_id is null
    """), {"ticket": ticket_id, "id": intake_id, "uid": claims["sub"]})
    db.commit()
    return {"data": {"voice_intake_id": str(intake_id), "ticket": result["data"]}}


@router.get("/voice-intakes/{intake_id}/download")
def download_voice_intake(intake_id: UUID, claims: dict = Depends(current_claims),
                          db: Session = Depends(get_db)):
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                        role=claims["role"], flat_id=claims.get("flat_id"))
    row = db.execute(text("""
      select storage_key,original_filename,content_type,content_deleted_at
      from voice_intakes where id=:id
    """), {"id": intake_id}).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Voice intake not found")
    if row["content_deleted_at"] is not None:
        raise HTTPException(status_code=410, detail="Voice recording has expired under the society retention policy")
    data = load_object("voice", row["storage_key"])
    if data is None:
        raise HTTPException(status_code=404, detail="Voice recording content is unavailable")
    return Response(content=data, media_type=row["content_type"], headers={
        "Content-Disposition": "inline; filename*=UTF-8" + "\x27\x27" + quote(row["original_filename"]),
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    })
