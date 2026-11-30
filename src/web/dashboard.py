from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.security import PermissionDeniedError, apply_no_cache_headers, get_current_user
from src.core.templates import templates
from src.repositories.dashboard_repo import DashboardRepository
from src.schemas.auth import UserSession
from src.services.dashboard_service import DashboardService

router = APIRouter(tags=["Dashboard Web"])


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_view(
    request: Request,
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    drilldown: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: UserSession = Depends(get_current_user),
):
    svc = DashboardService(db)
    error_message: Optional[str] = None
    parsed_from: Optional[date] = None
    parsed_to: Optional[date] = None
    http_status = status.HTTP_200_OK

    try:
        if from_date and from_date.strip():
            parsed_from = date.fromisoformat(from_date.strip())
        if to_date and to_date.strip():
            parsed_to = date.fromisoformat(to_date.strip())
        summary = svc.get_summary(current_user=current_user, from_date=parsed_from, to_date=parsed_to)
    except (ValueError, BusinessRuleViolationError) as exc:
        error_message = getattr(exc, "message", "Định dạng ngày lọc không hợp lệ (YYYY-MM-DD).")
        summary = svc.get_summary(current_user=current_user)
        http_status = status.HTTP_400_BAD_REQUEST

    drilldown_items = []
    if drilldown and drilldown.strip():
        try:
            drilldown_items = svc.get_drilldown(metric_key=drilldown.strip(), current_user=current_user)
        except (PermissionDeniedError, EntityNotFoundError) as exc:
            error_message = getattr(exc, "message", str(exc))
            http_status = status.HTTP_403_FORBIDDEN if isinstance(exc, PermissionDeniedError) else status.HTTP_404_NOT_FOUND

    fleet = summary.fleet
    recent_trucks, recent_drivers = ([], [])
    if fleet is not None:
        recent_trucks, recent_drivers = DashboardRepository(db).get_recent_trucks_and_drivers()

    response = templates.TemplateResponse(
        request=request,
        name="dashboard/index.html",
        context={
            "active_tab": "dashboard",
            "current_user": current_user,
            "summary": summary,
            "from_date": from_date or "",
            "to_date": to_date or "",
            "drilldown_key": drilldown or "",
            "drilldown_items": drilldown_items,
            "error_message": error_message,
            # Legacy fleet vars kept for backward compatibility (0/empty if outside role)
            "total_trucks": fleet.total_trucks if fleet else 0,
            "active_trucks": fleet.active_trucks if fleet else 0,
            "maintenance_trucks": fleet.maintenance_trucks if fleet else 0,
            "inactive_trucks": fleet.inactive_trucks if fleet else 0,
            "total_drivers": fleet.total_drivers if fleet else 0,
            "active_drivers": fleet.active_drivers if fleet else 0,
            "inactive_drivers": fleet.inactive_drivers if fleet else 0,
            "active_bookings": fleet.active_bookings if fleet else 0,
            "recent_trucks": recent_trucks,
            "recent_drivers": recent_drivers,
        },
        status_code=http_status,
    )
    apply_no_cache_headers(response)
    return response
