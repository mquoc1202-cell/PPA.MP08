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
    UniqueConstraint,
)
from src.core.database import Base


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CatalogCategory(str, enum.Enum):
    SERVICE_TYPE = "SERVICE_TYPE"
    VEHICLE_TYPE = "VEHICLE_TYPE"
    CARGO_UNIT = "CARGO_UNIT"


class CatalogStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class CatalogAuditAction(str, enum.Enum):
    CREATED = "CREATED"
    UPDATED = "UPDATED"
    DEACTIVATED = "DEACTIVATED"
    REACTIVATED = "REACTIVATED"
    FACILITY_UPDATED = "FACILITY_UPDATED"


class SharedCatalogItem(Base):
    """Shared master catalog item (ADM-03): SERVICE_TYPE, VEHICLE_TYPE, CARGO_UNIT."""

    __tablename__ = "shared_catalog_items"
    __table_args__ = (
        UniqueConstraint("category", "code", name="uq_shared_catalog_category_code"),
        CheckConstraint(
            "category IN ('SERVICE_TYPE', 'VEHICLE_TYPE', 'CARGO_UNIT')",
            name="ck_shared_catalog_category",
        ),
        CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_shared_catalog_status"),
        CheckConstraint("length(code) >= 1", name="ck_shared_catalog_code_len"),
        CheckConstraint("length(name) >= 1", name="ck_shared_catalog_name_len"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    category = Column(String(30), nullable=False, index=True)
    code = Column(String(30), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    description = Column(String(500), nullable=True)
    status = Column(String(20), nullable=False, default=CatalogStatus.ACTIVE.value)
    is_system_locked = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow_naive)
    updated_at = Column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)


class SharedFacilityConfig(Base):
    """Shared transshipment warehouse & company contact config (ADM-03)."""

    __tablename__ = "shared_facility_configs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    facility_code = Column(String(30), nullable=False, unique=True, index=True)
    facility_name = Column(String(200), nullable=False)
    address = Column(String(300), nullable=False)
    contact_phone = Column(String(20), nullable=False)
    contact_email = Column(String(120), nullable=True)
    notes = Column(String(1000), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow_naive, onupdate=utcnow_naive)


class CatalogAuditLog(Base):
    """Immutable BR-17 audit trail for shared catalog & facility changes (ADM-03)."""

    __tablename__ = "catalog_audit_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    target_type = Column(String(30), nullable=False)
    target_code = Column(String(50), nullable=False, index=True)
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(40), nullable=False, index=True)
    before_value = Column(String(500), nullable=True)
    after_value = Column(String(500), nullable=True)
    reason = Column(String(500), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow_naive, index=True)
