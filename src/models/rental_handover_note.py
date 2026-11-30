import enum
from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from src.core.database import Base


class RentalNoteStage(str, enum.Enum):
    HANDOVER = "HANDOVER"
    RETURN = "RETURN"


class RentalHandoverNote(Base):
    """
    Append-only addendum note attached to a confirmed rental handover/return protocol.
    Preserves immutability of original handover fields while allowing traced additions by DSP.
    """

    __tablename__ = "rental_handover_notes"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    rental_record_id = Column(
        Integer,
        ForeignKey("rental_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stage = Column(String(20), nullable=False, default=RentalNoteStage.HANDOVER.value)
    note = Column(String(2000), nullable=False)
    author_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    author_username = Column(String(50), nullable=False)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    rental_record = relationship("RentalRecord", back_populates="handover_notes")
    author = relationship("User", foreign_keys=[author_user_id])
