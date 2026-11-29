from pathlib import Path

from pydantic import Field, SecretStr, model_validator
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

    # Password policy: 8 characters for dev/testing, production requires min 15
    PASSWORD_MIN_LENGTH: int = 8

    # Session timeouts
    SESSION_IDLE_TIMEOUT_SECONDS: int = 48 * 3600  # 48 hours
    SESSION_ABSOLUTE_TIMEOUT_SECONDS: int = 14 * 86400  # 14 days

    # Cookie security
    SESSION_COOKIE_NAME: str = "bw_session"
    CSRF_COOKIE_NAME: str = "bw_csrf"
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"

    SECRET_KEY: SecretStr = Field(
        default=SecretStr("insecure-dev-secret-key-change-in-production")
    )

    # LM Studio / Local AI Configuration (Phase 2B.2)
    LMSTUDIO_ENABLED: bool = True
    LMSTUDIO_BASE_URL: str = "http://127.0.0.1:1234/v1"
    LMSTUDIO_MODEL: str = "qwen/qwen3-4b-2507"
    LMSTUDIO_API_KEY: SecretStr = Field(default=SecretStr(""))
    LMSTUDIO_CONNECT_TIMEOUT_SECONDS: float = 3.0
    LMSTUDIO_READ_TIMEOUT_SECONDS: float = 12.0
    LMSTUDIO_TOTAL_TIMEOUT_SECONDS: float = 14.0
    LMSTUDIO_MAX_INPUT_CHARS: int = 2000
    LMSTUDIO_MAX_OUTPUT_TOKENS: int = 1024
    LMSTUDIO_MAX_CANDIDATES: int = 10

    # Assistant Workflow & Proposal Expiry / Retention (Phase 2C.1)
    # Configurable defaults (not user-approved policy):
    # - Proposals default to 15 minutes (900 seconds)
    # - Clarifications default to 30 minutes (1800 seconds)
    # - Expired text retention default to 7 days (604800 seconds)
    ASSISTANT_PROPOSAL_EXPIRY_SECONDS: int = 900
    ASSISTANT_CLARIFICATION_EXPIRY_SECONDS: int = 1800
    ASSISTANT_RETENTION_PURGE_SECONDS: int = 7 * 86400
    ASSISTANT_MAX_CLARIFICATION_TURNS: int = 3

    # Conversation & Activity Focus Bounded State (Phase 3B.1)
    # Configurable development defaults (not approved user policy):
    # - Conversation inactivity expiry defaults to 2 hours (7200 seconds)
    # - Max recent turns to include in context defaults to 6
    # - Activity focus expiry defaults to 1 hour (3600 seconds)
    ASSISTANT_CONVERSATION_EXPIRY_SECONDS: int = 7200
    ASSISTANT_MAX_RECENT_TURNS: int = 6
    ASSISTANT_FOCUS_EXPIRY_SECONDS: int = 3600

    # Retention & Safe Cleanup Scheduler (Phase 3D.2)
    # Enables periodic background purge worker in local backend lifespan
    RETENTION_CLEANUP_ENABLED: bool = True
    RETENTION_CLEANUP_INTERVAL_SECONDS: int = 3600  # Run hourly by default
    RETENTION_CLEANUP_BATCH_SIZE: int = 50
    RETENTION_CLEANUP_MAX_TOTAL: int = 500

    # Local Speech-to-Text Audio Pipeline Configuration
    STT_MAX_UPLOAD_BYTES: int = 10 * 1024 * 1024  # 10 MB max upload
    STT_MAX_AUDIO_DURATION_SECONDS: float = 120.0  # 2 minutes max
    STT_CONVERSION_TIMEOUT_SECONDS: float = 10.0
    STT_TEMP_DIR: str = ".local-ai/tmp/stt"
    STT_CLEANUP_STALE_MINUTES: int = 60

    # Moonshine Medium Streaming Local Speech-to-Text Configuration (Phase 8A.3)
    MOONSHINE_ENABLED: bool = True
    MOONSHINE_BASE_URL: str = "http://127.0.0.1:8178"
    MOONSHINE_SERVICE_TOKEN: str = ""
    MOONSHINE_CONNECT_TIMEOUT_SECONDS: float = 3.0
    MOONSHINE_INFERENCE_TIMEOUT_SECONDS: float = 30.0
    MOONSHINE_TOTAL_TIMEOUT_SECONDS: float = 35.0

    # Kokoro Local Text-to-Speech Configuration (Phase 5A.3)
    KOKORO_ENABLED: bool = True
    KOKORO_BASE_URL: str = "http://127.0.0.1:7861"
    KOKORO_SERVICE_TOKEN: str = ""
    KOKORO_CONNECT_TIMEOUT_SECONDS: float = 3.0
    KOKORO_INFERENCE_TIMEOUT_SECONDS: float = 30.0
    KOKORO_TOTAL_TIMEOUT_SECONDS: float = 35.0
    KOKORO_MAX_TEXT_LENGTH: int = 1000
    KOKORO_DEFAULT_VOICE: str = "af_heart"
    KOKORO_MAX_RESPONSE_BYTES: int = 5 * 1024 * 1024  # 5 MB max response
    KOKORO_MAX_AUDIO_DURATION_SECONDS: float = 60.0
    KOKORO_MAX_CONCURRENT_REQUESTS: int = 1
    KOKORO_MAX_QUEUE_WAIT_SECONDS: float = 5.0

    # Environmental AQI diagnostic logging (opt-in for local dev coordinates)
    AQI_DIAGNOSTIC_LOGS: bool = False

    @model_validator(mode="after")
    def check_production_safety(self) -> Settings:
        if self.APP_ENV == "production":
            if self.PASSWORD_MIN_LENGTH < 15:
                raise ValueError(
                    f"Production safety guard: PASSWORD_MIN_LENGTH is {self.PASSWORD_MIN_LENGTH}, "
                    "must be at least 15 in production."
                )
            if (
                self.SECRET_KEY.get_secret_value()
                == "insecure-dev-secret-key-change-in-production"
            ):
                raise ValueError(
                    "Production safety guard: SECRET_KEY must be set securely in production."
                )
        return self

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
