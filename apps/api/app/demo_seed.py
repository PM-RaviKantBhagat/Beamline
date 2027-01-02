"""Idempotent synthetic Greenwood Residency seed. Run with: python -m app.demo_seed"""
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from .config import settings
from .security import hash_password

if not settings.seed_database_url.strip():
    raise RuntimeError("SEED_DATABASE_URL is required for the one-shot demo seed; do not add it to API runtime.")

seed_engine = create_engine(settings.seed_database_url, pool_pre_ping=True, future=True)
SeedSessionLocal = sessionmaker(bind=seed_engine, autoflush=False, autocommit=False, expire_on_commit=False)

DEMO_USERS = [
    ("manager@greenwood.demo", "Society Manager", "manager", None),
    ("secretary@greenwood.demo", "Society Secretary", "secretary", None),
    ("treasurer@greenwood.demo", "Society Treasurer", "treasurer", None),
    ("resident@greenwood.demo", "Aarav Resident", "owner", "A-101"),
    ("tenant@greenwood.demo", "Mira Tenant", "tenant", "A-102"),
    ("vendor@greenwood.demo", "Northstar Plumbing", "vendor", None),
    ("vendor2@greenwood.demo", "Apex Lift Services", "vendor", None),
    ("staff@greenwood.demo", "Greenwood Maintenance Staff", "direct_staff", None),
]

def seed() -> None:
    db = SeedSessionLocal()
    try:
        society_id = db.execute(text("""
          insert into societies (name, slug, timezone, status, demo_mode)
          values ('Greenwood Residency','greenwood-residency','Asia/Kolkata','active',true)
          on conflict (slug) do update set name=excluded.name
          returning id
        """)).scalar_one()
        for tower_name in ("A", "B"):
            tower_id = db.execute(text("""
              insert into towers (society_id,name) values (:society_id,:name)
              on conflict (society_id,name) do update set name=excluded.name returning id
            """), {"society_id": society_id, "name": tower_name}).scalar_one()
            for floor_no in range(1, 6):
                floor_id = db.execute(text("""
                  insert into floors (society_id,tower_id,floor_number) values (:society_id,:tower_id,:floor)
                  on conflict (tower_id,floor_number) do update set floor_number=excluded.floor_number returning id
                """), {"society_id": society_id, "tower_id": tower_id, "floor": floor_no}).scalar_one()
                for unit in range(1, 6):
                    flat_no = f"{tower_name}-{floor_no}{unit:02d}"
                    db.execute(text("""
                      insert into flats (society_id,floor_id,flat_number,status)
                      values (:society_id,:floor_id,:flat,'occupied')
                      on conflict (floor_id,flat_number) do nothing
                    """), {"society_id": society_id, "floor_id": floor_id, "flat": flat_no})
        for email, display_name, role, flat_number in DEMO_USERS:
            user_id = db.execute(text("""
              insert into users (email,display_name,password_hash,status)
              values (:email,:name,:password,'active')
              on conflict (email) do update set display_name=excluded.display_name
              returning id
            """), {"email": email, "name": display_name, "password": hash_password("GreenwoodDemo!2026")}).scalar_one()
            flat_id = None
            if flat_number:
                flat_id = db.execute(text("""
                  select f.id from flats f join floors fl on fl.id=f.floor_id join towers t on t.id=fl.tower_id
                  where f.society_id=:society_id and f.flat_number=:flat
                  limit 1
                """), {"society_id": society_id, "flat": flat_number}).scalar_one()
            db.execute(text("""
              insert into memberships (society_id,user_id,role,flat_id,status)
              values (:society_id,:user_id,:role,:flat_id,'active')
              on conflict (society_id,user_id,role) do update set flat_id=excluded.flat_id,status='active'
            """), {"society_id": society_id, "user_id": user_id, "role": role, "flat_id": flat_id})
        manager_id = db.execute(text("select id from users where email='manager@greenwood.demo'")).scalar_one()
        vendor_user_id = db.execute(text("select id from users where email='vendor@greenwood.demo'")).scalar_one()
        vendor2_user_id = db.execute(text("select id from users where email='vendor2@greenwood.demo'")).scalar_one()

        for name, category, email, user_id in [
            ("Northstar Plumbing", "Plumbing", "vendor@greenwood.demo", vendor_user_id),
            ("Apex Lift Services", "Elevator AMC", "vendor2@greenwood.demo", vendor2_user_id),
            ("BrightSpark Electricals", "Electrical", "ops@brightspark.demo", None),
        ]:
            db.execute(text("""
              insert into vendors (society_id,user_id,name,category,email,status)
              values (:society_id,:user_id,:name,:category,:email,'active')
              on conflict (society_id,name) do update set user_id=excluded.user_id,category=excluded.category,status='active'
            """), {"society_id": society_id, "user_id": user_id, "name": name, "category": category, "email": email})

        for code, name, category, location in [
            ("LIFT-A-01", "Tower A passenger lift", "Elevator", "Tower A · Lift lobby"),
            ("LIFT-B-01", "Tower B passenger lift", "Elevator", "Tower B · Lift lobby"),
            ("PUMP-01", "Underground water pump", "Water system", "Basement pump room"),
            ("DG-01", "Backup diesel generator", "Power backup", "Utility yard"),
            ("FIRE-01", "Fire alarm control panel", "Fire safety", "Tower A · Ground floor"),
            ("STP-01", "Sewage treatment plant", "Water treatment", "Service area"),
        ]:
            db.execute(text("""
              insert into assets (society_id,asset_code,name,category,location,status)
              values (:society_id,:code,:name,:category,:location,'operational')
              on conflict (society_id,asset_code) do update set name=excluded.name,location=excluded.location
            """), {"society_id": society_id, "code": code, "name": name, "category": category, "location": location})

        documents = [
            ("Greenwood Resident Handbook", "policy", "all_residents", "Synthetic handbook: use the resident portal for service requests. Emergency contacts must be verified by the society manager before publication."),
            ("Water Supply Operations SOP", "manual", "staff", "Synthetic operations note: report water supply interruptions to the society manager. Do not attempt electrical or mechanical repairs without authorization."),
            ("Committee Procurement Policy", "policy", "committee", "Synthetic committee policy: obtain quotations and follow the society's approved maker-checker process before committing expenditure."),
        ]
        for title, source_type, visibility, body in documents:
            document_id = db.execute(text("""
              insert into knowledge_documents (society_id,title,source_type,visibility,version,effective_from,content,created_by)
              values (:society_id,:title,:source_type,:visibility,1,current_date,:content,:manager_id)
              on conflict (society_id,title,version) do update set content=excluded.content,visibility=excluded.visibility
              returning id
            """), {"society_id": society_id, "title": title, "source_type": source_type, "visibility": visibility, "content": body, "manager_id": manager_id}).scalar_one()
            db.execute(text("""
              insert into document_chunks (society_id,document_id,chunk_index,content)
              values (:society_id,:document_id,0,:content)
              on conflict (document_id,chunk_index) do update set content=excluded.content
            """), {"society_id": society_id, "document_id": document_id, "content": body})

        # Deterministic Phase 2 sample operations. All records are synthetic.
        sample_tickets = [
            ("Water seepage near B-304 ceiling", "Plumbing", "Water is appearing near the bedroom ceiling after rain. Please inspect the source.", "P1", "flat", "Tower B · B-304", "B-304"),
            ("Tower B lift stopped between floors", "Lift", "Lift B is out of service. Security has isolated the lift and informed the manager.", "P0", "common_area", "Tower B · Lift lobby", None),
            ("Low water pressure in Tower A", "Water supply", "Residents on upper floors report low water pressure since morning.", "P1", "common_area", "Tower A · Water riser", None),
            ("Corridor light flickering", "Electrical", "Light on the third-floor corridor is flickering.", "P2", "common_area", "Tower A · Floor 3", None),
            ("Garbage collection missed", "Housekeeping", "Waste has not been collected from the service area.", "P2", "common_area", "Tower B · Service area", None),
            ("Geyser inspection request", "Plumbing", "Please inspect the geyser connection and water inlet.", "P3", "flat", "Tower A · A-102", "A-102"),
            ("Fire panel routine check", "Fire / life safety", "Scheduled visual inspection and panel status verification.", "P2", "common_area", "Tower A · Ground floor", None),
            ("Basement pump vibration", "Water supply", "Unusual vibration reported near the underground water pump.", "P1", "common_area", "Basement pump room", None),
            ("Loose handrail near staircase", "Civil / masonry", "Handrail fixing is loose and needs attention.", "P2", "common_area", "Tower B · Staircase", None),
            ("Parking area drain blockage", "Civil / masonry", "Water is collecting near the parking drain after cleaning.", "P2", "common_area", "Basement parking", None),
            ("Common area housekeeping", "Housekeeping", "Deep cleaning requested for the community entrance.", "P3", "common_area", "Main entrance", None),
            ("Electrical panel thermal scan", "Electrical", "Schedule a qualified vendor to inspect the electrical panel.", "P2", "common_area", "Electrical room", None),
        ]
        for title, category, description, priority, scope, location, flat_number in sample_tickets:
            flat_id = None
            if flat_number:
                flat_id = db.execute(text("""select f.id from flats f where f.society_id=:sid and f.flat_number=:flat limit 1"""),
                                     {"sid": society_id, "flat": flat_number}).scalar_one()
            reporter_id = manager_id if scope == "common_area" or flat_number != "A-102" else db.execute(
                text("select id from users where email='tenant@greenwood.demo'")).scalar_one()
            db.execute(text("""
              insert into tickets(society_id,flat_id,reporter_user_id,category,title,description,location_scope,location_label,
                priority,status,source_channel,response_due_at,resolution_due_at)
              select :sid,:flat,:reporter,:category,:title,:description,:scope,:location,:priority,
                case when :priority='P0' then 'triaged' else 'new' end,'manager_entry',
                now()+interval '2 hours',now()+case when :priority='P0' then interval '2 hours'
                  when :priority='P1' then interval '12 hours' when :priority='P2' then interval '24 hours' else interval '72 hours' end
              where not exists(select 1 from tickets where society_id=:sid and title=:title)
            """), {"sid": society_id, "flat": flat_id, "reporter": reporter_id, "category": category,
                   "title": title, "description": description, "scope": scope, "location": location, "priority": priority})

        db.execute(text("""
          insert into ticket_events(society_id,ticket_id,actor_user_id,event_type,to_status,message,visibility)
          select t.society_id,t.id,t.reporter_user_id,'created',t.status,'Synthetic demo request created','resident'
          from tickets t where t.society_id=:sid and not exists(
            select 1 from ticket_events e where e.ticket_id=t.id and e.event_type='created')
        """), {"sid": society_id})
        db.execute(text("""
          insert into tasks(society_id,title,description,priority,status,assigned_to,created_by,starts_at,due_at,estimated_minutes,time_block)
          select :sid,v.title,v.description,v.priority,'open',:manager,:manager,now()+v.starts,now()+v.due,v.minutes,v.block
          from (values
            ('Inspect Tower B lift outage','Coordinate Apex Lift Services and confirm safe isolation.','P0',interval '1 hour',interval '2 hours',90,'Emergency response'),
            ('Follow up on B-304 seepage','Arrange inspection and update the resident.','P1',interval '2 hours',interval '6 hours',45,'Vendor coordination'),
            ('Review water pump vibration','Ask maintenance vendor for inspection findings.','P1',interval '3 hours',interval '8 hours',45,'Inspections'),
            ('Check corridor lighting','Verify replacement and close the work order.','P2',interval '1 day',interval '2 days',30,'Routine maintenance')
          ) as v(title,description,priority,starts,due,minutes,block)
          where not exists(select 1 from tasks x where x.society_id=:sid and x.title=v.title)
        """), {"sid": society_id, "manager": manager_id})
        db.commit()
        print("Seed complete: Greenwood Residency, 2 towers, 50 synthetic flats, 3 vendors, 6 assets, 3 knowledge documents, 7 identities, 12 tickets and 4 planner tasks.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

if __name__ == "__main__":
    seed()
