from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.models.booking import BookingStatus, ResourceBooking
from src.models.rental_audit import RentalAuditAction, RentalAuditLog
from src.models.rental_record import RentalStatus
from src.models.service_order import ServiceOrderStatus
from src.models.truck import TruckStatus
from src.schemas.rental import (
    RentalAvailabilityQuery,
    RentalModifyReservationRequest,
    RentalReserveRequest,
)
from src.services.rental_reservation_service import RentalReservationService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_local(hours: int) -> datetime:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).replace(tzinfo=None, second=0, microsecond=0)


def test_dsp_modifies_reserved_truck_and_reschedules_same_truck_with_audit(
    db_session: Session, seed_test_users, rental_reservation_factory
):
    dsp = seed_test_users["dsp"]
    detail, order_row, rental = rental_reservation_factory["create_rental"]()
    truck_a = rental_reservation_factory["create_truck"](
        plate_number="51C-MODA1", truck_type="Xe tải 3.5T", capacity_kg=3500, status=TruckStatus.ACTIVE.value
    )
    truck_b = rental_reservation_factory["create_truck"](
        plate_number="51C-MODB1", truck_type="Xe tải 5T", capacity_kg=5000, status=TruckStatus.ACTIVE.value
    )

    svc = RentalReservationService(db_session)
    t1_start = _future_local(24)
    t1_end = _future_local(48)

    r1 = svc.reserve_vehicle(
        rental.rental_code,
        RentalReserveRequest(truck_id=truck_a.id, start_time=t1_start, end_time=t1_end, version=1),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert r1.can_modify_reservation is True
    assert r1.can_release_reservation is True

    # 1. Availability search in mode='modify' includes truck_a (excluding self booking) and truck_b
    avail_mod = svc.search_available_trucks(
        rental.rental_code,
        RentalAvailabilityQuery(start_time=t1_start, end_time=t1_end),
        actor_role="DSP",
        mode="modify",
    )
    assert {t.id for t in avail_mod} == {truck_a.id, truck_b.id}

    # 2. Swap to truck_b + shifted schedule [30h, 60h)
    t2_start = _future_local(30)
    t2_end = _future_local(60)
    mod1 = svc.modify_reservation(
        rental.rental_code,
        RentalModifyReservationRequest(
            truck_id=truck_b.id,
            start_time=t2_start,
            end_time=t2_end,
            reason="Xe A bảo dưỡng đột xuất cần thay bằng xe B tải trọng lớn hơn",
            customer_communication_note="Đã gọi chị Lan SĐT 0912345678 xác nhận đổi sang xe 5T giữ nguyên giá",
            version=r1.version,
        ),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert mod1.status == RentalStatus.RESERVED.value
    assert mod1.assigned_truck_id == truck_b.id
    assert mod1.assigned_truck_plate == "51C-MODB1"
    assert mod1.version == r1.version + 1

    # Old truck_a booking must be CANCELLED; exactly 1 CONFIRMED booking exists on truck_b
    all_bookings = (
        db_session.query(ResourceBooking)
        .filter(ResourceBooking.reference_code == rental.rental_code)
        .order_by(ResourceBooking.id.asc())
        .all()
    )
    assert len(all_bookings) == 2
    assert all_bookings[0].resource_id == truck_a.id and all_bookings[0].status == BookingStatus.CANCELLED.value
    assert all_bookings[1].resource_id == truck_b.id and all_bookings[1].status == BookingStatus.CONFIRMED.value

    # 3. Shift window on SAME truck_b ([36h, 72h)) without self-conflict
    t3_start = _future_local(36)
    t3_end = _future_local(72)
    mod2 = svc.modify_reservation(
        rental.rental_code,
        RentalModifyReservationRequest(
            truck_id=truck_b.id,
            start_time=t3_start,
            end_time=t3_end,
            reason="Khách hàng đề nghị lùi giờ nhận xe thêm 6 giờ",
            customer_communication_note="Khách nhắn qua Zalo thống nhất dời lịch nhận xe",
            version=mod1.version,
        ),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert mod2.assigned_truck_id == truck_b.id
    assert mod2.version == mod1.version + 1
    assert (
        db_session.query(ResourceBooking)
        .filter(
            ResourceBooking.reference_code == rental.rental_code,
            ResourceBooking.status == BookingStatus.CONFIRMED.value,
        )
        .count()
        == 1
    )

    # Order stays CONFIRMED and commercial price untouched
    db_session.refresh(order_row)
    assert order_row.status == ServiceOrderStatus.CONFIRMED.value
    assert order_row.operational_status == RentalStatus.RESERVED.value
    assert order_row.locked_amount_vnd == detail.locked_amount_vnd

    # BR-17 audit trail captures RESERVE_UPDATED + customer_communication_note
    audits = (
        db_session.query(RentalAuditLog)
        .filter(
            RentalAuditLog.rental_record_id == rental.id,
            RentalAuditLog.action == RentalAuditAction.RESERVE_UPDATED.value,
        )
        .all()
    )
    assert len(audits) == 2
    assert any("51C-MODB1" in (a.change_summary or "") for a in audits)
    assert all(a.customer_communication_note for a in audits)


def test_modify_failure_preserves_old_booking_and_release_returns_unassigned_without_cancelling_order(
    db_session: Session, seed_test_users, rental_reservation_factory, tmp_path
):
    import concurrent.futures
    import pytest
    from decimal import Decimal
    from datetime import date
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from src.core.database import Base
    from src.core.exceptions import BusinessRuleViolationError, ScheduleConflictError
    from src.core.seed import seed_demo_customers, seed_public_contents
    from src.core.security import hash_password
    from src.models.booking import ResourceType, ServiceType
    from src.models.customer import Customer
    from src.models.driver import Driver, DriverStatus
    from src.models.trip import Trip, TripStatus
    from src.models.truck import Truck
    from src.models.user import User
    from src.schemas.quote import QuoteLineInput
    from src.schemas.rental import RentalReleaseReservationRequest
    from src.schemas.trip import AssignTripRequest
    from src.services.dispatch_service import DispatchService
    from src.services.quote_service import QuoteService
    from src.services.sales_intake_service import ServiceRequestIntakeService
    from src.services.service_order_service import ServiceOrderService

    dsp = seed_test_users["dsp"]
    svc = RentalReservationService(db_session)
    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck_a = rental_reservation_factory["create_truck"](plate_number="51C-KEEP1", capacity_kg=3500)
    truck_maint = rental_reservation_factory["create_truck"](
        plate_number="51C-FAILM", capacity_kg=3500, status=TruckStatus.MAINTENANCE.value
    )
    truck_frt = rental_reservation_factory["create_truck"](plate_number="51C-FAILF", capacity_kg=5000)
    truck_ovd = rental_reservation_factory["create_truck"](plate_number="51C-FAILO", capacity_kg=5000)

    t_s = _future_local(24)
    t_e = _future_local(48)
    r1 = svc.reserve_vehicle(
        rental.rental_code,
        RentalReserveRequest(truck_id=truck_a.id, start_time=t_s, end_time=t_e, version=1),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )

    # Set up conflicting FREIGHT trip & IN_PROGRESS overdue booking
    drv = Driver(driver_code="DRV-M02", full_name="Tài xế M02", phone_number="0918000002", status=DriverStatus.ACTIVE.value)
    db_session.add(drv)
    db_session.flush()
    trip = Trip(
        reference_code="TRP-MOD-CONFLICT",
        sender_name="S",
        sender_phone="0901112223",
        pickup_address="P",
        delivery_address="D",
        cargo_type="Hàng",
        cargo_weight_kg=1000,
        status=TripStatus.UNASSIGNED.value,
    )
    db_session.add(trip)
    db_session.commit()
    DispatchService(db_session).assign_trip(
        trip.id,
        AssignTripRequest(truck_id=truck_frt.id, driver_id=drv.id, start_time=svc._to_utc_naive(t_s), end_time=svc._to_utc_naive(t_e)),
    )
    db_session.add(
        ResourceBooking(
            resource_type=ResourceType.TRUCK.value,
            resource_id=truck_ovd.id,
            reference_code="RNT-OVD-M2",
            service_type=ServiceType.RENTAL.value,
            start_time=svc._now_utc() - timedelta(hours=8),
            end_time=svc._now_utc() - timedelta(hours=1),
            status=BookingStatus.IN_PROGRESS.value,
        )
    )
    db_session.commit()

    # 1. Failed modifies MUST preserve truck_a booking intact
    for bad_truck, exc_cls in (
        (truck_maint.id, BusinessRuleViolationError),
        (truck_frt.id, ScheduleConflictError),
        (truck_ovd.id, ScheduleConflictError),
    ):
        with pytest.raises(exc_cls):
            svc.modify_reservation(
                rental.rental_code,
                RentalModifyReservationRequest(
                    truck_id=bad_truck,
                    start_time=t_s,
                    end_time=t_e,
                    reason="Thử đổi sang xe lỗi",
                    customer_communication_note="Trao đổi thử đổi sang xe lỗi",
                    version=r1.version,
                ),
                actor_user_id=dsp.id,
                actor_username=dsp.username,
                actor_role="DSP",
            )
        reloaded = svc.get_rental_detail(rental.rental_code, actor_role="DSP")
        assert reloaded.status == RentalStatus.RESERVED.value
        assert reloaded.assigned_truck_id == truck_a.id
        assert (
            db_session.query(ResourceBooking)
            .filter(
                ResourceBooking.reference_code == rental.rental_code,
                ResourceBooking.resource_id == truck_a.id,
                ResourceBooking.status == BookingStatus.CONFIRMED.value,
            )
            .count()
            == 1
        )

    # 2. Release reservation -> UNASSIGNED, booking CANCELLED, ServiceOrder CONFIRMED untouched, can re-reserve via RNT-01
    released = svc.release_reservation(
        rental.rental_code,
        RentalReleaseReservationRequest(
            reason="Khách tạm hoãn nhận xe chưa chốt ngày mới",
            customer_communication_note="Đã thống nhất với chị Lan giải phóng giữ xe trước",
            version=r1.version,
        ),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert released.status == RentalStatus.UNASSIGNED.value
    assert released.assigned_truck_id is None
    assert released.can_reserve is True
    assert (
        db_session.query(ResourceBooking)
        .filter(
            ResourceBooking.reference_code == rental.rental_code,
            ResourceBooking.status == BookingStatus.CONFIRMED.value,
        )
        .count()
        == 0
    )
    db_session.refresh(order_row)
    assert order_row.status == ServiceOrderStatus.CONFIRMED.value
    assert order_row.operational_status == RentalStatus.UNASSIGNED.value

    rel_audits = (
        db_session.query(RentalAuditLog)
        .filter(
            RentalAuditLog.rental_record_id == rental.id,
            RentalAuditLog.action == RentalAuditAction.RESERVE_RELEASED.value,
        )
        .all()
    )
    assert len(rel_audits) == 1
    assert "giải phóng giữ xe" in (rel_audits[0].customer_communication_note or "")

    # 3. Concurrent race: modify R1 -> target_truck vs reserve R2 -> target_truck
    db_file = tmp_path / "rnt02_conc.db"
    conc_engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=conc_engine)
    ConcSession = sessionmaker(autocommit=False, autoflush=False, bind=conc_engine)

    with ConcSession() as s0:
        seed_public_contents(s0)
        seed_demo_customers(s0)
        cust = s0.query(Customer).first()
        u_sal = User(username="sal_m2", password_hash=hash_password("x"), full_name="SAL M2", role="SAL", is_active=True)
        u_dsp = User(username="dsp_m2", password_hash=hash_password("x"), full_name="DSP M2", role="DSP", is_active=True)
        tr1 = Truck(plate_number="51C-R2A", normalized_plate="51CR2A", truck_type="5T", capacity_kg=5000, status="ACTIVE")
        tr_target = Truck(plate_number="51C-R2B", normalized_plate="51CR2B", truck_type="5T", capacity_kg=5000, status="ACTIVE")
        s0.add_all([u_sal, u_dsp, tr1, tr_target])
        s0.commit()
        s0.refresh(u_sal)
        s0.refresh(u_dsp)
        s0.refresh(tr1)
        s0.refresh(tr_target)

        codes = []
        for idx in (1, 2):
            intake = ServiceRequestIntakeService(s0)
            sr = intake.create_internal_request(
                {
                    "service_type": "RENTAL",
                    "customer_name": cust.name,
                    "contact_name": "K",
                    "phone": "0912345678",
                    "customer_id": cust.id,
                    "desired_vehicle_type": "5T",
                    "expected_start_time": _future_local(20).strftime("%Y-%m-%dT%H:%M"),
                    "expected_end_time": _future_local(60).strftime("%Y-%m-%dT%H:%M"),
                    "rental_purpose": f"Race #{idx}",
                },
                actor_user_id=u_sal.id,
                actor_username="sal_m2",
            )
            clar = intake.transition_status(sr.request_code, target_status="CLARIFYING", reason=None, version=sr.version, actor_user_id=u_sal.id, actor_username="sal_m2")
            qs = QuoteService(s0)
            dr = qs.create_draft_quote(
                request_code=clar.request_code,
                scope_summary="Scope race",
                expected_schedule_summary="03/12/2026",
                valid_until=date.today() + timedelta(days=5),
                conditions="Điều kiện đầy đủ",
                internal_notes=None,
                lines=[QuoteLineInput(description="Thuê", unit="Gói", quantity=Decimal("1"), unit_price_vnd=5_000_000)],
                actor_user_id=u_sal.id,
                actor_username="sal_m2",
            )
            iss = qs.issue_quote(dr.quote_code, version=dr.version, actor_user_id=u_sal.id, actor_username="sal_m2")
            od = ServiceOrderService(s0).confirm_quote_and_create_order(
                iss.quote_code,
                payment_due_date=date.today() + timedelta(days=10),
                quote_version=iss.version,
                feedback_content="Chốt đơn race",
                actor_user_id=u_sal.id,
                actor_username="sal_m2",
                actor_role="SAL",
            )
            codes.append(od.operational_record_code)

        # Pre-reserve code[0] onto tr1
        RentalReservationService(s0).reserve_vehicle(
            codes[0],
            RentalReserveRequest(truck_id=tr1.id, start_time=_future_local(24), end_time=_future_local(48), version=1),
            actor_user_id=u_dsp.id,
            actor_username="dsp_m2",
            actor_role="DSP",
        )
        tr1_id = tr1.id
        tr_target_id = tr_target.id
        dsp_id = u_dsp.id

    def _w_modify():
        with ConcSession() as ws:
            try:
                RentalReservationService(ws).modify_reservation(
                    codes[0],
                    RentalModifyReservationRequest(
                        truck_id=tr_target_id,
                        start_time=_future_local(26),
                        end_time=_future_local(50),
                        reason="Đua đổi sang tr_target",
                        customer_communication_note="Thống nhất đổi xe",
                        version=2,
                    ),
                    actor_user_id=dsp_id,
                    actor_username="dsp_m2",
                    actor_role="DSP",
                )
                return "MOD_OK"
            except ScheduleConflictError:
                return "MOD_CONFLICT"

    def _w_reserve():
        with ConcSession() as ws:
            try:
                RentalReservationService(ws).reserve_vehicle(
                    codes[1],
                    RentalReserveRequest(truck_id=tr_target_id, start_time=_future_local(26), end_time=_future_local(50), version=1),
                    actor_user_id=dsp_id,
                    actor_username="dsp_m2",
                    actor_role="DSP",
                )
                return "RES_OK"
            except ScheduleConflictError:
                return "RES_CONFLICT"

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = sorted([pool.submit(_w_modify).result(), pool.submit(_w_reserve).result()])

    assert outcomes in (["MOD_CONFLICT", "RES_OK"], ["MOD_OK", "RES_CONFLICT"])
    with ConcSession() as s_chk:
        assert s_chk.query(ResourceBooking).filter(ResourceBooking.resource_id == tr_target_id, ResourceBooking.status == BookingStatus.CONFIRMED.value).count() == 1
        if "MOD_CONFLICT" in outcomes:
            # Verify R1 STILL kept its original tr1 booking untouched!
            assert (
                s_chk.query(ResourceBooking)
                .filter(
                    ResourceBooking.reference_code == codes[0],
                    ResourceBooking.resource_id == tr1_id,
                    ResourceBooking.status == BookingStatus.CONFIRMED.value,
                )
                .count()
                == 1
            )
    conc_engine.dispose()


def test_pre_handover_locks_validation_price_immutability_and_dsp_rbac(
    db_session: Session, seed_test_users, rental_reservation_factory
):
    from decimal import Decimal
    import pytest
    from src.core.exceptions import BusinessRuleViolationError, PermissionDeniedError
    from src.models.rental_record import RentalRecord
    from src.schemas.rental import RentalModifyReservationRequest, RentalReleaseReservationRequest

    dsp = seed_test_users["dsp"]
    detail, order_row, rental = rental_reservation_factory["create_rental"]()
    truck_a = rental_reservation_factory["create_truck"](plate_number="51C-US3A", capacity_kg=3500)
    truck_b = rental_reservation_factory["create_truck"](plate_number="51C-US3B", capacity_kg=5000)

    svc = RentalReservationService(db_session)
    t_s = _future_local(24)
    t_e = _future_local(48)

    # 1. Cannot modify or release when RentalRecord is still UNASSIGNED
    unassigned_detail = svc.get_rental_detail(rental.rental_code, actor_role="DSP")
    assert unassigned_detail.can_modify_reservation is False
    assert unassigned_detail.can_release_reservation is False
    with pytest.raises(BusinessRuleViolationError):
        svc.modify_reservation(
            rental.rental_code,
            RentalModifyReservationRequest(
                truck_id=truck_a.id,
                start_time=t_s,
                end_time=t_e,
                reason="Thử đổi khi chưa giữ xe",
                customer_communication_note="Trao đổi thử khi UNASSIGNED",
                version=rental.version,
            ),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )
    with pytest.raises(BusinessRuleViolationError):
        svc.release_reservation(
            rental.rental_code,
            RentalReleaseReservationRequest(
                reason="Thử bỏ giữ khi chưa giữ xe",
                customer_communication_note="Trao đổi thử khi UNASSIGNED",
                version=rental.version,
            ),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # Reserve to reach RESERVED
    r1 = svc.reserve_vehicle(
        rental.rental_code,
        RentalReserveRequest(truck_id=truck_a.id, start_time=t_s, end_time=t_e, version=1),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    original_locked_amount = Decimal(order_row.locked_amount_vnd)

    # 2. RBAC: non-DSP roles cannot modify or release
    for role in ("SAL", "MGR", "WHS", "FIN", "ADM"):
        actor = seed_test_users[role.lower()]
        with pytest.raises(PermissionDeniedError):
            svc.modify_reservation(
                rental.rental_code,
                RentalModifyReservationRequest(
                    truck_id=truck_b.id,
                    start_time=t_s,
                    end_time=t_e,
                    reason="Không có quyền đổi",
                    customer_communication_note="Không có quyền trao đổi",
                    version=r1.version,
                ),
                actor_user_id=actor.id,
                actor_username=actor.username,
                actor_role=role,
            )
        with pytest.raises(PermissionDeniedError):
            svc.release_reservation(
                rental.rental_code,
                RentalReleaseReservationRequest(
                    reason="Không có quyền bỏ giữ",
                    customer_communication_note="Không có quyền trao đổi",
                    version=r1.version,
                ),
                actor_user_id=actor.id,
                actor_username=actor.username,
                actor_role=role,
            )

    # 3. NFR-12 blank/short reason or customer_communication_note rejected; no-op rejected; past start rejected
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        RentalModifyReservationRequest(
            truck_id=truck_b.id,
            start_time=t_s,
            end_time=t_e,
            reason="      ",
            customer_communication_note="Đã trao đổi với khách hàng",
            version=r1.version,
        )
    with pytest.raises(ValidationError):
        RentalReleaseReservationRequest(
            reason="Đủ lý do bỏ giữ",
            customer_communication_note="      ",
            version=r1.version,
        )
    with pytest.raises(BusinessRuleViolationError):
        svc.modify_reservation(
            rental.rental_code,
            RentalModifyReservationRequest.model_construct(
                truck_id=truck_b.id,
                start_time=t_s,
                end_time=t_e,
                reason="   ",
                customer_communication_note="Đã trao đổi với khách hàng",
                version=r1.version,
            ),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )
    with pytest.raises(BusinessRuleViolationError):
        svc.release_reservation(
            rental.rental_code,
            RentalReleaseReservationRequest.model_construct(
                reason="Đủ lý do bỏ giữ",
                customer_communication_note=" ",
                version=r1.version,
            ),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )
    with pytest.raises(BusinessRuleViolationError):
        svc.modify_reservation(
            rental.rental_code,
            RentalModifyReservationRequest(
                truck_id=truck_a.id,
                start_time=t_s,
                end_time=t_e,
                reason="Không đổi gì nhưng bấm cập nhật",
                customer_communication_note="Trao đổi thử no-op",
                version=r1.version,
            ),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )
    with pytest.raises(BusinessRuleViolationError):
        svc.modify_reservation(
            rental.rental_code,
            RentalModifyReservationRequest(
                truck_id=truck_b.id,
                start_time=_future_local(-2),
                end_time=_future_local(12),
                reason="Chọn giờ bắt đầu quá khứ",
                customer_communication_note="Trao đổi thử giờ quá khứ",
                version=r1.version,
            ),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # 4. Successful modify keeps ServiceOrder.locked_amount_vnd unchanged
    r2 = svc.modify_reservation(
        rental.rental_code,
        RentalModifyReservationRequest(
            truck_id=truck_b.id,
            start_time=t_s,
            end_time=t_e,
            reason="Đổi sang xe 5T cho đơn giữ chỗ",
            customer_communication_note="Khách đồng ý xe 5T và giữ nguyên đơn giá",
            version=r1.version,
        ),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    db_session.refresh(order_row)
    assert Decimal(order_row.locked_amount_vnd) == original_locked_amount

    # 5. Lock after HANDED_OVER, COMPLETED, and ServiceOrder CANCELLED
    rental_row = db_session.query(RentalRecord).filter(RentalRecord.rental_code == rental.rental_code).first()
    for locked_status in (RentalStatus.HANDED_OVER.value, RentalStatus.COMPLETED.value):
        rental_row.status = locked_status
        db_session.commit()
        d_locked = svc.get_rental_detail(rental.rental_code, actor_role="DSP")
        assert d_locked.can_modify_reservation is False
        assert d_locked.can_release_reservation is False
        with pytest.raises(BusinessRuleViolationError):
            svc.modify_reservation(
                rental.rental_code,
                RentalModifyReservationRequest(
                    truck_id=truck_a.id,
                    start_time=t_s,
                    end_time=t_e,
                    reason="Cố đổi sau khi bàn giao",
                    customer_communication_note="Trao đổi sau bàn giao",
                    version=r2.version,
                ),
                actor_user_id=dsp.id,
                actor_username=dsp.username,
                actor_role="DSP",
            )
        with pytest.raises(BusinessRuleViolationError):
            svc.release_reservation(
                rental.rental_code,
                RentalReleaseReservationRequest(
                    reason="Cố bỏ giữ sau bàn giao",
                    customer_communication_note="Trao đổi sau bàn giao",
                    version=r2.version,
                ),
                actor_user_id=dsp.id,
                actor_username=dsp.username,
                actor_role="DSP",
            )

    rental_row.status = RentalStatus.RESERVED.value
    order_row.status = ServiceOrderStatus.CANCELLED.value
    db_session.commit()
    d_cancelled = svc.get_rental_detail(rental.rental_code, actor_role="DSP")
    assert d_cancelled.can_modify_reservation is False
    with pytest.raises(BusinessRuleViolationError):
        svc.modify_reservation(
            rental.rental_code,
            RentalModifyReservationRequest(
                truck_id=truck_a.id,
                start_time=t_s,
                end_time=t_e,
                reason="Đơn đã hủy rồi",
                customer_communication_note="Thử đổi trên đơn đã hủy",
                version=r2.version,
            ),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )


