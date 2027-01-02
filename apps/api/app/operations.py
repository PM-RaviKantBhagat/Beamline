import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session
from .audit import write_audit
from .db import get_db, set_request_context
from .main import current_claims

router = APIRouter(prefix="/api/v1", tags=["core-operations"])
MANAGER_ROLES = {"manager", "secretary", "president", "security_head"}
WORK_ORDER_TRANSITIONS = {
    "offered": {"acknowledged", "declined"},
    "acknowledged": {"in_progress", "blocked"},
    "in_progress": {"blocked", "completed"},
    "blocked": {"in_progress", "completed"},
    "declined": set(), "completed": set(), "verified": set(), "cancelled": set(),
}

def can_transition_work_order(current: str, target: str) -> bool:
    return target in WORK_ORDER_TRANSITIONS.get(current, set())


TRANSITIONS = {
    "new": {"triaged", "cancelled"},
    "triaged": {"assigned", "scheduled", "cancelled"},
    "assigned": {"acknowledged", "scheduled", "cancelled"},
    "scheduled": {"acknowledged", "cancelled"},
    "acknowledged": {"in_progress", "waiting_for_parts", "waiting_for_resident", "waiting_for_approval"},
    "in_progress": {"waiting_for_parts", "waiting_for_resident", "waiting_for_approval", "resolved_pending_confirmation"},
    "waiting_for_parts": {"in_progress", "resolved_pending_confirmation"},
    "waiting_for_resident": {"in_progress", "resolved_pending_confirmation"},
    "waiting_for_approval": {"in_progress", "resolved_pending_confirmation"},
    "resolved_pending_confirmation": {"closed", "reopened"},
    "closed": {"reopened"},
    "reopened": {"triaged", "assigned"},
    "cancelled": set(),
}

def add_business_minutes(start: datetime, minutes: int, timezone_name: str,
                        business_days: list[int], business_start: str, business_end: str,
                        holidays: list) -> datetime:
    zone = ZoneInfo(timezone_name)
    current = start.astimezone(zone)
    start_hour, start_minute = map(int, str(business_start)[:5].split(":"))
    end_hour, end_minute = map(int, str(business_end)[:5].split(":"))
    opening = datetime.min.replace(hour=start_hour, minute=start_minute).time()
    closing = datetime.min.replace(hour=end_hour, minute=end_minute).time()
    holiday_set = {str(day)[:10] for day in holidays}
    remaining = minutes
    while remaining > 0:
        day_key = current.date().isoformat()
        if current.weekday() not in business_days or day_key in holiday_set:
            current = datetime.combine(current.date() + timedelta(days=1), opening, zone)
            continue
        if current.time() < opening:
            current = datetime.combine(current.date(), opening, zone)
        if current.time() >= closing:
            current = datetime.combine(current.date() + timedelta(days=1), opening, zone)
            continue
        close_at = datetime.combine(current.date(), closing, zone)
        available = int((close_at - current).total_seconds() // 60)
        consumed = min(remaining, available)
        current += timedelta(minutes=consumed)
        remaining -= consumed
        if remaining > 0:
            current = datetime.combine(current.date() + timedelta(days=1), opening, zone)
    return current.astimezone(timezone.utc)



def calculate_sla_deadline(start: datetime, minutes: int, priority: str,
                           timezone_name: str, business_days: list[int],
                           business_start: str, business_end: str,
                           holidays: list) -> datetime:
    # P0 incidents are critical and run on a continuous 24/7 clock.
    if priority == "P0":
        return (start + timedelta(minutes=minutes)).astimezone(timezone.utc)
    return add_business_minutes(start, minutes, timezone_name, business_days,
                                business_start, business_end, holidays)

def scoped(db: Session, claims: dict):
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                        role=claims["role"], flat_id=claims.get("flat_id"))

def rowdict(row):
    return dict(row) if row else None

def can_assignee_update_ticket(*, role: str, user_id: str, assigned_user_id: str | None,
                               is_vendor_owner: bool, target: str) -> bool:
    allowed_targets = {"acknowledged", "in_progress", "waiting_for_parts",
                       "waiting_for_resident", "waiting_for_approval",
                       "resolved_pending_confirmation"}
    return target in allowed_targets and (
        (role == "direct_staff" and assigned_user_id == user_id)
        or (role == "vendor" and is_vendor_owner)
    )

class TicketCreate(BaseModel):
    title: str = Field(min_length=4, max_length=160)
    description: str = Field(min_length=8, max_length=5000)
    category: str = Field(min_length=2, max_length=60)
    flat_id: UUID | None = None
    location_scope: str = "flat"
    location_label: str | None = Field(default=None, max_length=160)
    priority: str = "P2"
    source_channel: str = "resident_portal"

class TransitionInput(BaseModel):
    to_status: str
    reason: str | None = Field(default=None, max_length=1000)
    resident_update: str | None = Field(default=None, max_length=1000)

class AssignInput(BaseModel):
    assignee_user_id: UUID | None = None
    vendor_id: UUID | None = None
    instructions: str = Field(min_length=5, max_length=3000)
    due_at: datetime | None = None
    eta_at: datetime | None = None

class TaskCreate(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=3000)
    priority: str = "P2"
    assigned_to: UUID | None = None
    starts_at: datetime | None = None
    due_at: datetime | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=1440)
    time_block: str | None = Field(default=None, max_length=80)

class TaskUpdate(BaseModel):
    status: str

@router.get("/operations/command-center")
def command_center(claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    scoped(db, claims)
    counts = db.execute(text("""
      select count(*) filter(where status not in ('closed','cancelled')) open_tickets,
       count(*) filter(where priority='P0' and status not in ('closed','cancelled')) critical,
       count(*) filter(where resolution_due_at < now() and status not in ('closed','cancelled')) overdue,
       count(*) filter(where status='resolved_pending_confirmation') awaiting_confirmation
      from tickets where society_id=:sid
    """), {"sid": claims["society_id"]}).mappings().one()
    tasks = db.execute(text("""
      select id::text,title,priority,status,due_at,starts_at,time_block,estimated_minutes
      from tasks where society_id=:sid and status not in ('completed','cancelled')
      and (assigned_to=:uid or :role in ('manager','secretary','president','security_head'))
      order by case priority when 'P0' then 0 when 'P1' then 1 when 'P2' then 2 else 3 end, due_at nulls last limit 8
    """), {"sid": claims["society_id"], "uid": claims["sub"], "role": claims["role"]}).mappings().all()
    urgent = db.execute(text("""
      select id::text,ticket_number,title,category,priority,status,location_label,flat_id::text,
       response_due_at,resolution_due_at,created_at
      from tickets where society_id=:sid and status not in ('closed','cancelled')
      order by case priority when 'P0' then 0 when 'P1' then 1 when 'P2' then 2 else 3 end,
       resolution_due_at nulls last,created_at limit 8
    """), {"sid": claims["society_id"]}).mappings().all()
    return {"data":{"counts":dict(counts),"priorities":[dict(x) for x in urgent],"tasks":[dict(x) for x in tasks]}}

@router.get("/tickets")
def list_tickets(status_filter: str | None = None, claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    scoped(db, claims)
    rows = db.execute(text("""
      select t.id::text,t.ticket_number,t.title,t.description,t.category,t.priority,t.status,t.location_scope,
       t.location_label,t.flat_id::text,t.reporter_user_id::text,t.assignee_user_id::text,t.vendor_id::text,
       t.response_due_at,t.resolution_due_at,t.expected_completion_at,t.resident_visible_update,t.created_at,t.updated_at,
       coalesce(u.display_name,'Resident') reporter_name
      from tickets t left join users u on u.id=t.reporter_user_id
      where t.society_id=:sid and (cast(:state as text) is null or t.status=cast(:state as text))
      order by case t.priority when 'P0' then 0 when 'P1' then 1 when 'P2' then 2 else 3 end,t.created_at desc
      limit 100
    """), {"sid": claims["society_id"], "state": status_filter}).mappings().all()
    return {"data":[dict(r) for r in rows]}

@router.get("/tickets/{ticket_id}")
def ticket_detail(ticket_id: UUID, claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    scoped(db, claims)
    ticket = db.execute(text("""
      select t.*,t.id::text id,t.flat_id::text flat_id,t.reporter_user_id::text reporter_user_id,
       t.assignee_user_id::text assignee_user_id,t.vendor_id::text vendor_id,coalesce(u.display_name,'Resident') reporter_name
      from tickets t left join users u on u.id=t.reporter_user_id where t.id=:id
    """), {"id":ticket_id}).mappings().first()
    if not ticket: raise HTTPException(404,"Ticket not found")
    # RLS hides other members' user rows from residents and vendors. Keep the event and fall back
    # to a generic label instead of dropping it or exposing the person's name.
    events = db.execute(text("""
      select e.id::text,e.event_type,e.from_status,e.to_status,e.message,e.visibility,e.created_at,
       coalesce(u.display_name,case when e.actor_user_id=t.reporter_user_id then 'Resident' else 'Society team' end) actor_name
      from ticket_events e join tickets t on t.id=e.ticket_id left join users u on u.id=e.actor_user_id where e.ticket_id=:id order by e.created_at
    """), {"id":ticket_id}).mappings().all()
    work_orders = db.execute(text("""
      select w.id::text,w.status,w.instructions,w.due_at,w.eta_at,w.completion_notes,
       w.decline_reason,w.created_at,coalesce(v.name,u.display_name,'Unassigned') assignee_name
      from work_orders w left join vendors v on v.id=w.vendor_id
      left join users u on u.id=w.assignee_user_id
      where w.ticket_id=:id order by w.created_at desc
    """), {"id":ticket_id}).mappings().all()
    return {"data":{"ticket":dict(ticket),"events":[dict(e) for e in events],
                    "work_orders":[dict(w) for w in work_orders]}}

@router.post("/tickets", status_code=201)
def create_ticket(payload: TicketCreate, claims: dict = Depends(current_claims), db: Session = Depends(get_db),
                  idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    scoped(db, claims)
    if payload.priority not in {"P0","P1","P2","P3"}: raise HTTPException(422,"Invalid priority")
    if payload.location_scope not in {"flat","common_area"}: raise HTTPException(422,"Invalid location scope")
    flat_id = (payload.flat_id or claims.get("flat_id")) if payload.location_scope == "flat" else None
    if payload.location_scope == "flat" and not flat_id: raise HTTPException(422,"A flat is required for an inside-flat request")
    idempotency_record_id = None
    if idempotency_key is not None:
        if not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", idempotency_key):
            raise HTTPException(422, "Idempotency-Key must be 1–128 safe ASCII characters")
        request_body = json.dumps(payload.model_dump(), sort_keys=True, separators=(",", ":"), default=str)
        request_hash = hashlib.sha256(request_body.encode("utf-8")).hexdigest()
        claimed = db.execute(text("""
          insert into idempotency_keys(society_id,actor_user_id,idempotency_key,request_hash)
          values(cast(:sid as uuid),cast(:uid as uuid),:key,:hash)
          on conflict(society_id,actor_user_id,idempotency_key) do nothing
          returning id::text
        """), {"sid":claims["society_id"],"uid":claims["sub"],"key":idempotency_key,"hash":request_hash}).first()
        if claimed:
            idempotency_record_id = claimed[0]
        else:
            previous = db.execute(text("""
              select request_hash,response_status,response_body
              from idempotency_keys
              where society_id=cast(:sid as uuid) and actor_user_id=cast(:uid as uuid)
                and idempotency_key=:key
            """), {"sid":claims["society_id"],"uid":claims["sub"],"key":idempotency_key}).mappings().first()
            if not previous:
                raise HTTPException(409, "Unable to resolve the idempotent request; retry with a new key")
            if previous["request_hash"] != request_hash:
                raise HTTPException(409, "This Idempotency-Key was already used with a different complaint")
            if previous["response_body"] is None:
                raise HTTPException(409, "This complaint submission is still being processed")
            return previous["response_body"]
    now = datetime.now(timezone.utc)
    policy = db.execute(text("""
      select timezone,business_days,business_start::text,business_end::text,holidays,
       response_minutes_p0,response_minutes_p1,response_minutes_p2,response_minutes_p3,
       resolution_minutes_p0,resolution_minutes_p1,resolution_minutes_p2,resolution_minutes_p3
      from society_sla_policies where society_id=:sid
    """), {"sid": claims["society_id"]}).mappings().first()
    policy = dict(policy) if policy else {
      "timezone":"Asia/Kolkata","business_days":[0,1,2,3,4,5],"business_start":"09:00:00",
      "business_end":"18:00:00","holidays":[],
      "response_minutes_p0":60,"response_minutes_p1":240,"response_minutes_p2":480,"response_minutes_p3":1440,
      "resolution_minutes_p0":240,"resolution_minutes_p1":720,"resolution_minutes_p2":1440,"resolution_minutes_p3":4320}
    response_due = calculate_sla_deadline(now, policy["response_minutes_"+payload.priority.lower()],
      payload.priority, policy["timezone"], policy["business_days"], policy["business_start"],
      policy["business_end"], policy["holidays"])
    resolution_due = calculate_sla_deadline(now, policy["resolution_minutes_"+payload.priority.lower()],
      payload.priority, policy["timezone"], policy["business_days"], policy["business_start"],
      policy["business_end"], policy["holidays"])
    ticket = db.execute(text("""
      insert into tickets(society_id,flat_id,reporter_user_id,category,title,description,location_scope,location_label,
       priority,source_channel,response_due_at,resolution_due_at)
      values(:sid,:flat,:uid,:category,:title,:description,:scope,:location,:priority,:source,:response_due,:resolution_due)
      returning id::text,ticket_number,title,status,priority,response_due_at,resolution_due_at,created_at
    """), {"sid":claims["society_id"],"flat":flat_id,"uid":claims["sub"],"category":payload.category,
      "title":payload.title,"description":payload.description,"scope":payload.location_scope,"location":payload.location_label,
      "priority":payload.priority,"source":payload.source_channel,"response_due":response_due,
      "resolution_due":resolution_due}).mappings().one()
    db.execute(text("""insert into ticket_events(society_id,ticket_id,actor_user_id,event_type,to_status,message,visibility)
      values(:sid,cast(:tid as uuid),:uid,'created','new','Complaint submitted','resident')"""),
      {"sid":claims["society_id"],"tid":ticket["id"],"uid":claims["sub"]})
    db.execute(text("""insert into activity_events(society_id,actor_user_id,entity_type,entity_id,action,summary,visibility)
      values(:sid,:uid,'ticket',cast(:tid as uuid),'created',:summary,'resident')"""),
      {"sid":claims["society_id"],"uid":claims["sub"],"tid":ticket["id"],"summary":f"Ticket #{ticket['ticket_number']} created: {payload.title}"})
    write_audit(db, claims, action="ticket.create", entity_type="ticket", entity_id=ticket["id"],
                after={"status": ticket["status"], "priority": ticket["priority"]})
    response_body = {"data":dict(ticket)}
    if idempotency_record_id:
        serialized_response = json.dumps(response_body, default=lambda value: value.isoformat() if isinstance(value, datetime) else str(value))
        db.execute(text("""
          update idempotency_keys
          set response_status=201,response_body=cast(:body as jsonb)
          where id=cast(:id as uuid)
        """), {"body":serialized_response,"id":idempotency_record_id})
    db.commit()
    return response_body

@router.post("/tickets/{ticket_id}/transition")
def transition_ticket(ticket_id: UUID, payload: TransitionInput, claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    scoped(db, claims)
    ticket = db.execute(text("""
      select id,status,priority,reporter_user_id::text reporter_user_id,
       assignee_user_id::text assignee_user_id,vendor_id::text vendor_id
      from tickets where id=:id
    """),{"id":ticket_id}).mappings().first()
    if not ticket: raise HTTPException(404,"Ticket not found")
    target = payload.to_status
    if target not in TRANSITIONS.get(ticket["status"],set()): raise HTTPException(409,f"Transition {ticket['status']} → {target} is not allowed")
    role = claims["role"]
    is_manager = role in MANAGER_ROLES
    is_reporter_reopen = ticket["reporter_user_id"] == claims["sub"] and target == "reopened"
    is_assigned_staff = role == "direct_staff" and ticket["assignee_user_id"] == claims["sub"]
    vendor_match = None
    if role == "vendor" and ticket["vendor_id"]:
        vendor_match = db.execute(text("""
          select 1 from vendors where id=cast(:vendor_id as uuid) and user_id=cast(:user_id as uuid)
        """), {"vendor_id":ticket["vendor_id"],"user_id":claims["sub"]}).first()
    is_assigned_vendor = role == "vendor" and vendor_match is not None
    if not (is_manager or is_reporter_reopen or can_assignee_update_ticket(
        role=role, user_id=claims["sub"], assigned_user_id=ticket["assignee_user_id"],
        is_vendor_owner=is_assigned_vendor, target=target
    )):
        raise HTTPException(403,"You are not allowed to change this ticket")
    if target=="reopened" and not payload.reason: raise HTTPException(422,"A reopen reason is required")
    # The reporter always sees the status change. A staff-entered reason is internal unless it was
    # also sent as the resident update; the reporter's own reopen reason is theirs to see.
    by_reporter = ticket["reporter_user_id"] == claims["sub"]
    public_message = payload.resident_update or (payload.reason if by_reporter else None) or f"Status changed to {target.replace('_',' ')}"
    updated = db.execute(text("""
      update tickets set status=:status,updated_at=now(),
       closed_at=case when :status='closed' then now() when :status='reopened' then null else closed_at end,
       resolution_notes=case when :status='closed' then :reason else resolution_notes end,
       resident_visible_update=coalesce(:resident_update,resident_visible_update)
      where id=:id returning id::text,ticket_number,status,updated_at,closed_at
    """),{"status":target,"reason":payload.reason,"resident_update":payload.resident_update,"id":ticket_id}).mappings().one()
    db.execute(text("""insert into ticket_events(society_id,ticket_id,actor_user_id,event_type,from_status,to_status,message,visibility)
      values(:sid,:id,:uid,'status_changed',:old,:new,:message,'resident')"""),
      {"sid":claims["society_id"],"id":ticket_id,"uid":claims["sub"],"old":ticket["status"],"new":target,
       "message":public_message})
    if payload.reason and payload.reason != public_message:
      db.execute(text("""insert into ticket_events(society_id,ticket_id,actor_user_id,event_type,message,visibility)
        values(:sid,:id,:uid,'internal_note',:message,'internal')"""),
        {"sid":claims["society_id"],"id":ticket_id,"uid":claims["sub"],"message":payload.reason})
    db.execute(text("""insert into activity_events(society_id,actor_user_id,entity_type,entity_id,action,summary,visibility)
      values(:sid,:uid,'ticket',:id,'status_changed',:summary,'resident')"""),
      {"sid":claims["society_id"],"uid":claims["sub"],"id":ticket_id,"summary":f"Ticket #{updated['ticket_number']} moved to {target}"})
    write_audit(db, claims, action="ticket.transition", entity_type="ticket", entity_id=ticket_id,
                before={"status": ticket["status"]}, after={"status": target})
    if ticket["reporter_user_id"] != claims["sub"]:
      db.execute(text("""insert into notifications(society_id,recipient_user_id,title,body,category,entity_type,entity_id)
       values(:sid,cast(:recipient as uuid),:title,:body,'ticket','ticket',:id)"""),
       {"sid":claims["society_id"],"recipient":ticket["reporter_user_id"],"title":f"Ticket #{updated['ticket_number']} updated",
        "body":payload.resident_update or f"Your ticket status is now {target.replace('_',' ')}.","id":ticket_id})
    db.commit()
    return {"data":dict(updated)}

@router.get("/operations/assignees")
def list_assignees(claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    scoped(db, claims)
    if claims["role"] not in MANAGER_ROLES:
        raise HTTPException(403, "Manager permission required")
    staff = db.execute(text("""
      select distinct u.id::text id, u.display_name name, m.role, 'staff'::text kind
      from memberships m join users u on u.id=m.user_id
      where m.society_id=:sid and m.status='active' and u.status='active'
        and m.role in ('direct_staff','security_head')
      order by u.display_name
    """), {"sid": claims["society_id"]}).mappings().all()
    vendors = db.execute(text("""
      select id::text id, name, category, 'vendor'::text kind
      from vendors where society_id=:sid and status='active' and user_id is not null
      order by name
    """), {"sid": claims["society_id"]}).mappings().all()
    return {"data": {"staff": [dict(x) for x in staff], "vendors": [dict(x) for x in vendors]}}


@router.post("/tickets/{ticket_id}/assign", status_code=201)
def assign_ticket(ticket_id: UUID, payload: AssignInput, claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    scoped(db, claims)
    if claims["role"] not in MANAGER_ROLES: raise HTTPException(403,"Manager permission required")
    ticket = db.execute(text("select id,ticket_number,status from tickets where id=:id"),{"id":ticket_id}).mappings().first()
    if not ticket: raise HTTPException(404,"Ticket not found")
    if bool(payload.assignee_user_id) == bool(payload.vendor_id):
        raise HTTPException(422, "Select exactly one staff member or vendor")
    if payload.assignee_user_id:
        eligible = db.execute(text("""
          select 1 from memberships m join users u on u.id=m.user_id
          where m.society_id=:sid and m.user_id=:uid and m.status='active' and u.status='active'
            and m.role in ('direct_staff','security_head')
        """), {"sid": claims["society_id"], "uid": payload.assignee_user_id}).first()
        if not eligible:
            raise HTTPException(422, "Selected staff member is not active in this society")
    if payload.vendor_id:
        eligible = db.execute(text("""
          select 1 from vendors where id=:vid and society_id=:sid and status='active' and user_id is not null
        """), {"sid": claims["society_id"], "vid": payload.vendor_id}).first()
        if not eligible:
            raise HTTPException(422, "Selected vendor is not active in this society")
    updated = db.execute(text("""update tickets set assignee_user_id=:assignee,vendor_id=:vendor,status='assigned',
      expected_completion_at=:due,updated_at=now() where id=:id returning id::text,ticket_number,status"""),
      {"assignee":payload.assignee_user_id,"vendor":payload.vendor_id,"due":payload.due_at,"id":ticket_id}).mappings().one()
    order = db.execute(text("""insert into work_orders(society_id,ticket_id,vendor_id,assignee_user_id,created_by,instructions,due_at,eta_at)
      values(:sid,:ticket,:vendor,:assignee,:uid,:instructions,:due,:eta)
      returning id::text,status,due_at,eta_at"""),
      {"sid":claims["society_id"],"ticket":ticket_id,"vendor":payload.vendor_id,"assignee":payload.assignee_user_id,
       "uid":claims["sub"],"instructions":payload.instructions,"due":payload.due_at,"eta":payload.eta_at}).mappings().one()
    db.execute(text("""insert into ticket_events(society_id,ticket_id,actor_user_id,event_type,from_status,to_status,message,visibility)
      values(:sid,:id,:uid,'assigned',:old,'assigned',:message,'resident')"""),
      {"sid":claims["society_id"],"id":ticket_id,"uid":claims["sub"],"old":ticket["status"],"message":"Work assigned"})
    recipient = str(payload.assignee_user_id) if payload.assignee_user_id else db.execute(
        text("select user_id::text from vendors where id=:vid and society_id=:sid"),
        {"vid": payload.vendor_id, "sid": claims["society_id"]}
    ).scalar_one()
    db.execute(text("""insert into notifications(society_id,recipient_user_id,title,body,category,entity_type,entity_id)
      values(:sid,cast(:recipient as uuid),:title,:body,'work_order','work_order',cast(:work_order_id as uuid))"""),
      {"sid": claims["society_id"], "recipient": recipient,
       "title": f"New work order for ticket #{ticket['ticket_number']}",
       "body": payload.instructions, "work_order_id": order["id"]})
    db.execute(text("""insert into activity_events(society_id,actor_user_id,entity_type,entity_id,action,summary)
      values(:sid,:uid,'ticket',:id,'assigned',:summary)"""),
      {"sid":claims["society_id"],"uid":claims["sub"],"id":ticket_id,"summary":f"Work order created for ticket #{ticket['ticket_number']}"})
    write_audit(db, claims, action="ticket.assign", entity_type="ticket", entity_id=ticket_id,
                before={"status": ticket["status"]},
                after={"status": "assigned", "work_order_id": order["id"], "vendor_id": payload.vendor_id,
                       "assignee_user_id": payload.assignee_user_id})
    db.commit()
    return {"data":{"ticket":dict(updated),"work_order":dict(order)}}


@router.post("/work-orders/{work_order_id}/verify")
def verify_work_order(work_order_id: UUID, claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    scoped(db, claims)
    if claims["role"] not in MANAGER_ROLES:
        raise HTTPException(403, "Manager permission required")
    order = db.execute(text("""
      select id::text,ticket_id::text,status from work_orders where id=:id
    """), {"id": work_order_id}).mappings().first()
    if not order:
        raise HTTPException(404, "Work order not found")
    if order["status"] != "completed":
        raise HTTPException(409, "Only completed work can be verified")
    db.execute(text("""
      update work_orders set status='verified',updated_at=now() where id=:id
    """), {"id": work_order_id})
    if order["ticket_id"]:
        ticket = db.execute(text("""
          select id::text,ticket_number,status,reporter_user_id::text reporter_user_id
          from tickets where id=cast(:id as uuid)
        """), {"id": order["ticket_id"]}).mappings().first()
        if ticket and ticket["status"] == "resolved_pending_confirmation":
            db.execute(text("""
              update tickets set status='closed',closed_at=now(),updated_at=now()
              where id=cast(:id as uuid)
            """), {"id": order["ticket_id"]})
            db.execute(text("""
              insert into ticket_events(society_id,ticket_id,actor_user_id,event_type,from_status,to_status,message,visibility)
              values(:sid,cast(:id as uuid),:uid,'work_verified','resolved_pending_confirmation','closed',
                'Manager verified completed work','resident')
            """), {"sid": claims["society_id"], "id": order["ticket_id"], "uid": claims["sub"]})
            db.execute(text("""
              insert into notifications(society_id,recipient_user_id,title,body,category,entity_type,entity_id)
              values(:sid,cast(:recipient as uuid),:title,:body,'ticket','ticket',cast(:id as uuid))
            """), {"sid": claims["society_id"], "recipient": ticket["reporter_user_id"],
                   "title": "Ticket #{} closed".format(ticket["ticket_number"]),
                   "body": "The society manager verified the completed work and closed your request.",
                   "id": order["ticket_id"]})
    db.execute(text("""
      insert into activity_events(society_id,actor_user_id,entity_type,entity_id,action,summary)
      values(:sid,:uid,'work_order',:id,'verified','Manager verified completed work')
    """), {"sid": claims["society_id"], "uid": claims["sub"], "id": work_order_id})
    write_audit(db, claims, action="work_order.verify", entity_type="work_order", entity_id=work_order_id,
                before={"status": order["status"]}, after={"status": "verified"})
    db.commit()
    return {"data": {"id": str(work_order_id), "status": "verified"}}

@router.get("/tasks")
def list_tasks(claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    scoped(db,claims)
    rows=db.execute(text("""select id::text,title,description,priority,status,assigned_to::text,starts_at,due_at,
      estimated_minutes,time_block,created_at from tasks where society_id=:sid
      order by due_at nulls last,created_at desc limit 100"""),{"sid":claims["society_id"]}).mappings().all()
    return {"data":[dict(x) for x in rows]}

@router.post("/tasks",status_code=201)
def create_task(payload: TaskCreate, claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    scoped(db,claims)
    if claims["role"] not in MANAGER_ROLES: raise HTTPException(403,"Manager permission required")
    if payload.priority not in {"P0","P1","P2","P3"}: raise HTTPException(422,"Invalid priority")
    row=db.execute(text("""insert into tasks(society_id,title,description,priority,assigned_to,created_by,starts_at,due_at,estimated_minutes,time_block)
      values(:sid,:title,:description,:priority,:assigned,:uid,:starts,:due,:minutes,:block)
      returning id::text,title,priority,status,assigned_to::text,starts_at,due_at,estimated_minutes,time_block"""),
      {"sid":claims["society_id"],"title":payload.title,"description":payload.description,"priority":payload.priority,
       "assigned":payload.assigned_to,"uid":claims["sub"],"starts":payload.starts_at,"due":payload.due_at,
       "minutes":payload.estimated_minutes,"block":payload.time_block}).mappings().one()
    db.execute(text("""insert into activity_events(society_id,actor_user_id,entity_type,entity_id,action,summary)
      values(:sid,:uid,'task',cast(:id as uuid),'created',:summary)"""),
      {"sid":claims["society_id"],"uid":claims["sub"],"id":row["id"],"summary":f"Task created: {payload.title}"})
    write_audit(db, claims, action="task.create", entity_type="task", entity_id=row["id"],
                after={"status": row["status"], "priority": row["priority"], "assigned_to": row["assigned_to"]})
    db.commit()
    return {"data":dict(row)}

@router.patch("/tasks/{task_id}")
def update_task(task_id: UUID,payload: TaskUpdate,claims: dict=Depends(current_claims),db: Session=Depends(get_db)):
    scoped(db,claims)
    if payload.status not in {"open","in_progress","blocked","completed","cancelled"}: raise HTTPException(422,"Invalid task status")
    row=db.execute(text("""update tasks set status=:status,completed_at=case when :status='completed' then now() else null end,
      updated_at=now() where id=:id returning id::text,title,status,completed_at"""),
      {"status":payload.status,"id":task_id}).mappings().first()
    if not row: raise HTTPException(404,"Task not found")
    write_audit(db, claims, action="task.update", entity_type="task", entity_id=task_id, after={"status": row["status"]})
    db.commit()
    return {"data":dict(row)}

@router.get("/activity")
def activity(claims: dict=Depends(current_claims),db: Session=Depends(get_db)):
    scoped(db,claims)
    rows=db.execute(text("""select a.id::text,a.entity_type,a.entity_id::text,a.action,a.summary,a.visibility,a.created_at,
      u.display_name actor_name from activity_events a left join users u on u.id=a.actor_user_id
      where a.society_id=:sid order by a.created_at desc limit 30"""),{"sid":claims["society_id"]}).mappings().all()
    return {"data":[dict(x) for x in rows]}

@router.get("/notifications")
def notifications(claims: dict=Depends(current_claims),db: Session=Depends(get_db)):
    scoped(db,claims)
    rows=db.execute(text("""select id::text,title,body,category,entity_type,entity_id::text,read_at,created_at
      from notifications where society_id=:sid and recipient_user_id=:uid order by created_at desc limit 50"""),
      {"sid":claims["society_id"],"uid":claims["sub"]}).mappings().all()
    return {"data":[dict(x) for x in rows]}

class WorkOrderResponse(BaseModel):
    action: str
    reason: str | None = Field(default=None, max_length=1000)
    eta_at: datetime | None = None
    completion_notes: str | None = Field(default=None, max_length=2000)

@router.get("/work-orders")
def list_work_orders(claims: dict=Depends(current_claims),db: Session=Depends(get_db)):
    scoped(db,claims)
    rows=db.execute(text("""
      select w.id::text,w.ticket_id::text,w.vendor_id::text,w.assignee_user_id::text,w.instructions,w.status,
       w.eta_at,w.due_at,w.decline_reason,w.completion_notes,w.created_at,t.ticket_number,t.title ticket_title
      from work_orders w left join tickets t on t.id=w.ticket_id
      where w.society_id=:sid order by w.created_at desc limit 100
    """),{"sid":claims["society_id"]}).mappings().all()
    return {"data":[dict(x) for x in rows]}

@router.post("/work-orders/{work_order_id}/respond")
def respond_work_order(work_order_id: UUID,payload: WorkOrderResponse,claims: dict=Depends(current_claims),db: Session=Depends(get_db)):
    scoped(db,claims)
    allowed={"acknowledge":"acknowledged","decline":"declined","start":"in_progress","block":"blocked","complete":"completed"}
    if payload.action not in allowed: raise HTTPException(422,"Unsupported work-order action")
    row=db.execute(text("""
      select id::text,ticket_id::text,status,assignee_user_id::text,vendor_id::text
      from work_orders where id=:id
    """),{"id":work_order_id}).mappings().first()
    if not row: raise HTTPException(404,"Work order not found")
    if claims["role"] not in MANAGER_ROLES and row["assignee_user_id"]!=claims["sub"]:
        vendor_match=db.execute(text("select 1 from vendors where id=cast(:vid as uuid) and user_id=cast(:uid as uuid)"),
          {"vid":row["vendor_id"],"uid":claims["sub"]}).first() if row["vendor_id"] else None
        if not vendor_match: raise HTTPException(403,"This work order is not assigned to you")
    target=allowed[payload.action]
    if not can_transition_work_order(row["status"], target):
        raise HTTPException(409, "This work-order status transition is not allowed")
    if payload.action=="decline" and not payload.reason: raise HTTPException(422,"A reason is required to decline")
    if payload.action=="complete" and not payload.completion_notes: raise HTTPException(422,"Completion notes are required")
    updated=db.execute(text("""
      update work_orders set status=:status,eta_at=coalesce(:eta,eta_at),
       decline_reason=case when :status='declined' then :reason else decline_reason end,
       completion_notes=case when :status='completed' then :notes else completion_notes end,updated_at=now()
      where id=:id returning id::text,status,eta_at,decline_reason,completion_notes,updated_at
    """),{"status":target,"eta":payload.eta_at,"reason":payload.reason,"notes":payload.completion_notes,"id":work_order_id}).mappings().one()
    if row["ticket_id"]:
      ticket_status={"acknowledged":"acknowledged","in_progress":"in_progress","blocked":"waiting_for_parts","completed":"resolved_pending_confirmation"}.get(target)
      if ticket_status:
        db.execute(text("update tickets set status=:status,updated_at=now() where id=cast(:id as uuid)"),
          {"status":ticket_status,"id":row["ticket_id"]})
        db.execute(text("""insert into ticket_events(society_id,ticket_id,actor_user_id,event_type,to_status,message,visibility)
          values(:sid,cast(:id as uuid),:uid,'work_order_update',:status,:message,'resident')"""),
          {"sid":claims["society_id"],"id":row["ticket_id"],"uid":claims["sub"],"status":ticket_status,
           "message":payload.completion_notes or payload.reason or f"Assignee updated work: {target}"})
    if row["ticket_id"]:
      reporter = db.execute(text("select reporter_user_id::text from tickets where id=cast(:id as uuid)"),
        {"id":row["ticket_id"]}).scalar_one_or_none()
      if reporter and reporter != claims["sub"]:
        db.execute(text("""insert into notifications(society_id,recipient_user_id,title,body,category,entity_type,entity_id)
          values(:sid,cast(:recipient as uuid),:title,:body,'work_order','work_order',:id)"""),
          {"sid":claims["society_id"],"recipient":reporter,"title":"Work order update",
           "body":payload.completion_notes or payload.reason or f"Assigned work is now {target.replace('_',' ')}.",
           "id":work_order_id})
    write_audit(db, claims, action=f"work_order.{payload.action}", entity_type="work_order", entity_id=work_order_id,
                before={"status": row["status"]}, after={"status": target})
    db.commit()
    return {"data":dict(updated)}

@router.post("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: UUID,claims: dict=Depends(current_claims),db: Session=Depends(get_db)):
    scoped(db,claims)
    row=db.execute(text("""update notifications set read_at=coalesce(read_at,now())
      where id=:id and recipient_user_id=cast(:uid as uuid) returning id::text,read_at"""),
      {"id":notification_id,"uid":claims["sub"]}).mappings().first()
    if not row: raise HTTPException(404,"Notification not found")
    db.commit()
    return {"data":dict(row)}


class NotificationPreferencesInput(BaseModel):
    ticket_updates: bool = True
    work_order_updates: bool = True
    sla_escalations: bool = True


DEFAULT_NOTIFICATION_PREFERENCES = {
    "ticket_updates": True,
    "work_order_updates": True,
    "sla_escalations": True,
}


@router.get("/notification-preferences")
def get_notification_preferences(claims: dict=Depends(current_claims),db: Session=Depends(get_db)):
    scoped(db,claims)
    saved = db.execute(text("""
      select preferences from user_notification_preferences
      where society_id=:sid and user_id=cast(:uid as uuid)
    """), {"sid":claims["society_id"],"uid":claims["sub"]}).scalar_one_or_none()
    preferences = {**DEFAULT_NOTIFICATION_PREFERENCES, **(saved or {})}
    return {"data":preferences}


@router.put("/notification-preferences")
def save_notification_preferences(payload: NotificationPreferencesInput,
                                  claims: dict=Depends(current_claims),db: Session=Depends(get_db)):
    scoped(db,claims)
    before = db.execute(text("""
      select preferences from user_notification_preferences
      where society_id=:sid and user_id=cast(:uid as uuid)
    """), {"sid":claims["society_id"],"uid":claims["sub"]}).scalar_one_or_none()
    preferences = payload.model_dump()
    db.execute(text("""
      insert into user_notification_preferences(society_id,user_id,preferences,updated_at)
      values(:sid,cast(:uid as uuid),cast(:preferences as jsonb),now())
      on conflict(society_id,user_id) do update
      set preferences=excluded.preferences,updated_at=now()
    """), {"sid":claims["society_id"],"uid":claims["sub"],
           "preferences":payload.model_dump_json()})
    write_audit(db,claims,action="notification_preferences.update",
      entity_type="notification_preferences",entity_id=claims["sub"],
      before=before or DEFAULT_NOTIFICATION_PREFERENCES,after=preferences)
    db.commit()
    return {"data":preferences}


def parse_clock_time(value: str):
    # Browsers send HH:MM; the stored policy is returned as HH:MM:SS. Accept both so it round-trips.
    return datetime.strptime(value, "%H:%M:%S" if value.count(":") == 2 else "%H:%M").time()


class SlaPolicyInput(BaseModel):
    timezone: str = Field(default="Asia/Kolkata", min_length=3, max_length=80)
    business_days: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4, 5], min_length=1, max_length=7)
    business_start: str = "09:00"
    business_end: str = "18:00"
    holidays: list[str] = Field(default_factory=list, max_length=100)
    response_minutes_p0: int = Field(default=60, ge=5, le=10080)
    response_minutes_p1: int = Field(default=240, ge=5, le=10080)
    response_minutes_p2: int = Field(default=480, ge=5, le=10080)
    response_minutes_p3: int = Field(default=1440, ge=5, le=10080)
    resolution_minutes_p0: int = Field(default=240, ge=5, le=43200)
    resolution_minutes_p1: int = Field(default=720, ge=5, le=43200)
    resolution_minutes_p2: int = Field(default=1440, ge=5, le=43200)
    resolution_minutes_p3: int = Field(default=4320, ge=5, le=43200)
    escalation_minutes: int = Field(default=30, ge=5, le=1440)


@router.get("/operations/sla-policy")
def get_sla_policy(claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    scoped(db, claims)
    row = db.execute(text("""
      select timezone,business_days,business_start::text,business_end::text,holidays,
       response_minutes_p0,response_minutes_p1,response_minutes_p2,response_minutes_p3,
       resolution_minutes_p0,resolution_minutes_p1,resolution_minutes_p2,resolution_minutes_p3,
       escalation_minutes,updated_at
      from society_sla_policies where society_id=:sid
    """), {"sid": claims["society_id"]}).mappings().first()
    if row:
        return {"data": dict(row)}
    return {"data": {"timezone":"Asia/Kolkata","business_days":[0,1,2,3,4,5],
      "business_start":"09:00:00","business_end":"18:00:00","holidays":[],
      "response_minutes_p0":60,"response_minutes_p1":240,"response_minutes_p2":480,"response_minutes_p3":1440,
      "resolution_minutes_p0":240,"resolution_minutes_p1":720,"resolution_minutes_p2":1440,"resolution_minutes_p3":4320,
      "escalation_minutes":30,"updated_at":None}}


@router.put("/operations/sla-policy")
def save_sla_policy(payload: SlaPolicyInput, claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    scoped(db, claims)
    if claims["role"] not in MANAGER_ROLES:
        raise HTTPException(403, "Manager permission required")
    if any(day < 0 or day > 6 for day in payload.business_days) or len(set(payload.business_days)) != len(payload.business_days):
        raise HTTPException(422, "Business days must be unique values from 0 to 6")
    try:
        ZoneInfo(payload.timezone)
        start = parse_clock_time(payload.business_start)
        end = parse_clock_time(payload.business_end)
        holidays = [datetime.strptime(day, "%Y-%m-%d").date() for day in payload.holidays]
    except (ValueError, Exception) as exc:
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(422, "Use a valid timezone, HH:MM times and YYYY-MM-DD holiday dates")
    if start >= end:
        raise HTTPException(422, "Business end must be after business start")
    before_row = db.execute(text("""
      select to_jsonb(p) - 'society_id' - 'updated_by' - 'updated_at'
      from society_sla_policies p where society_id=:sid
    """), {"sid": claims["society_id"]}).scalar_one_or_none()
    db.execute(text("""
      insert into society_sla_policies(society_id,timezone,business_days,business_start,business_end,holidays,
       response_minutes_p0,response_minutes_p1,response_minutes_p2,response_minutes_p3,
       resolution_minutes_p0,resolution_minutes_p1,resolution_minutes_p2,resolution_minutes_p3,
       escalation_minutes,updated_by,updated_at)
      values(:sid,:tz,:days,:start,:end,:holidays,:rp0,:rp1,:rp2,:rp3,:sp0,:sp1,:sp2,:sp3,:escalation,:uid,now())
      on conflict(society_id) do update set timezone=excluded.timezone,business_days=excluded.business_days,
       business_start=excluded.business_start,business_end=excluded.business_end,holidays=excluded.holidays,
       response_minutes_p0=excluded.response_minutes_p0,response_minutes_p1=excluded.response_minutes_p1,
       response_minutes_p2=excluded.response_minutes_p2,response_minutes_p3=excluded.response_minutes_p3,
       resolution_minutes_p0=excluded.resolution_minutes_p0,resolution_minutes_p1=excluded.resolution_minutes_p1,
       resolution_minutes_p2=excluded.resolution_minutes_p2,resolution_minutes_p3=excluded.resolution_minutes_p3,
       escalation_minutes=excluded.escalation_minutes,updated_by=excluded.updated_by,updated_at=now()
    """), {"sid":claims["society_id"],"tz":payload.timezone,"days":payload.business_days,"start":start,"end":end,
      "holidays":holidays,"rp0":payload.response_minutes_p0,"rp1":payload.response_minutes_p1,
      "rp2":payload.response_minutes_p2,"rp3":payload.response_minutes_p3,
      "sp0":payload.resolution_minutes_p0,"sp1":payload.resolution_minutes_p1,
      "sp2":payload.resolution_minutes_p2,"sp3":payload.resolution_minutes_p3,
      "escalation":payload.escalation_minutes,"uid":claims["sub"]})
    after_row = db.execute(text("""
      select to_jsonb(p) - 'society_id' - 'updated_by' - 'updated_at'
      from society_sla_policies p where society_id=:sid
    """), {"sid": claims["society_id"]}).scalar_one()
    write_audit(
        db, claims, action="sla_policy.update", entity_type="society_sla_policy",
        entity_id=claims["society_id"],
        before=before_row,
        after=after_row,
    )
    db.commit()
    return get_sla_policy(claims, db)


@router.post("/operations/sla/evaluate")
def evaluate_sla(claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    scoped(db, claims)
    if claims["role"] not in MANAGER_ROLES:
        raise HTTPException(403, "Manager permission required")
    rows = db.execute(text("""
      select t.id::text,t.ticket_number,t.title,t.reporter_user_id::text reporter_user_id,
       t.response_due_at,t.resolution_due_at,t.status,
       case when t.response_due_at + make_interval(mins => coalesce(p.escalation_minutes,30)) < now() and t.status in ('new','triaged','assigned','scheduled','reopened') then 'response_overdue'
            when t.resolution_due_at + make_interval(mins => coalesce(p.escalation_minutes,30)) < now()
             and t.status not in ('closed','cancelled','resolved_pending_confirmation','waiting_for_parts','waiting_for_resident','waiting_for_approval') then 'resolution_overdue'
       end escalation_type,
       case when t.response_due_at + make_interval(mins => coalesce(p.escalation_minutes,30)) < now() and t.status in ('new','triaged','assigned','scheduled','reopened') then t.response_due_at
            else t.resolution_due_at end due_at
      from tickets t left join society_sla_policies p on p.society_id=t.society_id
      where t.society_id=:sid
       and ((t.response_due_at + make_interval(mins => coalesce(p.escalation_minutes,30)) < now() and t.status in ('new','triaged','assigned','scheduled','reopened'))
         or (t.resolution_due_at + make_interval(mins => coalesce(p.escalation_minutes,30)) < now()
           and t.status not in ('closed','cancelled','resolved_pending_confirmation','waiting_for_parts','waiting_for_resident','waiting_for_approval')))
    """), {"sid":claims["society_id"]}).mappings().all()
    created = 0
    for row in rows:
        escalation = db.execute(text("""
          insert into ticket_escalations(society_id,ticket_id,escalation_type,due_at)
          values(:sid,cast(:tid as uuid),:kind,:due)
          on conflict(ticket_id,escalation_type) do nothing returning id::text
        """), {"sid":claims["society_id"],"tid":row["id"],"kind":row["escalation_type"],"due":row["due_at"]}).first()
        if not escalation:
            continue
        created += 1
        db.execute(text("""
          insert into ticket_events(society_id,ticket_id,actor_user_id,event_type,message,visibility)
          values(:sid,cast(:tid as uuid),:uid,'sla_escalated',:message,'internal')
        """), {"sid":claims["society_id"],"tid":row["id"],"uid":claims["sub"],
          "message":f"{row['escalation_type'].replace('_',' ').title()} · ticket #{row['ticket_number']}"})
        recipients = db.execute(text("""
          select distinct user_id::text from memberships
          where society_id=:sid and status='active' and role in ('manager','secretary','president')
        """), {"sid":claims["society_id"]}).scalars().all()
        for recipient in recipients:
            db.execute(text("""
              insert into notifications(society_id,recipient_user_id,title,body,category,entity_type,entity_id)
              values(:sid,cast(:uid as uuid),:title,:body,'sla','ticket',cast(:tid as uuid))
            """), {"sid":claims["society_id"],"uid":recipient,
              "title":f"SLA escalation · Ticket #{row['ticket_number']}",
              "body":f"{row['title']} has exceeded its {row['escalation_type'].replace('_',' ')} target.",
              "tid":row["id"]})
    db.commit()
    return {"data":{"new_escalations":created,"checked_tickets":len(rows)}}
