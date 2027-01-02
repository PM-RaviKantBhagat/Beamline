from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from .db import get_db, set_request_context
from .audit import write_audit
from .main import current_claims

router = APIRouter(prefix="/api/v1", tags=["incidents"])
MANAGER_ROLES = {"manager", "secretary", "president", "security_head"}


class IncidentCreate(BaseModel):
    title: str = Field(min_length=4, max_length=180)
    category: str = Field(min_length=2, max_length=60)
    summary: str | None = Field(default=None, max_length=3000)
    ticket_ids: list[UUID] = Field(min_length=2, max_length=50)


class IncidentUpdate(BaseModel):
    status: str
    summary: str | None = Field(default=None, max_length=3000)


@router.get("/tickets/{ticket_id}/similar")
def similar_tickets(ticket_id: UUID, claims: dict = Depends(current_claims),
                    db: Session = Depends(get_db)):
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                        role=claims["role"], flat_id=claims.get("flat_id"))
    if claims["role"] not in MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only society managers can review potential duplicate tickets")
    source = db.execute(text("""
      select id,category,title,location_label,status from tickets where id=:id
    """), {"id":ticket_id}).mappings().first()
    if not source:
        raise HTTPException(status_code=404, detail="Ticket not found")
    rows = db.execute(text("""
      select t.id::text,t.ticket_number,t.title,t.category,t.location_label,t.status,t.created_at,
             round(similarity(lower(t.title),lower(:title))::numeric,3) title_similarity,
             (coalesce(t.location_label,'')=coalesce(:location,'')) same_location
      from tickets t
      where t.society_id=:sid and t.id<>:id
        and t.category=:category
        and t.status not in ('closed','cancelled')
        and similarity(lower(t.title),lower(:title)) >= 0.18
      order by (coalesce(t.location_label,'')=coalesce(:location,'')) desc,
               similarity(lower(t.title),lower(:title)) desc,t.created_at desc
      limit 10
    """), {"sid":claims["society_id"],"id":ticket_id,"category":source["category"],
           "title":source["title"],"location":source["location_label"]}).mappings().all()
    return {"data":[dict(row) for row in rows],
            "meta":{"method":"PostgreSQL trigram title similarity plus exact category and location hint",
                    "automatic_merge":False}}


@router.get("/incidents")
def list_incidents(claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                        role=claims["role"], flat_id=claims.get("flat_id"))
    if claims["role"] not in MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only society managers can manage incidents")
    rows = db.execute(text("""
      select i.id::text,i.title,i.category,i.status,i.summary,i.created_at,i.updated_at,
             count(it.ticket_id)::int ticket_count
      from incidents i left join incident_tickets it on it.incident_id=i.id
      where i.society_id=:sid group by i.id
      order by case i.status when 'open' then 0 when 'monitoring' then 1 else 2 end,i.created_at desc
      limit 100
    """), {"sid":claims["society_id"]}).mappings().all()
    return {"data":[dict(row) for row in rows]}


@router.get("/incidents/{incident_id}")
def get_incident(incident_id: UUID, claims: dict = Depends(current_claims),
                 db: Session = Depends(get_db)):
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                        role=claims["role"], flat_id=claims.get("flat_id"))
    if claims["role"] not in MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only society managers can view incident details")
    incident = db.execute(text("""
      select id::text,title,category,status,summary,created_at,updated_at,closed_at
      from incidents where id=:id and society_id=:sid
    """), {"id": incident_id, "sid": claims["society_id"]}).mappings().first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    tickets = db.execute(text("""
      select t.id::text,t.ticket_number,t.title,t.category,t.status,t.priority,
             t.location_label,t.created_at,it.linked_at,
             coalesce(u.display_name,'Society member') reporter_name
      from incident_tickets it join tickets t on t.id=it.ticket_id
      left join users u on u.id=t.reporter_user_id
      where it.incident_id=:id and it.society_id=:sid
      order by it.linked_at,t.ticket_number
    """), {"id": incident_id, "sid": claims["society_id"]}).mappings().all()
    return {"data": {**dict(incident), "tickets": [dict(row) for row in tickets]}}


@router.post("/incidents", status_code=201)
def create_incident(payload: IncidentCreate, claims: dict = Depends(current_claims),
                    db: Session = Depends(get_db)):
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                        role=claims["role"], flat_id=claims.get("flat_id"))
    if claims["role"] not in MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only society managers can group repeat issues")
    ids = list(dict.fromkeys(str(value) for value in payload.ticket_ids))
    if len(ids) < 2:
        raise HTTPException(status_code=422, detail="Select at least two different tickets")
    tickets = db.execute(text("""
      select id::text,ticket_number,category from tickets
      where society_id=:sid and id=any(cast(:ids as uuid[]))
    """), {"sid":claims["society_id"],"ids":ids}).mappings().all()
    if len(tickets) != len(ids):
        raise HTTPException(status_code=404, detail="One or more tickets were not found in this society")
    if any(row["category"] != payload.category for row in tickets):
        raise HTTPException(status_code=422, detail="Grouped tickets must share the incident category")
    already_linked = db.execute(text("""
      select ticket_id::text from incident_tickets
      where society_id=:sid and ticket_id=any(cast(:ids as uuid[]))
    """), {"sid":claims["society_id"],"ids":ids}).scalars().all()
    if already_linked:
        raise HTTPException(status_code=409, detail="A selected ticket is already linked to an incident")
    incident = db.execute(text("""
      insert into incidents(society_id,title,category,summary,created_by)
      values(:sid,:title,:category,:summary,:uid)
      returning id::text,title,category,status,summary,created_at
    """), {"sid":claims["society_id"],"title":payload.title,"category":payload.category,
           "summary":payload.summary,"uid":claims["sub"]}).mappings().one()
    for ticket in tickets:
        db.execute(text("""
          insert into incident_tickets(society_id,incident_id,ticket_id,linked_by)
          values(:sid,cast(:incident as uuid),cast(:ticket as uuid),:uid)
        """), {"sid":claims["society_id"],"incident":incident["id"],
               "ticket":ticket["id"],"uid":claims["sub"]})
        db.execute(text("""
          insert into ticket_events(society_id,ticket_id,actor_user_id,event_type,message,visibility,metadata)
          values(:sid,cast(:ticket as uuid),:uid,'incident_linked',:message,'internal',
                 jsonb_build_object('incident_id',cast(:incident as uuid)))
        """), {"sid":claims["society_id"],"ticket":ticket["id"],"uid":claims["sub"],
               "incident":incident["id"],"message":"Linked to incident: "+payload.title})
    write_audit(db, claims, action="incident.create", entity_type="incident", entity_id=incident["id"],
                after={"status": incident["status"], "ticket_count": len(tickets)})
    db.commit()
    return {"data":{**dict(incident),"ticket_count":len(tickets),
                    "ticket_numbers":[row["ticket_number"] for row in tickets]}}


@router.patch("/incidents/{incident_id}")
def update_incident(incident_id: UUID, payload: IncidentUpdate,
                    claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                        role=claims["role"], flat_id=claims.get("flat_id"))
    if claims["role"] not in MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only society managers can update incidents")
    if payload.status not in {"open","monitoring","resolved","closed"}:
        raise HTTPException(status_code=422, detail="Invalid incident status")
    current = db.execute(text("""
      select id::text,title,status from incidents where id=:id and society_id=:sid
    """), {"id": incident_id, "sid": claims["society_id"]}).mappings().first()
    if not current:
        raise HTTPException(status_code=404, detail="Incident not found")
    row = db.execute(text("""
      update incidents set status=:status,summary=coalesce(:summary,summary),
        updated_at=now(),closed_at=case when :status='closed' then now()
          when :status in ('open','monitoring') then null else closed_at end
      where id=:id and society_id=:sid
      returning id::text,title,category,status,summary,updated_at,closed_at
    """), {"status":payload.status,"summary":payload.summary,"id":incident_id,
           "sid":claims["society_id"]}).mappings().first()
    write_audit(db, claims, action="incident.update", entity_type="incident", entity_id=incident_id,
                before={"status": current["status"]},
                after={"status": payload.status, "summary_changed": payload.summary is not None})
    if current["status"] != payload.status:
        db.execute(text("""
          insert into ticket_events(society_id,ticket_id,actor_user_id,event_type,message,visibility,metadata)
          select it.society_id,it.ticket_id,:uid,'incident_status_changed',
                 :message,'internal',jsonb_build_object('incident_id',cast(:incident as uuid),'status',cast(:status as text))
          from incident_tickets it where it.incident_id=:incident and it.society_id=:sid
        """), {"uid": claims["sub"], "message": "Incident status changed to " + payload.status,
               "incident": incident_id, "status": payload.status, "sid": claims["society_id"]})
    db.commit()
    return {"data":dict(row)}
