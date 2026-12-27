from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    offline_model_path: str = "local_models/whisper-tiny"
    offline_cpu_threads: int = 4

    database_url: str = "postgresql://mandi:mandi@localhost:5432/mandi"

    pending_ttl_seconds: int = 120
    dup_window_seconds: int = 90
    confirm_above_paise: int = 0  # 0 = confirm every write

    shop_id: int = 1
    demo_pin: str = "1234"
    log_level: str = "INFO"


settings = Settings()
