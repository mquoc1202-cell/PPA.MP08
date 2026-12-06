from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)

from src.core.database import Base


class RequestClassificationResult(Base):
    """
    AI SRI-03 Service Type, Intent, and Priority Classification Result.
    Requires SAL confirmation (A1) before updating queue/service_type.
    """

    __tablename__ = "request_classification_results"
    __table_args__ = (
        CheckConstraint(
            "predicted_service_type IN ('FREIGHT', 'RENTAL', 'WAREHOUSE', 'INSUFFICIENT_INFO')",
            name="ck_req_cls_svc_valid",
        ),
        CheckConstraint(
            "predicted_intent IN ('INQUIRY', 'QUOTE_REQUEST', 'CHANGE_REQUEST', 'COMPLAINT', 'INSUFFICIENT_INFO')",
            name="ck_req_cls_intent_valid",
        ),
        CheckConstraint(
            "predicted_priority IN ('LOW', 'NORMAL', 'HIGH', 'URGENT')",
            name="ck_req_cls_prio_valid",
        ),
        CheckConstraint(
            "review_status IN ('PENDING_REVIEW', 'ACCEPTED', 'EDITED', 'REJECTED')",
            name="ck_req_cls_review_valid",
        ),
        CheckConstraint(
            "confidence_score >= 0.0 AND confidence_score <= 1.0",
            name="ck_req_cls_conf_range",
        ),
        CheckConstraint("version >= 1", name="ck_req_cls_version_pos"),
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
    predicted_service_type = Column(String(30), nullable=False)
    predicted_intent = Column(String(30), nullable=False)
    predicted_priority = Column(String(20), nullable=False)
    confidence_score = Column(Float, nullable=False)
    signals_json = Column(Text, nullable=False, default="[]")

    review_status = Column(
        String(20), nullable=False, default="PENDING_REVIEW", index=True
    )
    final_service_type = Column(String(30), nullable=True)
    final_intent = Column(String(30), nullable=True)
    final_priority = Column(String(20), nullable=True)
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
