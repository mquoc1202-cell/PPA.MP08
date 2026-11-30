from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.exceptions import RateLimitExceededError
from src.core.logging import get_logger
from src.models.lookup_token import LookupTokenStatus
from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.service_request import ServiceRequest, ServiceRequestStatus
from src.models.trip import Trip, TripStatus
from src.models.trip_event import TripEventType
from src.models.trip_issue import IssueStatus
from src.repositories.lookup_attempt_repo import LookupAttemptRepository
from src.repositories.lookup_token_repo import LookupTokenRepository
from src.repositories.service_request_repo import ServiceRequestRepository
from src.schemas.progress_lookup import (
    PublicLookupRequest,
    PublicMilestoneItem,
    PublicProgressView,
    PublicSupportInfo,
)
from src.services.lookup_token_service import LookupTokenService
from src.services.public_content_service import PublicContentService

logger = get_logger("progress_lookup_service")

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
MAX_FAILED_ATTEMPTS_PER_IP = 10
LOCKOUT_WINDOW_MINUTES = 15

GENERIC_LOOKUP_FAILURE_MESSAGE = (
    "Không tìm thấy hồ sơ khớp với mã và token đã nhập, "
    "hoặc thông tin tra cứu không còn hiệu lực."
)
LOOKUP_RATE_LIMIT_MESSAGE = (
    "Bạn đã thử tra cứu quá nhiều lần không thành công. "
    "Vui lòng đợi tối đa 15 phút rồi thử lại; các trang thông tin dịch vụ vẫn truy cập bình thường."
)

_DUMMY_HASH = "0" * 64

_SERVICE_LABELS: Dict[str, str] = {
    "FREIGHT": "Vận Tải Hàng Hóa Nội Địa",
    "RENTAL": "Cho Thuê Xe Tải Không Kèm Tài Xế",
    "WAREHOUSE": "Kho Lưu Ngắn Hạn Theo Lô",
}

_REQUEST_STATUS_LABELS: Dict[str, str] = {
    ServiceRequestStatus.NEW.value: "Mới tiếp nhận (chờ tư vấn)",
    ServiceRequestStatus.CLARIFYING.value: "Đang làm rõ nhu cầu",
    ServiceRequestStatus.QUOTING.value: "Đang lập / chờ duyệt báo giá",
    ServiceRequestStatus.CONFIRMED.value: "Đã xác nhận triển khai",
    ServiceRequestStatus.CLOSED_LOST.value: "Đã đóng yêu cầu",
}

# Strict BR-18 public milestone dictionary — never mirrors raw internal notes
_TRIP_EVENT_PUBLIC_MAP: Dict[str, Tuple[str, str, Optional[str]]] = {
    TripEventType.PICKUP_CONFIRMED.value: (
        "PICKED_UP",
        "Đã nhận hàng",
        "Hoàn tất kiểm đếm và bàn giao nhận hàng tại điểm xuất phát.",
    ),
    TripEventType.DEPARTURE_CONFIRMED.value: (
        "IN_TRANSIT",
        "Đang vận chuyển",
        "Phương tiện đã xuất phát theo lộ trình vận hành thực tế.",
    ),
    TripEventType.DELIVERY_CONFIRMED.value: (
        "DELIVERED",
        "Đã giao hàng",
        "Hàng hóa đã được giao đến điểm nhận theo kế hoạch.",
    ),
    TripEventType.DELIVERY_FAILED.value: (
        "DELAYED_OR_ISSUE",
        "Chưa hoàn tất giao hàng",
        "Đơn vị vận hành đang phối hợp xử lý điểm giao hàng.",
    ),
    TripEventType.TRIP_COMPLETED.value: (
        "COMPLETED",
        "Hoàn thành vận chuyển",
        "Chuyến hàng đã hoàn thành quy trình bàn giao thực tế.",
    ),
    TripEventType.ISSUE_LOGGED.value: (
        "ISSUE_OPEN",
        "Ghi nhận sự cố / chậm tiến độ",
        "Phát sinh sự cố vận hành thực tế — điều phối viên đang theo dõi xử lý.",
    ),
    TripEventType.ISSUE_RESOLVED.value: (
        "ISSUE_RESOLVED",
        "Sự cố đã được khắc phục",
        "Sự cố vận hành đã được xử lý để tiếp tục lộ trình.",
    ),
    TripEventType.SCHEDULE_DELAYED.value: (
        "DELAYED_OR_ISSUE",
        "Điều chỉnh tiến độ dự kiến",
        "Lịch thực hiện được cập nhật theo tình hình vận hành thực tế.",
    ),
}


class PublicLookupFailedError(Exception):
    """Uniform anti-oracle lookup rejection for missing/mismatched/revoked/expired tokens."""

    def __init__(self, message: str = GENERIC_LOOKUP_FAILURE_MESSAGE):
        self.message = message
        super().__init__(message)


class PublicLookupValidationError(Exception):
    """Input validation / NFR-12 XSS rejection on SSR lookup submission."""

    def __init__(self, field_errors: Dict[str, str], message: str):
        self.field_errors = field_errors
        self.message = message
        super().__init__(message)


class ProgressLookupService:
    """
    Service handling PUB-04 public progress lookup (BR-05, BR-18, NFR-03, NFR-08, NFR-12, POL-PUB-002).
    Zero SQL or HTTP request objects allowed here.
    """

    def __init__(self, db: Session):
        self.db = db
        self.request_repo = ServiceRequestRepository(db)
        self.token_repo = LookupTokenRepository(db)
        self.attempt_repo = LookupAttemptRepository(db)
        self.token_service = LookupTokenService(db)
        self.public_content_service = PublicContentService(db)

    @staticmethod
    def _to_utc(dt: datetime) -> datetime:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    @classmethod
    def _format_hcm(cls, dt: Optional[datetime]) -> Optional[str]:
        if dt is None:
            return None
        local_dt = cls._to_utc(dt).astimezone(HCM_TZ)
        return f"{local_dt.strftime('%d/%m/%Y %H:%M')} (Asia/Ho_Chi_Minh)"

    def ensure_ip_not_blocked(self, client_ip: str) -> None:
        """
        Enforce NFR-03 temporary lock after 10 consecutive failed attempts/IP within 15 minutes.
        Must be invoked before verifying credentials so blocked IPs cannot probe oracle differences.
        """
        since_utc = datetime.now(timezone.utc) - timedelta(minutes=LOCKOUT_WINDOW_MINUTES)
        failures = self.attempt_repo.count_recent_failures_by_ip(client_ip, since_utc)
        if failures >= MAX_FAILED_ATTEMPTS_PER_IP:
            logger.warning("Public lookup throttled (NFR-03 >=%d failures/15m) for IP=%s", MAX_FAILED_ATTEMPTS_PER_IP, client_ip)
            raise RateLimitExceededError(LOOKUP_RATE_LIMIT_MESSAGE)

    def _build_support_info(self) -> PublicSupportInfo:
        contact = self.public_content_service.get_contact_info()
        meta = contact.metadata if contact and contact.metadata else {}
        return PublicSupportInfo(
            hotline=str(meta.get("hotline_display") or meta.get("hotline") or "1900 1088"),
            email=str(meta.get("email") or "contact@freight-logistics.vn"),
            working_hours=str(meta.get("working_hours") or "Thứ 2 - Thứ 7 (08:00 - 17:30)"),
            guidance_note=(
                "Nếu bạn làm mất token hoặc token đã bị thu hồi, vui lòng liên hệ bộ phận Kinh doanh (SAL) "
                "và cung cấp thông tin xác minh để được thu hồi token cũ và cấp lại token mới theo NFR-03."
            ),
        )

    def _build_milestones_and_status(
        self, req: ServiceRequest
    ) -> Tuple[str, str, str, List[PublicMilestoneItem], datetime]:
        events_with_sort: List[Tuple[datetime, int, PublicMilestoneItem]] = []
        seq = 0

        created_utc = self._to_utc(req.created_at)
        latest_ts = created_utc
        service_label = _SERVICE_LABELS.get(req.service_type, req.service_type)

        events_with_sort.append((
            created_utc,
            seq,
            PublicMilestoneItem(
                title="Đã tiếp nhận yêu cầu",
                stage_code="REQUEST_RECEIVED",
                occurred_at_display=self._format_hcm(created_utc) or "",
                detail=f"Loại dịch vụ: {service_label}.",
            ),
        ))
        seq += 1

        req_updated_utc = self._to_utc(req.updated_at or req.created_at)
        if req_updated_utc > latest_ts:
            latest_ts = req_updated_utc

        order_status: Optional[str] = None
        order_cancelled_at: Optional[datetime] = None
        linked_rental_status: Optional[str] = None
        linked_warehouse_status: Optional[str] = None
        if req.order_code:
            order_row = (
                self.db.query(
                    ServiceOrder.status,
                    ServiceOrder.cancelled_at,
                    ServiceOrder.linked_rental_id,
                    ServiceOrder.linked_warehouse_lot_id,
                )
                .filter(ServiceOrder.order_code == req.order_code)
                .first()
            )
            if order_row is not None:
                order_status, order_cancelled_at, linked_rental_id, linked_warehouse_lot_id = (
                    order_row[0],
                    order_row[1],
                    order_row[2],
                    order_row[3],
                )
            else:
                linked_rental_id = None
                linked_warehouse_lot_id = None

            # Determine order creation milestone timestamp (prioritize trip creation if earlier than updated_at)
            order_ts = self._to_utc(req.trip.created_at) if req.trip and req.trip.created_at else req_updated_utc
            if order_ts > latest_ts:
                latest_ts = order_ts
            events_with_sort.append((
                order_ts,
                seq,
                PublicMilestoneItem(
                    title="Đã phát sinh đơn dịch vụ",
                    stage_code="ORDER_CREATED",
                    occurred_at_display=self._format_hcm(order_ts) or "",
                    detail=f"Mã đơn dịch vụ liên kết: {req.order_code}.",
                ),
            ))
            seq += 1

            # Project ONLY BR-18 safe public milestone for RENTAL handover (no plate, recipient, ODO, notes, or files)
            if linked_rental_id is not None and order_status != ServiceOrderStatus.CANCELLED.value:
                from src.models.rental_record import RentalRecord

                r_row = (
                    self.db.query(
                        RentalRecord.status,
                        RentalRecord.actual_handover_at,
                        RentalRecord.actual_return_at,
                        RentalRecord.completed_at,
                    )
                    .filter(RentalRecord.id == linked_rental_id)
                    .first()
                )
                if r_row is not None:
                    linked_rental_status = r_row[0]
                    if r_row[1] is not None:
                        ho_utc = self._to_utc(r_row[1])
                        if ho_utc > latest_ts:
                            latest_ts = ho_utc
                        events_with_sort.append((
                            ho_utc,
                            seq,
                            PublicMilestoneItem(
                                title="Đã bàn giao xe thuê",
                                stage_code="RENTAL_HANDED_OVER",
                                occurred_at_display=self._format_hcm(ho_utc) or "",
                                detail="Phương tiện thuê đã được bàn giao theo hợp đồng.",
                            ),
                        ))
                        seq += 1
                    if r_row[2] is not None and linked_rental_status in {"RETURNED", "COMPLETED"}:
                        ret_utc = self._to_utc(r_row[2])
                        if ret_utc > latest_ts:
                            latest_ts = ret_utc
                        events_with_sort.append((
                            ret_utc,
                            seq,
                            PublicMilestoneItem(
                                title="Đã trả xe thuê",
                                stage_code="RENTAL_RETURNED",
                                occurred_at_display=self._format_hcm(ret_utc) or "",
                                detail="Phương tiện thuê đã được hoàn trả về đơn vị vận hành.",
                            ),
                        ))
                        seq += 1
                    if r_row[3] is not None and linked_rental_status == "COMPLETED":
                        cmp_utc = self._to_utc(r_row[3])
                        if cmp_utc > latest_ts:
                            latest_ts = cmp_utc
                        events_with_sort.append((
                            cmp_utc,
                            seq,
                            PublicMilestoneItem(
                                title="Đã hoàn tất hồ sơ thuê xe",
                                stage_code="RENTAL_COMPLETED",
                                occurred_at_display=self._format_hcm(cmp_utc) or "",
                                detail="Hồ sơ thuê xe và dịch vụ đã được hoàn tất.",
                            ),
                        ))
                        seq += 1

            # Project ONLY BR-18 safe public milestone for WAREHOUSE storage (no GRN codes, lines, stock, or discrepancy notes)
            if linked_warehouse_lot_id is not None and order_status != ServiceOrderStatus.CANCELLED.value:
                from src.models.warehouse_lot import WarehouseLot

                w_row = (
                    self.db.query(
                        WarehouseLot.status,
                        WarehouseLot.first_inbound_at,
                        WarehouseLot.updated_at,
                        WarehouseLot.completed_at,
                    )
                    .filter(WarehouseLot.id == linked_warehouse_lot_id)
                    .first()
                )
                if w_row is not None:
                    linked_warehouse_status = w_row[0]
                    if w_row[1] is not None and linked_warehouse_status in {"IN_STORAGE", "COMPLETED"}:
                        inb_utc = self._to_utc(w_row[1])
                        if inb_utc > latest_ts:
                            latest_ts = inb_utc
                        events_with_sort.append((
                            inb_utc,
                            seq,
                            PublicMilestoneItem(
                                title="Hàng đã nhập lưu kho",
                                stage_code="WAREHOUSE_IN_STORAGE",
                                occurred_at_display=self._format_hcm(inb_utc) or "",
                                detail="Hồ sơ lô hàng đã bắt đầu nhập lưu kho trung chuyển theo kế hoạch.",
                            ),
                        ))
                        seq += 1
                    if w_row[3] is not None and linked_warehouse_status == "COMPLETED":
                        w_cmp_utc = self._to_utc(w_row[3])
                        if w_cmp_utc > latest_ts:
                            latest_ts = w_cmp_utc
                        events_with_sort.append((
                            w_cmp_utc,
                            seq,
                            PublicMilestoneItem(
                                title="Hoàn tất dịch vụ lưu kho",
                                stage_code="WAREHOUSE_COMPLETED",
                                occurred_at_display=self._format_hcm(w_cmp_utc) or "",
                                detail="Dịch vụ lưu kho đã hoàn tất và kết thúc bàn giao hàng.",
                            ),
                        ))
                        seq += 1

        trip: Optional[Trip] = req.trip
        if trip is not None:
            trip_events = sorted(
                trip.events or [],
                key=lambda ev: (self._to_utc(ev.actual_time), ev.id),
            )
            if trip.status == TripStatus.ASSIGNED.value and not trip_events:
                assigned_ts = self._to_utc(trip.updated_at or trip.created_at)
                if assigned_ts > latest_ts:
                    latest_ts = assigned_ts
                events_with_sort.append((
                    assigned_ts,
                    seq,
                    PublicMilestoneItem(
                        title="Đã phân công phương tiện thực hiện",
                        stage_code="TRIP_ASSIGNED",
                        occurred_at_display=self._format_hcm(assigned_ts) or "",
                        detail="Đơn vị điều phối đã bố trí phương tiện theo kế hoạch.",
                    ),
                ))
                seq += 1

            logged_issue_events = False
            for ev in trip_events:
                ev_utc = self._to_utc(ev.actual_time)
                if ev_utc > latest_ts:
                    latest_ts = ev_utc
                if ev.event_type == TripEventType.ISSUE_LOGGED.value:
                    logged_issue_events = True
                stage_code, title, detail = _TRIP_EVENT_PUBLIC_MAP.get(
                    ev.event_type,
                    (
                        ev.to_status,
                        f"Cập nhật tiến độ ({ev.to_status})",
                        "Hệ thống ghi nhận cập nhật trạng thái vận hành thực tế.",
                    ),
                )
                events_with_sort.append((
                    ev_utc,
                    seq,
                    PublicMilestoneItem(
                        title=title,
                        stage_code=stage_code,
                        occurred_at_display=self._format_hcm(ev_utc) or "",
                        detail=detail,
                    ),
                ))
                seq += 1

            # Ensure OPEN TripIssue records appear even if recorded directly without an ISSUE_LOGGED TripEvent
            if trip.issues and not logged_issue_events:
                for iss in sorted(trip.issues, key=lambda x: self._to_utc(x.occurred_at or x.created_at)):
                    iss_utc = self._to_utc(iss.occurred_at or iss.created_at)
                    if iss_utc > latest_ts:
                        latest_ts = iss_utc
                    if iss.status == IssueStatus.OPEN.value:
                        events_with_sort.append((
                            iss_utc,
                            seq,
                            PublicMilestoneItem(
                                title="Ghi nhận sự cố / chậm tiến độ",
                                stage_code="ISSUE_OPEN",
                                occurred_at_display=self._format_hcm(iss_utc) or "",
                                detail="Đơn vị vận hành đang xử lý sự cố phát sinh trên lộ trình.",
                            ),
                        ))
                        seq += 1
                    elif iss.status == IssueStatus.RESOLVED.value and iss.resolved_at:
                        res_utc = self._to_utc(iss.resolved_at)
                        if res_utc > latest_ts:
                            latest_ts = res_utc
                        events_with_sort.append((
                            res_utc,
                            seq,
                            PublicMilestoneItem(
                                title="Sự cố đã được khắc phục",
                                stage_code="ISSUE_RESOLVED",
                                occurred_at_display=self._format_hcm(res_utc) or "",
                                detail="Sự cố đã được xử lý để tiếp tục hành trình.",
                            ),
                        ))
                        seq += 1

            if trip.status == TripStatus.CANCELLED.value:
                cancel_ts = self._to_utc(trip.updated_at or trip.created_at)
                if cancel_ts > latest_ts:
                    latest_ts = cancel_ts
                events_with_sort.append((
                    cancel_ts,
                    seq,
                    PublicMilestoneItem(
                        title="Đơn dịch vụ đã hủy",
                        stage_code="CANCELLED",
                        occurred_at_display=self._format_hcm(cancel_ts) or "",
                        detail="Hồ sơ vận hành đã dừng thực hiện.",
                    ),
                ))
                seq += 1

        if req.order_code and order_status == ServiceOrderStatus.CANCELLED.value:
            if not (trip is not None and trip.status == TripStatus.CANCELLED.value):
                cancel_ts = self._to_utc(order_cancelled_at or req_updated_utc)
                if cancel_ts > latest_ts:
                    latest_ts = cancel_ts
                events_with_sort.append((
                    cancel_ts,
                    seq,
                    PublicMilestoneItem(
                        title="Đơn dịch vụ đã hủy",
                        stage_code="CANCELLED",
                        occurred_at_display=self._format_hcm(cancel_ts) or "",
                        detail="Đơn dịch vụ đã được hủy trước khi triển khai thực hiện.",
                    ),
                ))
                seq += 1

        if req.status == ServiceRequestStatus.CLOSED_LOST.value:
            events_with_sort.append((
                req_updated_utc,
                seq,
                PublicMilestoneItem(
                    title="Yêu cầu đã đóng",
                    stage_code="CLOSED",
                    occurred_at_display=self._format_hcm(req_updated_utc) or "",
                    detail="Yêu cầu dịch vụ đã kết thúc tiếp nhận.",
                ),
            ))

        # Sort strictly chronologically by actual timestamp
        events_with_sort.sort(key=lambda item: (item[0], item[1]))
        milestones = [item[2] for item in events_with_sort]

        # Derive unified BR-18 public status
        if req.status == ServiceRequestStatus.CLOSED_LOST.value:
            return "CLOSED", "Đã đóng yêu cầu", "secondary", milestones, latest_ts

        if req.order_code and order_status == ServiceOrderStatus.CANCELLED.value:
            return "CANCELLED", "Đã hủy đơn dịch vụ", "secondary", milestones, latest_ts

        if trip is not None:
            if trip.status == TripStatus.CANCELLED.value:
                return "CANCELLED", "Đã hủy đơn dịch vụ", "secondary", milestones, latest_ts
            if trip.status == TripStatus.COMPLETED.value:
                return "COMPLETED", "Hoàn thành dịch vụ", "success", milestones, latest_ts
            if trip.status == TripStatus.DELIVERED.value:
                return "DELIVERED", "Đã giao hàng", "success", milestones, latest_ts
            if trip.has_open_issues or trip.is_delayed:
                return "DELAYED_OR_ISSUE", "Có sự cố / Chậm tiến độ", "warning", milestones, latest_ts
            if trip.status in {
                TripStatus.ASSIGNED.value,
                TripStatus.PICKED_UP.value,
                TripStatus.IN_TRANSIT.value,
            }:
                return "IN_PROGRESS", "Đang triển khai thực hiện", "primary", milestones, latest_ts

        if req.order_code:
            if linked_rental_status == "COMPLETED":
                return "COMPLETED", "Hoàn thành dịch vụ thuê xe", "success", milestones, latest_ts
            if linked_rental_status == "RETURNED":
                return "IN_PROGRESS", "Đã trả xe thuê (đang xử lý hoàn tất)", "primary", milestones, latest_ts
            if linked_rental_status == "HANDED_OVER":
                return "IN_PROGRESS", "Đã bàn giao xe (đang thực hiện thuê xe)", "primary", milestones, latest_ts
            if linked_warehouse_status == "COMPLETED":
                return "COMPLETED", "Hoàn thành dịch vụ lưu kho", "success", milestones, latest_ts
            if linked_warehouse_status == "IN_STORAGE":
                return "IN_PROGRESS", "Hàng đang lưu kho trung chuyển", "primary", milestones, latest_ts
            return "IN_PROGRESS", "Đã phát sinh đơn dịch vụ (đang điều phối)", "primary", milestones, latest_ts

        return "RECEIVED", _REQUEST_STATUS_LABELS.get(req.status, req.status), "primary", milestones, latest_ts

    def lookup_progress(
        self,
        lookup_code: str,
        lookup_token: str,
        client_ip: str = "unknown",
    ) -> Tuple[PublicProgressView, str]:
        """
        Verify NFR-03 IP failure threshold, check lookup_code + lookup_token via SHA-256 hash,
        and project strict BR-18 public view. Never logs tokens or hashes.
        Returns (PublicProgressView, matched_by).
        """
        self.ensure_ip_not_blocked(client_ip)

        try:
            validated = PublicLookupRequest(
                lookup_code=lookup_code,
                lookup_token=lookup_token,
            )
        except Exception as exc:
            # Empty/XSS inputs must fail validation without counting toward the oracle brute-force table?
            # Wait: schema ValueError comes from Pydantic validation (empty or dangerous markup NFR-12).
            raise PublicLookupValidationError(
                field_errors={"lookup_code": str(exc)},
                message="Vui lòng nhập đầy đủ mã hồ sơ và token tra cứu hợp lệ.",
            ) from exc

        match = self.request_repo.get_by_request_or_order_code(validated.lookup_code)
        now_utc = datetime.now(timezone.utc)

        if match is None:
            # Constant-time dummy comparison to avoid existence timing differences
            self.token_service.verify_token(validated.lookup_token, _DUMMY_HASH)
            self.attempt_repo.record_failure(client_ip)
            logger.warning("Public lookup denied (unmatched code/token) from IP=%s", client_ip)
            raise PublicLookupFailedError(GENERIC_LOOKUP_FAILURE_MESSAGE)

        req, matched_by = match
        active_token = self.token_repo.get_active_by_request_id(req.id)

        if active_token is None or active_token.status != LookupTokenStatus.ACTIVE.value:
            self.token_service.verify_token(validated.lookup_token, _DUMMY_HASH)
            self.attempt_repo.record_failure(client_ip)
            logger.warning("Public lookup denied (unmatched code/token) from IP=%s", client_ip)
            raise PublicLookupFailedError(GENERIC_LOOKUP_FAILURE_MESSAGE)

        if active_token.expires_at is not None and now_utc >= self._to_utc(active_token.expires_at):
            self.token_service.verify_token(validated.lookup_token, _DUMMY_HASH)
            self.attempt_repo.record_failure(client_ip)
            logger.warning("Public lookup denied (unmatched code/token) from IP=%s", client_ip)
            raise PublicLookupFailedError(GENERIC_LOOKUP_FAILURE_MESSAGE)

        if not self.token_service.verify_token(validated.lookup_token, active_token.token_hash):
            self.attempt_repo.record_failure(client_ip)
            logger.warning("Public lookup denied (unmatched code/token) from IP=%s", client_ip)
            raise PublicLookupFailedError(GENERIC_LOOKUP_FAILURE_MESSAGE)

        public_status, public_status_label, public_status_badge, milestones, latest_ts = (
            self._build_milestones_and_status(req)
        )

        logger.info(
            "Public lookup succeeded via %s for request_code=%s",
            matched_by,
            req.request_code,
        )

        view = PublicProgressView(
            request_code=req.request_code,
            order_code=req.order_code,
            service_type=req.service_type,
            service_type_label=_SERVICE_LABELS.get(req.service_type, req.service_type),
            request_status=req.status,
            request_status_label=_REQUEST_STATUS_LABELS.get(req.status, req.status),
            public_status=public_status,
            public_status_label=public_status_label,
            public_status_badge=public_status_badge,
            has_order=bool(req.order_code),
            submitted_at_display=self._format_hcm(req.created_at) or "",
            last_updated_at_display=self._format_hcm(latest_ts) or "",
            milestones=milestones,
            support_info=self._build_support_info(),
        )
        return view, matched_by
