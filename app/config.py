from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = "change-me"
    whatsapp_app_secret: str = ""
    internal_api_token: str = ""
    graph_api_version: str = "v23.0"
    storage_dir: str = "storage"
    enable_background_removal: bool = True
    max_upload_mb: int = 15
    max_video_seconds: int = 6
    enable_dev_routes: bool = False
    redis_url: str = "redis://localhost:6379/0"
    celery_result_backend: str | None = None
    job_context_ttl_seconds: int = 86400
    supabase_url: str = ""
    supabase_secret_key: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
    )


settings = Settings()
