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

    # AI Interpretation Provider Selection & Kill-Switch
    LLM_PROVIDER: str = "gemini"  # "gemini" (default) or "lmstudio" (explicit rollback)
    AI_INTERPRETATION_ENABLED: bool = True

    # Gemini Developer API Configuration
    GEMINI_ENABLED: bool = True
    GEMINI_API_KEY: SecretStr = Field(default=SecretStr(""))
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_BASE_URL: str = "https://generativelanguage.googleapis.com"
    GEMINI_THINKING_LEVEL: str = "low"  # Supported: "low", "medium", "high" ("minimal" unsupported)
    GEMINI_CONNECT_TIMEOUT_SECONDS: float = 5.0
    GEMINI_REQUEST_TIMEOUT_SECONDS: float = 12.0
    GEMINI_TOTAL_TIMEOUT_SECONDS: float = 24.0
    GEMINI_MAX_RETRIES: int = 1
    GEMINI_MAX_INPUT_CHARS: int = 2000
    GEMINI_MAX_OUTPUT_TOKENS: int = 1536
    GEMINI_MAX_CANDIDATES: int = 10

    # Process-Local AI Admission, Rate Limits & Daily Budgets
    # Note: Enforced in-process for single-worker local deployments; multi-worker
    # deployments require shared PostgreSQL atomic accounting for global enforcement.
    AI_MAX_CONCURRENT_REQUESTS: int = 4
    AI_MAX_QUEUE_WAIT_SECONDS: float = 2.0
    AI_USER_REQUESTS_PER_MINUTE: int = 12
    AI_HOUSEHOLD_REQUESTS_PER_MINUTE: int = 30
    AI_DAILY_REQUEST_BUDGET: int = 500
    AI_DAILY_TOKEN_BUDGET: int = 500000

    # LM Studio / Local AI Configuration (Explicit Rollback Option)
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
    def check_ai_security_guards(self) -> Settings:
        provider = self.LLM_PROVIDER.strip().lower()
        if provider not in ("gemini", "lmstudio"):
            raise ValueError(
                f"Invalid LLM_PROVIDER '{self.LLM_PROVIDER}'. Must be 'gemini' or 'lmstudio'."
            )
        self.LLM_PROVIDER = provider

        normalized_base = self.GEMINI_BASE_URL.strip().rstrip("/")
        if normalized_base != "https://generativelanguage.googleapis.com":
            raise ValueError(
                "GEMINI_BASE_URL must remain the trusted Google endpoint "
                "'https://generativelanguage.googleapis.com'."
            )
        self.GEMINI_BASE_URL = normalized_base

        model = self.GEMINI_MODEL.strip()
        if not model or any(ch.isspace() for ch in model) or "latest" in model.lower():
            raise ValueError(
                "GEMINI_MODEL must be an explicit pinned model identifier (never a dynamic 'latest' alias)."
            )
        self.GEMINI_MODEL = model

        thinking = self.GEMINI_THINKING_LEVEL.strip().lower()
        if thinking not in ("low", "medium", "high"):
            raise ValueError(
                "GEMINI_THINKING_LEVEL must be 'low', 'medium', or 'high' ('minimal' is unsupported)."
            )
        self.GEMINI_THINKING_LEVEL = thinking

        if not (0 <= self.GEMINI_MAX_RETRIES <= 1):
            raise ValueError("GEMINI_MAX_RETRIES must be 0 or 1.")
        if self.GEMINI_REQUEST_TIMEOUT_SECONDS <= 0:
            raise ValueError("GEMINI_REQUEST_TIMEOUT_SECONDS must be positive.")
        if self.GEMINI_TOTAL_TIMEOUT_SECONDS < self.GEMINI_REQUEST_TIMEOUT_SECONDS:
            raise ValueError(
                "GEMINI_TOTAL_TIMEOUT_SECONDS must be >= GEMINI_REQUEST_TIMEOUT_SECONDS."
            )
        if self.GEMINI_TOTAL_TIMEOUT_SECONDS > 28.0:
            raise ValueError(
                "GEMINI_TOTAL_TIMEOUT_SECONDS must not exceed 28.0s to stay within the 30s client deadline."
            )
        return self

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
        env_file=(BACKEND_DIR.parent / ".env", ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
