"""Application configuration loaded from environment and .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv


@dataclass(frozen=True)
class AppConfig:
    """Immutable runtime configuration for the Universal Agent Starter Kit."""

    app_domain: str = "productivity"
    llm_provider: str = "groq"  # bedrock | groq
    aws_region: str = "ap-south-1"
    bedrock_model_id: str = "apac.amazon.nova-lite-v1:0"
    groq_api_key: str = ""
    groq_model_id: str = "openai/gpt-oss-120b"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    storage_provider: str = "local"
    s3_bucket: str = ""
    s3_prefix: str = "universal-agent/"
    database_url: str = "sqlite:///data/app.db"
    agent_mode: str = "live"
    timezone: str = "Asia/Kolkata"
    max_upload_mb: int = 10
    data_dir: Path = Path("data")

    @property
    def zone_info(self) -> ZoneInfo:
        """Return validated ZoneInfo for the configured local timezone."""
        return ZoneInfo(self.timezone)

    @property
    def max_upload_bytes(self) -> int:
        """Return upload limit in bytes."""
        return self.max_upload_mb * 1024 * 1024


def load_config(env_path: Path | None = None) -> AppConfig:
    """Load configuration from `.env` (if present) and environment variables."""
    target_env = env_path or Path(__file__).resolve().parent.parent / ".env"
    if target_env.exists():
        load_dotenv(target_env, override=False)

    tz = os.getenv("APP_TIMEZONE", "Asia/Kolkata")
    try:
        ZoneInfo(tz)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Invalid APP_TIMEZONE '{tz}': {exc}") from exc

    max_mb = int(os.getenv("MAX_UPLOAD_MB", "10"))
    if max_mb <= 0:
        raise ValueError("MAX_UPLOAD_MB must be positive.")

    agent_mode = os.getenv("AGENT_MODE", "live").strip().lower()
    if agent_mode not in {"live", "offline"}:
        raise ValueError(f"Invalid AGENT_MODE '{agent_mode}': expected 'live' or 'offline'.")

    storage_provider = os.getenv("STORAGE_PROVIDER", "local").strip().lower()
    if storage_provider not in {"local", "s3"}:
        raise ValueError(
            f"Invalid STORAGE_PROVIDER '{storage_provider}': expected 'local' or 's3'."
        )

    llm_provider = os.getenv("LLM_PROVIDER", "groq").strip().lower() or "groq"
    if llm_provider not in {"bedrock", "groq"}:
        raise ValueError(
            f"Invalid LLM_PROVIDER '{llm_provider}': expected 'bedrock' or 'groq'."
        )

    return AppConfig(
        app_domain=os.getenv("APP_DOMAIN", "productivity").strip().lower(),
        llm_provider=llm_provider,
        aws_region=os.getenv("AWS_REGION", "ap-south-1").strip(),
        bedrock_model_id=os.getenv("BEDROCK_MODEL_ID", "apac.amazon.nova-lite-v1:0").strip(),
        groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
        groq_model_id=os.getenv("GROQ_MODEL_ID", "openai/gpt-oss-120b").strip(),
        groq_base_url=os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").strip(),
        storage_provider=storage_provider,
        s3_bucket=os.getenv("S3_BUCKET", "").strip(),
        s3_prefix=os.getenv("S3_PREFIX", "universal-agent/").strip(),
        database_url=os.getenv("DATABASE_URL", "sqlite:///data/app.db").strip(),
        agent_mode=agent_mode,
        timezone=tz,
        max_upload_mb=max_mb,
        data_dir=Path(os.getenv("DATA_DIR", "data")),
    )
