from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from src.core.database import Base


class QuoteFeedback(Base):
    """
    Immutable customer feedback and evidence attachment record for SAL-05 (BR-04 / NFR-07 / BR-17).
    Canonical constraints cited from data-model.md:
    - QuoteFeedback.quote_id: Integer FK -> quotes.id (ON DELETE CASCADE), UNIQUE, NOT NULL, INDEX
    - QuoteFeedback.outcome: String(20), NOT NULL, CHECK IN ('ACCEPTED', 'REJECTED')
    - QuoteFeedback.contact_channel: String(20), NOT NULL, CHECK IN ('PHONE', 'EMAIL', 'MEETING', 'OTHER')
    - QuoteFeedback.actual_feedback_at: DateTime, NOT NULL, UTC naive
    - QuoteFeedback.feedback_content: String(2000), NULLABLE
    - QuoteFeedback.evidence_original_name: String(255), NULLABLE
    - QuoteFeedback.evidence_stored_name: String(120), NULLABLE
    - QuoteFeedback.evidence_content_type: String(100), NULLABLE
    - QuoteFeedback.evidence_size_bytes: Integer, NULLABLE, CHECK NULL OR 1..5242880 (5 MB NFR-07)
    - QuoteFeedback.recorded_by_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - QuoteFeedback.recorded_by_username: String(50), NOT NULL, length 1..50
    - QuoteFeedback.created_at: DateTime, NOT NULL, UTC naive, INDEX
    """

    __tablename__ = "quote_feedbacks"
    __table_args__ = (
        CheckConstraint("outcome IN ('ACCEPTED', 'REJECTED')", name="ck_quote_fb_outcome_valid"),
        CheckConstraint(
            "contact_channel IN ('PHONE', 'EMAIL', 'MEETING', 'OTHER')",
            name="ck_quote_fb_channel_valid",
        ),
        CheckConstraint(
            "evidence_size_bytes IS NULL OR (evidence_size_bytes >= 1 AND evidence_size_bytes <= 5242880)",
            name="ck_quote_fb_file_size",
        ),
        CheckConstraint(
            "length(recorded_by_username) >= 1 AND length(recorded_by_username) <= 50",
            name="ck_quote_fb_actor_len",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    quote_id = Column(
        Integer,
        ForeignKey("quotes.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    outcome = Column(String(20), nullable=False)
    contact_channel = Column(String(20), nullable=False)
    actual_feedback_at = Column(DateTime, nullable=False)
    feedback_content = Column(String(2000), nullable=True)
    evidence_original_name = Column(String(255), nullable=True)
    evidence_stored_name = Column(String(120), nullable=True)
    evidence_content_type = Column(String(100), nullable=True)
    evidence_size_bytes = Column(Integer, nullable=True)
    recorded_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recorded_by_username = Column(String(50), nullable=False)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )

    quote = relationship("Quote", back_populates="feedback")
