import enum
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
)

from src.core.database import Base


class AIExecutionStatus(str, enum.Enum):
    SUCCESS = "SUCCESS"
    FALLBACK = "FALLBACK"
    FAILED = "FAILED"
    DISABLED = "DISABLED"


class AIFeedbackStatus(str, enum.Enum):
    ACCEPTED = "ACCEPTED"
    EDITED = "EDITED"
    REJECTED = "REJECTED"


class AIInteractionLog(Base):
    """
    Immutable audit log for Stage 2 AI Gateway invocations (AI-NFR-01 / AI-NFR-04).
    Never stores raw secrets, API keys, or full sensitive personal data.
    """

    __tablename__ = "ai_interaction_logs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('SUCCESS', 'FALLBACK', 'FAILED', 'DISABLED')",
            name="ck_ai_log_status_valid",
        ),
        CheckConstraint(
            "feedback_status IS NULL OR feedback_status IN ('ACCEPTED', 'EDITED', 'REJECTED')",
            name="ck_ai_log_feedback_valid",
        ),
        CheckConstraint("latency_ms >= 0", name="ck_ai_log_latency_nonneg"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    interaction_code = Column(String(30), nullable=False, unique=True, index=True)
    use_case_code = Column(String(20), nullable=False, index=True)
    entity_type = Column(String(40), nullable=False, index=True)
    entity_code = Column(String(40), nullable=False, index=True)
    model_name = Column(String(80), nullable=False)
    pipeline_version = Column(String(40), nullable=False)
    used_fallback = Column(Boolean, nullable=False, default=False)
    status = Column(String(20), nullable=False, index=True)
    latency_ms = Column(Integer, nullable=False, default=0)
    input_summary = Column(String(500), nullable=False)
    error_code = Column(String(80), nullable=True)

    actor_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    actor_username = Column(String(50), nullable=False)

    feedback_status = Column(String(20), nullable=True, index=True)
    feedback_note = Column(String(500), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )
