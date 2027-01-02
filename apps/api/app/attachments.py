import hashlib
import os
import re
from pathlib import Path
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from .db import get_db, set_request_context
from .main import current_claims
from .object_storage import delete_object, load_object, store_object
from .malware import MalwareDetected, MalwareScannerUnavailable, scan_upload
from .retention_policy import retention_deadline

router = APIRouter(prefix="/api/v1", tags=["ticket-attachments"])
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
ALLOWED_CONTENT_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
    "text/plain": ".txt",
}
STORAGE_ROOT = Path(os.getenv("BEAMLINE_ATTACHMENT_DIR", "/data/beamline/attachments")).resolve()


def safe_filename(value: str) -> str:
    name = Path(value or "attachment").name
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name).strip("._")
    return (name or "attachment")[:180]


def attachment_path(storage_key: str) -> Path:
    # Keys are generated UUIDs, never client-supplied filesystem paths.
    if not re.fullmatch(r"[0-9a-f]{32}", storage_key):
        raise HTTPException(status_code=404, detail="Attachment not found")
    return (STORAGE_ROOT / storage_key).resolve()


def matches_file_signature(content_type: str, data: bytes) -> bool:
    """Reject MIME spoofing before persisting user-supplied evidence."""
    if content_type == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if content_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if content_type == "application/pdf":
        return data.startswith(b"%PDF-")
    if content_type == "text/plain":
        try:
            data.decode("utf-8")
            return b"\x00" not in data
        except UnicodeDecodeError:
            return False
    return False

@router.post("/tickets/{ticket_id}/attachments", status_code=201)
async def upload_ticket_attachment(
    ticket_id: UUID,
    file: UploadFile = File(...),
    claims: dict = Depends(current_claims),
    db: Session = Depends(get_db),
):
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                        role=claims["role"], flat_id=claims.get("flat_id"))
    ticket = db.execute(text("select id from tickets where id=:ticket_id"),
                        {"ticket_id": ticket_id}).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    content_type = (file.content_type or "").split(";")[0].lower()
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=415, detail="Only JPEG, PNG, WebP, PDF and plain-text evidence is allowed")
    data = await file.read(MAX_ATTACHMENT_BYTES + 1)
    if not data:
        raise HTTPException(status_code=422, detail="The attachment is empty")
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(status_code=413, detail="Attachment exceeds the 10 MB limit")
    if not matches_file_signature(content_type, data):
        raise HTTPException(status_code=415, detail="The file contents do not match the declared evidence type")
    try:
        scan_upload(data)
    except MalwareDetected as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except MalwareScannerUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    storage_key = uuid4().hex
    store_object("tickets", storage_key, data, content_type)
    filename = safe_filename(file.filename or "attachment")
    digest = hashlib.sha256(data).hexdigest()
    try:
        row = db.execute(text("""
          insert into ticket_attachments
            (society_id,ticket_id,uploaded_by,original_filename,content_type,byte_size,sha256_hex,storage_key,retention_until)
          values (:sid,:ticket_id,:uid,:filename,:content_type,:byte_size,:digest,:storage_key,:retention_until)
          returning id::text,original_filename,content_type,byte_size,sha256_hex,retention_until,created_at
        """), {"sid": claims["society_id"], "ticket_id": ticket_id, "uid": claims["sub"],
               "filename": filename, "content_type": content_type, "byte_size": len(data),
               "digest": digest, "storage_key": storage_key,
               "retention_until": retention_deadline("BEAMLINE_ATTACHMENT_RETENTION_DAYS")}).mappings().one()
        db.commit()
    except Exception:
        db.rollback()
        delete_object("tickets", storage_key)
        raise
    return {"data": dict(row)}


@router.get("/tickets/{ticket_id}/attachments")
def list_ticket_attachments(ticket_id: UUID, claims: dict = Depends(current_claims),
                            db: Session = Depends(get_db)):
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                        role=claims["role"], flat_id=claims.get("flat_id"))
    rows = db.execute(text("""
      select a.id::text,a.original_filename,a.content_type,a.byte_size,a.sha256_hex,a.retention_until,a.content_deleted_at,a.created_at,
             coalesce(u.display_name,'Society member') uploaded_by_name
      from ticket_attachments a left join users u on u.id=a.uploaded_by
      where a.ticket_id=:ticket_id order by a.created_at
    """), {"ticket_id": ticket_id}).mappings().all()
    return {"data": [dict(row) for row in rows]}


@router.get("/tickets/{ticket_id}/attachments/{attachment_id}/download")
def download_ticket_attachment(ticket_id: UUID, attachment_id: UUID,
                               claims: dict = Depends(current_claims),
                               db: Session = Depends(get_db)):
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                        role=claims["role"], flat_id=claims.get("flat_id"))
    row = db.execute(text("""
      select storage_key,original_filename,content_type,content_deleted_at
      from ticket_attachments where id=:attachment_id and ticket_id=:ticket_id
    """), {"attachment_id": attachment_id, "ticket_id": ticket_id}).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Attachment not found")
    if row["content_deleted_at"] is not None:
        raise HTTPException(status_code=410, detail="Attachment has expired under the society retention policy")
    data = load_object("tickets", row["storage_key"])
    if data is None:
        raise HTTPException(status_code=404, detail="Attachment content is unavailable")
    return Response(content=data, media_type=row["content_type"], headers={
        "Content-Disposition": "attachment; filename*=UTF-8" + "\x27\x27" + quote(row["original_filename"]),
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    })
