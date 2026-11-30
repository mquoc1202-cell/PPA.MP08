import os
from pydantic import BaseModel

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

settings = Settings()
