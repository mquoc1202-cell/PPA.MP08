from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.security import PermissionDeniedError
from src.core.seed import seed_demo_customers, seed_public_contents
from src.models.order_surcharge import SurchargeStatus
from src.models.service_order import ServiceOrder, ServiceOrderAuditAction, ServiceOrderAuditLog, ServiceOrderStatus
from src.models.trip import Trip, TripStatus
from src.schemas.payment_receivable import CreateCancellationExceptionRequest
from src.schemas.quote import QuoteLineInput
from src.services.customer_service import CustomerService
from src.services.order_cancellation_service import OrderCancellationService
from src.services.quote_service import QuoteService
from src.services.receivable_service import ReceivableService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_order_service import ServiceOrderService
from src.services.surcharge_service import SurchargeService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _create_priced_order(
    db: Session,
    *,
    service_type: str = "FREIGHT",
    sal_user_id: int,
    unit_price_vnd: int = 2_000_000,
    with_superseded_quote: bool = True,
):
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
                "cargo_description": "Thép đóng kiện PAY-01",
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
                "rental_purpose": "Chở hàng nội bộ PAY-01",
            }
        )
    else:
        payload.update(
            {
                "cargo_description": "Hàng điện tử PAY-01",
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

    if with_superseded_quote:
        old_draft = qsvc.create_draft_quote(
            request_code=clar.request_code,
            scope_summary=f"Bản nháp cũ {service_type}",
            expected_schedule_summary="03/12/2026",
            valid_until=today_hcm + timedelta(days=5),
            conditions="Điều kiện cũ",
            internal_notes=None,
            lines=[
                QuoteLineInput(
                    description="Giá báo giá cũ (sẽ bị thay thế)",
                    unit="Gói",
                    quantity=Decimal("1"),
                    unit_price_vnd=1_500_000,
                )
            ],
            actor_user_id=sal_user_id,
            actor_username="sal_test",
        )
        qsvc.issue_quote(
            old_draft.quote_code,
            version=old_draft.version,
            actor_user_id=sal_user_id,
            actor_username="sal_test",
        )

    draft = qsvc.create_draft_quote(
        request_code=clar.request_code,
        scope_summary=f"Phạm vi {service_type}",
        expected_schedule_summary="05/12/2026",
        valid_until=today_hcm + timedelta(days=5),
        conditions="Thanh toán đúng hạn",
        internal_notes=None,
        lines=[
            QuoteLineInput(
                description="Cước dịch vụ chính thức",
                unit="Gói",
                quantity=Decimal("1"),
                unit_price_vnd=unit_price_vnd,
            )
        ],
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    issued = qsvc.issue_quote(
        draft.quote_code,
        version=draft.version,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    return ServiceOrderService(db).confirm_quote_and_create_order(
        issued.quote_code,
        payment_due_date=today_hcm + timedelta(days=10),
        quote_version=issued.version,
        contact_channel="EMAIL",
        feedback_content="Xác nhận đơn PAY-01",
        shipper_name="Kho A" if service_type == "FREIGHT" else None,
        shipper_phone="0901112223" if service_type == "FREIGHT" else None,
        consignee_name="Kho B" if service_type == "FREIGHT" else None,
        consignee_phone="0904445556" if service_type == "FREIGHT" else None,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
        actor_role="SAL",
    )


def test_pay01_mandatory_reconciliation_example_br13_and_neg16(
    db_session: Session, seed_test_users, tmp_path: Path, monkeypatch
):
    """
    Mandatory example (docs/06_Payment_Tracking.pdf / NEG-16):
    Locked quote 2,000,000 + APPROVED surcharge 200,000 + PENDING surcharge 100,000
    (+ superseded old quote 1,500,000) -> total_receivable = 2,200,000;
    Rejecting the 100,000 PENDING surcharge keeps total_receivable at 2,200,000.
    """
    monkeypatch.setenv("SURCHARGE_EVIDENCE_UPLOAD_DIR", str(tmp_path))
    sal = seed_test_users["sal"]
    mgr = seed_test_users["mgr"]
    order = _create_priced_order(
        db_session, service_type="FREIGHT", sal_user_id=sal.id, unit_price_vnd=2_000_000
    )

    sur_svc = SurchargeService(db_session)
    s_app = sur_svc.create_surcharge(
        order.order_code,
        reason="Phụ phí bốc xếp ngoài giờ",
        amount_vnd=200_000,
        evidence_filename="s1.png",
        evidence_bytes=PNG_BYTES,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    sur_svc.review_surcharge(
        s_app.surcharge_code,
        decision=SurchargeStatus.APPROVED.value,
        review_notes="Hợp lệ",
        version=s_app.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )

    s_pend = sur_svc.create_surcharge(
        order.order_code,
        reason="Phụ phí chờ cảng đang xét",
        amount_vnd=100_000,
        evidence_filename="s2.png",
        evidence_bytes=PNG_BYTES,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )

    rec_svc = ReceivableService(db_session)
    det = rec_svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert det.locked_amount_vnd == 2_000_000
    assert det.approved_surcharges_vnd == 200_000
    assert det.total_receivable_vnd == 2_200_000
    assert det.collected_amount_vnd == 0
    assert det.remaining_amount_vnd == 2_200_000
    assert det.payment_status == "UNPAID"
    assert det.pending_surcharges_count == 1
    assert det.can_edit_pricing_sources is False
    assert len(det.approved_surcharges) == 1
    assert det.approved_surcharges[0].surcharge_code == s_app.surcharge_code
    assert det.approved_surcharges[0].included_in_receivable is True
    assert len(det.non_approved_surcharges) == 1
    assert det.non_approved_surcharges[0].surcharge_code == s_pend.surcharge_code
    assert det.non_approved_surcharges[0].included_in_receivable is False
    assert len(det.reference_other_quotes) == 1
    assert det.reference_other_quotes[0].status == "SUPERSEDED"

    # Rejecting the PENDING 100,000 surcharge does NOT change total_receivable_vnd (2,200,000)
    sur_svc.review_surcharge(
        s_pend.surcharge_code,
        decision=SurchargeStatus.REJECTED.value,
        review_notes="Không đủ căn cứ chứng từ.",
        version=s_pend.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )
    det_after = rec_svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert det_after.total_receivable_vnd == 2_200_000
    assert det_after.pending_surcharges_count == 0
    assert len(det_after.non_approved_surcharges) == 1
    assert det_after.non_approved_surcharges[0].status == "REJECTED"
    assert det_after.non_approved_surcharges[0].included_in_receivable is False


def test_pay01_completed_order_retains_unpaid_balance_br06(
    db_session: Session, seed_test_users
):
    sal = seed_test_users["sal"]
    order = _create_priced_order(
        db_session, service_type="FREIGHT", sal_user_id=sal.id, unit_price_vnd=2_500_000
    )
    order_db = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == order.order_code).one()
    order_db.status = ServiceOrderStatus.COMPLETED.value
    trip = db_session.get(Trip, order_db.linked_trip_id)
    trip.status = TripStatus.COMPLETED.value
    db_session.commit()

    det = ReceivableService(db_session).get_receivable_detail(order.order_code, actor_role="FIN")
    assert det.order_status == "COMPLETED"
    assert det.total_receivable_vnd == 2_500_000
    assert det.collected_amount_vnd == 0
    assert det.remaining_amount_vnd == 2_500_000
    assert det.payment_status == "UNPAID"


def test_pay01_partially_paid_and_paid_status_derivation(
    db_session: Session, seed_test_users
):
    sal = seed_test_users["sal"]
    order = _create_priced_order(
        db_session, service_type="FREIGHT", sal_user_id=sal.id, unit_price_vnd=2_000_000
    )
    order_db = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == order.order_code).one()
    order_db.collected_amount_vnd = 800_000
    db_session.commit()

    svc = ReceivableService(db_session)
    det_partial = svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert det_partial.remaining_amount_vnd == 1_200_000
    assert det_partial.payment_status == "PARTIALLY_PAID"

    order_db.collected_amount_vnd = 2_000_000
    db_session.commit()
    det_paid = svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert det_paid.remaining_amount_vnd == 0
    assert det_paid.payment_status == "PAID"


def test_pay01_cancelled_order_zero_effective_receivable_preserves_history(
    db_session: Session, seed_test_users
):
    sal = seed_test_users["sal"]
    mgr = seed_test_users["mgr"]
    order = _create_priced_order(
        db_session, service_type="FREIGHT", sal_user_id=sal.id, unit_price_vnd=3_000_000
    )

    cancel_svc = OrderCancellationService(db_session)
    cancel_svc.cancel_order(
        order.order_code,
        reason="Chấp thuận hủy đơn trước điều phối",
        version=order.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )

    rec_svc = ReceivableService(db_session)
    # Excluded by default from active receivables list
    active_items, totals, total_count = rec_svc.list_receivables(actor_role="FIN")
    assert all(it.order_code != order.order_code for it in active_items)
    assert totals.active_order_count == total_count

    # Accessible via include_cancelled=True and direct detail lookup with original locked_amount_vnd preserved
    all_items, _, _ = rec_svc.list_receivables(include_cancelled=True, actor_role="FIN")
    assert any(it.order_code == order.order_code for it in all_items)

    det = rec_svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert det.order_status == "CANCELLED"
    assert det.is_receivable_active is False
    assert det.total_receivable_vnd == 0
    assert det.remaining_amount_vnd == 0
    assert det.payment_status == "NOT_APPLICABLE"
    assert det.is_payment_overdue is False
    assert det.locked_amount_vnd == 3_000_000
    assert len(det.locked_quote_lines) == 1
    assert det.can_create_cancellation_exception is True


def test_pay01_create_cancellation_exception_success_and_idempotency(
    db_session: Session, seed_test_users
):
    sal = seed_test_users["sal"]
    mgr = seed_test_users["mgr"]
    fin = seed_test_users["fin"]
    order = _create_priced_order(
        db_session, service_type="FREIGHT", sal_user_id=sal.id, unit_price_vnd=3_000_000
    )
    cancel_svc = OrderCancellationService(db_session)
    cancel_svc.cancel_order(
        order.order_code,
        reason="Khách đổi kế hoạch trước nhận hàng",
        version=order.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )

    rec_svc = ReceivableService(db_session)
    exc = rec_svc.create_cancellation_exception(
        order.order_code,
        CreateCancellationExceptionRequest(
            amount_vnd=500_000,
            reason="Phí bồi thường hủy sát giờ theo biên bản thỏa thuận.",
            reference_note="BB-NGOAILE-01",
            idempotency_key="exc-idem-01",
        ),
        actor_user_id=fin.id,
        actor_username=fin.username,
        actor_role="FIN",
    )
    assert exc.amount_vnd == 500_000
    assert exc.status == "APPROVED"
    assert exc.approved_by_username == fin.username
    assert exc.idempotent_replay is False

    # Replay same idempotency_key returns existing exception cleanly
    replay = rec_svc.create_cancellation_exception(
        order.order_code,
        CreateCancellationExceptionRequest(
            amount_vnd=500_000,
            reason="Gửi lặp",
            reference_note="BB-NGOAILE-01",
            idempotency_key="exc-idem-01",
        ),
        actor_user_id=fin.id,
        actor_username=fin.username,
        actor_role="FIN",
    )
    assert replay.idempotent_replay is True
    assert replay.exception_code == exc.exception_code

    det = rec_svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert det.total_receivable_vnd == 0
    assert det.payment_status == "NOT_APPLICABLE"
    assert det.exception_obligations_count == 1
    assert det.exception_total_vnd == 500_000

    order_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == order.order_code).one()
    audits = (
        db_session.query(ServiceOrderAuditLog)
        .filter(
            ServiceOrderAuditLog.service_order_id == order_row.id,
            ServiceOrderAuditLog.action == ServiceOrderAuditAction.FINANCE_EXCEPTION_APPROVED.value,
        )
        .all()
    )
    assert len(audits) == 1


def test_pay01_reject_exception_on_non_cancelled_order_and_xss_payload(
    db_session: Session, seed_test_users
):
    sal = seed_test_users["sal"]
    fin = seed_test_users["fin"]
    order = _create_priced_order(
        db_session, service_type="FREIGHT", sal_user_id=sal.id, unit_price_vnd=2_000_000
    )

    with pytest.raises(ValidationError):
        CreateCancellationExceptionRequest(
            amount_vnd=0,
            reason="Số tiền bằng 0",
        )
    with pytest.raises(ValidationError):
        CreateCancellationExceptionRequest(
            amount_vnd=100_000,
            reason="<script>alert(1)</script> XSS",
        )

    rec_svc = ReceivableService(db_session)
    with pytest.raises(BusinessRuleViolationError, match="CANCELLED"):
        rec_svc.create_cancellation_exception(
            order.order_code,
            CreateCancellationExceptionRequest(
                amount_vnd=100_000,
                reason="Đơn đang mở không được tạo ngoại lệ hủy.",
            ),
            actor_user_id=fin.id,
            actor_username=fin.username,
            actor_role="FIN",
        )

    with pytest.raises(PermissionDeniedError):
        rec_svc.list_receivables(actor_role="DSP")
