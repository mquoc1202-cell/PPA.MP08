from collections import defaultdict
from datetime import datetime, timedelta, timezone
import threading
from typing import Dict, List, Optional, Tuple
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
)
from src.core.logging import get_logger
from src.core.security import PermissionDeniedError
from src.models.service_order import ServiceOrder, ServiceOrderAuditAction, ServiceOrderStatus
from src.models.user import UserRole
from src.models.warehouse_inbound import InboundReceiptStatus
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine, WarehouseLotStatus
from src.models.warehouse_lot_audit import WarehouseAuditAction
from src.models.warehouse_outbound import OutboundReceiptStatus
from src.repositories.order_surcharge_repo import SurchargeRepository
from src.repositories.warehouse_repo import WarehouseRepository
from src.schemas.warehouse import (
    WarehouseLotAuditItem,
    WarehouseLotCompleteRequest,
    WarehouseLotCompletionReadiness,
    WarehouseLotCreateRequest,
    WarehouseLotDetail,
    WarehouseLotLineInput,
    WarehouseLotLineItem,
    WarehouseLotLineStockItem,
    WarehouseLotLineUpdateRequest,
    WarehouseLotSummaryItem,
    WarehouseLotUpdateRequest,
    WarehousePendingOrderItem,
    WarehouseUnitTotalItem,
)
from src.schemas.warehouse_inbound import InboundReceiptSummaryItem
from src.schemas.warehouse_outbound import OutboundReceiptSummaryItem

logger = get_logger("warehouse_service")

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
_READ_ROLES = {
    UserRole.WHS.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
}
_WAREHOUSE_LOCK = threading.Lock()


class WarehouseService:
    """
    Business logic for WHS-01 Warehouse Lot Creation & Preparation (BR-10, BR-17, NFR-01, NFR-05).
    """

    def __init__(self, db: Session):
        self.db = db
        self.repo = WarehouseRepository(db)

    @staticmethod
    def _now_utc() -> datetime:
        return datetime.now(timezone.utc).replace(tzinfo=None)

    @staticmethod
    def _to_utc_naive(dt: datetime) -> datetime:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=HCM_TZ).astimezone(timezone.utc).replace(tzinfo=None)
        return dt.astimezone(timezone.utc).replace(tzinfo=None)

    @staticmethod
    def _format_hcm(dt: Optional[datetime]) -> Optional[str]:
        if dt is None:
            return None
        utc_dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        return utc_dt.astimezone(HCM_TZ).strftime("%d/%m/%Y %H:%M")

    @staticmethod
    def _format_hcm_iso(dt: datetime) -> str:
        utc_dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        return utc_dt.astimezone(HCM_TZ).strftime("%Y-%m-%dT%H:%M")

    @staticmethod
    def _assert_whs_write(actor_role: Optional[str]) -> None:
        if actor_role != UserRole.WHS.value:
            raise PermissionDeniedError(
                "Chỉ nhân viên kho (WHS) được phép thao tác tạo hoặc cập nhật hồ sơ lô kho (NFR-01)."
            )

    @staticmethod
    def _assert_read_access(actor_role: Optional[str]) -> None:
        if actor_role not in _READ_ROLES:
            raise PermissionDeniedError(
                "Bạn không có quyền truy cập thông tin hồ sơ lô kho (NFR-01)."
            )

    def _generate_lot_code(self, now_utc: datetime) -> str:
        prefix = f"LOT-{now_utc.astimezone(HCM_TZ).strftime('%Y%m%d')}"
        for _ in range(25):
            candidate = f"{prefix}-{uuid.uuid4().hex[:6].upper()}"
            if not self.repo.exists_lot_code(candidate):
                return candidate
        raise RuntimeError("Could not allocate unique WarehouseLot code.")

    @staticmethod
    def _compute_unit_totals(lines: List[WarehouseLotLine]) -> List[WarehouseUnitTotalItem]:
        """Group totals strictly by counting_unit without ever mixing units (e.g. Kiện vs Pallet)."""
        grouped: Dict[str, dict] = defaultdict(
            lambda: {"line_count": 0, "planned": 0, "stock": 0, "received": 0, "issued": 0}
        )
        for line in lines:
            unit_key = line.counting_unit
            grouped[unit_key]["line_count"] += 1
            grouped[unit_key]["planned"] += int(line.planned_quantity)
            grouped[unit_key]["stock"] += int(line.current_stock_quantity)
            grouped[unit_key]["received"] += int(getattr(line, "total_received_quantity", 0) or 0)
            grouped[unit_key]["issued"] += int(getattr(line, "total_issued_quantity", 0) or 0)
        return [
            WarehouseUnitTotalItem(
                counting_unit=unit,
                line_count=bucket["line_count"],
                total_planned_quantity=bucket["planned"],
                total_current_stock=bucket["stock"],
                total_received_quantity=bucket["received"],
                total_issued_quantity=bucket["issued"],
            )
            for unit, bucket in grouped.items()
        ]

    @staticmethod
    def _evaluate_edit_permissions(lot: WarehouseLot) -> Tuple[bool, bool, Optional[str]]:
        if lot.status == WarehouseLotStatus.COMPLETED.value:
            return False, False, "Hồ sơ lô kho đã kết thúc (COMPLETED) và khóa bất biến (WHS-06)."
        if lot.status == WarehouseLotStatus.CANCELLED.value:
            return False, False, "Hồ sơ lô kho đã bị hủy (CANCELLED) và không thể chỉnh sửa."
        return True, True, None

    def _to_summary(self, lot: WarehouseLot, order: Optional[ServiceOrder]) -> WarehouseLotSummaryItem:
        cust = lot.customer
        return WarehouseLotSummaryItem(
            id=lot.id,
            lot_code=lot.lot_code,
            order_code=order.order_code if order else None,
            order_status=order.status if order else None,
            status=lot.status,
            customer_id=lot.customer_id,
            customer_name=cust.name if cust else lot.contact_name,
            customer_code=cust.customer_code if cust else None,
            cargo_description=lot.cargo_description,
            expected_inbound_display=self._format_hcm(lot.expected_inbound_time) or "",
            expected_outbound_display=self._format_hcm(lot.expected_outbound_time) or "",
            line_count=len(lot.lines or []),
            is_prepared=lot.prepared_at is not None,
            version=int(lot.version or 1),
        )

    def _to_detail(
        self,
        lot: WarehouseLot,
        order: Optional[ServiceOrder],
        *,
        actor_role: Optional[str],
        idempotent_replay: bool = False,
    ) -> WarehouseLotDetail:
        summary = self._to_summary(lot, order)
        can_edit_lot, can_add_line, edit_block_reason = self._evaluate_edit_permissions(lot)
        is_whs = actor_role == UserRole.WHS.value

        raw_lines = list(lot.lines or [])
        line_items: List[WarehouseLotLineItem] = []
        for idx, line in enumerate(raw_lines, start=1):
            effective_code = (line.item_code or f"ITEM-{idx:02d}").strip().upper()
            has_tx = bool(getattr(line, "has_transactions", False))
            total_rec = int(getattr(line, "total_received_quantity", 0) or 0)
            total_iss = int(getattr(line, "total_issued_quantity", 0) or 0)
            planned_qty = int(line.planned_quantity)
            line_items.append(
                WarehouseLotLineItem(
                    id=line.id,
                    item_code=effective_code,
                    item_description=line.item_description,
                    counting_unit=line.counting_unit,
                    planned_quantity=planned_qty,
                    current_stock_quantity=int(line.current_stock_quantity),
                    total_received_quantity=total_rec,
                    total_issued_quantity=total_iss,
                    variance_quantity=(total_rec - planned_qty),
                    has_transactions=has_tx,
                    can_edit_identity=(is_whs and can_edit_lot and not has_tx),
                )
            )

        raw_receipts = sorted(
            list(getattr(lot, "inbound_receipts", None) or []),
            key=lambda r: (r.created_at, r.id),
            reverse=True,
        )
        receipt_summaries: List[InboundReceiptSummaryItem] = []
        open_draft_count = 0
        for rec in raw_receipts:
            if rec.status == InboundReceiptStatus.DRAFT.value:
                open_draft_count += 1
            is_draft = rec.status == InboundReceiptStatus.DRAFT.value
            receipt_summaries.append(
                InboundReceiptSummaryItem(
                    id=rec.id,
                    receipt_code=rec.receipt_code,
                    lot_code=lot.lot_code,
                    order_code=order.order_code if order else None,
                    status=rec.status,
                    received_at_display=self._format_hcm(rec.received_at) or "",
                    handover_person=rec.handover_person,
                    cargo_condition=rec.cargo_condition,
                    has_discrepancy=bool(rec.has_discrepancy),
                    discrepancy_reason=rec.discrepancy_reason,
                    has_evidence=bool(rec.evidence_stored_filename),
                    evidence_filename=rec.evidence_orig_filename,
                    total_lines=len(rec.lines or []),
                    created_by_username=rec.created_by_username,
                    confirmed_by_username=rec.confirmed_by_username,
                    confirmed_at_display=self._format_hcm(rec.confirmed_at)
                    if rec.confirmed_at
                    else None,
                    version=int(rec.version or 1),
                    can_edit=(is_whs and is_draft),
                    can_confirm=(is_whs and is_draft and can_edit_lot),
                    can_cancel=(is_whs and is_draft),
                )
            )

        order_open = (
            order is None
            or order.status
            in (ServiceOrderStatus.CONFIRMED.value, ServiceOrderStatus.IN_PROGRESS.value)
        )
        can_create_receipt = bool(is_whs and can_edit_lot and order_open and len(raw_lines) > 0)

        raw_outbounds = sorted(
            list(getattr(lot, "outbound_receipts", None) or []),
            key=lambda r: (r.created_at, r.id),
            reverse=True,
        )
        outbound_summaries: List[OutboundReceiptSummaryItem] = []
        open_draft_outbound_count = 0
        for rec in raw_outbounds:
            is_draft = rec.status == OutboundReceiptStatus.DRAFT.value
            if is_draft:
                open_draft_outbound_count += 1
            outbound_summaries.append(
                OutboundReceiptSummaryItem(
                    id=rec.id,
                    receipt_code=rec.receipt_code,
                    lot_code=lot.lot_code,
                    order_code=order.order_code if order else None,
                    status=rec.status,
                    issued_at_display=self._format_hcm(rec.issued_at) or "",
                    recipient_name=rec.recipient_name,
                    destination_unit=rec.destination_unit,
                    linked_transport_order_code=rec.linked_transport_order_code,
                    total_lines=len(rec.lines or []),
                    created_by_username=rec.created_by_username,
                    confirmed_by_username=rec.confirmed_by_username,
                    confirmed_at_display=self._format_hcm(rec.confirmed_at)
                    if rec.confirmed_at
                    else None,
                    version=int(rec.version or 1),
                    can_edit=(is_whs and is_draft),
                    can_confirm=(is_whs and is_draft and can_edit_lot),
                    can_cancel=(is_whs and is_draft),
                )
            )
        can_create_outbound = bool(is_whs and can_edit_lot and order_open and len(raw_lines) > 0)
        can_create_adjustment = bool(
            is_whs
            and lot.status == WarehouseLotStatus.IN_STORAGE.value
            and (order is None or order.status == ServiceOrderStatus.IN_PROGRESS.value)
        )

        from src.services.warehouse_adjustment_service import WarehouseAdjustmentService

        adj_svc = WarehouseAdjustmentService(self.db)
        raw_adjustments = sorted(
            list(getattr(lot, "adjustment_receipts", None) or []),
            key=lambda r: (r.created_at, r.id),
            reverse=True,
        )
        adjustment_summaries = [
            adj_svc._to_summary(a, actor_role=actor_role) for a in raw_adjustments
        ]
        pending_adjustment_count = sum(
            1 for a in raw_adjustments if a.status == "PENDING"
        )
        pending_surcharge_count = (
            SurchargeRepository(self.db).count_pending_for_order(order.id)
            if order is not None
            else 0
        )
        can_close_lot = bool(is_whs and lot.status == WarehouseLotStatus.IN_STORAGE.value)

        audit_items = [
            WarehouseLotAuditItem(
                id=a.id,
                action=a.action,
                previous_status=a.previous_status,
                new_status=a.new_status,
                actor_username=a.actor_username,
                actor_role=a.actor_role,
                change_summary=a.change_summary,
                created_at_display=self._format_hcm(a.created_at) or "",
            )
            for a in (lot.audit_logs or [])
        ]

        return WarehouseLotDetail(
            **summary.model_dump(),
            contact_name=lot.contact_name,
            contact_phone=lot.contact_phone,
            expected_inbound_iso=self._format_hcm_iso(lot.expected_inbound_time),
            expected_outbound_iso=self._format_hcm_iso(lot.expected_outbound_time),
            storage_requirements=lot.storage_requirements,
            handling_notes=lot.handling_notes,
            prepared_by_username=lot.prepared_by_username,
            prepared_at_display=self._format_hcm(lot.prepared_at) if lot.prepared_at else None,
            first_inbound_display=self._format_hcm(lot.first_inbound_at)
            if getattr(lot, "first_inbound_at", None)
            else None,
            open_draft_receipt_count=open_draft_count,
            open_draft_outbound_count=open_draft_outbound_count,
            pending_adjustment_count=pending_adjustment_count,
            can_edit_lot=(is_whs and can_edit_lot),
            can_add_line=(is_whs and can_add_line),
            can_create_receipt=can_create_receipt,
            can_create_outbound=can_create_outbound,
            can_create_adjustment=can_create_adjustment,
            edit_block_reason=edit_block_reason,
            lines=line_items,
            unit_totals=self._compute_unit_totals(raw_lines),
            inbound_receipts=receipt_summaries,
            outbound_receipts=outbound_summaries,
            adjustment_receipts=adjustment_summaries,
            audit_logs=audit_items,
            can_close_lot=can_close_lot,
            completed_at_display=self._format_hcm(lot.completed_at)
            if getattr(lot, "completed_at", None)
            else None,
            completed_by_username=getattr(lot, "completed_by_username", None),
            completion_note=getattr(lot, "completion_note", None),
            pending_surcharge_count=pending_surcharge_count,
            idempotent_replay=idempotent_replay,
        )

    def _assert_lot_editable(self, lot: WarehouseLot) -> None:
        can_edit, _, reason = self._evaluate_edit_permissions(lot)
        if not can_edit:
            raise BusinessRuleViolationError(
                reason or "Hồ sơ lô kho đã bị khóa chỉnh sửa."
            )

    def update_lot_details(
        self,
        lot_code: str,
        payload: WarehouseLotUpdateRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> WarehouseLotDetail:
        """WHS-01 US2: Update lot storage notes, handling notes, contact or schedule (customer locked)."""
        self._assert_whs_write(actor_role)
        now_utc = self._now_utc()

        with _WAREHOUSE_LOCK:
            self.db.expire_all()
            lot = self.repo.get_by_lot_code(lot_code)
            if lot is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ lô kho '{lot_code.strip().upper()}'."
                )
            self._assert_lot_editable(lot)

            if payload.customer_id is not None and payload.customer_id != lot.customer_id:
                raise BusinessRuleViolationError(
                    "Không thể thay đổi khách hàng của hồ sơ lô: khách hàng bị khóa cố định theo đơn kho gốc (BR-10)."
                )
            if int(lot.version or 1) != payload.version:
                raise ConflictError(
                    f"Hồ sơ lô {lot.lot_code} vừa được cập nhật bởi thao tác khác, vui lòng tải lại."
                )

            inbound_utc = (
                self._to_utc_naive(payload.expected_inbound_time)
                if payload.expected_inbound_time is not None
                else lot.expected_inbound_time
            )
            outbound_utc = (
                self._to_utc_naive(payload.expected_outbound_time)
                if payload.expected_outbound_time is not None
                else lot.expected_outbound_time
            )
            if outbound_utc <= inbound_utc:
                raise BusinessRuleViolationError(
                    "Thời điểm xuất kho dự kiến phải lớn hơn thời điểm nhập kho dự kiến."
                )

            updates = {
                "expected_inbound_time": inbound_utc,
                "expected_outbound_time": outbound_utc,
                "updated_at": now_utc,
            }
            if payload.contact_name is not None:
                updates["contact_name"] = payload.contact_name
            if payload.contact_phone is not None:
                updates["contact_phone"] = payload.contact_phone
            if payload.storage_requirements is not None:
                updates["storage_requirements"] = payload.storage_requirements or None
            if payload.handling_notes is not None:
                updates["handling_notes"] = payload.handling_notes or None

            try:
                if not self.repo.update_lot_with_version_lock(
                    lot_id=lot.id,
                    expected_version=payload.version,
                    values=updates,
                ):
                    raise ConflictError(
                        f"Xung đột đồng thời khi cập nhật hồ sơ lô {lot.lot_code}."
                    )
                self.repo.add_audit_log(
                    warehouse_lot_id=lot.id,
                    action=WarehouseAuditAction.LOT_UPDATED.value,
                    previous_status=lot.status,
                    new_status=lot.status,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role,
                    change_summary=(
                        f"Cập nhật thông tin bảo quản/kế hoạch lô {lot.lot_code}."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
                self.db.expire_all()
                fresh = self.repo.get_by_lot_code(lot.lot_code)
                order = self.repo.get_linked_order(fresh.id)
                return self._to_detail(fresh, order, actor_role=actor_role)
            except Exception as exc:
                self.db.rollback()
                logger.error("Failed updating lot %s: %s", lot.lot_code, exc, exc_info=True)
                raise

    def add_lot_line(
        self,
        lot_code: str,
        payload: WarehouseLotLineInput,
        *,
        version: Optional[int] = None,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> WarehouseLotDetail:
        """WHS-01 US2: Add a new item line to an editable lot (stock always starts at 0)."""
        self._assert_whs_write(actor_role)
        now_utc = self._now_utc()

        with _WAREHOUSE_LOCK:
            self.db.expire_all()
            lot = self.repo.get_by_lot_code(lot_code)
            if lot is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ lô kho '{lot_code.strip().upper()}'."
                )
            self._assert_lot_editable(lot)

            current_ver = int(lot.version or 1)
            if version is not None and current_ver != version:
                raise ConflictError(
                    f"Hồ sơ lô {lot.lot_code} vừa được cập nhật, vui lòng tải lại trước khi thêm dòng."
                )

            existing_codes = {
                (ln.item_code or f"ITEM-{idx:02d}").strip().upper()
                for idx, ln in enumerate(lot.lines or [], start=1)
            }
            if payload.item_code in existing_codes:
                raise BusinessRuleViolationError(
                    f"Mã hàng '{payload.item_code}' bị trùng với dòng hàng đã có trong lô {lot.lot_code}."
                )

            try:
                self.repo.add_lot_line(
                    warehouse_lot_id=lot.id,
                    item_code=payload.item_code,
                    item_description=payload.item_description,
                    counting_unit=payload.counting_unit,
                    planned_quantity=payload.planned_quantity,
                )
                if not self.repo.update_lot_with_version_lock(
                    lot_id=lot.id,
                    expected_version=current_ver,
                    values={"updated_at": now_utc},
                ):
                    raise ConflictError(
                        f"Xung đột đồng thời khi thêm dòng hàng vào lô {lot.lot_code}."
                    )
                self.repo.add_audit_log(
                    warehouse_lot_id=lot.id,
                    action=WarehouseAuditAction.LINE_ADDED.value,
                    previous_status=lot.status,
                    new_status=lot.status,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role,
                    change_summary=(
                        f"Thêm dòng hàng {payload.item_code} ({payload.item_description}: "
                        f"{payload.planned_quantity} {payload.counting_unit}, tồn ban đầu = 0)."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
                self.db.expire_all()
                fresh = self.repo.get_by_lot_code(lot.lot_code)
                order = self.repo.get_linked_order(fresh.id)
                return self._to_detail(fresh, order, actor_role=actor_role)
            except Exception as exc:
                self.db.rollback()
                logger.error("Failed adding line to lot %s: %s", lot.lot_code, exc, exc_info=True)
                raise

    def update_lot_line(
        self,
        lot_code: str,
        line_id: int,
        payload: WarehouseLotLineUpdateRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> WarehouseLotDetail:
        """
        WHS-01 US2: Update line attributes. Rejects item_code or counting_unit changes
        when has_transactions=True (line already used in a posted receipt/dispatch).
        """
        self._assert_whs_write(actor_role)
        now_utc = self._now_utc()

        with _WAREHOUSE_LOCK:
            self.db.expire_all()
            lot = self.repo.get_by_lot_code(lot_code)
            if lot is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ lô kho '{lot_code.strip().upper()}'."
                )
            self._assert_lot_editable(lot)

            target_line: Optional[WarehouseLotLine] = None
            target_idx = 0
            for idx, ln in enumerate(lot.lines or [], start=1):
                if ln.id == line_id:
                    target_line = ln
                    target_idx = idx
                    break
            if target_line is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy dòng hàng ID {line_id} trong lô {lot.lot_code}."
                )

            if int(lot.version or 1) != payload.version:
                raise ConflictError(
                    f"Hồ sơ lô {lot.lot_code} vừa được cập nhật, vui lòng tải lại."
                )

            current_code = (target_line.item_code or f"ITEM-{target_idx:02d}").strip().upper()
            has_tx = bool(getattr(target_line, "has_transactions", False))

            if has_tx:
                if payload.item_code is not None and payload.item_code != current_code:
                    raise BusinessRuleViolationError(
                        f"Dòng hàng '{current_code}' đã phát sinh giao dịch kho nên không được đổi mã hàng (WHS-01); "
                        "vui lòng thêm dòng hàng mới nếu phát sinh loại hàng khác."
                    )
                if (
                    payload.counting_unit is not None
                    and payload.counting_unit != target_line.counting_unit
                ):
                    raise BusinessRuleViolationError(
                        f"Dòng hàng '{current_code}' đã phát sinh giao dịch kho nên không được đổi đơn vị đếm (WHS-01); "
                        "vui lòng thêm dòng hàng mới nếu phát sinh đơn vị khác."
                    )

            new_code = payload.item_code if payload.item_code is not None else current_code
            for idx, ln in enumerate(lot.lines or [], start=1):
                if ln.id == target_line.id:
                    continue
                other_code = (ln.item_code or f"ITEM-{idx:02d}").strip().upper()
                if other_code == new_code:
                    raise BusinessRuleViolationError(
                        f"Mã hàng '{new_code}' đã tồn tại ở dòng khác trong cùng lô {lot.lot_code}."
                    )

            try:
                target_line.item_code = new_code
                if payload.item_description is not None:
                    target_line.item_description = payload.item_description
                if payload.counting_unit is not None and not has_tx:
                    target_line.counting_unit = payload.counting_unit
                if payload.planned_quantity is not None:
                    target_line.planned_quantity = payload.planned_quantity

                if not self.repo.update_lot_with_version_lock(
                    lot_id=lot.id,
                    expected_version=payload.version,
                    values={"updated_at": now_utc},
                ):
                    raise ConflictError(
                        f"Xung đột đồng thời khi cập nhật dòng hàng trên lô {lot.lot_code}."
                    )
                self.repo.add_audit_log(
                    warehouse_lot_id=lot.id,
                    action=WarehouseAuditAction.LINE_UPDATED.value,
                    previous_status=lot.status,
                    new_status=lot.status,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role,
                    change_summary=(
                        f"Cập nhật dòng hàng {target_line.item_code} "
                        f"({target_line.planned_quantity} {target_line.counting_unit})."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
                self.db.expire_all()
                fresh = self.repo.get_by_lot_code(lot.lot_code)
                order = self.repo.get_linked_order(fresh.id)
                return self._to_detail(fresh, order, actor_role=actor_role)
            except Exception as exc:
                self.db.rollback()
                logger.error(
                    "Failed updating line %s on lot %s: %s",
                    line_id,
                    lot.lot_code,
                    exc,
                    exc_info=True,
                )
                raise

    def create_or_prepare_lot(
        self,
        payload: WarehouseLotCreateRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> WarehouseLotDetail:
        """
        WHS-01 US1: Create or finalize preparation of the unique 1-1 WarehouseLot
        from a CONFIRMED WAREHOUSE ServiceOrder with initial stock == 0 and locked customer_id.
        """
        self._assert_whs_write(actor_role)
        now_utc = self._now_utc()

        with _WAREHOUSE_LOCK:
            self.db.expire_all()
            order = self.repo.get_order_by_code(payload.order_code)
            if order is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy đơn dịch vụ '{payload.order_code}'."
                )
            if order.service_type != "WAREHOUSE":
                raise BusinessRuleViolationError(
                    f"Đơn dịch vụ {order.order_code} không thuộc dịch vụ kho (hiện tại: {order.service_type})."
                )
            if order.status in {ServiceOrderStatus.CANCELLED.value, ServiceOrderStatus.COMPLETED.value}:
                raise BusinessRuleViolationError(
                    f"Không thể tạo lô từ đơn kho đã ở trạng thái {order.status}."
                )
            if payload.customer_id is not None and payload.customer_id != order.customer_id:
                raise BusinessRuleViolationError(
                    "Không thể gắn khách hàng khác cho hồ sơ lô: khách hàng phải khớp 100% với đơn kho gốc (BR-10)."
                )

            existing_lot = (
                self.repo.get_by_lot_code(order.warehouse_lot.lot_code)
                if order.linked_warehouse_lot_id and order.warehouse_lot is not None
                else None
            )

            default_in = (
                existing_lot.expected_inbound_time
                if existing_lot is not None
                else now_utc + timedelta(hours=1)
            )
            default_out = (
                existing_lot.expected_outbound_time
                if existing_lot is not None
                else default_in + timedelta(hours=24)
            )
            inbound_utc = (
                self._to_utc_naive(payload.expected_inbound_time)
                if payload.expected_inbound_time is not None
                else default_in
            )
            outbound_utc = (
                self._to_utc_naive(payload.expected_outbound_time)
                if payload.expected_outbound_time is not None
                else default_out
            )
            if outbound_utc <= inbound_utc:
                raise BusinessRuleViolationError(
                    "Thời điểm xuất kho dự kiến phải lớn hơn thời điểm nhập kho dự kiến."
                )

            if existing_lot is not None:
                if (
                    existing_lot.prepared_at is not None
                    or (
                        payload.idempotency_key
                        and existing_lot.preparation_idempotency_key == payload.idempotency_key
                    )
                ):
                    logger.info(
                        "WHS-01 idempotent 1-1 lot replay on order %s -> existing lot %s",
                        order.order_code,
                        existing_lot.lot_code,
                    )
                    return self._to_detail(
                        existing_lot,
                        order,
                        actor_role=actor_role,
                        idempotent_replay=True,
                    )

                if existing_lot.status != WarehouseLotStatus.WAITING_RECEIPT.value or any(
                    bool(getattr(ln, "has_transactions", False))
                    for ln in (existing_lot.lines or [])
                ):
                    return self._to_detail(
                        existing_lot,
                        order,
                        actor_role=actor_role,
                        idempotent_replay=True,
                    )

                try:
                    self.repo.replace_untransacted_lines(
                        lot=existing_lot,
                        line_inputs=[ln.model_dump() for ln in payload.lines],
                    )
                    updated = self.repo.update_lot_with_version_lock(
                        lot_id=existing_lot.id,
                        expected_version=int(existing_lot.version or 1),
                        values={
                            "expected_inbound_time": inbound_utc,
                            "expected_outbound_time": outbound_utc,
                            "storage_requirements": payload.storage_requirements,
                            "handling_notes": payload.handling_notes,
                            "prepared_by_user_id": actor_user_id,
                            "prepared_by_username": actor_username,
                            "prepared_at": now_utc,
                            "preparation_idempotency_key": payload.idempotency_key,
                            "updated_at": now_utc,
                        },
                    )
                    if not updated:
                        raise ConflictError(
                            f"Xung đột đồng thời khi chuẩn bị hồ sơ lô {existing_lot.lot_code}."
                        )
                    self.repo.add_audit_log(
                        warehouse_lot_id=existing_lot.id,
                        action=WarehouseAuditAction.LOT_PREPARED.value,
                        previous_status=existing_lot.status,
                        new_status=existing_lot.status,
                        actor_user_id=actor_user_id,
                        actor_username=actor_username,
                        actor_role=actor_role,
                        change_summary=(
                            f"WHS chuẩn bị hồ sơ lô 1-1 cho đơn {order.order_code} với {len(payload.lines)} dòng hàng (tồn ban đầu = 0)."
                        ),
                        created_at=now_utc,
                    )
                    self.db.commit()
                except Exception as exc:
                    self.db.rollback()
                    logger.error(
                        "Failed preparing warehouse lot %s: %s",
                        existing_lot.lot_code,
                        exc,
                        exc_info=True,
                    )
                    raise

                self.db.expire_all()
                fresh = self.repo.get_by_lot_code(existing_lot.lot_code)
                fresh_order = self.repo.get_linked_order(fresh.id)
                return self._to_detail(fresh, fresh_order, actor_role=actor_role)

            # Create brand-new 1-1 WarehouseLot for unlinked CONFIRMED WAREHOUSE order
            snap = order.customer_snapshot
            cust = order.customer
            lot_code = self._generate_lot_code(now_utc)
            cargo_desc = ", ".join(
                f"{ln.item_description} ({ln.planned_quantity} {ln.counting_unit})"
                for ln in payload.lines
            )[:500]
            try:
                lot = WarehouseLot(
                    lot_code=lot_code,
                    customer_id=order.customer_id,
                    status=WarehouseLotStatus.WAITING_RECEIPT.value,
                    cargo_description=cargo_desc or order.scope_summary[:500],
                    expected_inbound_time=inbound_utc,
                    expected_outbound_time=outbound_utc,
                    contact_name=(
                        (snap.snapshot_contact_name if snap else None)
                        or (cust.contact_name if cust else None)
                        or (cust.name if cust else "Khách hàng")
                    )[:200],
                    contact_phone=(
                        (snap.snapshot_phone if snap else None)
                        or (cust.phone_raw if cust else None)
                        or "0900000000"
                    )[:20],
                    storage_requirements=payload.storage_requirements,
                    handling_notes=payload.handling_notes,
                    prepared_by_user_id=actor_user_id,
                    prepared_by_username=actor_username,
                    prepared_at=now_utc,
                    preparation_idempotency_key=payload.idempotency_key,
                    version=1,
                    created_at=now_utc,
                    updated_at=now_utc,
                )
                for ln in payload.lines:
                    lot.lines.append(
                        WarehouseLotLine(
                            item_code=ln.item_code,
                            item_description=ln.item_description,
                            counting_unit=ln.counting_unit,
                            planned_quantity=ln.planned_quantity,
                            current_stock_quantity=0,
                            has_transactions=False,
                        )
                    )
                self.db.add(lot)
                self.db.flush()

                linked = self.repo.link_order_to_lot_inline(order_id=order.id, lot_id=lot.id)
                if not linked:
                    raise ConflictError(
                        f"Đơn kho {order.order_code} vừa được tạo lô từ một phiên thao tác khác (NFR-05)."
                    )
                self.repo.add_audit_log(
                    warehouse_lot_id=lot.id,
                    action=WarehouseAuditAction.LOT_CREATED.value,
                    previous_status=None,
                    new_status=WarehouseLotStatus.WAITING_RECEIPT.value,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role,
                    change_summary=(
                        f"Tạo hồ sơ lô {lot.lot_code} (1-1) từ đơn kho {order.order_code}, "
                        f"khách hàng ID={order.customer_id}, {len(payload.lines)} dòng hàng, tồn kho ban đầu = 0."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except Exception as exc:
                self.db.rollback()
                logger.error(
                    "Failed creating warehouse lot for order %s: %s",
                    order.order_code,
                    exc,
                    exc_info=True,
                )
                raise

            self.db.expire_all()
            fresh = self.repo.get_by_lot_code(lot_code)
            fresh_order = self.repo.get_linked_order(fresh.id)
            return self._to_detail(fresh, fresh_order, actor_role=actor_role)

    def get_lot_detail(
        self, lot_code: str, *, actor_role: Optional[str]
    ) -> WarehouseLotDetail:
        self._assert_read_access(actor_role)
        lot = self.repo.get_by_lot_code(lot_code)
        if lot is None:
            raise EntityNotFoundError(
                f"Không tìm thấy hồ sơ lô kho '{lot_code.strip().upper()}'."
            )
        order = self.repo.get_linked_order(lot.id)
        return self._to_detail(lot, order, actor_role=actor_role)

    def list_pending_warehouse_orders(
        self,
        *,
        actor_role: Optional[str],
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 10,
    ) -> Tuple[List[WarehousePendingOrderItem], int]:
        self._assert_read_access(actor_role)
        rows, total = self.repo.list_pending_warehouse_orders(
            search=search, page=page, page_size=page_size
        )
        items: List[WarehousePendingOrderItem] = []
        for order in rows:
            cust = order.customer
            lot = order.warehouse_lot
            schedule = (
                f"{self._format_hcm(lot.expected_inbound_time)} → {self._format_hcm(lot.expected_outbound_time)}"
                if lot is not None
                else (order.committed_schedule_summary or "-")
            )
            items.append(
                WarehousePendingOrderItem(
                    order_code=order.order_code,
                    status=order.status,
                    customer_id=order.customer_id,
                    customer_name=cust.name if cust else "Khách hàng",
                    customer_code=cust.customer_code if cust else "-",
                    linked_lot_code=lot.lot_code if lot else None,
                    lot_prepared=bool(lot is not None and lot.prepared_at is not None),
                    expected_schedule_display=schedule,
                )
            )
        return items, total

    def list_warehouse_lots(
        self,
        *,
        actor_role: Optional[str],
        status: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
    ) -> Tuple[List[WarehouseLotSummaryItem], int]:
        self._assert_read_access(actor_role)
        lots, total = self.repo.list_paginated_lots(
            status=status, search=search, page=page, page_size=page_size
        )
        orders_map = self.repo.get_orders_map_for_lots([lot.id for lot in lots])
        items = [self._to_summary(lot, orders_map.get(lot.id)) for lot in lots]
        return items, total

    # ------------------------------------------------------------------
    # WHS-06: Readiness Checklist & Warehouse Lot Completion
    # ------------------------------------------------------------------

    def _build_completion_readiness(
        self, lot: WarehouseLot, order: Optional[ServiceOrder]
    ) -> WarehouseLotCompletionReadiness:
        raw_data = self.repo.get_completion_readiness_data(lot.id)
        raw_stock_lines = raw_data["lines_with_stock"]
        # Match item_code fallback consistently with _to_detail
        all_lines = list(lot.lines or [])
        line_code_map = {
            ln.id: (ln.item_code or f"ITEM-{idx:02d}").strip().upper()
            for idx, ln in enumerate(all_lines, start=1)
        }
        lines_with_stock = [
            WarehouseLotLineStockItem(
                line_id=ln.id,
                item_code=line_code_map.get(ln.id, ln.item_code or f"LINE-{ln.id}"),
                item_description=ln.item_description,
                counting_unit=ln.counting_unit,
                current_stock_quantity=int(ln.current_stock_quantity),
            )
            for ln in raw_stock_lines
        ]
        open_draft_inbounds = list(raw_data["open_draft_inbound_codes"])
        open_draft_outbounds = list(raw_data["open_draft_outbound_codes"])
        pending_adjustments = list(raw_data["pending_adjustment_codes"])
        pending_surcharges = (
            SurchargeRepository(self.db).list_pending_codes_for_order(order.id)
            if order is not None
            else []
        )

        blockers: List[str] = []
        if lot.status == WarehouseLotStatus.WAITING_RECEIPT.value:
            blockers.append(
                "Lô kho đang ở trạng thái WAITING_RECEIPT (chưa phát sinh nhập kho thực tế; "
                "nếu khách hủy trước thực hiện hãy xử lý theo quy trình hủy đơn BR-15)."
            )
        elif lot.status == WarehouseLotStatus.COMPLETED.value:
            blockers.append("Lô kho đã được đóng hoàn tất (COMPLETED) trước đó.")
        elif lot.status == WarehouseLotStatus.CANCELLED.value:
            blockers.append("Lô kho đã bị hủy (CANCELLED), không thể kết thúc dịch vụ.")
        elif lot.status != WarehouseLotStatus.IN_STORAGE.value:
            blockers.append(f"Lô kho đang ở trạng thái {lot.status}, cần trạng thái IN_STORAGE.")

        if (
            order is not None
            and lot.status == WarehouseLotStatus.IN_STORAGE.value
            and order.status != ServiceOrderStatus.IN_PROGRESS.value
        ):
            blockers.append(
                f"Đơn dịch vụ liên kết {order.order_code} đang ở trạng thái {order.status} (cần IN_PROGRESS)."
            )

        if lines_with_stock:
            stock_desc = ", ".join(
                f"{it.item_code} ({it.current_stock_quantity} {it.counting_unit})"
                for it in lines_with_stock
            )
            blockers.append(
                f"Còn {len(lines_with_stock)} dòng hàng có tồn kho lớn hơn 0 cần xuất hết hoặc điều chỉnh: {stock_desc}."
            )

        if open_draft_inbounds:
            blockers.append(
                f"Còn {len(open_draft_inbounds)} phiếu nhập nháp (DRAFT) cần xác nhận hoặc hủy: {', '.join(open_draft_inbounds)}."
            )

        if open_draft_outbounds:
            blockers.append(
                f"Còn {len(open_draft_outbounds)} phiếu xuất nháp (DRAFT) cần xác nhận hoặc hủy: {', '.join(open_draft_outbounds)}."
            )

        if pending_adjustments:
            blockers.append(
                f"Còn {len(pending_adjustments)} chứng từ điều chỉnh chờ quản lý duyệt (PENDING): {', '.join(pending_adjustments)}."
            )

        if pending_surcharges:
            blockers.append(
                f"Còn {len(pending_surcharges)} đề nghị phụ phí chờ quản lý duyệt (PENDING): {', '.join(pending_surcharges)}."
            )

        can_complete = len(blockers) == 0
        return WarehouseLotCompletionReadiness(
            lot_code=lot.lot_code,
            lot_status=lot.status,
            order_code=order.order_code if order else None,
            order_status=order.status if order else None,
            can_complete=can_complete,
            blocker_summary=" ".join(blockers) if blockers else None,
            lines_with_stock=lines_with_stock,
            open_draft_inbound_codes=open_draft_inbounds,
            open_draft_outbound_codes=open_draft_outbounds,
            pending_adjustment_codes=pending_adjustments,
            pending_surcharge_codes=pending_surcharges,
        )

    def get_completion_readiness(
        self, lot_code: str, *, actor_role: Optional[str]
    ) -> WarehouseLotCompletionReadiness:
        """WHS-06 FR-001: Evaluate real-time readiness checklist for closing a WarehouseLot."""
        self._assert_read_access(actor_role)
        lot = self.repo.get_by_lot_code(lot_code)
        if lot is None:
            raise EntityNotFoundError(
                f"Không tìm thấy hồ sơ lô kho '{lot_code.strip().upper()}'."
            )
        order = self.repo.get_linked_order(lot.id)
        return self._build_completion_readiness(lot, order)

    def complete_lot(
        self,
        lot_code: str,
        payload: WarehouseLotCompleteRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> WarehouseLotDetail:
        """
        WHS-06 FR-002..FR-006: Atomically close an IN_STORAGE WarehouseLot (stock=0,
        zero DRAFT receipts, zero PENDING adjustments/surcharges, explicit confirmation)
        and synchronize linked ServiceOrder to COMPLETED while preserving payment balance (BR-06).
        """
        self._assert_whs_write(actor_role)
        now_utc = self._now_utc()

        with _WAREHOUSE_LOCK:
            self.db.expire_all()
            lot = self.repo.get_by_lot_code(lot_code)
            if lot is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ lô kho '{lot_code.strip().upper()}'."
                )
            order = self.repo.get_linked_order(lot.id)

            # NFR-05 Idempotent replay if already COMPLETED with matching idempotency_key
            if (
                payload.idempotency_key
                and lot.status == WarehouseLotStatus.COMPLETED.value
                and lot.completion_idempotency_key == payload.idempotency_key
            ):
                logger.info(
                    "WHS-06 idempotent completion replay for lot %s",
                    lot.lot_code,
                )
                return self._to_detail(
                    lot,
                    order,
                    actor_role=actor_role,
                    idempotent_replay=True,
                )

            # Check CAS version first so concurrent second call with stale version receives 409 Conflict
            if lot.version != payload.version:
                raise ConflictError(
                    f"Lô kho {lot.lot_code} đã được cập nhật bởi phiên khác. Vui lòng tải lại trang và thử lại."
                )

            readiness = self._build_completion_readiness(lot, order)
            if not readiness.can_complete:
                raise BusinessRuleViolationError(
                    readiness.blocker_summary
                    or f"Lô kho {lot.lot_code} chưa đủ điều kiện kết thúc dịch vụ (WHS-06)."
                )

            try:
                updated = self.repo.confirm_completion_with_version_lock(
                    lot_id=lot.id,
                    expected_version=payload.version,
                    completed_at=now_utc,
                    completed_by_user_id=actor_user_id,
                    completed_by_username=actor_username,
                    completion_note=payload.completion_note,
                    completion_idempotency_key=payload.idempotency_key,
                )
                if not updated:
                    raise ConflictError(
                        f"Xung đột đồng thời khi kết thúc dịch vụ lô kho {lot.lot_code}. Vui lòng tải lại trang."
                    )

                prev_order_status = order.status if order is not None else None
                if order is not None:
                    self.repo.sync_order_completed_warehouse(service_order_id=order.id)

                summary_note = (
                    f" Ghi chú đóng lô: {payload.completion_note}."
                    if payload.completion_note
                    else ""
                )
                order_part = (
                    f" Đồng bộ đơn kho {order.order_code} sang COMPLETED (BR-06)."
                    if order is not None
                    else ""
                )
                self.repo.add_audit_log(
                    warehouse_lot_id=lot.id,
                    action=WarehouseAuditAction.LOT_COMPLETED.value,
                    previous_status=WarehouseLotStatus.IN_STORAGE.value,
                    new_status=WarehouseLotStatus.COMPLETED.value,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role or UserRole.WHS.value,
                    change_summary=(
                        f"Lô kho {lot.lot_code} kết thúc dịch vụ (IN_STORAGE -> COMPLETED). "
                        f"Đã xác nhận không còn đợt nhận hàng tiếp theo.{order_part}{summary_note}"
                    ),
                    created_at=now_utc,
                )

                if order is not None:
                    self.repo.add_service_order_audit_log(
                        service_order_id=order.id,
                        action=ServiceOrderAuditAction.WAREHOUSE_LOT_COMPLETED.value,
                        previous_status=prev_order_status,
                        new_status=ServiceOrderStatus.COMPLETED.value,
                        actor_user_id=actor_user_id,
                        actor_username=actor_username,
                        reason="Kết thúc dịch vụ kho (WHS-06)",
                        change_summary=(
                            f"Đơn dịch vụ kho {order.order_code} hoàn tất đồng bộ khi lô {lot.lot_code} "
                            f"kết thúc dịch vụ (WHS-06); giữ nguyên thông tin thanh toán/công nợ (BR-06)."
                        ),
                        created_at=now_utc,
                    )

                self.db.commit()
                self.db.expire_all()
                fresh = self.repo.get_by_lot_code(lot.lot_code)
                fresh_order = self.repo.get_linked_order(fresh.id)
                logger.info(
                    "WHS-06 completed lot %s by user %s",
                    fresh.lot_code,
                    actor_username,
                )
                return self._to_detail(
                    fresh,
                    fresh_order,
                    actor_role=actor_role,
                    idempotent_replay=False,
                )
            except Exception as exc:
                self.db.rollback()
                logger.error(
                    "Failed completing warehouse lot %s: %s",
                    lot.lot_code,
                    exc,
                    exc_info=True,
                )
                raise
