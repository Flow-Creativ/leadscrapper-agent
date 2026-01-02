"""Application settings using Pydantic Settings."""

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # API Keys
    openai_api_key: SecretStr | None = Field(default=None)
    anthropic_api_key: SecretStr | None = Field(default=None)
    deepseek_api_key: SecretStr | None = Field(default=None)

    # LLM Settings
    llm_provider: Literal["openai", "anthropic", "deepseek"] = Field(default="openai")
    llm_model: str = Field(default="gpt-4o-mini")

    # Scraping Settings
    max_results_per_query: int = Field(default=50)
    scroll_delay_min: float = Field(default=2.0)
    scroll_delay_max: float = Field(default=5.0)
    page_load_timeout: int = Field(default=30000)  # milliseconds

    # Rate Limiting
    requests_per_minute: int = Field(default=10)

    # Browser Settings
    headless: bool = Field(default=True)
    browser_locale: str = Field(default="en-US")

    # Scoring Thresholds
    min_score_for_outreach: int = Field(default=50)
    hot_lead_threshold: int = Field(default=75)
    warm_lead_threshold: int = Field(default=50)

    # Output
    output_dir: Path = Field(default=Path("output"))

    # API Settings
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)
    api_keys: list[str] = Field(default_factory=list)
    cors_origins: list[str] = Field(default=["http://localhost:3000"])

    # Job Settings
    max_concurrent_jobs: int = Field(default=10)  # Global max across all users
    max_jobs_per_user: int = Field(default=1)  # Max concurrent jobs per user
    job_ttl_hours: int = Field(default=24)

    # User Request Limits (abuse prevention)
    default_max_results: int = Field(default=10)  # Default max_results if not specified
    max_results_limit: int = Field(default=20)  # Maximum allowed max_results per request
    product_context_max_chars: int = Field(default=1000)  # Maximum characters in product_context

    # Supabase Settings
    supabase_url: str = Field(default="")
    supabase_anon_key: str = Field(default="")
    supabase_service_role_key: SecretStr | None = Field(default=None)
    supabase_jwt_secret: SecretStr | None = Field(default=None)

    @property
    def leads_dir(self) -> Path:
        """Directory for lead output files."""
        return self.output_dir / "leads"

    @property
    def logs_dir(self) -> Path:
        """Directory for log files."""
        return self.output_dir / "logs"

    @property
    def checkpoints_dir(self) -> Path:
        """Directory for checkpoint files."""
        return self.output_dir / "checkpoints"


settings = Settings()
