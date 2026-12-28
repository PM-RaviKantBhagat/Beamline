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
        db.commit()
        print("Seed complete: Greenwood Residency, 2 towers, 50 synthetic flats, 6 demo identities.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

if __name__ == "__main__":
    seed()
