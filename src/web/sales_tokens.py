from typing import Optional
from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.security import apply_no_cache_headers, require_role
from src.core.templates import templates
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.services.lookup_token_service import LookupTokenService

router = APIRouter(prefix="/sales/requests", tags=["Sales Token Web (PUB-03)"])


def _get_token_service(db: Session = Depends(get_db)) -> LookupTokenService:
    return LookupTokenService(db)


def _render_token_page(
    request: Request,
    current_user: UserSession,
    request_code_query: str = "",
    summary=None,
    new_lookup_token: Optional[str] = None,
    success_message: Optional[str] = None,
    error_message: Optional[str] = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    response = templates.TemplateResponse(
        request=request,
        name="sales/token_manage.html",
        context={
            "active_tab": "sales_tokens",
            "current_user": current_user,
            "request_code_query": request_code_query,
            "summary": summary,
            "new_lookup_token": new_lookup_token,
            "success_message": success_message,
            "error_message": error_message,
        },
        status_code=status_code,
    )
    apply_no_cache_headers(response)
    return response


@router.get("/token", response_class=HTMLResponse)
def sales_token_manage_view(
    request: Request,
    request_code: Optional[str] = Query(default=None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: LookupTokenService = Depends(_get_token_service),
):
    """Render SAL internal token lookup, revocation, and re-issuance view."""
    cleaned_code = (request_code or "").strip().upper()
    if not cleaned_code:
        return _render_token_page(request, current_user)

    try:
        summary = service.get_sal_token_status(cleaned_code)
        return _render_token_page(request, current_user, request_code_query=cleaned_code, summary=summary)
    except EntityNotFoundError as exc:
        return _render_token_page(
            request,
            current_user,
            request_code_query=cleaned_code,
            error_message=exc.message,
            status_code=status.HTTP_404_NOT_FOUND,
        )


@router.post("/{request_code}/token/reissue", response_class=HTMLResponse)
def sales_token_reissue_submit(
    request_code: str,
    request: Request,
    reason: str = Form(default=""),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: LookupTokenService = Depends(_get_token_service),
):
    """Revoke old token and issue new 192-bit token after SAL manual verification."""
    cleaned_code = request_code.strip().upper()
    try:
        reissued = service.reissue_token_by_sal(
            request_code=cleaned_code,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            reason=reason,
        )
        return _render_token_page(
            request,
            current_user,
            request_code_query=cleaned_code,
            summary=reissued.summary,
            new_lookup_token=reissued.lookup_token,
            success_message="Đã thu hồi token cũ và cấp token tra cứu mới thành công.",
        )
    except EntityNotFoundError as exc:
        return _render_token_page(
            request,
            current_user,
            request_code_query=cleaned_code,
            error_message=exc.message,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    except BusinessRuleViolationError as exc:
        summary = service.get_sal_token_status(cleaned_code)
        return _render_token_page(
            request,
            current_user,
            request_code_query=cleaned_code,
            summary=summary,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )


@router.post("/{request_code}/token/revoke", response_class=HTMLResponse)
def sales_token_revoke_submit(
    request_code: str,
    request: Request,
    reason: str = Form(default=""),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: LookupTokenService = Depends(_get_token_service),
):
    """Revoke active lookup token after SAL manual verification."""
    cleaned_code = request_code.strip().upper()
    try:
        summary = service.revoke_token_by_sal(
            request_code=cleaned_code,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            reason=reason,
        )
        return _render_token_page(
            request,
            current_user,
            request_code_query=cleaned_code,
            summary=summary,
            success_message="Đã thu hồi token tra cứu đang hoạt động.",
        )
    except EntityNotFoundError as exc:
        return _render_token_page(
            request,
            current_user,
            request_code_query=cleaned_code,
            error_message=exc.message,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    except BusinessRuleViolationError as exc:
        summary = service.get_sal_token_status(cleaned_code)
        return _render_token_page(
            request,
            current_user,
            request_code_query=cleaned_code,
            summary=summary,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
