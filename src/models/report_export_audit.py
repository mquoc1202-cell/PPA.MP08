from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from src.core.database import Base


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ReportExportAuditLog(Base):
    """Immutable BR-17 audit trail for ADM-06 CSV report exports."""

    __tablename__ = "report_export_audit_logs"
    __table_args__ = (
        CheckConstraint(
            "report_type IN ('ORDERS', 'VEHICLE_SCHEDULE', 'INVENTORY', 'RECEIVABLES')",
            name="ck_report_export_type",
        ),
        CheckConstraint("export_scope IN ('ALL', 'PAGE')", name="ck_report_export_scope"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    report_type = Column(String(30), nullable=False, index=True)
    export_scope = Column(String(10), nullable=False, default="ALL")
    filter_summary = Column(String(500), nullable=True)
    row_count = Column(Integer, nullable=False, default=0)
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_username = Column(String(50), nullable=False)
    exported_at = Column(DateTime, nullable=False, default=utcnow_naive, index=True)
