
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_prefix="MNEMOSYNE_",
        env_ignore_empty=True,
        extra="ignore",
    )

    data_dir: Path = Path.home() / ".mnemosyne"
    vault_dir: Path | None = None
    embedding_backend: Literal["local", "openai"] = "local"
    openai_api_key: SecretStr | None = Field(
        default=None, validation_alias="OPENAI_API_KEY"
    )
    realtime_model: str = "gpt-realtime-2.1-mini"
    web_search: bool = False
    web_port: int = 8000
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @field_validator("data_dir", "vault_dir")
    @classmethod
    def expand_home(cls, path: Path | None) -> Path | None:
        return path.expanduser() if path else None

    @model_validator(mode="after")
    def require_key_for_openai(self) -> Self:
        if self.embedding_backend == "openai" and self.openai_api_key is None:
            raise ValueError("OPENAI_API_KEY is required for the openai backend")
        return self

    @property
    def db_path(self) -> Path:
        return self.data_dir / "memories.db"

    @property
    def notes_db_path(self) -> Path:
        return self.data_dir / "notes.db"

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"
    
    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"
    

@lru_cache
def get_settings() -> Settings:
    return Settings()
