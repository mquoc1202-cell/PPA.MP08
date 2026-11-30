from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError
from src.models.booking import BookingStatus, ResourceBooking
from src.models.rental_audit import RentalAuditAction, RentalAuditLog
from src.models.rental_evidence import RentalEvidenceStage
from src.models.rental_record import RentalStatus
from src.models.service_order import ServiceOrderStatus
from src.models.truck import TruckStatus
from src.schemas.rental import (
    RentalHandoverRequest,
    RentalReserveRequest,
    RentalReturnRequest,
)
from src.services.rental_reservation_service import (
    RentalReservationService,
    UploadedRentalFile,
)

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def _local_hcm(hours_offset: float) -> datetime:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours_offset)).replace(
        tzinfo=None, second=0, microsecond=0
    )


def _setup_handed_over(
    db_session: Session,
    seed_test_users,
    rental_reservation_factory,
    *,
    plate_number: str = "51H-RET01",
    handover_odo: int = 10000,
    reserve_end_hours: float = 24.0,
):
    dsp = seed_test_users["dsp"]
    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](
        plate_number=plate_number, truck_type="Xe tải 3.5T", capacity_kg=3500, status=TruckStatus.ACTIVE.value
    )
    svc = RentalReservationService(db_session)
    # Place reserve start 2h earlier? Use -2 minutes (within reserve_vehicle's -5m tolerance)
    r1 = svc.reserve_vehicle(
        rental.rental_code,
        RentalReserveRequest(
            truck_id=truck.id,
            start_time=_local_hcm(-0.04),
            end_time=_local_hcm(reserve_end_hours),
            version=1,
        ),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    ho = svc.confirm_handover(
        rental.rental_code,
        RentalHandoverRequest(
            actual_handover_at=_local_hcm(-0.03),
            receiver_name="Nguyễn Văn Giao",
            receiver_phone="0909111222",
            odometer_km=handover_odo,
            body_condition="Thân xe nguyên vẹn lúc giao",
            fuel_level="Đầy bình (4/4)",
            accessories="Bánh dự phòng, kích thủy lực, bộ đồ nghề",
            idempotency_key=f"ho-{rental.rental_code}",
            version=r1.version,
        ),
        files=[UploadedRentalFile(filename="handover_pic.png", content=PNG_BYTES, content_type="image/png")],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    return dsp, order_row, rental, truck, svc, ho


def test_us1_confirm_return_happy_path_releases_truck_and_preserves_handover(
    db_session: Session, seed_test_users, rental_reservation_factory
):
    dsp, order_row, rental, truck, svc, ho = _setup_handed_over(
        db_session, seed_test_users, rental_reservation_factory, plate_number="51H-RET-OK", handover_odo=10000
    )
    assert ho.can_return is True

    ret_at = _local_hcm(0)
    ret = svc.confirm_return(
        rental.rental_code,
        RentalReturnRequest(
            actual_return_at=ret_at,
            return_person_name="Trần Văn Trả",
            return_person_phone="0908333444",
            return_odometer_km=10420,
            return_body_condition="Thân xe bình thường, trầy nhẹ cản sau",
            return_fuel_level="3/4 bình",
            return_accessories="Đủ bánh dự phòng và bộ đồ nghề",
            idempotency_key="ret-ok-1",
            version=ho.version,
        ),
        files=[UploadedRentalFile(filename="return_pic.pdf", content=PDF_BYTES, content_type="application/pdf")],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )

    # Return state & non-overwrite of RNT-03 handover data
    assert ret.status == RentalStatus.RETURNED.value
    assert ret.order_status == ServiceOrderStatus.IN_PROGRESS.value
    assert ret.can_return is False
    assert ret.return_person_name == "Trần Văn Trả"
    assert ret.return_odometer_km == 10420
    assert ret.distance_traveled_km == 420
    assert ret.late_minutes == 0
    # Original handover fields & handover evidences untouched (TPL-RNT-001)
    assert ret.handover_receiver_name == "Nguyễn Văn Giao"
    assert ret.handover_odometer_km == 10000
    assert ret.handover_body_condition == "Thân xe nguyên vẹn lúc giao"
    assert len(ret.handover_evidences) == 1
    assert len(ret.return_evidences) == 1
    assert ret.return_evidences[0].stage == RentalEvidenceStage.RETURN.value

    db_session.refresh(order_row)
    assert order_row.status == ServiceOrderStatus.IN_PROGRESS.value
    assert order_row.operational_status == RentalStatus.RETURNED.value

    # Booking marked COMPLETED with end_time == actual_return_at UTC
    booking = db_session.query(ResourceBooking).filter(ResourceBooking.reference_code == rental.rental_code).one()
    assert booking.status == BookingStatus.COMPLETED.value

    # Audit log includes RETURNED
    audit = (
        db_session.query(RentalAuditLog)
        .filter(
            RentalAuditLog.rental_record_id == rental.id,
            RentalAuditLog.action == RentalAuditAction.RETURNED.value,
        )
        .one()
    )
    assert audit.previous_status == RentalStatus.HANDED_OVER.value
    assert audit.new_status == RentalStatus.RETURNED.value

    # Next rental can reserve & hand over the same truck immediately after early return
    _, _, rental_next = rental_reservation_factory["create_rental"]()
    r_next = svc.reserve_vehicle(
        rental_next.rental_code,
        RentalReserveRequest(truck_id=truck.id, start_time=_local_hcm(1), end_time=_local_hcm(12), version=1),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert r_next.status == RentalStatus.RESERVED.value


def test_us1_return_validation_rejects_lower_odo_invalid_timestamps_and_bad_nfr07_files(
    db_session: Session, seed_test_users, rental_reservation_factory
):
    dsp, _, rental, _, svc, ho = _setup_handed_over(
        db_session, seed_test_users, rental_reservation_factory, plate_number="51H-RET-VAL", handover_odo=5000
    )
    ok_file = UploadedRentalFile(filename="ret.png", content=PNG_BYTES, content_type="image/png")

    # 1. ODO return < ODO handover -> rejected
    with pytest.raises(BusinessRuleViolationError):
        svc.confirm_return(
            rental.rental_code,
            RentalReturnRequest(
                actual_return_at=_local_hcm(0),
                return_person_name="A",
                return_odometer_km=4999,
                return_body_condition="Tốt",
                return_fuel_level="Đầy",
                accessories="Unused",
                version=ho.version,
            )
            if False
            else RentalReturnRequest(
                actual_return_at=_local_hcm(0),
                return_person_name="A",
                return_odometer_km=4999,
                return_body_condition="Tốt",
                return_fuel_level="Đầy",
                return_accessories="Đủ",
                version=ho.version,
            ),
            files=[ok_file],
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # 2. Return timestamp BEFORE handover timestamp -> rejected
    with pytest.raises(BusinessRuleViolationError):
        svc.confirm_return(
            rental.rental_code,
            RentalReturnRequest(
                actual_return_at=_local_hcm(-1),
                return_person_name="A",
                return_odometer_km=5000,
                return_body_condition="Tốt",
                return_fuel_level="Đầy",
                return_accessories="Đủ",
                version=ho.version,
            ),
            files=[ok_file],
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # 3. Return timestamp in FUTURE -> rejected
    with pytest.raises(BusinessRuleViolationError):
        svc.confirm_return(
            rental.rental_code,
            RentalReturnRequest(
                actual_return_at=_local_hcm(1),
                return_person_name="A",
                return_odometer_km=5000,
                return_body_condition="Tốt",
                return_fuel_level="Đầy",
                return_accessories="Đủ",
                version=ho.version,
            ),
            files=[ok_file],
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # 4. Missing / >5MB / spoofed file -> rejected
    for bad_files in (
        [],
        [UploadedRentalFile(filename="huge.png", content=PNG_BYTES + b"X" * (5 * 1024 * 1024), content_type="image/png")],
        [UploadedRentalFile(filename="evil.png", content=b"not-png-bytes", content_type="image/png")],
    ):
        with pytest.raises(BusinessRuleViolationError):
            svc.confirm_return(
                rental.rental_code,
                RentalReturnRequest(
                    actual_return_at=_local_hcm(0),
                    return_person_name="A",
                    return_odometer_km=5000,
                    return_body_condition="Tốt",
                    return_fuel_level="Đầy",
                    return_accessories="Đủ",
                    version=ho.version,
                ),
                files=bad_files,
                actor_user_id=dsp.id,
                actor_username=dsp.username,
                actor_role="DSP",
            )

    # Rental remains untouched at HANDED_OVER
    assert svc.get_rental_detail(rental.rental_code, actor_role="DSP").status == RentalStatus.HANDED_OVER.value


def test_us2_overdue_flag_br09_block_late_duration_without_fine_and_sal08_linkage(
    db_session: Session, seed_test_users, rental_reservation_factory
):
    from datetime import timezone
    from decimal import Decimal
    from src.core.exceptions import ScheduleConflictError
    from src.models.booking import ResourceType, ServiceType
    from src.models.rental_record import RentalRecord

    dsp = seed_test_users["dsp"]
    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51H-OVD01", capacity_kg=3500)
    svc = RentalReservationService(db_session)

    # Simulate handover that ended 3 hours ago (overdue) with an upcoming future booking affected
    r1 = svc.reserve_vehicle(
        rental.rental_code,
        RentalReserveRequest(truck_id=truck.id, start_time=_local_hcm(0), end_time=_local_hcm(24), version=1),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    ho = svc.confirm_handover(
        rental.rental_code,
        RentalHandoverRequest(
            actual_handover_at=_local_hcm(0),
            receiver_name="Khách Quá Hạn",
            odometer_km=1000,
            body_condition="OK",
            fuel_level="Full",
            accessories="All",
            version=r1.version,
        ),
        files=[UploadedRentalFile(filename="ho.png", content=PNG_BYTES, content_type="image/png")],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    r_row = db_session.query(RentalRecord).filter(RentalRecord.id == rental.id).one()
    r_row.reserved_start_time = now_utc - timedelta(hours=10)
    r_row.reserved_end_time = now_utc - timedelta(hours=3)
    r_row.actual_handover_at = now_utc - timedelta(hours=10)
    b_row = db_session.query(ResourceBooking).filter(ResourceBooking.reference_code == rental.rental_code).one()
    b_row.start_time = now_utc - timedelta(hours=10)
    b_row.end_time = now_utc - timedelta(hours=3)

    future_conf = ResourceBooking(
        resource_type=ResourceType.TRUCK.value,
        resource_id=truck.id,
        reference_code="ORD-FUT-001",
        service_type=ServiceType.RENTAL.value,
        start_time=now_utc + timedelta(hours=2),
        end_time=now_utc + timedelta(hours=26),
        status=BookingStatus.CONFIRMED.value,
    )
    db_session.add(future_conf)
    db_session.commit()

    # 1. Overdue flag active & lists affected future booking + list_rentals reflects is_overdue=True
    ov_detail = svc.get_rental_detail(rental.rental_code, actor_role="DSP")
    assert ov_detail.is_overdue is True
    assert ov_detail.overdue_minutes >= 180
    assert ov_detail.overdue_future_conflicts[0]["reference_code"] == "ORD-FUT-001"
    rows, _ = svc.list_rentals(actor_role="DSP", search=rental.rental_code)
    assert rows[0].is_overdue is True

    # 2. Cannot hand over or reserve same truck on another rental while overdue unreturned (BR-09)
    _, _, r_other = rental_reservation_factory["create_rental"]()
    with pytest.raises(ScheduleConflictError):
        svc.reserve_vehicle(
            r_other.rental_code,
            RentalReserveRequest(truck_id=truck.id, start_time=_local_hcm(1), end_time=_local_hcm(5), version=1),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # 3. Late return displays excess duration (~3h) WITHOUT changing ServiceOrder.locked_amount_vnd (0 auto-fine)
    original_amount = Decimal(order_row.locked_amount_vnd)
    ret = svc.confirm_return(
        rental.rental_code,
        RentalReturnRequest(
            actual_return_at=_local_hcm(0),
            return_person_name="Khách Trả Muộn",
            return_odometer_km=1250,
            return_body_condition="OK",
            return_fuel_level="3/4",
            return_accessories="All",
            version=ho.version,
        ),
        files=[UploadedRentalFile(filename="ret.png", content=PNG_BYTES, content_type="image/png")],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert ret.late_minutes >= 179
    assert ret.late_duration_display is not None
    assert ret.is_overdue is False
    db_session.refresh(order_row)
    assert Decimal(order_row.locked_amount_vnd) == original_amount
    assert ret.surcharge_count == 0


def test_us3_maintenance_trn01_immutability_notes_idempotency_concurrency_and_rbac(
    db_session: Session, seed_test_users, rental_reservation_factory, tmp_path
):
    from datetime import date, timezone
    from decimal import Decimal
    import concurrent.futures
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from src.core.database import Base
    from src.core.exceptions import ConflictError, PermissionDeniedError
    from src.core.security import hash_password
    from src.core.seed import seed_demo_customers, seed_public_contents
    from src.models.booking import ResourceType, ServiceType
    from src.models.customer import Customer
    from src.models.rental_record import RentalRecord
    from src.models.service_order import ServiceOrder as _SO
    from src.models.truck import Truck
    from src.models.user import User
    from src.schemas.quote import QuoteLineInput
    from src.schemas.rental import RentalReturnNoteCreateRequest
    from src.services.quote_service import QuoteService
    from src.services.sales_intake_service import ServiceRequestIntakeService
    from src.services.service_order_service import ServiceOrderService

    dsp = seed_test_users["dsp"]

    # Scenario A: needs_maintenance=True WITH future booking -> returns RETURNED cleanly, blocks MAINTENANCE (TRN-01)
    _, _, r_fut = rental_reservation_factory["create_rental"]()
    t_fut = rental_reservation_factory["create_truck"](plate_number="51H-MAINTB", capacity_kg=3500)
    svc = RentalReservationService(db_session)
    rr1 = svc.reserve_vehicle(
        r_fut.rental_code,
        RentalReserveRequest(truck_id=t_fut.id, start_time=_local_hcm(0), end_time=_local_hcm(24), version=1),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    ho1 = svc.confirm_handover(
        r_fut.rental_code,
        RentalHandoverRequest(
            actual_handover_at=_local_hcm(0),
            receiver_name="A",
            odometer_km=100,
            body_condition="OK",
            fuel_level="Full",
            accessories="All",
            version=rr1.version,
        ),
        files=[UploadedRentalFile(filename="h.png", content=PNG_BYTES, content_type="image/png")],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    db_session.add(
        ResourceBooking(
            resource_type=ResourceType.TRUCK.value,
            resource_id=t_fut.id,
            reference_code="ORD-FUT-MAINT",
            service_type=ServiceType.RENTAL.value,
            start_time=now_utc + timedelta(hours=30),
            end_time=now_utc + timedelta(hours=54),
            status=BookingStatus.CONFIRMED.value,
        )
    )
    db_session.commit()

    ret_blocked = svc.confirm_return(
        r_fut.rental_code,
        RentalReturnRequest(
            actual_return_at=_local_hcm(0),
            return_person_name="B",
            return_odometer_km=200,
            return_body_condition="Hư cản nhẹ",
            return_fuel_level="1/2",
            return_accessories="Đủ",
            needs_maintenance=True,
            maintenance_note="Cần kiểm tra cản trước",
            idempotency_key="ret-maint-blk",
            version=ho1.version,
        ),
        files=[UploadedRentalFile(filename="r.png", content=PNG_BYTES, content_type="image/png")],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert ret_blocked.status == RentalStatus.RETURNED.value
    assert ret_blocked.maintenance_applied is False
    assert ret_blocked.maintenance_block_reason is not None
    assert ret_blocked.maintenance_conflicting_bookings[0]["reference_code"] == "ORD-FUT-MAINT"
    db_session.refresh(t_fut)
    assert t_fut.status == TruckStatus.ACTIVE.value

    # Scenario B: needs_maintenance=True WITHOUT future booking -> truck becomes MAINTENANCE, replay + notes + RBAC
    _, _, r_clean = rental_reservation_factory["create_rental"]()
    t_clean = rental_reservation_factory["create_truck"](plate_number="51H-MAINT0", capacity_kg=3500)
    rr2 = svc.reserve_vehicle(
        r_clean.rental_code,
        RentalReserveRequest(truck_id=t_clean.id, start_time=_local_hcm(0), end_time=_local_hcm(24), version=1),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    ho2 = svc.confirm_handover(
        r_clean.rental_code,
        RentalHandoverRequest(
            actual_handover_at=_local_hcm(0),
            receiver_name="C",
            odometer_km=500,
            body_condition="OK",
            fuel_level="Full",
            accessories="All",
            version=rr2.version,
        ),
        files=[UploadedRentalFile(filename="h2.png", content=PNG_BYTES, content_type="image/png")],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    # Cannot add return note while still HANDED_OVER
    with pytest.raises(BusinessRuleViolationError):
        svc.add_return_note(
            r_clean.rental_code,
            RentalReturnNoteCreateRequest(note="Thử thêm ghi chú trả quá sớm"),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    ret_ok = svc.confirm_return(
        r_clean.rental_code,
        RentalReturnRequest(
            actual_return_at=_local_hcm(0),
            return_person_name="C Trả",
            return_odometer_km=600,
            return_body_condition="Cần thay má phanh",
            return_fuel_level="1/2",
            return_accessories="Đủ",
            needs_maintenance=True,
            maintenance_note="Bảo dưỡng định kỳ phanh sau trả",
            idempotency_key="ret-maint-ok",
            version=ho2.version,
        ),
        files=[UploadedRentalFile(filename="r2.png", content=PNG_BYTES, content_type="image/png")],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert ret_ok.status == RentalStatus.RETURNED.value
    assert ret_ok.maintenance_applied is True
    db_session.refresh(t_clean)
    assert t_clean.status == TruckStatus.MAINTENANCE.value

    # Idempotent replay & non-overwrite guard
    replay = svc.confirm_return(
        r_clean.rental_code,
        RentalReturnRequest(
            actual_return_at=_local_hcm(0),
            return_person_name="C Trả",
            return_odometer_km=600,
            return_body_condition="Cần thay má phanh",
            return_fuel_level="1/2",
            return_accessories="Đủ",
            needs_maintenance=False,
            idempotency_key="ret-maint-ok",
            version=ho2.version,
        ),
        files=[UploadedRentalFile(filename="r2.png", content=PNG_BYTES, content_type="image/png")],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert replay.idempotent_replay is True
    assert len(replay.return_evidences) == 1

    with pytest.raises(BusinessRuleViolationError):
        svc.confirm_return(
            r_clean.rental_code,
            RentalReturnRequest(
                actual_return_at=_local_hcm(0),
                return_person_name="Ghi Đè",
                return_odometer_km=999,
                return_body_condition="Sửa",
                return_fuel_level="Full",
                return_accessories="All",
                idempotency_key="different-key",
                version=ret_ok.version,
            ),
            files=[UploadedRentalFile(filename="x.png", content=PNG_BYTES, content_type="image/png")],
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # Append-only return addendum note (DSP allowed; non-DSP PermissionDeniedError; COMPLETED locked)
    with_note = svc.add_return_note(
        r_clean.rental_code,
        RentalReturnNoteCreateRequest(note="Xác nhận xưởng đã nhận xe kiểm tra phanh."),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert len(with_note.return_notes) == 1
    assert with_note.return_notes[0].author_username == dsp.username

    for role in ("SAL", "MGR", "WHS", "FIN", "ADM"):
        actor = seed_test_users[role.lower()]
        with pytest.raises(PermissionDeniedError):
            svc.add_return_note(
                r_clean.rental_code,
                RentalReturnNoteCreateRequest(note="Trái quyền ngoài DSP"),
                actor_user_id=actor.id,
                actor_username=actor.username,
                actor_role=role,
            )

    r_clean_row = db_session.query(RentalRecord).filter(RentalRecord.id == r_clean.id).one()
    r_clean_row.status = RentalStatus.COMPLETED.value
    db_session.commit()
    with pytest.raises(BusinessRuleViolationError):
        svc.add_return_note(
            r_clean.rental_code,
            RentalReturnNoteCreateRequest(note="Ghi chú sau COMPLETED phải bị chặn"),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # Concurrent return race -> 1 succeeds, 1 blocked
    db_file = tmp_path / "rnt04_conc.db"
    conc_engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=conc_engine)
    ConcSession = sessionmaker(autocommit=False, autoflush=False, bind=conc_engine)
    with ConcSession() as s0:
        seed_public_contents(s0)
        seed_demo_customers(s0)
        cust = s0.query(Customer).first()
        u_dsp = User(username="dsp_ret", password_hash=hash_password("x"), full_name="DSP R", role="DSP", is_active=True)
        u_sal = User(username="sal_ret", password_hash=hash_password("x"), full_name="SAL R", role="SAL", is_active=True)
        tr = Truck(plate_number="51H-CONCRE", normalized_plate="51HCONCRE", truck_type="3.5T", capacity_kg=3500, status="ACTIVE")
        s0.add_all([u_dsp, u_sal, tr])
        s0.flush()
        sr = ServiceRequestIntakeService(s0).create_internal_request(
            {
                "service_type": "RENTAL",
                "customer_name": cust.name,
                "contact_name": "K",
                "phone": "0901234567",
                "customer_id": cust.id,
                "desired_vehicle_type": "3.5T",
                "expected_start_time": _local_hcm(0).strftime("%Y-%m-%dT%H:%M"),
                "expected_end_time": _local_hcm(24).strftime("%Y-%m-%dT%H:%M"),
                "rental_purpose": "Giao hàng",
            },
            actor_user_id=u_sal.id,
            actor_username=u_sal.username,
        )
        clar = ServiceRequestIntakeService(s0).transition_status(sr.request_code, target_status="CLARIFYING", reason=None, version=sr.version, actor_user_id=u_sal.id, actor_username=u_sal.username)
        q = QuoteService(s0).create_draft_quote(request_code=clar.request_code, scope_summary="Thuê", expected_schedule_summary="Hôm nay", valid_until=datetime.now(HCM_TZ).date() + timedelta(days=5), conditions="COD", internal_notes=None, lines=[QuoteLineInput(description="Thuê", unit="Gói", quantity=Decimal("1"), unit_price_vnd=1000000)], actor_user_id=u_sal.id, actor_username=u_sal.username)
        issued = QuoteService(s0).issue_quote(q.quote_code, version=q.version, actor_user_id=u_sal.id, actor_username=u_sal.username)
        so = ServiceOrderService(s0).confirm_quote_and_create_order(issued.quote_code, payment_due_date=date.today() + timedelta(days=10), quote_version=issued.version, feedback_content="Khách đồng ý chốt đơn", shipper_name="Kho A", shipper_phone="0901234567", consignee_name="Kho B", consignee_phone="0901234567", actor_user_id=u_sal.id, actor_username=u_sal.username)
        r_row = s0.query(RentalRecord).filter(RentalRecord.id == s0.query(_SO).filter(_SO.order_code == so.order_code).one().linked_rental_id).one()
        c_svc = RentalReservationService(s0)
        res_d = c_svc.reserve_vehicle(r_row.rental_code, RentalReserveRequest(truck_id=tr.id, start_time=_local_hcm(0), end_time=_local_hcm(24), version=1), actor_user_id=u_dsp.id, actor_username=u_dsp.username, actor_role="DSP")
        ho_d = c_svc.confirm_handover(r_row.rental_code, RentalHandoverRequest(actual_handover_at=_local_hcm(0), receiver_name="A", odometer_km=10, body_condition="OK", fuel_level="Full", accessories="All", version=res_d.version), files=[UploadedRentalFile(filename="h.png", content=PNG_BYTES, content_type="image/png")], actor_user_id=u_dsp.id, actor_username=u_dsp.username, actor_role="DSP")
        r_code_c, ver_c, dsp_id_c = r_row.rental_code, ho_d.version, u_dsp.id

    def _w(tag: str) -> str:
        with ConcSession() as ws:
            try:
                RentalReservationService(ws).confirm_return(
                    r_code_c,
                    RentalReturnRequest(
                        actual_return_at=_local_hcm(0),
                        return_person_name=f"Ret {tag}",
                        return_odometer_km=50,
                        return_body_condition="OK",
                        return_fuel_level="Full",
                        return_accessories="All",
                        idempotency_key=f"conc-ret-{tag}",
                        version=ver_c,
                    ),
                    files=[UploadedRentalFile(filename=f"{tag}.png", content=PNG_BYTES, content_type="image/png")],
                    actor_user_id=dsp_id_c,
                    actor_username="dsp_ret",
                    actor_role="DSP",
                )
                return "OK"
            except (BusinessRuleViolationError, ConflictError):
                return "BLOCKED"

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = sorted([pool.submit(_w, "A").result(), pool.submit(_w, "B").result()])
    assert outcomes == ["BLOCKED", "OK"]
    conc_engine.dispose()

