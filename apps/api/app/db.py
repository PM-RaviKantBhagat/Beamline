from collections.abc import Generator
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session
from .config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def set_request_context(db: Session, *, user_id: str, society_id: str, role: str, flat_id: str | None = None) -> None:
    # Transaction-local context is consumed by PostgreSQL RLS policies.
    db.execute(text("select set_config('app.user_id', :user_id, true)"), {"user_id": user_id})
    db.execute(text("select set_config('app.society_id', :society_id, true)"), {"society_id": society_id})
    db.execute(text("select set_config('app.role', :role, true)"), {"role": role})
    db.execute(text("select set_config('app.flat_id', :flat_id, true)"), {"flat_id": flat_id or ""})
