from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import apply_no_cache_headers, get_current_user
from src.schemas.auth import UserSession
from src.services.report_export_service import ReportExportService

router = APIRouter(prefix="/reports", tags=["Report Export (ADM-06)"])


def _get_service(db: Session = Depends(get_db)) -> ReportExportService:
    return ReportExportService(db)


@router.get("/export")
def export_report_csv(
    report_type: str = Query(..., description="ORDERS, VEHICLE_SCHEDULE, INVENTORY, RECEIVABLES"),
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    from_date: Optional[date] = Query(None),
    to_date: Optional[date] = Query(None),
    export_scope: str = Query("ALL", description="ALL hoặc PAGE"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    service: ReportExportService = Depends(_get_service),
    current_user: UserSession = Depends(get_current_user),
):
    filename, csv_bytes = service.export_csv(
        current_user=current_user,
        report_type=report_type,
        status=status,
        search=search,
        from_date=from_date,
        to_date=to_date,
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
