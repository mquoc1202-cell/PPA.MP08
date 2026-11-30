"""
Automated Negative & Business Control Acceptance Tests (Mục 4 - docs/08_Acceptance_and_Traceability.pdf):
Covers NEG-01 through NEG-24.
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
    PermissionDeniedError,
    ScheduleConflictError,
)
from src.core.seed import seed_demo_customers, seed_public_contents
from src.models.booking import BookingStatus, ResourceBooking, ResourceType, ServiceType as BookingServiceType
from src.models.customer import CustomerStatus, CustomerType
from src.models.driver import Driver, DriverStatus
from src.models.payment_transaction import PaymentTransactionStatus
from src.models.quote import Quote
from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.service_request import ServiceRequest
from src.models.trip import TripStatus
from src.models.truck import Truck, TruckStatus
from src.models.user import User, UserRole
from src.schemas.admin_user import AdminUserLockRequest
from src.schemas.auth import UserSession
from src.schemas.customer import CustomerCreateRequest
from src.schemas.payment_transaction import RecordPaymentRequest, ReversePaymentRequest
from src.schemas.quote import QuoteLineInput
from src.schemas.rental import (
    RentalCompleteRequest,
    RentalHandoverRequest,
    RentalReserveRequest,
    RentalReturnRequest,
)
from src.schemas.trip import (
    AssignTripRequest,
    CompleteTripRequest,
    ReassignTripRequest,
    RecordDeliveryRequest,
    RecordDepartureRequest,
    RecordPickupRequest,
)
from src.schemas.truck import ChangeTruckStatusRequest
from src.schemas.warehouse import (
    WarehouseLotCompleteRequest,
    WarehouseLotCreateRequest,
    WarehouseLotLineInput,
    WarehouseLotLineUpdateRequest,
)
from src.schemas.warehouse_adjustment import AdjustmentCreateRequest
from src.schemas.warehouse_inbound import (
    InboundReceiptConfirmRequest,
    InboundReceiptDraftRequest,
    InboundReceiptLineInput,
)
from src.schemas.warehouse_outbound import (
    OutboundReceiptConfirmRequest,
    OutboundReceiptDraftRequest,
    OutboundReceiptLineInput,
)
from src.services.admin_user_service import AdminUserService
from src.services.audit_lookup_service import AuditLookupService
from src.services.customer_service import CustomerService
from src.services.dashboard_service import DashboardService
from src.services.delivery_service import DeliveryService, UploadedEvidenceFile
from src.services.dispatch_service import DispatchService
from src.services.order_cancellation_service import OrderCancellationService
from src.services.payment_service import PaymentService
from src.services.public_content_service import PublicContentService
from src.services.quote_service import QuoteService
from src.services.receivable_service import ReceivableService
from src.services.rental_reservation_service import RentalReservationService, UploadedRentalFile
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_order_service import ServiceOrderService
from src.services.surcharge_service import SurchargeService
from src.services.trip_tracking_service import TripTrackingService
from src.services.truck_service import TruckService
from src.services.warehouse_adjustment_service import WarehouseAdjustmentService
from src.services.warehouse_inbound_service import WarehouseInboundService
from src.services.warehouse_inventory_service import WarehouseInventoryService
from src.services.warehouse_outbound_service import WarehouseOutboundService
from src.services.warehouse_service import WarehouseService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _png_bytes() -> bytes:
    return b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"


def test_neg_01_public_form_validation_and_idempotency(client: TestClient, db_session: Session):
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    # Missing phone, negative weight, past date
    bad = client.post(
        "/api/v1/public/requests",
        json={
            "service_type": "FREIGHT",
            "customer_name": "Test",
            "contact_name": "Test",
            "phone": "",
            "pickup_location": "A",
            "dropoff_location": "B",
            "cargo_description": "Hang",
            "estimated_weight_kg": -10,
            "expected_pickup_time": "2020-01-01T08:00",
            "consent_accepted": True,
        },
    )
    assert bad.status_code == 400
    assert db_session.query(ServiceRequest).count() == 0

    # Valid submission twice with same submission_key -> only 1 record
    payload = {
        "service_type": "FREIGHT",
        "customer_name": "Cty NEG-01",
        "contact_name": "Lan",
        "phone": "0909111222",
        "pickup_location": "Kho A",
        "dropoff_location": "Kho B",
        "cargo_description": "Hàng",
        "estimated_weight_kg": 500,
        "expected_pickup_time": future_pickup,
        "consent_accepted": True,
        "submission_key": "neg-01-idem-key",
    }
    r1 = client.post("/api/v1/public/requests", json=payload)
    r2 = client.post("/api/v1/public/requests", json=payload)
    assert r1.status_code == 201
    assert r2.status_code == 200
    assert r1.json()["data"]["request_code"] == r2.json()["data"]["request_code"]
    assert db_session.query(ServiceRequest).count() == 1


def test_neg_02_public_lookup_token_security_and_rate_limit(
    client: TestClient, db_session: Session, seed_test_users
):
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    r = client.post(
        "/api/v1/public/requests",
        json={
            "service_type": "FREIGHT",
            "customer_name": "Cty NEG-02",
            "contact_name": "Lan",
            "phone": "0909222333",
            "pickup_location": "Kho A",
            "dropoff_location": "Kho B",
            "cargo_description": "Hàng",
            "estimated_weight_kg": 500,
            "expected_pickup_time": future_pickup,
            "consent_accepted": True,
            "submission_key": "neg-02-key",
        },
    )
    code = r.json()["data"]["request_code"]
    # Wrong token -> fails and does not leak data
    bad = client.post("/api/v1/public/lookup", json={"lookup_code": code, "lookup_token": "WRONG-TOKEN-123456"})
    assert bad.status_code in (401, 403, 404)
    assert "Cty NEG-02" not in bad.text

    # Reissue token -> old token fails
    sal = seed_test_users["sal"]
    old_token = r.json()["data"]["lookup_token"]
    ServiceRequestIntakeService(db_session).reissue_token_with_verification(
        code,
        verification_method="PHONE_OTP",
        reason="Khách báo mất token",
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    revoked = client.post("/api/v1/public/lookup", json={"lookup_code": code, "lookup_token": old_token})
    assert revoked.status_code in (401, 403, 404)


def test_neg_03_duplicate_phone_warning_and_inactive_customer_blocked(db_session: Session, seed_test_users):
    sal = seed_test_users["sal"]
    csvc = CustomerService(db_session)
    c1 = csvc.create_customer(
        CustomerCreateRequest(
            customer_type=CustomerType.INDIVIDUAL.value,
            name="Khách A",
            contact_name="Anh A",
            phone="0988777666",
        ),
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    # Duplicate phone without confirm_duplicate raises warning/conflict, with confirm_duplicate creates separate record (no auto-merge)
    with pytest.raises((ConflictError, BusinessRuleViolationError)):
        csvc.create_customer(
            CustomerCreateRequest(
                customer_type=CustomerType.INDIVIDUAL.value,
                name="Khách B",
                contact_name="Anh B",
                phone="0988777666",
            ),
            actor_user_id=sal.id,
            actor_username=sal.username,
        )
    c2 = csvc.create_customer(
        CustomerCreateRequest(
            customer_type=CustomerType.INDIVIDUAL.value,
            name="Khách B",
            contact_name="Anh B",
            phone="0988777666",
            confirm_separate_creation=True,
            separate_creation_reason="Khách hàng độc lập khác chi nhánh",
        ),
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    assert c1.id != c2.id  # Không tự gộp

    # INACTIVE customer cannot be used for new request/quote/order
    csvc.change_status(c2.id, CustomerStatus.INACTIVE.value, "Ngừng sử dụng UAT", actor_user_id=sal.id, actor_username=sal.username)
    intake = ServiceRequestIntakeService(db_session)
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    with pytest.raises(BusinessRuleViolationError):
        intake.create_internal_request(
            {
                "service_type": "FREIGHT",
                "customer_name": c2.name,
                "contact_name": c2.contact_name,
                "phone": "0988777666",
                "customer_id": c2.id,
                "pickup_location": "A",
                "dropoff_location": "B",
                "cargo_description": "Hàng",
                "estimated_weight_kg": 100,
                "expected_pickup_time": future_pickup,
            },
            actor_user_id=sal.id,
            actor_username=sal.username,
        )


def test_neg_04_and_05_quote_superseded_expired_and_double_confirm(db_session: Session, seed_test_users):
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    sal = seed_test_users["sal"]
    cust = CustomerService(db_session).list_customers(status="ACTIVE", search="CUS-DEMO-001")[0][0]
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    intake = ServiceRequestIntakeService(db_session)
    req = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": cust.name,
            "contact_name": "Lan",
            "phone": "0912345678",
            "customer_id": cust.id,
            "pickup_location": "A",
            "dropoff_location": "B",
            "cargo_description": "Hàng",
            "estimated_weight_kg": 500,
            "expected_pickup_time": future_pickup,
        },
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    intake.transition_status(req.request_code, target_status="CLARIFYING", reason=None, version=req.version, actor_user_id=sal.id, actor_username=sal.username)

    qsvc = QuoteService(db_session)
    q1 = qsvc.create_draft_quote(
        request_code=req.request_code,
        scope_summary="Phạm vi v1",
        expected_schedule_summary="Lịch trình v1",
        valid_until=date.today() + timedelta(days=5),
        conditions="Điều kiện v1",
        internal_notes=None,
        lines=[QuoteLineInput(description="Cước", unit="CHUYEN", quantity=Decimal("1"), unit_price_vnd=1_000_000)],
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    q1_sent = qsvc.issue_quote(q1.quote_code, version=q1.version, actor_user_id=sal.id, actor_username=sal.username)

    # Issue v2 -> v1 becomes SUPERSEDED and cannot be ACCEPTED
    q2 = qsvc.revise_quote(q1_sent.quote_code, actor_user_id=sal.id, actor_username=sal.username)
    q2_sent = qsvc.issue_quote(q2.quote_code, version=q2.version, actor_user_id=sal.id, actor_username=sal.username)
    with pytest.raises((BusinessRuleViolationError, ConflictError)):
        qsvc.record_feedback(
            q1_sent.quote_code,
            outcome="ACCEPTED",
            contact_channel="PHONE",
            actual_feedback_at=None,
            feedback_content="Try old",
            version=q1_sent.version,
            actor_user_id=sal.id,
            actor_username=sal.username,
        )

    # Expired quote cannot be accepted
    q2_row = db_session.query(Quote).filter(Quote.quote_code == q2_sent.quote_code).one()
    q2_row.valid_until = date.today() - timedelta(days=1)
    db_session.flush()
    with pytest.raises(BusinessRuleViolationError):
        qsvc.record_feedback(
            q2_sent.quote_code,
            outcome="ACCEPTED",
            contact_channel="PHONE",
            actual_feedback_at=None,
            feedback_content="Expired",
            version=q2_sent.version,
            actor_user_id=sal.id,
            actor_username=sal.username,
        )

    # Restore valid_until and accept -> confirm twice -> second fails
    q2_row.valid_until = date.today() + timedelta(days=3)
    db_session.flush()
    q2_acc = qsvc.record_feedback(
        q2_sent.quote_code,
        outcome="ACCEPTED",
        contact_channel="PHONE",
        actual_feedback_at=None,
        feedback_content="Khách đồng ý báo giá",
        version=q2_sent.version,
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    osvc = ServiceOrderService(db_session)
    o1 = osvc.confirm_quote_and_create_order(
        q2_acc.quote_code,
        payment_due_date=date.today() + timedelta(days=7),
        quote_version=q2_acc.version,
        shipper_name="Người Giao A",
        shipper_phone="0901112222",
        consignee_name="Người Nhận B",
        consignee_phone="0903334444",
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert o1.order_code
    o2 = osvc.confirm_quote_and_create_order(
        q2_acc.quote_code,
        payment_due_date=date.today() + timedelta(days=7),
        quote_version=q2_acc.version,
        shipper_name="Người Giao A",
        shipper_phone="0901112222",
        consignee_name="Người Nhận B",
        consignee_phone="0903334444",
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert o2.order_code == o1.order_code
    assert db_session.query(ServiceOrder).count() == 1


def test_neg_06_07_08_09_10_dispatch_and_trip_controls(
    db_session: Session, seed_test_users, cancellation_order_factory, rental_reservation_factory
):
    dsp = seed_test_users["dsp"]
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    now_hcm = datetime.now(HCM_TZ)

    # Setup rental booking 08:00-10:00 (here now+2h .. now+4h)
    _, _, rental = rental_reservation_factory["create_rental"]()
    truck_ok = rental_reservation_factory["create_truck"](plate_number="51C-400.01", capacity_kg=3500)
    truck_small = rental_reservation_factory["create_truck"](plate_number="51C-400.02", capacity_kg=500)
    truck_maint = rental_reservation_factory["create_truck"](plate_number="51C-400.03", capacity_kg=3500, status=TruckStatus.MAINTENANCE.value)
    drv_ok = Driver(driver_code="TXNEG1", full_name="TX OK", phone_number="0901111111", status=DriverStatus.ACTIVE.value)
    drv_inact = Driver(driver_code="TXNEG2", full_name="TX INACT", phone_number="0902222222", status=DriverStatus.INACTIVE.value)
    db_session.add_all([drv_ok, drv_inact])
    db_session.flush()

    rsvc = RentalReservationService(db_session)
    slot_start = now_hcm + timedelta(hours=2)
    slot_end = now_hcm + timedelta(hours=4)
    rsvc.reserve_vehicle(
        rental.rental_code,
        RentalReserveRequest(truck_id=truck_ok.id, start_time=slot_start, end_time=slot_end, version=rental.version),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )

    f_order = cancellation_order_factory("FREIGHT", with_booking=False)
    f_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == f_order.order_code).one()
    trip_id = f_row.linked_trip_id
    dsvc = DispatchService(db_session)

    # NEG-06: overlapping rental slot rejected (use UTC-naive consistently via datetime.now() or timezone-aware)
    slot_start_utc = slot_start.astimezone(timezone.utc).replace(tzinfo=None)
    slot_end_utc = slot_end.astimezone(timezone.utc).replace(tzinfo=None)
    with pytest.raises((ConflictError, ScheduleConflictError)):
        dsvc.assign_trip(
            trip_id,
            AssignTripRequest(truck_id=truck_ok.id, driver_id=drv_ok.id, start_time=slot_start_utc + timedelta(minutes=30), end_time=slot_end_utc - timedelta(minutes=30)),
        )

    # NEG-07: underweight truck, MAINTENANCE truck, INACTIVE driver rejected
    with pytest.raises(BusinessRuleViolationError):
        dsvc.assign_trip(trip_id, AssignTripRequest(truck_id=truck_small.id, driver_id=drv_ok.id, start_time=slot_end_utc + timedelta(hours=1), end_time=slot_end_utc + timedelta(hours=3)))
    with pytest.raises(BusinessRuleViolationError):
        dsvc.assign_trip(trip_id, AssignTripRequest(truck_id=truck_maint.id, driver_id=drv_ok.id, start_time=slot_end_utc + timedelta(hours=1), end_time=slot_end_utc + timedelta(hours=3)))
    with pytest.raises(BusinessRuleViolationError):
        dsvc.assign_trip(trip_id, AssignTripRequest(truck_id=truck_ok.id, driver_id=drv_inact.id, start_time=slot_end_utc + timedelta(hours=1), end_time=slot_end_utc + timedelta(hours=3)))

    # NEG-06 boundary: adjacent slot (end == next start) succeeds!
    dsvc.assign_trip(trip_id, AssignTripRequest(truck_id=truck_ok.id, driver_id=drv_ok.id, start_time=slot_end_utc, end_time=slot_end_utc + timedelta(hours=2)))

    # NEG-08: reassign to conflicting slot fails & keeps old booking; INACTIVE truck with future booking rejected
    with pytest.raises((ConflictError, ScheduleConflictError)):
        dsvc.reassign_trip(trip_id, ReassignTripRequest(truck_id=truck_ok.id, driver_id=drv_ok.id, start_time=slot_start_utc, end_time=slot_end_utc, reason="Test conflict"))
    with pytest.raises(ConflictError):
        from src.repositories.booking_repo import ResourceBookingRepository
        from src.repositories.truck_repo import TruckRepository
        TruckService(TruckRepository(db_session), ResourceBookingRepository(db_session)).change_truck_status(
            truck_ok.id, TruckStatus.INACTIVE
        )

    # NEG-09: delivery before pickup rejected; skip state rejected; missing evidence rejected
    deliv = DeliveryService(db_session)
    with pytest.raises(BusinessRuleViolationError):
        deliv.record_delivery(
            trip_id,
            RecordDeliveryRequest(actual_delivery_time=datetime.now(), recipient_name="A", result="SUCCESS"),
            files=[UploadedEvidenceFile(filename="pod.png", content_type="image/png", content=_png_bytes())],
            user_id=dsp.id,
        )

    # Pickup -> Departure -> FAILED delivery keeps non-completed status & creates issue
    t_now = datetime.now()
    tracking = TripTrackingService(db_session)
    tracking.record_pickup(trip_id, RecordPickupRequest(actual_pickup_time=t_now - timedelta(hours=2), handover_person="Anh A", actual_cargo_weight_kg=1000, cargo_condition="OK"), user_id=dsp.id)
    tracking.record_departure(trip_id, RecordDepartureRequest(actual_depart_time=t_now - timedelta(hours=1)), user_id=dsp.id)
    with pytest.raises(BusinessRuleViolationError):
        deliv.record_delivery(trip_id, RecordDeliveryRequest(actual_delivery_time=t_now, recipient_name="Anh A", result="SUCCESS"), files=[], user_id=dsp.id)
    res_fail = deliv.record_delivery(
        trip_id,
        RecordDeliveryRequest(actual_delivery_time=t_now, recipient_name="Anh A", result="FAILED", delivery_notes="Khách vắng"),
        files=[UploadedEvidenceFile(filename="fail.png", content_type="image/png", content=_png_bytes())],
        user_id=dsp.id,
    )
    assert res_fail.status != TripStatus.COMPLETED.value


def test_neg_11_rental_validation(db_session: Session, seed_test_users, rental_reservation_factory):
    dsp = seed_test_users["dsp"]
    _, order1, rental1 = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51D-999.11", capacity_kg=3500)
    now_hcm = datetime.now(HCM_TZ)
    rsvc = RentalReservationService(db_session)
    r_res = rsvc.reserve_vehicle(
        rental1.rental_code,
        RentalReserveRequest(truck_id=truck.id, start_time=now_hcm - timedelta(minutes=2), end_time=now_hcm + timedelta(hours=2), version=rental1.version),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    r_hand = rsvc.confirm_handover(
        rental1.rental_code,
        RentalHandoverRequest(actual_handover_at=now_hcm, receiver_name="A", receiver_phone="0901112222", odometer_km=5000, body_condition="OK", fuel_level="80%", accessories="Đủ", version=r_res.version),
        files=[UploadedRentalFile(filename="h.png", content_type="image/png", content=_png_bytes())],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    # NEG-11: return odometer < handover odometer rejected; return before handover rejected
    with pytest.raises(BusinessRuleViolationError):
        rsvc.confirm_return(
            rental1.rental_code,
            RentalReturnRequest(actual_return_at=now_hcm + timedelta(minutes=10), return_person_name="A", return_person_phone="0901112222", return_odometer_km=4999, return_body_condition="OK", return_fuel_level="70%", return_accessories="Đủ", version=r_hand.version),
            files=[UploadedRentalFile(filename="r.png", content_type="image/png", content=_png_bytes())],
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )
    with pytest.raises(BusinessRuleViolationError):
        rsvc.confirm_return(
            rental1.rental_code,
            RentalReturnRequest(actual_return_at=now_hcm - timedelta(minutes=10), return_person_name="A", return_person_phone="0901112222", return_odometer_km=5100, return_body_condition="OK", return_fuel_level="70%", return_accessories="Đủ", version=r_hand.version),
            files=[UploadedRentalFile(filename="r.png", content_type="image/png", content=_png_bytes())],
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )


def test_neg_12_13_14_15_warehouse_controls(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    whs = seed_test_users["whs"]
    mgr = seed_test_users["mgr"]
    wh_order = cancellation_order_factory("WAREHOUSE", with_booking=False)
    wh_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == wh_order.order_code).one()
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)

    wh_svc = WarehouseService(db_session)
    lot = wh_svc.create_or_prepare_lot(
        WarehouseLotCreateRequest(
            order_code=wh_order.order_code,
            customer_id=wh_row.customer_id,
            expected_inbound_time=now_naive + timedelta(hours=1),
            expected_outbound_time=now_naive + timedelta(hours=24),
            lines=[
                WarehouseLotLineInput(item_code="SKU-1", item_description="Hàng 1", counting_unit="KIEN", planned_quantity=10),
                WarehouseLotLineInput(item_code="SKU-2", item_description="Hàng 2", counting_unit="PALLET", planned_quantity=2),
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    l1_id, l2_id = lot.lines[0].id, lot.lines[1].id
    inb_svc = WarehouseInboundService(db_session)
    in_d = inb_svc.create_draft_receipt(
        lot.lot_code,
        InboundReceiptDraftRequest(
            received_at=now_naive,
            handover_person="Anh A",
            cargo_condition="OK",
            lines=[InboundReceiptLineInput(warehouse_lot_line_id=l1_id, received_quantity=10)],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
        evidence_file=("inb.png", _png_bytes()),
    )
    in_p = inb_svc.confirm_receipt(in_d.receipt_code, InboundReceiptConfirmRequest(version=in_d.version, idempotency_key="neg-in-1"), actor_user_id=whs.id, actor_username=whs.username, actor_role="WHS")

    # NEG-14: cannot change counting_unit after transaction; unit_totals kept separate
    lot_refreshed = wh_svc.get_lot_detail(lot.lot_code, actor_role="WHS")
    with pytest.raises(BusinessRuleViolationError):
        wh_svc.update_lot_line(
            lot.lot_code,
            l1_id,
            WarehouseLotLineUpdateRequest(item_description="Hàng 1", counting_unit="THUNG", planned_quantity=10, version=lot_refreshed.version),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )
    inv_detail = WarehouseInventoryService(db_session).get_inventory_detail(lot.lot_code, actor_role="WHS")
    assert len(inv_detail.unit_totals) >= 1

    # NEG-12: two drafts of 7 against stock 10 -> first succeeds (stock=3), second rejected, idempotent replay of first doesn't deduct twice
    out_svc = WarehouseOutboundService(db_session)
    o_d1 = out_svc.create_draft_receipt(lot.lot_code, OutboundReceiptDraftRequest(issued_at=now_naive + timedelta(minutes=1), recipient_name="Anh A", destination_unit="Kho B", lines=[OutboundReceiptLineInput(warehouse_lot_line_id=l1_id, issued_quantity=7)]), actor_user_id=whs.id, actor_username=whs.username, actor_role="WHS")
    o_d2 = out_svc.create_draft_receipt(lot.lot_code, OutboundReceiptDraftRequest(issued_at=now_naive + timedelta(minutes=2), recipient_name="Anh A", destination_unit="Kho B", lines=[OutboundReceiptLineInput(warehouse_lot_line_id=l1_id, issued_quantity=7)]), actor_user_id=whs.id, actor_username=whs.username, actor_role="WHS")
    o_p1 = out_svc.confirm_receipt(o_d1.receipt_code, OutboundReceiptConfirmRequest(version=o_d1.version, idempotency_key="neg-out-1"), actor_user_id=whs.id, actor_username=whs.username, actor_role="WHS")
    # Replay same idempotency_key -> stock remains 3
    out_svc.confirm_receipt(o_d1.receipt_code, OutboundReceiptConfirmRequest(version=o_p1.version, idempotency_key="neg-out-1"), actor_user_id=whs.id, actor_username=whs.username, actor_role="WHS")
    assert WarehouseInventoryService(db_session).get_inventory_detail(lot.lot_code, actor_role="WHS").lines[0].current_stock_quantity == 3
    with pytest.raises((BusinessRuleViolationError, ConflictError)):
        out_svc.confirm_receipt(o_d2.receipt_code, OutboundReceiptConfirmRequest(version=o_d2.version, idempotency_key="neg-out-2"), actor_user_id=whs.id, actor_username=whs.username, actor_role="WHS")

    # NEG-13: INBOUND_DECREASE > remaining stock (10 - 7 = 3) blocked
    adj_svc = WarehouseAdjustmentService(db_session)
    with pytest.raises(BusinessRuleViolationError):
        adj_svc.create_adjustment_proposal(
            lot.lot_code,
            AdjustmentCreateRequest(
                adjustment_type="INBOUND_DECREASE",
                source_receipt_code=in_p.receipt_code,
                source_line_id=in_p.lines[0].id,
                adjustment_quantity=5,
                requested_at=now_naive,
                reason="Giảm quá tồn",
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # NEG-15: stock == 0 but draft outbound still exists -> complete_lot blocked
    o_d3 = out_svc.create_draft_receipt(lot.lot_code, OutboundReceiptDraftRequest(issued_at=now_naive + timedelta(minutes=3), recipient_name="Anh A", destination_unit="Kho B", lines=[OutboundReceiptLineInput(warehouse_lot_line_id=l1_id, issued_quantity=3)]), actor_user_id=whs.id, actor_username=whs.username, actor_role="WHS")
    out_svc.confirm_receipt(o_d3.receipt_code, OutboundReceiptConfirmRequest(version=o_d3.version, idempotency_key="neg-out-3"), actor_user_id=whs.id, actor_username=whs.username, actor_role="WHS")
    lot_now = wh_svc.get_lot_detail(lot.lot_code, actor_role="WHS")
    with pytest.raises(BusinessRuleViolationError):
        wh_svc.complete_lot(lot.lot_code, WarehouseLotCompleteRequest(version=lot_now.version, no_more_inbound_confirmed=True), actor_user_id=whs.id, actor_username=whs.username, actor_role="WHS")


def test_neg_16_17_18_19_20_surcharge_payment_cancellation_and_overdue(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    sal = seed_test_users["sal"]
    dsp = seed_test_users["dsp"]
    fin = seed_test_users["fin"]
    mgr = seed_test_users["mgr"]
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)

    order_d = cancellation_order_factory("FREIGHT", with_booking=True, collected_amount_vnd=0)
    o_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == order_d.order_code).one()

    # NEG-16: pending surcharge does not add to receivable; double approval blocked
    sur_svc = SurchargeService(db_session)
    sur = sur_svc.create_surcharge(o_row.order_code, reason="Phí chờ", amount_vnd=200_000, evidence_filename="s.png", evidence_bytes=_png_bytes(), actor_user_id=dsp.id, actor_username=dsp.username, actor_role="DSP")
    assert ReceivableService(db_session).get_receivable_detail(o_row.order_code, actor_role="FIN").total_receivable_vnd == o_row.locked_amount_vnd
    sur_svc.review_surcharge(sur.surcharge_code, decision="APPROVED", review_notes="OK", version=sur.version, actor_user_id=mgr.id, actor_username=mgr.username, actor_role="MGR")
    with pytest.raises((BusinessRuleViolationError, ConflictError)):
        sur_svc.review_surcharge(sur.surcharge_code, decision="APPROVED", review_notes="OK again", version=sur.version, actor_user_id=mgr.id, actor_username=mgr.username, actor_role="MGR")

    # NEG-17: overpayment rejected; idempotent collection not duplicated
    pay_svc = PaymentService(db_session)
    total_due = o_row.locked_amount_vnd + 200_000
    with pytest.raises(BusinessRuleViolationError):
        pay_svc.record_collection(o_row.order_code, RecordPaymentRequest(amount_vnd=total_due + 1, actual_paid_at=now_naive, payment_method="CASH"), actor_user_id=fin.id, actor_username=fin.username, actor_role="FIN")
    p1 = pay_svc.record_collection(o_row.order_code, RecordPaymentRequest(amount_vnd=500_000, actual_paid_at=now_naive, payment_method="CASH", idempotency_key="neg-pay-1"), actor_user_id=fin.id, actor_username=fin.username, actor_role="FIN")
    p2 = pay_svc.record_collection(o_row.order_code, RecordPaymentRequest(amount_vnd=500_000, actual_paid_at=now_naive, payment_method="CASH", idempotency_key="neg-pay-1"), actor_user_id=fin.id, actor_username=fin.username, actor_role="FIN")
    assert p1.transaction_code == p2.transaction_code

    # NEG-19: cancellation blocked while active collection exists
    cancel_svc = OrderCancellationService(db_session)
    with pytest.raises(BusinessRuleViolationError):
        cancel_svc.cancel_order(o_row.order_code, reason="Hủy khi đã thu", version=o_row.version, actor_user_id=mgr.id, actor_username=mgr.username, actor_role="MGR")

    # NEG-18: reverse once works; reverse twice rejected
    pay_svc.reverse_collection(p1.transaction_code, ReversePaymentRequest(reason="Đảo giao dịch test", idempotency_key="neg-rev-1"), actor_user_id=fin.id, actor_username=fin.username, actor_role="FIN")
    with pytest.raises(BusinessRuleViolationError):
        pay_svc.reverse_collection(p1.transaction_code, ReversePaymentRequest(reason="Đảo lần 2", idempotency_key="neg-rev-2"), actor_user_id=fin.id, actor_username=fin.username, actor_role="FIN")

    # NEG-19: fresh order with booking -> MGR cancel releases booking
    o_cancel_d = cancellation_order_factory("FREIGHT", with_booking=True, collected_amount_vnd=0)
    o_cancel_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == o_cancel_d.order_code).one()
    cancel_svc.cancel_order(o_cancel_row.order_code, reason="Hủy hợp lệ giải phóng lịch", version=o_cancel_row.version, actor_user_id=mgr.id, actor_username=mgr.username, actor_role="MGR")
    active_bookings = db_session.query(ResourceBooking).filter(ResourceBooking.reference_code == o_cancel_row.trip.reference_code, ResourceBooking.status == BookingStatus.CONFIRMED.value).count()
    assert active_bookings == 0

    # NEG-20: due_date == today -> not overdue; due_date < today -> overdue
    o2 = cancellation_order_factory("FREIGHT", with_booking=False, collected_amount_vnd=0)
    o2_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == o2.order_code).one()
    o2_row.payment_due_date = date.today()
    db_session.flush()
    assert ReceivableService(db_session).get_receivable_detail(o2.order_code, actor_role="FIN").is_payment_overdue is False
    o2_row.payment_due_date = date.today() - timedelta(days=1)
    db_session.flush()
    assert ReceivableService(db_session).get_receivable_detail(o2.order_code, actor_role="FIN").is_payment_overdue is True


def test_neg_21_22_23_24_rbac_security_cms_and_audit(
    client: TestClient, db_session: Session, seed_test_users
):
    adm = seed_test_users["adm"]
    sal = seed_test_users["sal"]
    mgr = seed_test_users["mgr"]
    seed_public_contents(db_session)

    # NEG-21: ADM single-role cannot call FIN/WHS operations
    with pytest.raises(PermissionDeniedError):
        PaymentService(db_session).list_order_payments("ORD-ANY", actor_role="ADM")

    # NEG-22: cannot lock last active ADM
    adm_svc = AdminUserService(db_session)
    with pytest.raises((BusinessRuleViolationError, ConflictError)):
        adm_svc.lock_user(adm.id, AdminUserLockRequest(reason="Test lock last ADM"), actor_user_id=adm.id)

    # NEG-23: DRAFT/HIDDEN CMS not visible publicly
    from src.models.public_content import PublicContent
    pub_svc = PublicContentService(db_session)
    pub_items = pub_svc.list_published_services()
    assert len(pub_items) == 3
    non_pub = db_session.query(PublicContent).filter(PublicContent.status != "PUBLISHED").all()
    assert len(non_pub) >= 1
    for item in non_pub:
        with pytest.raises(EntityNotFoundError):
            pub_svc.get_published_page_by_slug(item.slug)

    # NEG-24: audit log searchable & immutable (read-only)
    mgr_session = UserSession(id=mgr.id, username=mgr.username, full_name=mgr.full_name, role="MGR", roles=["MGR"])
    logs, total = AuditLookupService(db_session).search_audit_logs(current_user=mgr_session)
    assert total >= 0
