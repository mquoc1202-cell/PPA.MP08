from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class KnowledgeDocumentCreateInput(BaseModel):
    doc_code: str = Field(..., min_length=2, max_length=40)
    title: str = Field(..., min_length=2, max_length=250)
    doc_type: Literal["POLICY", "SOP", "TEMPLATE", "FAQ", "PROFILE"]
    version: str = Field(default="1.0", max_length=20)
    status: Literal["ACTIVE", "SUPERSEDED"] = "ACTIVE"
    effective_date: Optional[str] = Field(default=None, max_length=20)
    subsystem: Literal[
        "SALES", "FREIGHT", "RENTAL", "WAREHOUSE", "FINANCE", "ADMIN", "GENERAL"
    ] = "GENERAL"
    classification: str = Field(default="INTERNAL", max_length=30)
    allowed_roles: List[str] = Field(
        default_factory=lambda: ["SAL", "DSP", "WHS", "FIN", "MGR", "ADM"]
    )
    srs_refs: Optional[str] = Field(default=None, max_length=200)
    content_markdown: str = Field(..., min_length=10)


class KnowledgeDocumentResponse(BaseModel):
    id: int
    doc_code: str
    title: str
    doc_type: str
    version: str
    status: str
    effective_date: Optional[str] = None
    subsystem: str
    allowed_roles: List[str]
    chunk_count: int


class KnowledgeAskInput(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=10)


class KnowledgeCitationItem(BaseModel):
    chunk_id: int
    doc_code: str
    title: str
    doc_type: str
    version: str
    status: str
    section_path: str
    excerpt: str
    score: float = 0.0


class KnowledgeChunkDetailResponse(BaseModel):
    chunk_id: int
    doc_code: str
    title: str
    doc_type: str
    version: str
    status: str
    effective_date: Optional[str] = None
    subsystem: str
    section_path: str
    content: str
    srs_refs: Optional[str] = None


class KnowledgeAskResponse(BaseModel):
    turn_id: int
    question: str
    insufficient_evidence: bool
    policy_rule: Optional[str] = None
    sop_steps: Optional[str] = None
    templates: List[str] = Field(default_factory=list)
    missing_info: List[str] = Field(default_factory=list)
    conflict_notice: Optional[str] = None
    citations: List[KnowledgeCitationItem] = Field(default_factory=list)
    feedback_status: Optional[str] = None
    feedback_note: Optional[str] = None
    provider_source: str = "FALLBACK"
    created_at_display: Optional[str] = None


class KnowledgeFeedbackInput(BaseModel):
    feedback_status: Literal["CORRECT", "INCORRECT", "INCOMPLETE"]
    feedback_note: Optional[str] = Field(default=None, max_length=500)


class KnowledgeMetricsResponse(BaseModel):
    total_turns: int
    insufficient_evidence_count: int
    correct_count: int
    incorrect_count: int
    incomplete_count: int
    unrated_count: int
    accuracy_rate: float
    active_document_count: int
    total_chunk_count: int
