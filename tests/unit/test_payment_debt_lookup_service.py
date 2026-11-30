from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError, ConflictError
from src.core.seed import seed_demo_customers, seed_public_contents
from src.models.order_surcharge import SurchargeStatus
from src.models.service_order import ServiceOrder, ServiceOrderAuditAction, ServiceOrderAuditLog
from src.schemas.customer import CustomerCreateRequest
from src.schemas.payment_receivable import UpdatePaymentDueDateRequest
from src.schemas.payment_transaction import RecordPaymentRequest, ReversePaymentRequest
from src.schemas.quote import QuoteLineInput
from src.services.customer_service import CustomerService
from src.services.order_cancellation_service import OrderCancellationService
from src.services.payment_service import PaymentService
from src.services.quote_service import QuoteService
from src.services.receivable_service import ReceivableService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_order_service import ServiceOrderService
from src.services.surcharge_service import SurchargeService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _past_paid_at(minutes_ago: int = 5) -> datetime:
    return datetime.now(HCM_TZ) - timedelta(minutes=minutes_ago)


def _create_order_for_customer(
    db: Session,
    *,
    customer_search: str = "CUS-DEMO-001",
    service_type: str = "FREIGHT",
    sal_user_id: int,
    lines_prices: list[int] | None = None,
    due_days_offset: int = 0,
):
    seed_public_contents(db)
    seed_demo_customers(db)
    csvc = CustomerService(db)
    found = csvc.list_customers(status="ACTIVE", search=customer_search)[0]
    if found:
        cust = found[0]
    else:
        cust = csvc.create_customer(
            CustomerCreateRequest(
                customer_type="BUSINESS",
                name=f"Khách hàng {customer_search}",
                contact_name="Chị Nga",
                phone="0938111222",
            ),
            actor_user_id=sal_user_id,
            actor_username="sal_test",
        )
    intake = ServiceRequestIntakeService(db)
    payload = {
        "service_type": service_type,
        "customer_name": cust.name,
        "contact_name": "Anh Tuấn",
        "phone": "0912345678",
        "customer_id": cust.id,
    }
    if service_type == "FREIGHT":
        payload.update(
            {
                "pickup_location": "Kho Q7",
                "dropoff_location": "Cảng Cát Lái",
                "cargo_description": "Hàng PAY-04",
                "estimated_weight_kg": 1500,
                "expected_pickup_time": _future_iso(24),
            }
        )
    elif service_type == "RENTAL":
        payload.update(
            {
                "desired_vehicle_type": "Xe 3.5T",
                "expected_start_time": _future_iso(24),
                "expected_end_time": _future_iso(72),
                "rental_purpose": "Thuê xe PAY-04",
            }
        )
    else:
        payload.update(
            {
                "cargo_description": "Hàng kho PAY-04",
                "expected_inbound_time": _future_iso(24),
                "expected_outbound_time": _future_iso(96),
                "lot_lines": [{"item_description": "Thùng", "counting_unit": "CARTON", "quantity": 5}],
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
    prices = lines_prices or [1_000_000]
    q_lines = [
        QuoteLineInput(
            description=f"Hạng mục phí #{idx + 1}",
            unit="Gói",
            quantity=Decimal("1"),
            unit_price_vnd=p,
        )
        for idx, p in enumerate(prices)
    ]
    draft = qsvc.create_draft_quote(
        request_code=clar.request_code,
        scope_summary=f"Phạm vi PAY-04 {service_type}",
        expected_schedule_summary="10/12/2026",
        valid_until=today_hcm + timedelta(days=5),
        conditions="Thanh toán đúng hạn",
        internal_notes=None,
        lines=q_lines,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    issued = qsvc.issue_quote(
        draft.quote_code,
        version=draft.version,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    order = ServiceOrderService(db).confirm_quote_and_create_order(
        issued.quote_code,
        payment_due_date=today_hcm,
        quote_version=issued.version,
        contact_channel="PHONE",
        feedback_content="Xác nhận đơn PAY-04",
        shipper_name="Kho A" if service_type == "FREIGHT" else None,
        shipper_phone="0901112223" if service_type == "FREIGHT" else None,
        consignee_name="Kho B" if service_type == "FREIGHT" else None,
        consignee_phone="0904445556" if service_type == "FREIGHT" else None,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
        actor_role="SAL",
    )
    if due_days_offset != 0:
        so_row = db.query(ServiceOrder).filter(ServiceOrder.order_code == order.order_code).one()
        so_row.payment_due_date = today_hcm + timedelta(days=due_days_offset)
        db.commit()
    return order, cust.id


def test_pay04_overdue_flag_boundary_neg20_and_post_paid_surcharge_reopen(
    db_session: Session, seed_test_users, tmp_path: Path, monkeypatch
):
    """
    NEG-20 boundary check:
    - Order due TODAY with remaining > 0 -> is_payment_overdue = False
    - Order due YESTERDAY with remaining > 0 -> is_payment_overdue = True
    - Order due PAST & PAID -> is_payment_overdue = False; then surcharge APPROVED -> True
    - Cancelled order due PAST -> is_payment_overdue = False
    """
    monkeypatch.setenv("SURCHARGE_EVIDENCE_UPLOAD_DIR", str(tmp_path / "sur"))

    o_today, _ = _create_order_for_customer(
        db_session,
        service_type="FREIGHT",
        sal_user_id=seed_test_users["sal"].id,
        lines_prices=[1_500_000],
        due_days_offset=0,
    )
    o_yest, _ = _create_order_for_customer(
        db_session,
        service_type="RENTAL",
        sal_user_id=seed_test_users["sal"].id,
        lines_prices=[2_000_000],
        due_days_offset=-1,
    )
    o_paid, _ = _create_order_for_customer(
        db_session,
        service_type="FREIGHT",
        sal_user_id=seed_test_users["sal"].id,
        lines_prices=[1_000_000],
        due_days_offset=-2,
    )
    o_cancel, _ = _create_order_for_customer(
        db_session,
        service_type="WAREHOUSE",
        sal_user_id=seed_test_users["sal"].id,
        lines_prices=[900_000],
        due_days_offset=-3,
    )

    pay_svc = PaymentService(db_session)
    pay_svc.record_collection(
        o_yest.order_code,
        RecordPaymentRequest(amount_vnd=800_000, actual_paid_at=_past_paid_at(10), payment_method="CASH"),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    pay_svc.record_collection(
        o_paid.order_code,
        RecordPaymentRequest(amount_vnd=1_000_000, actual_paid_at=_past_paid_at(10), payment_method="CASH"),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    OrderCancellationService(db_session).cancel_order(
        o_cancel.order_code,
        reason="Khách hủy đơn trước thực hiện",
        version=o_cancel.version,
        actor_user_id=seed_test_users["mgr"].id,
        actor_username="mgr_test",
        actor_role="MGR",
    )

    rec_svc = ReceivableService(db_session)
    items, totals, _ = rec_svc.list_receivables(actor_role="FIN", include_cancelled=True)
    by_code = {i.order_code: i for i in items}

    assert by_code[o_today.order_code].is_payment_overdue is False
    assert by_code[o_yest.order_code].is_payment_overdue is True
    assert by_code[o_paid.order_code].is_payment_overdue is False
    assert by_code[o_cancel.order_code].is_payment_overdue is False
    assert totals.overdue_count == 1
    assert totals.overdue_remaining_vnd == 1_200_000

    # Approving a new surcharge on past-due PAID order reopens remaining > 0 and turns overdue ON
    sur_svc = SurchargeService(db_session)
    s_new = sur_svc.create_surcharge(
        o_paid.order_code,
        reason="Phí phát sinh sau giao",
        amount_vnd=250_000,
        notes=None,
        evidence_filename="sur.png",
        evidence_bytes=PNG_BYTES,
        actor_user_id=seed_test_users["dsp"].id,
        actor_username="dsp_test",
        actor_role="DSP",
    )
    sur_svc.review_surcharge(
        s_new.surcharge_code,
        decision=SurchargeStatus.APPROVED.value,
        review_notes="OK",
        version=s_new.version,
        actor_user_id=seed_test_users["mgr"].id,
        actor_username="mgr_test",
        actor_role="MGR",
    )
    reopened = rec_svc.get_receivable_detail(o_paid.order_code, actor_role="FIN")
    assert reopened.remaining_amount_vnd == 250_000
    assert reopened.is_payment_overdue is True


def test_pay04_multi_filter_totals_match_full_set_without_double_count_or_reversal_addition(
    db_session: Session, seed_test_users
):
    """
    POL-ADM-002 & PAY-04 reconciliation:
    - Multi-line order + reversal + recollection + multiple customers + pagination (page_size=2)
    - Aggregate totals reflect full filtered set, never double-count lines, never add reversals as positive cash.
    """
    o1, cust1_id = _create_order_for_customer(
        db_session,
        customer_search="CUS-DEMO-001",
        service_type="FREIGHT",
        sal_user_id=seed_test_users["sal"].id,
        lines_prices=[1_200_000, 800_000],  # multi-line = 2,000,000
        due_days_offset=-1,  # overdue
    )
    o2, _ = _create_order_for_customer(
        db_session,
        customer_search="CUS-DEMO-001",
        service_type="RENTAL",
        sal_user_id=seed_test_users["sal"].id,
        lines_prices=[1_500_000],
        due_days_offset=3,  # not overdue
    )
    o3, cust2_id = _create_order_for_customer(
        db_session,
        customer_search="CUS-DEMO-002",
        service_type="WAREHOUSE",
        sal_user_id=seed_test_users["sal"].id,
        lines_prices=[3_000_000],
        due_days_offset=-2,  # overdue
    )

    pay_svc = PaymentService(db_session)
    # On o1: collect 1,000,000 -> reverse 1,000,000 -> collect 500,000 => net collected = 500,000
    tx_wrong = pay_svc.record_collection(
        o1.order_code,
        RecordPaymentRequest(amount_vnd=1_000_000, actual_paid_at=_past_paid_at(20), payment_method="CASH"),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    pay_svc.reverse_collection(
        tx_wrong.transaction_code,
        ReversePaymentRequest(reason="Đảo khoản thu sai trước khi ghi lại"),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    pay_svc.record_collection(
        o1.order_code,
        RecordPaymentRequest(amount_vnd=500_000, actual_paid_at=_past_paid_at(10), payment_method="CASH"),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )

    rec_svc = ReceivableService(db_session)
    # Page size 2 over all 3 orders: page 1 has 2 items, totals still cover ALL 3 orders!
    page1_items, totals_all, total_cnt = rec_svc.list_receivables(
        actor_role="SAL", page=1, page_size=2
    )
    assert total_cnt == 3
    assert len(page1_items) == 2
    assert totals_all.active_order_count == 3
    assert totals_all.total_receivable_vnd == 6_500_000
    assert totals_all.total_collected_vnd == 500_000
    assert totals_all.total_remaining_vnd == 6_000_000
    assert totals_all.overdue_count == 2
    assert totals_all.overdue_remaining_vnd == 4_500_000  # 1,500,000 (o1) + 3,000,000 (o3)
    assert totals_all.snapshot_at_display != ""

    # Filter by customer_id = cust1_id
    c1_items, c1_totals, c1_cnt = rec_svc.list_receivables(
        actor_role="MGR", customer_id=cust1_id
    )
    assert c1_cnt == 2
    assert {i.order_code for i in c1_items} == {o1.order_code, o2.order_code}
    assert c1_totals.total_receivable_vnd == 3_500_000
    assert c1_totals.overdue_count == 1
    assert c1_totals.overdue_remaining_vnd == 1_500_000

    # Filter overdue_only=True + due_date_from..to
    today_hcm = datetime.now(HCM_TZ).date()
    ov_items, ov_totals, ov_cnt = rec_svc.list_receivables(
        actor_role="FIN",
        overdue_only=True,
        due_date_from=today_hcm - timedelta(days=5),
        due_date_to=today_hcm,
    )
    assert ov_cnt == 2
    assert {i.order_code for i in ov_items} == {o1.order_code, o3.order_code}
    assert ov_totals.total_remaining_vnd == 4_500_000
    assert cust2_id != cust1_id


def test_pay04_rejects_invalid_due_date_range(db_session: Session):
    today_hcm = datetime.now(HCM_TZ).date()
    with pytest.raises(BusinessRuleViolationError):
        ReceivableService(db_session).list_receivables(
            actor_role="FIN",
            due_date_from=today_hcm + timedelta(days=5),
            due_date_to=today_hcm,
        )


def test_pay04_sal_and_fin_update_due_date_preserves_overdue_history_and_ops_schedule(
    db_session: Session, seed_test_users
):
    today_hcm = datetime.now(HCM_TZ).date()
    order, _ = _create_order_for_customer(
        db_session,
        service_type="FREIGHT",
        sal_user_id=seed_test_users["sal"].id,
        lines_prices=[2_000_000],
        due_days_offset=-2,
    )
    so_before = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == order.order_code).one()
    orig_trip_pickup = so_before.trip.estimated_start_time
    orig_trip_delivery = so_before.trip.estimated_end_time

    rec_svc = ReceivableService(db_session)
    det0 = rec_svc.get_receivable_detail(order.order_code, actor_role="SAL")
    assert det0.is_payment_overdue is True
    assert det0.can_update_due_date is True

    # 1. SAL extends due date to today + 7 days -> overdue turns False, was_overdue_before preserved True
    ch1 = rec_svc.update_payment_due_date(
        order.order_code,
        UpdatePaymentDueDateRequest(
            payment_due_date=today_hcm + timedelta(days=7),
            reason="Khách hàng đề nghị gia hạn 7 ngày do chứng từ hải quan",
            version=det0.version,
            idempotency_key="due-sal-1",
        ),
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
        actor_role="SAL",
    )
    assert ch1.was_overdue_before is True
    assert ch1.remaining_amount_snapshot_vnd == 2_000_000
    assert ch1.updated_by_role == "SAL"

    det1 = rec_svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert det1.is_payment_overdue is False
    assert det1.can_update_due_date is True
    assert len(det1.due_date_history) == 1
    assert det1.due_date_history[0].was_overdue_before is True

    # 2. FIN updates due date further -> 2 audit history entries preserved, trip schedule untouched
    ch2 = rec_svc.update_payment_due_date(
        order.order_code,
        UpdatePaymentDueDateRequest(
            payment_due_date=today_hcm + timedelta(days=10),
            reason="Tài chính điều chỉnh hạn khớp ngày đối soát công nợ tháng",
            version=det1.version,
            idempotency_key="due-fin-2",
        ),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    assert ch2.was_overdue_before is False
    assert ch2.updated_by_role == "FIN"

    det2 = rec_svc.get_receivable_detail(order.order_code, actor_role="MGR")
    assert len(det2.due_date_history) == 2
    assert any(h.was_overdue_before is True for h in det2.due_date_history)
    assert det2.can_update_due_date is False  # MGR read-only

    db_session.refresh(so_before)
    assert so_before.trip.estimated_start_time == orig_trip_pickup
    assert so_before.trip.estimated_end_time == orig_trip_delivery

    audits = (
        db_session.query(ServiceOrderAuditLog)
        .filter(ServiceOrderAuditLog.action == ServiceOrderAuditAction.PAYMENT_DUE_DATE_UPDATED.value)
        .all()
    )
    assert len(audits) == 2


def test_pay04_due_date_update_rejects_cancelled_order_stale_version_and_supports_replay(
    db_session: Session, seed_test_users
):
    today_hcm = datetime.now(HCM_TZ).date()
    order_active, _ = _create_order_for_customer(
        db_session,
        service_type="RENTAL",
        sal_user_id=seed_test_users["sal"].id,
        lines_prices=[1_200_000],
        due_days_offset=0,
    )
    rec_svc = ReceivableService(db_session)
    det = rec_svc.get_receivable_detail(order_active.order_code, actor_role="FIN")

    upd = rec_svc.update_payment_due_date(
        order_active.order_code,
        UpdatePaymentDueDateRequest(
            payment_due_date=today_hcm + timedelta(days=5),
            reason="Cập nhật hạn thanh toán chuẩn",
            version=det.version,
            idempotency_key="due-idem-1",
        ),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    assert upd.idempotent_replay is False

    # Idempotent replay with original key
    rep = rec_svc.update_payment_due_date(
        order_active.order_code,
        UpdatePaymentDueDateRequest(
            payment_due_date=today_hcm + timedelta(days=5),
            reason="Cập nhật hạn thanh toán chuẩn",
            version=det.version,
            idempotency_key="due-idem-1",
        ),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    assert rep.idempotent_replay is True
    assert rep.id == upd.id

    # Stale version with new key -> ConflictError
    with pytest.raises(ConflictError):
        rec_svc.update_payment_due_date(
            order_active.order_code,
            UpdatePaymentDueDateRequest(
                payment_due_date=today_hcm + timedelta(days=9),
                reason="Thử ghi bằng version cũ",
                version=det.version,
                idempotency_key="due-stale-2",
            ),
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
            actor_role="SAL",
        )

    # Cancelled order -> BusinessRuleViolationError
    order_cancel, _ = _create_order_for_customer(
        db_session,
        service_type="WAREHOUSE",
        sal_user_id=seed_test_users["sal"].id,
        lines_prices=[900_000],
    )
    OrderCancellationService(db_session).cancel_order(
        order_cancel.order_code,
        reason="Hủy đơn trước thực hiện",
        version=order_cancel.version,
        actor_user_id=seed_test_users["mgr"].id,
        actor_username="mgr_test",
        actor_role="MGR",
    )
    det_cancel = rec_svc.get_receivable_detail(order_cancel.order_code, actor_role="FIN")
    assert det_cancel.can_update_due_date is False
    with pytest.raises(BusinessRuleViolationError):
        rec_svc.update_payment_due_date(
            order_cancel.order_code,
            UpdatePaymentDueDateRequest(
                payment_due_date=today_hcm + timedelta(days=4),
                reason="Thử sửa hạn đơn đã hủy",
                version=det_cancel.version,
            ),
            actor_user_id=seed_test_users["fin"].id,
            actor_username="fin_test",
            actor_role="FIN",
        )
