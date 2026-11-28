"""Application configuration.

All settings come from environment variables (see .env.example).
Nothing secret is ever hardcoded here.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Anchored to backend/, so the app reads the same .env whatever directory it starts from.
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- App ---
    APP_NAME: str = "Autonomous Procurement Assistant"
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    # --- Database ---
    MONGODB_URI: str = "mongodb://127.0.0.1:27017"
    MONGODB_DB_NAME: str = "procurement_assistant"

    # --- Security ---
    JWT_SECRET_KEY: str = Field(default="CHANGE_ME_IN_PRODUCTION")
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days

    # --- CORS ---
    # Kept as a plain string: pydantic-settings JSON-decodes complex types
    # straight from .env, which rejects a comma-separated list.
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # --- Storage ---
    STORAGE_BACKEND: str = "local"  # local (development) | gridfs (in MongoDB; survives redeploys)
    STORAGE_LOCAL_PATH: str = "../storage"
    MAX_UPLOAD_SIZE_MB: int = 25

    # --- AI provider ---
    # The default vendor: gemini | grok | groq | nvidia | qwen | ollama | openrouter | none.
    # Every vendor speaks the OpenAI chat-completions format; each has its own key.
    AI_PROVIDER: str = "groq"

    # xAI Grok - https://console.x.ai
    GROK_API_KEY: str = ""
    GROK_BASE_URL: str = "https://api.x.ai/v1"
    GROK_MODEL: str = "grok-4-fast"

    # Groq (gsk_ keys) - fast hosting of open models; not xAI's Grok. https://console.groq.com/keys
    GROQ_API_KEY: str = ""
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    GROQ_REASONING_EFFORT: str = "low"  # low | medium | high for gpt-oss models; "" leaves Groq's default

    # NVIDIA Nemotron on NVIDIA's own API (nvapi_ keys) - https://build.nvidia.com
    NVIDIA_API_KEY: str = ""
    NVIDIA_BASE_URL: str = "https://integrate.api.nvidia.com/v1"
    NVIDIA_MODEL: str = "nvidia/nemotron-3-ultra-550b-a55b"  # fast alternative: nvidia/nemotron-3.5-bolt-e4b

    # Alibaba Qwen (Model Studio / DashScope). International endpoint by default; mainland China
    # accounts use https://dashscope.aliyuncs.com/compatible-mode/v1
    QWEN_API_KEY: str = ""
    QWEN_BASE_URL: str = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
    QWEN_MODEL: str = "qwen-plus"

    # Google Gemini through its OpenAI-compatible endpoint - https://aistudio.google.com/apikey
    GEMINI_API_KEY: str = ""
    GEMINI_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    GEMINI_MODEL: str = "gemini-3.5-flash"  # 2.5 is closed to new keys

    # OpenRouter (OpenAI-compatible). Free model IDs end in ":free".
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    OPENROUTER_MODEL: str = "google/gemma-4-31b-it:free"
    # Comma-separated; OpenRouter falls through to these when the primary fails.
    OPENROUTER_FALLBACK_MODELS: str = "nvidia/nemotron-3-super-120b-a12b:free"
    OPENROUTER_APP_URL: str = "http://localhost:5173"

    # Ollama (local, free, no key).
    OLLAMA_BASE_URL: str = "http://localhost:11434/v1"
    OLLAMA_MODEL: str = "llama3.1"

    # A model may list fallbacks with "|": "extraction=gemini:gemini-3.1-flash-lite|groq:openai/gpt-oss-20b" tries Gemini, then
    # Groq if it fails. A different model per task: "extraction=gemini:gemini-3.5-flash, negotiation=groq:openai/gpt-oss-120b,
    # critic=council". A model is "vendor:model"; without a vendor prefix, AI_PROVIDER's vendor is used.
    # Tasks: extraction, matching, recommendation, supervisor, drafting, negotiation, critic, assistant, hsn.
    # "council" suits tasks that write text (recommendation, critic, drafting, supervisor); tool-using
    # tasks (negotiation, assistant) need a single model. Unlisted tasks use the default vendor's model.
    LLM_TASK_MODELS: str = ""
    COUNCIL_MODELS: str = ""          # comma-separated, at least two, ideally from different vendors
    COUNCIL_MONITOR_MODEL: str = ""   # the model that reads the members' answers and decides
    AI_REQUEST_TIMEOUT_SECONDS: int = 120
    AI_MAX_CONCURRENT_CALLS: int = 4
    AI_USER_REQUESTS_PER_MINUTE: int = 10   # AI-backed requests one user may start per minute
    AI_ORG_REQUESTS_PER_HOUR: int = 200     # and one organization per hour
    LOGIN_MAX_FAILURES: int = 10            # failed sign-ins per e-mail within the window
    LOGIN_MAX_ATTEMPTS_PER_IP: int = 50     # sign-in attempts per address within the window
    LOGIN_WINDOW_MINUTES: int = 15  # model calls in flight per process; free tiers throttle bursts
    FALLBACK_COOLDOWN_SECONDS: int = 30  # a vendor that just failed is tried last for this long
    COUNCIL_MEMBER_TIMEOUT_SECONDS: int = 45  # a slow free-tier member is dropped instead of stalling the council

    # --- OCR ---
    OCR_ENGINE: str = "auto"  # auto | tesseract | rapidocr | none
    OCR_PREPROCESS: bool = True  # shrink very large images; flatten uneven lighting on photos (ocr.prepare_for_ocr)
    TESSERACT_CMD: str = ""  # explicit path to tesseract.exe if not on PATH
    # If a PDF page yields fewer characters than this, treat it as scanned.
    PDF_TEXT_MIN_CHARS_PER_PAGE: int = 60

    # --- Processing ---
    PROCESSING_WORKER_CONCURRENCY: int = 2

    # --- Scoring weights (configurable, never deeply hardcoded) ---
    SCORE_WEIGHT_PRICE: float = 0.40
    SCORE_WEIGHT_DELIVERY: float = 0.20
    SCORE_WEIGHT_PAYMENT: float = 0.15
    SCORE_WEIGHT_RELIABILITY: float = 0.15
    SCORE_WEIGHT_OTHER: float = 0.10

    # --- Matching thresholds ---
    MATCH_AUTO_THRESHOLD: float = 0.86     # >= -> automatic match
    MATCH_REVIEW_THRESHOLD: float = 0.62   # >= -> match but flag for review
    # below MATCH_REVIEW_THRESHOLD -> unmatched / requires manual review

    # --- Secrets at rest ---
    # Fernet key for OAuth refresh tokens. Generate with:
    #   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    # Derived from JWT_SECRET_KEY when empty.
    TOKEN_ENCRYPTION_KEY: str = ""

    # --- Frontend (OAuth callbacks redirect here) ---
    FRONTEND_URL: str = "http://localhost:5173"

    # --- Google OAuth 2.0 / Gmail ingestion ---
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/v1/channels/gmail/callback"
    GMAIL_SCOPES: str = "https://www.googleapis.com/auth/gmail.readonly"
    # drive.file only reaches files this app creates; it cannot read an existing Drive.
    GOOGLE_DRIVE_ENABLED: bool = True
    GOOGLE_DRIVE_FOLDER_ID: str = ""  # optional: file POs into one folder
    # Deliberately narrow: importing every PDF in a mailbox would pull in bank
    # statements and invoices. Use e.g. `label:quotations` for a dedicated label.
    GMAIL_SYNC_QUERY: str = (
        "newer_than:30d subject:(quotation OR quotations OR quote OR RFQ "
        'OR "price list" OR proforma OR "rate list")'
    )
    GMAIL_MAX_MESSAGES_PER_SYNC: int = 25
    GMAIL_SYNC_INTERVAL_MINUTES: int = 15  # 0 disables automatic collection

    # --- Procurement automation, agents, analytics ---
    NEGOTIATION_DEFAULT_DISCOUNT_PCT: float = 5.0  # target price below the quote when none is given
    NEGOTIATION_WEAK_CRITERION_SCORE: float = 0.5  # delivery/payment scores below this are negotiated
    ASSISTANT_MAX_TOOL_ROUNDS: int = 6
    AGENT_MAX_STEPS: int = 12  # supervisor routing decisions per run
    # The monitor agent starts work on its own. It only ever produces drafts that wait
    # for approval; set AGENT_AUTOPILOT=false to require a person to press the button.
    AGENT_AUTOPILOT: bool = True
    AGENT_AUTOPILOT_MIN_QUOTATIONS: int = 2
    AGENT_WATCHDOG_INTERVAL_MINUTES: int = 60  # overdue-delivery check; 0 disables
    EXTRACTION_SELF_CORRECTION: bool = True  # re-read a document once when validation finds errors
    VISION_SECOND_READER: bool = True  # scanned files and photos are also read from the image and compared
    ML_MIN_RETRAIN_ORDERS: int = 50  # delivered POs needed to retrain the reliability model

    @model_validator(mode="after")
    def _no_placeholder_secret_outside_development(self) -> "Settings":
        if self.ENVIRONMENT.lower() != "development":
            secret = self.JWT_SECRET_KEY
            # Any placeholder that ships in this repo (or a short secret) is known or guessable,
            # and whoever knows it can forge a login. Match the pattern, not one exact string.
            placeholder = "change" in secret.lower().replace("-", "").replace("_", "") and "me" in secret.lower()
            if placeholder or len(secret) < 32:
                raise ValueError("JWT_SECRET_KEY must be a real random secret of at least 32 characters outside "
                                 "development (it signs logins and OAuth state). Generate one with: "
                                 "python -c \"import secrets; print(secrets.token_urlsafe(48))\"")
        return self

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def openrouter_fallback_models(self) -> List[str]:
        return [m.strip() for m in self.OPENROUTER_FALLBACK_MODELS.split(",") if m.strip()]

    @property
    def ai_configured(self) -> bool:
        provider = self.AI_PROVIDER.lower()
        if provider == "ollama":
            return bool(self.OLLAMA_MODEL.strip())
        key = getattr(self, f"{provider.upper()}_API_KEY", "") if provider != "none" else ""
        return bool(key.strip())

    @property
    def google_configured(self) -> bool:
        return bool(self.GOOGLE_CLIENT_ID.strip() and self.GOOGLE_CLIENT_SECRET.strip())

    def scoring_weights(self) -> dict:
        return {
            "price": self.SCORE_WEIGHT_PRICE,
            "delivery": self.SCORE_WEIGHT_DELIVERY,
            "payment": self.SCORE_WEIGHT_PAYMENT,
            "reliability": self.SCORE_WEIGHT_RELIABILITY,
            "other": self.SCORE_WEIGHT_OTHER,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
