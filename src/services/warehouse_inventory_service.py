from collections import defaultdict
from datetime import date, datetime, time, timezone
import json
import math
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.logging import get_logger
from src.core.security import PermissionDeniedError
from src.models.service_order import ServiceOrder
from src.models.trip import TripStatus
from src.models.user import UserRole
from src.models.warehouse_adjustment import AdjustmentType
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine
from src.models.warehouse_outbound import OutboundReceiptStatus, WarehouseOutboundReceipt
from src.repositories.warehouse_inventory_repo import WarehouseInventoryRepository
from src.schemas.warehouse import (
    WarehouseLotAuditItem,
    WarehouseLotLineItem,
    WarehouseUnitTotalItem,
)
from src.schemas.warehouse_inventory import (
    AGE_DISCLAIMER,
    WarehouseDocumentLedgerItem,
    WarehouseInventoryDetail,
    WarehouseInventoryFilter,
    WarehouseInventorySummaryItem,
    WarehouseLinkedOutboundRef,
    WarehouseTransportLinkageItem,
)
from src.services.warehouse_service import WarehouseService

logger = get_logger("warehouse_inventory_service")

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
_READ_ROLES = {
    UserRole.WHS.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
    UserRole.DSP.value,
}
_DSP_STATUS_LABELS: Dict[str, str] = {
    TripStatus.UNASSIGNED.value: "UNASSIGNED (Chờ DSP điều phối xe/tài xế)",
    TripStatus.ASSIGNED.value: "ASSIGNED (DSP đã phân xe/tài xế — chờ xác nhận nhận hàng)",
    TripStatus.PICKED_UP.value: "PICKED_UP (DSP đã xác nhận lấy hàng)",
    TripStatus.IN_TRANSIT.value: "IN_TRANSIT (Đang vận chuyển)",
    TripStatus.DELIVERED.value: "DELIVERED (Đã giao hàng)",
    TripStatus.COMPLETED.value: "COMPLETED (Hoàn thành chuyến)",
    TripStatus.CANCELLED.value: "CANCELLED (Chuyến đã hủy)",
}
_COORDINATION_NOTE = (
    "WHS xác nhận xuất kho và DSP xác nhận nhận hàng bằng các bước kiểm tra độc lập; "
    "màn hình tra cứu không tự phân xe hoặc thay đổi trạng thái chuyến."
)


class WarehouseInventoryService:
    """
    Read-only inventory reconciliation, calendar-day lot aging (Asia/Ho_Chi_Minh),
    unified inbound/outbound ledger, and least-privilege transport coordination lookup (WHS-04).
    """

    def __init__(self, db: Session):
        self.db = db
        self.repo = WarehouseInventoryRepository(db)

    @staticmethod
    def _assert_read(actor_role: Optional[str]) -> None:
        if actor_role not in _READ_ROLES:
            raise PermissionDeniedError(
                "Bạn không có quyền tra cứu tồn kho và liên kết vận tải (NFR-01)."
            )

    @staticmethod
    def _format_hcm(dt: Optional[datetime]) -> Optional[str]:
        if dt is None:
            return None
        utc_dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        return utc_dt.astimezone(HCM_TZ).strftime("%d/%m/%Y %H:%M")

    @staticmethod
    def compute_lot_storage_age(
        first_inbound_at: Optional[datetime],
        lines: List[WarehouseLotLine],
        *,
        now_utc: Optional[datetime] = None,
    ) -> Tuple[bool, Optional[int], str, Optional[str], Optional[str]]:
        """
        Compute lot age strictly in Asia/Ho_Chi_Minh calendar days ONLY when lot holds positive stock.
        Does NOT calculate individual package age and does NOT trigger FIFO billing.
        """
        has_current_stock = any(int(getattr(ln, "current_stock_quantity", 0) or 0) > 0 for ln in lines)
        if first_inbound_at is None:
            return False, None, "Chưa nhập kho", None, None

        first_utc = (
            first_inbound_at.replace(tzinfo=timezone.utc)
            if first_inbound_at.tzinfo is None
            else first_inbound_at.astimezone(timezone.utc)
        )
        first_hcm = first_utc.astimezone(HCM_TZ)
        first_display = first_hcm.strftime("%d/%m/%Y %H:%M")
        first_date_display = first_hcm.strftime("%d/%m/%Y")

        if not has_current_stock:
            return False, None, "Hết tồn (0)", first_display, first_date_display

        if now_utc is None:
            ref_utc = datetime.now(timezone.utc)
        elif now_utc.tzinfo is None:
            ref_utc = now_utc.replace(tzinfo=timezone.utc)
        else:
            ref_utc = now_utc.astimezone(timezone.utc)

        ref_hcm = ref_utc.astimezone(HCM_TZ)
        lot_age_days = max(0, (ref_hcm.date() - first_hcm.date()).days)
        if lot_age_days == 0:
            lot_age_label = "0 ngày (nhập trong ngày)"
        else:
            lot_age_label = f"{lot_age_days} ngày lịch"
        return True, lot_age_days, lot_age_label, first_display, first_date_display

    @staticmethod
    def _parse_inbound_range_to_utc(
        inbound_from: Optional[date],
        inbound_to: Optional[date],
    ) -> Tuple[Optional[datetime], Optional[datetime]]:
        if inbound_from and inbound_to and inbound_from > inbound_to:
            raise BusinessRuleViolationError(
                "Khoảng ngày nhập kho không hợp lệ: 'Từ ngày' phải nhỏ hơn hoặc bằng 'Đến ngày'."
            )
        from_utc: Optional[datetime] = None
        to_utc: Optional[datetime] = None
        if inbound_from is not None:
            from_utc = (
                datetime.combine(inbound_from, time.min)
                .replace(tzinfo=HCM_TZ)
                .astimezone(timezone.utc)
                .replace(tzinfo=None)
            )
        if inbound_to is not None:
            to_utc = (
                datetime.combine(inbound_to, time.max)
                .replace(tzinfo=HCM_TZ)
                .astimezone(timezone.utc)
                .replace(tzinfo=None)
            )
        return from_utc, to_utc

    @staticmethod
    def _extract_linked_transport_codes(outbound_receipts: List[WarehouseOutboundReceipt]) -> List[str]:
        seen: set[str] = set()
        codes: List[str] = []
        for rec in outbound_receipts:
            code = (getattr(rec, "linked_transport_order_code", None) or "").strip()
            if code and code not in seen:
                seen.add(code)
                codes.append(code)
        return codes

    @staticmethod
    def _extract_transport_addresses(order: ServiceOrder) -> Tuple[Optional[str], Optional[str]]:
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

    def _to_summary(
        self,
        lot: WarehouseLot,
        order: Optional[ServiceOrder],
        *,
        now_utc: Optional[datetime] = None,
    ) -> WarehouseInventorySummaryItem:
        lines = list(lot.lines or [])
        has_stock, lot_age_days, lot_age_label, first_display, first_date_display = (
            self.compute_lot_storage_age(lot.first_inbound_at, lines, now_utc=now_utc)
        )
        unit_totals: List[WarehouseUnitTotalItem] = WarehouseService._compute_unit_totals(lines)
        inbounds = list(getattr(lot, "inbound_receipts", None) or [])
        outbounds = list(getattr(lot, "outbound_receipts", None) or [])
        cust = lot.customer
        return WarehouseInventorySummaryItem(
            id=lot.id,
            lot_code=lot.lot_code,
            order_code=order.order_code if order else None,
            order_status=order.status if order else None,
            status=lot.status,
            customer_name=cust.name if cust else lot.contact_name,
            customer_code=cust.customer_code if cust else None,
            first_inbound_display=first_display,
            first_inbound_date_display=first_date_display,
            has_current_stock=has_stock,
            lot_age_days=lot_age_days,
            lot_age_label=lot_age_label,
            linked_transport_codes=self._extract_linked_transport_codes(outbounds),
            unit_totals=unit_totals,
            inbound_count=len(inbounds),
            outbound_count=len(outbounds),
        )

    def _build_document_ledger(self, lot: WarehouseLot) -> List[WarehouseDocumentLedgerItem]:
        entries: List[Tuple[datetime, WarehouseDocumentLedgerItem]] = []
        for rec in list(getattr(lot, "inbound_receipts", None) or []):
            entries.append(
                (
                    rec.received_at,
                    WarehouseDocumentLedgerItem(
                        doc_type="INBOUND",
                        receipt_code=rec.receipt_code,
                        status=rec.status,
                        occurred_at_display=self._format_hcm(rec.received_at) or "",
                        counterparty_summary=rec.handover_person,
                        linked_transport_order_code=None,
                        is_transport_link_locked=False,
                        total_lines=len(rec.lines or []),
                        created_by_username=rec.created_by_username,
                        confirmed_by_username=rec.confirmed_by_username,
                        confirmed_at_display=self._format_hcm(rec.confirmed_at),
                        detail_url=f"/warehouse-lots/{lot.lot_code}/inbound-receipts/{rec.receipt_code}",
                    ),
                )
            )
        for rec in list(getattr(lot, "outbound_receipts", None) or []):
            entries.append(
                (
                    rec.issued_at,
                    WarehouseDocumentLedgerItem(
                        doc_type="OUTBOUND",
                        receipt_code=rec.receipt_code,
                        status=rec.status,
                        occurred_at_display=self._format_hcm(rec.issued_at) or "",
                        counterparty_summary=f"{rec.recipient_name} · {rec.destination_unit}",
                        linked_transport_order_code=rec.linked_transport_order_code,
                        is_transport_link_locked=(rec.status == OutboundReceiptStatus.POSTED.value),
                        total_lines=len(rec.lines or []),
                        created_by_username=rec.created_by_username,
                        confirmed_by_username=rec.confirmed_by_username,
                        confirmed_at_display=self._format_hcm(rec.confirmed_at),
                        detail_url=f"/warehouse-lots/{lot.lot_code}/outbound-receipts/{rec.receipt_code}",
                    ),
                )
            )
        for adj in list(getattr(lot, "adjustment_receipts", None) or []):
            qty = int(adj.adjustment_quantity)
            delta = (
                f"-{qty}"
                if adj.adjustment_type == AdjustmentType.INBOUND_DECREASE.value
                else f"+{qty}"
            )
            src_code = (
                adj.source_inbound_receipt.receipt_code
                if adj.source_inbound_receipt
                else (adj.source_outbound_receipt.receipt_code if adj.source_outbound_receipt else "-")
            )
            entries.append(
                (
                    adj.requested_at,
                    WarehouseDocumentLedgerItem(
                        doc_type="ADJUSTMENT",
                        receipt_code=adj.adjustment_code,
                        status=adj.status,
                        occurred_at_display=self._format_hcm(adj.requested_at) or "",
                        counterparty_summary=(
                            f"{adj.item_code_snapshot} ({delta} {adj.counting_unit_snapshot}) · Nguồn {src_code}"
                        ),
                        linked_transport_order_code=None,
                        is_transport_link_locked=False,
                        total_lines=1,
                        created_by_username=adj.requested_by_username,
                        confirmed_by_username=adj.decided_by_username,
                        confirmed_at_display=self._format_hcm(adj.decided_at),
                        detail_url=f"/warehouse-adjustments/{adj.adjustment_code}",
                        stock_delta_display=delta,
                        source_receipt_code=src_code,
                    ),
                )
            )
        entries.sort(key=lambda item: (item[0], item[1].receipt_code), reverse=True)
        return [item[1] for item in entries]

    def _build_transport_linkages(
        self, lot: WarehouseLot
    ) -> List[WarehouseTransportLinkageItem]:
        grouped_receipts: Dict[str, List[WarehouseOutboundReceipt]] = defaultdict(list)
        orders_by_code: Dict[str, Optional[ServiceOrder]] = {}

        outbounds = sorted(
            list(getattr(lot, "outbound_receipts", None) or []),
            key=lambda r: (r.issued_at, r.id),
            reverse=True,
        )
        for rec in outbounds:
            t_code = (rec.linked_transport_order_code or "").strip()
            if not t_code:
                continue
            grouped_receipts[t_code].append(rec)
            if t_code not in orders_by_code:
                orders_by_code[t_code] = getattr(rec, "linked_transport_order", None)

        linkages: List[WarehouseTransportLinkageItem] = []
        for t_code, receipts in grouped_receipts.items():
            t_order = orders_by_code.get(t_code)
            trip = t_order.trip if t_order is not None else None
            trip_status = trip.status if trip is not None else None
            dsp_label = (
                _DSP_STATUS_LABELS.get(trip_status, trip_status)
                if trip_status
                else "Chưa lập/gán chuyến (Chờ DSP)"
            )
            pickup, delivery = (
                self._extract_transport_addresses(t_order) if t_order is not None else (None, None)
            )
            refs = [
                WarehouseLinkedOutboundRef(
                    receipt_code=r.receipt_code,
                    status=r.status,
                    issued_at_display=self._format_hcm(r.issued_at) or "",
                    total_lines=len(r.lines or []),
                    is_link_locked=(r.status == OutboundReceiptStatus.POSTED.value),
                    detail_url=f"/warehouse-lots/{lot.lot_code}/outbound-receipts/{r.receipt_code}",
                )
                for r in receipts
            ]
            linkages.append(
                WarehouseTransportLinkageItem(
                    transport_order_code=t_code,
                    trip_reference_code=trip.reference_code if trip else None,
                    transport_order_status=t_order.status if t_order else "UNKNOWN",
                    trip_status=trip_status,
                    dsp_independent_status_label=dsp_label,
                    pickup_address=pickup,
                    delivery_address=delivery,
                    expected_schedule_display=(
                        t_order.committed_schedule_summary if t_order else "-"
                    ),
                    outbound_receipts=refs,
                    coordination_note=_COORDINATION_NOTE,
                )
            )
        return linkages

    def search_inventory(
        self,
        filter_params: WarehouseInventoryFilter,
        *,
        actor_role: Optional[str],
        now_utc: Optional[datetime] = None,
    ) -> Tuple[List[WarehouseInventorySummaryItem], int]:
        self._assert_read(actor_role)
        from_utc, to_utc = self._parse_inbound_range_to_utc(
            filter_params.inbound_from,
            filter_params.inbound_to,
        )
        lots, total = self.repo.search_lots(
            lot_code=filter_params.lot_code,
            customer_query=filter_params.customer_query,
            inbound_from_utc=from_utc,
            inbound_to_utc=to_utc,
            status=filter_params.status,
            transport_order_code=filter_params.transport_order_code,
            page=filter_params.page,
            page_size=filter_params.page_size,
        )
        orders_map = self.repo.get_orders_map_for_lots([lot.id for lot in lots])
        items = [
            self._to_summary(lot, orders_map.get(lot.id), now_utc=now_utc)
            for lot in lots
        ]
        return items, total

    def get_inventory_detail(
        self,
        lot_code: str,
        *,
        actor_role: Optional[str],
        now_utc: Optional[datetime] = None,
    ) -> WarehouseInventoryDetail:
        self._assert_read(actor_role)
        clean_code = lot_code.strip().upper()
        lot = self.repo.get_lot_full_detail(clean_code)
        if lot is None:
            raise EntityNotFoundError(
                f"Không tìm thấy hồ sơ tồn kho cho mã lô '{clean_code}'."
            )

        order = self.repo.get_linked_order(lot.id)
        summary = self._to_summary(lot, order, now_utc=now_utc)
        is_whs = actor_role == UserRole.WHS.value

        line_items: List[WarehouseLotLineItem] = []
        for idx, line in enumerate(list(lot.lines or []), start=1):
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
                    can_edit_identity=False if not is_whs else (not has_tx),
                )
            )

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
            for a in sorted(
                list(getattr(lot, "audit_logs", None) or []),
                key=lambda x: (x.created_at, x.id),
                reverse=True,
            )
        ]

        logger.debug("Read WHS-04 inventory reconciliation detail for %s", clean_code)

        return WarehouseInventoryDetail(
            **summary.model_dump(),
            expected_inbound_display=self._format_hcm(lot.expected_inbound_time) or "",
            expected_outbound_display=self._format_hcm(lot.expected_outbound_time) or "",
            storage_requirements=lot.storage_requirements,
            handling_notes=lot.handling_notes,
            age_disclaimer=AGE_DISCLAIMER,
            lines=line_items,
            document_ledger=self._build_document_ledger(lot),
            transport_linkages=self._build_transport_linkages(lot),
            audit_logs=audit_items,
        )

    @staticmethod
    def total_pages(total: int, page_size: int) -> int:
        return max(1, math.ceil(total / page_size)) if page_size > 0 else 1
