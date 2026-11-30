from typing import List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.models.service_request import RequestLotLine
from src.models.shared_catalog import (
    CatalogAuditLog,
    SharedCatalogItem,
    SharedFacilityConfig,
)
from src.models.warehouse_inbound import WarehouseInboundReceiptLine
from src.models.warehouse_lot import WarehouseLotLine
from src.models.warehouse_outbound import WarehouseOutboundReceiptLine


class SharedCatalogRepository:
    """Repository for ADM-03 shared catalog items, facility config, and BR-17 audit logs."""

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, item_id: int) -> Optional[SharedCatalogItem]:
        return self.db.query(SharedCatalogItem).filter(SharedCatalogItem.id == item_id).first()

    def get_by_category_and_code(self, category: str, code: str) -> Optional[SharedCatalogItem]:
        return (
            self.db.query(SharedCatalogItem)
            .filter(
                SharedCatalogItem.category == category.strip().upper(),
                func.upper(SharedCatalogItem.code) == code.strip().upper(),
            )
            .first()
        )

    def list_items(
        self,
        *,
        category: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[SharedCatalogItem]:
        q = self.db.query(SharedCatalogItem)
        if category:
            q = q.filter(SharedCatalogItem.category == category.strip().upper())
        if status:
            q = q.filter(SharedCatalogItem.status == status.strip().upper())
        return q.order_by(SharedCatalogItem.category.asc(), SharedCatalogItem.id.asc()).all()

    def is_cargo_unit_used_in_transactions(self, item: SharedCatalogItem) -> bool:
        """Check whether a CARGO_UNIT code or name has been referenced in transactional lines."""
        candidates = {item.code.strip().lower(), item.name.strip().lower()}
        for model_cls, unit_col in (
            (WarehouseLotLine, WarehouseLotLine.counting_unit),
            (WarehouseInboundReceiptLine, WarehouseInboundReceiptLine.counting_unit_snapshot),
            (WarehouseOutboundReceiptLine, WarehouseOutboundReceiptLine.counting_unit_snapshot),
            (RequestLotLine, RequestLotLine.counting_unit),
        ):
            hit = (
                self.db.query(model_cls.id)
                .filter(func.lower(func.trim(unit_col)).in_(candidates))
                .first()
            )
            if hit is not None:
                return True
        return False

    def get_facility_config(self, facility_code: str = "WH-CENTRAL") -> Optional[SharedFacilityConfig]:
        return (
            self.db.query(SharedFacilityConfig)
            .filter(SharedFacilityConfig.facility_code == facility_code)
            .first()
        )

    def add_audit_log(
        self,
        *,
        target_type: str,
        target_code: str,
        actor_user_id: Optional[int],
        action: str,
        before_value: Optional[str] = None,
        after_value: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> CatalogAuditLog:
        entry = CatalogAuditLog(
            target_type=target_type,
            target_code=target_code,
            actor_user_id=actor_user_id,
            action=action,
            before_value=before_value,
            after_value=after_value,
            reason=reason,
        )
        self.db.add(entry)
        return entry

    def list_audit_logs(self, limit: int = 50) -> List[CatalogAuditLog]:
        return (
            self.db.query(CatalogAuditLog)
            .order_by(CatalogAuditLog.created_at.desc(), CatalogAuditLog.id.desc())
            .limit(limit)
            .all()
        )
