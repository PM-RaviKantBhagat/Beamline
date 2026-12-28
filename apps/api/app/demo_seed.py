"""Idempotent synthetic Greenwood Residency seed. Run with: python -m app.demo_seed"""
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from .config import settings
from .security import hash_password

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

        db.commit()
        print("Seed complete: Greenwood Residency, 2 towers, 50 synthetic flats, 3 vendors, 6 assets, 3 knowledge documents and 7 demo identities.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

if __name__ == "__main__":
    seed()
