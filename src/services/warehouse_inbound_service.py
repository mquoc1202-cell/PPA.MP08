from datetime import datetime, timedelta, timezone
import os
from typing import List, Optional, Tuple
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
from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.user import UserRole
from src.models.warehouse_inbound import (
    InboundReceiptStatus,
    WarehouseInboundReceipt,
    WarehouseInboundReceiptLine,
)
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine, WarehouseLotStatus
from src.models.warehouse_lot_audit import WarehouseAuditAction
from src.repositories.warehouse_inbound_repo import WarehouseInboundRepository
from src.schemas.warehouse_inbound import (
    InboundReceiptCancelRequest,
    InboundReceiptConfirmRequest,
    InboundReceiptDetail,
    InboundReceiptDraftRequest,
    InboundReceiptLineInput,
    InboundReceiptLineOutput,
    InboundReceiptSummaryItem,
)
from src.services.warehouse_service import _WAREHOUSE_LOCK

logger = get_logger("warehouse_inbound_service")

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
_READ_ROLES = {
    UserRole.WHS.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
}
_MAX_FUTURE_TOLERANCE = timedelta(minutes=15)
from src.core.warehouse_evidence import (
    MAX_EVIDENCE_BYTES,
    safe_remove_file,
    validate_evidence_payload,
    write_evidence_file,
)


class WarehouseInboundService:
    """
    Business logic for WHS-02 Inbound Receipt creation, editing, cancellation,
    variance control (BR-12), evidence handling (NFR-07), and atomic POSTED confirmation (NFR-05).
    """

    def __init__(self, db: Session):
        self.db = db
        self.repo = WarehouseInboundRepository(db)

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
                "Chỉ nhân viên kho (WHS) được phép lập, sửa, hủy hoặc xác nhận phiếu nhập kho (NFR-01)."
            )

    @staticmethod
    def _assert_read_access(actor_role: Optional[str]) -> None:
        if actor_role not in _READ_ROLES:
            raise PermissionDeniedError(
                "Bạn không có quyền xem thông tin phiếu nhập kho (NFR-01)."
            )

    def _generate_receipt_code(self, now_utc: datetime) -> str:
        prefix = f"GRN-{now_utc.replace(tzinfo=timezone.utc).astimezone(HCM_TZ).strftime('%Y%m%d')}"
        for _ in range(25):
            candidate = f"{prefix}-{uuid.uuid4().hex[:6].upper()}"
            if not self.repo.exists_receipt_code(candidate):
                return candidate
        raise RuntimeError("Could not allocate unique WarehouseInboundReceipt code.")

    @staticmethod
    def _validate_lot_and_order_open(
        lot: WarehouseLot, order: Optional[ServiceOrder]
    ) -> None:
        if lot.status in (
            WarehouseLotStatus.COMPLETED.value,
            WarehouseLotStatus.CANCELLED.value,
        ):
            raise BusinessRuleViolationError(
                f"Lô hàng '{lot.lot_code}' đang ở trạng thái {lot.status}, không thể lập hoặc xác nhận phiếu nhập."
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
                    f"Đơn hàng '{order.order_code}' đang ở trạng thái {order.status}; chỉ đơn đang mở (CONFIRMED/IN_PROGRESS) mới được nhập kho."
                )

    def _validate_received_at(self, received_at: datetime) -> datetime:
        utc_received = self._to_utc_naive(received_at)
        now_utc = self._now_utc()
        if utc_received > now_utc + _MAX_FUTURE_TOLERANCE:
            raise BusinessRuleViolationError(
                "Thời điểm nhận hàng không được vượt quá thời điểm hiện tại (+15 phút)."
            )
        return utc_received

    @staticmethod
    def _build_and_validate_lines(
        lot: WarehouseLot,
        line_inputs: List[InboundReceiptLineInput],
        *,
        has_discrepancy: bool,
        discrepancy_reason: Optional[str],
    ) -> List[WarehouseInboundReceiptLine]:
        if not line_inputs:
            raise BusinessRuleViolationError(
                "Phiếu nhập phải có ít nhất một dòng hàng với số lượng thực nhận > 0."
            )

        lot_lines_by_id = {int(ln.id): ln for ln in (lot.lines or [])}
        seen_line_ids = set()
        built_lines: List[WarehouseInboundReceiptLine] = []
        over_receipt_detected = False

        for idx, item in enumerate(line_inputs, start=1):
            lot_line_id = int(item.warehouse_lot_line_id)
            if lot_line_id in seen_line_ids:
                raise BusinessRuleViolationError(
                    "Không được chọn trùng cùng một dòng hàng nhiều lần trong một phiếu nhập; vui lòng gộp số lượng."
                )
            seen_line_ids.add(lot_line_id)

            lot_line = lot_lines_by_id.get(lot_line_id)
            if lot_line is None:
                raise BusinessRuleViolationError(
                    f"Dòng hàng #{lot_line_id} không thuộc lô kho '{lot.lot_code}'."
                )
            qty = int(item.received_quantity)
            if qty <= 0:
                raise BusinessRuleViolationError(
                    "Số lượng thực nhận trên từng dòng phải là số nguyên dương (> 0)."
                )

            projected_total = int(getattr(lot_line, "total_received_quantity", 0) or 0) + qty
            if projected_total > int(lot_line.planned_quantity):
                over_receipt_detected = True

            effective_code = (lot_line.item_code or f"ITEM-{idx:02d}").strip().upper()
            built_lines.append(
                WarehouseInboundReceiptLine(
                    warehouse_lot_line_id=lot_line.id,
                    item_code_snapshot=effective_code,
                    item_description_snapshot=lot_line.item_description,
                    counting_unit_snapshot=lot_line.counting_unit,
                    planned_quantity_snapshot=int(lot_line.planned_quantity),
                    received_quantity=qty,
                    line_condition=item.line_condition,
                    line_notes=item.line_notes,
                )
            )

        clean_reason = (discrepancy_reason or "").strip()
        if (has_discrepancy or over_receipt_detected) and len(clean_reason) < 3:
            raise BusinessRuleViolationError(
                "Tổng thực nhận vượt số dự kiến hoặc đợt nhập có ghi nhận sai lệch/thiếu hụt: bắt buộc nhập lý do chênh lệch tối thiểu 3 ký tự (BR-12)."
            )

        return built_lines

    def _to_summary(
        self,
        receipt: WarehouseInboundReceipt,
        *,
        actor_role: Optional[str],
    ) -> InboundReceiptSummaryItem:
        lot = receipt.warehouse_lot
        order = receipt.service_order
        is_whs = actor_role == UserRole.WHS.value
        is_draft = receipt.status == InboundReceiptStatus.DRAFT.value
        lot_open = bool(
            lot is not None
            and lot.status
            not in (
                WarehouseLotStatus.COMPLETED.value,
                WarehouseLotStatus.CANCELLED.value,
            )
        )
        return InboundReceiptSummaryItem(
            id=receipt.id,
            receipt_code=receipt.receipt_code,
            lot_code=lot.lot_code if lot else "",
            order_code=order.order_code if order else None,
            status=receipt.status,
            received_at_display=self._format_hcm(receipt.received_at) or "",
            handover_person=receipt.handover_person,
            cargo_condition=receipt.cargo_condition,
            has_discrepancy=bool(receipt.has_discrepancy),
            discrepancy_reason=receipt.discrepancy_reason,
            has_evidence=bool(receipt.evidence_stored_filename),
            evidence_filename=receipt.evidence_orig_filename,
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
        receipt: WarehouseInboundReceipt,
        *,
        actor_role: Optional[str],
        idempotent_replay: bool = False,
    ) -> InboundReceiptDetail:
        summary = self._to_summary(receipt, actor_role=actor_role)
        line_outputs: List[InboundReceiptLineOutput] = [
            InboundReceiptLineOutput(
                id=ln.id,
                warehouse_lot_line_id=ln.warehouse_lot_line_id,
                item_code=ln.item_code_snapshot,
                item_description=ln.item_description_snapshot,
                counting_unit=ln.counting_unit_snapshot,
                planned_quantity=int(ln.planned_quantity_snapshot),
                received_quantity=int(ln.received_quantity),
                line_condition=ln.line_condition,
                line_notes=ln.line_notes,
            )
            for ln in (receipt.lines or [])
        ]
        return InboundReceiptDetail(
            **summary.model_dump(),
            received_at_iso=self._format_hcm_iso(receipt.received_at),
            notes=receipt.notes,
            cancel_reason=receipt.cancel_reason,
            cancelled_by_username=receipt.cancelled_by_username,
            cancelled_at_display=self._format_hcm(receipt.cancelled_at)
            if receipt.cancelled_at
            else None,
            evidence_mime_type=receipt.evidence_mime_type,
            evidence_size_bytes=receipt.evidence_size_bytes,
            lines=line_outputs,
            idempotent_replay=idempotent_replay,
        )

    def list_lot_receipts(
        self,
        lot_code: str,
        *,
        actor_role: Optional[str],
        status_filter: Optional[str] = None,
    ) -> List[InboundReceiptSummaryItem]:
        self._assert_read_access(actor_role)
        lot = self.repo.get_lot_by_code(lot_code)
        if lot is None:
            raise EntityNotFoundError(
                f"Không tìm thấy hồ sơ lô kho '{lot_code.strip().upper()}'."
            )
        rows = self.repo.list_by_lot_id(lot.id, status_filter=status_filter)
        return [self._to_summary(r, actor_role=actor_role) for r in rows]

    def get_receipt_detail(
        self, receipt_code: str, *, actor_role: Optional[str]
    ) -> InboundReceiptDetail:
        self._assert_read_access(actor_role)
        receipt = self.repo.get_by_receipt_code(receipt_code)
        if receipt is None:
            raise EntityNotFoundError(
                f"Không tìm thấy phiếu nhập kho '{receipt_code.strip().upper()}'."
            )
        return self._to_detail(receipt, actor_role=actor_role)

    @staticmethod
    def _validate_evidence_payload(
        filename: Optional[str], content: Optional[bytes]
    ) -> Optional[Tuple[str, str, bytes]]:
        return validate_evidence_payload(filename, content)

    @staticmethod
    def _write_evidence_file(
        receipt_code: str, orig_name: str, raw_bytes: bytes
    ) -> Tuple[str, str]:
        return write_evidence_file(receipt_code, orig_name, raw_bytes)

    @staticmethod
    def _safe_remove_file(full_path: Optional[str]) -> None:
        safe_remove_file(full_path)

    def create_draft_receipt(
        self,
        lot_code: str,
        payload: InboundReceiptDraftRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
        evidence_file: Optional[Tuple[Optional[str], Optional[bytes]]] = None,
    ) -> InboundReceiptDetail:
        self._assert_whs_write(actor_role)
        parsed_ev = (
            self._validate_evidence_payload(evidence_file[0], evidence_file[1])
            if evidence_file
            else None
        )
        with _WAREHOUSE_LOCK:
            lot = self.repo.get_lot_by_code(lot_code)
            if lot is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ lô kho '{lot_code.strip().upper()}'."
                )
            order = self.repo.get_linked_order(lot.id)
            self._validate_lot_and_order_open(lot, order)
            utc_received = self._validate_received_at(payload.received_at)

            has_disc = bool(
                payload.has_discrepancy or (payload.discrepancy_reason or "").strip()
            )
            built_lines = self._build_and_validate_lines(
                lot,
                payload.lines,
                has_discrepancy=has_disc,
                discrepancy_reason=payload.discrepancy_reason,
            )

            now_utc = self._now_utc()
            receipt_code = self._generate_receipt_code(now_utc)
            written_path: Optional[str] = None
            stored_name: Optional[str] = None
            orig_name: Optional[str] = None
            mime_type: Optional[str] = None
            size_bytes: Optional[int] = None

            if parsed_ev is not None:
                orig_name, mime_type, raw_bytes = parsed_ev
                size_bytes = len(raw_bytes)
                stored_name, written_path = self._write_evidence_file(
                    receipt_code, orig_name, raw_bytes
                )

            receipt = WarehouseInboundReceipt(
                receipt_code=receipt_code,
                warehouse_lot_id=lot.id,
                service_order_id=order.id if order else None,
                status=InboundReceiptStatus.DRAFT.value,
                received_at=utc_received,
                handover_person=payload.handover_person,
                cargo_condition=payload.cargo_condition,
                has_discrepancy=has_disc,
                discrepancy_reason=payload.discrepancy_reason,
                notes=payload.notes,
                evidence_orig_filename=orig_name,
                evidence_stored_filename=stored_name,
                evidence_mime_type=mime_type,
                evidence_size_bytes=size_bytes,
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
                    action=WarehouseAuditAction.RECEIPT_DRAFT_CREATED.value,
                    previous_status=None,
                    new_status=InboundReceiptStatus.DRAFT.value,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role or UserRole.WHS.value,
                    change_summary=(
                        f"Lập phiếu nhập nháp {receipt_code} gồm {len(built_lines)} dòng hàng "
                        f"(người giao: {payload.handover_person})."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except Exception:
                self.db.rollback()
                self._safe_remove_file(written_path)
                raise

            logger.info(
                "Created DRAFT inbound receipt %s for lot %s by %s",
                receipt_code,
                lot.lot_code,
                actor_username,
            )
            self.db.expire_all()
            fresh = self.repo.get_by_receipt_code(receipt_code)
            return self._to_detail(fresh, actor_role=actor_role)

    def update_draft_receipt(
        self,
        receipt_code: str,
        payload: InboundReceiptDraftRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
        evidence_file: Optional[Tuple[Optional[str], Optional[bytes]]] = None,
    ) -> InboundReceiptDetail:
        self._assert_whs_write(actor_role)
        clean_code = receipt_code.strip().upper()
        parsed_ev = (
            self._validate_evidence_payload(evidence_file[0], evidence_file[1])
            if evidence_file
            else None
        )
        with _WAREHOUSE_LOCK:
            receipt = self.repo.get_by_receipt_code(clean_code)
            if receipt is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy phiếu nhập kho '{clean_code}'."
                )
            if receipt.status == InboundReceiptStatus.POSTED.value:
                raise BusinessRuleViolationError(
                    f"Phiếu nhập '{clean_code}' đã xác nhận POSTED nên bị khóa sửa/hủy trực tiếp; vui lòng thực hiện qua nghiệp vụ điều chỉnh WHS-05."
                )
            if receipt.status != InboundReceiptStatus.DRAFT.value:
                raise BusinessRuleViolationError(
                    f"Chỉ phiếu nhập ở trạng thái DRAFT mới được chỉnh sửa; trạng thái hiện tại là {receipt.status}."
                )
            expected_ver = int(payload.version or 0)
            if expected_ver < 1 or int(receipt.version or 1) != expected_ver:
                raise ConflictError(
                    "Phiên bản phiếu nhập vừa thay đổi đồng thời. Vui lòng tải lại trang."
                )

            lot = self.repo.get_lot_by_code(receipt.warehouse_lot.lot_code)
            order = self.repo.get_linked_order(lot.id)
            self._validate_lot_and_order_open(lot, order)
            utc_received = self._validate_received_at(payload.received_at)

            has_disc = bool(
                payload.has_discrepancy or (payload.discrepancy_reason or "").strip()
            )
            built_lines = self._build_and_validate_lines(
                lot,
                payload.lines,
                has_discrepancy=has_disc,
                discrepancy_reason=payload.discrepancy_reason,
            )

            now_utc = self._now_utc()
            update_values = {
                "received_at": utc_received,
                "handover_person": payload.handover_person,
                "cargo_condition": payload.cargo_condition,
                "has_discrepancy": has_disc,
                "discrepancy_reason": payload.discrepancy_reason,
                "notes": payload.notes,
                "updated_at": now_utc,
            }
            new_written_path: Optional[str] = None
            old_stored = receipt.evidence_stored_filename
            if parsed_ev is not None:
                orig_name, mime_type, raw_bytes = parsed_ev
                stored_name, new_written_path = self._write_evidence_file(
                    clean_code, orig_name, raw_bytes
                )
                update_values.update(
                    {
                        "evidence_orig_filename": orig_name,
                        "evidence_stored_filename": stored_name,
                        "evidence_mime_type": mime_type,
                        "evidence_size_bytes": len(raw_bytes),
                    }
                )

            try:
                ok = self.repo.update_draft_with_version_lock(
                    receipt.id, expected_ver, update_values
                )
                if not ok:
                    self.db.rollback()
                    self._safe_remove_file(new_written_path)
                    raise ConflictError(
                        "Xung đột phiên bản khi cập nhật phiếu nhập nháp."
                    )
                self.repo.replace_receipt_lines(receipt, built_lines)
                self.repo.add_audit_log(
                    warehouse_lot_id=lot.id,
                    action=WarehouseAuditAction.RECEIPT_DRAFT_UPDATED.value,
                    previous_status=InboundReceiptStatus.DRAFT.value,
                    new_status=InboundReceiptStatus.DRAFT.value,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role or UserRole.WHS.value,
                    change_summary=(
                        f"Cập nhật phiếu nhập nháp {clean_code} ({len(built_lines)} dòng hàng)."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except Exception:
                self.db.rollback()
                self._safe_remove_file(new_written_path)
                raise

            if new_written_path and old_stored:
                self._safe_remove_file(
                    os.path.join(settings.WAREHOUSE_EVIDENCE_UPLOAD_DIR, old_stored)
                )

            self.db.expire_all()
            fresh = self.repo.get_by_receipt_code(clean_code)
            return self._to_detail(fresh, actor_role=actor_role)

    def attach_draft_evidence(
        self,
        receipt_code: str,
        *,
        filename: Optional[str],
        file_bytes: Optional[bytes],
        version: int,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> InboundReceiptDetail:
        self._assert_whs_write(actor_role)
        parsed = self._validate_evidence_payload(filename, file_bytes)
        if parsed is None:
            raise BusinessRuleViolationError(
                "Vui lòng chọn tệp chứng từ hợp lệ (PDF, JPG, PNG tối đa 5 MB)."
            )
        orig_name, mime_type, raw_bytes = parsed
        clean_code = receipt_code.strip().upper()

        with _WAREHOUSE_LOCK:
            receipt = self.repo.get_by_receipt_code(clean_code)
            if receipt is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy phiếu nhập kho '{clean_code}'."
                )
            if receipt.status == InboundReceiptStatus.POSTED.value:
                raise BusinessRuleViolationError(
                    f"Phiếu nhập '{clean_code}' đã xác nhận POSTED, không thể thay đổi chứng từ (điều chỉnh qua WHS-05)."
                )
            if receipt.status != InboundReceiptStatus.DRAFT.value:
                raise BusinessRuleViolationError(
                    f"Chỉ phiếu nhập DRAFT mới được đính kèm chứng từ."
                )
            if int(receipt.version or 1) != int(version):
                raise ConflictError(
                    "Phiên bản phiếu nhập vừa thay đổi đồng thời. Vui lòng tải lại trang."
                )

            now_utc = self._now_utc()
            old_stored = receipt.evidence_stored_filename
            stored_name, written_path = self._write_evidence_file(
                clean_code, orig_name, raw_bytes
            )
            try:
                ok = self.repo.update_draft_with_version_lock(
                    receipt.id,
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
                    self._safe_remove_file(written_path)
                    raise ConflictError(
                        "Xung đột phiên bản khi đính kèm chứng từ."
                    )
                self.repo.add_audit_log(
                    warehouse_lot_id=receipt.warehouse_lot_id,
                    action=WarehouseAuditAction.RECEIPT_DRAFT_UPDATED.value,
                    previous_status=InboundReceiptStatus.DRAFT.value,
                    new_status=InboundReceiptStatus.DRAFT.value,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role or UserRole.WHS.value,
                    change_summary=(
                        f"Đính kèm chứng từ '{orig_name}' ({len(raw_bytes)} bytes) cho phiếu {clean_code}."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except Exception:
                self.db.rollback()
                self._safe_remove_file(written_path)
                raise

            if old_stored:
                self._safe_remove_file(
                    os.path.join(settings.WAREHOUSE_EVIDENCE_UPLOAD_DIR, old_stored)
                )

            self.db.expire_all()
            fresh = self.repo.get_by_receipt_code(clean_code)
            return self._to_detail(fresh, actor_role=actor_role)

    def get_evidence_file(
        self, receipt_code: str, *, actor_role: Optional[str]
    ) -> Tuple[str, str, str]:
        self._assert_read_access(actor_role)
        clean_code = receipt_code.strip().upper()
        receipt = self.repo.get_by_receipt_code(clean_code)
        if receipt is None or not receipt.evidence_stored_filename:
            raise EntityNotFoundError(
                f"Không tìm thấy tệp chứng từ cho phiếu nhập '{clean_code}'."
            )
        full_path = os.path.join(
            settings.WAREHOUSE_EVIDENCE_UPLOAD_DIR, receipt.evidence_stored_filename
        )
        if not os.path.exists(full_path):
            raise EntityNotFoundError(
                f"Tệp chứng từ vật lý của phiếu '{clean_code}' không còn tồn tại."
            )
        return (
            full_path,
            receipt.evidence_orig_filename or receipt.evidence_stored_filename,
            receipt.evidence_mime_type or "application/octet-stream",
        )

    def cancel_draft_receipt(
        self,
        receipt_code: str,
        payload: InboundReceiptCancelRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> InboundReceiptDetail:
        self._assert_whs_write(actor_role)
        clean_code = receipt_code.strip().upper()

        with _WAREHOUSE_LOCK:
            receipt = self.repo.get_by_receipt_code(clean_code)
            if receipt is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy phiếu nhập kho '{clean_code}'."
                )
            if receipt.status == InboundReceiptStatus.POSTED.value:
                raise BusinessRuleViolationError(
                    f"Phiếu nhập '{clean_code}' đã xác nhận POSTED nên bị khóa hủy trực tiếp; vui lòng điều chỉnh theo nghiệp vụ WHS-05."
                )
            if receipt.status != InboundReceiptStatus.DRAFT.value:
                raise BusinessRuleViolationError(
                    f"Phiếu nhập '{clean_code}' đang ở trạng thái {receipt.status}, không thể hủy."
                )
            if int(receipt.version or 1) != int(payload.version):
                raise ConflictError(
                    "Phiên bản phiếu nhập vừa thay đổi đồng thời. Vui lòng tải lại trang."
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
                        "Xung đột phiên bản khi hủy phiếu nhập nháp."
                    )
                self.repo.add_audit_log(
                    warehouse_lot_id=receipt.warehouse_lot_id,
                    action=WarehouseAuditAction.RECEIPT_CANCELLED.value,
                    previous_status=InboundReceiptStatus.DRAFT.value,
                    new_status=InboundReceiptStatus.CANCELLED.value,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role or UserRole.WHS.value,
                    change_summary=(
                        f"Hủy phiếu nhập nháp {clean_code} (không ảnh hưởng tồn kho)."
                        + (f" Lý do: {payload.cancel_reason}" if payload.cancel_reason else "")
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise

            logger.info(
                "Cancelled DRAFT inbound receipt %s by %s", clean_code, actor_username
            )
            self.db.expire_all()
            fresh = self.repo.get_by_receipt_code(clean_code)
            return self._to_detail(fresh, actor_role=actor_role)

    def confirm_receipt(
        self,
        receipt_code: str,
        payload: InboundReceiptConfirmRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> InboundReceiptDetail:
        self._assert_whs_write(actor_role)
        clean_code = receipt_code.strip().upper()
        clean_key = (payload.idempotency_key or "").strip()[:80] or None

        with _WAREHOUSE_LOCK:
            receipt = self.repo.get_by_receipt_code(clean_code)
            if receipt is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy phiếu nhập kho '{clean_code}'."
                )

            if receipt.status == InboundReceiptStatus.POSTED.value:
                logger.info(
                    "Idempotent replay on already POSTED inbound receipt %s by %s",
                    clean_code,
                    actor_username,
                )
                return self._to_detail(
                    receipt, actor_role=actor_role, idempotent_replay=True
                )

            if receipt.status == InboundReceiptStatus.CANCELLED.value:
                raise BusinessRuleViolationError(
                    f"Phiếu nhập '{clean_code}' đã bị hủy (CANCELLED), không thể xác nhận."
                )

            if clean_key and receipt.confirm_idempotency_key == clean_key:
                return self._to_detail(
                    receipt, actor_role=actor_role, idempotent_replay=True
                )

            if int(receipt.version or 1) != int(payload.version):
                raise ConflictError(
                    "Nội dung phiếu nhập vừa thay đổi đồng thời. Vui lòng tải lại trang trước khi xác nhận."
                )

            lot = self.repo.get_lot_by_code(receipt.warehouse_lot.lot_code)
            order = self.repo.get_linked_order(lot.id)
            self._validate_lot_and_order_open(lot, order)

            r_lines = list(receipt.lines or [])
            if not r_lines:
                raise BusinessRuleViolationError(
                    "Phiếu nhập không có dòng hàng nào; không thể xác nhận POSTED."
                )

            lot_lines_by_id = {int(ln.id): ln for ln in (lot.lines or [])}
            over_receipt = False
            for rline in r_lines:
                lline = lot_lines_by_id.get(int(rline.warehouse_lot_line_id))
                if lline is None or int(rline.received_quantity) <= 0:
                    raise BusinessRuleViolationError(
                        "Dòng hàng trên phiếu nhập không còn hợp lệ để hạch toán tồn kho."
                    )
                if lline.counting_unit != rline.counting_unit_snapshot:
                    raise BusinessRuleViolationError(
                        f"Đơn vị đếm dòng hàng '{lline.item_code}' không khớp với lô (FAQ-WHS-001)."
                    )
                projected = int(getattr(lline, "total_received_quantity", 0) or 0) + int(
                    rline.received_quantity
                )
                if projected > int(lline.planned_quantity):
                    over_receipt = True

            if (over_receipt or receipt.has_discrepancy) and not (
                receipt.discrepancy_reason and len(receipt.discrepancy_reason.strip()) >= 3
            ):
                raise BusinessRuleViolationError(
                    "Phiếu nhập có sai lệch/vượt số lượng dự kiến: bắt buộc bổ sung lý do chênh lệch trước khi xác nhận POSTED (BR-12)."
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
                    if latest and latest.status == InboundReceiptStatus.POSTED.value:
                        return self._to_detail(
                            latest, actor_role=actor_role, idempotent_replay=True
                        )
                    raise ConflictError(
                        "Phiếu nhập vừa được xử lý đồng thời. Vui lòng tải lại trang."
                    )

                for rline in r_lines:
                    ok_line = self.repo.increment_lot_line_stock_atomic(
                        int(rline.warehouse_lot_line_id), int(rline.received_quantity)
                    )
                    if not ok_line:
                        raise BusinessRuleViolationError(
                            "Không thể cập nhật tồn kho dòng hàng trong lô."
                        )

                self.repo.add_audit_log(
                    warehouse_lot_id=lot.id,
                    action=WarehouseAuditAction.RECEIPT_POSTED.value,
                    previous_status=InboundReceiptStatus.DRAFT.value,
                    new_status=InboundReceiptStatus.POSTED.value,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role or UserRole.WHS.value,
                    change_summary=(
                        f"Xác nhận phiếu nhập {clean_code} (POSTED), cộng tồn {len(r_lines)} dòng hàng."
                    ),
                    created_at=now_utc,
                )

                lot_moved = self.repo.mark_lot_in_storage_if_waiting(lot.id, now_utc)
                if lot_moved:
                    self.repo.mark_order_in_progress_if_confirmed(
                        order.id if order else None
                    )
                    self.repo.add_audit_log(
                        warehouse_lot_id=lot.id,
                        action=WarehouseAuditAction.LOT_IN_STORAGE.value,
                        previous_status=WarehouseLotStatus.WAITING_RECEIPT.value,
                        new_status=WarehouseLotStatus.IN_STORAGE.value,
                        actor_user_id=actor_user_id,
                        actor_username=actor_username,
                        actor_role=actor_role or UserRole.WHS.value,
                        change_summary=(
                            f"Đợt nhập đầu tiên ({clean_code}) chuyển lô sang IN_STORAGE"
                            + (
                                f" và đơn {order.order_code} sang IN_PROGRESS."
                                if order
                                else "."
                            )
                        ),
                        created_at=now_utc,
                    )
                elif order is not None and order.status == ServiceOrderStatus.CONFIRMED.value:
                    self.repo.mark_order_in_progress_if_confirmed(order.id)

                self.db.commit()
            except Exception:
                self.db.rollback()
                raise

            logger.info(
                "Confirmed POSTED inbound receipt %s for lot %s by %s",
                clean_code,
                lot.lot_code,
                actor_username,
            )
            self.db.expire_all()
            fresh = self.repo.get_by_receipt_code(clean_code)
            return self._to_detail(fresh, actor_role=actor_role, idempotent_replay=False)
