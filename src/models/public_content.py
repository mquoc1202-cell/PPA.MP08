import enum
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, DateTime, CheckConstraint
from src.core.database import Base


class PublicPageType(str, enum.Enum):
    HOME = "HOME"
    ABOUT = "ABOUT"
    SERVICE = "SERVICE"
    FLEET_REF = "FLEET_REF"
    WAREHOUSE_REF = "WAREHOUSE_REF"
    PROCESS = "PROCESS"
    FAQ = "FAQ"
    CONTACT = "CONTACT"
    CUSTOM = "CUSTOM"


class PublishStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    HIDDEN = "HIDDEN"


class PublicServiceCode(str, enum.Enum):
    FREIGHT = "FREIGHT"
    RENTAL = "RENTAL"
    WAREHOUSE = "WAREHOUSE"


class PublicContent(Base):
    """
    SQLAlchemy Model for Public Website Content (PUB-01 / PUB-05).
    Canonical constraints cited from data-model.md:
    - PublicContent.id: Integer PK, Auto-increment
    - PublicContent.slug: String(120), NOT NULL, UNIQUE, INDEX
    - PublicContent.page_type: String(30), NOT NULL, CHECK IN allowed page types
    - PublicContent.service_code: String(20), NULLABLE, CHECK IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')
    - PublicContent.title: String(200), NOT NULL
    - PublicContent.summary: String(500), NULLABLE
    - PublicContent.body_html: Text, NOT NULL
    - PublicContent.reference_price_note: String(500), NULLABLE
    - PublicContent.metadata_json: Text, NULLABLE
    - PublicContent.status: String(20), NOT NULL, DEFAULT 'DRAFT', CHECK IN ('DRAFT', 'PUBLISHED', 'HIDDEN')
    - PublicContent.sort_order: Integer, NOT NULL, DEFAULT 0
    - PublicContent.updated_by: String(50), NULLABLE (internal-only audit field; excluded from public DTOs)
    - PublicContent.created_at: DateTime, NOT NULL, UTC
    - PublicContent.updated_at: DateTime, NOT NULL, UTC
    """

    __tablename__ = "public_contents"
    __table_args__ = (
        CheckConstraint(
            "page_type IN ('HOME', 'ABOUT', 'SERVICE', 'FLEET_REF', 'WAREHOUSE_REF', 'PROCESS', 'FAQ', 'CONTACT', 'CUSTOM')",
            name="ck_public_content_page_type_valid",
        ),
        CheckConstraint(
            "service_code IS NULL OR service_code IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')",
            name="ck_public_content_service_code_valid",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'HIDDEN')",
            name="ck_public_content_status_valid",
        ),
        CheckConstraint("length(title) >= 1 AND length(title) <= 200", name="ck_public_content_title_len"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    slug = Column(String(120), nullable=False, unique=True, index=True)
    page_type = Column(String(30), nullable=False, index=True)
    service_code = Column(String(20), nullable=True, index=True)
    title = Column(String(200), nullable=False)
    summary = Column(String(500), nullable=True)
    body_html = Column(Text, nullable=False)
    reference_price_note = Column(String(500), nullable=True)
    metadata_json = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default=PublishStatus.DRAFT.value, index=True)
    sort_order = Column(Integer, nullable=False, default=0)
    updated_by = Column(String(50), nullable=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
