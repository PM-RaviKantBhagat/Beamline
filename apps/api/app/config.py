from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_env: str = "development"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "postgresql+psycopg://beamline_app:beamline_app@localhost:5432/beamline"
    auth_database_url: str = "postgresql+psycopg://beamline_auth:beamline_auth@localhost:5432/beamline"
    seed_database_url: str = ""
    jwt_secret: str = "local-development-secret-change-before-deploy-000000000000"
    jwt_issuer: str = "beamline"
    access_token_minutes: int = 30
    cors_origins: str = "http://localhost:5173"
    demo_mode: bool = True
    demo_password: str = "GreenwoodDemo!2026"
    sla_worker_interval_seconds: int = 60

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

@lru_cache
def get_settings() -> Settings:
    return Settings()

def validate_runtime_settings(value: Settings) -> None:
    if value.app_env.lower() == "production" and value.seed_database_url.strip():
        raise RuntimeError(
            "SEED_DATABASE_URL must not be configured in the production API runtime. "
            "Run one-shot seed/migrations separately."
        )


settings = get_settings()
validate_runtime_settings(settings)
