from typing import Optional

from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import (
    BusinessRuleViolationError,
    EntityNotFoundError,
    PermissionDeniedError,
)
from src.core.security import apply_no_cache_headers, require_role
from src.core.templates import templates
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.services.oka01_knowledge_service import OKA01KnowledgeService

router = APIRouter(tags=["OKA-01 Knowledge Assistant Web"])

_ALL_ROLES = [
    UserRole.SAL.value,
    UserRole.DSP.value,
    UserRole.WHS.value,
    UserRole.FIN.value,
    UserRole.MGR.value,
    UserRole.ADM.value,
]


def _render_knowledge_page(
    request: Request,
    *,
    db: Session,
    current_user: UserSession,
    latest_answer=None,
    selected_chunk=None,
    question_value: str = "",
    success_message: Optional[str] = None,
    error_message: Optional[str] = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    svc = OKA01KnowledgeService(db)
    svc.ensure_default_corpus_seeded()
    recent_turns = svc.list_recent_turns_for_user(current_user.id)
    if latest_answer is None and recent_turns:
        latest_answer = recent_turns[0]
    resp = templates.TemplateResponse(
        request=request,
        name="knowledge/index.html",
        context={
            "active_tab": "knowledge",
            "current_user": current_user,
            "latest_answer": latest_answer,
            "recent_turns": recent_turns,
            "selected_chunk": selected_chunk,
            "question_value": question_value,
            "success_message": success_message,
            "error_message": error_message,
        },
        status_code=status_code,
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/knowledge", response_class=HTMLResponse)
def knowledge_home_page(
    request: Request,
    chunk_id: Optional[int] = Query(default=None),
    fb_saved: Optional[str] = Query(default=None),
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    svc = OKA01KnowledgeService(db)
    selected_chunk = None
    err_msg = None
    if chunk_id is not None:
        try:
            selected_chunk = svc.get_chunk_detail(
                chunk_id=chunk_id, user_role=current_user.role
            )
        except (EntityNotFoundError, PermissionDeniedError) as exc:
            err_msg = exc.message

    success_msg = "Đã ghi nhận phản hồi chất lượng câu trả lời." if fb_saved == "1" else None
    return _render_knowledge_page(
        request,
        db=db,
        current_user=current_user,
        selected_chunk=selected_chunk,
        success_message=success_msg,
        error_message=err_msg,
    )


@router.post("/knowledge/ask", response_class=HTMLResponse)
def knowledge_ask_submit(
    request: Request,
    question: str = Form(default=""),
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    svc = OKA01KnowledgeService(db)
    try:
        ans = svc.ask_question(
            question=question,
            user_id=current_user.id,
            username=current_user.username,
            user_role=current_user.role,
        )
    except (BusinessRuleViolationError, PermissionDeniedError) as exc:
        return _render_knowledge_page(
            request,
            db=db,
            current_user=current_user,
            question_value=question,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return _render_knowledge_page(
        request,
        db=db,
        current_user=current_user,
        latest_answer=ans,
        question_value=question,
    )


@router.post("/knowledge/turns/{turn_id}/feedback", response_class=HTMLResponse)
def knowledge_feedback_submit(
    request: Request,
    turn_id: int,
    feedback_status: str = Form(...),
    feedback_note: str = Form(default=""),
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    svc = OKA01KnowledgeService(db)
    try:
        svc.submit_feedback(
            turn_id=turn_id,
            feedback_status=feedback_status,
            feedback_note=feedback_note.strip() or None,
            actor_user_id=current_user.id,
            actor_role=current_user.role,
        )
    except (EntityNotFoundError, PermissionDeniedError) as exc:
        return _render_knowledge_page(
            request,
            db=db,
            current_user=current_user,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(
        url="/knowledge?fb_saved=1", status_code=status.HTTP_303_SEE_OTHER
    )


@router.get("/knowledge/templates", response_class=HTMLResponse)
def knowledge_templates_page(
    request: Request,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    from src.services.oka02_template_service import OKA02TemplateService

    OKA02TemplateService(db).ensure_default_templates_seeded()
    resp = templates.TemplateResponse(
        request=request,
        name="knowledge/templates.html",
        context={
            "active_tab": "knowledge",
            "current_user": current_user,
            "situation_value": "",
            "result": None,
            "detail": None,
            "error_message": None,
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/knowledge/templates", response_class=HTMLResponse)
def knowledge_templates_search_submit(
    request: Request,
    situation: str = Form(default=""),
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    from src.services.oka02_template_service import OKA02TemplateService

    svc = OKA02TemplateService(db)
    err_msg = None
    result = None
    status_code = status.HTTP_200_OK
    try:
        result = svc.recommend_templates(
            situation=situation,
            user_id=current_user.id,
            username=current_user.username,
            user_role=current_user.role,
        )
    except (BusinessRuleViolationError, PermissionDeniedError) as exc:
        err_msg = exc.message
        status_code = status.HTTP_400_BAD_REQUEST

    resp = templates.TemplateResponse(
        request=request,
        name="knowledge/templates.html",
        context={
            "active_tab": "knowledge",
            "current_user": current_user,
            "situation_value": situation,
            "result": result,
            "detail": None,
            "error_message": err_msg,
        },
        status_code=status_code,
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/knowledge/templates/{doc_id}", response_class=HTMLResponse)
def knowledge_template_detail_page(
    request: Request,
    doc_id: int,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    from src.services.oka02_template_service import OKA02TemplateService

    svc = OKA02TemplateService(db)
    detail = None
    err_msg = None
    status_code = status.HTTP_200_OK
    try:
        detail = svc.get_template_detail(doc_id=doc_id, user_role=current_user.role)
    except (EntityNotFoundError, PermissionDeniedError) as exc:
        err_msg = exc.message
        status_code = status.HTTP_403_FORBIDDEN if isinstance(exc, PermissionDeniedError) else status.HTTP_404_NOT_FOUND

    resp = templates.TemplateResponse(
        request=request,
        name="knowledge/templates.html",
        context={
            "active_tab": "knowledge",
            "current_user": current_user,
            "situation_value": "",
            "result": None,
            "detail": detail,
            "error_message": err_msg,
        },
        status_code=status_code,
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/knowledge/context", response_class=HTMLResponse)
def knowledge_context_page(
    request: Request,
    entity_type: str = Query(default="ORDER"),
    entity_code: str = Query(default=""),
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    resp = templates.TemplateResponse(
        request=request,
        name="knowledge/context.html",
        context={
            "active_tab": "knowledge",
            "current_user": current_user,
            "entity_type": entity_type,
            "entity_code": entity_code,
            "expected_status": "",
            "result": None,
            "error_message": None,
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/knowledge/context", response_class=HTMLResponse)
def knowledge_context_submit(
    request: Request,
    entity_type: str = Form(default="ORDER"),
    entity_code: str = Form(default=""),
    expected_status: str = Form(default=""),
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    from src.schemas.ai_oka04 import ContextNextStepRequest
    from src.services.oka04_context_service import OKA04ContextService

    svc = OKA04ContextService(db)
    result = None
    err_msg = None
    status_code = status.HTTP_200_OK
    try:
        req_payload = ContextNextStepRequest(
            entity_type=entity_type,  # type: ignore[arg-type]
            entity_code=entity_code,
            expected_status=expected_status.strip() or None,
        )
        result = svc.get_next_steps(
            payload=req_payload,
            user_id=current_user.id,
            username=current_user.username,
            user_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError, PermissionDeniedError) as exc:
        err_msg = exc.message
        status_code = status.HTTP_400_BAD_REQUEST

    resp = templates.TemplateResponse(
        request=request,
        name="knowledge/context.html",
        context={
            "active_tab": "knowledge",
            "current_user": current_user,
            "entity_type": entity_type,
            "entity_code": entity_code,
            "expected_status": expected_status,
            "result": result,
            "error_message": err_msg,
        },
        status_code=status_code,
    )
    apply_no_cache_headers(resp)
    return resp
