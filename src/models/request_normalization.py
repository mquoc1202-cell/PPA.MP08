import enum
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


class NormalizationReviewStatus(str, enum.Enum):
    PENDING_REVIEW = "PENDING_REVIEW"
    ACCEPTED = "ACCEPTED"
    EDITED = "EDITED"
    REJECTED = "REJECTED"


class RequestNormalizationResult(Base):
    """
    Side-by-side Vietnamese normalization result for ServiceRequest (SRI-01).
    Preserves original customer-provided text untouched and enforces A1 human review.
    """

    __tablename__ = "request_normalization_results"
    __table_args__ = (
        CheckConstraint(
            "review_status IN ('PENDING_REVIEW', 'ACCEPTED', 'EDITED', 'REJECTED')",
            name="ck_req_norm_review_status_valid",
        ),
        CheckConstraint("version >= 1", name="ck_req_norm_version_pos"),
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
    original_text = Column(Text, nullable=False)
    normalized_text = Column(Text, nullable=False)
    changes_json = Column(Text, nullable=False, default="[]")
    warnings_json = Column(Text, nullable=False, default="[]")

    review_status = Column(
        String(20),
        nullable=False,
        default=NormalizationReviewStatus.PENDING_REVIEW.value,
        index=True,
    )
    final_text = Column(Text, nullable=True)
    review_note = Column(String(500), nullable=True)
    reviewed_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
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
