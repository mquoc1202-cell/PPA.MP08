from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.models.booking import BookingStatus, ResourceBooking, ResourceType, ServiceType
from src.models.rental_audit import RentalAuditAction, RentalAuditLog
from src.models.rental_record import RentalStatus
from src.models.service_order import ServiceOrderStatus
from src.models.truck import TruckStatus
from src.schemas.rental import RentalAvailabilityQuery, RentalReserveRequest
from src.services.rental_reservation_service import RentalReservationService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_local(hours: int) -> datetime:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).replace(tzinfo=None, second=0, microsecond=0)


def test_dsp_search_available_trucks_and_reserve_rental_atomically(
    db_session: Session, seed_test_users, rental_reservation_factory
):
    dsp = seed_test_users["dsp"]
    detail, order_row, rental = rental_reservation_factory["create_rental"]()

    t_match = rental_reservation_factory["create_truck"](
        plate_number="51C-35001", truck_type="Xe tải thùng 3.5T", capacity_kg=3500, status=TruckStatus.ACTIVE.value
    )
    t_heavy = rental_reservation_factory["create_truck"](
        plate_number="51C-80001", truck_type="Xe tải nặng 8T", capacity_kg=8000, status=TruckStatus.ACTIVE.value
    )
    rental_reservation_factory["create_truck"](
        plate_number="51C-20001", truck_type="Xe tải nhẹ 2T", capacity_kg=2000, status=TruckStatus.ACTIVE.value
    )

    svc = RentalReservationService(db_session)

    # List & Detail readable by DSP
    items, total = svc.list_rentals(status="UNASSIGNED", search=rental.rental_code, actor_role="DSP")
    assert total == 1
    assert items[0].rental_code == rental.rental_code

    r_detail = svc.get_rental_detail(rental.rental_code, actor_role="DSP")
    assert r_detail.status == RentalStatus.UNASSIGNED.value
    assert r_detail.can_reserve is True

    start_local = _future_local(30)
    end_local = _future_local(60)
    available = svc.search_available_trucks(
        rental.rental_code,
        RentalAvailabilityQuery(
            truck_type="3.5T",
            min_capacity_kg=3000,
            start_time=start_local,
            end_time=end_local,
        ),
        actor_role="DSP",
    )
    assert [t.id for t in available] == [t_match.id]

    available_all = svc.search_available_trucks(
        rental.rental_code,
        RentalAvailabilityQuery(min_capacity_kg=3000, start_time=start_local, end_time=end_local),
        actor_role="DSP",
    )
    assert {t.id for t in available_all} == {t_match.id, t_heavy.id}

    reserved = svc.reserve_vehicle(
        rental.rental_code,
        RentalReserveRequest(
            truck_id=t_match.id,
            start_time=start_local,
            end_time=end_local,
            notes="Đã kiểm tra xe sạch sẽ sẵn sàng giao",
            version=r_detail.version,
        ),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert reserved.status == RentalStatus.RESERVED.value
    assert reserved.assigned_truck_id == t_match.id
    assert reserved.assigned_truck_plate == "51C-35001"
    assert reserved.reserved_by_username == dsp.username
    assert reserved.can_reserve is False
    assert reserved.version == r_detail.version + 1

    # Shared ResourceBooking created for TRUCK (RENTAL) with zero DRIVER bookings
    bookings = (
        db_session.query(ResourceBooking)
        .filter(ResourceBooking.reference_code == rental.rental_code)
        .all()
    )
    assert len(bookings) == 1
    assert bookings[0].resource_type == ResourceType.TRUCK.value
    assert bookings[0].resource_id == t_match.id
    assert bookings[0].service_type == ServiceType.RENTAL.value
    assert bookings[0].status == BookingStatus.CONFIRMED.value

    # Order stays CONFIRMED while operational_status becomes RESERVED; price untouched
    db_session.refresh(order_row)
    assert order_row.status == ServiceOrderStatus.CONFIRMED.value
    assert order_row.operational_status == RentalStatus.RESERVED.value
    assert order_row.locked_amount_vnd == detail.locked_amount_vnd

    # BR-17 Audit Log persisted
    audits = (
        db_session.query(RentalAuditLog)
        .filter(RentalAuditLog.rental_record_id == rental.id)
        .all()
    )
    assert len(audits) == 1
    assert audits[0].action == RentalAuditAction.RESERVE_CREATED.value
    assert audits[0].previous_status == RentalStatus.UNASSIGNED.value
    assert audits[0].new_status == RentalStatus.RESERVED.value
    assert audits[0].truck_plate == "51C-35001"


def test_br07_br08_br09_idempotency_and_multithread_concurrency_guard(
    db_session: Session, seed_test_users, rental_reservation_factory, tmp_path
):
    import concurrent.futures
    import pytest
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from src.core.database import Base
    from src.core.exceptions import BusinessRuleViolationError, ConflictError, ScheduleConflictError
    from src.core.seed import seed_demo_customers, seed_public_contents
    from src.models.driver import Driver, DriverStatus
    from src.models.rental_record import RentalRecord
    from src.models.service_order import ServiceOrder
    from src.models.trip import Trip, TripStatus
    from src.models.truck import Truck
    from src.schemas.trip import AssignTripRequest
    from src.services.dispatch_service import DispatchService

    dsp = seed_test_users["dsp"]
    svc = RentalReservationService(db_session)
    _, _, rental1 = rental_reservation_factory["create_rental"]()
    _, _, rental2 = rental_reservation_factory["create_rental"]()

    t_maint = rental_reservation_factory["create_truck"](
        plate_number="51C-MAINT1", truck_type="Xe tải 3.5T", capacity_kg=3500, status=TruckStatus.MAINTENANCE.value
    )
    t_inact = rental_reservation_factory["create_truck"](
        plate_number="51C-INACT1", truck_type="Xe tải 3.5T", capacity_kg=3500, status=TruckStatus.INACTIVE.value
    )
    t_small = rental_reservation_factory["create_truck"](
        plate_number="51C-SMALL1", truck_type="Xe tải 1.5T", capacity_kg=1500, status=TruckStatus.ACTIVE.value
    )
    t_freight_busy = rental_reservation_factory["create_truck"](
        plate_number="51C-FRT01", truck_type="Xe tải 3.5T", capacity_kg=3500, status=TruckStatus.ACTIVE.value
    )
    t_overdue = rental_reservation_factory["create_truck"](
        plate_number="51C-OVD01", truck_type="Xe tải 3.5T", capacity_kg=3500, status=TruckStatus.ACTIVE.value
    )
    t_clean = rental_reservation_factory["create_truck"](
        plate_number="51C-CLN01", truck_type="Xe tải 3.5T", capacity_kg=3500, status=TruckStatus.ACTIVE.value
    )

    start_local = _future_local(40)
    end_local = _future_local(70)
    start_utc = svc._to_utc_naive(start_local)
    end_utc = svc._to_utc_naive(end_local)

    # Create an ASSIGNED FREIGHT trip overlapping [40h, 70h) on t_freight_busy
    drv = Driver(driver_code="DRV-RNT-1", full_name="Tài xế Freight", phone_number="0919000001", status=DriverStatus.ACTIVE.value)
    db_session.add(drv)
    db_session.flush()
    trip = Trip(
        reference_code="TRP-OVERLAP-01",
        sender_name="S1",
        sender_phone="0901111111",
        pickup_address="P1",
        delivery_address="D1",
        cargo_type="Hàng",
        cargo_weight_kg=1000,
        status=TripStatus.UNASSIGNED.value,
    )
    db_session.add(trip)
    db_session.commit()
    DispatchService(db_session).assign_trip(
        trip.id,
        AssignTripRequest(truck_id=t_freight_busy.id, driver_id=drv.id, start_time=start_utc, end_time=end_utc),
    )

    # Create an overdue IN_PROGRESS booking on t_overdue whose scheduled end already elapsed (BR-09)
    past_start = svc._now_utc() - timedelta(hours=10)
    past_end = svc._now_utc() - timedelta(hours=2)
    db_session.add(
        ResourceBooking(
            resource_type=ResourceType.TRUCK.value,
            resource_id=t_overdue.id,
            reference_code="RNT-OVERDUE-99",
            service_type=ServiceType.RENTAL.value,
            start_time=past_start,
            end_time=past_end,
            status=BookingStatus.IN_PROGRESS.value,
        )
    )
    db_session.commit()

    # Search with min_capacity_kg=3000 must ONLY return t_clean
    avail = svc.search_available_trucks(
        rental1.rental_code,
        RentalAvailabilityQuery(min_capacity_kg=3000, start_time=start_local, end_time=end_local),
        actor_role="DSP",
    )
    avail_ids = {t.id for t in avail}
    assert t_maint.id not in avail_ids
    assert t_inact.id not in avail_ids
    assert t_small.id not in avail_ids
    assert t_freight_busy.id not in avail_ids
    assert t_overdue.id not in avail_ids
    assert t_clean.id in avail_ids

    # Direct reserve attempts rejected properly:
    with pytest.raises(BusinessRuleViolationError, match="BR-08"):
        svc.reserve_vehicle(
            rental1.rental_code,
            RentalReserveRequest(truck_id=t_maint.id, start_time=start_local, end_time=end_local, version=rental1.version),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )
    with pytest.raises(ScheduleConflictError, match="BR-09") as ovd_exc:
        svc.reserve_vehicle(
            rental1.rental_code,
            RentalReserveRequest(truck_id=t_overdue.id, start_time=start_local, end_time=end_local, version=rental1.version),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )
    assert ovd_exc.value.conflicting_bookings[0]["reference_code"] == "RNT-OVERDUE-99"

    with pytest.raises(ScheduleConflictError, match="BR-07") as frt_exc:
        svc.reserve_vehicle(
            rental1.rental_code,
            RentalReserveRequest(truck_id=t_freight_busy.id, start_time=start_local, end_time=end_local, version=rental1.version),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )
    assert frt_exc.value.conflicting_bookings[0]["service_type"] == "FREIGHT"

    # Past start_time rejected (Section 5); end <= start rejected (BR-07)
    with pytest.raises(BusinessRuleViolationError):
        svc.reserve_vehicle(
            rental1.rental_code,
            RentalReserveRequest(truck_id=t_clean.id, start_time=_future_local(-2), end_time=end_local, version=rental1.version),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )
    with pytest.raises(BusinessRuleViolationError):
        svc.reserve_vehicle(
            rental1.rental_code,
            RentalReserveRequest(truck_id=t_clean.id, start_time=end_local, end_time=start_local, version=rental1.version),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # Boundary touching [end_A == start_B]: t_freight_busy free starting exactly at end_local!
    touching_end = _future_local(90)
    reserved_touch = svc.reserve_vehicle(
        rental1.rental_code,
        RentalReserveRequest(truck_id=t_freight_busy.id, start_time=end_local, end_time=touching_end, version=rental1.version),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert reserved_touch.status == RentalStatus.RESERVED.value

    # Idempotent replay on rental1 returns replay=True without creating 2nd booking
    replay = svc.reserve_vehicle(
        rental1.rental_code,
        RentalReserveRequest(truck_id=t_freight_busy.id, start_time=end_local, end_time=touching_end, version=rental1.version),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert replay.idempotent_replay is True
    assert db_session.query(ResourceBooking).filter(ResourceBooking.reference_code == rental1.rental_code).count() == 1

    # Overlap with rental1 on t_freight_busy blocks rental2 (409 ScheduleConflictError)
    with pytest.raises(ScheduleConflictError) as rnt_exc:
        svc.reserve_vehicle(
            rental2.rental_code,
            RentalReserveRequest(truck_id=t_freight_busy.id, start_time=_future_local(75), end_time=_future_local(85), version=rental2.version),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )
    assert rnt_exc.value.conflicting_bookings[0]["reference_code"] == rental1.rental_code

    # True multi-threaded ThreadPoolExecutor concurrency test on file-backed SQLite DB
    db_file = tmp_path / "rnt_concurrency.db"
    conc_engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=conc_engine)
    ConcSession = sessionmaker(autocommit=False, autoflush=False, bind=conc_engine)

    with ConcSession() as s0:
        from datetime import date
        from decimal import Decimal
        from src.core.security import hash_password
        from src.models.customer import Customer
        from src.models.user import User
        from src.schemas.quote import QuoteLineInput
        from src.services.quote_service import QuoteService
        from src.services.sales_intake_service import ServiceRequestIntakeService
        from src.services.service_order_service import ServiceOrderService

        seed_public_contents(s0)
        seed_demo_customers(s0)
        cust = s0.query(Customer).first()
        u_sal = User(username="sal_c", password_hash=hash_password("x"), full_name="SAL C", role="SAL", is_active=True)
        u_dsp = User(username="dsp_c", password_hash=hash_password("x"), full_name="DSP C", role="DSP", is_active=True)
        tr = Truck(plate_number="51C-RACE1", normalized_plate="51CRACE1", truck_type="Xe tải 5T", capacity_kg=5000, status="ACTIVE")
        s0.add_all([u_sal, u_dsp, tr])
        s0.commit()
        s0.refresh(u_sal)
        s0.refresh(u_dsp)
        s0.refresh(tr)

        race_codes = []
        for idx_o in (1, 2):
            intake = ServiceRequestIntakeService(s0)
            sr = intake.create_internal_request(
                {
                    "service_type": "RENTAL",
                    "customer_name": cust.name,
                    "contact_name": "Khách Race",
                    "phone": "0912345678",
                    "customer_id": cust.id,
                    "desired_vehicle_type": "Xe 5T",
                    "expected_start_time": _future_local(20).strftime("%Y-%m-%dT%H:%M"),
                    "expected_end_time": _future_local(60).strftime("%Y-%m-%dT%H:%M"),
                    "rental_purpose": f"Race #{idx_o}",
                },
                actor_user_id=u_sal.id,
                actor_username="sal_c",
            )
            clar = intake.transition_status(
                sr.request_code, target_status="CLARIFYING", reason=None, version=sr.version, actor_user_id=u_sal.id, actor_username="sal_c"
            )
            qs = QuoteService(s0)
            dr = qs.create_draft_quote(
                request_code=clar.request_code,
                scope_summary="Race scope",
                expected_schedule_summary="03/12/2026",
                valid_until=date.today() + timedelta(days=5),
                conditions="Thanh toán đúng hạn",
                internal_notes=None,
                lines=[QuoteLineInput(description="Thuê", unit="Gói", quantity=Decimal("1"), unit_price_vnd=5_000_000)],
                actor_user_id=u_sal.id,
                actor_username="sal_c",
            )
            iss = qs.issue_quote(dr.quote_code, version=dr.version, actor_user_id=u_sal.id, actor_username="sal_c")
            od = ServiceOrderService(s0).confirm_quote_and_create_order(
                iss.quote_code,
                payment_due_date=date.today() + timedelta(days=10),
                quote_version=iss.version,
                feedback_content="Khách đồng ý thuê xe",
                actor_user_id=u_sal.id,
                actor_username="sal_c",
                actor_role="SAL",
            )
            race_codes.append(od.operational_record_code)
        truck_id_race = tr.id
        dsp_id_race = u_dsp.id

    def _worker(r_code: str):
        with ConcSession() as ws:
            try:
                res = RentalReservationService(ws).reserve_vehicle(
                    r_code,
                    RentalReserveRequest(
                        truck_id=truck_id_race,
                        start_time=_future_local(25),
                        end_time=_future_local(45),
                        version=1,
                    ),
                    actor_user_id=dsp_id_race,
                    actor_username="dsp_c",
                    actor_role="DSP",
                )
                return ("OK", res.rental_code)
            except ScheduleConflictError:
                return ("CONFLICT", r_code)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_worker, race_codes[0])
        f2 = pool.submit(_worker, race_codes[1])
        outcomes = [f1.result(), f2.result()]

    assert sorted(o[0] for o in outcomes) == ["CONFLICT", "OK"]
    with ConcSession() as s_chk:
        assert s_chk.query(ResourceBooking).filter(ResourceBooking.resource_id == truck_id_race).count() == 1
        assert s_chk.query(RentalRecord).filter(RentalRecord.status == RentalStatus.RESERVED.value).count() == 1
    conc_engine.dispose()


def test_br05_origin_lock_rnt02_guard_and_nfr01_rbac(
    db_session: Session, seed_test_users, rental_reservation_factory
):
    import pytest
    from src.core.exceptions import BusinessRuleViolationError
    from src.core.security import PermissionDeniedError
    from src.models.service_order import ServiceOrder

    dsp = seed_test_users["dsp"]
    svc = RentalReservationService(db_session)
    detail, order_row, rental = rental_reservation_factory["create_rental"]()
    t1 = rental_reservation_factory["create_truck"](plate_number="51C-ORG01", capacity_kg=3500)
    t2 = rental_reservation_factory["create_truck"](plate_number="51C-ORG02", capacity_kg=5000)
    start_l = _future_local(24)
    end_l = _future_local(48)

    # 1. NFR-01 RBAC: SAL/MGR can read, cannot search available-trucks or reserve; WHS/FIN/ADM cannot read or write
    for r in ("SAL", "MGR"):
        assert svc.get_rental_detail(rental.rental_code, actor_role=r).can_reserve is False
        with pytest.raises(PermissionDeniedError):
            svc.search_available_trucks(rental.rental_code, RentalAvailabilityQuery(start_time=start_l, end_time=end_l), actor_role=r)
        with pytest.raises(PermissionDeniedError):
            svc.reserve_vehicle(rental.rental_code, RentalReserveRequest(truck_id=t1.id, start_time=start_l, end_time=end_l, version=rental.version), actor_user_id=1, actor_username=r.lower(), actor_role=r)

    for r in ("WHS", "FIN", "ADM", None):
        with pytest.raises(PermissionDeniedError):
            svc.list_rentals(actor_role=r)

    # 2. Cannot reserve on CANCELLED or unlinked ServiceOrder (BR-05)
    _, cancel_order, cancel_rental = rental_reservation_factory["create_rental"]()
    cancel_order.status = ServiceOrderStatus.CANCELLED.value
    cancel_rental.status = RentalStatus.CANCELLED.value
    db_session.commit()
    with pytest.raises(BusinessRuleViolationError):
        svc.reserve_vehicle(cancel_rental.rental_code, RentalReserveRequest(truck_id=t1.id, start_time=start_l, end_time=end_l, version=cancel_rental.version), actor_user_id=dsp.id, actor_username=dsp.username, actor_role="DSP")

    # 3. Once RESERVED with t1, trying to overwrite directly with t2 rejects and points to RNT-02
    svc.reserve_vehicle(rental.rental_code, RentalReserveRequest(truck_id=t1.id, start_time=start_l, end_time=end_l, version=rental.version), actor_user_id=dsp.id, actor_username=dsp.username, actor_role="DSP")
    with pytest.raises(BusinessRuleViolationError, match="RNT-02"):
        svc.reserve_vehicle(rental.rental_code, RentalReserveRequest(truck_id=t2.id, start_time=start_l, end_time=end_l, version=rental.version + 1), actor_user_id=dsp.id, actor_username=dsp.username, actor_role="DSP")

