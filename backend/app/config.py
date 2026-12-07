from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./dev.db"
    frontend_origin: str = "http://localhost:5173"
    environment: str = "development"
    app_version: str = "0.1.0"

    # Supabase Auth. Tokens are verified against the project's public keys (JWKS); no secret.
    supabase_url: str = ""  # https://<project-ref>.supabase.co
    jwt_audience: str = "authenticated"
    # false: only the very first sign-up creates an organisation; later people need an invite.
    allow_org_signup: bool = False

    # AI provider. Model names always come from the environment (check Google's docs).
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    # Free-tier limits are shown in Google AI Studio (not published in the docs); stay under.
    ai_requests_per_minute: int = 6
    # "gemini" (needs GEMINI_API_KEY) or "mock" (free, deterministic; for local dev and tests).
    ai_provider: str = "gemini"
    # Calls per day across the whole app. The free tier is per project and resets at midnight
    # Pacific time; stay well under it. Both cached answers and mock calls are not counted.
    ai_daily_limit: int = 100

    @property
    def jwt_issuer(self) -> str:
        return f"{self.supabase_url.rstrip('/')}/auth/v1"

    @property
    def jwks_url(self) -> str:
        return f"{self.jwt_issuer}/.well-known/jwks.json"

    @property
    def sqlalchemy_url(self) -> str:
        """Accept plain postgres:// or postgresql:// URLs and force the psycopg3 driver."""
        url = self.database_url
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
