import json
from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy.orm import Session

from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
)
from src.core.logging import get_logger
from src.models.shared_catalog import (
    CatalogAuditAction,
    CatalogCategory,
    CatalogStatus,
    SharedCatalogItem,
    SharedFacilityConfig,
)
from src.repositories.shared_catalog_repo import SharedCatalogRepository
from src.repositories.user_repo import UserRepository
from src.schemas.shared_catalog import (
    CatalogAuditLogDTO,
    CatalogItemCreateRequest,
    CatalogItemDTO,
    CatalogItemStatusRequest,
    CatalogItemUpdateRequest,
    FacilityConfigDTO,
    FacilityConfigUpdateRequest,
)

logger = get_logger("shared_catalog_service")

_DEFAULT_SERVICE_TYPES = [
    ("FREIGHT", "Vận tải hàng hóa nội địa", "Vận chuyển 1 điểm lấy - 1 điểm giao theo chuyến", True),
    ("RENTAL", "Cho thuê xe không kèm tài xế", "Cho thuê xe theo kỳ hạn đặt trước", True),
    ("WAREHOUSE", "Kho trung chuyển ngắn hạn", "Lưu kho ngắn hạn theo lô và dòng hàng", True),
]

_DEFAULT_VEHICLE_TYPES = [
    ("XE_1_5T", "Xe tải 1.5 Tấn", "Xe tải nhẹ nội thành", False),
    ("XE_5T", "Xe tải 5 Tấn", "Xe tải thùng 5 tấn", False),
    ("XE_8T", "Xe tải 8 Tấn", "Xe tải thùng 8 tấn", False),
    ("XE_15T", "Xe tải 15 Tấn", "Xe tải nặng đường dài", False),
    ("CONTAINER_20", "Container 20 Feet", "Container tiêu chuẩn 20ft", False),
]

_DEFAULT_CARGO_UNITS = [
    ("KG", "Kilogram (kg)", "Đơn vị khối lượng chuẩn", False),
    ("THUNG", "Thùng", "Đơn vị đóng thùng", False),
    ("KIEN", "Kiện", "Đơn vị đóng kiện", False),
    ("PALLET", "Pallet", "Đơn vị kiện pallet", False),
    ("BAO", "Bao", "Đơn vị đóng bao", False),
]


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def seed_shared_catalog_defaults(db: Session) -> None:
    """Ensure 3 locked service types, common vehicle types, cargo units, and facility config exist."""
    repo = SharedCatalogRepository(db)
    changed = False

    for category, rows in [
        (CatalogCategory.SERVICE_TYPE.value, _DEFAULT_SERVICE_TYPES),
        (CatalogCategory.VEHICLE_TYPE.value, _DEFAULT_VEHICLE_TYPES),
        (CatalogCategory.CARGO_UNIT.value, _DEFAULT_CARGO_UNITS),
    ]:
        for code, name, desc, locked in rows:
            existing = repo.get_by_category_and_code(category, code)
            if not existing:
                db.add(
                    SharedCatalogItem(
                        category=category,
                        code=code,
                        name=name,
                        description=desc,
                        status=CatalogStatus.ACTIVE.value,
                        is_system_locked=locked,
                    )
                )
                changed = True
            elif locked and (not existing.is_system_locked or existing.status != CatalogStatus.ACTIVE.value):
                existing.is_system_locked = True
                existing.status = CatalogStatus.ACTIVE.value
                db.add(existing)
                changed = True

    if not repo.get_facility_config("WH-CENTRAL"):
        db.add(
            SharedFacilityConfig(
                facility_code="WH-CENTRAL",
                facility_name="Kho Trung Chuyển Tổng (VN-HQ-01)",
                address="Khu công nghiệp Tân Bình, TP. Hồ Chí Minh",
                contact_phone="+84901234567",
                contact_email="warehouse@freight-logistics.vn",
                notes="Một kho trung chuyển duy nhất (không quản lý vị trí kệ).",
            )
        )
        changed = True

    if changed:
        db.commit()


class SharedCatalogService:
    """Service implementing ADM-03 shared catalog rules and BR-17 audit trail."""

    def __init__(self, db: Session):
        self.db = db
        self.repo = SharedCatalogRepository(db)
        self.user_repo = UserRepository(db)

    def _to_item_dto(self, item: SharedCatalogItem) -> CatalogItemDTO:
        return CatalogItemDTO(
            id=item.id,
            category=item.category,
            code=item.code,
            name=item.name,
            description=item.description,
            status=item.status,
            is_system_locked=bool(item.is_system_locked),
            created_at=item.created_at,
            updated_at=item.updated_at,
        )

    def _to_facility_dto(self, cfg: SharedFacilityConfig) -> FacilityConfigDTO:
        return FacilityConfigDTO(
            id=cfg.id,
            facility_code=cfg.facility_code,
            facility_name=cfg.facility_name,
            address=cfg.address,
            contact_phone=cfg.contact_phone,
            contact_email=cfg.contact_email,
            notes=cfg.notes,
            updated_at=cfg.updated_at,
        )

    def _check_optimistic_lock(self, item: SharedCatalogItem, expected_updated_at: Optional[str]) -> None:
        if not expected_updated_at:
            return
        actual = item.updated_at.isoformat() if item.updated_at else ""
        if expected_updated_at.strip() != actual:
            raise ConflictError("Mục danh mục vừa được cập nhật bởi quản trị viên khác. Vui lòng tải lại trang.")

    def list_items(
        self,
        *,
        category: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[CatalogItemDTO]:
        seed_shared_catalog_defaults(self.db)
        items = self.repo.list_items(category=category, status=status)
        return [self._to_item_dto(i) for i in items]

    def create_item(self, req: CatalogItemCreateRequest, *, actor_user_id: int) -> CatalogItemDTO:
        seed_shared_catalog_defaults(self.db)
        if req.category == CatalogCategory.SERVICE_TYPE.value:
            raise ConflictError("Ba loại dịch vụ cốt lõi là cố định, không được tạo thêm hoặc thay đổi.")

        existing = self.repo.get_by_category_and_code(req.category, req.code)
        if existing:
            raise ConflictError(f"Mã '{req.code}' đã tồn tại trong nhóm {req.category}.")

        item = SharedCatalogItem(
            category=req.category,
            code=req.code,
            name=req.name,
            description=req.description,
            status=CatalogStatus.ACTIVE.value,
            is_system_locked=False,
        )
        self.db.add(item)
        self.db.flush()

        self.repo.add_audit_log(
            target_type="CATALOG_ITEM",
            target_code=f"{item.category}:{item.code}",
            actor_user_id=actor_user_id,
            action=CatalogAuditAction.CREATED.value,
            before_value=None,
            after_value=json.dumps({"name": item.name, "status": item.status}),
            reason="Thêm mới danh mục dùng chung",
        )
        self.db.commit()
        self.db.refresh(item)
        logger.info("Admin %s created catalog item %s:%s", actor_user_id, item.category, item.code)
        return self._to_item_dto(item)

    def update_item(
        self,
        item_id: int,
        req: CatalogItemUpdateRequest,
        *,
        actor_user_id: int,
    ) -> CatalogItemDTO:
        item = self.repo.get_by_id(item_id)
        if not item:
            raise EntityNotFoundError(f"Không tìm thấy mục danh mục ID {item_id}.")

        self._check_optimistic_lock(item, req.expected_updated_at)

        if item.category == CatalogCategory.CARGO_UNIT.value and req.name != item.name:
            if self.repo.is_cargo_unit_used_in_transactions(item):
                raise ConflictError(
                    f"Không được đổi tên/ý nghĩa đơn vị '{item.code}' vì đã phát sinh giao dịch. Hãy tạo mã mới cho ý nghĩa mới."
                )

        before = json.dumps({"name": item.name, "description": item.description})
        item.name = req.name
        item.description = req.description
        item.updated_at = _utcnow_naive()
        self.db.add(item)
        self.repo.add_audit_log(
            target_type="CATALOG_ITEM",
            target_code=f"{item.category}:{item.code}",
            actor_user_id=actor_user_id,
            action=CatalogAuditAction.UPDATED.value,
            before_value=before,
            after_value=json.dumps({"name": item.name, "description": item.description}),
            reason="Cập nhật danh mục dùng chung",
        )
        self.db.commit()
        self.db.refresh(item)
        logger.info("Admin %s updated catalog item %s:%s", actor_user_id, item.category, item.code)
        return self._to_item_dto(item)

    def change_status(
        self,
        item_id: int,
        req: CatalogItemStatusRequest,
        *,
        actor_user_id: int,
    ) -> CatalogItemDTO:
        item = self.repo.get_by_id(item_id)
        if not item:
            raise EntityNotFoundError(f"Không tìm thấy mục danh mục ID {item_id}.")

        self._check_optimistic_lock(item, req.expected_updated_at)

        if item.is_system_locked and req.status == CatalogStatus.INACTIVE.value:
            raise ConflictError("Không được vô hiệu hóa các loại dịch vụ cố định của hệ thống.")

        if item.status == req.status:
            return self._to_item_dto(item)

        if req.status == CatalogStatus.INACTIVE.value and not (req.reason and req.reason.strip()):
            raise BusinessRuleViolationError("Vui lòng nhập lý do khi ngừng sử dụng danh mục.")

        before_status = item.status
        item.status = req.status
        item.updated_at = _utcnow_naive()
        self.db.add(item)

        action = (
            CatalogAuditAction.DEACTIVATED.value
            if req.status == CatalogStatus.INACTIVE.value
            else CatalogAuditAction.REACTIVATED.value
        )
        self.repo.add_audit_log(
            target_type="CATALOG_ITEM",
            target_code=f"{item.category}:{item.code}",
            actor_user_id=actor_user_id,
            action=action,
            before_value=json.dumps({"status": before_status}),
            after_value=json.dumps({"status": item.status}),
            reason=(req.reason or "").strip() or "Thay đổi trạng thái danh mục",
        )
        self.db.commit()
        self.db.refresh(item)
        logger.info("Admin %s changed status of %s:%s -> %s", actor_user_id, item.category, item.code, item.status)
        return self._to_item_dto(item)

    def get_facility_config(self) -> FacilityConfigDTO:
        seed_shared_catalog_defaults(self.db)
        cfg = self.repo.get_facility_config("WH-CENTRAL")
        return self._to_facility_dto(cfg)

    def update_facility_config(
        self,
        req: FacilityConfigUpdateRequest,
        *,
        actor_user_id: int,
    ) -> FacilityConfigDTO:
        seed_shared_catalog_defaults(self.db)
        cfg = self.repo.get_facility_config("WH-CENTRAL")
        before = json.dumps({"facility_name": cfg.facility_name, "contact_phone": cfg.contact_phone})
        cfg.facility_name = req.facility_name
        cfg.address = req.address
        cfg.contact_phone = req.contact_phone
        cfg.contact_email = req.contact_email
        cfg.notes = (req.notes or "").strip() or None
        cfg.updated_at = _utcnow_naive()
        self.db.add(cfg)
        self.repo.add_audit_log(
            target_type="FACILITY_CONFIG",
            target_code=cfg.facility_code,
            actor_user_id=actor_user_id,
            action=CatalogAuditAction.FACILITY_UPDATED.value,
            before_value=before,
            after_value=json.dumps({"facility_name": cfg.facility_name, "contact_phone": cfg.contact_phone}),
            reason="Cập nhật thông tin kho trung chuyển & liên hệ",
        )
        self.db.commit()
        self.db.refresh(cfg)
        logger.info("Admin %s updated shared facility config.", actor_user_id)
        return self._to_facility_dto(cfg)

    def list_audit_logs(self, limit: int = 30) -> List[CatalogAuditLogDTO]:
        logs = self.repo.list_audit_logs(limit=limit)
        actor_ids = {l.actor_user_id for l in logs if l.actor_user_id is not None}
        actor_map = {}
        for aid in actor_ids:
            u = self.user_repo.get_by_id(aid)
            if u:
                actor_map[aid] = u.username
        return [
            CatalogAuditLogDTO(
                id=l.id,
                target_type=l.target_type,
                target_code=l.target_code,
                actor_username=actor_map.get(l.actor_user_id) if l.actor_user_id else None,
                action=l.action,
                before_value=l.before_value,
                after_value=l.after_value,
                reason=l.reason,
                created_at=l.created_at,
            )
            for l in logs
        ]
