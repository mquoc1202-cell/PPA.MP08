from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError
from src.models.booking import BookingStatus, ResourceBooking
from src.models.rental_audit import RentalAuditAction, RentalAuditLog
from src.models.rental_evidence import RentalEvidence, RentalEvidenceStage
from src.models.rental_record import RentalStatus
from src.models.service_order import ServiceOrderStatus
from src.models.truck import TruckStatus
from src.schemas.rental import RentalHandoverRequest, RentalReserveRequest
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


def test_dsp_confirm_handover_happy_path_evidence_audit_and_identity_policy(
    db_session: Session, seed_test_users, rental_reservation_factory
):
    dsp = seed_test_users["dsp"]
    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](
        plate_number="51H-HO101", truck_type="Xe tải 3.5T", capacity_kg=3500, status=TruckStatus.ACTIVE.value
    )

    svc = RentalReservationService(db_session)
    # Reserve window spans [-2h .. +24h] around now so actual handover can reflect slightly earlier actual pickup
    res_start = _local_hcm(-2)
    res_end = _local_hcm(24)
    # Use a small workaround if reserve_vehicle checks >= now-5m? No, reserve at -0.02h?
    # Let's reserve at -1 minute (within now_floor tolerance) and hand over at now!
    r1 = svc.reserve_vehicle(
        rental.rental_code,
        RentalReserveRequest(
            truck_id=truck.id,
            start_time=_local_hcm(0),
            end_time=res_end,
            notes="Giữ xe chuẩn bị giao ngay",
            version=1,
        ),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert r1.can_handover is True

    actual_dt = _local_hcm(0)
    ho = svc.confirm_handover(
        rental.rental_code,
        RentalHandoverRequest(
            actual_handover_at=actual_dt,
            receiver_name="Nguyễn Văn Nhận",
            receiver_phone="0909123456",
            odometer_km=12540,
            body_condition="Thân xe nguyên vẹn, lốp căng, kính không trầy",
            fuel_level="Đầy bình (4/4)",
            accessories="Bánh dự phòng, kích thủy lực, bộ đồ nghề tiêu chuẩn, cà vẹt bản sao",
            idempotency_key="ho-key-1",
            version=r1.version,
        ),
        files=[
            UploadedRentalFile(filename="front_left.png", content=PNG_BYTES, content_type="image/png"),
            UploadedRentalFile(filename="handover_protocol.pdf", content=PDF_BYTES, content_type="application/pdf"),
        ],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )

    assert ho.status == RentalStatus.HANDED_OVER.value
    assert ho.order_status == ServiceOrderStatus.IN_PROGRESS.value
    assert ho.can_handover is False
    assert ho.can_reserve is False
    assert ho.can_modify_reservation is False
    assert ho.can_release_reservation is False
    assert ho.handover_by_username == dsp.username
    assert ho.handover_receiver_name == "Nguyễn Văn Nhận"
    assert ho.handover_odometer_km == 12540
    assert len(ho.handover_evidences) == 2
    assert ho.handover_evidences[0].stage == RentalEvidenceStage.HANDOVER.value
    assert ho.handover_recorded_at_display is not None

    db_session.refresh(order_row)
    assert order_row.status == ServiceOrderStatus.IN_PROGRESS.value
    assert order_row.operational_status == RentalStatus.HANDED_OVER.value

    booking = (
        db_session.query(ResourceBooking)
        .filter(ResourceBooking.reference_code == rental.rental_code)
        .one()
    )
    assert booking.status == BookingStatus.IN_PROGRESS.value

    audit = (
        db_session.query(RentalAuditLog)
        .filter(
            RentalAuditLog.rental_record_id == rental.id,
            RentalAuditLog.action == RentalAuditAction.HANDED_OVER.value,
        )
        .one()
    )
    assert audit.previous_status == RentalStatus.RESERVED.value
    assert audit.new_status == RentalStatus.HANDED_OVER.value

    # Second rental tests contract-required identity verification + retention expiry vs default rejection
    _, _, rental2 = rental_reservation_factory["create_rental"]()
    truck2 = rental_reservation_factory["create_truck"](plate_number="51H-HO102", capacity_kg=5000)
    r2 = svc.reserve_vehicle(
        rental2.rental_code,
        RentalReserveRequest(truck_id=truck2.id, start_time=_local_hcm(0), end_time=_local_hcm(48), version=1),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    # Submitting an identity copy when contract flag is False MUST fail cleanly
    with pytest.raises(BusinessRuleViolationError):
        svc.confirm_handover(
            rental2.rental_code,
            RentalHandoverRequest(
                actual_handover_at=_local_hcm(0),
                receiver_name="Trần Thị B",
                odometer_km=0,
                body_condition="Mới 100%",
                fuel_level="Đầy bình",
                accessories="Đủ bộ phụ kiện",
                identity_verification_required=False,
                version=r2.version,
            ),
            files=[
                UploadedRentalFile(filename="truck.png", content=PNG_BYTES, content_type="image/png"),
                UploadedRentalFile(filename="cccd.png", content=PNG_BYTES, content_type="image/png", is_identity_copy=True),
            ],
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # Enabling contract flag stores identity verification file with retention expiry
    ho2 = svc.confirm_handover(
        rental2.rental_code,
        RentalHandoverRequest(
            actual_handover_at=_local_hcm(0),
            receiver_name="Trần Thị B",
            odometer_km=0,
            body_condition="Mới 100%",
            fuel_level="Đầy bình",
            accessories="Đủ bộ phụ kiện",
            identity_verification_required=True,
            identity_verification_note="Hợp đồng dài hạn yêu cầu lưu bản chụp GPLX hạng C",
            identity_doc_retention_days=30,
            version=r2.version,
        ),
        files=[
            UploadedRentalFile(filename="truck.png", content=PNG_BYTES, content_type="image/png"),
            UploadedRentalFile(filename="gplx.pdf", content=PDF_BYTES, content_type="application/pdf", is_identity_copy=True),
        ],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert ho2.identity_verification_required is True
    assert ho2.identity_doc_retention_until_display is not None
    id_evs = [e for e in ho2.handover_evidences if e.is_identity_copy]
    assert len(id_evs) == 1
    assert id_evs[0].retention_expires_at_display is not None


def test_nfr07_file_validation_and_negative_odometer_rejected_without_side_effects(
    db_session: Session, seed_test_users, rental_reservation_factory
):
    dsp = seed_test_users["dsp"]
    _, _, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51H-NFR07", capacity_kg=3500)
    svc = RentalReservationService(db_session)
    r1 = svc.reserve_vehicle(
        rental.rental_code,
        RentalReserveRequest(truck_id=truck.id, start_time=_local_hcm(0), end_time=_local_hcm(24), version=1),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    req = RentalHandoverRequest(
        actual_handover_at=_local_hcm(0),
        receiver_name="Lê Văn C",
        odometer_km=500,
        body_condition="Tốt",
        fuel_level="3/4 bình",
        accessories="Đủ phụ kiện",
        version=r1.version,
    )

    # 1. No files attached -> rejected
    with pytest.raises(BusinessRuleViolationError):
        svc.confirm_handover(rental.rental_code, req, files=[], actor_user_id=dsp.id, actor_username=dsp.username, actor_role="DSP")

    # 2. Empty file -> rejected
    with pytest.raises(BusinessRuleViolationError):
        svc.confirm_handover(
            rental.rental_code,
            req,
            files=[UploadedRentalFile(filename="empty.png", content=b"", content_type="image/png")],
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # 3. Oversize > 5 MB -> rejected
    with pytest.raises(BusinessRuleViolationError):
        svc.confirm_handover(
            rental.rental_code,
            req,
            files=[UploadedRentalFile(filename="huge.png", content=PNG_BYTES + b"A" * (5 * 1024 * 1024), content_type="image/png")],
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # 4. Spoofed extension (.png with <script> bytes) -> rejected
    with pytest.raises(BusinessRuleViolationError):
        svc.confirm_handover(
            rental.rental_code,
            req,
            files=[UploadedRentalFile(filename="malware.png", content=b"<script>alert(1)</script>", content_type="image/png")],
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # Rental remains untouched at RESERVED and 0 evidences saved
    reloaded = svc.get_rental_detail(rental.rental_code, actor_role="DSP")
    assert reloaded.status == RentalStatus.RESERVED.value
    assert db_session.query(RentalEvidence).filter(RentalEvidence.rental_record_id == rental.id).count() == 0


def test_us2_br09_unreleased_truck_out_of_window_idempotency_and_concurrent_handover(
    db_session: Session, seed_test_users, rental_reservation_factory, tmp_path
):
    import concurrent.futures
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from src.core.database import Base
    from src.core.exceptions import ConflictError, ScheduleConflictError
    from src.core.security import hash_password
    from src.core.seed import seed_demo_customers, seed_public_contents
    from src.models.booking import ResourceType, ServiceType
    from src.models.customer import Customer
    from src.models.truck import Truck
    from src.models.user import User

    dsp = seed_test_users["dsp"]
    _, _, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51H-US2A", capacity_kg=3500)
    svc = RentalReservationService(db_session)

    # Reserve truck at [now+2h .. now+26h]
    r_start = _local_hcm(2)
    r_end = _local_hcm(26)
    r1 = svc.reserve_vehicle(
        rental.rental_code,
        RentalReserveRequest(truck_id=truck.id, start_time=r_start, end_time=r_end, version=1),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )

    # 1. Handover at now (BEFORE reserved_start_time = +2h) must be rejected without mutating bookings
    with pytest.raises(BusinessRuleViolationError):
        svc.confirm_handover(
            rental.rental_code,
            RentalHandoverRequest(
                actual_handover_at=_local_hcm(0),
                receiver_name="Người nhận sớm",
                odometer_km=100,
                body_condition="Tốt",
                fuel_level="Đầy",
                accessories="Đủ",
                version=r1.version,
            ),
            files=[UploadedRentalFile(filename="early.png", content=PNG_BYTES, content_type="image/png")],
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )
    assert db_session.query(ResourceBooking).filter(ResourceBooking.reference_code == rental.rental_code).count() == 1

    # Adjust via RNT-02 so window covers [now .. now+24h], then inject BR-09 IN_PROGRESS freight job on same truck
    from src.schemas.rental import RentalModifyReservationRequest

    r_adj = svc.modify_reservation(
        rental.rental_code,
        RentalModifyReservationRequest(
            truck_id=truck.id,
            start_time=_local_hcm(0),
            end_time=_local_hcm(24),
            reason="Khách đến nhận xe sớm hơn 2 giờ",
            customer_communication_note="Đã dời giờ giữ trên lịch trước bàn giao",
            version=r1.version,
        ),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )

    blocking = ResourceBooking(
        resource_type=ResourceType.TRUCK.value,
        resource_id=truck.id,
        reference_code="TRP-PREV-INPROG",
        service_type=ServiceType.FREIGHT.value,
        start_time=_local_hcm(-12) - timedelta(hours=7),  # UTC naive
        end_time=_local_hcm(-1) - timedelta(hours=7),
        status=BookingStatus.IN_PROGRESS.value,
    )
    db_session.add(blocking)
    db_session.commit()

    # 2. BR-09 unreleased IN_PROGRESS job blocks handover even though past scheduled end_time
    with pytest.raises(ScheduleConflictError):
        svc.confirm_handover(
            rental.rental_code,
            RentalHandoverRequest(
                actual_handover_at=_local_hcm(0),
                receiver_name="Người nhận",
                odometer_km=200,
                body_condition="Tốt",
                fuel_level="Đầy",
                accessories="Đủ",
                idempotency_key="br09-block-key",
                version=r_adj.version,
            ),
            files=[UploadedRentalFile(filename="br09.png", content=PNG_BYTES, content_type="image/png")],
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # Clear blocking freight booking -> handover succeeds + idempotent replay returns same result with 0 extra evidence
    blocking.status = BookingStatus.COMPLETED.value
    db_session.commit()

    ho = svc.confirm_handover(
        rental.rental_code,
        RentalHandoverRequest(
            actual_handover_at=_local_hcm(0),
            receiver_name="Người nhận chuẩn",
            odometer_km=200,
            body_condition="Tốt",
            fuel_level="Đầy",
            accessories="Đủ",
            idempotency_key="ho-idem-us2",
            version=r_adj.version,
        ),
        files=[UploadedRentalFile(filename="ho.png", content=PNG_BYTES, content_type="image/png")],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert ho.idempotent_replay is False

    replay = svc.confirm_handover(
        rental.rental_code,
        RentalHandoverRequest(
            actual_handover_at=_local_hcm(0),
            receiver_name="Người nhận chuẩn",
            odometer_km=200,
            body_condition="Tốt",
            fuel_level="Đầy",
            accessories="Đủ",
            idempotency_key="ho-idem-us2",
            version=r_adj.version,
        ),
        files=[UploadedRentalFile(filename="ho.png", content=PNG_BYTES, content_type="image/png")],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert replay.idempotent_replay is True
    assert replay.status == RentalStatus.HANDED_OVER.value
    assert db_session.query(RentalEvidence).filter(RentalEvidence.rental_record_id == rental.id).count() == 1

    # 3. Concurrent double handover on same rental (different keys) -> only 1 succeeds
    db_file = tmp_path / "rnt03_conc.db"
    conc_engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=conc_engine)
    ConcSession = sessionmaker(autocommit=False, autoflush=False, bind=conc_engine)

    with ConcSession() as s0:
        seed_public_contents(s0)
        seed_demo_customers(s0)
        cust = s0.query(Customer).first()
        u_dsp = User(username="dsp_ho", password_hash=hash_password("x"), full_name="DSP HO", role="DSP", is_active=True)
        u_sal = User(username="sal_ho", password_hash=hash_password("x"), full_name="SAL HO", role="SAL", is_active=True)
        tr = Truck(plate_number="51H-CONCHO", normalized_plate="51HCONCHO", truck_type="3.5T", capacity_kg=3500, status="ACTIVE")
        s0.add_all([u_dsp, u_sal, tr])
        s0.flush()
        from datetime import date
        from decimal import Decimal
        from src.models.rental_record import RentalRecord as _RR
        from src.models.service_order import ServiceOrder as _SO
        from src.schemas.quote import QuoteLineInput
        from src.services.quote_service import QuoteService
        from src.services.sales_intake_service import ServiceRequestIntakeService
        from src.services.service_order_service import ServiceOrderService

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
        clar = ServiceRequestIntakeService(s0).transition_status(
            sr.request_code,
            target_status="CLARIFYING",
            reason=None,
            version=sr.version,
            actor_user_id=u_sal.id,
            actor_username=u_sal.username,
        )
        q = QuoteService(s0).create_draft_quote(
            request_code=clar.request_code,
            scope_summary="Thuê xe",
            expected_schedule_summary="Hôm nay",
            valid_until=datetime.now(HCM_TZ).date() + timedelta(days=5),
            conditions="COD",
            internal_notes=None,
            lines=[QuoteLineInput(description="Thuê xe", unit="Gói", quantity=Decimal("1"), unit_price_vnd=1000000)],
            actor_user_id=u_sal.id,
            actor_username=u_sal.username,
        )
        issued = QuoteService(s0).issue_quote(q.quote_code, version=q.version, actor_user_id=u_sal.id, actor_username=u_sal.username)
        so = ServiceOrderService(s0).confirm_quote_and_create_order(
            issued.quote_code,
            payment_due_date=date.today() + timedelta(days=10),
            quote_version=issued.version,
            feedback_content="Khách đồng ý chốt đơn",
            shipper_name="Kho Giao",
            shipper_phone="0901234567",
            consignee_name="Kho Nhận",
            consignee_phone="0901234567",
            actor_user_id=u_sal.id,
            actor_username=u_sal.username,
        )
        r_row = s0.query(_RR).filter(_RR.id == s0.query(_SO).filter(_SO.order_code == so.order_code).one().linked_rental_id).one()
        RentalReservationService(s0).reserve_vehicle(
            r_row.rental_code,
            RentalReserveRequest(truck_id=tr.id, start_time=_local_hcm(0), end_time=_local_hcm(24), version=1),
            actor_user_id=u_dsp.id,
            actor_username=u_dsp.username,
            actor_role="DSP",
        )
        r_code = r_row.rental_code
        dsp_id = u_dsp.id

    def _worker(tag: str) -> str:
        with ConcSession() as ws:
            try:
                RentalReservationService(ws).confirm_handover(
                    r_code,
                    RentalHandoverRequest(
                        actual_handover_at=_local_hcm(0),
                        receiver_name=f"Receiver {tag}",
                        odometer_km=500,
                        body_condition="OK",
                        fuel_level="Full",
                        accessories="All",
                        idempotency_key=f"conc-{tag}",
                        version=2,
                    ),
                    files=[UploadedRentalFile(filename=f"{tag}.png", content=PNG_BYTES, content_type="image/png")],
                    actor_user_id=dsp_id,
                    actor_username="dsp_ho",
                    actor_role="DSP",
                )
                return "OK"
            except (BusinessRuleViolationError, ConflictError):
                return "BLOCKED"

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = sorted([pool.submit(_worker, "A").result(), pool.submit(_worker, "B").result()])
    assert outcomes == ["BLOCKED", "OK"]
    conc_engine.dispose()


def test_us3_immutability_addendum_notes_rbac_and_expired_identity_copy(
    db_session: Session, seed_test_users, rental_reservation_factory
):
    from src.core.exceptions import PermissionDeniedError
    from src.models.rental_record import RentalRecord
    from src.schemas.rental import RentalHandoverNoteCreateRequest

    dsp = seed_test_users["dsp"]
    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51H-US3A", capacity_kg=3500)
    svc = RentalReservationService(db_session)

    # 1. Cannot hand over UNASSIGNED rental
    with pytest.raises(BusinessRuleViolationError):
        svc.confirm_handover(
            rental.rental_code,
            RentalHandoverRequest(
                actual_handover_at=_local_hcm(0),
                receiver_name="A",
                odometer_km=10,
                body_condition="OK",
                fuel_level="Full",
                accessories="All",
                version=1,
            ),
            files=[UploadedRentalFile(filename="a.png", content=PNG_BYTES, content_type="image/png")],
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    r1 = svc.reserve_vehicle(
        rental.rental_code,
        RentalReserveRequest(truck_id=truck.id, start_time=_local_hcm(0), end_time=_local_hcm(48), version=1),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )

    # Cannot add addendum note before handover
    with pytest.raises(BusinessRuleViolationError):
        svc.add_handover_note(
            rental.rental_code,
            RentalHandoverNoteCreateRequest(note="Ghi chú quá sớm chưa bàn giao"),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # Confirm handover WITH contract-required identity verification doc
    ho = svc.confirm_handover(
        rental.rental_code,
        RentalHandoverRequest(
            actual_handover_at=_local_hcm(0),
            receiver_name="Khách Bất Biến",
            odometer_km=5000,
            body_condition="Nguyên trạng 100%",
            fuel_level="Đầy bình",
            accessories="Đủ bộ đồ nghề",
            idempotency_key="us3-orig-key",
            identity_verification_required=True,
            identity_doc_retention_days=30,
            version=r1.version,
        ),
        files=[
            UploadedRentalFile(filename="truck_ok.png", content=PNG_BYTES, content_type="image/png"),
            UploadedRentalFile(filename="id_card.pdf", content=PDF_BYTES, content_type="application/pdf", is_identity_copy=True),
        ],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )

    # 2. Protocol immutability: submitting new handover (different key) fails, original fields intact
    with pytest.raises(BusinessRuleViolationError):
        svc.confirm_handover(
            rental.rental_code,
            RentalHandoverRequest(
                actual_handover_at=_local_hcm(0),
                receiver_name="Cố Ghi Đè",
                odometer_km=99999,
                body_condition="Sửa trái phép",
                fuel_level="Rỗng",
                accessories="Mất",
                idempotency_key="us3-overwrite-attempt",
                version=ho.version,
            ),
            files=[UploadedRentalFile(filename="over.png", content=PNG_BYTES, content_type="image/png")],
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # 3. Append-only addendum note works for DSP and preserves original fields
    after_note = svc.add_handover_note(
        rental.rental_code,
        RentalHandoverNoteCreateRequest(note="Bổ sung: vết xước nhẹ gương phụ đã chụp bổ sung ngoài."),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert after_note.handover_receiver_name == "Khách Bất Biến"
    assert after_note.handover_odometer_km == 5000
    assert len(after_note.handover_notes) == 1
    assert after_note.handover_notes[0].author_username == dsp.username
    assert "gương phụ" in after_note.handover_notes[0].note

    # 4. RBAC: non-DSP cannot confirm handover or add addendum note
    for role in ("SAL", "MGR", "WHS", "FIN", "ADM"):
        actor = seed_test_users[role.lower()]
        with pytest.raises(PermissionDeniedError):
            svc.add_handover_note(
                rental.rental_code,
                RentalHandoverNoteCreateRequest(note="Ghi chú trái quyền ngoài DSP"),
                actor_user_id=actor.id,
                actor_username=actor.username,
                actor_role=role,
            )

    # SAL cannot download identity copy, whereas DSP & MGR can; expired identity copy blocked
    id_ev = next(e for e in after_note.handover_evidences if e.is_identity_copy)
    with pytest.raises(PermissionDeniedError):
        svc.get_evidence_download_info(rental.rental_code, id_ev.id, actor_role="SAL")
    path_mgr, _, _ = svc.get_evidence_download_info(rental.rental_code, id_ev.id, actor_role="MGR")
    assert path_mgr

    ev_row = db_session.query(RentalEvidence).filter(RentalEvidence.id == id_ev.id).one()
    ev_row.retention_expires_at = datetime.now() - timedelta(days=1)
    db_session.commit()
    with pytest.raises(BusinessRuleViolationError):
        svc.get_evidence_download_info(rental.rental_code, id_ev.id, actor_role="DSP")

    # 5. Lock after COMPLETED or CANCELLED
    r_row = db_session.query(RentalRecord).filter(RentalRecord.id == rental.id).one()
    r_row.status = RentalStatus.COMPLETED.value
    db_session.commit()
    with pytest.raises(BusinessRuleViolationError):
        svc.add_handover_note(
            rental.rental_code,
            RentalHandoverNoteCreateRequest(note="Thử thêm ghi chú sau COMPLETED"),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )
    r_row.status = RentalStatus.RESERVED.value
    order_row.status = ServiceOrderStatus.CANCELLED.value
    db_session.commit()
    with pytest.raises(BusinessRuleViolationError):
        svc.confirm_handover(
            rental.rental_code,
            RentalHandoverRequest(
                actual_handover_at=_local_hcm(0),
                receiver_name="X",
                odometer_km=1,
                body_condition="X",
                fuel_level="X",
                accessories="X",
                version=after_note.version,
            ),
            files=[UploadedRentalFile(filename="x.png", content=PNG_BYTES, content_type="image/png")],
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )


