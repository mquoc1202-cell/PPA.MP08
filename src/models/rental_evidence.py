import enum
from datetime import datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from src.core.database import Base


class RentalEvidenceStage(str, enum.Enum):
    HANDOVER = "HANDOVER"
    RETURN = "RETURN"
    IDENTITY_VERIFICATION = "IDENTITY_VERIFICATION"


class RentalEvidence(Base):
    """
    Immutable RNT-03/RNT-04 evidence attachment on a RentalRecord (NFR-07 <= 5MB PDF/JPG/PNG).
    """

    __tablename__ = "rental_evidences"
    __table_args__ = (
        CheckConstraint(
            "stage IN ('HANDOVER', 'RETURN', 'IDENTITY_VERIFICATION')",
            name="ck_rental_evidence_stage_valid",
        ),
        CheckConstraint(
            "file_size_bytes > 0 AND file_size_bytes <= 5242880",
            name="ck_rental_evidence_size_nfr07",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    rental_record_id = Column(
        Integer,
        ForeignKey("rental_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stage = Column(String(30), nullable=False, default=RentalEvidenceStage.HANDOVER.value)
    file_path = Column(String(500), nullable=False)
    file_name = Column(String(255), nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    mime_type = Column(String(100), nullable=False)
    is_identity_copy = Column(Boolean, nullable=False, default=False)
    retention_expires_at = Column(DateTime, nullable=True)
    uploaded_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    uploaded_by_username = Column(String(50), nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    rental_record = relationship("RentalRecord", back_populates="evidences")
    uploaded_by = relationship("User", foreign_keys=[uploaded_by_user_id])
