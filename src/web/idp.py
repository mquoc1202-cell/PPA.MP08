from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
    PermissionDeniedError,
)
from src.core.security import apply_no_cache_headers, require_role
from src.core.templates import templates
from src.models.user import UserRole
from src.schemas.ai_idp01 import IdpFieldReviewUpdate, IdpReviewInput
from src.schemas.auth import UserSession
from src.services.idp01_service import IDP01Service

router = APIRouter(tags=["IDP-01 Document Processing Web"])

_ALL_ROLES = [
    UserRole.SAL.value,
    UserRole.DSP.value,
    UserRole.WHS.value,
    UserRole.FIN.value,
    UserRole.MGR.value,
    UserRole.ADM.value,
]


def _render_idp_page(
    request: Request,
    *,
    db: Session,
    current_user: UserSession,
    selected_job=None,
    success_message: Optional[str] = None,
    error_message: Optional[str] = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    svc = IDP01Service(db)
    recent_jobs = svc.list_recent_jobs()
    if selected_job is None and recent_jobs:
        selected_job = recent_jobs[0]
    from src.services.idp02_validation_service import IDP02ValidationService
    from src.services.idp04_summary_service import IDP04SummaryService

    latest_validation = (
        IDP02ValidationService(db).get_latest_for_job(selected_job.job_id)
        if selected_job
        else None
    )
    latest_summary = (
        IDP04SummaryService(db).get_latest_for_job(selected_job.job_id)
        if selected_job
        else None
    )
    resp = templates.TemplateResponse(
        request=request,
        name="idp/index.html",
        context={
            "active_tab": "idp",
            "current_user": current_user,
            "selected_job": selected_job,
            "latest_validation": latest_validation,
            "latest_summary": latest_summary,
            "recent_jobs": recent_jobs,
            "success_message": success_message,
            "error_message": error_message,
        },
        status_code=status_code,
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/idp", response_class=HTMLResponse)
def idp_home_page(
    request: Request,
    job_id: Optional[int] = Query(default=None),
    uploaded: Optional[str] = Query(default=None),
    reviewed: Optional[str] = Query(default=None),
    retried: Optional[str] = Query(default=None),
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    svc = IDP01Service(db)
    selected_job = None
    err_msg = None
    if job_id is not None:
        try:
            selected_job = svc.get_job_detail(job_id)
        except EntityNotFoundError as exc:
            err_msg = exc.message

    success_msg = None
    if uploaded == "1":
        success_msg = "Đã tải lên và trích xuất chứng từ thành công (chưa ghi sổ POSTED)."
    elif reviewed == "1":
        success_msg = "Đã lưu rà soát và lịch sử chỉnh sửa chứng từ."
    elif retried == "1":
        success_msg = "Đã chạy lại trích xuất chứng từ."

    return _render_idp_page(
        request,
        db=db,
        current_user=current_user,
        selected_job=selected_job,
        success_message=success_msg,
        error_message=err_msg,
    )


@router.post("/idp/upload", response_class=HTMLResponse)
async def idp_upload_submit(
    request: Request,
    file: UploadFile = File(...),
    hint_text: str = Form(default=""),
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    raw_bytes = await file.read()
    svc = IDP01Service(db)
    try:
        job = svc.upload_and_extract(
            filename=file.filename or "document.pdf",
            file_bytes=raw_bytes,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            hint_text=hint_text.strip() or None,
        )
    except (BusinessRuleViolationError, PermissionDeniedError) as exc:
        return _render_idp_page(
            request,
            db=db,
            current_user=current_user,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(
        url=f"/idp?job_id={job.job_id}&uploaded=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/idp/jobs/{job_id}/review", response_class=HTMLResponse)
async def idp_review_submit(
    request: Request,
    job_id: int,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    form = await request.form()
    decision = str(form.get("decision") or "CONFIRMED")
    version = int(form.get("version") or 1)
    review_note = str(form.get("review_note") or "").strip() or None
    updates = []
    for k, v in form.items():
        if k.startswith("field_val__"):
            fname = k.replace("field_val__", "", 1)
            updates.append(IdpFieldReviewUpdate(field_name=fname, value=str(v)))

    svc = IDP01Service(db)
    try:
        svc.review_job(
            job_id=job_id,
            payload=IdpReviewInput(
                decision=decision,  # type: ignore[arg-type]
                field_updates=updates,
                review_note=review_note,
                version=version,
            ),
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError, ConflictError, PermissionDeniedError) as exc:
        return _render_idp_page(
            request,
            db=db,
            current_user=current_user,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(
        url=f"/idp?job_id={job_id}&reviewed=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/idp/jobs/{job_id}/retry", response_class=HTMLResponse)
def idp_retry_submit(
    request: Request,
    job_id: int,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    svc = IDP01Service(db)
    try:
        svc.retry_job(
            job_id=job_id,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError, PermissionDeniedError) as exc:
        return _render_idp_page(
            request,
            db=db,
            current_user=current_user,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(
        url=f"/idp?job_id={job_id}&retried=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/idp/jobs/{job_id}/validate", response_class=HTMLResponse)
def idp_validate_submit(
    request: Request,
    job_id: int,
    target_entity_type: str = Form(...),
    target_entity_code: str = Form(...),
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    from src.schemas.ai_idp02 import IdpValidateInput
    from src.services.idp02_validation_service import IDP02ValidationService

    svc = IDP02ValidationService(db)
    try:
        svc.validate_job(
            job_id=job_id,
            payload=IdpValidateInput(
                target_entity_type=target_entity_type,  # type: ignore[arg-type]
                target_entity_code=target_entity_code,
            ),
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError, PermissionDeniedError) as exc:
        return _render_idp_page(
            request,
            db=db,
            current_user=current_user,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(
        url=f"/idp?job_id={job_id}&reviewed=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/idp/jobs/{job_id}/summarize", response_class=HTMLResponse)
def idp_summarize_submit(
    request: Request,
    job_id: int,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    from src.schemas.ai_idp04 import IdpSummarizeInput
    from src.services.idp04_summary_service import IDP04SummaryService

    try:
        IDP04SummaryService(db).summarize(
            payload=IdpSummarizeInput(job_id=job_id),
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError, PermissionDeniedError) as exc:
        return _render_idp_page(
            request,
            db=db,
            current_user=current_user,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(
        url=f"/idp?job_id={job_id}&reviewed=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/idp/summaries/{summary_id}/save-note", response_class=HTMLResponse)
def idp_save_summary_note_submit(
    request: Request,
    summary_id: int,
    final_summary_text: str = Form(...),
    version: int = Form(...),
    job_id: Optional[int] = Form(default=None),
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    from src.schemas.ai_idp04 import IdpSaveNoteInput
    from src.services.idp04_summary_service import IDP04SummaryService

    try:
        res = IDP04SummaryService(db).save_internal_note(
            summary_id=summary_id,
            payload=IdpSaveNoteInput(
                final_summary_text=final_summary_text,
                version=version,
            ),
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError, ConflictError, PermissionDeniedError) as exc:
        return _render_idp_page(
            request,
            db=db,
            current_user=current_user,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    target_job = res.job_id or job_id or ""
    return RedirectResponse(
        url=f"/idp?job_id={target_job}&reviewed=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )
