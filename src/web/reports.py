from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError
from src.core.security import apply_no_cache_headers, require_role
from src.core.templates import templates
from src.schemas.auth import UserSession
from src.services.report_export_service import ReportExportService

router = APIRouter(prefix="/reports", tags=["Report Export Web (ADM-06)"])
_REPORT_UI_ROLES = ["MGR", "SAL", "DSP", "WHS", "FIN"]


def _get_service(db: Session = Depends(get_db)) -> ReportExportService:
    return ReportExportService(db)


@router.get("/export", response_class=HTMLResponse)
def report_export_page(
    request: Request,
    service: ReportExportService = Depends(_get_service),
    current_user: UserSession = Depends(require_role(_REPORT_UI_ROLES)),
):
    allowed_types = service.allowed_report_types_for_user(current_user)
    recent_exports = service.list_recent_exports(limit=15)
    resp = templates.TemplateResponse(
        request=request,
        name="reports/export.html",
        context={
            "active_tab": "reports_export",
            "current_user": current_user,
            "allowed_types": allowed_types,
            "recent_exports": recent_exports,
            "error_message": None,
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/export/download")
def report_export_download(
    request: Request,
    report_type: str = Query(...),
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    export_scope: str = Query("ALL"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    service: ReportExportService = Depends(_get_service),
    current_user: UserSession = Depends(require_role(_REPORT_UI_ROLES)),
):
    try:
        parsed_from = date.fromisoformat(from_date.strip()) if from_date and from_date.strip() else None
        parsed_to = date.fromisoformat(to_date.strip()) if to_date and to_date.strip() else None
        filename, csv_bytes = service.export_csv(
            current_user=current_user,
            report_type=report_type,
            status=status_filter,
            search=search,
            from_date=parsed_from,
            to_date=parsed_to,
            export_scope=export_scope,
            page=page,
            page_size=page_size,
        )
        resp = Response(
            content=csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
        apply_no_cache_headers(resp)
        return resp
    except (ValueError, BusinessRuleViolationError) as exc:
        allowed_types = service.allowed_report_types_for_user(current_user)
        recent_exports = service.list_recent_exports(limit=15)
        resp = templates.TemplateResponse(
            request=request,
            name="reports/export.html",
            context={
                "active_tab": "reports_export",
                "current_user": current_user,
                "allowed_types": allowed_types,
                "recent_exports": recent_exports,
                "error_message": getattr(exc, "message", "Tham số lọc báo cáo không hợp lệ."),
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
        apply_no_cache_headers(resp)
        return resp
