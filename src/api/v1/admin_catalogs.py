from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.shared_catalog import (
    CatalogItemCreateRequest,
    CatalogItemResponse,
    CatalogItemStatusRequest,
    CatalogItemUpdateRequest,
    CatalogListResponse,
    FacilityConfigResponse,
    FacilityConfigUpdateRequest,
)
from src.services.shared_catalog_service import SharedCatalogService

router = APIRouter(prefix="/admin/catalogs", tags=["Admin Shared Catalogs (ADM-03)"])


def _get_service(db: Session = Depends(get_db)) -> SharedCatalogService:
    return SharedCatalogService(db)


@router.get("", response_model=CatalogListResponse)
def list_shared_catalogs(
    category: Optional[str] = Query(None, description="SERVICE_TYPE, VEHICLE_TYPE, CARGO_UNIT"),
    status_filter: Optional[str] = Query(None, alias="status", description="ACTIVE hoặc INACTIVE"),
    service: SharedCatalogService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    items = service.list_items(category=category, status=status_filter)
    return CatalogListResponse(success=True, data=items, meta={"total": len(items)})


@router.post("", response_model=CatalogItemResponse, status_code=status.HTTP_201_CREATED)
def create_shared_catalog_item(
    req: CatalogItemCreateRequest,
    service: SharedCatalogService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    item = service.create_item(req, actor_user_id=current_user.id)
    return CatalogItemResponse(success=True, data=item)


@router.get("/facility", response_model=FacilityConfigResponse)
def get_facility_config(
    service: SharedCatalogService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    cfg = service.get_facility_config()
    return FacilityConfigResponse(success=True, data=cfg)


@router.put("/facility", response_model=FacilityConfigResponse)
def update_facility_config(
    req: FacilityConfigUpdateRequest,
    service: SharedCatalogService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    cfg = service.update_facility_config(req, actor_user_id=current_user.id)
    return FacilityConfigResponse(success=True, data=cfg)


@router.put("/{item_id}", response_model=CatalogItemResponse)
def update_shared_catalog_item(
    item_id: int,
    req: CatalogItemUpdateRequest,
    service: SharedCatalogService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    item = service.update_item(item_id, req, actor_user_id=current_user.id)
    return CatalogItemResponse(success=True, data=item)


@router.patch("/{item_id}/status", response_model=CatalogItemResponse)
def change_shared_catalog_status(
    item_id: int,
    req: CatalogItemStatusRequest,
    service: SharedCatalogService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    item = service.change_status(item_id, req, actor_user_id=current_user.id)
    return CatalogItemResponse(success=True, data=item)
