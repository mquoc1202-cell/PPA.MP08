import re
from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

_DANGEROUS_HTML_RE = re.compile(r"<\s*script|</\s*script|javascript:|on\w+\s*=", re.IGNORECASE)
_PHONE_CLEAN_RE = re.compile(r"[^\d+]")


def _clean_safe_text(value: str, *, field_label: str, min_len: int, max_len: int) -> str:
    cleaned = (value or "").strip()
    if len(cleaned) < min_len or len(cleaned) > max_len:
        raise ValueError(f"{field_label} bắt buộc từ {min_len} đến {max_len} ký tự.")
    if _DANGEROUS_HTML_RE.search(cleaned):
        raise ValueError(f"{field_label} chứa nội dung không an toàn (NFR-12).")
    return cleaned


class RentalAvailabilityQuery(BaseModel):
    """
    Query DTO for RNT-01 truck availability search (BR-07, BR-08, BR-09).
    Cites data-model.md RentalAvailabilityQuery fields.
    """

    truck_type: Optional[str] = Field(default=None, max_length=50)
    min_capacity_kg: Optional[int] = Field(default=None, ge=1)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None

    @field_validator("truck_type")
    @classmethod
    def clean_truck_type(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class AvailableTruckItem(BaseModel):
    """Eligible ACTIVE truck returned by RNT-01 availability search."""

    id: int
    plate_number: str
    truck_type: str
    capacity_kg: int
    description: Optional[str] = None
    status: str


class RentalReserveRequest(BaseModel):
    """
    Strict RNT-01 reservation confirmation payload (DSP only).
    Cites data-model.md RentalReserveRequest fields.
    """

    model_config = ConfigDict(extra="forbid")

    truck_id: int = Field(..., ge=1)
    start_time: datetime
    end_time: datetime
    notes: Optional[str] = Field(default=None, max_length=500)
    version: int = Field(..., ge=1)

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class RentalModifyReservationRequest(BaseModel):
    """
    Strict RNT-02 payload for DSP to swap truck or reschedule a RESERVED rental before handover.
    Cites data-model.md RentalModifyReservationRequest fields; extra="forbid" blocks price/scope edits.
    """

    model_config = ConfigDict(extra="forbid")

    truck_id: int = Field(..., ge=1)
    start_time: datetime
    end_time: datetime
    reason: str = Field(..., min_length=5, max_length=500)
    customer_communication_note: str = Field(..., min_length=5, max_length=1000)
    version: int = Field(..., ge=1)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if len(cleaned) < 5:
            raise ValueError("Lý do đổi giữ xe bắt buộc từ 5 đến 500 ký tự.")
        return cleaned

    @field_validator("customer_communication_note")
    @classmethod
    def clean_comm_note(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if len(cleaned) < 5:
            raise ValueError("Ghi chú trao đổi với khách hàng bắt buộc từ 5 đến 1000 ký tự.")
        return cleaned


class RentalReleaseReservationRequest(BaseModel):
    """
    Strict RNT-02 payload for DSP to release a RESERVED truck back to UNASSIGNED without cancelling order.
    Cites data-model.md RentalReleaseReservationRequest fields.
    """

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(..., min_length=5, max_length=500)
    customer_communication_note: str = Field(..., min_length=5, max_length=1000)
    version: int = Field(..., ge=1)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if len(cleaned) < 5:
            raise ValueError("Lý do bỏ giữ xe bắt buộc từ 5 đến 500 ký tự.")
        return cleaned

    @field_validator("customer_communication_note")
    @classmethod
    def clean_comm_note(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if len(cleaned) < 5:
            raise ValueError("Ghi chú trao đổi với khách hàng bắt buộc từ 5 đến 1000 ký tự.")
        return cleaned


class RentalHandoverRequest(BaseModel):
    """
    Strict RNT-03 vehicle handover confirmation payload (TPL-RNT-001 & NFR-07/NFR-12).
    Cites data-model.md RentalHandoverRequest fields.
    """

    model_config = ConfigDict(extra="forbid")

    actual_handover_at: datetime
    receiver_name: str = Field(..., min_length=1, max_length=200)
    receiver_phone: Optional[str] = Field(default=None, max_length=30)
    odometer_km: int = Field(..., ge=0)
    body_condition: str = Field(..., min_length=1, max_length=2000)
    fuel_level: str = Field(..., min_length=1, max_length=500)
    accessories: str = Field(..., min_length=1, max_length=2000)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)
    identity_verification_required: bool = False
    identity_verification_note: Optional[str] = Field(default=None, max_length=500)
    identity_doc_retention_days: Optional[int] = Field(default=None, ge=1, le=365)
    version: int = Field(..., ge=1)

    @field_validator("receiver_name")
    @classmethod
    def validate_receiver_name(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Tên/người đại diện nhận xe", min_len=1, max_len=200)

    @field_validator("receiver_phone")
    @classmethod
    def validate_receiver_phone(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        raw = v.strip()
        if not raw:
            return None
        normalized = _PHONE_CLEAN_RE.sub("", raw)
        digits = normalized[1:] if normalized.startswith("+") else normalized
        if not digits.isdigit() or len(digits) < 8 or len(digits) > 15:
            raise ValueError("Số điện thoại người nhận không hợp lệ (8–15 chữ số, tùy chọn dấu + đầu).")
        return normalized

    @field_validator("body_condition")
    @classmethod
    def validate_body_condition(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Tình trạng thân xe", min_len=1, max_len=2000)

    @field_validator("fuel_level")
    @classmethod
    def validate_fuel_level(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Nhiên liệu mô tả", min_len=1, max_len=500)

    @field_validator("accessories")
    @classmethod
    def validate_accessories(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Danh sách phụ kiện", min_len=1, max_len=2000)

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None

    @field_validator("identity_verification_note")
    @classmethod
    def validate_identity_note(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        return _clean_safe_text(cleaned, field_label="Ghi chú xác minh định danh", min_len=1, max_len=500)


class RentalHandoverNoteCreateRequest(BaseModel):
    """
    Append-only addendum note added by DSP onto a confirmed handover protocol.
    Cites data-model.md RentalHandoverNoteCreateRequest.note.
    """

    model_config = ConfigDict(extra="forbid")

    note: str = Field(..., min_length=5, max_length=2000)

    @field_validator("note")
    @classmethod
    def validate_note(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Ghi chú bổ sung", min_len=5, max_len=2000)


class RentalReturnRequest(BaseModel):
    """
    Strict RNT-04 vehicle return comparison & confirmation payload (TPL-RNT-001 & NFR-07/NFR-12).
    Cites data-model.md RentalReturnRequest fields; extra="forbid" blocks financial/fine mutation.
    """

    model_config = ConfigDict(extra="forbid")

    actual_return_at: datetime
    return_person_name: str = Field(..., min_length=1, max_length=200)
    return_person_phone: Optional[str] = Field(default=None, max_length=30)
    return_odometer_km: int = Field(..., ge=0)
    return_body_condition: str = Field(..., min_length=1, max_length=2000)
    return_fuel_level: str = Field(..., min_length=1, max_length=500)
    return_accessories: str = Field(..., min_length=1, max_length=2000)
    needs_maintenance: bool = False
    maintenance_note: Optional[str] = Field(default=None, max_length=500)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)
    version: int = Field(..., ge=1)

    @field_validator("return_person_name")
    @classmethod
    def validate_return_person_name(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Người trả xe", min_len=1, max_len=200)

    @field_validator("return_person_phone")
    @classmethod
    def validate_return_person_phone(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        raw = v.strip()
        if not raw:
            return None
        normalized = _PHONE_CLEAN_RE.sub("", raw)
        digits = normalized[1:] if normalized.startswith("+") else normalized
        if not digits.isdigit() or len(digits) < 8 or len(digits) > 15:
            raise ValueError("Số điện thoại người trả không hợp lệ (8–15 chữ số, tùy chọn dấu + đầu).")
        return normalized

    @field_validator("return_body_condition")
    @classmethod
    def validate_return_body_condition(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Tình trạng thân xe khi trả", min_len=1, max_len=2000)

    @field_validator("return_fuel_level")
    @classmethod
    def validate_return_fuel_level(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Nhiên liệu khi trả", min_len=1, max_len=500)

    @field_validator("return_accessories")
    @classmethod
    def validate_return_accessories(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Phụ kiện khi trả", min_len=1, max_len=2000)

    @field_validator("maintenance_note")
    @classmethod
    def validate_maintenance_note(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        return _clean_safe_text(cleaned, field_label="Ghi chú kiểm tra bảo dưỡng", min_len=1, max_len=500)

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class RentalReturnNoteCreateRequest(BaseModel):
    """
    Append-only addendum note added by DSP onto a confirmed return protocol (RNT-04).
    Cites data-model.md RentalReturnNoteCreateRequest.note.
    """

    model_config = ConfigDict(extra="forbid")

    note: str = Field(..., min_length=5, max_length=2000)

    @field_validator("note")
    @classmethod
    def validate_note(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Ghi chú bổ sung nhận lại", min_len=5, max_len=2000)


class RentalEvidenceItem(BaseModel):
    """Read-only view item for attached RNT-03/RNT-04 evidence."""

    id: int
    stage: str
    file_name: str
    file_size_bytes: int
    mime_type: str
    is_identity_copy: bool = False
    retention_expires_at_display: Optional[str] = None
    uploaded_by_username: Optional[str] = None
    created_at_display: str
    download_url: str


class RentalHandoverNoteItem(BaseModel):
    """Append-only handover addendum note view item."""

    id: int
    stage: str
    note: str
    author_username: str
    created_at_display: str


class RentalAuditItem(BaseModel):
    """BR-17 audit trail view item on a RentalRecord."""

    id: int
    action: str
    previous_status: Optional[str] = None
    new_status: str
    truck_plate: Optional[str] = None
    window_display: Optional[str] = None
    actor_username: str
    reason: Optional[str] = None
    customer_communication_note: Optional[str] = None
    change_summary: Optional[str] = None
    created_at_display: str


class RentalCompleteRequest(BaseModel):
    """
    RNT-05 completion confirmation payload (DSP only).
    Cites data-model.md RentalCompleteRequest fields.
    """

    model_config = ConfigDict(extra="forbid")

    completion_note: Optional[str] = Field(default=None, max_length=1000)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)
    version: int = Field(..., ge=1)

    @field_validator("completion_note")
    @classmethod
    def validate_completion_note(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        return _clean_safe_text(cleaned, field_label="Ghi chú hoàn tất", min_len=1, max_len=1000)

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class RentalCompletionExceptionCreateRequest(BaseModel):
    """
    RNT-05 post-COMPLETED exception amendment proposal (DSP or SAL).
    Cites data-model.md RentalCompletionExceptionCreateRequest fields.
    """

    model_config = ConfigDict(extra="forbid")

    category: Literal[
        "ODO_ERROR",
        "CONDITION_MISMATCH",
        "BILLING_DISCREPANCY",
        "MISSING_DOCUMENT",
        "OTHER",
    ]
    title: str
    description: str
    proposed_resolution: str
    reference_amount_vnd: Optional[int] = Field(default=None, ge=0)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Tiêu đề sai sót", min_len=5, max_len=200)

    @field_validator("description")
    @classmethod
    def validate_description(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Mô tả sai sót", min_len=10, max_len=2000)

    @field_validator("proposed_resolution")
    @classmethod
    def validate_proposed_resolution(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Đề xuất xử lý ngoại lệ", min_len=10, max_len=1000)

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class RentalCompletionExceptionReviewRequest(BaseModel):
    """
    RNT-05 MGR approval/rejection decision for a post-COMPLETED exception amendment.
    Cites data-model.md RentalCompletionExceptionReviewRequest fields.
    """

    model_config = ConfigDict(extra="forbid")

    decision: Literal["APPROVED", "REJECTED"]
    review_notes: str
    version: int = Field(..., ge=1)

    @field_validator("review_notes")
    @classmethod
    def validate_review_notes(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Ghi chú phê duyệt ngoại lệ", min_len=5, max_len=1000)


class RentalSurchargeViewItem(BaseModel):
    """Read-only SAL-08 surcharge item projected onto RentalDetail (RNT-05)."""

    surcharge_code: str
    reason: str
    amount_vnd: int
    status: str
    notes: Optional[str] = None
    requested_by_username: str
    requested_by_role: str
    requested_at_display: str
    reviewed_by_username: Optional[str] = None
    review_notes: Optional[str] = None
    reviewed_at_display: Optional[str] = None
    evidence_original_name: str
    can_download_evidence: bool = False
    download_url: str


class RentalPaymentReadOnlySummary(BaseModel):
    """Strict read-only PAY-01/PAY-02 payment & receivable summary on RentalDetail (RNT-05)."""

    base_locked_amount_vnd: int = 0
    approved_surcharge_vnd: int = 0
    rejected_surcharge_vnd: int = 0
    total_receivable_vnd: int = 0
    collected_amount_vnd: int = 0
    remaining_amount_vnd: int = 0
    payment_status: str = "UNPAID"
    payment_due_date_display: Optional[str] = None
    is_payment_overdue: bool = False
    approved_surcharge_count: int = 0
    rejected_surcharge_count: int = 0
    pending_surcharge_count: int = 0


class RentalCompletionExceptionItem(BaseModel):
    """Post-COMPLETED exception amendment view item (RNT-05)."""

    id: int
    exception_code: str
    category: str
    title: str
    description: str
    proposed_resolution: str
    reference_amount_vnd: Optional[int] = None
    status: str
    evidence_original_name: Optional[str] = None
    evidence_size_bytes: Optional[int] = None
    download_url: Optional[str] = None
    requested_by_username: str
    requested_by_role: str
    requested_at_display: str
    reviewed_by_username: Optional[str] = None
    review_notes: Optional[str] = None
    reviewed_at_display: Optional[str] = None
    version: int = 1
    can_review: bool = False


class RentalSummaryItem(BaseModel):
    """Paginated summary row for /rentals list (NFR-06)."""

    id: int
    rental_code: str
    order_code: Optional[str] = None
    order_status: Optional[str] = None
    status: str
    customer_name: str
    customer_code: Optional[str] = None
    desired_vehicle_type: str
    expected_start_display: str
    expected_end_display: str
    reserved_start_display: Optional[str] = None
    reserved_end_display: Optional[str] = None
    assigned_truck_id: Optional[int] = None
    assigned_truck_plate: Optional[str] = None
    assigned_truck_type: Optional[str] = None
    assigned_truck_capacity_kg: Optional[int] = None
    is_overdue: bool = False
    overdue_minutes: int = 0
    overdue_duration_display: Optional[str] = None
    version: int = 1


class RentalDetail(RentalSummaryItem):
    """Full RNT-01 detail payload including DSP eligibility & audit logs."""

    rental_purpose: str
    recipient_name: str
    recipient_phone: str
    expected_start_iso: str
    expected_end_iso: str
    reserved_start_iso: Optional[str] = None
    reserved_end_iso: Optional[str] = None
    reserved_by_username: Optional[str] = None
    reserved_at_display: Optional[str] = None
    can_reserve: bool = False
    reserve_block_reason: Optional[str] = None
    can_modify_reservation: bool = False
    can_release_reservation: bool = False
    modify_block_reason: Optional[str] = None
    actual_handover_at_display: Optional[str] = None
    actual_handover_at_iso: Optional[str] = None
    handover_recorded_at_display: Optional[str] = None
    handover_by_username: Optional[str] = None
    handover_receiver_name: Optional[str] = None
    handover_receiver_phone: Optional[str] = None
    handover_odometer_km: Optional[int] = None
    handover_body_condition: Optional[str] = None
    handover_fuel_level: Optional[str] = None
    handover_accessories: Optional[str] = None
    identity_verification_required: bool = False
    identity_verification_note: Optional[str] = None
    identity_doc_retention_until_display: Optional[str] = None
    can_handover: bool = False
    handover_block_reason: Optional[str] = None
    can_add_handover_note: bool = False
    handover_evidences: List[RentalEvidenceItem] = Field(default_factory=list)
    handover_notes: List[RentalHandoverNoteItem] = Field(default_factory=list)
    actual_return_at_display: Optional[str] = None
    actual_return_at_iso: Optional[str] = None
    return_recorded_at_display: Optional[str] = None
    return_by_username: Optional[str] = None
    return_person_name: Optional[str] = None
    return_person_phone: Optional[str] = None
    return_odometer_km: Optional[int] = None
    distance_traveled_km: Optional[int] = None
    return_body_condition: Optional[str] = None
    return_fuel_level: Optional[str] = None
    return_accessories: Optional[str] = None
    return_needs_maintenance: bool = False
    return_maintenance_note: Optional[str] = None
    late_minutes: int = 0
    late_duration_display: Optional[str] = None
    overdue_future_conflicts: List[dict] = Field(default_factory=list)
    maintenance_applied: bool = False
    maintenance_block_reason: Optional[str] = None
    maintenance_conflicting_bookings: List[dict] = Field(default_factory=list)
    can_return: bool = False
    return_block_reason: Optional[str] = None
    can_add_return_note: bool = False
    return_evidences: List[RentalEvidenceItem] = Field(default_factory=list)
    return_notes: List[RentalHandoverNoteItem] = Field(default_factory=list)
    surcharge_count: int = 0
    pending_surcharge_count: int = 0
    completed_at_display: Optional[str] = None
    completed_by_username: Optional[str] = None
    completion_note: Optional[str] = None
    can_complete: bool = False
    complete_block_reason: Optional[str] = None
    can_create_completion_exception: bool = False
    surcharges: List[RentalSurchargeViewItem] = Field(default_factory=list)
    payment_summary: Optional[RentalPaymentReadOnlySummary] = None
    completion_exceptions: List[RentalCompletionExceptionItem] = Field(default_factory=list)
    audit_logs: List[RentalAuditItem] = Field(default_factory=list)
    idempotent_replay: bool = False
