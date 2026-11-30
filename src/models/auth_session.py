from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from src.core.database import Base


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class UserAuthSession(Base):
    """
    SQLAlchemy model storing server-side authenticated sessions (NFR-02, NEG-22).
    Stores only SHA-256 hash of opaque session token so secrets are never persisted in plaintext.
    """

    __tablename__ = "user_auth_sessions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_token_hash = Column(String(64), nullable=False, unique=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    user_session_version = Column(Integer, nullable=False, default=1)
    client_ip = Column(String(64), nullable=True)
    user_agent = Column(String(255), nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow_naive)
    last_activity_at = Column(DateTime, nullable=False, default=_utcnow_naive, index=True)
    expires_at = Column(DateTime, nullable=False, index=True)
    revoked_at = Column(DateTime, nullable=True, index=True)
    revocation_reason = Column(String(50), nullable=True)
