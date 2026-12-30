"""Application configuration for the SkyGuard backend."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Load backend/.env if present (without overriding explicit environment variables)
BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent
load_dotenv(BACKEND_ROOT / ".env")


def _parse_origins(raw: str) -> list[str]:
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


class Settings:
    """Centralized application settings loaded from environment variables."""

    app_name: str = os.getenv("APP_NAME", "SkyGuard")
    app_title: str = "SkyGuard API"
    app_description: str = (
        "Dynamic Flight Dispatch & Diversion Co-Pilot "
        "(Educational Simulation & Decision-Support Prototype)"
    )
    app_version: str = "0.1.0"
    docs_url: str = "/docs"
    cors_origins: list[str] = _parse_origins(
        os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    )

    # OpenSky Network (server-side OAuth2 client credentials only)
    opensky_client_id: str = os.getenv("OPENSKY_CLIENT_ID", "")
    opensky_client_secret: str = os.getenv("OPENSKY_CLIENT_SECRET", "")
    opensky_api_base_url: str = os.getenv(
        "OPENSKY_API_BASE_URL", "https://opensky-network.org/api"
    )
    opensky_token_url: str = os.getenv(
        "OPENSKY_TOKEN_URL",
        "https://auth.opensky-network.org/auth/realms/"
        "opensky-network/protocol/openid-connect/token",
    )
    opensky_cache_ttl_seconds: int = int(os.getenv("OPENSKY_CACHE_TTL_SECONDS", "15"))

    # OpenSky Network Trino Historical Data Service (server-side only)
    opensky_trino_host: str = os.getenv("OPENSKY_TRINO_HOST", "https://trino.opensky-network.org")
    opensky_trino_user: str = os.getenv("OPENSKY_TRINO_USER", "")
    opensky_trino_pass: str = os.getenv("OPENSKY_TRINO_PASS", "")
    opensky_trino_catalog: str = os.getenv("OPENSKY_TRINO_CATALOG", "minio")
    opensky_trino_schema: str = os.getenv("OPENSKY_TRINO_SCHEMA", "osky")

    # AviationWeather.gov
    aviation_weather_base_url: str = os.getenv(
        "AVIATION_WEATHER_BASE_URL", "https://aviationweather.gov/api/data"
    )
    aviation_weather_cache_ttl_seconds: int = int(
        os.getenv("AVIATION_WEATHER_CACHE_TTL_SECONDS", "120")
    )

    # Local OurAirports reference dataset directory
    airports_data_dir: Path = Path(
        os.getenv("AIRPORTS_DATA_DIR", str(PROJECT_ROOT / "data" / "airports"))
    )

    # Phase 10H.1 LangGraph Durable PostgreSQL Checkpointing (env-only; never hardcode secrets)
    langgraph_checkpoint_enabled: bool = (
        os.getenv("LANGGRAPH_CHECKPOINT_ENABLED", "false").strip().lower() == "true"
    )
    langgraph_checkpoint_required: bool = (
        os.getenv("LANGGRAPH_CHECKPOINT_REQUIRED", "false").strip().lower() == "true"
    )
    postgres_host: str = os.getenv("POSTGRES_HOST", "127.0.0.1")
    postgres_port: int = int(os.getenv("POSTGRES_PORT", "5432"))
    postgres_db: str = os.getenv("POSTGRES_DB", "skyguard_checkpoints")
    postgres_user: str = os.getenv("POSTGRES_USER", "skyguard_app")
    postgres_password: str = os.getenv("POSTGRES_PASSWORD", "")
    langgraph_postgres_dsn_override: str = os.getenv("LANGGRAPH_POSTGRES_DSN", "")
    langgraph_postgres_pool_min: int = int(os.getenv("LANGGRAPH_POSTGRES_POOL_MIN", "1"))
    langgraph_postgres_pool_max: int = int(os.getenv("LANGGRAPH_POSTGRES_POOL_MAX", "5"))
    langgraph_postgres_connect_timeout: float = float(
        os.getenv("LANGGRAPH_POSTGRES_CONNECT_TIMEOUT", "5.0")
    )

    def build_postgres_conninfo(self) -> str:
        """Build psycopg conninfo from environment variables without logging secrets."""
        if self.langgraph_postgres_dsn_override:
            return self.langgraph_postgres_dsn_override
        from urllib.parse import quote_plus

        user = quote_plus(self.postgres_user)
        pwd = quote_plus(self.postgres_password)
        return (
            f"postgresql://{user}:{pwd}@{self.postgres_host}:{self.postgres_port}"
            f"/{self.postgres_db}"
        )


settings = Settings()
