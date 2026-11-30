from datetime import datetime, timedelta, timezone
import json
from typing import List, Optional, Tuple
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
from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.trip import TripStatus
from src.models.user import UserRole
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine, WarehouseLotStatus
from src.models.warehouse_lot_audit import WarehouseAuditAction
from src.models.warehouse_outbound import (
    OutboundReceiptStatus,
    WarehouseOutboundReceipt,
    WarehouseOutboundReceiptLine,
)
from src.repositories.warehouse_outbound_repo import WarehouseOutboundRepository
from src.schemas.warehouse_outbound import (
    OutboundReceiptCancelRequest,
    OutboundReceiptConfirmRequest,
    OutboundReceiptDetail,
    OutboundReceiptDraftRequest,
    OutboundReceiptLineInput,
    OutboundReceiptLineOutput,
    OutboundReceiptSummaryItem,
    OutboundTransportSummary,
)
from src.services.warehouse_service import _WAREHOUSE_LOCK

logger = get_logger("warehouse_outbound_service")

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
_READ_ROLES = {
    UserRole.WHS.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
}
_MAX_FUTURE_TOLERANCE = timedelta(minutes=15)


class WarehouseOutboundService:
    """
    Business logic for WHS-03 Partial Outbound Release:
    non-reserving DRAFT, atomic non-negative stock deduction (NFR-05),
    lot-line-order integrity (BR-10), transport order validation (WHS-04),
    and zero-stock open lot continuation until WHS-06.
    """

    def __init__(self, db: Session):
        self.db = db
        self.repo = WarehouseOutboundRepository(db)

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
                "Chỉ nhân viên kho (WHS) được phép lập, sửa, hủy hoặc xác nhận phiếu xuất kho (NFR-01)."
            )

    @staticmethod
    def _assert_read_access(actor_role: Optional[str]) -> None:
        if actor_role not in _READ_ROLES:
            raise PermissionDeniedError(
                "Bạn không có quyền xem thông tin phiếu xuất kho (NFR-01)."
            )

    def _generate_receipt_code(self, now_utc: datetime) -> str:
        prefix = f"GIN-{now_utc.replace(tzinfo=timezone.utc).astimezone(HCM_TZ).strftime('%Y%m%d')}"
        for _ in range(25):
            candidate = f"{prefix}-{uuid.uuid4().hex[:6].upper()}"
            if not self.repo.exists_receipt_code(candidate):
                return candidate
        raise RuntimeError("Could not allocate unique WarehouseOutboundReceipt code.")

    @staticmethod
    def _validate_lot_and_order_open(
        lot: WarehouseLot, order: Optional[ServiceOrder]
    ) -> None:
        if lot.status in (
            WarehouseLotStatus.COMPLETED.value,
            WarehouseLotStatus.CANCELLED.value,
        ):
            raise BusinessRuleViolationError(
                f"Lô hàng '{lot.lot_code}' đang ở trạng thái {lot.status}, không thể lập hoặc xác nhận phiếu xuất."
            )
        if order is not None:
            if order.service_type != "WAREHOUSE":
                raise BusinessRuleViolationError(
                    f"Đơn hàng '{order.order_code}' không phải đơn dịch vụ Kho trung chuyển (WAREHOUSE)."
                )
            if order.status not in (
                ServiceOrderStatus.CONFIRMED.value,
                ServiceOrderStatus.IN_PROGRESS.value,
            ):
                raise BusinessRuleViolationError(
                    f"Đơn hàng '{order.order_code}' đang ở trạng thái {order.status}; chỉ đơn đang mở mới được xuất kho."
                )

    def _validate_issued_at(self, issued_at: datetime) -> datetime:
        utc_issued = self._to_utc_naive(issued_at)
        now_utc = self._now_utc()
        if utc_issued > now_utc + _MAX_FUTURE_TOLERANCE:
            raise BusinessRuleViolationError(
                "Thời điểm xuất kho không được vượt quá thời điểm hiện tại (+15 phút)."
            )
        return utc_issued

    @staticmethod
    def _extract_pickup_delivery(order: ServiceOrder) -> Tuple[Optional[str], Optional[str]]:
        if order.trip is not None:
            return order.trip.pickup_address, order.trip.delivery_address
        req = order.service_request
        if req is not None and req.service_details_json:
            try:
                details = json.loads(req.service_details_json)
                return details.get("pickup_location"), details.get("dropoff_location")
            except (TypeError, ValueError):
                return None, None
        return None, None

    @classmethod
    def _is_warehouse_pickup(cls, order: ServiceOrder) -> bool:
        pickup, _ = cls._extract_pickup_delivery(order)
        if not pickup:
            return False
        low = pickup.strip().lower()
        return ("kho" in low) or ("warehouse" in low)

    @classmethod
    def _to_transport_summary(
        cls, order: Optional[ServiceOrder]
    ) -> Optional[OutboundTransportSummary]:
        if order is None:
            return None
        pickup, delivery = cls._extract_pickup_delivery(order)
        return OutboundTransportSummary(
            order_code=order.order_code,
            trip_reference_code=order.trip.reference_code if order.trip else None,
            order_status=order.status,
            trip_status=order.trip.status if order.trip else None,
            pickup_address=pickup,
            delivery_address=delivery,
        )

    def _validate_and_resolve_transport_order(
        self, lot: WarehouseLot, order_code: Optional[str]
    ) -> Optional[ServiceOrder]:
        clean = (order_code or "").strip().upper()
        if not clean:
            return None
        t_order = self.repo.get_transport_order_by_code(clean)
        if t_order is None:
            raise BusinessRuleViolationError(
                f"Không tìm thấy đơn vận tải liên kết '{clean}'."
            )
        if t_order.service_type != "FREIGHT":
            raise BusinessRuleViolationError(
                f"Đơn '{clean}' không phải đơn vận tải hàng hóa (FREIGHT); chỉ đơn vận tải mới được gắn vào phiếu xuất (POL-WHS-001)."
            )
        if t_order.customer_id != lot.customer_id:
            raise BusinessRuleViolationError(
                f"Đơn vận tải '{clean}' thuộc khách hàng khác với lô kho '{lot.lot_code}' (WHS-04)."
            )
        if t_order.status == ServiceOrderStatus.CANCELLED.value or (
            t_order.trip is not None and t_order.trip.status == TripStatus.CANCELLED.value
        ):
            raise BusinessRuleViolationError(
                f"Đơn vận tải '{clean}' đã bị hủy (CANCELLED), không thể liên kết."
            )
        if not self._is_warehouse_pickup(t_order):
            raise BusinessRuleViolationError(
                f"Đơn vận tải '{clean}' không có điểm lấy hàng là kho trung chuyển (POL-WHS-001)."
            )
        return t_order

    @staticmethod
    def _build_and_validate_lines(
        lot: WarehouseLot,
        line_inputs: List[OutboundReceiptLineInput],
    ) -> List[WarehouseOutboundReceiptLine]:
        if not line_inputs:
            raise BusinessRuleViolationError(
                "Phiếu xuất phải có ít nhất một dòng hàng với số lượng xuất > 0."
            )
        lot_lines_by_id = {int(ln.id): ln for ln in (lot.lines or [])}
        seen_ids = set()
        built: List[WarehouseOutboundReceiptLine] = []

        for idx, item in enumerate(line_inputs, start=1):
            lid = int(item.warehouse_lot_line_id)
            if lid in seen_ids:
                raise BusinessRuleViolationError(
                    "Không được chọn trùng cùng một dòng hàng nhiều lần trong cùng một phiếu xuất."
                )
            seen_ids.add(lid)
            lot_line = lot_lines_by_id.get(lid)
            if lot_line is None:
                raise BusinessRuleViolationError(
                    f"Dòng hàng #{lid} không thuộc lô kho '{lot.lot_code}' hoặc thuộc khách hàng khác (BR-10)."
                )
            qty = int(item.issued_quantity)
            if qty <= 0:
                raise BusinessRuleViolationError(
                    "Số lượng xuất trên từng dòng phải là số nguyên dương (> 0)."
                )
            effective_code = (lot_line.item_code or f"ITEM-{idx:02d}").strip().upper()
            built.append(
                WarehouseOutboundReceiptLine(
                    warehouse_lot_line_id=lot_line.id,
                    item_code_snapshot=effective_code,
                    item_description_snapshot=lot_line.item_description,
                    counting_unit_snapshot=lot_line.counting_unit,
                    issued_quantity=qty,
                    line_notes=item.line_notes,
                )
            )
        return built

    def _to_summary(
        self,
        receipt: WarehouseOutboundReceipt,
        *,
        actor_role: Optional[str],
    ) -> OutboundReceiptSummaryItem:
        lot = receipt.warehouse_lot
        order = receipt.service_order
        is_whs = actor_role == UserRole.WHS.value
        is_draft = receipt.status == OutboundReceiptStatus.DRAFT.value
        lot_open = bool(
            lot is not None
            and lot.status
            not in (
                WarehouseLotStatus.COMPLETED.value,
                WarehouseLotStatus.CANCELLED.value,
            )
        )
        return OutboundReceiptSummaryItem(
            id=receipt.id,
            receipt_code=receipt.receipt_code,
            lot_code=lot.lot_code if lot else "",
            order_code=order.order_code if order else None,
            status=receipt.status,
            issued_at_display=self._format_hcm(receipt.issued_at) or "",
            recipient_name=receipt.recipient_name,
            destination_unit=receipt.destination_unit,
            linked_transport_order_code=receipt.linked_transport_order_code,
            total_lines=len(receipt.lines or []),
            created_by_username=receipt.created_by_username,
            confirmed_by_username=receipt.confirmed_by_username,
            confirmed_at_display=self._format_hcm(receipt.confirmed_at)
            if receipt.confirmed_at
            else None,
            version=int(receipt.version or 1),
            can_edit=(is_whs and is_draft),
            can_confirm=(is_whs and is_draft and lot_open),
            can_cancel=(is_whs and is_draft),
        )

    def _to_detail(
        self,
        receipt: WarehouseOutboundReceipt,
        *,
        actor_role: Optional[str],
        idempotent_replay: bool = False,
    ) -> OutboundReceiptDetail:
        summary = self._to_summary(receipt, actor_role=actor_role)
        line_outputs: List[OutboundReceiptLineOutput] = []
        for ln in receipt.lines or []:
            live_line = ln.warehouse_lot_line
            live_stock = int(live_line.current_stock_quantity) if live_line else 0
            line_outputs.append(
                OutboundReceiptLineOutput(
                    id=ln.id,
                    warehouse_lot_line_id=ln.warehouse_lot_line_id,
                    item_code=ln.item_code_snapshot,
                    item_description=ln.item_description_snapshot,
                    counting_unit=ln.counting_unit_snapshot,
                    issued_quantity=int(ln.issued_quantity),
                    live_stock_quantity=live_stock,
                    line_notes=ln.line_notes,
                )
            )
        return OutboundReceiptDetail(
            **summary.model_dump(),
            issued_at_iso=self._format_hcm_iso(receipt.issued_at),
            notes=receipt.notes,
            cancel_reason=receipt.cancel_reason,
            cancelled_by_username=receipt.cancelled_by_username,
            cancelled_at_display=self._format_hcm(receipt.cancelled_at)
            if receipt.cancelled_at
            else None,
            linked_transport=self._to_transport_summary(receipt.linked_transport_order),
            lines=line_outputs,
            idempotent_replay=idempotent_replay,
        )

    def list_lot_outbound_receipts(
        self,
        lot_code: str,
        *,
        actor_role: Optional[str],
        status_filter: Optional[str] = None,
    ) -> List[OutboundReceiptSummaryItem]:
        self._assert_read_access(actor_role)
        lot = self.repo.get_lot_by_code(lot_code)
        if lot is None:
            raise EntityNotFoundError(
                f"Không tìm thấy hồ sơ lô kho '{lot_code.strip().upper()}'."
            )
        rows = self.repo.list_by_lot_id(lot.id, status_filter=status_filter)
        return [self._to_summary(r, actor_role=actor_role) for r in rows]

    def list_transport_candidates(
        self, lot_code: str, *, actor_role: Optional[str]
    ) -> List[OutboundTransportSummary]:
        self._assert_read_access(actor_role)
        lot = self.repo.get_lot_by_code(lot_code)
        if lot is None:
            raise EntityNotFoundError(
                f"Không tìm thấy hồ sơ lô kho '{lot_code.strip().upper()}'."
            )
        candidates = self.repo.list_freight_orders_for_customer(lot.customer_id)
        items: List[OutboundTransportSummary] = []
        for ord_row in candidates:
            if ord_row.trip is not None and ord_row.trip.status == TripStatus.CANCELLED.value:
                continue
            if not self._is_warehouse_pickup(ord_row):
                continue
            summary = self._to_transport_summary(ord_row)
            if summary is not None:
                items.append(summary)
        return items

    def get_receipt_detail(
        self, receipt_code: str, *, actor_role: Optional[str]
    ) -> OutboundReceiptDetail:
        self._assert_read_access(actor_role)
        receipt = self.repo.get_by_receipt_code(receipt_code)
        if receipt is None:
            raise EntityNotFoundError(
                f"Không tìm thấy phiếu xuất kho '{receipt_code.strip().upper()}'."
            )
        return self._to_detail(receipt, actor_role=actor_role)

    def create_draft_receipt(
        self,
        lot_code: str,
        payload: OutboundReceiptDraftRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> OutboundReceiptDetail:
        self._assert_whs_write(actor_role)
        with _WAREHOUSE_LOCK:
            lot = self.repo.get_lot_by_code(lot_code)
            if lot is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ lô kho '{lot_code.strip().upper()}'."
                )
            order = self.repo.get_linked_order(lot.id)
            self._validate_lot_and_order_open(lot, order)
            utc_issued = self._validate_issued_at(payload.issued_at)
            t_order = self._validate_and_resolve_transport_order(
                lot, payload.linked_transport_order_code
            )
            built_lines = self._build_and_validate_lines(lot, payload.lines)

            now_utc = self._now_utc()
            receipt_code = self._generate_receipt_code(now_utc)
            receipt = WarehouseOutboundReceipt(
                receipt_code=receipt_code,
                warehouse_lot_id=lot.id,
                service_order_id=order.id if order else None,
                linked_transport_order_id=t_order.id if t_order else None,
                linked_transport_order_code=t_order.order_code if t_order else None,
                status=OutboundReceiptStatus.DRAFT.value,
                issued_at=utc_issued,
                recipient_name=payload.recipient_name,
                destination_unit=payload.destination_unit,
                notes=payload.notes,
                created_by_user_id=actor_user_id,
                created_by_username=actor_username,
                version=1,
                created_at=now_utc,
                updated_at=now_utc,
                lines=built_lines,
            )
            try:
                self.db.add(receipt)
                self.db.flush()
                self.repo.add_audit_log(
                    warehouse_lot_id=lot.id,
                    action=WarehouseAuditAction.RELEASE_DRAFT_CREATED.value,
                    previous_status=None,
                    new_status=OutboundReceiptStatus.DRAFT.value,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role or UserRole.WHS.value,
                    change_summary=(
                        f"Lập phiếu xuất nháp {receipt_code} ({len(built_lines)} dòng, không giữ tồn) "
                        f"cho người nhận {payload.recipient_name}."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise

            logger.info(
                "Created DRAFT outbound receipt %s for lot %s by %s",
                receipt_code,
                lot.lot_code,
                actor_username,
            )
            self.db.expire_all()
            fresh = self.repo.get_by_receipt_code(receipt_code)
            return self._to_detail(fresh, actor_role=actor_role)

    def confirm_receipt(
        self,
        receipt_code: str,
        payload: OutboundReceiptConfirmRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> OutboundReceiptDetail:
        self._assert_whs_write(actor_role)
        clean_code = receipt_code.strip().upper()
        clean_key = (payload.idempotency_key or "").strip()[:80] or None

        with _WAREHOUSE_LOCK:
            receipt = self.repo.get_by_receipt_code(clean_code)
            if receipt is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy phiếu xuất kho '{clean_code}'."
                )

            if receipt.status == OutboundReceiptStatus.POSTED.value:
                logger.info(
                    "Idempotent replay on already POSTED outbound receipt %s by %s",
                    clean_code,
                    actor_username,
                )
                return self._to_detail(
                    receipt, actor_role=actor_role, idempotent_replay=True
                )

            if receipt.status == OutboundReceiptStatus.CANCELLED.value:
                raise BusinessRuleViolationError(
                    f"Phiếu xuất '{clean_code}' đã bị hủy (CANCELLED), không thể xác nhận."
                )

            if clean_key and receipt.confirm_idempotency_key == clean_key:
                return self._to_detail(
                    receipt, actor_role=actor_role, idempotent_replay=True
                )

            if int(receipt.version or 1) != int(payload.version):
                raise ConflictError(
                    "Phiên bản phiếu xuất vừa thay đổi đồng thời. Vui lòng tải lại trang."
                )

            lot = self.repo.get_lot_by_code(receipt.warehouse_lot.lot_code)
            order = self.repo.get_linked_order(lot.id)
            self._validate_lot_and_order_open(lot, order)
            if receipt.linked_transport_order_code:
                self._validate_and_resolve_transport_order(
                    lot, receipt.linked_transport_order_code
                )

            r_lines = list(receipt.lines or [])
            if not r_lines:
                raise BusinessRuleViolationError(
                    "Phiếu xuất không có dòng hàng nào; không thể xác nhận POSTED."
                )

            lot_lines_by_id = {int(ln.id): ln for ln in (lot.lines or [])}
            shortfalls: List[str] = []
            for rline in r_lines:
                lline = lot_lines_by_id.get(int(rline.warehouse_lot_line_id))
                if lline is None or int(lline.warehouse_lot_id) != int(lot.id):
                    raise BusinessRuleViolationError(
                        "Dòng hàng trên phiếu xuất không thuộc lô kho hợp lệ (BR-10)."
                    )
                if lline.counting_unit != rline.counting_unit_snapshot:
                    raise BusinessRuleViolationError(
                        f"Đơn vị đếm dòng hàng '{lline.item_code}' không khớp với lô (FAQ-WHS-001)."
                    )
                if int(rline.issued_quantity) <= 0:
                    raise BusinessRuleViolationError(
                        "Số lượng xuất phải là số nguyên dương (> 0)."
                    )
                if int(lline.current_stock_quantity) < int(rline.issued_quantity):
                    shortfalls.append(
                        f"{rline.item_code_snapshot}: yêu cầu {rline.issued_quantity} {rline.counting_unit_snapshot}, tồn hiện tại mới là {lline.current_stock_quantity}"
                    )

            if shortfalls:
                raise ConflictError(
                    "Không đủ tồn kho tại thời điểm xác nhận POSTED (phiếu vẫn ở trạng thái DRAFT): "
                    + "; ".join(shortfalls)
                    + "."
                )

            now_utc = self._now_utc()
            try:
                updated = self.repo.transition_draft_to_posted_with_lock(
                    receipt.id,
                    int(payload.version),
                    {
                        "confirmed_by_user_id": actor_user_id,
                        "confirmed_by_username": actor_username,
                        "confirmed_at": now_utc,
                        "confirm_idempotency_key": clean_key,
                        "updated_at": now_utc,
                    },
                )
                if not updated:
                    self.db.rollback()
                    latest = self.repo.get_by_receipt_code(clean_code)
                    if latest and latest.status == OutboundReceiptStatus.POSTED.value:
                        return self._to_detail(
                            latest, actor_role=actor_role, idempotent_replay=True
                        )
                    raise ConflictError(
                        "Phiếu xuất vừa được xử lý đồng thời. Vui lòng tải lại trang."
                    )

                for rline in r_lines:
                    ok_line = self.repo.decrement_lot_line_stock_atomic(
                        warehouse_lot_line_id=int(rline.warehouse_lot_line_id),
                        warehouse_lot_id=int(lot.id),
                        qty_delta=int(rline.issued_quantity),
                    )
                    if not ok_line:
                        self.db.rollback()
                        fresh_line = self.db.get(
                            WarehouseLotLine, int(rline.warehouse_lot_line_id)
                        )
                        curr = int(fresh_line.current_stock_quantity) if fresh_line else 0
                        raise ConflictError(
                            f"Không đủ tồn kho tại thời điểm xác nhận POSTED cho {rline.item_code_snapshot} (tồn hiện tại mới là {curr} {rline.counting_unit_snapshot}; phiếu vẫn ở trạng thái DRAFT)."
                        )

                self.repo.add_audit_log(
                    warehouse_lot_id=lot.id,
                    action=WarehouseAuditAction.RELEASE_POSTED.value,
                    previous_status=OutboundReceiptStatus.DRAFT.value,
                    new_status=OutboundReceiptStatus.POSTED.value,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role or UserRole.WHS.value,
                    change_summary=(
                        f"Xác nhận phiếu xuất {clean_code} (POSTED), trừ tồn {len(r_lines)} dòng hàng"
                        + (
                            f", liên kết vận tải {receipt.linked_transport_order_code}."
                            if receipt.linked_transport_order_code
                            else "."
                        )
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise

            logger.info(
                "Confirmed POSTED outbound receipt %s for lot %s by %s",
                clean_code,
                lot.lot_code,
                actor_username,
            )
            self.db.expire_all()
            fresh = self.repo.get_by_receipt_code(clean_code)
            return self._to_detail(fresh, actor_role=actor_role, idempotent_replay=False)

    def update_draft_receipt(
        self,
        receipt_code: str,
        payload: OutboundReceiptDraftRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> OutboundReceiptDetail:
        self._assert_whs_write(actor_role)
        clean_code = receipt_code.strip().upper()
        with _WAREHOUSE_LOCK:
            receipt = self.repo.get_by_receipt_code(clean_code)
            if receipt is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy phiếu xuất kho '{clean_code}'."
                )
            if receipt.status == OutboundReceiptStatus.POSTED.value:
                raise BusinessRuleViolationError(
                    f"Phiếu xuất '{clean_code}' đã xác nhận POSTED nên bị khóa sửa nội dung và liên kết vận tải; vui lòng điều chỉnh qua nghiệp vụ WHS-05."
                )
            if receipt.status != OutboundReceiptStatus.DRAFT.value:
                raise BusinessRuleViolationError(
                    f"Chỉ phiếu xuất ở trạng thái DRAFT mới được chỉnh sửa; trạng thái hiện tại là {receipt.status}."
                )
            expected_ver = int(payload.version or 0)
            if expected_ver < 1 or int(receipt.version or 1) != expected_ver:
                raise ConflictError(
                    "Phiên bản phiếu xuất vừa thay đổi đồng thời. Vui lòng tải lại trang."
                )

            lot = self.repo.get_lot_by_code(receipt.warehouse_lot.lot_code)
            order = self.repo.get_linked_order(lot.id)
            self._validate_lot_and_order_open(lot, order)
            utc_issued = self._validate_issued_at(payload.issued_at)
            t_order = self._validate_and_resolve_transport_order(
                lot, payload.linked_transport_order_code
            )
            built_lines = self._build_and_validate_lines(lot, payload.lines)

            now_utc = self._now_utc()
            update_values = {
                "issued_at": utc_issued,
                "recipient_name": payload.recipient_name,
                "destination_unit": payload.destination_unit,
                "linked_transport_order_id": t_order.id if t_order else None,
                "linked_transport_order_code": t_order.order_code if t_order else None,
                "notes": payload.notes,
                "updated_at": now_utc,
            }
            try:
                ok = self.repo.update_draft_with_version_lock(
                    receipt.id, expected_ver, update_values
                )
                if not ok:
                    self.db.rollback()
                    raise ConflictError(
                        "Xung đột phiên bản khi cập nhật phiếu xuất nháp."
                    )
                self.repo.replace_receipt_lines(receipt, built_lines)
                self.repo.add_audit_log(
                    warehouse_lot_id=lot.id,
                    action=WarehouseAuditAction.RELEASE_DRAFT_UPDATED.value,
                    previous_status=OutboundReceiptStatus.DRAFT.value,
                    new_status=OutboundReceiptStatus.DRAFT.value,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role or UserRole.WHS.value,
                    change_summary=(
                        f"Cập nhật phiếu xuất nháp {clean_code} ({len(built_lines)} dòng, không giữ tồn)."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise

            self.db.expire_all()
            fresh = self.repo.get_by_receipt_code(clean_code)
            return self._to_detail(fresh, actor_role=actor_role)

    def cancel_draft_receipt(
        self,
        receipt_code: str,
        payload: OutboundReceiptCancelRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> OutboundReceiptDetail:
        self._assert_whs_write(actor_role)
        clean_code = receipt_code.strip().upper()
        with _WAREHOUSE_LOCK:
            receipt = self.repo.get_by_receipt_code(clean_code)
            if receipt is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy phiếu xuất kho '{clean_code}'."
                )
            if receipt.status == OutboundReceiptStatus.POSTED.value:
                raise BusinessRuleViolationError(
                    f"Phiếu xuất '{clean_code}' đã xác nhận POSTED nên bị khóa hủy trực tiếp; vui lòng điều chỉnh qua nghiệp vụ WHS-05."
                )
            if receipt.status != OutboundReceiptStatus.DRAFT.value:
                raise BusinessRuleViolationError(
                    f"Phiếu xuất '{clean_code}' đang ở trạng thái {receipt.status}, không thể hủy."
                )
            if int(receipt.version or 1) != int(payload.version):
                raise ConflictError(
                    "Phiên bản phiếu xuất vừa thay đổi đồng thời. Vui lòng tải lại trang."
                )

            now_utc = self._now_utc()
            try:
                ok = self.repo.transition_draft_to_cancelled_with_lock(
                    receipt.id,
                    int(payload.version),
                    {
                        "cancelled_by_user_id": actor_user_id,
                        "cancelled_by_username": actor_username,
                        "cancelled_at": now_utc,
                        "cancel_reason": payload.cancel_reason,
                        "updated_at": now_utc,
                    },
                )
                if not ok:
                    self.db.rollback()
                    raise ConflictError(
                        "Xung đột phiên bản khi hủy phiếu xuất nháp."
                    )
                self.repo.add_audit_log(
                    warehouse_lot_id=receipt.warehouse_lot_id,
                    action=WarehouseAuditAction.RELEASE_CANCELLED.value,
                    previous_status=OutboundReceiptStatus.DRAFT.value,
                    new_status=OutboundReceiptStatus.CANCELLED.value,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role or UserRole.WHS.value,
                    change_summary=(
                        f"Hủy phiếu xuất nháp {clean_code} (không ảnh hưởng tồn kho)."
                        + (f" Lý do: {payload.cancel_reason}" if payload.cancel_reason else "")
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise

            logger.info(
                "Cancelled DRAFT outbound receipt %s by %s", clean_code, actor_username
            )
            self.db.expire_all()
            fresh = self.repo.get_by_receipt_code(clean_code)
            return self._to_detail(fresh, actor_role=actor_role)
