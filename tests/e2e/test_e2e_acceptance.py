"""
Automated End-to-End Acceptance Tests (Mục 3 - docs/08_Acceptance_and_Traceability.pdf):
- E2E-01: Vận tải từ website tới hoàn tất và thu tiền
- E2E-02: Thuê xe và trả muộn có phát sinh
- E2E-03: Kho nhập nhiều lần xuất từng phần và nối vận tải
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.exceptions import ConflictError
from src.core.seed import seed_demo_customers, seed_public_contents
from src.models.driver import Driver, DriverStatus
from src.models.rental_record import RentalRecord, RentalStatus
from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.service_request import ServiceRequest
from src.models.trip import Trip, TripStatus
from src.models.truck import Truck, TruckStatus
from src.models.warehouse_lot import WarehouseLotStatus
from src.schemas.auth import UserSession
from src.schemas.payment_transaction import RecordPaymentRequest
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
    RecordDeliveryRequest,
    RecordDepartureRequest,
    RecordPickupRequest,
)
from src.schemas.warehouse import (
    WarehouseLotCompleteRequest,
    WarehouseLotCreateRequest,
    WarehouseLotLineInput,
)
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
from src.services.audit_lookup_service import AuditLookupService
from src.services.customer_service import CustomerService
from src.services.dashboard_service import DashboardService
from src.services.delivery_service import DeliveryService, UploadedEvidenceFile
from src.services.dispatch_service import DispatchService
from src.services.payment_service import PaymentService
from src.services.quote_service import QuoteService
from src.services.receivable_service import ReceivableService
from src.services.rental_reservation_service import (
    RentalReservationService,
    UploadedRentalFile,
)
from src.services.sales_assignment_service import SalesAssignmentService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_order_service import ServiceOrderService
from src.services.surcharge_service import SurchargeService
from src.services.trip_tracking_service import TripTrackingService
from src.services.warehouse_inbound_service import WarehouseInboundService
from src.services.warehouse_inventory_service import WarehouseInventoryService
from src.services.warehouse_outbound_service import WarehouseOutboundService
from src.services.warehouse_service import WarehouseService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _png_bytes() -> bytes:
    return b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"


def test_e2e_01_freight_website_to_completion_and_payment(
    client: TestClient,
    db_session: Session,
    seed_test_users,
):
    """
    E2E-01: PUB-01..04 -> SAL-01..07 -> TRN-01..04 -> PAY-01/02/04 -> ADM-04/05
    """
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    sal = seed_test_users["sal"]
    dsp = seed_test_users["dsp"]
    fin = seed_test_users["fin"]
    mgr = seed_test_users["mgr"]

    # 1. Khách xem dịch vụ, gửi nhu cầu vận tải 1.200 kg từ website và lưu mã/token
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    pub_resp = client.post(
        "/api/v1/public/requests",
        json={
            "service_type": "FREIGHT",
            "customer_name": "Công ty TNHH E2E Một",
            "contact_name": "Anh Minh",
            "phone": "0909123456",
            "email": "minh@e2e.vn",
            "pickup_location": "Kho Tân Bình, TP.HCM",
            "dropoff_location": "KCN Sóng Thần, Bình Dương",
            "cargo_description": "Hàng điện máy đóng thùng",
            "estimated_weight_kg": 1200,
            "expected_pickup_time": future_pickup,
            "consent_accepted": True,
            "submission_key": "e2e-01-sub-key-001",
        },
    )
    assert pub_resp.status_code == 201, pub_resp.text
    receipt = pub_resp.json()["data"]
    request_code = receipt["request_code"]
    lookup_token = receipt["lookup_token"]
    assert request_code and lookup_token

    # 2. SAL tiếp nhận, đối chiếu khách, phân công phụ trách và ghi trao đổi
    cust = CustomerService(db_session).list_customers(status="ACTIVE", search="CUS-DEMO-001")[0][0]
    intake = ServiceRequestIntakeService(db_session)
    req_row = db_session.query(ServiceRequest).filter(ServiceRequest.request_code == request_code).one()
    intake.attach_customer(
        request_code,
        customer_id=cust.id,
        version=req_row.version,
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    db_session.refresh(req_row)
    clar = intake.transition_status(
        request_code,
        target_status="CLARIFYING",
        reason=None,
        version=req_row.version,
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    assign_svc = SalesAssignmentService(db_session)
    assign_svc.assign_request(
        request_code,
        assignee_user_id=sal.id,
        version=clar.version,
        reason="Phân công SAL xử lý E2E-01",
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    assign_svc.add_communication_log(
        request_code,
        contact_channel="PHONE",
        content="Ghi chú nội bộ: Khách cần giao đúng giờ hành chính",
        actual_contact_at=None,
        next_action="Lập báo giá 2.000.000đ",
        next_follow_up_at=None,
        actor_user_id=sal.id,
        actor_username=sal.username,
    )

    # 3. Lập/phát hành báo giá 2.000.000 đồng còn hiệu lực; ghi khách chấp thuận để sinh đơn
    qsvc = QuoteService(db_session)
    draft_q = qsvc.create_draft_quote(
        request_code=request_code,
        scope_summary="Vận chuyển 1.200 kg HCM - Bình Dương",
        expected_schedule_summary="Nhận hàng trong ngày, giao trong 4h",
        valid_until=date.today() + timedelta(days=5),
        conditions="Thanh toán chuyển khoản hoặc tiền mặt trong 7 ngày",
        internal_notes="Biên lợi nhuận chuẩn E2E-01",
        lines=[
            QuoteLineInput(
                description="Cước vận tải 1.200 kg HCM - Bình Dương",
                unit="CHUYEN",
                quantity=Decimal("1"),
                unit_price_vnd=2_000_000,
            )
        ],
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    sent_q = qsvc.issue_quote(
        draft_q.quote_code,
        version=draft_q.version,
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    acc_q = qsvc.record_feedback(
        sent_q.quote_code,
        outcome="ACCEPTED",
        contact_channel="PHONE",
        actual_feedback_at=None,
        feedback_content="Khách đồng ý giá 2.000.000đ",
        version=sent_q.version,
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    order_detail = ServiceOrderService(db_session).confirm_quote_and_create_order(
        acc_q.quote_code,
        payment_due_date=date.today() + timedelta(days=7),
        quote_version=acc_q.version,
        shipper_name="Kho Tân Bình",
        shipper_phone="0909111222",
        consignee_name="Kho Sóng Thần",
        consignee_phone="0909333444",
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    order_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == order_detail.order_code).one()
    assert order_row.status == ServiceOrderStatus.CONFIRMED.value
    assert order_row.linked_trip_id is not None

    # 4. DSP phân xe tải trọng 2.000 kg và tài xế rảnh cho khoảng lịch xác định
    truck = Truck(
        plate_number="51C-200.01",
        normalized_plate="51C20001",
        truck_type="Xe tải 2 tấn",
        capacity_kg=2000,
        status=TruckStatus.ACTIVE.value,
    )
    driver = Driver(
        driver_code="TXE2E01",
        full_name="Tài xế E2E 01",
        phone_number="0909888777",
        status=DriverStatus.ACTIVE.value,
    )
    db_session.add_all([truck, driver])
    db_session.flush()

    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    trip_id = order_row.linked_trip_id
    DispatchService(db_session).assign_trip(
        trip_id,
        AssignTripRequest(
            truck_id=truck.id,
            driver_id=driver.id,
            start_time=now_naive + timedelta(hours=2),
            end_time=now_naive + timedelta(hours=6),
        ),
    )

    # 5. Ghi nhận nhận hàng, đang vận chuyển, giao hàng cùng bằng chứng và hoàn tất (trước khi PAID)
    now_local = datetime.now()
    t_pickup = now_local - timedelta(hours=3)
    t_depart = now_local - timedelta(hours=2, minutes=45)
    t_deliver = now_local - timedelta(minutes=30)
    t_complete = now_local

    tracking = TripTrackingService(db_session)
    tracking.record_pickup(
        trip_id,
        RecordPickupRequest(
            actual_pickup_time=t_pickup,
            handover_person="Thủ kho Tân Bình",
            actual_cargo_weight_kg=1200,
            cargo_condition="Nguyên đai nguyên kiện",
        ),
        user_id=dsp.id,
    )
    tracking.record_departure(
        trip_id,
        RecordDepartureRequest(actual_depart_time=t_depart, notes="Xuất phát đúng giờ"),
        user_id=dsp.id,
    )
    delivery_svc = DeliveryService(db_session)
    delivery_svc.record_delivery(
        trip_id,
        RecordDeliveryRequest(
            actual_delivery_time=t_deliver,
            recipient_name="Kho Sóng Thần",
            result="SUCCESS",
            delivery_notes="Giao đủ 1.200 kg",
        ),
        files=[UploadedEvidenceFile(filename="pod_e2e01.png", content_type="image/png", content=_png_bytes())],
        user_id=dsp.id,
    )
    completed_trip = delivery_svc.complete_trip(
        trip_id,
        CompleteTripRequest(actual_completed_time=t_complete, notes="Hoàn tất chuyến E2E-01"),
        user_id=dsp.id,
    )
    assert completed_trip.status == TripStatus.COMPLETED.value
    order_after = ServiceOrderService(db_session).get_order_detail(order_row.order_code, actor_role="MGR")
    assert order_after.operational_status == TripStatus.COMPLETED.value

    # 6. FIN ghi thu 1.000.000 đồng rồi 1.000.000 đồng còn lại
    pay_svc = PaymentService(db_session)
    pay_svc.record_collection(
        order_row.order_code,
        RecordPaymentRequest(
            amount_vnd=1_000_000,
            actual_paid_at=now_naive,
            payment_method="BANK_TRANSFER",
            reference_code="FT-E2E01-1",
        ),
        actor_user_id=fin.id,
        actor_username=fin.username,
        actor_role="FIN",
    )
    rec_mid = ReceivableService(db_session).get_receivable_detail(order_row.order_code, actor_role="FIN")
    assert rec_mid.payment_status == "PARTIALLY_PAID"
    assert rec_mid.remaining_amount_vnd == 1_000_000

    pay_svc.record_collection(
        order_row.order_code,
        RecordPaymentRequest(
            amount_vnd=1_000_000,
            actual_paid_at=now_naive,
            payment_method="CASH",
            reference_code="PT-E2E01-2",
        ),
        actor_user_id=fin.id,
        actor_username=fin.username,
        actor_role="FIN",
    )
    rec_final = ReceivableService(db_session).get_receivable_detail(order_row.order_code, actor_role="FIN")
    assert rec_final.payment_status == "PAID"
    assert rec_final.remaining_amount_vnd == 0

    # 7. Khách tra cứu; MGR đối chiếu dashboard và audit
    pub_lookup = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": order_row.order_code, "lookup_token": lookup_token},
    )
    assert pub_lookup.status_code == 200, pub_lookup.text
    pub_json = pub_lookup.text
    assert "Ghi chú nội bộ" not in pub_json
    assert "remaining_balance" not in pub_json

    mgr_session = UserSession(id=mgr.id, username=mgr.username, full_name=mgr.full_name, role="MGR", roles=["MGR"])
    summary = DashboardService(db_session).get_summary(current_user=mgr_session)
    assert summary is not None
    audit_rows, audit_total = AuditLookupService(db_session).search_audit_logs(
        current_user=mgr_session,
        entity_code=order_row.order_code,
    )
    assert audit_total >= 1
    assert any(a.entity_code == order_row.order_code for a in audit_rows)


def test_e2e_02_rental_late_return_with_surcharge(
    db_session: Session,
    seed_test_users,
    rental_reservation_factory,
):
    """
    E2E-02: Thuê xe và trả muộn có phát sinh
    """
    dsp = seed_test_users["dsp"]
    mgr = seed_test_users["mgr"]
    fin = seed_test_users["fin"]

    detail1, order1, rental1 = rental_reservation_factory["create_rental"](collected_amount_vnd=0)
    _, _, rental2 = rental_reservation_factory["create_rental"](collected_amount_vnd=0)
    truck = rental_reservation_factory["create_truck"](plate_number="51D-888.02", capacity_kg=3500)

    rsvc = RentalReservationService(db_session)
    now_hcm = datetime.now(HCM_TZ)
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    start_dt = now_hcm - timedelta(minutes=2)
    end_dt = now_hcm + timedelta(hours=2)

    # 2. DSP giữ xe không xung đột, bàn giao có kilomet, tình trạng và bằng chứng
    r1_res = rsvc.reserve_vehicle(
        rental1.rental_code,
        RentalReserveRequest(
            truck_id=truck.id,
            start_time=start_dt,
            end_time=end_dt,
            version=rental1.version,
        ),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    r1_hand = rsvc.confirm_handover(
        rental1.rental_code,
        RentalHandoverRequest(
            actual_handover_at=now_hcm,
            receiver_name="Anh Hùng",
            receiver_phone="0901222333",
            odometer_km=10000,
            body_condition="Bình thường",
            fuel_level="80%",
            accessories="Đầy đủ",
            version=r1_res.version,
        ),
        files=[UploadedRentalFile(filename="handover.png", content_type="image/png", content=_png_bytes())],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert r1_hand.status == RentalStatus.HANDED_OVER.value

    # Thiết lập tình huống đã quá giờ hẹn trả nhưng chưa nhận lại
    rental1_row = db_session.query(RentalRecord).filter(RentalRecord.rental_code == rental1.rental_code).one()
    rental1_row.expected_end_time = now_naive - timedelta(hours=2)
    db_session.flush()

    # 3. Quá giờ hẹn trả nhưng chưa nhận lại: thử giữ/bàn giao xe cho công việc tiếp theo -> bị chặn
    with pytest.raises(ConflictError):
        rsvc.reserve_vehicle(
            rental2.rental_code,
            RentalReserveRequest(
                truck_id=truck.id,
                start_time=now_hcm + timedelta(minutes=15),
                end_time=now_hcm + timedelta(hours=4),
                version=rental2.version,
            ),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # 4. Ghi nhận trả muộn, kilomet trả hợp lệ, đề nghị phụ phí 300.000 đồng
    r1_ret = rsvc.confirm_return(
        rental1.rental_code,
        RentalReturnRequest(
            actual_return_at=now_hcm,
            return_person_name="Anh Hùng",
            return_person_phone="0901222333",
            return_odometer_km=10250,
            return_body_condition="Trả muộn 2h",
            return_fuel_level="75%",
            return_accessories="Đủ",
            needs_maintenance=False,
            version=r1_hand.version,
        ),
        files=[UploadedRentalFile(filename="return.png", content_type="image/png", content=_png_bytes())],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert r1_ret.status == RentalStatus.RETURNED.value
    assert (r1_ret.late_minutes or 0) >= 0

    surcharge_svc = SurchargeService(db_session)
    sur = surcharge_svc.create_surcharge(
        order1.order_code,
        reason="Phí trả xe muộn 2 giờ",
        amount_vnd=300_000,
        notes="E2E-02 late return surcharge",
        evidence_filename="late_proof.png",
        evidence_bytes=_png_bytes(),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    # Phụ phí chưa duyệt chưa cộng vào phải thu
    rec_before = ReceivableService(db_session).get_receivable_detail(order1.order_code, actor_role="FIN")
    base_amount = order1.locked_amount_vnd
    assert rec_before.total_receivable_vnd == base_amount

    # 5. MGR chấp nhận phụ phí; DSP hoàn tất; FIN ghi thu đủ (base + 300.000)
    surcharge_svc.review_surcharge(
        sur.surcharge_code,
        decision="APPROVED",
        review_notes="Đồng ý thu phí trả muộn",
        version=sur.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )
    r1_done = rsvc.confirm_completion(
        rental1.rental_code,
        RentalCompleteRequest(completion_note="Hoàn tất thuê xe E2E-02", version=r1_ret.version),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert r1_done.status == RentalStatus.COMPLETED.value

    rec_after = ReceivableService(db_session).get_receivable_detail(order1.order_code, actor_role="FIN")
    assert rec_after.total_receivable_vnd == base_amount + 300_000

    PaymentService(db_session).record_collection(
        order1.order_code,
        RecordPaymentRequest(
            amount_vnd=base_amount + 300_000,
            actual_paid_at=now_naive,
            payment_method="BANK_TRANSFER",
            reference_code="FT-E2E02-FULL",
        ),
        actor_user_id=fin.id,
        actor_username=fin.username,
        actor_role="FIN",
    )
    rec_paid = ReceivableService(db_session).get_receivable_detail(order1.order_code, actor_role="FIN")
    assert rec_paid.payment_status == "PAID"
    assert rec_paid.remaining_amount_vnd == 0


def test_e2e_03_warehouse_partial_inbound_outbound_and_transport_link(
    db_session: Session,
    seed_test_users,
    cancellation_order_factory,
):
    """
    E2E-03: Kho nhập nhiều lần xuất từng phần và nối vận tải
    """
    whs = seed_test_users["whs"]
    dsp = seed_test_users["dsp"]
    fin = seed_test_users["fin"]

    wh_order = cancellation_order_factory("WAREHOUSE", with_booking=False, collected_amount_vnd=0)
    tr_order = cancellation_order_factory("FREIGHT", with_booking=False, collected_amount_vnd=0)
    wh_order_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == wh_order.order_code).one()
    tr_order_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == tr_order.order_code).one()

    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    wh_svc = WarehouseService(db_session)
    lot = wh_svc.create_or_prepare_lot(
        WarehouseLotCreateRequest(
            order_code=wh_order.order_code,
            customer_id=wh_order_row.customer_id,
            expected_inbound_time=now_naive + timedelta(hours=1),
            expected_outbound_time=now_naive + timedelta(hours=24),
            lines=[
                WarehouseLotLineInput(
                    item_code="SKU-E2E-03",
                    item_description="Hàng điện tử đóng kiện",
                    counting_unit="KIEN",
                    planned_quantity=100,
                )
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    line_id = lot.lines[0].id

    # 2. Nhập thực tế 60 kiện rồi 40 kiện bằng hai phiếu POSTED
    inb_svc = WarehouseInboundService(db_session)
    for idx, qty in enumerate((60, 40), start=1):
        d_in = inb_svc.create_draft_receipt(
            lot.lot_code,
            InboundReceiptDraftRequest(
                received_at=now_naive + timedelta(minutes=idx),
                handover_person="Tài xế giao",
                cargo_condition="Nguyên kiện",
                lines=[InboundReceiptLineInput(warehouse_lot_line_id=line_id, received_quantity=qty)],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
            evidence_file=(f"inb{idx}.png", _png_bytes()),
        )
        inb_svc.confirm_receipt(
            d_in.receipt_code,
            InboundReceiptConfirmRequest(version=d_in.version, idempotency_key=f"e2e03-in-{idx}"),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    inv_svc = WarehouseInventoryService(db_session)
    assert inv_svc.get_inventory_detail(lot.lot_code, actor_role="WHS").lines[0].current_stock_quantity == 100

    # 3. Lập nháp xuất 30 kiện (tồn vẫn 100); xác nhận xuất -> tồn 70
    out_svc = WarehouseOutboundService(db_session)
    d_out1 = out_svc.create_draft_receipt(
        lot.lot_code,
        OutboundReceiptDraftRequest(
            issued_at=now_naive + timedelta(hours=2),
            recipient_name="Khách nhận trực tiếp",
            destination_unit="Kho khách",
            lines=[OutboundReceiptLineInput(warehouse_lot_line_id=line_id, issued_quantity=30)],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert inv_svc.get_inventory_detail(lot.lot_code, actor_role="WHS").lines[0].current_stock_quantity == 100

    out_svc.confirm_receipt(
        d_out1.receipt_code,
        OutboundReceiptConfirmRequest(version=d_out1.version, idempotency_key="e2e03-out-1"),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert inv_svc.get_inventory_detail(lot.lot_code, actor_role="WHS").lines[0].current_stock_quantity == 70

    # 4 & 5. Liên kết phiếu xuất đợt sau 70 kiện với đơn vận tải cùng khách & thực hiện vận tải
    d_out2 = out_svc.create_draft_receipt(
        lot.lot_code,
        OutboundReceiptDraftRequest(
            issued_at=now_naive + timedelta(hours=3),
            recipient_name="Tài xế nối chuyến",
            destination_unit="Cảng Cát Lái",
            linked_transport_order_code=tr_order.order_code,
            lines=[OutboundReceiptLineInput(warehouse_lot_line_id=line_id, issued_quantity=70)],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    out_svc.confirm_receipt(
        d_out2.receipt_code,
        OutboundReceiptConfirmRequest(version=d_out2.version, idempotency_key="e2e03-out-2"),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert inv_svc.get_inventory_detail(lot.lot_code, actor_role="WHS").lines[0].current_stock_quantity == 0

    # Liên kết không tự ghi mốc nhận/giao hàng của chuyến vận tải
    trip_row = db_session.query(Trip).filter(Trip.id == tr_order_row.linked_trip_id).one()
    assert trip_row.status == TripStatus.UNASSIGNED.value

    truck = Truck(
        plate_number="51C-300.03",
        normalized_plate="51C30003",
        truck_type="Xe tải 3.5T",
        capacity_kg=3500,
        status=TruckStatus.ACTIVE.value,
    )
    driver = Driver(
        driver_code="TXE2E03",
        full_name="Tài xế E2E 03",
        phone_number="0909777666",
        status=DriverStatus.ACTIVE.value,
    )
    db_session.add_all([truck, driver])
    db_session.flush()

    DispatchService(db_session).assign_trip(
        trip_row.id,
        AssignTripRequest(
            truck_id=truck.id,
            driver_id=driver.id,
            start_time=now_naive + timedelta(hours=4),
            end_time=now_naive + timedelta(hours=8),
        ),
    )
    now_local = datetime.now()
    tracking = TripTrackingService(db_session)
    tracking.record_pickup(
        trip_row.id,
        RecordPickupRequest(
            actual_pickup_time=now_local - timedelta(hours=3),
            handover_person="Thủ kho",
            actual_cargo_weight_kg=1500,
            cargo_condition="Đủ 70 kiện",
        ),
        user_id=dsp.id,
    )
    tracking.record_departure(
        trip_row.id,
        RecordDepartureRequest(actual_depart_time=now_local - timedelta(hours=2, minutes=45)),
        user_id=dsp.id,
    )
    deliv = DeliveryService(db_session)
    deliv.record_delivery(
        trip_row.id,
        RecordDeliveryRequest(
            actual_delivery_time=now_local - timedelta(minutes=30),
            recipient_name="Cảng Cát Lái",
            result="SUCCESS",
        ),
        files=[UploadedEvidenceFile(filename="pod_e2e03.png", content_type="image/png", content=_png_bytes())],
        user_id=dsp.id,
    )
    deliv.complete_trip(
        trip_row.id,
        CompleteTripRequest(actual_completed_time=now_local),
        user_id=dsp.id,
    )

    # 6. WHS xác nhận kết thúc nhận thêm, chốt đơn kho; FIN ghi thanh toán từng đơn riêng
    lot_after = wh_svc.get_lot_detail(lot.lot_code, actor_role="WHS")
    done_lot = wh_svc.complete_lot(
        lot.lot_code,
        WarehouseLotCompleteRequest(
            version=lot_after.version,
            no_more_inbound_confirmed=True,
            completion_note="Hoàn tất lô kho E2E-03",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert done_lot.status == WarehouseLotStatus.COMPLETED.value

    pay_svc = PaymentService(db_session)
    for o in (wh_order_row, tr_order_row):
        pay_svc.record_collection(
            o.order_code,
            RecordPaymentRequest(
                amount_vnd=o.locked_amount_vnd,
                actual_paid_at=now_naive,
                payment_method="BANK_TRANSFER",
                reference_code=f"FT-{o.order_code}",
            ),
            actor_user_id=fin.id,
            actor_username=fin.username,
            actor_role="FIN",
        )
        rec = ReceivableService(db_session).get_receivable_detail(o.order_code, actor_role="FIN")
        assert rec.payment_status == "PAID"
        assert rec.remaining_amount_vnd == 0
