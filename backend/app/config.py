from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://leadpilot:leadpilot@localhost:5432/leadpilot"
    REDIS_URL: str = "redis://localhost:6379"

    @property
    def async_database_url(self) -> str:
        """Convert Render's postgres:// URL to asyncpg format."""
        url = self.DATABASE_URL
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return url
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-sonnet-4-20250514"
    # Rate-limit safety knobs (apply across providers). Raise concurrency on paid tiers.
    LLM_MAX_CONCURRENCY: int = 4          # parallel in-flight LLM calls
    LLM_MIN_INTERVAL_S: float = 0.0       # min seconds between successful calls (0 = off)
    JWT_SECRET: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    HUBSPOT_CLIENT_ID: str = ""
    HUBSPOT_CLIENT_SECRET: str = ""
    APP_ENV: str = "development"
    FRONTEND_URL: str = "http://localhost:5173"

    # ----- India data sources (all optional; pipeline degrades gracefully) -----
    # data.gov.in: get a FREE instant key at https://data.gov.in (My Account → API key)
    DATA_GOV_IN_API_KEY: str = ""
    # Resource id of a company/MSME dataset you want to query (varies by dataset).
    DATA_GOV_IN_RESOURCE_ID: str = ""
    # Apify (OPTIONAL, off by default). Cheap pay-per-result. Leave blank to disable.
    APIFY_TOKEN: str = ""
    APIFY_ACTOR_ID: str = ""               # e.g. an IndiaMART / Google-Maps actor
    ENABLE_APIFY_SOURCE: bool = False      # hard off switch

    # ----- WhatsApp Cloud API (Meta Graph) -----
    # Per-workspace creds (token, phone_number_id, app_secret) live in the Integration
    # row (provider='whatsapp'). These two are app/global level:
    WHATSAPP_VERIFY_TOKEN: str = "leadpilot-verify"   # used for the webhook GET challenge
    WHATSAPP_API_VERSION: str = "v21.0"

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
