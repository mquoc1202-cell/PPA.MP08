import html
import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.exceptions import (
    BusinessRuleViolationError,
    EntityNotFoundError,
    RateLimitExceededError,
)
from src.core.logging import get_logger
from src.models.public_content import PublicServiceCode
from src.models.service_request import (
    RequestLotLine,
    RequestSource,
    ServiceRequest,
    ServiceRequestStatus,
)
from src.repositories.service_request_repo import ServiceRequestRepository
from src.schemas.service_request import (
    PublicServiceRequestReceipt,
    RequestLotLineOutput,
)
from src.services.lookup_token_service import LookupTokenService

logger = get_logger("service_request_service")

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
RATE_LIMIT_MAX_REQUESTS = 5
RATE_LIMIT_WINDOW_MINUTES = 10
PAST_GRACE_MINUTES = 5

SERVICE_LABELS = {
    PublicServiceCode.FREIGHT.value: "Vận tải hàng hóa nội địa",
    PublicServiceCode.RENTAL.value: "Thuê xe tải không kèm tài xế",
    PublicServiceCode.WAREHOUSE.value: "Kho lưu ngắn hạn & trung chuyển",
}

DISTINCTION_NOTICE = (
    "Yêu cầu của quý khách đã được tiếp nhận ở trạng thái chờ tư vấn. "
    "Đây chưa phải xác nhận cung cấp dịch vụ, chưa giữ xe và chưa chốt báo giá."
)

_SCRIPT_STYLE_RE = re.compile(r"<\s*(script|style|iframe|object|embed)\b[^>]*>.*?<\s*/\s*\1\s*>", re.IGNORECASE | re.DOTALL)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_JS_PROTOCOL_RE = re.compile(r"javascript\s*:", re.IGNORECASE)
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_PHONE_STRIP_RE = re.compile(r"[\s\-\.\(\)]+")
_PHONE_VALID_RE = re.compile(r"^\+?[0-9]{8,15}$")


class ServiceRequestValidationError(BusinessRuleViolationError):
    """Validation error carrying per-field messages so SSR forms can highlight exact fields."""

    def __init__(self, field_errors: Dict[str, str], message: Optional[str] = None):
        self.field_errors = field_errors
        summary = message or next(iter(field_errors.values()), "Dữ liệu yêu cầu không hợp lệ.")
        super().__init__(summary)


class ServiceRequestService:
    """Business logic for public service request validation, idempotency, rate limit, and persistence (PUB-02)."""

    def __init__(self, db: Session):
        self.db = db
        self.repo = ServiceRequestRepository(db)

    @staticmethod
    def generate_submission_key() -> str:
        """Generate a new unique idempotency token for a fresh request form."""
        return secrets.token_urlsafe(24)

    @staticmethod
    def sanitize_plain_text(raw: Optional[str]) -> str:
        """Trim whitespace and neutralize script/HTML markup in user-supplied text (NFR-12)."""
        if not raw:
            return ""
        cleaned = _SCRIPT_STYLE_RE.sub("", str(raw))
        cleaned = _HTML_TAG_RE.sub("", cleaned)
        cleaned = _JS_PROTOCOL_RE.sub("", cleaned)
        cleaned = cleaned.strip()
        return html.unescape(cleaned).strip()

    @staticmethod
    def normalize_phone(raw_phone: Optional[str]) -> str:
        """Normalize contact phone number allowing optional leading '+' and 8-15 digits."""
        if not raw_phone:
            raise ValueError("Vui lòng nhập số điện thoại liên hệ.")
        trimmed = raw_phone.strip()
        normalized = _PHONE_STRIP_RE.sub("", trimmed)
        if not _PHONE_VALID_RE.match(normalized):
            raise ValueError("Số điện thoại không hợp lệ (chỉ gồm dấu + đầu tùy chọn và 8–15 chữ số).")
        return normalized

    @staticmethod
    def parse_hcm_datetime(raw_value: Optional[str], field_label: str) -> datetime:
        """Parse ISO/datetime-local input in Asia/Ho_Chi_Minh and validate present/future."""
        if not raw_value or not str(raw_value).strip():
            raise ValueError(f"Vui lòng nhập {field_label}.")
        text = str(raw_value).strip()
        try:
            dt = datetime.fromisoformat(text)
        except ValueError as exc:
            raise ValueError(f"{field_label} không đúng định dạng ngày giờ hợp lệ.") from exc

        if dt.tzinfo is None:
            dt_hcm = dt.replace(tzinfo=HCM_TZ)
        else:
            dt_hcm = dt.astimezone(HCM_TZ)

        now_hcm = datetime.now(HCM_TZ)
        if dt_hcm < now_hcm - timedelta(minutes=PAST_GRACE_MINUTES):
            raise ValueError(f"{field_label} phải ở thời điểm hiện tại hoặc tương lai.")

        return dt_hcm.astimezone(timezone.utc).replace(tzinfo=None)

    def _generate_request_code(self) -> str:
        """Generate unique immutable request code REQ-YYYYMMDD-XXXXXX (BR-01)."""
        date_part = datetime.now(HCM_TZ).strftime("%Y%m%d")
        for _ in range(10):
            suffix = secrets.token_hex(3).upper()
            code = f"REQ-{date_part}-{suffix}"
            if self.repo.get_by_request_code(code) is None:
                return code
        return f"REQ-{date_part}-{secrets.token_hex(4).upper()}"

    def _check_rate_limit(self, client_ip: Optional[str]) -> None:
        """Enforce NFR-12: maximum 5 new requests per IP within 10 minutes."""
        if not client_ip:
            return
        since_utc = (datetime.now(timezone.utc) - timedelta(minutes=RATE_LIMIT_WINDOW_MINUTES)).replace(tzinfo=None)
        recent_count = self.repo.count_recent_by_ip(client_ip, since_utc)
        if recent_count >= RATE_LIMIT_MAX_REQUESTS:
            logger.warning("Public request rate limit exceeded for IP bucket (count=%d)", recent_count)
            raise RateLimitExceededError(
                "Bạn đã gửi quá 5 yêu cầu trong 10 phút. Vui lòng thử lại sau ít phút.",
                retry_after_seconds=RATE_LIMIT_WINDOW_MINUTES * 60,
            )

    def _validate_length(
        self,
        value: str,
        field_key: str,
        label: str,
        min_len: int,
        max_len: int,
        errors: Dict[str, str],
        required: bool = True,
    ) -> str:
        if required and len(value) < min_len:
            errors[field_key] = f"Vui lòng nhập {label}."
            return value
        if len(value) > max_len:
            errors[field_key] = f"{label.capitalize()} không được vượt quá {max_len} ký tự."
        return value

    def _validate_and_prepare(self, data: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any], List[RequestLotLine]]:
        errors: Dict[str, str] = {}

        service_type = str(data.get("service_type") or "").strip().upper()
        if service_type not in SERVICE_LABELS:
            errors["service_type"] = "Vui lòng chọn loại dịch vụ hợp lệ (Vận tải, Thuê xe hoặc Kho)."

        customer_name = self.sanitize_plain_text(data.get("customer_name"))
        self._validate_length(customer_name, "customer_name", "tên khách hàng hoặc tổ chức", 1, 200, errors)

        contact_name = self.sanitize_plain_text(data.get("contact_name"))
        self._validate_length(contact_name, "contact_name", "tên người liên hệ", 1, 200, errors)

        phone_raw = str(data.get("phone") or "").strip()
        phone_normalized = ""
        try:
            phone_normalized = self.normalize_phone(phone_raw)
        except ValueError as exc:
            errors["phone"] = str(exc)

        email = self.sanitize_plain_text(data.get("email"))
        if email:
            if len(email) > 200 or not _EMAIL_RE.match(email):
                errors["email"] = "Email liên hệ không đúng định dạng."
        else:
            email = None

        notes = self.sanitize_plain_text(data.get("notes"))
        if notes:
            self._validate_length(notes, "notes", "ghi chú", 0, 2000, errors, required=False)
        else:
            notes = None

        consent_raw = data.get("consent_accepted")
        consent_accepted = consent_raw is True or str(consent_raw).strip().lower() in {"true", "1", "on", "yes"}
        if not consent_accepted:
            errors["consent_accepted"] = "Vui lòng xác nhận đã đọc thông tin sử dụng dữ liệu liên hệ trước khi gửi."

        submission_key = str(data.get("submission_key") or "").strip()
        if len(submission_key) < 8 or len(submission_key) > 64:
            errors["submission_key"] = "Khóa phiên gửi biểu mẫu không hợp lệ. Vui lòng tải lại trang."

        service_details: Dict[str, Any] = {}
        lot_lines: List[RequestLotLine] = []

        if service_type == PublicServiceCode.FREIGHT.value:
            pickup_location = self.sanitize_plain_text(data.get("pickup_location"))
            self._validate_length(pickup_location, "pickup_location", "điểm lấy hàng", 1, 200, errors)

            dropoff_location = self.sanitize_plain_text(data.get("dropoff_location"))
            self._validate_length(dropoff_location, "dropoff_location", "điểm giao hàng", 1, 200, errors)

            cargo_description = self.sanitize_plain_text(data.get("cargo_description"))
            self._validate_length(cargo_description, "cargo_description", "tên hoặc mô tả hàng hóa", 1, 500, errors)

            raw_weight = data.get("estimated_weight_kg")
            weight_kg: Optional[float] = None
            if raw_weight is None or str(raw_weight).strip() == "":
                errors["estimated_weight_kg"] = "Vui lòng nhập khối lượng ước tính (kg)."
            else:
                try:
                    weight_kg = float(raw_weight)
                    if weight_kg <= 0:
                        errors["estimated_weight_kg"] = "Khối lượng ước tính (kg) phải là số dương lớn hơn 0."
                except (TypeError, ValueError):
                    errors["estimated_weight_kg"] = "Khối lượng ước tính (kg) phải là số hợp lệ."

            pickup_utc: Optional[datetime] = None
            try:
                pickup_utc = self.parse_hcm_datetime(data.get("expected_pickup_time"), "thời gian lấy hàng dự kiến")
            except ValueError as exc:
                errors["expected_pickup_time"] = str(exc)

            estimated_volume = self.sanitize_plain_text(data.get("estimated_volume")) or None
            if estimated_volume and len(estimated_volume) > 100:
                errors["estimated_volume"] = "Thể tích ước tính không được vượt quá 100 ký tự."

            preservation_notes = self.sanitize_plain_text(data.get("preservation_notes")) or None
            if preservation_notes and len(preservation_notes) > 500:
                errors["preservation_notes"] = "Yêu cầu bảo quản không được vượt quá 500 ký tự."

            service_details = {
                "pickup_location": pickup_location,
                "dropoff_location": dropoff_location,
                "cargo_description": cargo_description,
                "estimated_weight_kg": weight_kg,
                "expected_pickup_time": pickup_utc.replace(tzinfo=timezone.utc).astimezone(HCM_TZ).strftime("%d/%m/%Y %H:%M") if pickup_utc else None,
                "estimated_volume": estimated_volume,
                "preservation_notes": preservation_notes,
            }

        elif service_type == PublicServiceCode.RENTAL.value:
            desired_vehicle_type = self.sanitize_plain_text(data.get("desired_vehicle_type"))
            self._validate_length(desired_vehicle_type, "desired_vehicle_type", "loại xe / tải trọng mong muốn", 1, 200, errors)

            rental_purpose = self.sanitize_plain_text(data.get("rental_purpose"))
            self._validate_length(rental_purpose, "rental_purpose", "mục đích sử dụng xe", 1, 500, errors)

            start_utc: Optional[datetime] = None
            end_utc: Optional[datetime] = None
            try:
                start_utc = self.parse_hcm_datetime(data.get("expected_start_time"), "thời gian bắt đầu thuê dự kiến")
            except ValueError as exc:
                errors["expected_start_time"] = str(exc)

            try:
                end_utc = self.parse_hcm_datetime(data.get("expected_end_time"), "thời gian kết thúc thuê dự kiến")
            except ValueError as exc:
                errors["expected_end_time"] = str(exc)

            if start_utc and end_utc and end_utc <= start_utc:
                errors["expected_end_time"] = "Thời gian kết thúc dự kiến phải lớn hơn thời gian bắt đầu (BR-07)."

            service_details = {
                "desired_vehicle_type": desired_vehicle_type,
                "expected_start_time": start_utc.replace(tzinfo=timezone.utc).astimezone(HCM_TZ).strftime("%d/%m/%Y %H:%M") if start_utc else None,
                "expected_end_time": end_utc.replace(tzinfo=timezone.utc).astimezone(HCM_TZ).strftime("%d/%m/%Y %H:%M") if end_utc else None,
                "rental_purpose": rental_purpose,
            }

        elif service_type == PublicServiceCode.WAREHOUSE.value:
            cargo_description = self.sanitize_plain_text(data.get("cargo_description"))
            self._validate_length(cargo_description, "cargo_description", "tên hoặc mô tả hàng hóa", 1, 500, errors)

            inbound_utc: Optional[datetime] = None
            outbound_utc: Optional[datetime] = None
            try:
                inbound_utc = self.parse_hcm_datetime(data.get("expected_inbound_time"), "thời gian nhập kho dự kiến")
            except ValueError as exc:
                errors["expected_inbound_time"] = str(exc)

            try:
                outbound_utc = self.parse_hcm_datetime(data.get("expected_outbound_time"), "thời gian xuất kho dự kiến")
            except ValueError as exc:
                errors["expected_outbound_time"] = str(exc)

            if inbound_utc and outbound_utc and outbound_utc < inbound_utc:
                errors["expected_outbound_time"] = "Thời gian xuất kho dự kiến không được trước thời gian nhập kho."

            raw_weight = data.get("estimated_weight_kg")
            weight_kg_opt: Optional[float] = None
            if raw_weight is not None and str(raw_weight).strip() != "":
                try:
                    weight_kg_opt = float(raw_weight)
                    if weight_kg_opt <= 0:
                        errors["estimated_weight_kg"] = "Khối lượng ước tính (kg) phải lớn hơn 0."
                except (TypeError, ValueError):
                    errors["estimated_weight_kg"] = "Khối lượng ước tính (kg) phải là số hợp lệ."

            raw_lines = data.get("lot_lines") or []
            if not isinstance(raw_lines, list) or len(raw_lines) == 0:
                errors["lot_lines"] = "Vui lòng nhập ít nhất một dòng hàng có số lượng nguyên dương và đơn vị đếm (BR-10)."
            else:
                for idx, line in enumerate(raw_lines):
                    if not isinstance(line, dict):
                        errors["lot_lines"] = "Dữ liệu dòng hàng không hợp lệ."
                        break
                    unit = self.sanitize_plain_text(line.get("counting_unit"))
                    desc = self.sanitize_plain_text(line.get("item_description")) or None
                    qty_raw = line.get("quantity")
                    if not unit or len(unit) > 30:
                        errors["lot_lines"] = f"Dòng hàng #{idx + 1}: vui lòng nhập đơn vị đếm cố định (1–30 ký tự)."
                        break
                    if desc and len(desc) > 200:
                        errors["lot_lines"] = f"Dòng hàng #{idx + 1}: mô tả không vượt quá 200 ký tự."
                        break
                    try:
                        if isinstance(qty_raw, bool):
                            raise ValueError("bool not int")
                        qty_float = float(str(qty_raw).strip())
                        qty_int = int(qty_float)
                        if qty_int <= 0 or qty_float != qty_int:
                            raise ValueError("not positive integer")
                    except (TypeError, ValueError):
                        errors["lot_lines"] = f"Dòng hàng #{idx + 1}: số lượng phải là số nguyên dương (BR-10)."
                        break
                    lot_lines.append(
                        RequestLotLine(
                            item_description=desc,
                            counting_unit=unit,
                            quantity=qty_int,
                        )
                    )

            service_details = {
                "cargo_description": cargo_description,
                "expected_inbound_time": inbound_utc.replace(tzinfo=timezone.utc).astimezone(HCM_TZ).strftime("%d/%m/%Y %H:%M") if inbound_utc else None,
                "expected_outbound_time": outbound_utc.replace(tzinfo=timezone.utc).astimezone(HCM_TZ).strftime("%d/%m/%Y %H:%M") if outbound_utc else None,
                "estimated_weight_kg": weight_kg_opt,
            }

        if errors:
            raise ServiceRequestValidationError(errors)

        common = {
            "service_type": service_type,
            "customer_name": customer_name,
            "contact_name": contact_name,
            "phone_raw": phone_raw[:30],
            "phone_normalized": phone_normalized,
            "email": email,
            "notes": notes,
            "submission_key": submission_key,
        }
        return common, service_details, lot_lines

    @staticmethod
    def to_receipt(
        entity: ServiceRequest,
        is_duplicate: bool = False,
        lookup_token: Optional[str] = None,
    ) -> PublicServiceRequestReceipt:
        """Map ORM entity to BR-18 compliant public receipt DTO."""
        try:
            details = json.loads(entity.service_details_json or "{}")
            if not isinstance(details, dict):
                details = {}
        except (TypeError, ValueError):
            details = {}

        created_utc = entity.created_at
        if created_utc.tzinfo is None:
            created_utc = created_utc.replace(tzinfo=timezone.utc)
        submitted_hcm = created_utc.astimezone(HCM_TZ).strftime("%d/%m/%Y %H:%M:%S (Asia/Ho_Chi_Minh)")

        lot_outputs = [
            RequestLotLineOutput(
                item_description=line.item_description,
                counting_unit=line.counting_unit,
                quantity=line.quantity,
            )
            for line in (entity.lot_lines or [])
        ]

        if lookup_token:
            token_notice = (
                "Vui lòng lưu giữ riêng mã yêu cầu và token tra cứu này để theo dõi tiến độ về sau. "
                "Hệ thống chỉ lưu bản băm bảo mật, không tự ghi token vào URL và không gửi lại tự động."
            )
        else:
            token_notice = (
                "Token tra cứu chỉ được cấp một lần ngay khi khởi tạo hồ sơ. "
                "Nếu quý khách làm mất token, vui lòng liên hệ bộ phận Kinh doanh (SAL) để xác minh và cấp lại."
            )

        return PublicServiceRequestReceipt(
            request_code=entity.request_code,
            service_type=entity.service_type,
            service_label=SERVICE_LABELS.get(entity.service_type, entity.service_type),
            status=entity.status,
            status_label="Đã tiếp nhận — Chờ tư vấn",
            submitted_at_display=submitted_hcm,
            customer_name=entity.customer_name,
            contact_name=entity.contact_name,
            phone_normalized=entity.phone_normalized,
            email=entity.email,
            notes=entity.notes,
            service_details=details,
            lot_lines=lot_outputs,
            distinction_notice=DISTINCTION_NOTICE,
            is_duplicate_submission=is_duplicate,
            lookup_token=lookup_token,
            lookup_token_notice=token_notice,
        )

    def submit_public_request(
        self,
        raw_data: Dict[str, Any],
        client_ip: Optional[str] = None,
    ) -> PublicServiceRequestReceipt:
        """
        Validate, enforce idempotency and rate limit, and persist a NEW WEBSITE ServiceRequest.
        Issues a 192-bit lookup token upon initial creation (NFR-03).
        Does NOT create Customer, Quote, ServiceOrder, or ResourceBooking.
        """
        submission_key = str(raw_data.get("submission_key") or "").strip()
        if len(submission_key) >= 8:
            existing = self.repo.get_by_submission_key(submission_key)
            if existing is not None:
                logger.info("Idempotent replay for public request %s", existing.request_code)
                return self.to_receipt(existing, is_duplicate=True, lookup_token=None)

        common, service_details, lot_lines = self._validate_and_prepare(raw_data)
        self._check_rate_limit(client_ip)

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        entity = ServiceRequest(
            request_code=self._generate_request_code(),
            service_type=common["service_type"],
            source=RequestSource.WEBSITE.value,
            status=ServiceRequestStatus.NEW.value,
            customer_name=common["customer_name"],
            contact_name=common["contact_name"],
            phone_raw=common["phone_raw"],
            phone_normalized=common["phone_normalized"],
            email=common["email"],
            notes=common["notes"],
            consent_accepted=True,
            consent_at=now_utc,
            submission_key=common["submission_key"],
            client_ip=client_ip,
            service_details_json=json.dumps(service_details, ensure_ascii=False),
            created_at=now_utc,
            updated_at=now_utc,
        )

        persisted, created_new = self.repo.create_with_lot_lines(entity, lot_lines)
        raw_token: Optional[str] = None
        if created_new:
            raw_token = LookupTokenService(self.db).issue_initial_token(persisted.id)

        logger.info(
            "Public service request %s (%s, created=%s)",
            persisted.request_code,
            persisted.service_type,
            created_new,
        )
        return self.to_receipt(persisted, is_duplicate=not created_new, lookup_token=raw_token)

    def get_receipt_by_code(self, request_code: str) -> PublicServiceRequestReceipt:
        """Retrieve confirmation receipt for session-verified request_code."""
        entity = self.repo.get_by_request_code(request_code)
        if entity is None:
            raise EntityNotFoundError("Không tìm thấy hồ sơ yêu cầu đã gửi.")
        return self.to_receipt(entity, is_duplicate=False)
