import enum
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


class DuplicateDecisionStatus(str, enum.Enum):
    PENDING = "PENDING"
    CONFIRMED_DUPLICATE = "CONFIRMED_DUPLICATE"
    LINKED_FOLLOWUP = "LINKED_FOLLOWUP"
    NOT_DUPLICATE = "NOT_DUPLICATE"


class DuplicateCheckCandidate(Base):
    """
    Candidate duplicate/related ServiceRequest suggested by SRI-02.
    Never auto-merges requests or customers; requires SAL decision (A1).
    """

    __tablename__ = "duplicate_check_candidates"
    __table_args__ = (
        CheckConstraint(
            "decision_status IN ('PENDING', 'CONFIRMED_DUPLICATE', 'LINKED_FOLLOWUP', 'NOT_DUPLICATE')",
            name="ck_dup_cand_decision_valid",
        ),
        CheckConstraint(
            "similarity_score >= 0.0 AND similarity_score <= 1.0",
            name="ck_dup_cand_score_range",
        ),
        CheckConstraint("version >= 1", name="ck_dup_cand_version_pos"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    source_request_id = Column(
        Integer,
        ForeignKey("service_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    candidate_request_id = Column(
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
    similarity_score = Column(Float, nullable=False)
    match_reasons_json = Column(Text, nullable=False, default="[]")

    decision_status = Column(
        String(30),
        nullable=False,
        default=DuplicateDecisionStatus.PENDING.value,
        index=True,
    )
    decision_note = Column(String(500), nullable=True)
    decided_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    decided_by_username = Column(String(50), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    version = Column(Integer, nullable=False, default=1)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )
