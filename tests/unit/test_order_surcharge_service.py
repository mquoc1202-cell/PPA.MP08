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
from src.models.order_surcharge import ServiceOrderSurcharge, SurchargeStatus
from src.models.service_order import ServiceOrder, ServiceOrderAuditAction, ServiceOrderStatus
from src.models.trip import Trip, TripStatus
from src.models.trip_evidence import TripEvidence
from src.models.truck import Truck, TruckStatus
from src.schemas.quote import QuoteLineInput
from src.schemas.trip import CompleteTripRequest
from src.services.customer_service import ConcurrencyConflictError, CustomerService
from src.services.delivery_service import DeliveryService
from src.services.quote_service import QuoteService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_order_service import ServiceOrderService
from src.services.surcharge_service import SurchargeService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _create_order(db: Session, *, service_type: str, sal_user_id: int):
    seed_public_contents(db)
    seed_demo_customers(db)
    cust_list, _ = CustomerService(db).list_customers(status="ACTIVE", search="CUS-DEMO-001")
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
                "pickup_location": "Kho Q7",
                "dropoff_location": "Cảng Cát Lái",
                "cargo_description": "Thép đóng kiện",
                "estimated_weight_kg": 2000,
                "expected_pickup_time": _future_iso(24),
            }
        )
    elif service_type == "RENTAL":
        payload.update(
            {
                "desired_vehicle_type": "Xe 3.5T",
                "expected_start_time": _future_iso(24),
                "expected_end_time": _future_iso(72),
                "rental_purpose": "Chở hàng nội bộ",
            }
        )
    else:
        payload.update(
            {
                "cargo_description": "Hàng điện tử",
                "expected_inbound_time": _future_iso(24),
                "expected_outbound_time": _future_iso(96),
                "lot_lines": [{"item_description": "Thùng", "counting_unit": "CARTON", "quantity": 10}],
            }
        )

    req = intake.create_internal_request(payload, actor_user_id=sal_user_id, actor_username="sal_test")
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
        scope_summary=f"Phạm vi {service_type}",
        expected_schedule_summary="03/12/2026",
        valid_until=today_hcm + timedelta(days=5),
        conditions="Thanh toán đúng hạn",
        internal_notes=None,
        lines=[QuoteLineInput(description="Cước gốc", unit="Gói", quantity=Decimal("1"), unit_price_vnd=10000000)],
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    issued = qsvc.issue_quote(draft.quote_code, version=draft.version, actor_user_id=sal_user_id, actor_username="sal_test")
    return ServiceOrderService(db).confirm_quote_and_create_order(
        issued.quote_code,
        payment_due_date=today_hcm + timedelta(days=10),
        quote_version=issued.version,
        contact_channel="EMAIL",
        feedback_content="Xác nhận đơn",
        shipper_name="Kho A" if service_type == "FREIGHT" else None,
        shipper_phone="0901112223" if service_type == "FREIGHT" else None,
        consignee_name="Kho B" if service_type == "FREIGHT" else None,
        consignee_phone="0904445556" if service_type == "FREIGHT" else None,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
        actor_role="SAL",
    )


def test_propose_surcharge_role_scoping_evidence_and_closed_order_guards(
    db_session: Session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("SURCHARGE_EVIDENCE_UPLOAD_DIR", str(tmp_path))
    sal = seed_test_users["sal"]
    dsp = seed_test_users["dsp"]
    whs = seed_test_users["whs"]
    mgr = seed_test_users["mgr"]
    fin = seed_test_users["fin"]
    adm = seed_test_users["adm"]

    freight_order = _create_order(db_session, service_type="FREIGHT", sal_user_id=sal.id)
    whs_order = _create_order(db_session, service_type="WAREHOUSE", sal_user_id=sal.id)
    ssvc = SurchargeService(db_session)

    # DSP allowed on FREIGHT, blocked on WAREHOUSE
    s1 = ssvc.create_surcharge(
        freight_order.order_code,
        reason="Phí chờ bến bãi ngoài giờ 3 tiếng",
        amount_vnd=800000,
        notes="Có xác nhận thủ kho",
        evidence_filename="bienban.png",
        evidence_bytes=PNG_BYTES,
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert s1.status == SurchargeStatus.PENDING.value
    assert s1.amount_vnd == 800000
    assert s1.surcharge_code.startswith("SUR-")

    with pytest.raises(PermissionDeniedError):
        ssvc.create_surcharge(
            whs_order.order_code,
            reason="DSP thử gửi đơn kho",
            amount_vnd=200000,
            evidence_filename="a.png",
            evidence_bytes=PNG_BYTES,
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # WHS allowed on WAREHOUSE, blocked on FREIGHT
    s2 = ssvc.create_surcharge(
        whs_order.order_code,
        reason="Phí kiểm đếm phát sinh 5 pallet lẻ",
        amount_vnd=500000,
        evidence_filename="whs.png",
        evidence_bytes=PNG_BYTES,
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert s2.status == SurchargeStatus.PENDING.value

    with pytest.raises(PermissionDeniedError):
        ssvc.create_surcharge(
            freight_order.order_code,
            reason="WHS thử gửi đơn vận tải",
            amount_vnd=200000,
            evidence_filename="a.png",
            evidence_bytes=PNG_BYTES,
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # MGR, FIN, ADM blocked from creating surcharge proposals
    for role_user in (mgr, fin, adm):
        with pytest.raises(PermissionDeniedError):
            ssvc.create_surcharge(
                freight_order.order_code,
                reason="Vai trò không được đề nghị",
                amount_vnd=100000,
                evidence_filename="a.png",
                evidence_bytes=PNG_BYTES,
                actor_user_id=role_user.id,
                actor_username=role_user.username,
                actor_role=role_user.role,
            )

    # Invalid file (spoofed HTML) & non-positive amount rejected, no file leak
    before_files = set(tmp_path.iterdir())
    with pytest.raises(BusinessRuleViolationError, match="PDF/JPG/PNG"):
        ssvc.create_surcharge(
            freight_order.order_code,
            reason="Tệp giả mạo",
            amount_vnd=300000,
            evidence_filename="bad.png",
            evidence_bytes=b"<html>evil</html>",
            actor_user_id=sal.id,
            actor_username=sal.username,
            actor_role="SAL",
        )
    assert set(tmp_path.iterdir()) == before_files

    with pytest.raises(BusinessRuleViolationError):
        ssvc.create_surcharge(
            freight_order.order_code,
            reason="Số tiền 0",
            amount_vnd=0,
            evidence_filename="ok.png",
            evidence_bytes=PNG_BYTES,
            actor_user_id=sal.id,
            actor_username=sal.username,
            actor_role="SAL",
        )

    # Closed orders (COMPLETED / CANCELLED) block creating new surcharges
    whs_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == whs_order.order_code).one()
    whs_row.status = ServiceOrderStatus.COMPLETED.value
    db_session.commit()
    with pytest.raises(BusinessRuleViolationError, match="COMPLETED|CANCELLED"):
        ssvc.create_surcharge(
            whs_order.order_code,
            reason="Đơn đã đóng",
            amount_vnd=400000,
            evidence_filename="ok.png",
            evidence_bytes=PNG_BYTES,
            actor_user_id=sal.id,
            actor_username=sal.username,
            actor_role="SAL",
        )


def test_mgr_approval_br13_paid_to_partially_paid_double_approve_and_completion_gate(
    db_session: Session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("SURCHARGE_EVIDENCE_UPLOAD_DIR", str(tmp_path))
    sal = seed_test_users["sal"]
    dsp = seed_test_users["dsp"]
    mgr = seed_test_users["mgr"]
    whs = seed_test_users["whs"]
    fin = seed_test_users["fin"]

    order_detail = _create_order(db_session, service_type="FREIGHT", sal_user_id=sal.id)
    osvc = ServiceOrderService(db_session)
    ssvc = SurchargeService(db_session)

    # Simulate base invoice already fully collected (PAID) while operations still running
    order_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == order_detail.order_code).one()
    order_row.collected_amount_vnd = order_row.locked_amount_vnd  # 10,000,000 collected
    trip = db_session.query(Trip).filter(Trip.id == order_row.linked_trip_id).one()
    trip.status = TripStatus.DELIVERED.value
    trip.actual_delivery_time = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1)
    db_session.add(
        TripEvidence(
            trip_id=trip.id,
            file_name="pod.pdf",
            file_path="pod_test.pdf",
            mime_type="application/pdf",
            file_size_bytes=1024,
            uploaded_by_user_id=dsp.id,
        )
    )
    db_session.commit()
    assert osvc.get_order_detail(order_detail.order_code, actor_role="SAL").financial.payment_status == "PAID"

    # Propose 2 surcharges (PENDING) -> receivable unchanged & TRN-04 complete_trip BLOCKED
    s_app = ssvc.create_surcharge(
        order_detail.order_code,
        reason="Phí neo xe qua đêm",
        amount_vnd=1500000,
        evidence_filename="s1.png",
        evidence_bytes=PNG_BYTES,
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    s_rej = ssvc.create_surcharge(
        order_detail.order_code,
        reason="Phí đề xuất không hợp lệ",
        amount_vnd=900000,
        evidence_filename="s2.png",
        evidence_bytes=PNG_BYTES,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert osvc.get_order_detail(order_detail.order_code, actor_role="SAL").financial.total_receivable_vnd == 10000000

    # FR-006: DeliveryService.complete_trip BLOCKED while PENDING surcharges exist
    dsvc = DeliveryService(db_session)
    with pytest.raises(BusinessRuleViolationError, match="PENDING|phụ phí"):
        dsvc.complete_trip(
            trip.id,
            CompleteTripRequest(actual_completed_time=datetime.now(), notes="Hoàn tất"),
            user_id=dsp.id,
        )

    # Non-MGR cannot approve
    for role in ("SAL", "DSP", "WHS", "FIN", "ADM"):
        with pytest.raises(PermissionDeniedError):
            ssvc.review_surcharge(
                s_app.surcharge_code,
                decision="APPROVED",
                review_notes="Lén duyệt",
                version=s_app.version,
                actor_user_id=sal.id,
                actor_username="bad",
                actor_role=role,
            )

    # MGR APPROVES s_app -> receivable increases by 1.5M and PAID reverts to PARTIALLY_PAID!
    approved = ssvc.review_surcharge(
        s_app.surcharge_code,
        decision="APPROVED",
        review_notes="Xác nhận hợp lệ theo biên bản",
        version=s_app.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )
    assert approved.status == SurchargeStatus.APPROVED.value

    updated_order = osvc.get_order_detail(order_detail.order_code, actor_role="SAL")
    assert updated_order.financial.approved_surcharges_vnd == 1500000
    assert updated_order.financial.total_receivable_vnd == 11500000
    assert updated_order.financial.remaining_amount_vnd == 1500000
    assert updated_order.financial.payment_status == "PARTIALLY_PAID"
    assert any(a.action == ServiceOrderAuditAction.SURCHARGE_APPROVED.value for a in updated_order.audit_logs)

    # Replay / double approve with old or new version BLOCKED -> amount NEVER added twice!
    with pytest.raises((ConcurrencyConflictError, BusinessRuleViolationError)):
        ssvc.review_surcharge(
            s_app.surcharge_code,
            decision="APPROVED",
            review_notes="Duyệt lại lần 2",
            version=s_app.version,
            actor_user_id=mgr.id,
            actor_username=mgr.username,
            actor_role="MGR",
        )
    assert osvc.get_order_detail(order_detail.order_code, actor_role="SAL").financial.approved_surcharges_vnd == 1500000

    # Reject without reason blocked -> with reason succeeds -> total unchanged -> now PENDING == 0 so complete_trip SUCCEEDS!
    with pytest.raises(BusinessRuleViolationError, match="lý do"):
        ssvc.review_surcharge(
            s_rej.surcharge_code,
            decision="REJECTED",
            review_notes="",
            version=s_rej.version,
            actor_user_id=mgr.id,
            actor_username=mgr.username,
            actor_role="MGR",
        )
    rejected = ssvc.review_surcharge(
        s_rej.surcharge_code,
        decision="REJECTED",
        review_notes="Không có xác nhận của khách hàng",
        version=s_rej.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )
    assert rejected.status == SurchargeStatus.REJECTED.value
    assert osvc.get_order_detail(order_detail.order_code, actor_role="SAL").financial.total_receivable_vnd == 11500000

    # Evidence download RBAC
    raw, orig, mime = ssvc.get_evidence_file(s_app.surcharge_code, actor_role="FIN")
    assert raw == PNG_BYTES and mime == "image/png"
    with pytest.raises(PermissionDeniedError):
        ssvc.get_evidence_file(s_app.surcharge_code, actor_role="WHS")  # WHS cannot view FREIGHT surcharge evidence

    # Pending == 0 -> TRN-04 complete_trip succeeds!
    completed_trip = dsvc.complete_trip(
        trip.id,
        CompleteTripRequest(actual_completed_time=datetime.now(), notes="Đã xử lý hết phụ phí"),
        user_id=dsp.id,
    )
    assert completed_trip.status == TripStatus.COMPLETED.value
