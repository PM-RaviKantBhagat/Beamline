"""Append-only audit trail. Callers set the request context first and commit afterwards."""
import json
from sqlalchemy import text
from sqlalchemy.orm import Session


def write_audit(db: Session, claims: dict, *, action: str, entity_type: str, entity_id: str,
                before: dict | None = None, after: dict | None = None) -> None:
    # Record states and identifiers only. Free text stays in the source record, not the audit log.
    db.execute(text("""
      insert into audit_logs(society_id,actor_user_id,action,entity_type,entity_id,before_state,after_state)
      values(:sid,:uid,:action,:entity_type,:entity_id,cast(:before as jsonb),cast(:after as jsonb))
    """), {"sid": claims["society_id"], "uid": claims["sub"], "action": action, "entity_type": entity_type,
           "entity_id": str(entity_id),
           "before": None if before is None else json.dumps(before, default=str),
           "after": None if after is None else json.dumps(after, default=str)})
