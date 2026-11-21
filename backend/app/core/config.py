from pathlib import Path
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    APP_ENV: str = "development"
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str = "breathewise"
    DB_USER: str = "breathewise_user"
    DB_PASSWORD: SecretStr = Field(default=SecretStr(""))
    
    # Direct DATABASE_URL support if provided in env
    DATABASE_URL: str | None = None
    
    FRONTEND_ORIGIN: str = "http://localhost:5173"

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
