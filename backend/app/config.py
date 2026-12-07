from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./dev.db"
    frontend_origin: str = "http://localhost:5173"
    environment: str = "development"
    app_version: str = "0.1.0"

    @property
    def sqlalchemy_url(self) -> str:
        """Accept plain postgres:// or postgresql:// URLs and force the psycopg3 driver."""
        url = self.database_url
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
