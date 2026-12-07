from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)

from src.core.database import Base


class KnowledgeDocument(Base):
    """
    OKA-01 Business Knowledge Document metadata (Policy, SOP, Template, FAQ, Profile).
    Each version is stored as an immutable document row so chunks never mix versions.
    """

    __tablename__ = "knowledge_documents"
    __table_args__ = (
        CheckConstraint(
            "doc_type IN ('POLICY', 'SOP', 'TEMPLATE', 'FAQ', 'PROFILE')",
            name="ck_kdoc_type_valid",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'SUPERSEDED')",
            name="ck_kdoc_status_valid",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    doc_code = Column(String(40), nullable=False, index=True)
    title = Column(String(250), nullable=False)
    doc_type = Column(String(20), nullable=False, index=True)
    version = Column(String(20), nullable=False, default="1.0")
    status = Column(String(20), nullable=False, default="ACTIVE", index=True)
    effective_date = Column(String(20), nullable=True)
    subsystem = Column(String(30), nullable=False, default="GENERAL", index=True)
    classification = Column(String(30), nullable=False, default="INTERNAL")
    allowed_roles_json = Column(
        Text, nullable=False, default='["SAL","DSP","WHS","FIN","MGR","ADM"]'
    )
    srs_refs = Column(String(200), nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )


class KnowledgeChunk(Base):
    """
    OKA-01 Section/Paragraph chunk belonging strictly to a single KnowledgeDocument version.
    """

    __tablename__ = "knowledge_chunks"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    document_id = Column(
        Integer,
        ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_index = Column(Integer, nullable=False, default=0)
    section_path = Column(String(250), nullable=False)
    content = Column(Text, nullable=False)
    normalized_content = Column(Text, nullable=False)
    keywords = Column(String(500), nullable=True)


class KnowledgeQaTurn(Base):
    """
    OKA-01 Q&A Turn storing structured answer (Policy -> SOP -> Template),
    citations, insufficient_evidence flag, and user feedback (CORRECT/INCORRECT/INCOMPLETE).
    """

    __tablename__ = "knowledge_qa_turns"
    __table_args__ = (
        CheckConstraint(
            "feedback_status IS NULL OR feedback_status IN ('CORRECT', 'INCORRECT', 'INCOMPLETE')",
            name="ck_kqa_feedback_valid",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    ai_interaction_id = Column(
        Integer,
        ForeignKey("ai_interaction_logs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    username = Column(String(50), nullable=False)
    user_role = Column(String(20), nullable=False, index=True)
    question = Column(Text, nullable=False)
    insufficient_evidence = Column(Boolean, nullable=False, default=False)
    answer_json = Column(Text, nullable=False, default="{}")
    citations_json = Column(Text, nullable=False, default="[]")

    feedback_status = Column(String(20), nullable=True, index=True)
    feedback_note = Column(String(500), nullable=True)
    feedback_at = Column(DateTime, nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )
