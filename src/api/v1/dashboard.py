from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import get_current_user
from src.schemas.auth import UserSession
from src.schemas.dashboard import DashboardDrilldownResponse, DashboardSummaryResponse
from src.services.dashboard_service import DashboardService

router = APIRouter(prefix="/dashboard", tags=["Operations & Finance Dashboard (ADM-05)"])


def _get_service(db: Session = Depends(get_db)) -> DashboardService:
    return DashboardService(db)


@router.get("/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    from_date: Optional[date] = Query(None, description="Ngày bắt đầu phát sinh (Asia/Ho_Chi_Minh)"),
    to_date: Optional[date] = Query(None, description="Ngày kết thúc phát sinh (Asia/Ho_Chi_Minh)"),
    service: DashboardService = Depends(_get_service),
    current_user: UserSession = Depends(get_current_user),
):
    payload = service.get_summary(current_user=current_user, from_date=from_date, to_date=to_date)
    return DashboardSummaryResponse(success=True, data=payload)


@router.get("/drilldown/{metric_key}", response_model=DashboardDrilldownResponse)
def get_dashboard_drilldown(
    metric_key: str,
    service: DashboardService = Depends(_get_service),
    current_user: UserSession = Depends(get_current_user),
):
    items = service.get_drilldown(metric_key=metric_key, current_user=current_user)
    return DashboardDrilldownResponse(success=True, data=items, meta={"total": len(items), "metric_key": metric_key})
