from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.core.database import Base
from src.core.exceptions import BusinessRuleViolationError, ConflictError
from src.core.security import hash_password
from src.core.seed import seed_demo_customers, seed_public_contents
from src.models.order_surcharge import SurchargeStatus
from src.models.payment_transaction import PaymentTransaction, PaymentTransactionType
from src.models.service_order import (
    ServiceOrder,
    ServiceOrderAuditAction,
    ServiceOrderAuditLog,
    ServiceOrderStatus,
)
from src.models.trip import TripStatus
from src.models.user import User
from src.schemas.payment_transaction import RecordPaymentRequest, ReversePaymentRequest
from src.schemas.quote import QuoteLineInput
from src.services.customer_service import CustomerService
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


def _create_priced_order(
    db: Session,
    *,
    service_type: str = "FREIGHT",
    sal_user_id: int,
    unit_price_vnd: int = 2_000_000,
):
    seed_public_contents(db)
    seed_demo_customers(db)
    cust = CustomerService(db).list_customers(status="ACTIVE", search="CUS-DEMO-001")[0][0]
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
                "cargo_description": "Thép đóng kiện PAY-03",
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
                "rental_purpose": "Chở hàng nội bộ PAY-03",
            }
        )
    else:
        payload.update(
            {
                "cargo_description": "Hàng điện tử PAY-03",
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
        feedback_content="Xác nhận đơn PAY-03",
        shipper_name="Kho A" if service_type == "FREIGHT" else None,
        shipper_phone="0901112223" if service_type == "FREIGHT" else None,
        consignee_name="Kho B" if service_type == "FREIGHT" else None,
        consignee_phone="0904445556" if service_type == "FREIGHT" else None,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
        actor_role="SAL",
    )


def test_pay03_mandatory_reconciliation_example_reverses_to_unpaid_and_keeps_evidence(
    db_session: Session, seed_test_users, tmp_path: Path, monkeypatch
):
    """
    Mandatory reconciliation example (docs/06_Payment_Tracking.pdf):
    Locked quote 2,000,000 + APPROVED surcharge 200,000 = 2,200,000;
    Collect 1,000,000 (with PNG evidence) -> collected=1,000,000, remaining=1,200,000 (PARTIALLY_PAID);
    Reverse that 1,000,000 -> original tx REVERSED (evidence preserved!), REVERSAL tx created,
    collected=0, remaining=2,200,000, payment_status=UNPAID, audit PAYMENT_REVERSED recorded.
    """
    monkeypatch.setenv("SURCHARGE_EVIDENCE_UPLOAD_DIR", str(tmp_path / "sur"))
    monkeypatch.setenv("PAYMENT_EVIDENCE_UPLOAD_DIR", str(tmp_path / "pay"))

    order = _create_priced_order(
        db_session,
        service_type="FREIGHT",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=2_000_000,
    )
    sur_svc = SurchargeService(db_session)
    app_sur = sur_svc.create_surcharge(
        order.order_code,
        reason="Phí bốc xếp được duyệt",
        amount_vnd=200_000,
        notes=None,
        evidence_filename="sur.png",
        evidence_bytes=PNG_BYTES,
        actor_user_id=seed_test_users["dsp"].id,
        actor_username="dsp_test",
        actor_role="DSP",
    )
    sur_svc.review_surcharge(
        app_sur.surcharge_code,
        decision=SurchargeStatus.APPROVED.value,
        review_notes="OK",
        version=app_sur.version,
        actor_user_id=seed_test_users["mgr"].id,
        actor_username="mgr_test",
        actor_role="MGR",
    )

    pay_svc = PaymentService(db_session)
    rec_svc = ReceivableService(db_session)

    orig_tx = pay_svc.record_collection(
        order.order_code,
        RecordPaymentRequest(
            amount_vnd=1_000_000,
            actual_paid_at=_past_paid_at(10),
            payment_method="BANK_TRANSFER",
            reference_code="VCB-WRONG-001",
            notes="Ghi nhầm số tiền thu",
        ),
        evidence_filename="receipt_orig.png",
        evidence_bytes=PNG_BYTES,
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    mid = rec_svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert mid.total_receivable_vnd == 2_200_000
    assert mid.collected_amount_vnd == 1_000_000
    assert mid.remaining_amount_vnd == 1_200_000
    assert mid.payment_status == "PARTIALLY_PAID"

    rev_tx = pay_svc.reverse_collection(
        orig_tx.transaction_code,
        ReversePaymentRequest(
            reason="Khách chuyển 1.200.000 nhưng nhập nhầm 1.000.000",
            idempotency_key="rev-ex-1",
        ),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    assert rev_tx.transaction_code.startswith("REV-")
    assert rev_tx.transaction_type == "REVERSAL"
    assert rev_tx.status == "POSTED"
    assert rev_tx.amount_vnd == 1_000_000
    assert rev_tx.reversed_transaction_code == orig_tx.transaction_code
    assert rev_tx.reversal_reason == "Khách chuyển 1.200.000 nhưng nhập nhầm 1.000.000"
    assert rev_tx.is_reversal is True
    assert rev_tx.can_reverse is False
    assert "không phát sinh lệnh hoàn tiền" in (rev_tx.reversal_notice or "").lower()

    # Original record preserved with REVERSED status & evidence intact
    orig_after = pay_svc.get_payment_detail(orig_tx.transaction_code, actor_role="FIN")
    assert orig_after.status == "REVERSED"
    assert orig_after.amount_vnd == 1_000_000
    assert orig_after.reversed_by_transaction_code == rev_tx.transaction_code
    assert orig_after.has_evidence is True
    assert orig_after.can_reverse is False
    ev_bytes, ev_name, _ = pay_svc.get_evidence_file(orig_tx.transaction_code, actor_role="FIN")
    assert ev_bytes == PNG_BYTES
    assert ev_name == "receipt_orig.png"

    after = rec_svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert after.collected_amount_vnd == 0
    assert after.remaining_amount_vnd == 2_200_000
    assert after.payment_status == "UNPAID"
    assert len(after.payment_transactions) == 2

    audits = (
        db_session.query(ServiceOrderAuditLog)
        .filter(ServiceOrderAuditLog.action == ServiceOrderAuditAction.PAYMENT_REVERSED.value)
        .all()
    )
    assert len(audits) == 1
    assert orig_tx.transaction_code in (audits[0].change_summary or "")


def test_pay03_partial_remaining_and_completed_order_stays_completed_br06(
    db_session: Session, seed_test_users
):
    """
    Order completed (COMPLETED) and PAID via two collections (600,000 + 400,000).
    Reversing 400,000 moves payment_status back to PARTIALLY_PAID (collected=600,000, remaining=400,000),
    and ServiceOrder.status & operational_status MUST stay COMPLETED (BR-06 / NEG-18).
    """
    order = _create_priced_order(
        db_session,
        service_type="FREIGHT",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=1_000_000,
    )
    pay_svc = PaymentService(db_session)
    rec_svc = ReceivableService(db_session)

    tx1 = pay_svc.record_collection(
        order.order_code,
        RecordPaymentRequest(
            amount_vnd=600_000,
            actual_paid_at=_past_paid_at(20),
            payment_method="CASH",
        ),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    tx2 = pay_svc.record_collection(
        order.order_code,
        RecordPaymentRequest(
            amount_vnd=400_000,
            actual_paid_at=_past_paid_at(10),
            payment_method="CASH",
        ),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )

    # Mark operational lifecycle COMPLETED
    so_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == order.order_code).one()
    so_row.status = ServiceOrderStatus.COMPLETED.value
    so_row.operational_status = TripStatus.COMPLETED.value
    so_row.trip.status = TripStatus.COMPLETED.value
    db_session.commit()

    before = rec_svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert before.order_status == "COMPLETED"
    assert before.payment_status == "PAID"

    pay_svc.reverse_collection(
        tx2.transaction_code,
        ReversePaymentRequest(reason="Đảo khoản thu thứ 2 do nhập sai chứng từ"),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )

    after = rec_svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert after.collected_amount_vnd == 600_000
    assert after.remaining_amount_vnd == 400_000
    assert after.payment_status == "PARTIALLY_PAID"
    assert after.order_status == "COMPLETED"
    assert after.operational_status == "COMPLETED"
    assert tx1.transaction_code in [t.transaction_code for t in after.payment_transactions]


def test_pay03_reject_double_reversal_partial_attempt_and_reversing_a_reversal(
    db_session: Session, seed_test_users
):
    with pytest.raises(ValidationError):
        ReversePaymentRequest(reason="Thử đảo một phần", amount_vnd=500_000)

    order = _create_priced_order(
        db_session,
        service_type="RENTAL",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=1_500_000,
    )
    pay_svc = PaymentService(db_session)
    orig = pay_svc.record_collection(
        order.order_code,
        RecordPaymentRequest(
            amount_vnd=1_000_000,
            actual_paid_at=_past_paid_at(10),
            payment_method="CASH",
        ),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )

    rev = pay_svc.reverse_collection(
        orig.transaction_code,
        ReversePaymentRequest(reason="Đảo lần 1 hợp lệ", idempotency_key="rev-1"),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )

    with pytest.raises(BusinessRuleViolationError) as exc_dup:
        pay_svc.reverse_collection(
            orig.transaction_code,
            ReversePaymentRequest(reason="Cố đảo lần 2", idempotency_key="rev-2"),
            actor_user_id=seed_test_users["fin"].id,
            actor_username="fin_test",
            actor_role="FIN",
        )
    assert rev.transaction_code in exc_dup.value.message

    with pytest.raises(BusinessRuleViolationError) as exc_rev_of_rev:
        pay_svc.reverse_collection(
            rev.transaction_code,
            ReversePaymentRequest(reason="Cố đảo bản ghi đảo"),
            actor_user_id=seed_test_users["fin"].id,
            actor_username="fin_test",
            actor_role="FIN",
        )
    assert "REVERSAL" in exc_rev_of_rev.value.message


def test_pay03_idempotent_replay_and_recollect_with_same_bank_reference_after_reversal(
    db_session: Session, seed_test_users
):
    order = _create_priced_order(
        db_session,
        service_type="FREIGHT",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=2_000_000,
    )
    pay_svc = PaymentService(db_session)
    rec_svc = ReceivableService(db_session)

    orig = pay_svc.record_collection(
        order.order_code,
        RecordPaymentRequest(
            amount_vnd=1_000_000,
            actual_paid_at=_past_paid_at(15),
            payment_method="BANK_TRANSFER",
            reference_code="VCB-REF-2026",
        ),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )

    rev1 = pay_svc.reverse_collection(
        orig.transaction_code,
        ReversePaymentRequest(reason="Nhập sai số tiền, cần nhập lại", idempotency_key="idem-rev-replay"),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    assert rev1.idempotent_replay is False

    rev_replay = pay_svc.reverse_collection(
        orig.transaction_code,
        ReversePaymentRequest(reason="Nhập sai số tiền, cần nhập lại", idempotency_key="idem-rev-replay"),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    assert rev_replay.idempotent_replay is True
    assert rev_replay.transaction_code == rev1.transaction_code
    assert rec_svc.get_receivable_detail(order.order_code, actor_role="FIN").collected_amount_vnd == 0

    # Re-collecting correct amount with same bank slip reference succeeds now that orig is REVERSED
    recol = pay_svc.record_collection(
        order.order_code,
        RecordPaymentRequest(
            amount_vnd=2_000_000,
            actual_paid_at=_past_paid_at(5),
            payment_method="BANK_TRANSFER",
            reference_code="VCB-REF-2026",
        ),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    assert recol.transaction_code != orig.transaction_code
    final_detail = rec_svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert final_detail.payment_status == "PAID"
    assert final_detail.collected_amount_vnd == 2_000_000


def test_pay03_concurrent_reversals_execute_at_most_once_neg18(tmp_path: Path):
    """
    NEG-18 / NFR-05 concurrency guard:
    Two FIN actors concurrently submit reversal requests on the same POSTED collection.
    Exactly 1 succeeds; total collected never goes negative; exactly 1 REVERSAL row exists.
    """
    db_file = tmp_path / "concurrent_pay03.db"
    conc_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=conc_engine)
    ConcSession = sessionmaker(autocommit=False, autoflush=False, bind=conc_engine)

    with ConcSession() as setup_db:
        pwd_hash = hash_password("password123")
        sal = User(username="sal_rev", password_hash=pwd_hash, full_name="SAL", role="SAL", is_active=True)
        fin1 = User(username="fin_rev_1", password_hash=pwd_hash, full_name="FIN 1", role="FIN", is_active=True)
        fin2 = User(username="fin_rev_2", password_hash=pwd_hash, full_name="FIN 2", role="FIN", is_active=True)
        setup_db.add_all([sal, fin1, fin2])
        setup_db.commit()
        setup_db.refresh(sal)
        setup_db.refresh(fin1)
        setup_db.refresh(fin2)
        order = _create_priced_order(
            setup_db,
            service_type="FREIGHT",
            sal_user_id=sal.id,
            unit_price_vnd=2_200_000,
        )
        tx = PaymentService(setup_db).record_collection(
            order.order_code,
            RecordPaymentRequest(
                amount_vnd=1_000_000,
                actual_paid_at=_past_paid_at(10),
                payment_method="CASH",
            ),
            actor_user_id=fin1.id,
            actor_username=fin1.username,
            actor_role="FIN",
        )
        order_code = order.order_code
        tx_code = tx.transaction_code
        fin_actors = [(fin1.id, fin1.username), (fin2.id, fin2.username)]

    def _worker(actor_info):
        uid, uname = actor_info
        with ConcSession() as s:
            return PaymentService(s).reverse_collection(
                tx_code,
                ReversePaymentRequest(
                    reason=f"Đảo đồng thời bởi {uname}",
                    idempotency_key=f"conc-rev-{uname}",
                ),
                actor_user_id=uid,
                actor_username=uname,
                actor_role="FIN",
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(_worker, actor) for actor in fin_actors]
        results = []
        errors = []
        for f in futures:
            try:
                results.append(f.result())
            except (BusinessRuleViolationError, ConflictError) as exc:
                errors.append(exc)

    assert len(results) == 1
    assert len(errors) == 1
    with ConcSession() as verify_db:
        detail = ReceivableService(verify_db).get_receivable_detail(order_code, actor_role="FIN")
        assert detail.collected_amount_vnd == 0
        assert detail.remaining_amount_vnd == 2_200_000
        assert detail.payment_status == "UNPAID"
        revs = (
            verify_db.query(PaymentTransaction)
            .filter(PaymentTransaction.transaction_type == PaymentTransactionType.REVERSAL.value)
            .all()
        )
        assert len(revs) == 1
    conc_engine.dispose()
