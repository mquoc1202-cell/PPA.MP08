from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, CheckConstraint, UniqueConstraint
from src.core.database import Base


def utcnow_naive() -> datetime:
    """Return naive UTC datetime for consistent SQLite comparison."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class UserRoleAssignment(Base):
    """Multi-role assignment for an internal user account (ADM-02)."""

    __tablename__ = "user_role_assignments"
    __table_args__ = (
        UniqueConstraint("user_id", "role", name="uq_user_role_assignment"),
        CheckConstraint("role IN ('DSP', 'SAL', 'MGR', 'ADM', 'WHS', 'FIN')", name="ck_user_role_assignment_valid"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False)
    assigned_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    assigned_at = Column(DateTime, nullable=False, default=utcnow_naive)
