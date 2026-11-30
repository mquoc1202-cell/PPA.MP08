import enum
from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship
from src.core.database import Base


class ContentAuditAction(str, enum.Enum):
    CREATED = "CREATED"
    UPDATED = "UPDATED"
    PUBLISHED = "PUBLISHED"
    HIDDEN = "HIDDEN"
    SET_DRAFT = "SET_DRAFT"


class PublicContentAuditLog(Base):
    """
    Immutable audit log for PUB-05 CMS content operations (BR-17).
    Canonical constraints cited from data-model.md:
    - PublicContentAuditLog.id: Integer PK, Auto-increment
    - PublicContentAuditLog.public_content_id: Integer FK -> public_contents.id (ON DELETE CASCADE), NOT NULL, INDEX
    - PublicContentAuditLog.action: String(20), NOT NULL, CHECK IN ('CREATED', 'UPDATED', 'PUBLISHED', 'HIDDEN', 'SET_DRAFT')
    - PublicContentAuditLog.previous_status: String(20), NULLABLE, CHECK IN ('DRAFT', 'PUBLISHED', 'HIDDEN')
    - PublicContentAuditLog.new_status: String(20), NOT NULL, CHECK IN ('DRAFT', 'PUBLISHED', 'HIDDEN')
    - PublicContentAuditLog.actor_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - PublicContentAuditLog.actor_username: String(50), NOT NULL, length 1..50
    - PublicContentAuditLog.change_summary: String(500), NULLABLE
    - PublicContentAuditLog.created_at: DateTime, NOT NULL, UTC, INDEX
    """

    __tablename__ = "public_content_audit_logs"
    __table_args__ = (
        CheckConstraint(
            "action IN ('CREATED', 'UPDATED', 'PUBLISHED', 'HIDDEN', 'SET_DRAFT')",
            name="ck_public_content_audit_action_valid",
        ),
        CheckConstraint(
            "previous_status IS NULL OR previous_status IN ('DRAFT', 'PUBLISHED', 'HIDDEN')",
            name="ck_public_content_audit_prev_status_valid",
        ),
        CheckConstraint(
            "new_status IN ('DRAFT', 'PUBLISHED', 'HIDDEN')",
            name="ck_public_content_audit_new_status_valid",
        ),
        CheckConstraint(
            "length(actor_username) >= 1 AND length(actor_username) <= 50",
            name="ck_public_content_audit_actor_len",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    public_content_id = Column(
        Integer,
        ForeignKey("public_contents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action = Column(String(20), nullable=False)
    previous_status = Column(String(20), nullable=True)
    new_status = Column(String(20), nullable=False)
    actor_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_username = Column(String(50), nullable=False)
    change_summary = Column(String(500), nullable=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)

    public_content = relationship("PublicContent", backref="audit_logs")
