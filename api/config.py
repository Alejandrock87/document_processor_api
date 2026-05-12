from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DP_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    require_libmagic: bool = Field(default=False)
    max_file_size_bytes: int = Field(default=25 * 1024 * 1024)
    max_files_per_request: int = Field(default=20)
    request_timeout_seconds: int = Field(default=120)
    default_ocr_backend: str = Field(default="rapidocr")
    prewarm_rapidocr_backend: bool = Field(default=False)
    mistral_azure_endpoint: str | None = Field(default=None)
    mistral_azure_api_key: str | None = Field(default=None)
    mistral_azure_model: str | None = Field(default=None)
    mistral_azure_api_version: str = Field(default="2024-05-01-preview")
    mistral_azure_timeout_seconds: int = Field(default=180)
    mistral_azure_table_format: str = Field(default="markdown")
    mistral_azure_include_image_base64: bool = Field(default=False)
    mistral_azure_extract_header: bool = Field(default=False)
    mistral_azure_extract_footer: bool = Field(default=False)


@lru_cache
def get_settings() -> Settings:
    return Settings()
