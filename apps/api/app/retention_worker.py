"""Scheduled retention worker for private ticket evidence and voice recordings.

No content is deleted unless the upload row has an explicit retention_until deadline.
Metadata remains available after binary content is removed.
"""
import json
import logging
import os
import signal
import time
from pathlib import Path
from threading import Event

from sqlalchemy import text

from .auth_db import AuthSessionLocal
from .db import SessionLocal, set_request_context
from .object_storage import delete_object

logging.basicConfig(level="INFO")
logger = logging.getLogger("beamline.retention_worker")
interval_seconds = max(60, int(os.getenv("BEAMLINE_RETENTION_INTERVAL_SECONDS", "86400")))
HEARTBEAT_FILE = Path(os.getenv(
    "BEAMLINE_RETENTION_HEARTBEAT_FILE",
    "/tmp/beamline-retention-worker.json",
))


def write_worker_heartbeat(stats: dict) -> None:
    payload = {
        "status": "degraded" if stats.get("failed_societies", 0) or stats.get("failed_objects", 0) else "healthy",
        "updated_at": time.time(),
        **stats,
    }
    HEARTBEAT_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = HEARTBEAT_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload), encoding="utf-8")
    os.replace(temporary, HEARTBEAT_FILE)


def process_society(society_id: str, manager_user_id: str) -> dict:
    """Expire due objects for one society; retain metadata and emit an event for each deletion."""
    totals = {"checked": 0, "deleted": 0, "failed": 0}
    with SessionLocal() as db:
        set_request_context(db, user_id=manager_user_id, society_id=society_id, role="manager")
        attachments = db.execute(text("""
          select id::text file_id,storage_key,retention_until
          from ticket_attachments
          where retention_until is not null and retention_until <= now()
            and content_deleted_at is null
          order by retention_until
        """)).mappings().all()
        voices = db.execute(text("""
          select id::text file_id,storage_key,retention_until
          from voice_intakes
          where retention_until is not null and retention_until <= now()
            and content_deleted_at is null
          order by retention_until
        """)).mappings().all()

        for file_kind, namespace, records, table_name in (
            ("ticket_attachment", "tickets", attachments, "ticket_attachments"),
            ("voice_recording", "voice", voices, "voice_intakes"),
        ):
            for row in records:
                totals["checked"] += 1
                try:
                    # Storage deletion is idempotent; on a DB failure the next cycle retries it.
                    delete_object(namespace, row["storage_key"])
                    # Isolate each DB mutation so one invalid row does not poison this society's cycle.
                    with db.begin_nested():
                        updated = db.execute(text(f"""
                          update {table_name}
                          set content_deleted_at=now()
                          where id=cast(:file_id as uuid)
                            and content_deleted_at is null
                            and retention_until <= now()
                          returning content_deleted_at
                        """), {"file_id": row["file_id"]}).mappings().first()
                        if not updated:
                            continue
                        db.execute(text("""
                          insert into file_retention_events(
                            society_id,file_kind,file_id,retention_until,content_deleted_at,worker_name
                          ) values (
                            cast(:sid as uuid),:kind,cast(:file_id as uuid),:retention_until,
                            :content_deleted_at,'beamline-retention-worker'
                          )
                        """), {
                            "sid": society_id,
                            "kind": file_kind,
                            "file_id": row["file_id"],
                            "retention_until": row["retention_until"],
                            "content_deleted_at": updated["content_deleted_at"],
                        })
                    totals["deleted"] += 1
                except Exception:
                    totals["failed"] += 1
                    logger.exception(
                        "Retention deletion failed for society=%s kind=%s file=%s",
                        society_id, file_kind, row["file_id"],
                    )
        db.commit()
    return totals


def run_cycle() -> dict:
    totals = {
        "societies": 0,
        "checked": 0,
        "deleted": 0,
        "failed_objects": 0,
        "failed_societies": 0,
    }
    # Discover tenant and a scoped manager identity through the backend-only connection.
    with AuthSessionLocal() as db:
        tenants = db.execute(text("""
          select s.id::text society_id, m.user_id::text manager_user_id
          from societies s join lateral (
            select user_id from memberships where society_id=s.id and status='active'
              and role in ('manager','secretary','president','security_head')
            order by case role when 'manager' then 0 when 'secretary' then 1 else 2 end
            limit 1
          ) m on true
          where s.status='active'
        """)).mappings().all()

    for tenant in tenants:
        try:
            result = process_society(tenant["society_id"], tenant["manager_user_id"])
            totals["societies"] += 1
            totals["checked"] += result["checked"]
            totals["deleted"] += result["deleted"]
            totals["failed_objects"] += result["failed"]
        except Exception:
            totals["failed_societies"] += 1
            logger.exception("Retention cycle failed for society %s", tenant["society_id"])
    return totals


def main() -> None:
    stop_requested = Event()

    def request_shutdown(signum, _frame) -> None:
        logger.info("Retention worker received signal %s; stopping after current cycle", signum)
        stop_requested.set()

    signal.signal(signal.SIGTERM, request_shutdown)
    signal.signal(signal.SIGINT, request_shutdown)
    logger.info("Retention worker starting; interval=%s seconds", interval_seconds)
    while not stop_requested.is_set():
        try:
            stats = run_cycle()
            write_worker_heartbeat(stats)
            logger.info("Retention cycle: %s", stats)
        except Exception as exc:
            write_worker_heartbeat({"failed_societies": 1, "error": type(exc).__name__})
            logger.exception("Retention cycle failed")
        stop_requested.wait(interval_seconds)
    logger.info("Retention worker stopped cleanly")


if __name__ == "__main__":
    main()
