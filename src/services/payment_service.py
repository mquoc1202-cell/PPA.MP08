from datetime import datetime, timezone
import os
import secrets
import threading
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
)
from src.core.logging import get_logger
from src.core.security import PermissionDeniedError
from src.models.payment_transaction import (
    PaymentMethod,
    PaymentTransaction,
    PaymentTransactionStatus,
    PaymentTransactionType,
)
from src.models.service_order import (
    ServiceOrderAuditAction,
    ServiceOrderStatus,
)
from src.models.user import UserRole
from src.repositories.payment_repo import PaymentRepository
from src.schemas.payment_transaction import (
    INTERNAL_REVERSAL_NOTICE,
    PaymentTransactionItem,
    RecordPaymentRequest,
    ReversePaymentRequest,
)
from src.services.quote_service import QuoteService
from src.services.service_order_service import ServiceOrderService

logger = get_logger("payment_service")

_PAYMENT_LOCK = threading.Lock()
_READ_ROLES = {
    UserRole.FIN.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
}


class PaymentService:
    """
    Business logic for PAY-02 Payment Collection Recording:
    - FIN-only recording of CASH / BANK_TRANSFER collections
    - Atomic CAS balance updates + _PAYMENT_LOCK concurrency guard (NFR-05, NEG-17)
    - Mandatory reference & per-order duplicate BANK_TRANSFER reference guard
    - Optional NFR-07 evidence attachment & strict RBAC / BR-14 immutability / BR-06 decoupling
    """

    def __init__(self, db: Session):
        self.db = db
        self.repo = PaymentRepository(db)
        self.order_service = ServiceOrderService(db)
        self.quote_service = QuoteService(db)

    @staticmethod
    def _upload_dir() -> str:
        return os.getenv("PAYMENT_EVIDENCE_UPLOAD_DIR") or settings.PAYMENT_EVIDENCE_UPLOAD_DIR

    @staticmethod
    def _now_utc() -> datetime:
        return datetime.now(timezone.utc).replace(tzinfo=None)

    @staticmethod
    def _assert_fin_write_access(actor_role: Optional[str]) -> None:
        if actor_role != UserRole.FIN.value:
            raise PermissionDeniedError(
                "Chỉ nhân viên Tài chính (FIN) mới được phép ghi nhận thu tiền đơn dịch vụ (NFR-01 / PAY-02)."
            )

    @staticmethod
    def _assert_read_access(actor_role: Optional[str]) -> None:
        if actor_role not in _READ_ROLES:
            raise PermissionDeniedError(
                "Bạn không có quyền truy cập lịch sử giao dịch hoặc chứng từ thu tiền (NFR-01 / PAY-02)."
            )

    @staticmethod
    def _normalize_reference_key(reference_code: Optional[str]) -> Optional[str]:
        if not reference_code or not reference_code.strip():
            return None
        return reference_code.strip().upper()

    def _generate_transaction_code(self, *, prefix: str = "PAY") -> str:
        date_part = self.quote_service._now_hcm().strftime("%Y%m%d")
        for _ in range(15):
            code = f"{prefix}-{date_part}-{secrets.token_hex(3).upper()}"
            if not self.repo.exists_transaction_code(code):
                return code
        return f"{prefix}-{date_part}-{secrets.token_hex(4).upper()}"

    def to_item(
        self,
        tx: PaymentTransaction,
        order_code: Optional[str] = None,
        *,
        actor_role: Optional[str] = None,
        idempotent_replay: bool = False,
    ) -> PaymentTransactionItem:
        resolved_order_code = order_code or (tx.service_order.order_code if tx.service_order else "")
        is_reversal = tx.transaction_type == PaymentTransactionType.REVERSAL.value
        can_reverse = (
            actor_role == UserRole.FIN.value
            and tx.transaction_type == PaymentTransactionType.COLLECTION.value
            and tx.status == PaymentTransactionStatus.POSTED.value
        )
        return PaymentTransactionItem(
            id=tx.id,
            transaction_code=tx.transaction_code,
            order_code=resolved_order_code,
            transaction_type=tx.transaction_type,
            status=tx.status,
            amount_vnd=int(tx.amount_vnd),
            actual_paid_at_display=self.quote_service._format_hcm(tx.actual_paid_at),
            payment_method=tx.payment_method,
            reference_code=tx.reference_code,
            notes=tx.notes,
            has_evidence=bool(tx.evidence_stored_name),
            evidence_original_name=tx.evidence_orig_name,
            evidence_size_bytes=tx.evidence_size_bytes,
            recorded_by_username=tx.recorded_by_username,
            recorded_at_display=self.quote_service._format_hcm(tx.recorded_at),
            idempotent_replay=idempotent_replay,
            reversed_transaction_code=tx.reversed_transaction_code,
            reversed_by_transaction_code=tx.reversed_by_transaction_code,
            reversal_reason=tx.reversal_reason,
            is_reversal=is_reversal,
            can_reverse=can_reverse,
            reversal_notice=INTERNAL_REVERSAL_NOTICE if is_reversal else None,
        )

    def record_collection(
        self,
        order_code: str,
        payload: RecordPaymentRequest,
        *,
        evidence_filename: Optional[str] = None,
        evidence_bytes: Optional[bytes] = None,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> PaymentTransactionItem:
        # 1. Check role BEFORE touching order data (NFR-01 anti-leakage)
        self._assert_fin_write_access(actor_role)

        # 2. Validate optional evidence payload early via DRY NFR-07 validator
        parsed_evidence = None
        if (evidence_filename is not None and evidence_filename.strip()) or (
            evidence_bytes is not None and len(evidence_bytes) > 0
        ):
            parsed_evidence = QuoteService._validate_evidence_payload(
                evidence_filename, evidence_bytes
            )

        now_utc = self._now_utc()
        written_path: Optional[str] = None

        with _PAYMENT_LOCK:
            self.db.expire_all()
            order = self.repo.get_order_by_code(order_code)
            if order is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy đơn dịch vụ '{order_code.strip().upper()}'."
                )

            # 3. Idempotent replay check before balance rejection
            if payload.idempotency_key:
                existing_idem = self.repo.get_by_idempotency_key(
                    service_order_id=order.id,
                    idempotency_key=payload.idempotency_key,
                )
                if existing_idem is not None:
                    logger.info(
                        "PAY-02 idempotent replay %s on order %s",
                        existing_idem.transaction_code,
                        order.order_code,
                    )
                    return self.to_item(
                        existing_idem,
                        order.order_code,
                        actor_role=actor_role,
                        idempotent_replay=True,
                    )

            # 4. Eligibility & balance verification
            live_status, _, _ = self.order_service._derive_live_tracking(order)
            if live_status == ServiceOrderStatus.CANCELLED.value:
                raise BusinessRuleViolationError(
                    f"Đơn dịch vụ '{order.order_code}' đã ở trạng thái CANCELLED, "
                    "không thể ghi nhận thu tiền chuẩn (PAY-02 / BR-13)."
                )

            financial = self.order_service._compute_financial_summary(order, live_status)
            remaining = int(financial.remaining_amount_vnd)
            if remaining <= 0 or financial.payment_status == "PAID":
                raise BusinessRuleViolationError(
                    f"Đơn dịch vụ '{order.order_code}' đã thu đủ công nợ hiện hành (PAID), "
                    "không còn số dư phải thu."
                )

            pay_amount = int(payload.amount_vnd)
            if pay_amount > remaining:
                raise BusinessRuleViolationError(
                    f"Số tiền thu ({pay_amount:,} VND) vượt quá số còn phải thu "
                    f"({remaining:,} VND) của đơn '{order.order_code}' (NEG-17)."
                )

            # 5. Per-order duplicate BANK_TRANSFER reference guard
            norm_ref = None
            clean_ref = payload.reference_code
            if payload.payment_method == PaymentMethod.BANK_TRANSFER.value:
                norm_ref = self._normalize_reference_key(clean_ref)
                if norm_ref:
                    dup_tx = self.repo.find_existing_bank_transfer_reference(
                        service_order_id=order.id,
                        normalized_reference_key=norm_ref,
                    )
                    if dup_tx is not None:
                        raise BusinessRuleViolationError(
                            f"Mã tham chiếu chuyển khoản '{clean_ref}' đã được ghi nhận trước đó "
                            f"tại giao dịch {dup_tx.transaction_code} trên đơn này."
                        )

            try:
                orig_name = None
                stored_name = None
                mime_type = None
                size_bytes = None
                if parsed_evidence is not None:
                    orig_name, stored_name, mime_type, raw_bytes = parsed_evidence
                    upload_dir = self._upload_dir()
                    os.makedirs(upload_dir, exist_ok=True)
                    written_path = os.path.join(upload_dir, stored_name)
                    with open(written_path, "wb") as fh:
                        fh.write(raw_bytes)
                    size_bytes = len(raw_bytes)

                # 6. Atomic CAS update on collected_amount_vnd (never alters operational statuses: BR-06)
                updated = self.repo.increment_order_collection_with_version_lock(
                    order_id=order.id,
                    expected_version=int(order.version),
                    expected_collected_vnd=int(order.collected_amount_vnd or 0),
                    delta_vnd=pay_amount,
                )
                if not updated:
                    self.db.rollback()
                    if written_path and os.path.exists(written_path):
                        os.remove(written_path)
                    raise ConflictError(
                        "Hồ sơ công nợ đơn hàng vừa được cập nhật đồng thời bởi phiên khác; "
                        "vui lòng tải lại số dư mới nhất trước khi thử lại (NFR-05)."
                    )

                tx_code = self._generate_transaction_code()
                created = self.repo.create_transaction(
                    transaction_code=tx_code,
                    service_order_id=order.id,
                    transaction_type=PaymentTransactionType.COLLECTION.value,
                    status=PaymentTransactionStatus.POSTED.value,
                    amount_vnd=pay_amount,
                    actual_paid_at=payload.actual_paid_at,
                    payment_method=payload.payment_method,
                    reference_code=clean_ref,
                    normalized_reference_key=norm_ref,
                    notes=payload.notes,
                    evidence_orig_name=orig_name,
                    evidence_stored_name=stored_name,
                    evidence_content_type=mime_type,
                    evidence_size_bytes=size_bytes,
                    recorded_by_user_id=actor_user_id,
                    recorded_by_username=actor_username,
                    recorded_at=now_utc,
                    idempotency_key=payload.idempotency_key,
                )

                new_remaining = remaining - pay_amount
                self.repo.add_service_order_audit_log(
                    service_order_id=order.id,
                    action=ServiceOrderAuditAction.PAYMENT_RECORDED.value,
                    previous_status=live_status,
                    new_status=live_status,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    reason=clean_ref,
                    change_summary=(
                        f"Tài chính ({actor_username}) ghi nhận thu {pay_amount:,} VND "
                        f"({payload.payment_method}) mã {tx_code}; số còn phải thu: {new_remaining:,} VND (BR-06 / BR-17)."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
                self.db.refresh(created)
                logger.info(
                    "PAY-02 recorded collection %s on order %s (%d VND, method=%s) by %s",
                    tx_code,
                    order.order_code,
                    pay_amount,
                    payload.payment_method,
                    actor_username,
                )
                return self.to_item(
                    created, order.order_code, actor_role=actor_role, idempotent_replay=False
                )
            except ConflictError:
                raise
            except Exception as exc:
                self.db.rollback()
                if written_path and os.path.exists(written_path):
                    os.remove(written_path)
                logger.error(
                    "PAY-02 failed recording payment on order %s: %s",
                    order.order_code,
                    exc,
                    exc_info=True,
                )
                raise

    def reverse_collection(
        self,
        transaction_code: str,
        payload: ReversePaymentRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> PaymentTransactionItem:
        """
        PAY-03: FIN reverses a single POSTED COLLECTION transaction in full.
        - Role checked BEFORE any DB lookup (NFR-01)
        - Preserves original row & evidence intact while marking it REVERSED
        - Creates linked REVERSAL ledger row (REV-...) with UNIQUE reversed_transaction_id
        - Atomically decrements ServiceOrder.collected_amount_vnd without changing operational status (BR-06 / NEG-18)
        """
        self._assert_fin_write_access(actor_role)
        now_utc = self._now_utc()

        with _PAYMENT_LOCK:
            self.db.expire_all()
            orig_tx = self.repo.get_by_transaction_code(transaction_code)
            if orig_tx is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy giao dịch thu tiền '{transaction_code.strip().upper()}'."
                )

            order = orig_tx.service_order
            if payload.idempotency_key:
                existing_rev = self.repo.get_reversal_by_idempotency_key(
                    reversed_transaction_id=orig_tx.id,
                    idempotency_key=payload.idempotency_key,
                )
                if existing_rev is not None:
                    logger.info(
                        "PAY-03 idempotent reversal replay %s for %s",
                        existing_rev.transaction_code,
                        orig_tx.transaction_code,
                    )
                    return self.to_item(
                        existing_rev,
                        order.order_code if order else None,
                        actor_role=actor_role,
                        idempotent_replay=True,
                    )

            if orig_tx.transaction_type != PaymentTransactionType.COLLECTION.value:
                raise BusinessRuleViolationError(
                    f"Giao dịch '{orig_tx.transaction_code}' là bản ghi đảo ({orig_tx.transaction_type}); "
                    "không thể đảo tiếp một bản ghi đảo (PAY-03 / NEG-18)."
                )

            if orig_tx.status != PaymentTransactionStatus.POSTED.value:
                raise BusinessRuleViolationError(
                    f"Giao dịch '{orig_tx.transaction_code}' đã được đảo trước đó bởi "
                    f"'{orig_tx.reversed_by_transaction_code or '-'}'; mỗi khoản thu chỉ có tối đa một lần đảo hiệu lực (NEG-18)."
                )

            rev_amount = int(orig_tx.amount_vnd)
            expected_collected = int(order.collected_amount_vnd or 0)
            if expected_collected < rev_amount:
                raise ConflictError(
                    f"Số đã thu hiện hành trên đơn '{order.order_code}' ({expected_collected:,} VND) "
                    "không đồng bộ để thực hiện đảo giao dịch này; vui lòng tải lại."
                )

            live_status, _, _ = self.order_service._derive_live_tracking(order)
            rev_code = self._generate_transaction_code(prefix="REV")

            try:
                marked = self.repo.mark_transaction_reversed_with_lock(
                    tx_id=orig_tx.id,
                    reversed_by_transaction_code=rev_code,
                )
                if not marked:
                    self.db.rollback()
                    raise ConflictError(
                        f"Giao dịch '{orig_tx.transaction_code}' vừa được đảo đồng thời bởi phiên khác (NFR-05 / NEG-18)."
                    )

                decremented = self.repo.decrement_order_collection_with_version_lock(
                    order_id=order.id,
                    expected_version=int(order.version),
                    expected_collected_vnd=expected_collected,
                    delta_vnd=rev_amount,
                )
                if not decremented:
                    self.db.rollback()
                    raise ConflictError(
                        "Hồ sơ công nợ đơn hàng vừa thay đổi đồng thời; vui lòng tải lại trước khi đảo khoản thu (NFR-05)."
                    )

                created_rev = self.repo.create_transaction(
                    transaction_code=rev_code,
                    service_order_id=order.id,
                    transaction_type=PaymentTransactionType.REVERSAL.value,
                    status=PaymentTransactionStatus.POSTED.value,
                    amount_vnd=rev_amount,
                    actual_paid_at=orig_tx.actual_paid_at,
                    payment_method=orig_tx.payment_method,
                    reference_code=orig_tx.reference_code,
                    normalized_reference_key=None,
                    notes=orig_tx.notes,
                    evidence_orig_name=None,
                    evidence_stored_name=None,
                    evidence_content_type=None,
                    evidence_size_bytes=None,
                    recorded_by_user_id=actor_user_id,
                    recorded_by_username=actor_username,
                    recorded_at=now_utc,
                    idempotency_key=payload.idempotency_key,
                    reversed_transaction_id=orig_tx.id,
                    reversed_transaction_code=orig_tx.transaction_code,
                    reversal_reason=payload.reason,
                )

                new_collected = expected_collected - rev_amount
                self.repo.add_service_order_audit_log(
                    service_order_id=order.id,
                    action=ServiceOrderAuditAction.PAYMENT_REVERSED.value,
                    previous_status=live_status,
                    new_status=live_status,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    reason=payload.reason,
                    change_summary=(
                        f"Tài chính ({actor_username}) đảo toàn phần giao dịch {orig_tx.transaction_code} "
                        f"số tiền {rev_amount:,} VND bằng {rev_code}; đã thu còn {new_collected:,} VND "
                        "(đính chính sổ sách nội bộ, không phát sinh hoàn tiền ngân hàng — BR-06 / BR-17)."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
                self.db.refresh(created_rev)
                logger.info(
                    "PAY-03 reversed collection %s with %s on order %s (%d VND) by %s",
                    orig_tx.transaction_code,
                    rev_code,
                    order.order_code,
                    rev_amount,
                    actor_username,
                )
                return self.to_item(
                    created_rev,
                    order.order_code,
                    actor_role=actor_role,
                    idempotent_replay=False,
                )
            except ConflictError:
                raise
            except Exception as exc:
                self.db.rollback()
                logger.error(
                    "PAY-03 failed reversing payment %s: %s",
                    orig_tx.transaction_code,
                    exc,
                    exc_info=True,
                )
                raise

    def list_order_payments(
        self, order_code: str, *, actor_role: Optional[str]
    ) -> List[PaymentTransactionItem]:
        self._assert_read_access(actor_role)
        order = self.repo.get_order_by_code(order_code)
        if order is None:
            raise EntityNotFoundError(
                f"Không tìm thấy đơn dịch vụ '{order_code.strip().upper()}'."
            )
        rows = self.repo.list_by_order_id(order.id)
        return [self.to_item(r, order.order_code, actor_role=actor_role) for r in rows]

    def get_payment_detail(
        self, transaction_code: str, *, actor_role: Optional[str]
    ) -> PaymentTransactionItem:
        self._assert_read_access(actor_role)
        tx = self.repo.get_by_transaction_code(transaction_code)
        if tx is None:
            raise EntityNotFoundError(
                f"Không tìm thấy giao dịch thu tiền '{transaction_code.strip().upper()}'."
            )
        return self.to_item(tx, actor_role=actor_role)

    def get_evidence_file(
        self, transaction_code: str, *, actor_role: Optional[str]
    ) -> Tuple[bytes, str, str]:
        self._assert_read_access(actor_role)
        tx = self.repo.get_by_transaction_code(transaction_code)
        if tx is None or not tx.evidence_stored_name:
            raise EntityNotFoundError(
                f"Không tìm thấy tệp bằng chứng cho giao dịch '{transaction_code.strip().upper()}'."
            )
        file_path = os.path.join(self._upload_dir(), tx.evidence_stored_name)
        if not os.path.isfile(file_path):
            raise EntityNotFoundError(
                f"Tệp bằng chứng của giao dịch '{tx.transaction_code}' không tồn tại trên hệ thống lưu trữ."
            )
        with open(file_path, "rb") as fh:
            data = fh.read()
        orig_name = tx.evidence_orig_name or f"{tx.transaction_code}.bin"
        mime_type = tx.evidence_content_type or "application/octet-stream"
        return data, orig_name, mime_type
