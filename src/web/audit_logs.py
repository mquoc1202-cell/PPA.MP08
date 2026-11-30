from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError
from src.core.security import apply_no_cache_headers, require_role
from src.core.templates import templates
from src.models.user import UserRole
from src.schemas.audit_lookup import VALID_AUDIT_ENTITY_TYPES
from src.schemas.auth import UserSession
from src.services.audit_lookup_service import AuditLookupService

router = APIRouter(prefix="/audit-logs", tags=["Audit Trail Lookup Web (ADM-04)"])


def _get_service(db: Session = Depends(get_db)) -> AuditLookupService:
    return AuditLookupService(db)


@router.get("", response_class=HTMLResponse)
def audit_logs_page(
    request: Request,
    entity_type: Optional[str] = Query(None),
    entity_code: Optional[str] = Query(None),
    actor: Optional[str] = Query(None),
    action: Optional[str] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    service: AuditLookupService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.MGR.value, UserRole.ADM.value])),
):
    error_message: Optional[str] = None
    parsed_from: Optional[date] = None
    parsed_to: Optional[date] = None
    try:
        if from_date and from_date.strip():
            parsed_from = date.fromisoformat(from_date.strip())
        if to_date and to_date.strip():
            parsed_to = date.fromisoformat(to_date.strip())
        entries, total = service.search_audit_logs(
            current_user=current_user,
            entity_type=entity_type,
            entity_code=entity_code,
            actor=actor,
            action=action,
            from_date=parsed_from,
            to_date=parsed_to,
            page=page,
            page_size=25,
        )
        http_status = status.HTTP_200_OK
    except (ValueError, BusinessRuleViolationError) as exc:
        entries, total = [], 0
        error_message = getattr(exc, "message", "Định dạng ngày lọc không hợp lệ (YYYY-MM-DD).")
        http_status = status.HTTP_400_BAD_REQUEST

    total_pages = max(1, (total + 24) // 25)
    resp = templates.TemplateResponse(
        request=request,
        name="audit/list.html",
        context={
            "active_tab": "audit_logs",
            "current_user": current_user,
            "entries": entries,
            "total": total,
            "page": page,
            "total_pages": total_pages,
            "valid_entity_types": VALID_AUDIT_ENTITY_TYPES,
            "filters": {
                "entity_type": entity_type or "",
                "entity_code": entity_code or "",
                "actor": actor or "",
                "action": action or "",
                "from_date": from_date or "",
                "to_date": to_date or "",
            },
            "error_message": error_message,
        },
        status_code=http_status,
    )
    apply_no_cache_headers(resp)
    return resp
