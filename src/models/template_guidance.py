from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text

from src.core.database import Base


class TemplateGuidanceProfile(Base):
    """
    OKA-02 Template & SOP Situation Guidance Profile.
    Links to a specific KnowledgeDocument version and stores structured
    preparation fields grouped into SYSTEM, USER_INPUT, and APPROVAL_REQUIRED.
    """

    __tablename__ = "template_guidance_profiles"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    document_id = Column(
        Integer,
        ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    template_code = Column(String(40), nullable=False, index=True)
    situation_summary = Column(String(500), nullable=False)
    guidance_steps_json = Column(Text, nullable=False, default="[]")
    fields_json = Column(Text, nullable=False, default="[]")
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )
