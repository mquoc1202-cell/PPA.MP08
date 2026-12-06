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


class RequestClarificationDraft(Base):
    """
    AI SRI-05 Clarification Questions & Handover Summary Draft.
    Stored separately from Stage 1 ServiceRequestClarification so original
    intake and manual clarification logs remain untouched.
    """

    __tablename__ = "request_clarification_drafts"
    __table_args__ = (
        CheckConstraint(
            "service_type IN ('FREIGHT', 'RENTAL', 'WAREHOUSE', 'UNKNOWN')",
            name="ck_req_clar_draft_svc_valid",
        ),
        CheckConstraint(
            "review_status IN ('DRAFT', 'ACCEPTED', 'EDITED', 'REJECTED')",
            name="ck_req_clar_draft_review_valid",
        ),
        CheckConstraint(
            "usefulness_rating IS NULL OR (usefulness_rating >= 1 AND usefulness_rating <= 5)",
            name="ck_req_clar_draft_rating_range",
        ),
        CheckConstraint("version >= 1", name="ck_req_clar_draft_version_pos"),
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
    service_type = Column(String(30), nullable=False)
    missing_fields_json = Column(Text, nullable=False, default="[]")
    conflict_items_json = Column(Text, nullable=False, default="[]")
    questions_json = Column(Text, nullable=False, default="[]")
    handover_summary_json = Column(Text, nullable=False, default="{}")

    final_questions_json = Column(Text, nullable=True)
    final_handover_summary = Column(Text, nullable=True)

    review_status = Column(
        String(20), nullable=False, default="DRAFT", index=True
    )
    usefulness_rating = Column(Integer, nullable=True)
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
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
