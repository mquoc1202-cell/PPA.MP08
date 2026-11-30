import enum
from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from src.core.database import Base


class CompletionExceptionCategory(str, enum.Enum):
    ODO_ERROR = "ODO_ERROR"
    CONDITION_MISMATCH = "CONDITION_MISMATCH"
    BILLING_DISCREPANCY = "BILLING_DISCREPANCY"
    MISSING_DOCUMENT = "MISSING_DOCUMENT"
    OTHER = "OTHER"


class CompletionExceptionStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class CompletionExceptionAuditAction(str, enum.Enum):
    EXCEPTION_CREATED = "EXCEPTION_CREATED"
    EXCEPTION_APPROVED = "EXCEPTION_APPROVED"
    EXCEPTION_REJECTED = "EXCEPTION_REJECTED"


class RentalCompletionException(Base):
    """
    Post-COMPLETED exception amendment document requiring MGR review without reopening
    the immutable RNT-05 RentalRecord or modifying RNT-03/RNT-04 protocols.
    Canonical constraints cited from specs/026-rental-record-completion/data-model.md.
    """

    __tablename__ = "rental_completion_exceptions"
    __table_args__ = (
        CheckConstraint(
            "category IN ('ODO_ERROR', 'CONDITION_MISMATCH', 'BILLING_DISCREPANCY', 'MISSING_DOCUMENT', 'OTHER')",
            name="ck_rce_category_valid",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'REJECTED')",
            name="ck_rce_status_valid",
        ),
        CheckConstraint(
            "requested_by_role IN ('DSP', 'SAL')",
            name="ck_rce_requester_role_valid",
        ),
        CheckConstraint(
            "reference_amount_vnd IS NULL OR reference_amount_vnd >= 0",
            name="ck_rce_reference_amount_non_neg",
        ),
        CheckConstraint(
            "evidence_size_bytes IS NULL OR (evidence_size_bytes > 0 AND evidence_size_bytes <= 5242880)",
            name="ck_rce_evidence_size_nfr07",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    exception_code = Column(String(30), nullable=False, unique=True, index=True)
    rental_record_id = Column(
        Integer,
        ForeignKey("rental_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category = Column(String(40), nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(String(2000), nullable=False)
    proposed_resolution = Column(String(1000), nullable=False)
    reference_amount_vnd = Column(Integer, nullable=True)
    evidence_original_name = Column(String(255), nullable=True)
    evidence_stored_name = Column(String(200), nullable=True)
    evidence_content_type = Column(String(100), nullable=True)
    evidence_size_bytes = Column(Integer, nullable=True)
    status = Column(
        String(20),
        nullable=False,
        default=CompletionExceptionStatus.PENDING.value,
        index=True,
    )
    requested_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    requested_by_username = Column(String(50), nullable=False)
    requested_by_role = Column(String(20), nullable=False)
    requested_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_by_username = Column(String(50), nullable=True)
    review_notes = Column(String(1000), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    idempotency_key = Column(String(80), nullable=True, index=True)
    version = Column(Integer, nullable=False, default=1)

    rental_record = relationship("RentalRecord", back_populates="completion_exceptions")
    audit_logs = relationship(
        "RentalCompletionExceptionAuditLog",
        back_populates="exception",
        cascade="all, delete-orphan",
        order_by="RentalCompletionExceptionAuditLog.created_at.desc(), RentalCompletionExceptionAuditLog.id.desc()",
    )


class RentalCompletionExceptionAuditLog(Base):
    """Immutable BR-17 audit trail for post-COMPLETED exception amendments."""

    __tablename__ = "rental_completion_exception_audits"
    __table_args__ = (
        CheckConstraint(
            "action IN ('EXCEPTION_CREATED', 'EXCEPTION_APPROVED', 'EXCEPTION_REJECTED')",
            name="ck_rce_audit_action_valid",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    exception_id = Column(
        Integer,
        ForeignKey("rental_completion_exceptions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rental_record_id = Column(
        Integer,
        ForeignKey("rental_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action = Column(String(40), nullable=False)
    previous_status = Column(String(20), nullable=True)
    new_status = Column(String(20), nullable=False)
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_username = Column(String(50), nullable=False)
    actor_role = Column(String(20), nullable=False)
    notes = Column(String(1000), nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )

    exception = relationship("RentalCompletionException", back_populates="audit_logs")
