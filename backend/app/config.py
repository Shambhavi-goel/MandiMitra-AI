from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    offline_model_size: Literal["tiny", "base", "small", "medium"] = "small"
    offline_model_path: str = ""
    offline_cpu_threads: int = Field(default=4, ge=1, le=8)
    offline_beam_size: int = Field(default=5, ge=1, le=8)
    offline_retail_hints: bool = True

    @property
    def speech_model_dir(self) -> Path:
        # The former .env explicitly contained local_models/whisper-tiny.
        # Treat standard model-specific paths as managed locations, so upgrading
        # selects a new directory instead of loading or overwriting Tiny weights.
        standard = {Path("local_models") / f"whisper-{size}"
                    for size in ("tiny", "base", "small", "medium")}
        configured = Path(self.offline_model_path)
        if not self.offline_model_path or configured in standard:
            return Path("local_models") / f"whisper-{self.offline_model_size}"
        return configured

    database_url: str = "postgresql://mandi:mandi@localhost:5432/mandi"

    pending_ttl_seconds: int = 120
    dup_window_seconds: int = 90
    confirm_above_paise: int = 0  # 0 = confirm every write

    shop_id: int = 1
    demo_pin: str = "1234"
    log_level: str = "INFO"


settings = Settings()
