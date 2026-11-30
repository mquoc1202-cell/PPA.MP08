from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.seed import seed_demo_customers, seed_public_contents
from src.models.rental_record import RentalRecord, RentalStatus
from src.models.service_order import ServiceOrder, ServiceOrderAuditLog, ServiceOrderStatus
from src.models.service_request import ServiceRequest, ServiceRequestStatus
from src.models.trip import Trip, TripStatus
from src.models.warehouse_lot import WarehouseLot, WarehouseLotStatus
from src.schemas.customer import CustomerUpdateRequest
from src.schemas.quote import QuoteLineInput
from src.services.customer_service import CustomerService
from src.services.quote_service import QuoteService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_order_service import ServiceOrderService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _create_issued_quote_for_service(
    db: Session,
    *,
    service_type: str,
    sal_user_id: int,
    sal_username: str = "sal_test",
):
    seed_public_contents(db)
    seed_demo_customers(db)
    cust_svc = CustomerService(db)
    cust_list, _ = cust_svc.list_customers(status="ACTIVE", search="CUS-DEMO-001")
    cust = cust_list[0]
    intake = ServiceRequestIntakeService(db)

    payload = {
        "service_type": service_type,
        "customer_name": cust.name,
        "contact_name": "Chị Lan",
        "phone": "0912345678",
        "customer_id": cust.id,
    }
    if service_type == "FREIGHT":
        payload.update(
            {
                "pickup_location": "Kho A, Bình Tân",
                "dropoff_location": "Cảng Cát Lái",
                "cargo_description": "Thép cuộn đóng kiện",
                "estimated_weight_kg": 4500,
                "expected_pickup_time": _future_iso(24),
            }
        )
    elif service_type == "RENTAL":
        payload.update(
            {
                "desired_vehicle_type": "Xe tải 5 tấn",
                "expected_start_time": _future_iso(24),
                "expected_end_time": _future_iso(72),
                "rental_purpose": "Chở hàng sự kiện khu công nghiệp",
            }
        )
    elif service_type == "WAREHOUSE":
        payload.update(
            {
                "cargo_description": "Linh kiện điện tử đóng pallet",
                "expected_inbound_time": _future_iso(24),
                "expected_outbound_time": _future_iso(120),
                "lot_lines": [
                    {"item_description": "Pallet loại A", "counting_unit": "PALLET", "quantity": 12},
                    {"item_description": "Thùng phụ kiện", "counting_unit": "CARTON", "quantity": 30},
                ],
            }
        )

    req = intake.create_internal_request(payload, actor_user_id=sal_user_id, actor_username=sal_username)
    clar = intake.transition_status(
        req.request_code,
        target_status="CLARIFYING",
        reason=None,
        version=req.version,
        actor_user_id=sal_user_id,
        actor_username=sal_username,
    )
    qsvc = QuoteService(db)
    today_hcm = datetime.now(HCM_TZ).date()
    draft = qsvc.create_draft_quote(
        request_code=clar.request_code,
        scope_summary=f"Phạm vi dịch vụ {service_type}",
        expected_schedule_summary="Triển khai theo lịch cam kết",
        valid_until=today_hcm + timedelta(days=7),
        conditions="Thanh toán đúng hạn ghi trên đơn",
        internal_notes="Ghi chú nội bộ SAL",
        lines=[
            QuoteLineInput(
                description=f"Phí chính {service_type}",
                unit="Gói",
                quantity=Decimal("1"),
                unit_price_vnd=8500000,
            ),
            QuoteLineInput(
                description="Phí bốc xếp phụ trợ",
                unit="Lần",
                quantity=Decimal("2"),
                unit_price_vnd=500000,
            ),
        ],
        actor_user_id=sal_user_id,
        actor_username=sal_username,
    )
    issued = qsvc.issue_quote(
        draft.quote_code,
        version=draft.version,
        actor_user_id=sal_user_id,
        actor_username=sal_username,
    )
    return issued, cust.id


def test_confirm_quote_creates_order_and_operational_record_for_all_three_services_and_freezes_snapshot(
    db_session: Session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("QUOTE_FEEDBACK_UPLOAD_DIR", str(tmp_path))
    sal_id = seed_test_users["sal"].id
    today_hcm = datetime.now(HCM_TZ).date()
    due_date = today_hcm + timedelta(days=15)

    order_svc = ServiceOrderService(db_session)
    qsvc = QuoteService(db_session)
    cust_svc = CustomerService(db_session)

    # 1. FREIGHT from SENT quote with evidence + shipper/consignee
    freight_quote, cust_id = _create_issued_quote_for_service(
        db_session, service_type="FREIGHT", sal_user_id=sal_id
    )
    freight_order = order_svc.confirm_quote_and_create_order(
        freight_quote.quote_code,
        payment_due_date=due_date,
        quote_version=freight_quote.version,
        contact_channel="EMAIL",
        feedback_content="Khách ký xác nhận qua email",
        evidence_filename="accept.png",
        evidence_bytes=PNG_BYTES,
        shipper_name="Kho Trưởng Anh Tùng",
        shipper_phone="0909111222",
        consignee_name="Thủ Kho Cảng Anh Dũng",
        consignee_phone="0909333444",
        actor_user_id=sal_id,
        actor_username="sal_test",
        actor_role="SAL",
    )
    assert freight_order.status == ServiceOrderStatus.CONFIRMED.value
    assert freight_order.operational_status == TripStatus.UNASSIGNED.value
    assert freight_order.locked_amount_vnd == 9500000
    assert len(freight_order.lines) == 2
    assert len(freight_order.audit_logs) == 1
    assert freight_order.audit_logs[0].action == "CREATED_CONFIRMED"

    req_row = db_session.query(ServiceRequest).filter(ServiceRequest.request_code == freight_quote.request_code).one()
    assert req_row.status == ServiceRequestStatus.CONFIRMED.value
    assert req_row.order_code == freight_order.order_code
    assert req_row.linked_trip_id is not None

    trip = db_session.query(Trip).filter(Trip.id == req_row.linked_trip_id).one()
    assert trip.status == TripStatus.UNASSIGNED.value
    assert trip.assigned_truck_id is None
    assert trip.assigned_driver_id is None
    assert trip.sender_name == "Kho Trưởng Anh Tùng"

    # Mutate Customer profile afterwards -> ServiceOrder customer snapshot stays immutable (BR-16)
    orig_snapshot_name = freight_order.snapshot_customer_name
    orig_snapshot_phone = freight_order.snapshot_phone
    cust_detail = cust_svc.get_customer_detail(cust_id)
    cust_svc.update_customer(
        cust_id,
        CustomerUpdateRequest(
            customer_type=cust_detail.customer_type,
            name="Tên Mới Đã Thay Đổi Sau Chốt",
            contact_name="Người Mới",
            phone="0988777666",
            version=cust_detail.version,
        ),
        actor_user_id=sal_id,
        actor_username="sal_test",
    )
    reloaded_freight = order_svc.get_order_detail(freight_order.order_code, actor_role="SAL")
    assert reloaded_freight.snapshot_customer_name == orig_snapshot_name
    assert reloaded_freight.snapshot_phone == orig_snapshot_phone

    # 2. RENTAL from already ACCEPTED quote (SAL-05 -> SAL-06 two-step flow)
    rental_quote, _ = _create_issued_quote_for_service(
        db_session, service_type="RENTAL", sal_user_id=sal_id
    )
    accepted_rental_quote = qsvc.record_feedback(
        rental_quote.quote_code,
        outcome="ACCEPTED",
        contact_channel="PHONE",
        actual_feedback_at=None,
        feedback_content="Khách đồng ý thuê xe",
        version=rental_quote.version,
        actor_user_id=sal_id,
        actor_username="sal_test",
    )
    rental_order = order_svc.confirm_quote_and_create_order(
        accepted_rental_quote.quote_code,
        payment_due_date=due_date,
        quote_version=accepted_rental_quote.version,
        actor_user_id=sal_id,
        actor_username="sal_test",
        actor_role="SAL",
    )
    assert rental_order.status == ServiceOrderStatus.CONFIRMED.value
    assert rental_order.operational_status == RentalStatus.UNASSIGNED.value
    rental_row = db_session.query(RentalRecord).filter(RentalRecord.rental_code == rental_order.operational_record_code).one()
    assert rental_row.status == RentalStatus.UNASSIGNED.value
    assert rental_row.assigned_truck_id is None

    # 3. WAREHOUSE -> WarehouseLot WAITING_RECEIPT + lines BR-10 (stock=0 per BR-11)
    whs_quote, _ = _create_issued_quote_for_service(
        db_session, service_type="WAREHOUSE", sal_user_id=sal_id
    )
    whs_order = order_svc.confirm_quote_and_create_order(
        whs_quote.quote_code,
        payment_due_date=due_date,
        quote_version=whs_quote.version,
        contact_channel="MEETING",
        feedback_content="Chốt trực tiếp tại văn phòng",
        actor_user_id=sal_id,
        actor_username="sal_test",
        actor_role="SAL",
    )
    assert whs_order.status == ServiceOrderStatus.CONFIRMED.value
    assert whs_order.operational_status == WarehouseLotStatus.WAITING_RECEIPT.value
    lot_row = db_session.query(WarehouseLot).filter(WarehouseLot.lot_code == whs_order.operational_record_code).one()
    assert lot_row.status == WarehouseLotStatus.WAITING_RECEIPT.value
    assert len(lot_row.lines) == 2
    assert all(line.current_stock_quantity == 0 for line in lot_row.lines)
    assert [line.counting_unit for line in lot_row.lines] == ["PALLET", "CARTON"]


def test_confirm_quote_atomic_rollback_on_precondition_failure_or_mid_tx_error(
    db_session: Session, seed_test_users, tmp_path: Path, monkeypatch
):
    import pytest
    from src.core.exceptions import BusinessRuleViolationError
    from src.models.customer import CustomerStatus
    from src.models.order_snapshot import OrderCustomerSnapshot
    from src.models.quote import Quote
    from src.models.quote_feedback import QuoteFeedback
    from src.services.customer_service import ConcurrencyConflictError

    monkeypatch.setenv("QUOTE_FEEDBACK_UPLOAD_DIR", str(tmp_path))
    sal_id = seed_test_users["sal"].id
    today_hcm = datetime.now(HCM_TZ).date()
    valid_due = today_hcm + timedelta(days=10)

    order_svc = ServiceOrderService(db_session)
    cust_svc = CustomerService(db_session)

    freight_quote, cust_id = _create_issued_quote_for_service(
        db_session, service_type="FREIGHT", sal_user_id=sal_id
    )

    # 1. Missing FREIGHT consignee -> 400 rollback, quote remains SENT and no evidence saved
    with pytest.raises(BusinessRuleViolationError, match="người nhận hàng"):
        order_svc.confirm_quote_and_create_order(
            freight_quote.quote_code,
            payment_due_date=valid_due,
            quote_version=freight_quote.version,
            contact_channel="EMAIL",
            feedback_content="Xác nhận thiếu người nhận",
            evidence_filename="fail1.png",
            evidence_bytes=PNG_BYTES,
            shipper_name="Kho A",
            shipper_phone="0909111222",
            consignee_name="",
            consignee_phone="",
            actor_user_id=sal_id,
            actor_username="sal_test",
            actor_role="SAL",
        )
    assert list(tmp_path.iterdir()) == []
    assert db_session.query(ServiceOrder).count() == 0
    assert db_session.query(QuoteFeedback).count() == 0
    assert db_session.query(Quote).filter(Quote.quote_code == freight_quote.quote_code).one().status == "SENT"

    # 2. Past payment_due_date -> 400 clean rejection
    with pytest.raises(BusinessRuleViolationError, match="Ngày đến hạn thanh toán"):
        order_svc.confirm_quote_and_create_order(
            freight_quote.quote_code,
            payment_due_date=today_hcm - timedelta(days=1),
            quote_version=freight_quote.version,
            contact_channel="EMAIL",
            feedback_content="Hạn thu quá khứ",
            shipper_name="Kho A",
            shipper_phone="0909111222",
            consignee_name="Kho B",
            consignee_phone="0909333444",
            actor_user_id=sal_id,
            actor_username="sal_test",
            actor_role="SAL",
        )
    assert db_session.query(ServiceOrder).count() == 0

    # 3. Simulated mid-transaction crash after SENT -> ACCEPTED & file write using real SQLite file DB -> NFR-05 true rollback
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from src.core.database import Base
    from src.core.security import hash_password
    from src.models.user import User

    acid_engine = create_engine(
        f"sqlite:///{tmp_path / 'acid_test.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=acid_engine)
    AcidSession = sessionmaker(autocommit=False, autoflush=False, bind=acid_engine)

    with AcidSession() as s1:
        sal_u = User(username="sal_acid", password_hash=hash_password("pass123"), full_name="SAL", role="SAL", is_active=True)
        s1.add(sal_u)
        s1.commit()
        s1.refresh(sal_u)
        acid_quote, _ = _create_issued_quote_for_service(
            s1, service_type="FREIGHT", sal_user_id=sal_u.id, sal_username="sal_acid"
        )
        acid_sal_id = sal_u.id

    with AcidSession() as s2:
        acid_order_svc = ServiceOrderService(s2)

        def _boom(*args, **kwargs):
            raise RuntimeError("Simulated DB crash creating operational Trip")

        monkeypatch.setattr(acid_order_svc.order_repo, "transition_request_confirmed_with_version_lock", _boom)
        with pytest.raises(RuntimeError, match="Simulated DB crash"):
            acid_order_svc.confirm_quote_and_create_order(
                acid_quote.quote_code,
                payment_due_date=valid_due,
                quote_version=acid_quote.version,
                contact_channel="EMAIL",
                feedback_content="Giao dịch crash giữa chừng",
                evidence_filename="crash.png",
                evidence_bytes=PNG_BYTES,
                shipper_name="Kho A",
                shipper_phone="0909111222",
                consignee_name="Kho B",
                consignee_phone="0909333444",
                actor_user_id=acid_sal_id,
                actor_username="sal_acid",
                actor_role="SAL",
            )
        monkeypatch.undo()

    with AcidSession() as s3:
        assert [p.name for p in tmp_path.iterdir() if p.suffix == ".png"] == []
        assert s3.query(ServiceOrder).count() == 0
        assert s3.query(OrderCustomerSnapshot).count() == 0
        assert s3.query(QuoteFeedback).count() == 0
        assert s3.query(Quote).filter(Quote.quote_code == acid_quote.quote_code).one().status == "SENT"

    # 3b. Concurrency barrier on same SQLite DB: 2 simultaneous workers confirming same quote -> at most 1 order (BR-05)
    from concurrent.futures import ThreadPoolExecutor

    def _confirm_worker(idx: int) -> str:
        with AcidSession() as ws:
            svc = ServiceOrderService(ws)
            try:
                res = svc.confirm_quote_and_create_order(
                    acid_quote.quote_code,
                    payment_due_date=valid_due,
                    quote_version=acid_quote.version,
                    contact_channel="EMAIL",
                    feedback_content=f"Worker {idx}",
                    shipper_name="Kho A",
                    shipper_phone="0909111222",
                    consignee_name="Kho B",
                    consignee_phone="0909333444",
                    actor_user_id=acid_sal_id,
                    actor_username="sal_acid",
                    actor_role="SAL",
                )
                return f"OK:{res.order_code}:{res.idempotent_replay}"
            except ConcurrencyConflictError:
                return "CONFLICT"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(_confirm_worker, [1, 2]))

    assert any(o.startswith("OK:ORD-") for o in outcomes)
    with AcidSession() as s4:
        assert s4.query(ServiceOrder).count() == 1
        assert s4.query(Trip).count() == 1
    acid_engine.dispose()

    # 4. Deactivate customer -> blocked from creating order
    cust_svc.change_status(
        cust_id,
        CustomerStatus.INACTIVE.value,
        "Tạm ngưng",
        actor_user_id=sal_id,
        actor_username="sal_test",
    )
    with pytest.raises(BusinessRuleViolationError, match="INACTIVE"):
        order_svc.confirm_quote_and_create_order(
            freight_quote.quote_code,
            payment_due_date=valid_due,
            quote_version=freight_quote.version,
            contact_channel="EMAIL",
            feedback_content="Khách bị ngưng",
            shipper_name="Kho A",
            shipper_phone="0909111222",
            consignee_name="Kho B",
            consignee_phone="0909333444",
            actor_user_id=sal_id,
            actor_username="sal_test",
            actor_role="SAL",
        )
    # Restore ACTIVE and verify BR-05 idempotency + stale-version race protection
    cust_svc.change_status(
        cust_id,
        CustomerStatus.ACTIVE.value,
        "Kích hoạt lại",
        actor_user_id=sal_id,
        actor_username="sal_test",
    )

    first_order = order_svc.confirm_quote_and_create_order(
        freight_quote.quote_code,
        payment_due_date=valid_due,
        quote_version=freight_quote.version,
        contact_channel="EMAIL",
        feedback_content="Xác nhận thành công",
        shipper_name="Kho A",
        shipper_phone="0909111222",
        consignee_name="Kho B",
        consignee_phone="0909333444",
        actor_user_id=sal_id,
        actor_username="sal_test",
        actor_role="SAL",
    )
    assert first_order.idempotent_replay is False

    # Replay same confirmation -> returns existing order without creating a 2nd row (BR-05)
    replay_order = order_svc.confirm_quote_and_create_order(
        freight_quote.quote_code,
        payment_due_date=valid_due,
        quote_version=freight_quote.version,
        contact_channel="EMAIL",
        feedback_content="Xác nhận thành công",
        shipper_name="Kho A",
        shipper_phone="0909111222",
        consignee_name="Kho B",
        consignee_phone="0909333444",
        actor_user_id=sal_id,
        actor_username="sal_test",
        actor_role="SAL",
    )
    assert replay_order.idempotent_replay is True
    assert replay_order.order_code == first_order.order_code
    assert db_session.query(ServiceOrder).filter(ServiceOrder.order_code == first_order.order_code).count() == 1

    # Expired SENT quote blocked by BR-04
    rental_quote, _ = _create_issued_quote_for_service(
        db_session, service_type="RENTAL", sal_user_id=sal_id
    )
    q_row = db_session.query(Quote).filter(Quote.quote_code == rental_quote.quote_code).one()
    q_row.valid_until = today_hcm - timedelta(days=1)
    db_session.commit()
    with pytest.raises(BusinessRuleViolationError, match="quá hạn hiệu lực"):
        order_svc.confirm_quote_and_create_order(
            rental_quote.quote_code,
            payment_due_date=valid_due,
            quote_version=rental_quote.version,
            contact_channel="EMAIL",
            feedback_content="Chấp thuận muộn",
            actor_user_id=sal_id,
            actor_username="sal_test",
            actor_role="SAL",
        )
    # Concurrency conflict when quote_version is stale on unconfirmed quote
    whs_quote, _ = _create_issued_quote_for_service(
        db_session, service_type="WAREHOUSE", sal_user_id=sal_id
    )
    with pytest.raises(ConcurrencyConflictError):
        order_svc.confirm_quote_and_create_order(
            whs_quote.quote_code,
            payment_due_date=valid_due,
            quote_version=whs_quote.version + 99,
            contact_channel="EMAIL",
            feedback_content="Stale version",
            actor_user_id=sal_id,
            actor_username="sal_test",
            actor_role="SAL",
        )
