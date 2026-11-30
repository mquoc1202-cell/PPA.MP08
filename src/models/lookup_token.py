import enum
from datetime import datetime, timezone
from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.orm import relationship
from src.core.database import Base


class LookupTokenStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    REVOKED = "REVOKED"


class LookupTokenAction(str, enum.Enum):
    ISSUED = "ISSUED"
    REVOKED = "REVOKED"
    REISSUED = "REISSUED"


class RequestLookupToken(Base):
    """
    SQLAlchemy Model for RequestLookupToken (PUB-03 / NFR-03).
    Stores ONLY the one-way SHA-256 hash of a >= 128-bit random lookup token.
    Canonical constraints cited from data-model.md:
    - RequestLookupToken.id: Integer PK, Auto-increment
    - RequestLookupToken.service_request_id: Integer FK -> service_requests.id (ON DELETE CASCADE), NOT NULL, INDEX
    - RequestLookupToken.token_hash: String(64), NOT NULL, UNIQUE, INDEX
    - RequestLookupToken.status: String(20), NOT NULL, DEFAULT 'ACTIVE', CHECK IN ('ACTIVE', 'REVOKED')
    - RequestLookupToken.issued_at: DateTime, NOT NULL, UTC
    - RequestLookupToken.revoked_at: DateTime, NULLABLE, UTC
    - RequestLookupToken.issued_by_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    """

    __tablename__ = "request_lookup_tokens"
    __table_args__ = (
        CheckConstraint(
            "status IN ('ACTIVE', 'REVOKED')",
            name="ck_request_lookup_token_status_valid",
        ),
        CheckConstraint(
            "length(token_hash) = 64",
            name="ck_request_lookup_token_hash_len",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    service_request_id = Column(
        Integer,
        ForeignKey("service_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    status = Column(String(20), nullable=False, default=LookupTokenStatus.ACTIVE.value, index=True)
    issued_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    revoked_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    issued_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    service_request = relationship("ServiceRequest", backref="lookup_tokens")


class LookupTokenAuditLog(Base):
    """
    Immutable audit trail for lookup token issuance, revocation, and re-issuance (BR-17 / NFR-08).
    Canonical constraints cited from data-model.md:
    - LookupTokenAuditLog.id: Integer PK, Auto-increment
    - LookupTokenAuditLog.service_request_id: Integer FK -> service_requests.id (ON DELETE CASCADE), NOT NULL, INDEX
    - LookupTokenAuditLog.action: String(20), NOT NULL, CHECK IN ('ISSUED', 'REVOKED', 'REISSUED')
    - LookupTokenAuditLog.actor_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - LookupTokenAuditLog.actor_username: String(50), NOT NULL
    - LookupTokenAuditLog.reason: String(500), NULLABLE
    - LookupTokenAuditLog.created_at: DateTime, NOT NULL, UTC, INDEX
    """

    __tablename__ = "lookup_token_audit_logs"
    __table_args__ = (
        CheckConstraint(
            "action IN ('ISSUED', 'REVOKED', 'REISSUED')",
            name="ck_lookup_token_audit_action_valid",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    service_request_id = Column(
        Integer,
        ForeignKey("service_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action = Column(String(20), nullable=False)
    actor_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_username = Column(String(50), nullable=False)
    verification_method = Column(String(200), nullable=True)
    reason = Column(String(500), nullable=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)

    service_request = relationship("ServiceRequest", backref="token_audit_logs")
