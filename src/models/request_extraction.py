from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)

from src.core.database import Base


class RequestExtractionResult(Base):
    """
    AI SRI-04 Structured Business Information Extraction Result.
    Stores extracted fields with source_span, confidence, Stage 1 validation warnings,
    and per-field EXTRACTED / CONFIRMED / CORRECTED status.
    """

    __tablename__ = "request_extraction_results"
    __table_args__ = (
        CheckConstraint(
            "service_type IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')",
            name="ck_req_ext_svc_valid",
        ),
        CheckConstraint(
            "review_status IN ('PENDING_REVIEW', 'CONFIRMED', 'CORRECTED', 'REJECTED')",
            name="ck_req_ext_review_valid",
        ),
        CheckConstraint("version >= 1", name="ck_req_ext_version_pos"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    service_request_id = Column(
        Integer,
        ForeignKey("service_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ai_interaction_id = Column(
        Integer,
        ForeignKey("ai_interaction_logs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    service_type = Column(String(20), nullable=False)
    fields_json = Column(Text, nullable=False, default="[]")
    warnings_json = Column(Text, nullable=False, default="[]")

    review_status = Column(
        String(20), nullable=False, default="PENDING_REVIEW", index=True
    )
    review_note = Column(String(500), nullable=True)
    reviewed_by_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_by_username = Column(String(50), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    version = Column(Integer, nullable=False, default=1)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )
