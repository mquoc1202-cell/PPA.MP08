from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.audit_lookup import AuditLookupResponse
from src.schemas.auth import UserSession
from src.services.audit_lookup_service import AuditLookupService

router = APIRouter(prefix="/audit-logs", tags=["Audit Trail Lookup (ADM-04)"])


def _get_service(db: Session = Depends(get_db)) -> AuditLookupService:
    return AuditLookupService(db)


@router.get("", response_model=AuditLookupResponse)
def list_audit_logs(
    entity_type: Optional[str] = Query(None, description="Loại đối tượng"),
    entity_code: Optional[str] = Query(None, description="Mã đối tượng"),
    actor: Optional[str] = Query(None, description="Người thực hiện"),
    action: Optional[str] = Query(None, description="Hành động"),
    from_date: Optional[date] = Query(None, description="Từ ngày (Asia/Ho_Chi_Minh)"),
    to_date: Optional[date] = Query(None, description="Đến ngày (Asia/Ho_Chi_Minh)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    service: AuditLookupService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.MGR.value, UserRole.ADM.value])),
):
    entries, total = service.search_audit_logs(
        current_user=current_user,
        entity_type=entity_type,
        entity_code=entity_code,
        actor=actor,
        action=action,
        from_date=from_date,
        to_date=to_date,
        page=page,
        page_size=page_size,
    )
    return AuditLookupResponse(
        success=True,
        data=entries,
        meta={"page": page, "page_size": page_size, "total_items": total},
    )
