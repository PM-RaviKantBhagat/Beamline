"""Periodic, tenant-scoped SLA escalation worker."""
import json
import logging
import os
import signal
import time
from pathlib import Path
from threading import Event
from sqlalchemy import text
from .auth_db import AuthSessionLocal
from .config import settings
from .db import SessionLocal, set_request_context

logging.basicConfig(level="INFO")
logger = logging.getLogger("beamline.sla_worker")
interval_seconds = max(15, settings.sla_worker_interval_seconds)
HEARTBEAT_FILE = Path(os.getenv("SLA_WORKER_HEARTBEAT_FILE", "/tmp/beamline-sla-worker.json"))


def write_worker_heartbeat(stats: dict) -> None:
    """Publish a local health signal for the container supervisor."""
    payload = {
        "status": "degraded" if stats.get("failed_societies", 0) else "healthy",
        "updated_at": time.time(),
        **stats,
    }
    HEARTBEAT_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = HEARTBEAT_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload), encoding="utf-8")
    os.replace(temporary, HEARTBEAT_FILE)


def evaluate_society(society_id: str, manager_user_id: str) -> dict:
    with SessionLocal() as db:
        set_request_context(db, user_id=manager_user_id, society_id=society_id, role="manager")
        rows = db.execute(text("""
          select t.id::text,t.ticket_number,t.title,t.response_due_at,t.resolution_due_at,t.status,
           case when t.response_due_at + make_interval(mins => coalesce(p.escalation_minutes,30)) < now()
             and t.status in ('new','triaged','assigned','scheduled','reopened') then 'response_overdue'
            when t.resolution_due_at + make_interval(mins => coalesce(p.escalation_minutes,30)) < now()
             and t.status not in ('closed','cancelled','resolved_pending_confirmation','waiting_for_parts','waiting_for_resident','waiting_for_approval') then 'resolution_overdue'
           end kind,
           case when t.response_due_at + make_interval(mins => coalesce(p.escalation_minutes,30)) < now()
             and t.status in ('new','triaged','assigned','scheduled','reopened') then t.response_due_at
            else t.resolution_due_at end due_at
          from tickets t left join society_sla_policies p on p.society_id=t.society_id
          where t.society_id=:sid and (
            (t.response_due_at + make_interval(mins => coalesce(p.escalation_minutes,30)) < now()
             and t.status in ('new','triaged','assigned','scheduled','reopened')) or
            (t.resolution_due_at + make_interval(mins => coalesce(p.escalation_minutes,30)) < now()
             and t.status not in ('closed','cancelled','resolved_pending_confirmation','waiting_for_parts','waiting_for_resident','waiting_for_approval')))
        """), {"sid": society_id}).mappings().all()
        recipients = db.execute(text("""
          select distinct user_id::text from memberships where society_id=:sid
          and status='active' and role in ('manager','secretary','president','security_head')
        """), {"sid": society_id}).scalars().all()
        created = 0
        for row in rows:
            if not row["kind"]:
                continue
            inserted = db.execute(text("""
              insert into ticket_escalations(society_id,ticket_id,escalation_type,due_at)
              values(:sid,cast(:tid as uuid),:kind,:due)
              on conflict(ticket_id,escalation_type) do nothing returning id
            """), {"sid": society_id, "tid": row["id"], "kind": row["kind"], "due": row["due_at"]}).first()
            if not inserted:
                continue
            created += 1
            db.execute(text("""
              insert into ticket_events(society_id,ticket_id,actor_user_id,event_type,message,visibility)
              values(:sid,cast(:tid as uuid),cast(:uid as uuid),'sla_escalated',:message,'internal')
            """), {"sid": society_id, "tid": row["id"], "uid": manager_user_id,
                   "message": f"{row['kind'].replace('_',' ').title()} · ticket #{row['ticket_number']}"})
            for recipient in recipients:
                db.execute(text("""
                  insert into notifications(society_id,recipient_user_id,title,body,category,entity_type,entity_id)
                  values(:sid,cast(:uid as uuid),:title,:body,'sla','ticket',cast(:tid as uuid))
                """), {"sid": society_id, "uid": recipient,
                       "title": f"SLA escalation · Ticket #{row['ticket_number']}",
                       "body": f"{row['title']} has exceeded its {row['kind'].replace('_',' ')} target.",
                       "tid": row["id"]})
        db.commit()
        return {"checked_tickets": len(rows), "new_escalations": created}


def run_cycle() -> dict:
    totals = {"societies": 0, "checked_tickets": 0, "new_escalations": 0, "failed_societies": 0}
    # Read-only identity role: it can list societies and memberships but cannot write or read tickets.
    with AuthSessionLocal() as db:
        tenants = db.execute(text("""
          select s.id::text society_id, m.user_id::text manager_user_id
          from societies s join lateral (
            select user_id from memberships where society_id=s.id and status='active'
            and role in ('manager','secretary','president','security_head')
            order by case role when 'manager' then 0 when 'secretary' then 1 else 2 end limit 1
          ) m on true where s.status='active'
        """)).mappings().all()
    for tenant in tenants:
        try:
            result = evaluate_society(tenant["society_id"], tenant["manager_user_id"])
            totals["societies"] += 1
            totals["checked_tickets"] += result["checked_tickets"]
            totals["new_escalations"] += result["new_escalations"]
        except Exception:
            totals["failed_societies"] += 1
            logger.exception("SLA evaluation failed for society %s", tenant["society_id"])
    return totals


def main() -> None:
    stop_requested = Event()

    def request_shutdown(signum, _frame) -> None:
        logger.info("SLA worker received signal %s; shutting down after the current cycle", signum)
        stop_requested.set()

    signal.signal(signal.SIGTERM, request_shutdown)
    signal.signal(signal.SIGINT, request_shutdown)
    logger.info("SLA worker starting; interval=%s seconds", interval_seconds)
    while not stop_requested.is_set():
        try:
            stats = run_cycle()
            write_worker_heartbeat(stats)
            logger.info("SLA cycle: %s", stats)
        except Exception as exc:
            write_worker_heartbeat({"failed_societies": 1, "error": type(exc).__name__})
            logger.exception("SLA cycle failed")
        # Event.wait is interruptible, unlike time.sleep, so container shutdown
        # does not have to wait for the full polling interval.
        stop_requested.wait(interval_seconds)
    logger.info("SLA worker stopped cleanly")


if __name__ == "__main__":
    main()
