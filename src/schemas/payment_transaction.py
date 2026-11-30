from datetime import datetime, timedelta, timezone
import re
from typing import Literal, Optional
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_DANGEROUS_HTML_RE = re.compile(
    r"<\s*/?\s*script|javascript:|onerror\s*=|onload\s*=|<[^>]+>",
    re.IGNORECASE,
)


def _clean_safe_text(value: str, *, field_label: str, min_len: int, max_len: int) -> str:
    cleaned = value.strip()
    if any(ord(ch) < 32 and ch not in ("\n", "\r", "\t") for ch in cleaned):
        raise ValueError(f"{field_label} chứa ký tự điều khiển không hợp lệ.")
    if _DANGEROUS_HTML_RE.search(cleaned):
        raise ValueError(f"{field_label} chứa thẻ HTML hoặc mã kịch bản không được phép (NFR-12).")
    if len(cleaned) < min_len:
        raise ValueError(f"{field_label} phải có ít nhất {min_len} ký tự.")
    if len(cleaned) > max_len:
        raise ValueError(f"{field_label} không được vượt quá {max_len} ký tự.")
    return cleaned


HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
INTERNAL_RECORD_NOTICE = (
    "Bản ghi thu tiền nội bộ do Tài chính nhập; không phải xác nhận tiền từ ngân hàng hay hóa đơn kế toán."
)
INTERNAL_REVERSAL_NOTICE = (
    "Đính chính sổ sách nội bộ; không phát sinh lệnh hoàn tiền tại ngân hàng."
)


class RecordPaymentRequest(BaseModel):
    """
    Input payload for FIN recording an immutable payment collection on a ServiceOrder (PAY-02).
    Canonical constraints cited from specs/034-payment-collection-recording/data-model.md (§2.1):
    - RecordPaymentRequest.amount_vnd: positive integer VND (> 0, <= 100_000_000_000) (BR-03)
    - RecordPaymentRequest.actual_paid_at: datetime converted to UTC naive (Asia/Ho_Chi_Minh if naive), <= now + 15 min
    - RecordPaymentRequest.payment_method: Literal['CASH', 'BANK_TRANSFER']
    - RecordPaymentRequest.reference_code: optional for CASH, mandatory (min 2 chars, max 120) for BANK_TRANSFER, NFR-12 sanitized
    - RecordPaymentRequest.notes: optional <= 1000 chars, NFR-12 XSS sanitized
    - RecordPaymentRequest.idempotency_key: optional <= 80 chars (NFR-05)
    """

    amount_vnd: int = Field(..., gt=0, le=100_000_000_000)
    actual_paid_at: datetime
    payment_method: Literal["CASH", "BANK_TRANSFER"]
    reference_code: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=1000)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)

    @field_validator("actual_paid_at")
    @classmethod
    def validate_actual_paid_at(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            dt_utc = v.replace(tzinfo=HCM_TZ).astimezone(timezone.utc).replace(tzinfo=None)
        else:
            dt_utc = v.astimezone(timezone.utc).replace(tzinfo=None)
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        if dt_utc > now_utc + timedelta(minutes=15):
            raise ValueError(
                "Thời điểm thực tế nhận tiền không được vượt quá hiện tại quá 15 phút."
            )
        return dt_utc

    @field_validator("reference_code")
    @classmethod
    def validate_reference_code(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        return _clean_safe_text(
            cleaned,
            field_label="Mã tham chiếu / Số chứng từ",
            min_len=2,
            max_len=120,
        )

    @field_validator("notes")
    @classmethod
    def validate_notes(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        return _clean_safe_text(
            cleaned, field_label="Ghi chú nội bộ", min_len=1, max_len=1000
        )

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        if len(cleaned) > 80:
            raise ValueError("Khóa chống lặp không được vượt quá 80 ký tự.")
        return cleaned

    @model_validator(mode="after")
    def validate_bank_transfer_reference(self) -> "RecordPaymentRequest":
        if self.payment_method == "BANK_TRANSFER" and not self.reference_code:
            raise ValueError(
                "Thu tiền bằng chuyển khoản (BANK_TRANSFER) bắt buộc phải nhập Mã tham chiếu / Số giao dịch ngân hàng (tối thiểu 2 ký tự)."
            )
        return self


class ReversePaymentRequest(BaseModel):
    """
    Input payload for FIN reversing a POSTED COLLECTION transaction in full (PAY-03).
    Canonical constraints cited from specs/035-payment-collection-reversal/data-model.md (§2.1):
    - extra="forbid" blocks partial amount overrides (amount_vnd, etc.)
    - ReversePaymentRequest.reason: required 3..500 chars, NFR-12 XSS sanitized
    - ReversePaymentRequest.idempotency_key: optional <= 80 chars (NFR-05)
    """

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(..., min_length=3, max_length=500)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, v: str) -> str:
        return _clean_safe_text(
            v,
            field_label="Lý do đảo khoản thu",
            min_len=3,
            max_len=500,
        )

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        if len(cleaned) > 80:
            raise ValueError("Khóa chống lặp không được vượt quá 80 ký tự.")
        return cleaned


class PaymentTransactionItem(BaseModel):
    """
    Immutable payment collection or reversal transaction response item (PAY-02 / PAY-03 / BR-14).
    Canonical reversal fields cited from specs/035-payment-collection-reversal/data-model.md (§2.2):
    - PaymentTransactionItem.reversed_transaction_code
    - PaymentTransactionItem.reversed_by_transaction_code
    - PaymentTransactionItem.reversal_reason
    - PaymentTransactionItem.is_reversal
    - PaymentTransactionItem.can_reverse
    - PaymentTransactionItem.reversal_notice
    """

    id: int
    transaction_code: str
    order_code: str
    transaction_type: str
    status: str
    amount_vnd: int
    actual_paid_at_display: str
    payment_method: str
    reference_code: Optional[str] = None
    notes: Optional[str] = None
    has_evidence: bool = False
    evidence_original_name: Optional[str] = None
    evidence_size_bytes: Optional[int] = None
    recorded_by_username: str
    recorded_at_display: str
    internal_record_notice: str = INTERNAL_RECORD_NOTICE
    idempotent_replay: bool = False
    reversed_transaction_code: Optional[str] = None
    reversed_by_transaction_code: Optional[str] = None
    reversal_reason: Optional[str] = None
    is_reversal: bool = False
    can_reverse: bool = False
    reversal_notice: Optional[str] = None
