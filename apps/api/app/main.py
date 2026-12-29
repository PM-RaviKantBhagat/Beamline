from fastapi import FastAPI, Depends, HTTPException, status, Cookie, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.orm import Session
from .config import settings
from .db import get_db, set_request_context
from .auth_db import AuthSessionLocal
from .schemas import LoginRequest, SessionResponse, UserContext
from .security import create_access_token, decode_access_token, verify_password

app = FastAPI(title="beamline API", version="0.1.0", openapi_url="/api/v1/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True,
                   allow_methods=["GET", "POST", "PATCH", "OPTIONS"], allow_headers=["Authorization", "Content-Type", "Idempotency-Key"])
bearer = HTTPBearer(auto_error=False)

@app.get("/health")
def health():
    return {"status": "ok", "service": "beamline-api"}

@app.get("/ready")
def ready(db: Session = Depends(get_db)):
    db.execute(text("select 1"))
    return {"status": "ready", "database": "connected"}

def current_claims(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), session_cookie: str | None = Cookie(default=None, alias="beamline_session")) -> dict:
    token = session_cookie or (credentials.credentials if credentials else None)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return decode_access_token(token)

@app.post("/api/v1/auth/login", response_model=SessionResponse)
def login(payload: LoginRequest, response: Response):
    # Backend-only auth connection is isolated from the RLS-enforced application role.
    with AuthSessionLocal() as db:
        result = db.execute(text("""
          select u.id::text user_id, u.password_hash,
                 s.id::text society_id, s.name society_name, m.role, m.flat_id::text flat_id
          from users u join memberships m on m.user_id=u.id and m.status='active'
          join societies s on s.id=m.society_id and s.status='active'
          where lower(u.email)=lower(:email) and u.status='active'
            and (cast(:role as text) is null or m.role=cast(:role as text))
          order by s.name limit 1
        """), {"email": payload.email, "role": payload.role}).mappings().first()
    if not result or not verify_password(payload.password, result["password_hash"]):
        raise HTTPException(status_code=401, detail="Email, password or selected role is incorrect")
    token = create_access_token(user_id=result["user_id"], society_id=result["society_id"], role=result["role"], flat_id=result["flat_id"])
    user = UserContext(user_id=result["user_id"], society_id=result["society_id"], society_name=result["society_name"], role=result["role"], flat_id=result["flat_id"])
    response.set_cookie(key="beamline_session", value=token, httponly=True, secure=settings.app_env == "production", samesite="lax", max_age=settings.access_token_minutes * 60, path="/api/v1")
    return SessionResponse(user=user)

@app.post("/api/v1/auth/logout")
def logout(response: Response):
    response.delete_cookie(key="beamline_session", path="/api/v1", httponly=True, secure=settings.app_env == "production", samesite="lax")
    return {"data": {"signed_out": True}}

@app.get("/api/v1/auth/me", response_model=UserContext)
def me(claims: dict = Depends(current_claims)):
    # Revalidate membership against the authoritative identity store.
    with AuthSessionLocal() as db:
        row = db.execute(text("""
          select u.id::text user_id, s.id::text society_id, s.name society_name, m.role, m.flat_id::text flat_id
          from users u join memberships m on m.user_id=u.id and m.status='active'
          join societies s on s.id=m.society_id and s.status='active'
          where u.id=:user_id and s.id=:society_id and m.role=:role and u.status='active'
        """), {"user_id": claims["sub"], "society_id": claims["society_id"], "role": claims["role"]}).mappings().first()
    if not row:
        raise HTTPException(status_code=403, detail="Membership is no longer active")
    return UserContext(**row)

@app.get("/api/v1/context")
def context(claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"], role=claims["role"], flat_id=claims.get("flat_id"))
    return {"data": {"society_id": claims["society_id"], "role": claims["role"], "flat_id": claims.get("flat_id"), "permissions_source": "server_verified_membership"}}

@app.get("/api/v1/society/overview")
def society_overview(claims: dict = Depends(current_claims), db: Session = Depends(get_db)):
    set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"], role=claims["role"], flat_id=claims.get("flat_id"))
    row = db.execute(text("""
      select s.name,
             case when app_role() in ('manager','secretary','treasurer','president') then count(distinct f.id) else null end flat_count,
             count(distinct t.id) tower_count
      from societies s left join towers t on t.society_id=s.id
      left join floors fl on fl.tower_id=t.id left join flats f on f.floor_id=fl.id
      where s.id=:society_id group by s.id, s.name
    """), {"society_id": claims["society_id"]}).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Society not found")
    return {"data": dict(row), "meta": {"source": "database"}}


from .operations import router as operations_router
app.include_router(operations_router)
