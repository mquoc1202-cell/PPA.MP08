from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Integer, String
from src.core.database import Base


class LookupAttemptLog(Base):
    """
    SQLAlchemy Model for tracking failed public lookup attempts per IP (PUB-04 / NFR-03).
    Canonical constraints cited from data-model.md:
    - LookupAttemptLog.id: Integer PK, Auto-increment
    - LookupAttemptLog.client_ip: String(64), NOT NULL, INDEX
    - LookupAttemptLog.attempted_at: DateTime, NOT NULL, UTC, INDEX
    """

    __tablename__ = "lookup_attempt_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    client_ip = Column(String(64), nullable=False, index=True)
    attempted_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
