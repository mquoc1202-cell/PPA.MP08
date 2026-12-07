from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)

from src.core.database import Base


class IdpDocumentJob(Base):
    """
    IDP-01 Intelligent Document Processing Job.
    Preserves original uploaded file (PDF/JPG/PNG) separately from extracted
    and reviewed fields, with bounded retry and optimistic locking.
    """

    __tablename__ = "idp_document_jobs"
    __table_args__ = (
        CheckConstraint(
            "file_size_bytes > 0 AND file_size_bytes <= 5242880",
            name="ck_idp_job_file_size",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'EXTRACTED', 'FAILED', 'CONFIRMED', 'CORRECTED', 'REJECTED')",
            name="ck_idp_job_status_valid",
        ),
        CheckConstraint(
            "retry_count >= 0 AND retry_count <= 3",
            name="ck_idp_job_retry_bounds",
        ),
        CheckConstraint(
            "doc_type IN ('QUOTE_APPROVAL', 'POD_DELIVERY', 'RENTAL_HANDOVER', 'WAREHOUSE_DOC', 'PAYMENT_RECEIPT', 'INCIDENT_REPORT', 'UNKNOWN')",
            name="ck_idp_job_doc_type_valid",
        ),
        CheckConstraint("version >= 1", name="ck_idp_job_version_pos"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    job_code = Column(String(40), nullable=False, unique=True, index=True)
    ai_interaction_id = Column(
        Integer,
        ForeignKey("ai_interaction_logs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    original_filename = Column(String(255), nullable=False)
    storage_path = Column(String(500), nullable=False)
    mime_type = Column(String(80), nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    file_sha256 = Column(String(64), nullable=False)
    pipeline_version = Column(String(40), nullable=False, default="idp01-v1.0")

    status = Column(String(20), nullable=False, default="PENDING", index=True)
    retry_count = Column(Integer, nullable=False, default=0)
    doc_type = Column(String(30), nullable=False, default="UNKNOWN", index=True)
    classification_confidence = Column(Float, nullable=False, default=0.0)

    extracted_fields_json = Column(Text, nullable=False, default="[]")
    reviewed_fields_json = Column(Text, nullable=True)
    warnings_json = Column(Text, nullable=False, default="[]")
    needs_manual_review = Column(Boolean, nullable=False, default=False)
    error_message = Column(String(500), nullable=True)

    uploaded_by_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    uploaded_by_username = Column(String(50), nullable=False)
    reviewed_by_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_by_username = Column(String(50), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    version = Column(Integer, nullable=False, default=1)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )


class IdpFieldEditHistory(Base):
    """
    IDP-01 Separate Field Edit Audit History (never overwrites original extracted fields).
    """

    __tablename__ = "idp_field_edit_histories"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    job_id = Column(
        Integer,
        ForeignKey("idp_document_jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    field_name = Column(String(60), nullable=False)
    old_value = Column(String(500), nullable=True)
    new_value = Column(String(500), nullable=True)
    edited_by_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    edited_by_username = Column(String(50), nullable=False)
    edited_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )


class IdpValidationResult(Base):
    """
    IDP-02 Document Completeness & Consistency Validation Result.
    Stores deterministic comparison findings (BLOCKING / WARNING / INFO)
    with explicit rule_code and two-sided values (extracted vs system).
    """

    __tablename__ = "idp_validation_results"
    __table_args__ = (
        CheckConstraint(
            "target_entity_type IN ('ORDER', 'TRIP', 'WAREHOUSE_LOT')",
            name="ck_idp_val_target_type_valid",
        ),
        CheckConstraint(
            "overall_status IN ('PASSED', 'WARNING', 'BLOCKED')",
            name="ck_idp_val_status_valid",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    job_id = Column(
        Integer,
        ForeignKey("idp_document_jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ai_interaction_id = Column(
        Integer,
        ForeignKey("ai_interaction_logs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    target_entity_type = Column(String(30), nullable=False)
    target_entity_code = Column(String(50), nullable=False, index=True)
    overall_status = Column(String(20), nullable=False, index=True)
    blocking_count = Column(Integer, nullable=False, default=0)
    warning_count = Column(Integer, nullable=False, default=0)
    info_count = Column(Integer, nullable=False, default=0)
    findings_json = Column(Text, nullable=False, default="[]")
    validated_by_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    validated_by_username = Column(String(50), nullable=False)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )


class IdpIncidentSummary(Base):
    """
    IDP-04 Document & Incident Summary (5 parts, neutral, grounded metrics).
    Allows user edit before saving as an internal note with optimistic lock version.
    """

    __tablename__ = "idp_incident_summaries"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'SAVED_NOTE')",
            name="ck_idp_sum_status_valid",
        ),
        CheckConstraint("version >= 1", name="ck_idp_sum_version_pos"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    job_id = Column(
        Integer,
        ForeignKey("idp_document_jobs.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    trip_issue_id = Column(
        Integer,
        ForeignKey("trip_issues.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    ai_interaction_id = Column(
        Integer,
        ForeignKey("ai_interaction_logs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    summary_json = Column(Text, nullable=False, default="{}")
    final_summary_text = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="DRAFT", index=True)
    created_by_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_by_username = Column(String(50), nullable=False)
    saved_by_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    saved_by_username = Column(String(50), nullable=True)
    saved_at = Column(DateTime, nullable=True)
    version = Column(Integer, nullable=False, default=1)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )
