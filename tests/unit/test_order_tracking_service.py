from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError
from src.core.security import PermissionDeniedError
from src.core.seed import seed_demo_customers, seed_public_contents
from src.models.driver import Driver, DriverStatus
from src.models.rental_record import RentalRecord, RentalStatus
from src.models.service_order import ServiceOrder, ServiceOrderAuditAction, ServiceOrderStatus
from src.models.trip import Trip, TripStatus
from src.models.trip_event import TripEvent, TripEventType
from src.models.trip_issue import IssueStatus, TripIssue
from src.models.truck import Truck, TruckStatus
from src.schemas.quote import QuoteLineInput
from src.schemas.service_order import ServiceOrderContactNoteUpdateRequest
from src.services.customer_service import ConcurrencyConflictError, CustomerService
from src.services.quote_service import QuoteService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_order_service import ServiceOrderService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _create_confirmed_freight_order(
    db: Session,
    *,
    sal_user_id: int,
    due_offset_days: int = 10,
):
    seed_public_contents(db)
    seed_demo_customers(db)
    cust_list, _ = CustomerService(db).list_customers(status="ACTIVE", search="CUS-DEMO-001")
    cust = cust_list[0]
    intake = ServiceRequestIntakeService(db)
    req = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": cust.name,
            "contact_name": "Chị Hằng",
            "phone": "0912345678",
            "customer_id": cust.id,
            "pickup_location": "Kho Sóng Thần",
            "dropoff_location": "Cảng Hải Phòng",
            "cargo_description": "Thiết bị lạnh",
            "estimated_weight_kg": 2500,
            "expected_pickup_time": _future_iso(24),
        },
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    clar = intake.transition_status(
        req.request_code,
        target_status="CLARIFYING",
        reason=None,
        version=req.version,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    qsvc = QuoteService(db)
    today_hcm = datetime.now(HCM_TZ).date()
    draft = qsvc.create_draft_quote(
        request_code=clar.request_code,
        scope_summary="Vận tải Bắc Nam theo dõi SAL-07",
        expected_schedule_summary="02/12/2026 - 05/12/2026",
        valid_until=today_hcm + timedelta(days=5),
        conditions="Thanh toán chuyển khoản",
        internal_notes="Internal quote note",
        lines=[QuoteLineInput(description="Cước chính", unit="Chuyến", quantity=Decimal("1"), unit_price_vnd=12000000)],
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    issued = qsvc.issue_quote(draft.quote_code, version=draft.version, actor_user_id=sal_user_id, actor_username="sal_test")
    order_svc = ServiceOrderService(db)
    due = today_hcm + timedelta(days=due_offset_days)
    return order_svc.confirm_quote_and_create_order(
        issued.quote_code,
        payment_due_date=due,
        quote_version=issued.version,
        contact_channel="EMAIL",
        feedback_content="Khách đồng ý triển khai",
        shipper_name="Kho Sóng Thần",
        shipper_phone="0901112223",
        consignee_name="Cảng Hải Phòng",
        consignee_phone="0904445556",
        actor_user_id=sal_user_id,
        actor_username="sal_test",
        actor_role="SAL",
    )


def test_live_order_tracking_sync_assignment_milestones_br13_and_overdue_filter(
    db_session: Session, seed_test_users
):
    sal_id = seed_test_users["sal"].id
    dsp_id = seed_test_users["dsp"].id
    order_detail = _create_confirmed_freight_order(db_session, sal_user_id=sal_id, due_offset_days=5)
    order_svc = ServiceOrderService(db_session)

    # Simulate DSP dispatching truck/driver + pickup event + OPEN issue on linked Trip
    truck = Truck(
        plate_number="51C-888.99",
        normalized_plate="51C88899",
        truck_type="Xe tải thùng kín 5T",
        capacity_kg=5000,
        status=TruckStatus.ACTIVE.value,
    )
    driver = Driver(
        driver_code="DRV-701",
        full_name="Nguyễn Văn Tài",
        phone_number="0908887776",
        status=DriverStatus.ACTIVE.value,
    )
    db_session.add_all([truck, driver])
    db_session.flush()

    order_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == order_detail.order_code).one()
    trip = db_session.query(Trip).filter(Trip.id == order_row.linked_trip_id).one()
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    trip.assigned_truck_id = truck.id
    trip.assigned_driver_id = driver.id
    trip.status = TripStatus.IN_TRANSIT.value
    trip.estimated_start_time = now_utc - timedelta(hours=4)
    trip.estimated_end_time = now_utc - timedelta(hours=1)
    db_session.add(
        TripEvent(
            trip_id=trip.id,
            event_type=TripEventType.PICKUP_CONFIRMED.value,
            from_status=TripStatus.ASSIGNED.value,
            to_status=TripStatus.PICKED_UP.value,
            actual_time=now_utc - timedelta(hours=3),
            recorded_by_user_id=dsp_id,
            notes="Đã nhận đủ hàng",
        )
    )
    db_session.add(
        TripIssue(
            trip_id=trip.id,
            issue_type="TRAFFIC_JAM",
            description="Kẹt xe cao tốc",
            status=IssueStatus.OPEN.value,
            occurred_at=now_utc - timedelta(minutes=30),
            reported_by_user_id=dsp_id,
        )
    )
    # Also simulate overdue payment_due_date in the past to test SRS 4.3 flag
    order_row.payment_due_date = datetime.now(HCM_TZ).date() - timedelta(days=2)
    db_session.commit()
    db_session.expire_all()

    tracked = order_svc.get_order_detail(order_detail.order_code, actor_role="MGR")
    assert tracked.status == ServiceOrderStatus.IN_PROGRESS.value
    assert tracked.operational_status == TripStatus.IN_TRANSIT.value
    assert tracked.assignment.assigned_vehicle_plate == "51C-888.99"
    assert tracked.assignment.assigned_driver_name == "Nguyễn Văn Tài"
    assert tracked.assignment.has_open_issues is True
    assert tracked.assignment.open_issues_count == 1
    assert any(m.stage_code == TripEventType.PICKUP_CONFIRMED.value for m in tracked.milestones)
    assert any(m.is_issue_or_delay for m in tracked.milestones)

    # BR-13 & SRS 4.3 financial visibility
    assert tracked.financial.locked_amount_vnd == 12000000
    assert tracked.financial.approved_surcharges_vnd == 0
    assert tracked.financial.total_receivable_vnd == 12000000
    assert tracked.financial.collected_amount_vnd == 0
    assert tracked.financial.remaining_amount_vnd == 12000000
    assert tracked.financial.payment_status == "UNPAID"
    assert tracked.financial.is_payment_overdue is True
    assert tracked.can_update_contact_notes is False  # Read-only for MGR

    overdue_items, overdue_total = order_svc.list_orders(payment_status="OVERDUE", actor_role="SAL")
    assert overdue_total == 1
    assert overdue_items[0].order_code == order_detail.order_code

    # Cancelled order -> BR-13 effective receivable = 0, payment_status = NOT_APPLICABLE
    order_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == order_detail.order_code).one()
    order_row.status = ServiceOrderStatus.CANCELLED.value
    db_session.commit()
    db_session.expire_all()

    cancelled = order_svc.get_order_detail(order_detail.order_code, actor_role="SAL")
    assert cancelled.financial.total_receivable_vnd == 0
    assert cancelled.financial.remaining_amount_vnd == 0
    assert cancelled.financial.payment_status == "NOT_APPLICABLE"
    assert cancelled.financial.is_payment_overdue is False


def test_update_contact_notes_audit_concurrency_and_forbidden_fields_guard(
    db_session: Session, seed_test_users
):
    sal_id = seed_test_users["sal"].id
    detail = _create_confirmed_freight_order(db_session, sal_user_id=sal_id)
    order_svc = ServiceOrderService(db_session)

    # US2: Update contact note with XSS sanitization (NFR-12) & TPL-SAL-002 log
    updated = order_svc.update_contact_notes(
        detail.order_code,
        contact_notes="  Đã gọi xác nhận <script>alert(1)</script> lịch bốc hàng 08:00  ",
        contact_channel="PHONE",
        entry_type="CHANGE_COORDINATION",
        actual_contact_at=None,
        reason="Khách xin dời giờ bốc hàng sang 09:00",
        impact_summary="Chuyển DSP xem xét điều chỉnh lịch trước vận hành",
        version=detail.version,
        actor_user_id=sal_id,
        actor_username="sal_test",
        actor_role="SAL",
    )
    assert "<script>" not in (updated.contact_notes or "")
    assert "Đã gọi xác nhận  lịch bốc hàng 08:00" == updated.contact_notes
    assert updated.version == detail.version + 1
    assert updated.contact_updated_by_username == "sal_test"
    assert len(updated.contact_history) == 1
    assert updated.contact_history[0].entry_type == "CHANGE_COORDINATION"
    assert any(a.action == ServiceOrderAuditAction.CONTACT_NOTE_UPDATED.value for a in updated.audit_logs)

    # US2: Concurrency check — saving with stale version raises ConcurrencyConflictError (409)
    with pytest.raises(ConcurrencyConflictError, match="thay đổi"):
        order_svc.update_contact_notes(
            detail.order_code,
            contact_notes="Ghi đè phiên bản cũ",
            contact_channel="EMAIL",
            version=detail.version,
            actor_user_id=sal_id,
            actor_username="sal_test",
            actor_role="SAL",
        )

    # Future actual_contact_at rejected per SRS Section 5
    future_str = (datetime.now(HCM_TZ) + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M")
    with pytest.raises(BusinessRuleViolationError, match="tương lai"):
        order_svc.update_contact_notes(
            detail.order_code,
            contact_notes="Thời gian tương lai",
            contact_channel="PHONE",
            actual_contact_at=future_str,
            version=updated.version,
            actor_user_id=sal_id,
            actor_username="sal_test",
            actor_role="SAL",
        )

    # US3: Non-SAL roles blocked from updating contact notes (NFR-01)
    for role in ("MGR", "DSP", "ADM"):
        with pytest.raises(PermissionDeniedError):
            order_svc.update_contact_notes(
                detail.order_code,
                contact_notes="Thử sửa trái quyền",
                contact_channel="PHONE",
                version=updated.version,
                actor_user_id=sal_id,
                actor_username="other",
                actor_role=role,
            )

    # US3: Forbidden fields guard blocks status/operational_status/price/collection mutations
    with pytest.raises(BusinessRuleViolationError):
        ServiceOrderService.assert_no_forbidden_update_fields({"contact_notes": "ok", "locked_amount_vnd": 100})
    with pytest.raises(BusinessRuleViolationError):
        ServiceOrderService.assert_no_forbidden_update_fields({"status": "COMPLETED"})
    with pytest.raises(Exception):
        ServiceOrderContactNoteUpdateRequest(contact_notes="ok", version=1, locked_amount_vnd=999)
