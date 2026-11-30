from datetime import datetime, timezone
from sqlalchemy.orm import Session

from src.models.lookup_attempt import LookupAttemptLog
from src.repositories.base import BaseRepository


class LookupAttemptRepository(BaseRepository[LookupAttemptLog]):
    """Data access layer for NFR-03 public lookup failure throttling."""

    def __init__(self, db: Session):
        super().__init__(LookupAttemptLog, db)

    def count_recent_failures_by_ip(self, client_ip: str, since_utc: datetime) -> int:
        """Count failed public lookup attempts from client_ip since window start."""
        if not client_ip:
            return 0
        return (
            self.db.query(LookupAttemptLog)
            .filter(
                LookupAttemptLog.client_ip == client_ip,
                LookupAttemptLog.attempted_at >= since_utc,
            )
            .count()
        )

    def record_failure(self, client_ip: str) -> LookupAttemptLog:
        """Persist a failed public lookup attempt for NFR-03 IP rate limiting."""
        entry = LookupAttemptLog(
            client_ip=(client_ip or "unknown")[:64],
            attempted_at=datetime.now(timezone.utc),
        )
        self.db.add(entry)
        self.db.commit()
        self.db.refresh(entry)
        return entry
