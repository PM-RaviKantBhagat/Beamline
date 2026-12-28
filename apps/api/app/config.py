from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "postgresql+psycopg://beamline:beamline@localhost:5432/beamline"
    jwt_secret: str = "local-development-secret-change-before-deploy-000000000000"
    jwt_issuer: str = "beamline"
    access_token_minutes: int = 30
    cors_origins: str = "http://localhost:5173"
    demo_mode: bool = True
    demo_password: str = "change-this-demo-password"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

@lru_cache
def get_settings() -> Settings:
    return Settings()

settings = get_settings()
