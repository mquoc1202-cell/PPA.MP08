import enum
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from src.core.database import Base


def utcnow_naive() -> datetime:
    """Return naive UTC datetime for consistent SQLite comparison."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AccountAuditAction(str, enum.Enum):
    ACCOUNT_CREATED = "ACCOUNT_CREATED"
    ACCOUNT_LOCKED = "ACCOUNT_LOCKED"
    ACCOUNT_UNLOCKED = "ACCOUNT_UNLOCKED"
    PASSWORD_RESET = "PASSWORD_RESET"
    PASSWORD_CHANGED = "PASSWORD_CHANGED"
    ROLES_UPDATED = "ROLES_UPDATED"


class AccountAuditLog(Base):
    """Immutable BR-17 audit trail for account & role management (ADM-02)."""

    __tablename__ = "account_audit_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    target_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(40), nullable=False, index=True)
    before_value = Column(String(500), nullable=True)
    after_value = Column(String(500), nullable=True)
    reason = Column(String(500), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow_naive, index=True)
