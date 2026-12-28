from pydantic import BaseModel, Field

class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)
    role: str | None = None

class UserContext(BaseModel):
    user_id: str
    society_id: str
    society_name: str
    role: str
    flat_id: str | None = None

class SessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserContext
