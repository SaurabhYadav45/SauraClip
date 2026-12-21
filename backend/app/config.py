from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "SauraClip API"
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    max_extract_duration_seconds: int = 240
    rate_limit_requests_per_minute: int = 30
    max_download_size_mb: int = 500

    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-6.1-terra"
    openai_transcribe_model: str = "gpt-transcribe"
    ytdlp_cookies_file: str = ""

    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parent.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
