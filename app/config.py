"""App settings, loaded from environment variables (and .env during development)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: str = ""
    anthropic_model: str = "claude-haiku-5-5"
    anthropic_effort: str = "low"
    # "adaptive" (default) is more accurate. "disabled" is ~40% faster on Haiku 5.5 but
    # misses rules more often; Sonnet 5.5 / Opus 5.5 reject "disabled".
    anthropic_thinking: str = "adaptive"
    debug: bool = True
    # If set, visitors must enter this password before using the app.
    app_passcode: str = ""
    # Signs the login cookie. If empty, one is derived from the passcode + API key.
    session_secret: str = ""
    # Railway sets this automatically. When present, the app refuses to run without a passcode.
    railway_environment: str = ""

    max_text_chars: int = 500


@lru_cache
def get_settings() -> Settings:
    return Settings()
