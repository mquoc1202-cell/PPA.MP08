from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.ai_oka01 import (
    KnowledgeAskInput,
    KnowledgeAskResponse,
    KnowledgeChunkDetailResponse,
    KnowledgeDocumentCreateInput,
    KnowledgeDocumentResponse,
    KnowledgeFeedbackInput,
    KnowledgeMetricsResponse,
)
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.services.oka01_knowledge_service import OKA01KnowledgeService

router = APIRouter(prefix="/ai/oka-01", tags=["AI OKA-01 Knowledge Assistant"])

_ALL_ROLES = [
    UserRole.SAL.value,
    UserRole.DSP.value,
    UserRole.WHS.value,
    UserRole.FIN.value,
    UserRole.MGR.value,
    UserRole.ADM.value,
]


@router.post(
    "/ask",
    response_model=ApiResponse[KnowledgeAskResponse],
    summary="Hỏi đáp tri thức nghiệp vụ theo vai trò có trích dẫn (OKA-01)",
)
def ask_knowledge_api(
    payload: KnowledgeAskInput,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    res = OKA01KnowledgeService(db).ask_question(
        question=payload.question,
        user_id=current_user.id,
        username=current_user.username,
        user_role=current_user.role,
        top_k=payload.top_k,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.get(
    "/chunks/{chunk_id}",
    response_model=ApiResponse[KnowledgeChunkDetailResponse],
    summary="Mở xem đúng đoạn nguồn được trích dẫn (kiểm tra quyền đọc)",
)
def get_knowledge_chunk_api(
    chunk_id: int,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    res = OKA01KnowledgeService(db).get_chunk_detail(
        chunk_id=chunk_id,
        user_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.post(
    "/turns/{turn_id}/feedback",
    response_model=ApiResponse[KnowledgeAskResponse],
    summary="Gửi phản hồi Đúng / Sai / Thiếu cho câu trả lời OKA-01",
)
def submit_knowledge_feedback_api(
    turn_id: int,
    payload: KnowledgeFeedbackInput,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    res = OKA01KnowledgeService(db).submit_feedback(
        turn_id=turn_id,
        feedback_status=payload.feedback_status,
        feedback_note=payload.feedback_note,
        actor_user_id=current_user.id,
        actor_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.post(
    "/documents",
    response_model=ApiResponse[KnowledgeDocumentResponse],
    summary="Nạp tài liệu tri thức mới vào kho Business_Documents (MGR / ADM)",
)
def ingest_knowledge_document_api(
    payload: KnowledgeDocumentCreateInput,
    current_user: UserSession = Depends(
        require_role([UserRole.MGR.value, UserRole.ADM.value])
    ),
    db: Session = Depends(get_db),
):
    res = OKA01KnowledgeService(db).ingest_document(
        payload,
        actor_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.get(
    "/metrics",
    response_model=ApiResponse[KnowledgeMetricsResponse],
    summary="Thống kê chất lượng hỏi đáp tri thức OKA-01 (MGR / ADM)",
)
def get_oka01_metrics_api(
    current_user: UserSession = Depends(
        require_role([UserRole.MGR.value, UserRole.ADM.value])
    ),
    db: Session = Depends(get_db),
):
    res = OKA01KnowledgeService(db).get_metrics(actor_role=current_user.role)
    return ApiResponse(success=True, data=res, error=None, meta={})
