from datetime import datetime, timedelta, timezone
import math
import os
from typing import Dict, List, Optional, Tuple
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
)
from src.core.logging import get_logger
from src.core.security import PermissionDeniedError
from src.core.warehouse_evidence import (
    safe_remove_file,
    validate_evidence_payload,
    write_evidence_file,
)
from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.user import UserRole
from src.models.warehouse_adjustment import (
    AdjustmentStatus,
    AdjustmentType,
    WarehouseAdjustmentReceipt,
)
from src.models.warehouse_inbound import InboundReceiptStatus
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine, WarehouseLotStatus
from src.models.warehouse_lot_audit import WarehouseAuditAction
from src.models.warehouse_outbound import OutboundReceiptStatus
from src.repositories.warehouse_adjustment_repo import WarehouseAdjustmentRepository
from src.schemas.warehouse_adjustment import (
    AdjustableSourceLineOption,
    AdjustmentApproveRequest,
    AdjustmentCreateRequest,
    AdjustmentDetail,
    AdjustmentQueueFilter,
    AdjustmentRejectRequest,
    AdjustmentSummaryItem,
)
from src.services.warehouse_service import _WAREHOUSE_LOCK

logger = get_logger("warehouse_adjustment_service")

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
_READ_ROLES = {
    UserRole.WHS.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
}
_MAX_FUTURE_TOLERANCE = timedelta(minutes=15)
_TYPE_LABELS: Dict[str, str] = {
    AdjustmentType.INBOUND_DECREASE.value: "Giảm nhập thừa (GRN)",
    AdjustmentType.OUTBOUND_RETURN.value: "Hoàn nhập xuất thừa (GIN)",
}


class WarehouseAdjustmentService:
    """
    Business logic for WHS-05 Confirmed Warehouse Document Adjustment (BR-12, NEG-13, NFR-05, NFR-07, BR-17).
    Only WHS proposes adjustments; only MGR approves/rejects; source receipts remain immutable.
    """

    def __init__(self, db: Session):
        self.db = db
        self.repo = WarehouseAdjustmentRepository(db)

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
                "Chỉ nhân viên kho (WHS) được phép lập đề nghị điều chỉnh hoặc đính kèm bằng chứng (NFR-01)."
            )

    @staticmethod
    def _assert_mgr_decision(actor_role: Optional[str]) -> None:
        if actor_role != UserRole.MGR.value:
            raise PermissionDeniedError(
                "Chỉ Quản lý (MGR) được phép chấp nhận hoặc từ chối chứng từ điều chỉnh (NFR-01, BR-12)."
            )

    @staticmethod
    def _assert_read(actor_role: Optional[str]) -> None:
        if actor_role not in _READ_ROLES:
            raise PermissionDeniedError(
                "Bạn không có quyền xem thông tin chứng từ điều chỉnh kho (NFR-01)."
            )

    def _generate_adjustment_code(self, now_utc: datetime) -> str:
        prefix = f"ADJ-{now_utc.replace(tzinfo=timezone.utc).astimezone(HCM_TZ).strftime('%Y%m%d')}"
        for _ in range(25):
            candidate = f"{prefix}-{uuid.uuid4().hex[:6].upper()}"
            if not self.repo.exists_adjustment_code(candidate):
                return candidate
        raise RuntimeError("Could not allocate unique WarehouseAdjustmentReceipt code.")

    def _validate_requested_at(self, requested_at: datetime) -> datetime:
        utc_req = self._to_utc_naive(requested_at)
        now_utc = self._now_utc()
        if utc_req > now_utc + _MAX_FUTURE_TOLERANCE:
            raise BusinessRuleViolationError(
                "Thời điểm đề nghị điều chỉnh không được vượt quá hiện tại (+15 phút)."
            )
        return utc_req

    @staticmethod
    def _validate_lot_and_order_open_for_adjustment(
        lot: WarehouseLot, order: Optional[ServiceOrder]
    ) -> None:
        if lot.status != WarehouseLotStatus.IN_STORAGE.value:
            raise BusinessRuleViolationError(
                f"Chỉ được điều chỉnh chứng từ trên lô đang lưu kho IN_STORAGE; lô '{lot.lot_code}' đang ở trạng thái {lot.status} (BR-12)."
            )
        if order is not None:
            if order.service_type != "WAREHOUSE":
                raise BusinessRuleViolationError(
                    f"Đơn hàng '{order.order_code}' không phải đơn Kho trung chuyển (WAREHOUSE)."
                )
            if order.status != ServiceOrderStatus.IN_PROGRESS.value:
                raise BusinessRuleViolationError(
                    f"Chỉ được điều chỉnh chứng từ của đơn còn IN_PROGRESS; đơn '{order.order_code}' đang ở trạng thái {order.status} (không mở lại đơn hoàn tất hoặc đã hủy)."
                )

    def _compute_source_metrics(
        self, adj: WarehouseAdjustmentReceipt
    ) -> Tuple[str, str, int, int, int, int]:
        lot = adj.warehouse_lot
        lot_code = lot.lot_code if lot else ""
        lot_line = adj.warehouse_lot_line
        current_stock = int(lot_line.current_stock_quantity) if lot_line else 0

        if adj.adjustment_type == AdjustmentType.INBOUND_DECREASE.value:
            rec = adj.source_inbound_receipt
            line = adj.source_inbound_line
            src_code = rec.receipt_code if rec else "-"
            src_url = f"/warehouse-lots/{lot_code}/receipts/{src_code}"
            orig_qty = int(line.received_quantity) if line else 0
            posted_sum = (
                self.repo.get_posted_inbound_line_adjusted_qty(line.id) if line else 0
            )
        else:
            rec = adj.source_outbound_receipt
            line = adj.source_outbound_line
            src_code = rec.receipt_code if rec else "-"
            src_url = f"/warehouse-lots/{lot_code}/outbound-receipts/{src_code}"
            orig_qty = int(line.issued_quantity) if line else 0
            posted_sum = (
                self.repo.get_posted_outbound_line_adjusted_qty(line.id) if line else 0
            )
        remaining = max(0, orig_qty - posted_sum)
        return src_code, src_url, orig_qty, posted_sum, remaining, current_stock

    def _to_summary(
        self, adj: WarehouseAdjustmentReceipt, *, actor_role: Optional[str]
    ) -> AdjustmentSummaryItem:
        lot = adj.warehouse_lot
        order = adj.service_order
        src_code, src_url, _, _, _, _ = self._compute_source_metrics(adj)
        qty = int(adj.adjustment_quantity)
        delta_display = (
            f"-{qty}"
            if adj.adjustment_type == AdjustmentType.INBOUND_DECREASE.value
            else f"+{qty}"
        )
        is_mgr = actor_role == UserRole.MGR.value
        is_pending = adj.status == AdjustmentStatus.PENDING.value
        source_line_id = (
            adj.source_inbound_line_id
            if adj.adjustment_type == AdjustmentType.INBOUND_DECREASE.value
            else adj.source_outbound_line_id
        )
        return AdjustmentSummaryItem(
            id=adj.id,
            adjustment_code=adj.adjustment_code,
            lot_code=lot.lot_code if lot else "",
            order_code=order.order_code if order else None,
            order_status=order.status if order else None,
            adjustment_type=adj.adjustment_type,
            adjustment_type_label=_TYPE_LABELS.get(adj.adjustment_type, adj.adjustment_type),
            source_receipt_code=src_code,
            source_receipt_url=src_url,
            source_line_id=int(source_line_id or 0),
            warehouse_lot_line_id=adj.warehouse_lot_line_id,
            item_code=adj.item_code_snapshot,
            item_description=adj.item_description_snapshot,
            counting_unit=adj.counting_unit_snapshot,
            adjustment_quantity=qty,
            stock_delta_display=delta_display,
            status=adj.status,
            reason=adj.reason,
            has_evidence=bool(adj.evidence_stored_filename),
            evidence_filename=adj.evidence_orig_filename,
            requested_at_display=self._format_hcm(adj.requested_at) or "",
            requested_by_username=adj.requested_by_username,
            decided_by_username=adj.decided_by_username,
            decided_at_display=self._format_hcm(adj.decided_at) if adj.decided_at else None,
            decision_note=adj.decision_note,
            version=int(adj.version or 1),
            can_approve=(is_mgr and is_pending),
            can_reject=(is_mgr and is_pending),
        )

    def _to_detail(
        self,
        adj: WarehouseAdjustmentReceipt,
        *,
        actor_role: Optional[str],
        idempotent_replay: bool = False,
    ) -> AdjustmentDetail:
        summary = self._to_summary(adj, actor_role=actor_role)
        _, _, orig_qty, posted_sum, remaining, current_stock = self._compute_source_metrics(adj)
        is_whs = actor_role == UserRole.WHS.value
        is_pending = adj.status == AdjustmentStatus.PENDING.value
        return AdjustmentDetail(
            **summary.model_dump(),
            requested_at_iso=self._format_hcm_iso(adj.requested_at),
            evidence_mime_type=adj.evidence_mime_type,
            evidence_size_bytes=adj.evidence_size_bytes,
            source_original_quantity=orig_qty,
            source_already_adjusted_quantity=posted_sum,
            source_remaining_adjustable_quantity=remaining,
            current_lot_stock_quantity=current_stock,
            can_upload_evidence=(is_whs and is_pending),
            idempotent_replay=idempotent_replay,
        )

    def list_adjustable_sources(
        self, lot_code: str, *, actor_role: Optional[str]
    ) -> List[AdjustableSourceLineOption]:
        self._assert_whs_write(actor_role)
        clean_code = lot_code.strip().upper()
        lot = self.repo.get_lot_with_sources(clean_code)
        if lot is None:
            raise EntityNotFoundError(f"Không tìm thấy hồ sơ lô kho '{clean_code}'.")
        order = self.repo.get_linked_order(lot.id)
        self._validate_lot_and_order_open_for_adjustment(lot, order)

        inb_map, out_map = self.repo.get_line_adjustment_sums_map(lot.id)
        options: List[AdjustableSourceLineOption] = []

        for rec in sorted(
            list(lot.inbound_receipts or []),
            key=lambda r: (r.received_at, r.id),
            reverse=True,
        ):
            if rec.status != InboundReceiptStatus.POSTED.value:
                continue
            for ln in list(rec.lines or []):
                orig = int(ln.received_quantity)
                posted_adj = inb_map.get(ln.id, {}).get("POSTED", 0)
                pending_adj = inb_map.get(ln.id, {}).get("PENDING", 0)
                remaining = max(0, orig - posted_adj)
                stock = int(ln.warehouse_lot_line.current_stock_quantity) if ln.warehouse_lot_line else 0
                options.append(
                    AdjustableSourceLineOption(
                        adjustment_type=AdjustmentType.INBOUND_DECREASE.value,
                        receipt_code=rec.receipt_code,
                        receipt_status=rec.status,
                        occurred_at_display=self._format_hcm(rec.received_at) or "",
                        source_line_id=ln.id,
                        warehouse_lot_line_id=ln.warehouse_lot_line_id,
                        item_code=ln.item_code_snapshot,
                        item_description=ln.item_description_snapshot,
                        counting_unit=ln.counting_unit_snapshot,
                        original_quantity=orig,
                        already_adjusted_quantity=posted_adj,
                        pending_requested_quantity=pending_adj,
                        remaining_adjustable_quantity=remaining,
                        current_lot_stock_quantity=stock,
                        max_allowed_quantity=min(remaining, stock),
                    )
                )

        for rec in sorted(
            list(lot.outbound_receipts or []),
            key=lambda r: (r.issued_at, r.id),
            reverse=True,
        ):
            if rec.status != OutboundReceiptStatus.POSTED.value:
                continue
            for ln in list(rec.lines or []):
                orig = int(ln.issued_quantity)
                posted_adj = out_map.get(ln.id, {}).get("POSTED", 0)
                pending_adj = out_map.get(ln.id, {}).get("PENDING", 0)
                remaining = max(0, orig - posted_adj)
                stock = int(ln.warehouse_lot_line.current_stock_quantity) if ln.warehouse_lot_line else 0
                options.append(
                    AdjustableSourceLineOption(
                        adjustment_type=AdjustmentType.OUTBOUND_RETURN.value,
                        receipt_code=rec.receipt_code,
                        receipt_status=rec.status,
                        occurred_at_display=self._format_hcm(rec.issued_at) or "",
                        source_line_id=ln.id,
                        warehouse_lot_line_id=ln.warehouse_lot_line_id,
                        item_code=ln.item_code_snapshot,
                        item_description=ln.item_description_snapshot,
                        counting_unit=ln.counting_unit_snapshot,
                        original_quantity=orig,
                        already_adjusted_quantity=posted_adj,
                        pending_requested_quantity=pending_adj,
                        remaining_adjustable_quantity=remaining,
                        current_lot_stock_quantity=stock,
                        max_allowed_quantity=remaining,
                    )
                )

        return options

    def create_adjustment_proposal(
        self,
        lot_code: str,
        payload: AdjustmentCreateRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
        evidence_file: Optional[Tuple[Optional[str], Optional[bytes]]] = None,
    ) -> AdjustmentDetail:
        self._assert_whs_write(actor_role)
        parsed_ev = (
            validate_evidence_payload(evidence_file[0], evidence_file[1])
            if evidence_file
            else None
        )
        utc_requested = self._validate_requested_at(payload.requested_at)
        clean_lot_code = lot_code.strip().upper()
        qty = int(payload.adjustment_quantity)

        with _WAREHOUSE_LOCK:
            lot = self.repo.get_lot_with_sources(clean_lot_code)
            if lot is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ lô kho '{clean_lot_code}'."
                )

            if payload.idempotency_key:
                existing = self.repo.find_by_request_idempotency(
                    lot.id, payload.idempotency_key
                )
                if existing is not None:
                    return self._to_detail(
                        existing, actor_role=actor_role, idempotent_replay=True
                    )

            order = self.repo.get_linked_order(lot.id)
            self._validate_lot_and_order_open_for_adjustment(lot, order)

            src_inb_id: Optional[int] = None
            src_inb_line_id: Optional[int] = None
            src_out_id: Optional[int] = None
            src_out_line_id: Optional[int] = None

            if payload.adjustment_type == AdjustmentType.INBOUND_DECREASE.value:
                src_rec = self.repo.get_inbound_receipt_by_code(payload.source_receipt_code)
                if src_rec is None or src_rec.warehouse_lot_id != lot.id:
                    raise BusinessRuleViolationError(
                        f"Phiếu nhập nguồn '{payload.source_receipt_code}' không tồn tại hoặc không thuộc lô '{lot.lot_code}'."
                    )
                if src_rec.status != InboundReceiptStatus.POSTED.value:
                    raise BusinessRuleViolationError(
                        f"Chỉ được điều chỉnh phiếu nhập đã xác nhận POSTED; phiếu '{src_rec.receipt_code}' đang là {src_rec.status} (BR-12)."
                    )
                src_line = next(
                    (ln for ln in (src_rec.lines or []) if ln.id == payload.source_line_id),
                    None,
                )
                if src_line is None:
                    raise BusinessRuleViolationError(
                        f"Dòng phiếu nhập #{payload.source_line_id} không thuộc phiếu '{src_rec.receipt_code}'."
                    )
                lot_line = src_line.warehouse_lot_line
                orig_qty = int(src_line.received_quantity)
                already_adj = self.repo.get_posted_inbound_line_adjusted_qty(src_line.id)
                remaining = max(0, orig_qty - already_adj)
                if qty > remaining:
                    raise BusinessRuleViolationError(
                        f"Số lượng giảm nhập ({qty}) vượt phần còn có thể điều chỉnh ({remaining}) trên phiếu '{src_rec.receipt_code}' (BR-12)."
                    )
                current_stock = int(lot_line.current_stock_quantity)
                if qty > current_stock:
                    raise BusinessRuleViolationError(
                        f"Không thể điều chỉnh giảm nhập {qty} vì tồn hiện tại của dòng '{src_line.item_code_snapshot}' chỉ còn {current_stock} (không cho phép giảm dưới lượng đã xuất, BR-12)."
                    )
                src_inb_id = src_rec.id
                src_inb_line_id = src_line.id
            else:
                src_rec = self.repo.get_outbound_receipt_by_code(payload.source_receipt_code)
                if src_rec is None or src_rec.warehouse_lot_id != lot.id:
                    raise BusinessRuleViolationError(
                        f"Phiếu xuất nguồn '{payload.source_receipt_code}' không tồn tại hoặc không thuộc lô '{lot.lot_code}'."
                    )
                if src_rec.status != OutboundReceiptStatus.POSTED.value:
                    raise BusinessRuleViolationError(
                        f"Chỉ được điều chỉnh phiếu xuất đã xác nhận POSTED; phiếu '{src_rec.receipt_code}' đang là {src_rec.status} (BR-12)."
                    )
                src_line = next(
                    (ln for ln in (src_rec.lines or []) if ln.id == payload.source_line_id),
                    None,
                )
                if src_line is None:
                    raise BusinessRuleViolationError(
                        f"Dòng phiếu xuất #{payload.source_line_id} không thuộc phiếu '{src_rec.receipt_code}'."
                    )
                lot_line = src_line.warehouse_lot_line
                orig_qty = int(src_line.issued_quantity)
                already_adj = self.repo.get_posted_outbound_line_adjusted_qty(src_line.id)
                remaining = max(0, orig_qty - already_adj)
                if qty > remaining:
                    raise BusinessRuleViolationError(
                        f"Số lượng hoàn nhập xuất ({qty}) vượt phần còn có thể điều chỉnh ({remaining}) trên phiếu '{src_rec.receipt_code}' (BR-12)."
                    )
                src_out_id = src_rec.id
                src_out_line_id = src_line.id

            now_utc = self._now_utc()
            adj_code = self._generate_adjustment_code(now_utc)
            ev_orig: Optional[str] = None
            ev_stored: Optional[str] = None
            ev_mime: Optional[str] = None
            ev_size: Optional[int] = None
            written_path: Optional[str] = None
            if parsed_ev is not None:
                ev_orig, ev_mime, raw_bytes = parsed_ev
                ev_size = len(raw_bytes)
                ev_stored, written_path = write_evidence_file(adj_code, ev_orig, raw_bytes)

            adj = WarehouseAdjustmentReceipt(
                adjustment_code=adj_code,
                warehouse_lot_id=lot.id,
                service_order_id=order.id if order else None,
                adjustment_type=payload.adjustment_type,
                source_inbound_receipt_id=src_inb_id,
                source_inbound_line_id=src_inb_line_id,
                source_outbound_receipt_id=src_out_id,
                source_outbound_line_id=src_out_line_id,
                warehouse_lot_line_id=lot_line.id,
                item_code_snapshot=src_line.item_code_snapshot,
                item_description_snapshot=src_line.item_description_snapshot,
                counting_unit_snapshot=src_line.counting_unit_snapshot,
                adjustment_quantity=qty,
                status=AdjustmentStatus.PENDING.value,
                reason=payload.reason,
                evidence_orig_filename=ev_orig,
                evidence_stored_filename=ev_stored,
                evidence_mime_type=ev_mime,
                evidence_size_bytes=ev_size,
                requested_at=utc_requested,
                requested_by_user_id=actor_user_id,
                requested_by_username=actor_username,
                request_idempotency_key=payload.idempotency_key,
                version=1,
                created_at=now_utc,
                updated_at=now_utc,
            )

            try:
                self.db.add(adj)
                self.db.flush()
                self.repo.add_audit_log(
                    warehouse_lot_id=lot.id,
                    action=WarehouseAuditAction.ADJUSTMENT_REQUESTED.value,
                    previous_status=None,
                    new_status=AdjustmentStatus.PENDING.value,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role or UserRole.WHS.value,
                    change_summary=(
                        f"WHS đề nghị điều chỉnh {adj_code} ({payload.adjustment_type}) {qty} {src_line.counting_unit_snapshot} "
                        f"từ nguồn {payload.source_receipt_code}. Lý do: {payload.reason}"
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except Exception:
                self.db.rollback()
                safe_remove_file(written_path)
                raise

            logger.info(
                "Created PENDING adjustment %s (%s qty=%s) for lot %s by %s",
                adj_code,
                payload.adjustment_type,
                qty,
                lot.lot_code,
                actor_username,
            )
            self.db.expire_all()
            fresh = self.repo.get_by_adjustment_code(adj_code)
            return self._to_detail(fresh, actor_role=actor_role)

    def upload_evidence(
        self,
        adjustment_code: str,
        *,
        filename: Optional[str],
        file_bytes: Optional[bytes],
        version: int,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> AdjustmentDetail:
        self._assert_whs_write(actor_role)
        parsed = validate_evidence_payload(filename, file_bytes)
        if parsed is None:
            raise BusinessRuleViolationError(
                "Vui lòng chọn tệp bằng chứng hợp lệ (PDF, JPG, PNG tối đa 5 MB)."
            )
        orig_name, mime_type, raw_bytes = parsed
        clean_code = adjustment_code.strip().upper()

        with _WAREHOUSE_LOCK:
            adj = self.repo.get_by_adjustment_code(clean_code)
            if adj is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy chứng từ điều chỉnh '{clean_code}'."
                )
            if adj.status != AdjustmentStatus.PENDING.value:
                raise BusinessRuleViolationError(
                    f"Chứng từ điều chỉnh '{clean_code}' đã ở trạng thái {adj.status}, không thể cập nhật tệp bằng chứng."
                )
            if int(adj.version or 1) != int(version):
                raise ConflictError(
                    "Phiên bản chứng từ điều chỉnh vừa thay đổi đồng thời. Vui lòng tải lại trang."
                )

            now_utc = self._now_utc()
            old_stored = adj.evidence_stored_filename
            stored_name, written_path = write_evidence_file(clean_code, orig_name, raw_bytes)
            try:
                ok = self.repo.update_pending_evidence_with_lock(
                    adj.id,
                    int(version),
                    {
                        "evidence_orig_filename": orig_name,
                        "evidence_stored_filename": stored_name,
                        "evidence_mime_type": mime_type,
                        "evidence_size_bytes": len(raw_bytes),
                        "updated_at": now_utc,
                    },
                )
                if not ok:
                    self.db.rollback()
                    safe_remove_file(written_path)
                    raise ConflictError("Xung đột phiên bản khi tải bằng chứng điều chỉnh.")
                self.db.commit()
            except Exception:
                self.db.rollback()
                safe_remove_file(written_path)
                raise

            if old_stored:
                safe_remove_file(
                    os.path.join(settings.WAREHOUSE_EVIDENCE_UPLOAD_DIR, old_stored)
                )

            self.db.expire_all()
            fresh = self.repo.get_by_adjustment_code(clean_code)
            return self._to_detail(fresh, actor_role=actor_role)

    def get_evidence_file(
        self, adjustment_code: str, *, actor_role: Optional[str]
    ) -> Tuple[str, str, str]:
        self._assert_read(actor_role)
        clean_code = adjustment_code.strip().upper()
        adj = self.repo.get_by_adjustment_code(clean_code)
        if adj is None:
            raise EntityNotFoundError(
                f"Không tìm thấy chứng từ điều chỉnh '{clean_code}'."
            )
        if not adj.evidence_stored_filename:
            raise EntityNotFoundError(
                f"Chứng từ điều chỉnh '{clean_code}' chưa có tệp bằng chứng đính kèm."
            )
        full_path = os.path.join(
            settings.WAREHOUSE_EVIDENCE_UPLOAD_DIR, adj.evidence_stored_filename
        )
        if not os.path.exists(full_path):
            raise EntityNotFoundError(
                "Tệp bằng chứng không tồn tại trên hệ thống lưu trữ."
            )
        return (
            full_path,
            adj.evidence_orig_filename or adj.evidence_stored_filename,
            adj.evidence_mime_type or "application/octet-stream",
        )

    def list_adjustments(
        self, filter_params: AdjustmentQueueFilter, *, actor_role: Optional[str]
    ) -> Tuple[List[AdjustmentSummaryItem], int]:
        self._assert_read(actor_role)
        rows, total = self.repo.search_adjustments(
            lot_code=filter_params.lot_code,
            status=filter_params.status,
            adjustment_type=filter_params.adjustment_type,
            page=filter_params.page,
            page_size=filter_params.page_size,
        )
        return [self._to_summary(r, actor_role=actor_role) for r in rows], total

    def list_lot_adjustments(
        self,
        lot_code: str,
        *,
        actor_role: Optional[str],
        status_filter: Optional[str] = None,
    ) -> Tuple[List[AdjustmentSummaryItem], int]:
        self._assert_read(actor_role)
        clean_code = lot_code.strip().upper()
        lot = self.repo.get_lot_with_sources(clean_code)
        if lot is None:
            raise EntityNotFoundError(f"Không tìm thấy hồ sơ lô kho '{clean_code}'.")
        rows = self.repo.list_by_lot_id(lot.id, status_filter=status_filter)
        pending_count = self.repo.count_pending_adjustments(lot.id)
        return [self._to_summary(r, actor_role=actor_role) for r in rows], pending_count

    def get_adjustment_detail(
        self, adjustment_code: str, *, actor_role: Optional[str]
    ) -> AdjustmentDetail:
        self._assert_read(actor_role)
        clean_code = adjustment_code.strip().upper()
        adj = self.repo.get_by_adjustment_code(clean_code)
        if adj is None:
            raise EntityNotFoundError(
                f"Không tìm thấy chứng từ điều chỉnh '{clean_code}'."
            )
        return self._to_detail(adj, actor_role=actor_role)

    @staticmethod
    def total_pages(total: int, page_size: int) -> int:
        return max(1, math.ceil(total / page_size)) if page_size > 0 else 1

    def approve_adjustment(
        self,
        adjustment_code: str,
        payload: AdjustmentApproveRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> AdjustmentDetail:
        self._assert_mgr_decision(actor_role)
        clean_code = adjustment_code.strip().upper()
        expected_ver = int(payload.version)

        with _WAREHOUSE_LOCK:
            adj = self.repo.get_by_adjustment_code(clean_code)
            if adj is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy chứng từ điều chỉnh '{clean_code}'."
                )

            if (
                adj.status == AdjustmentStatus.POSTED.value
                and payload.idempotency_key
                and adj.decision_idempotency_key == payload.idempotency_key
            ):
                return self._to_detail(
                    adj, actor_role=actor_role, idempotent_replay=True
                )

            if adj.status != AdjustmentStatus.PENDING.value:
                raise BusinessRuleViolationError(
                    f"Chứng từ điều chỉnh '{clean_code}' đã ở trạng thái {adj.status}, không thể phê duyệt lại."
                )

            if int(adj.version or 1) != expected_ver:
                raise ConflictError(
                    "Phiên bản chứng từ điều chỉnh vừa thay đổi đồng thời. Vui lòng tải lại trang."
                )

            lot = adj.warehouse_lot
            order = self.repo.get_linked_order(lot.id)
            self._validate_lot_and_order_open_for_adjustment(lot, order)

            qty = int(adj.adjustment_quantity)
            lot_line = adj.warehouse_lot_line
            if adj.adjustment_type == AdjustmentType.INBOUND_DECREASE.value:
                src_rec = adj.source_inbound_receipt
                src_line = adj.source_inbound_line
                if src_rec is None or src_rec.status != InboundReceiptStatus.POSTED.value or src_line is None:
                    raise BusinessRuleViolationError(
                        "Phiếu nhập nguồn không ở trạng thái POSTED, không thể duyệt điều chỉnh."
                    )
                remaining = int(src_line.received_quantity) - self.repo.get_posted_inbound_line_adjusted_qty(src_line.id)
                if qty > remaining:
                    raise BusinessRuleViolationError(
                        f"Số lượng điều chỉnh ({qty}) vượt phần còn lại ({remaining}) của phiếu nguồn '{src_rec.receipt_code}' tại thời điểm duyệt (BR-12)."
                    )
                current_stock = int(lot_line.current_stock_quantity)
                if qty > current_stock:
                    raise BusinessRuleViolationError(
                        f"Tồn hiện tại của dòng '{adj.item_code_snapshot}' chỉ còn {current_stock}, không đủ để duyệt giảm nhập {qty} (BR-12)."
                    )
            else:
                src_rec = adj.source_outbound_receipt
                src_line = adj.source_outbound_line
                if src_rec is None or src_rec.status != OutboundReceiptStatus.POSTED.value or src_line is None:
                    raise BusinessRuleViolationError(
                        "Phiếu xuất nguồn không ở trạng thái POSTED, không thể duyệt điều chỉnh."
                    )
                remaining = int(src_line.issued_quantity) - self.repo.get_posted_outbound_line_adjusted_qty(src_line.id)
                if qty > remaining:
                    raise BusinessRuleViolationError(
                        f"Số lượng hoàn nhập xuất ({qty}) vượt phần còn lại ({remaining}) của phiếu nguồn '{src_rec.receipt_code}' tại thời điểm duyệt (BR-12)."
                    )

            now_utc = self._now_utc()
            before_stock = int(lot_line.current_stock_quantity)
            after_stock = (
                before_stock - qty
                if adj.adjustment_type == AdjustmentType.INBOUND_DECREASE.value
                else before_stock + qty
            )

            try:
                ok_status = self.repo.transition_pending_decision_with_lock(
                    adj.id,
                    expected_ver,
                    AdjustmentStatus.POSTED.value,
                    {
                        "decided_by_user_id": actor_user_id,
                        "decided_by_username": actor_username,
                        "decided_at": now_utc,
                        "decision_note": payload.decision_note,
                        "decision_idempotency_key": payload.idempotency_key,
                        "updated_at": now_utc,
                    },
                )
                if not ok_status:
                    self.db.rollback()
                    raise ConflictError(
                        "Xung đột phiên bản khi phê duyệt chứng từ điều chỉnh."
                    )

                if adj.adjustment_type == AdjustmentType.INBOUND_DECREASE.value:
                    ok_stock = self.repo.apply_inbound_decrease_atomic(lot_line.id, qty)
                else:
                    ok_stock = self.repo.apply_outbound_return_atomic(lot_line.id, qty)

                if not ok_stock:
                    self.db.rollback()
                    raise BusinessRuleViolationError(
                        f"Không thể cập nhật tồn dòng hàng '{adj.item_code_snapshot}' tại thời điểm phê duyệt (vi phạm BR-12)."
                    )

                self.repo.add_audit_log(
                    warehouse_lot_id=lot.id,
                    action=WarehouseAuditAction.ADJUSTMENT_APPROVED.value,
                    previous_status=AdjustmentStatus.PENDING.value,
                    new_status=AdjustmentStatus.POSTED.value,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role or UserRole.MGR.value,
                    change_summary=(
                        f"MGR duyệt {clean_code} ({adj.adjustment_type} {qty} {adj.counting_unit_snapshot}); "
                        f"tồn {adj.item_code_snapshot}: {before_stock} -> {after_stock}."
                        + (f" Ghi chú: {payload.decision_note}" if payload.decision_note else "")
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise

            logger.info(
                "Approved POSTED adjustment %s (%s qty=%s, stock %s->%s) by %s",
                clean_code,
                adj.adjustment_type,
                qty,
                before_stock,
                after_stock,
                actor_username,
            )
            self.db.expire_all()
            fresh = self.repo.get_by_adjustment_code(clean_code)
            return self._to_detail(fresh, actor_role=actor_role)

    def reject_adjustment(
        self,
        adjustment_code: str,
        payload: AdjustmentRejectRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> AdjustmentDetail:
        self._assert_mgr_decision(actor_role)
        clean_code = adjustment_code.strip().upper()
        expected_ver = int(payload.version)

        with _WAREHOUSE_LOCK:
            adj = self.repo.get_by_adjustment_code(clean_code)
            if adj is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy chứng từ điều chỉnh '{clean_code}'."
                )

            if (
                adj.status == AdjustmentStatus.REJECTED.value
                and payload.idempotency_key
                and adj.decision_idempotency_key == payload.idempotency_key
            ):
                return self._to_detail(
                    adj, actor_role=actor_role, idempotent_replay=True
                )

            if adj.status != AdjustmentStatus.PENDING.value:
                raise BusinessRuleViolationError(
                    f"Chứng từ điều chỉnh '{clean_code}' đã ở trạng thái {adj.status}, không thể từ chối lại."
                )

            if int(adj.version or 1) != expected_ver:
                raise ConflictError(
                    "Phiên bản chứng từ điều chỉnh vừa thay đổi đồng thời. Vui lòng tải lại trang."
                )

            now_utc = self._now_utc()
            try:
                ok_status = self.repo.transition_pending_decision_with_lock(
                    adj.id,
                    expected_ver,
                    AdjustmentStatus.REJECTED.value,
                    {
                        "decided_by_user_id": actor_user_id,
                        "decided_by_username": actor_username,
                        "decided_at": now_utc,
                        "decision_note": payload.decision_note,
                        "decision_idempotency_key": payload.idempotency_key,
                        "updated_at": now_utc,
                    },
                )
                if not ok_status:
                    self.db.rollback()
                    raise ConflictError(
                        "Xung đột phiên bản khi từ chối chứng từ điều chỉnh."
                    )

                self.repo.add_audit_log(
                    warehouse_lot_id=adj.warehouse_lot_id,
                    action=WarehouseAuditAction.ADJUSTMENT_REJECTED.value,
                    previous_status=AdjustmentStatus.PENDING.value,
                    new_status=AdjustmentStatus.REJECTED.value,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role or UserRole.MGR.value,
                    change_summary=(
                        f"MGR từ chối {clean_code} (không thay đổi tồn kho). Lý do: {payload.decision_note}"
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise

            logger.info(
                "Rejected adjustment %s by %s: %s",
                clean_code,
                actor_username,
                payload.decision_note,
            )
            self.db.expire_all()
            fresh = self.repo.get_by_adjustment_code(clean_code)
            return self._to_detail(fresh, actor_role=actor_role)
