import enum
from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from src.core.database import Base


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AuthEventType(str, enum.Enum):
    LOGIN_SUCCESS = "LOGIN_SUCCESS"
    LOGIN_FAILED_BAD_CREDENTIALS = "LOGIN_FAILED_BAD_CREDENTIALS"
    LOGIN_FAILED_INACTIVE_ACCOUNT = "LOGIN_FAILED_INACTIVE_ACCOUNT"
    LOGIN_FAILED_UNKNOWN_USER = "LOGIN_FAILED_UNKNOWN_USER"
    LOGIN_BLOCKED_LOCKOUT = "LOGIN_BLOCKED_LOCKOUT"
    LOGOUT = "LOGOUT"
    SESSION_EXPIRED_IDLE = "SESSION_EXPIRED_IDLE"
    SESSION_REVOKED_ACCOUNT_LOCKED = "SESSION_REVOKED_ACCOUNT_LOCKED"
    SESSION_REVOKED_VERSION_MISMATCH = "SESSION_REVOKED_VERSION_MISMATCH"
    SESSION_ROLE_SYNCED = "SESSION_ROLE_SYNCED"


class AuthAuditLog(Base):
    """
    Immutable authentication & session audit trail (NFR-08).
    Strictly prohibits storing plaintext passwords, hashes, or raw session tokens.
    """

    __tablename__ = "auth_audit_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    username_input = Column(String(100), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    event_type = Column(String(40), nullable=False, index=True)
    client_ip = Column(String(64), nullable=True)
    user_agent = Column(String(255), nullable=True)
    detail = Column(String(255), nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow_naive, index=True)
