"""Runtime configuration for FitWhiz."""

from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings loaded from the process environment and an optional .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="FITWHIZ_", extra="ignore")

    app_name: str = "FitWhiz"
    environment: str = "development"
    log_level: str = "INFO"
    openrouter_api_key: SecretStr | None = Field(default=None, validation_alias="OPEN_ROUTER_API_KEY")
    openrouter_model: str = "deepseek/deepseek-v4-flash"
    database_path: str = "fitwhiz.db"
    nutrition_database_path: str = "dataset/data/nutrition/indian_food_nutrition.sqlite3"
    exercise_database_path: str = "dataset/data/exercises/exercises.sqlite3"
    exercise_media_path: str = ".fitwhiz/exercises-media"
    exercise_media_cdn_url: str | None = None
    supabase_url: str | None = None
    supabase_service_key: SecretStr | None = None
    supabase_media_bucket: str = "exercise-media"
    profile_path: str = "profile.md"
    timezone: str = "Asia/Kolkata"
    telegram_bot_token: SecretStr | None = None
    telegram_invite_code: SecretStr | None = None
    telegram_webhook_secret: SecretStr | None = None
    telegram_webhook_base_url: str | None = None
    memory_enabled: bool = False
    supermemory_base_url: str = "http://127.0.0.1:6767"
    supermemory_api_key: SecretStr | None = None
    supermemory_auto_start: bool = True
    supermemory_server_path: str | None = None
    supermemory_timeout_seconds: float = Field(default=2.0, gt=0, le=30)
    supermemory_embedding_provider: str = "local"
    supermemory_embedding_model: str = "Xenova/all-MiniLM-L6-v2"
    supermemory_embedding_dimensions: int = Field(default=384, gt=0)
    supermemory_search_threshold: float = Field(default=0.6, ge=0, le=1)
    supermemory_max_results: int = Field(default=6, ge=1, le=20)
    supermemory_context_max_characters: int = Field(default=6000, ge=500, le=20_000)
    thinking_enabled: bool = False

    def require_openrouter_api_key(self) -> str:
        """Return the API key or raise a safe, actionable configuration error."""
        if self.openrouter_api_key is None:
            raise RuntimeError(
                "OPEN_ROUTER_API_KEY is required to use the language model. "
                "Set it in the environment or a local .env file."
            )
        return self.openrouter_api_key.get_secret_value()

    def timezone_info(self) -> ZoneInfo:
        try:
            return ZoneInfo(self.timezone)
        except Exception as exc:
            raise RuntimeError(f"FITWHIZ_TIMEZONE must be a valid IANA timezone, not {self.timezone!r}.") from exc

    def require_supermemory(self) -> tuple[str, str | None]:
        if not self.memory_enabled:
            raise RuntimeError("Supermemory is disabled.")
        local_base_urls = ("http://127.0.0.1", "http://localhost", "https://127.0.0.1", "https://localhost")
        is_local = self.supermemory_base_url.startswith(local_base_urls)
        if self.supermemory_api_key is None and not is_local:
            raise RuntimeError("FITWHIZ_SUPERMEMORY_API_KEY is required when FITWHIZ_MEMORY_ENABLED=true.")
        if not self.supermemory_base_url.startswith(("http://", "https://")):
            raise RuntimeError("FITWHIZ_SUPERMEMORY_BASE_URL must be an HTTP or HTTPS URL.")
        return (
            self.supermemory_base_url,
            self.supermemory_api_key.get_secret_value() if self.supermemory_api_key else None,
        )

    def supabase_media_cdn(self) -> str | None:
        """Return the Supabase public storage base URL, or None if not configured."""
        if not self.supabase_url:
            return None
        base = self.supabase_url.rstrip("/")
        return f"{base}/storage/v1/object/public/{self.supabase_media_bucket}"

    def require_telegram(self, *, require_base_url: bool = False) -> tuple[str, str, str, str | None]:
        values = (self.telegram_bot_token, self.telegram_invite_code, self.telegram_webhook_secret)
        if any(value is None for value in values):
            raise RuntimeError(
                "Telegram is not configured. Set FITWHIZ_TELEGRAM_BOT_TOKEN, "
                "FITWHIZ_TELEGRAM_INVITE_CODE, and FITWHIZ_TELEGRAM_WEBHOOK_SECRET."
            )
        if require_base_url and not self.telegram_webhook_base_url:
            raise RuntimeError("FITWHIZ_TELEGRAM_WEBHOOK_BASE_URL is required for webhook management.")
        if self.telegram_webhook_base_url and not self.telegram_webhook_base_url.startswith("https://"):
            raise RuntimeError("FITWHIZ_TELEGRAM_WEBHOOK_BASE_URL must start with https://.")
        return (
            self.telegram_bot_token.get_secret_value(),
            self.telegram_invite_code.get_secret_value(),
            self.telegram_webhook_secret.get_secret_value(),
            self.telegram_webhook_base_url,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
