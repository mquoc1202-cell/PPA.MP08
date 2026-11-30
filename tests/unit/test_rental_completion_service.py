from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
)
from src.core.security import PermissionDeniedError
from src.models.order_surcharge import ServiceOrderSurcharge, SurchargeStatus
from src.models.rental_audit import RentalAuditAction, RentalAuditLog
from src.models.rental_record import RentalRecord, RentalStatus
from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.truck import TruckStatus
from src.schemas.rental import (
    RentalCompleteRequest,
    RentalCompletionExceptionCreateRequest,
    RentalCompletionExceptionReviewRequest,
    RentalHandoverNoteCreateRequest,
    RentalHandoverRequest,
    RentalReserveRequest,
    RentalReturnNoteCreateRequest,
    RentalReturnRequest,
)
from src.services.rental_reservation_service import (
    RentalReservationService,
    UploadedRentalFile,
)

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _local_hcm(hours_offset: float) -> datetime:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours_offset)).replace(
        tzinfo=None, second=0, microsecond=0
    )


def _setup_returned_rental(
    db_session: Session,
    seed_test_users,
    rental_reservation_factory,
    *,
    plate_number: str = "51H-CMP01",
    collected_amount_vnd: int = 0,
):
    dsp = seed_test_users["dsp"]
    _, order_row, rental = rental_reservation_factory["create_rental"]()
    if collected_amount_vnd > 0:
        order_row.collected_amount_vnd = collected_amount_vnd
        db_session.commit()
        db_session.refresh(order_row)

    truck = rental_reservation_factory["create_truck"](
        plate_number=plate_number,
        truck_type="Xe tải 3.5T",
        capacity_kg=3500,
        status=TruckStatus.ACTIVE.value,
    )
    svc = RentalReservationService(db_session)
    r1 = svc.reserve_vehicle(
        rental.rental_code,
        RentalReserveRequest(
            truck_id=truck.id,
            start_time=_local_hcm(-0.04),
            end_time=_local_hcm(24.0),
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
            odometer_km=10000,
            body_condition="Thân xe nguyên vẹn",
            fuel_level="Đầy bình",
            accessories="Đủ bộ đồ nghề",
            idempotency_key=f"ho-{rental.rental_code}",
            version=r1.version,
        ),
        files=[UploadedRentalFile(filename="ho.png", content=PNG_BYTES, content_type="image/png")],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    ret = svc.confirm_return(
        rental.rental_code,
        RentalReturnRequest(
            actual_return_at=_local_hcm(0),
            return_person_name="Nguyễn Văn Trả",
            return_person_phone="0909333444",
            return_odometer_km=10350,
            return_body_condition="Tốt như bàn giao",
            return_fuel_level="Đầy bình",
            return_accessories="Đủ bộ đồ nghề",
            idempotency_key=f"ret-{rental.rental_code}",
            version=ho.version,
        ),
        files=[UploadedRentalFile(filename="ret.png", content=PNG_BYTES, content_type="image/png")],
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    return svc, truck, order_row, rental, ret


def test_us1_confirm_completion_happy_path_preserves_payment_balance_and_audits(
    db_session: Session, seed_test_users, rental_reservation_factory
):
    dsp = seed_test_users["dsp"]
    svc, _, order_row, rental, ret = _setup_returned_rental(
        db_session, seed_test_users, rental_reservation_factory, collected_amount_vnd=500_000
    )
    original_locked = int(order_row.locked_amount_vnd)
    assert original_locked > 500_000

    assert ret.can_complete is True
    done = svc.confirm_completion(
        rental.rental_code,
        RentalCompleteRequest(
            completion_note="Đã đối chiếu đủ 2 biên bản giao nhận và không còn phụ phí chờ.",
            idempotency_key="cmp-happy-1",
            version=ret.version,
        ),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )

    assert done.status == RentalStatus.COMPLETED.value
    assert done.order_status == ServiceOrderStatus.COMPLETED.value
    assert done.completed_by_username == dsp.username
    assert done.completed_at_display is not None
    assert done.completion_note == "Đã đối chiếu đủ 2 biên bản giao nhận và không còn phụ phí chờ."
    assert done.version == ret.version + 1
    assert done.can_complete is False

    # Linked ServiceOrder synced to COMPLETED while preserving payment balance (NOT forced to PAID)
    db_session.expire_all()
    refreshed_order = db_session.query(ServiceOrder).filter(ServiceOrder.id == order_row.id).one()
    assert refreshed_order.status == ServiceOrderStatus.COMPLETED.value
    assert refreshed_order.operational_status == RentalStatus.COMPLETED.value
    assert int(refreshed_order.locked_amount_vnd) == original_locked
    assert int(refreshed_order.collected_amount_vnd) == 500_000

    # BR-17 Audit log logged COMPLETED
    audits = (
        db_session.query(RentalAuditLog)
        .filter(
            RentalAuditLog.rental_record_id == rental.id,
            RentalAuditLog.action == RentalAuditAction.COMPLETED.value,
        )
        .all()
    )
    assert len(audits) == 1
    assert audits[0].previous_status == RentalStatus.RETURNED.value
    assert audits[0].new_status == RentalStatus.COMPLETED.value

    # NFR-05 Idempotent replay returns same COMPLETED state without duplicate audit
    replay = svc.confirm_completion(
        rental.rental_code,
        RentalCompleteRequest(
            completion_note="Gửi lại lần 2",
            idempotency_key="cmp-happy-1",
            version=ret.version,
        ),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert replay.idempotent_replay is True
    assert replay.status == RentalStatus.COMPLETED.value
    assert (
        db_session.query(RentalAuditLog)
        .filter(
            RentalAuditLog.rental_record_id == rental.id,
            RentalAuditLog.action == RentalAuditAction.COMPLETED.value,
        )
        .count()
        == 1
    )


def test_us1_completion_rejects_wrong_status_missing_protocols_pending_surcharge_and_race(
    db_session: Session, seed_test_users, rental_reservation_factory
):
    dsp = seed_test_users["dsp"]
    svc = RentalReservationService(db_session)

    # 1. Non-RETURNED (UNASSIGNED / HANDED_OVER) rejected
    _, _, unassigned_rental = rental_reservation_factory["create_rental"]()
    with pytest.raises(BusinessRuleViolationError):
        svc.confirm_completion(
            unassigned_rental.rental_code,
            RentalCompleteRequest(version=1),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # 2. PENDING SAL-08 surcharge blocks completion
    _, _, order_row, rental_pending, ret_p = _setup_returned_rental(
        db_session, seed_test_users, rental_reservation_factory, plate_number="51H-CMP02"
    )
    sur = ServiceOrderSurcharge(
        surcharge_code="SUR-RNT05-PEND",
        service_order_id=order_row.id,
        service_type="RENTAL",
        reason="Phụ phí chờ duyệt trước khi đóng",
        amount_vnd=250_000,
        status=SurchargeStatus.PENDING.value,
        evidence_original_name="ev.png",
        evidence_stored_name="ev.png",
        evidence_content_type="image/png",
        evidence_size_bytes=len(PNG_BYTES),
        requested_by_user_id=dsp.id,
        requested_by_username=dsp.username,
        requested_by_role="DSP",
    )
    db_session.add(sur)
    db_session.commit()

    detail_blocked = svc.get_rental_detail(rental_pending.rental_code, actor_role="DSP")
    assert detail_blocked.can_complete is False
    assert "PENDING" in (detail_blocked.complete_block_reason or "")
    with pytest.raises(BusinessRuleViolationError, match="PENDING"):
        svc.confirm_completion(
            rental_pending.rental_code,
            RentalCompleteRequest(version=ret_p.version),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # 3. Missing handover evidence (even if status RETURNED) blocks completion
    _, _, order_miss, rental_miss, ret_m = _setup_returned_rental(
        db_session, seed_test_users, rental_reservation_factory, plate_number="51H-CMP03"
    )
    from src.models.rental_evidence import RentalEvidence, RentalEvidenceStage

    db_session.query(RentalEvidence).filter(
        RentalEvidence.rental_record_id == rental_miss.id,
        RentalEvidence.stage == RentalEvidenceStage.RETURN.value,
    ).delete()
    db_session.commit()
    with pytest.raises(BusinessRuleViolationError):
        svc.confirm_completion(
            rental_miss.rental_code,
            RentalCompleteRequest(version=ret_m.version),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # 4. Concurrent completion race with different idempotency keys -> 1 succeeds, 1 raises ConflictError/BusinessRuleViolationError
    _, _, order_race, rental_race, ret_race = _setup_returned_rental(
        db_session, seed_test_users, rental_reservation_factory, plate_number="51H-CMP04"
    )
    from sqlalchemy.orm import sessionmaker

    race_code = rental_race.rental_code
    race_ver = ret_race.version
    dsp_id, dsp_name = dsp.id, dsp.username
    LocalWorkerSession = sessionmaker(
        bind=db_session.get_bind(), autoflush=False, autocommit=False, expire_on_commit=False
    )

    def _race_worker(idx: int):
        local_db = LocalWorkerSession()
        try:
            local_svc = RentalReservationService(local_db)
            local_svc.confirm_completion(
                race_code,
                RentalCompleteRequest(
                    completion_note=f"Race {idx}",
                    idempotency_key=f"race-key-{idx}",
                    version=race_ver,
                ),
                actor_user_id=dsp_id,
                actor_username=dsp_name,
                actor_role="DSP",
            )
            return "OK"
        except (ConflictError, BusinessRuleViolationError):
            return "BLOCKED"
        finally:
            local_db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_race_worker, [1, 2]))
    assert sorted(results) == ["BLOCKED", "OK"]


def test_us2_surcharges_and_readonly_payment_summary_projection(
    db_session: Session, seed_test_users, rental_reservation_factory
):
    dsp = seed_test_users["dsp"]
    mgr = seed_test_users["mgr"]
    svc, _, order_row, rental, ret = _setup_returned_rental(
        db_session,
        seed_test_users,
        rental_reservation_factory,
        plate_number="51H-US2CMP",
        collected_amount_vnd=2_000_000,
    )
    base_locked = int(order_row.locked_amount_vnd)
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

    approved_sur = ServiceOrderSurcharge(
        surcharge_code="SUR-US2-APP",
        service_order_id=order_row.id,
        service_type="RENTAL",
        reason="Phụ phí trả muộn đã duyệt",
        amount_vnd=500_000,
        status=SurchargeStatus.APPROVED.value,
        evidence_original_name="app.png",
        evidence_stored_name="app.png",
        evidence_content_type="image/png",
        evidence_size_bytes=len(PNG_BYTES),
        requested_by_user_id=dsp.id,
        requested_by_username=dsp.username,
        requested_by_role="DSP",
        requested_at=now_utc - timedelta(minutes=10),
        reviewed_by_user_id=mgr.id,
        reviewed_by_username=mgr.username,
        review_notes="Chấp nhận theo biên bản trả muộn",
        reviewed_at=now_utc - timedelta(minutes=5),
    )
    rejected_sur = ServiceOrderSurcharge(
        surcharge_code="SUR-US2-REJ",
        service_order_id=order_row.id,
        service_type="RENTAL",
        reason="Phụ phí vệ sinh không đủ căn cứ",
        amount_vnd=300_000,
        status=SurchargeStatus.REJECTED.value,
        evidence_original_name="rej.png",
        evidence_stored_name="rej.png",
        evidence_content_type="image/png",
        evidence_size_bytes=len(PNG_BYTES),
        requested_by_user_id=dsp.id,
        requested_by_username=dsp.username,
        requested_by_role="DSP",
        requested_at=now_utc - timedelta(minutes=8),
        reviewed_by_user_id=mgr.id,
        reviewed_by_username=mgr.username,
        review_notes="Không đủ bằng chứng hư hỏng",
        reviewed_at=now_utc - timedelta(minutes=3),
    )
    db_session.add_all([approved_sur, rejected_sur])
    db_session.commit()

    detail = svc.get_rental_detail(rental.rental_code, actor_role="SAL")
    assert len(detail.surcharges) == 2
    by_code = {s.surcharge_code: s for s in detail.surcharges}
    assert by_code["SUR-US2-APP"].reviewed_by_username == mgr.username
    assert by_code["SUR-US2-REJ"].review_notes == "Không đủ bằng chứng hư hỏng"

    ps = detail.payment_summary
    assert ps is not None
    assert ps.base_locked_amount_vnd == base_locked
    assert ps.approved_surcharge_vnd == 500_000
    assert ps.rejected_surcharge_vnd == 300_000
    assert ps.total_receivable_vnd == base_locked + 500_000
    assert ps.collected_amount_vnd == 2_000_000
    assert ps.remaining_amount_vnd == max(0, base_locked + 500_000 - 2_000_000)
    assert ps.approved_surcharge_count == 1
    assert ps.rejected_surcharge_count == 1
    assert ps.pending_surcharge_count == 0


def test_us3_immutability_completion_exceptions_concurrency_and_rbac(
    db_session: Session, seed_test_users, rental_reservation_factory
):
    from src.models.rental_completion_exception import (
        CompletionExceptionAuditAction,
        RentalCompletionExceptionAuditLog,
    )

    dsp = seed_test_users["dsp"]
    sal = seed_test_users["sal"]
    mgr = seed_test_users["mgr"]
    svc, _, _, rental, ret = _setup_returned_rental(
        db_session, seed_test_users, rental_reservation_factory, plate_number="51H-US3CMP"
    )

    # Cannot create exception before COMPLETED
    with pytest.raises(BusinessRuleViolationError):
        svc.create_completion_exception(
            rental.rental_code,
            RentalCompletionExceptionCreateRequest(
                category="ODO_ERROR",
                title="Lỗi chưa hoàn tất",
                description="Hồ sơ vẫn đang RETURNED chưa được phép lập ngoại lệ.",
                proposed_resolution="Chờ chốt COMPLETED trước khi lập chứng từ ngoại lệ.",
            ),
            evidence_file=None,
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    done = svc.confirm_completion(
        rental.rental_code,
        RentalCompleteRequest(completion_note="Chốt US3", version=ret.version),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert done.status == RentalStatus.COMPLETED.value

    # Post-COMPLETED immutability: handover_notes, return_notes, re-return, re-complete blocked
    with pytest.raises(BusinessRuleViolationError):
        svc.add_handover_note(
            rental.rental_code,
            RentalHandoverNoteCreateRequest(note="Thử thêm ghi chú giao sau COMPLETED"),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )
    with pytest.raises(BusinessRuleViolationError):
        svc.add_return_note(
            rental.rental_code,
            RentalReturnNoteCreateRequest(note="Thử thêm ghi chú trả sau COMPLETED"),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # RBAC: only DSP/SAL can create exception (MGR/WHS/FIN/ADM rejected)
    for bad_role in ("MGR", "WHS", "FIN", "ADM"):
        with pytest.raises(PermissionDeniedError):
            svc.create_completion_exception(
                rental.rental_code,
                RentalCompletionExceptionCreateRequest(
                    category="OTHER",
                    title="Thử tạo trái quyền",
                    description="Kiểm tra phân quyền không cho MGR tự tạo ngoại lệ.",
                    proposed_resolution="Từ chối ngay ở tầng Service (NFR-01).",
                ),
                evidence_file=None,
                actor_user_id=mgr.id,
                actor_username=mgr.username,
                actor_role=bad_role,
            )

    # Bad NFR-07 evidence rejected
    with pytest.raises(BusinessRuleViolationError):
        svc.create_completion_exception(
            rental.rental_code,
            RentalCompletionExceptionCreateRequest(
                category="ODO_ERROR",
                title="Đính kèm file sai định dạng",
                description="Kiểm tra từ chối tệp .exe không thuộc chuẩn NFR-07.",
                proposed_resolution="Từ chối upload file nguy hiểm.",
            ),
            evidence_file=UploadedRentalFile(filename="bad.exe", content=b"MZ123", content_type="application/octet-stream"),
            actor_user_id=sal.id,
            actor_username=sal.username,
            actor_role="SAL",
        )

    # Valid exception created by SAL with PNG evidence + idempotency replay
    ex1 = svc.create_completion_exception(
        rental.rental_code,
        RentalCompletionExceptionCreateRequest(
            category="ODO_ERROR",
            title="Sai lệch số ODO ghi nhận khi trả xe",
            description="Thực tế đồng hồ công tơ mét lúc nhận lại là 10.550 km nhưng gõ nhầm 10.350 km.",
            proposed_resolution="Lập phụ lục đính chính chỉ số ODO nội bộ trình MGR phê duyệt ngoại lệ.",
            reference_amount_vnd=200_000,
            idempotency_key="rce-us3-1",
        ),
        evidence_file=UploadedRentalFile(filename="odo_photo.png", content=PNG_BYTES, content_type="image/png"),
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert ex1.status == "PENDING"
    assert ex1.requested_by_username == sal.username
    assert ex1.evidence_original_name == "odo_photo.png"

    ex_rep = svc.create_completion_exception(
        rental.rental_code,
        RentalCompletionExceptionCreateRequest(
            category="ODO_ERROR",
            title="Gửi lặp lại ngoại lệ",
            description="Kiểm tra idempotency key trên chứng từ bổ sung ngoại lệ.",
            proposed_resolution="Trả lại bản ghi đã tồn tại.",
            idempotency_key="rce-us3-1",
        ),
        evidence_file=None,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert ex_rep.exception_code == ex1.exception_code

    # Segregation of duties: only MGR can approve/reject
    for bad_reviewer in ("DSP", "SAL", "WHS", "FIN", "ADM"):
        with pytest.raises(PermissionDeniedError):
            svc.review_completion_exception(
                rental.rental_code,
                ex1.exception_code,
                RentalCompletionExceptionReviewRequest(
                    decision="APPROVED",
                    review_notes="Thử tự duyệt trái quyền",
                    version=ex1.version,
                ),
                actor_user_id=dsp.id,
                actor_username=dsp.username,
                actor_role=bad_reviewer,
            )

    # Concurrent MGR review -> 1 succeeds, 1 blocked by version lock / already decided
    from sqlalchemy.orm import sessionmaker

    ex_code = ex1.exception_code
    ex_ver = ex1.version
    mgr_id, mgr_name = mgr.id, mgr.username
    race_rental_code = rental.rental_code
    race_rental_id = rental.id
    LocalWorkerSession = sessionmaker(
        bind=db_session.get_bind(), autoflush=False, autocommit=False, expire_on_commit=False
    )

    def _mgr_worker(idx: int):
        local_db = LocalWorkerSession()
        try:
            RentalReservationService(local_db).review_completion_exception(
                race_rental_code,
                ex_code,
                RentalCompletionExceptionReviewRequest(
                    decision="APPROVED",
                    review_notes=f"MGR quyết định {idx}: chấp thuận chứng từ đính chính.",
                    version=ex_ver,
                ),
                actor_user_id=mgr_id,
                actor_username=mgr_name,
                actor_role="MGR",
            )
            return "OK"
        except (ConflictError, BusinessRuleViolationError):
            return "BLOCKED"
        finally:
            local_db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        res = list(pool.map(_mgr_worker, [1, 2]))
    assert sorted(res) == ["BLOCKED", "OK"]

    db_session.expire_all()
    detail_final = svc.get_rental_detail(race_rental_code, actor_role="MGR")
    assert detail_final.status == RentalStatus.COMPLETED.value
    assert detail_final.return_odometer_km == 10350  # Original protocol immutable
    assert detail_final.completion_exceptions[0].status == "APPROVED"
    assert detail_final.completion_exceptions[0].can_review is False

    # Check immutable exception audit trail (BR-17)
    exc_audits = (
        db_session.query(RentalCompletionExceptionAuditLog)
        .filter(RentalCompletionExceptionAuditLog.rental_record_id == race_rental_id)
        .all()
    )
    actions = {a.action for a in exc_audits}
    assert CompletionExceptionAuditAction.EXCEPTION_CREATED.value in actions
    assert CompletionExceptionAuditAction.EXCEPTION_APPROVED.value in actions
