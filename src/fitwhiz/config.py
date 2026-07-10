"""Runtime configuration for FitWhiz."""

from functools import lru_cache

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
    profile_path: str = "profile.md"

    def require_openrouter_api_key(self) -> str:
        """Return the API key or raise a safe, actionable configuration error."""
        if self.openrouter_api_key is None:
            raise RuntimeError(
                "OPEN_ROUTER_API_KEY is required to use the language model. "
                "Set it in the environment or a local .env file."
            )
        return self.openrouter_api_key.get_secret_value()


@lru_cache
def get_settings() -> Settings:
    return Settings()
