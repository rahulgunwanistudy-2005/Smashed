from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    # Models. With neither key, Ruth uses her written lines and the game still runs.
    anthropic_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    model: Literal["auto", "claude", "gemini", "none"] = "auto"
    claude_model: str = "claude-haiku-5-5"
    gemini_model: str = "gemini-3.5-flash-lite"

    # Twilio
    twilio_account_sid: str = ""
    twilio_auth_token: SecretStr = SecretStr("")
    twilio_api_key_sid: str = ""
    twilio_api_key_secret: SecretStr = SecretStr("")
    twilio_twiml_app_sid: str = ""
    twilio_phone_number: str = ""

    # Voices, as Conversation Relay voice strings
    ruth_voice: str = "UgBBYS2sOqTuMpoF3BR0-v4"
    inspector_voice: str = "UgBBYS2sOqTuMpoF3BR0-v4"
    ruth_backup_voice: str = "en-US-Neural2-F"

    # Server
    public_origin: str = "http://localhost:8000"
    database_url: str = ""
    caller_hash_key: SecretStr = SecretStr("development-only")
    keep_days: int = 30
    quiet_seconds: float = 8.0
    words_per_second: float = 2.6

    # Limits. Any one of them stops a call.
    max_questions: int = 10
    max_seconds: int = 360
    max_calls_per_caller: int = 12
    max_calls_per_day: int = 200
    max_calls_at_once: int = 8
    starts_per_hour: int = 20
    """Calls one visitor may start from the web page."""

    @property
    def live(self) -> bool:
        return bool(self.twilio_auth_token.get_secret_value())

    @property
    def browser_calls(self) -> bool:
        return bool(self.twilio_api_key_sid and self.twilio_twiml_app_sid)


@lru_cache
def get_settings() -> Settings:
    return Settings()
