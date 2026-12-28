"""Privileged authentication lookup engine.

Production must point AUTH_DATABASE_URL at a dedicated database role with BYPASSRLS
(or an equivalent narrowly scoped SECURITY DEFINER auth interface). This credential
is backend-only and must never be exposed to the browser.
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from .config import settings

auth_engine = create_engine(settings.auth_database_url, pool_pre_ping=True, future=True)
AuthSessionLocal = sessionmaker(bind=auth_engine, autoflush=False, autocommit=False, expire_on_commit=False)
