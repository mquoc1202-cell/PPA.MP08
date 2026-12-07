import os
from pathlib import Path
from pydantic import BaseModel


def _load_dotenv_file() -> None:
    """Load key=value pairs from project .env without overriding existing environment variables."""
    env_path = Path(__file__).resolve().parents[2] / ".env"
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


_load_dotenv_file()

class Settings(BaseModel):
    PROJECT_NAME: str = "Freight Transportation Management System"
    API_V1_PREFIX: str = "/api/v1"
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./freight_dev.db")
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    SECRET_KEY: str = os.getenv("SECRET_KEY", "freight-transport-secret-key-2026")
    SESSION_COOKIE_NAME: str = "freight_session"
    SESSION_MAX_AGE: int = 86400  # 24 hours outer cookie TTL
    SESSION_IDLE_TIMEOUT_MINUTES: int = int(os.getenv("SESSION_IDLE_TIMEOUT_MINUTES", "30"))
    SESSION_COOKIE_SECURE: bool = os.getenv("SESSION_COOKIE_SECURE", "false").lower() in ("1", "true", "yes")
    AUTH_MAX_FAILED_ATTEMPTS: int = int(os.getenv("AUTH_MAX_FAILED_ATTEMPTS", "5"))
    AUTH_LOCKOUT_WINDOW_MINUTES: int = int(os.getenv("AUTH_LOCKOUT_WINDOW_MINUTES", "15"))
    AUTH_LOCKOUT_DURATION_MINUTES: int = int(os.getenv("AUTH_LOCKOUT_DURATION_MINUTES", "15"))
    SHOW_DEMO_CREDENTIALS: bool = os.getenv("SHOW_DEMO_CREDENTIALS", "false").lower() in ("1", "true", "yes")
    QUOTE_FEEDBACK_UPLOAD_DIR: str = os.getenv(
        "QUOTE_FEEDBACK_UPLOAD_DIR",
        os.path.join("storage", "quote_feedback"),
    )
    SURCHARGE_EVIDENCE_UPLOAD_DIR: str = os.getenv(
        "SURCHARGE_EVIDENCE_UPLOAD_DIR",
        os.path.join("storage", "surcharge_evidence"),
    )
    WAREHOUSE_EVIDENCE_UPLOAD_DIR: str = os.getenv(
        "WAREHOUSE_EVIDENCE_UPLOAD_DIR",
        os.path.join("storage", "warehouse_evidence"),
    )
    PAYMENT_EVIDENCE_UPLOAD_DIR: str = os.getenv(
        "PAYMENT_EVIDENCE_UPLOAD_DIR",
        os.path.join("storage", "payment_evidence"),
    )
    IDP_UPLOAD_DIR: str = os.getenv(
        "IDP_UPLOAD_DIR",
        os.path.join("storage", "idp_documents"),
    )
    # Stage 2 AI Configuration (00_Overall_Proposal.pdf)
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    AI_ENABLED: bool = os.getenv("AI_ENABLED", "true").lower() in ("1", "true", "yes")
    SRI01_ENABLED: bool = os.getenv("SRI01_ENABLED", "true").lower() in ("1", "true", "yes")
    SRI02_ENABLED: bool = os.getenv("SRI02_ENABLED", "true").lower() in ("1", "true", "yes")
    SRI03_ENABLED: bool = os.getenv("SRI03_ENABLED", "true").lower() in ("1", "true", "yes")
    SRI04_ENABLED: bool = os.getenv("SRI04_ENABLED", "true").lower() in ("1", "true", "yes")
    SRI05_ENABLED: bool = os.getenv("SRI05_ENABLED", "true").lower() in ("1", "true", "yes")
    OKA01_ENABLED: bool = os.getenv("OKA01_ENABLED", "true").lower() in ("1", "true", "yes")
    OKA02_ENABLED: bool = os.getenv("OKA02_ENABLED", "true").lower() in ("1", "true", "yes")
    OKA04_ENABLED: bool = os.getenv("OKA04_ENABLED", "true").lower() in ("1", "true", "yes")
    IDP01_ENABLED: bool = os.getenv("IDP01_ENABLED", "true").lower() in ("1", "true", "yes")
    IDP02_ENABLED: bool = os.getenv("IDP02_ENABLED", "true").lower() in ("1", "true", "yes")
    IDP04_ENABLED: bool = os.getenv("IDP04_ENABLED", "true").lower() in ("1", "true", "yes")
    AI_TIMEOUT_SECONDS: int = int(os.getenv("AI_TIMEOUT_SECONDS", "8"))

settings = Settings()
