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
from src.models.service_order import ServiceOrderAuditAction, ServiceOrderAuditLog
from src.models.user import User
from src.schemas.payment_transaction import RecordPaymentRequest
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


def _create_priced_order(
    db: Session,
    *,
    service_type: str = "FREIGHT",
    sal_user_id: int,
    unit_price_vnd: int = 2_000_000,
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
                "cargo_description": "Thép đóng kiện PAY-02",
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
                "rental_purpose": "Chở hàng nội bộ PAY-02",
            }
        )
    else:
        payload.update(
            {
                "cargo_description": "Hàng điện tử PAY-02",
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
        feedback_content="Xác nhận đơn PAY-02",
        shipper_name="Kho A" if service_type == "FREIGHT" else None,
        shipper_phone="0901112223" if service_type == "FREIGHT" else None,
        consignee_name="Kho B" if service_type == "FREIGHT" else None,
        consignee_phone="0904445556" if service_type == "FREIGHT" else None,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
        actor_role="SAL",
    )


def test_pay02_two_stage_collection_cash_then_bank_transfer_and_br06(
    db_session: Session, seed_test_users, tmp_path: Path, monkeypatch
):
    """
    Mandatory reconciliation flow:
    2,000,000 + 200,000 APPROVED surcharge = 2,200,000 (UNPAID).
    Stage 1: FIN collects 1,000,000 CASH -> PARTIALLY_PAID, remaining 1,200,000.
    Stage 2: FIN collects 1,200,000 BANK_TRANSFER + ref + PNG evidence -> PAID, remaining 0.
    Operational statuses stay unchanged (BR-06) and PAYMENT_RECORDED audit entries exist (BR-17).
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
        reason="Phí chờ bến bãi được duyệt",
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

    rec_svc = ReceivableService(db_session)
    pay_svc = PaymentService(db_session)

    before = rec_svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert before.total_receivable_vnd == 2_200_000
    assert before.payment_status == "UNPAID"
    assert before.can_record_payment is True
    initial_order_status = before.order_status
    initial_op_status = before.operational_status

    tx1 = pay_svc.record_collection(
        order.order_code,
        RecordPaymentRequest(
            amount_vnd=1_000_000,
            actual_paid_at=_past_paid_at(10),
            payment_method="CASH",
            notes="Thu tiền mặt đợt 1 tại văn phòng",
            idempotency_key="idem-cash-1",
        ),
        evidence_filename=None,
        evidence_bytes=None,
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    assert tx1.transaction_code.startswith("PAY-")
    assert tx1.transaction_type == "COLLECTION"
    assert tx1.status == "POSTED"
    assert tx1.amount_vnd == 1_000_000
    assert tx1.has_evidence is False

    mid = rec_svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert mid.collected_amount_vnd == 1_000_000
    assert mid.remaining_amount_vnd == 1_200_000
    assert mid.payment_status == "PARTIALLY_PAID"
    assert mid.can_record_payment is True
    assert mid.order_status == initial_order_status
    assert mid.operational_status == initial_op_status

    tx2 = pay_svc.record_collection(
        order.order_code,
        RecordPaymentRequest(
            amount_vnd=1_200_000,
            actual_paid_at=_past_paid_at(3),
            payment_method="BANK_TRANSFER",
            reference_code="VCB-001",
            notes="Chuyển khoản tất toán đợt 2",
            idempotency_key="idem-bank-2",
        ),
        evidence_filename="bank_slip.png",
        evidence_bytes=PNG_BYTES,
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    assert tx2.has_evidence is True
    assert tx2.evidence_original_name == "bank_slip.png"

    after = rec_svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert after.collected_amount_vnd == 2_200_000
    assert after.remaining_amount_vnd == 0
    assert after.payment_status == "PAID"
    assert after.can_record_payment is False
    assert len(after.payment_transactions) == 2
    assert after.order_status == initial_order_status
    assert after.operational_status == initial_op_status

    pay_audits = (
        db_session.query(ServiceOrderAuditLog)
        .filter(ServiceOrderAuditLog.action == ServiceOrderAuditAction.PAYMENT_RECORDED.value)
        .all()
    )
    assert len(pay_audits) == 2


def test_pay02_requires_reference_for_bank_transfer_and_rejects_future_timestamp():
    with pytest.raises(ValidationError):
        RecordPaymentRequest(
            amount_vnd=500_000,
            actual_paid_at=_past_paid_at(2),
            payment_method="BANK_TRANSFER",
            reference_code="   ",
        )

    with pytest.raises(ValidationError):
        RecordPaymentRequest(
            amount_vnd=500_000,
            actual_paid_at=datetime.now(HCM_TZ) + timedelta(minutes=30),
            payment_method="CASH",
        )

    with pytest.raises(ValidationError):
        RecordPaymentRequest(
            amount_vnd=500_000,
            actual_paid_at=_past_paid_at(2),
            payment_method="BANK_TRANSFER",
            reference_code="<script>alert(1)</script>",
        )


def test_pay02_allows_collection_after_post_paid_approved_surcharge(
    db_session: Session, seed_test_users, tmp_path: Path, monkeypatch
):
    """
    Order is collected in full (PAID), then MGR approves a post-paid surcharge (+300,000):
    Receivable reopens to PARTIALLY_PAID (remaining 300,000) and FIN collects the balance back to PAID.
    """
    monkeypatch.setenv("SURCHARGE_EVIDENCE_UPLOAD_DIR", str(tmp_path / "sur"))
    monkeypatch.setenv("PAYMENT_EVIDENCE_UPLOAD_DIR", str(tmp_path / "pay"))

    order = _create_priced_order(
        db_session,
        service_type="RENTAL",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=2_000_000,
    )
    pay_svc = PaymentService(db_session)
    rec_svc = ReceivableService(db_session)

    pay_svc.record_collection(
        order.order_code,
        RecordPaymentRequest(
            amount_vnd=2_000_000,
            actual_paid_at=_past_paid_at(10),
            payment_method="CASH",
        ),
        evidence_filename=None,
        evidence_bytes=None,
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    assert rec_svc.get_receivable_detail(order.order_code, actor_role="FIN").payment_status == "PAID"

    sur_svc = SurchargeService(db_session)
    new_sur = sur_svc.create_surcharge(
        order.order_code,
        reason="Phí phát sinh trả xe muộn",
        amount_vnd=300_000,
        notes=None,
        evidence_filename="late.png",
        evidence_bytes=PNG_BYTES,
        actor_user_id=seed_test_users["dsp"].id,
        actor_username="dsp_test",
        actor_role="DSP",
    )
    sur_svc.review_surcharge(
        new_sur.surcharge_code,
        decision=SurchargeStatus.APPROVED.value,
        review_notes="Duyệt sau khi khách đã thu cước gốc",
        version=new_sur.version,
        actor_user_id=seed_test_users["mgr"].id,
        actor_username="mgr_test",
        actor_role="MGR",
    )

    reopened = rec_svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert reopened.payment_status == "PARTIALLY_PAID"
    assert reopened.total_receivable_vnd == 2_300_000
    assert reopened.remaining_amount_vnd == 300_000
    assert reopened.can_record_payment is True

    pay_svc.record_collection(
        order.order_code,
        RecordPaymentRequest(
            amount_vnd=300_000,
            actual_paid_at=_past_paid_at(1),
            payment_method="BANK_TRANSFER",
            reference_code="BIDV-300K",
        ),
        evidence_filename=None,
        evidence_bytes=None,
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    final_detail = rec_svc.get_receivable_detail(order.order_code, actor_role="FIN")
    assert final_detail.payment_status == "PAID"
    assert final_detail.collected_amount_vnd == 2_300_000
    assert final_detail.remaining_amount_vnd == 0


def test_pay02_reject_over_collection_cancelled_and_paid_orders(
    db_session: Session, seed_test_users
):
    order_active = _create_priced_order(
        db_session,
        service_type="FREIGHT",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=1_200_000,
    )
    pay_svc = PaymentService(db_session)

    # NEG-17: Over-collection 1,200,001 > 1,200,000
    with pytest.raises(BusinessRuleViolationError) as exc_over:
        pay_svc.record_collection(
            order_active.order_code,
            RecordPaymentRequest(
                amount_vnd=1_200_001,
                actual_paid_at=_past_paid_at(5),
                payment_method="CASH",
            ),
            actor_user_id=seed_test_users["fin"].id,
            actor_username="fin_test",
            actor_role="FIN",
        )
    assert "vượt quá" in exc_over.value.message.lower()

    # Exact collection -> PAID
    pay_svc.record_collection(
        order_active.order_code,
        RecordPaymentRequest(
            amount_vnd=1_200_000,
            actual_paid_at=_past_paid_at(4),
            payment_method="CASH",
        ),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )

    # Further collection on PAID order rejected
    with pytest.raises(BusinessRuleViolationError) as exc_paid:
        pay_svc.record_collection(
            order_active.order_code,
            RecordPaymentRequest(
                amount_vnd=10_000,
                actual_paid_at=_past_paid_at(1),
                payment_method="CASH",
            ),
            actor_user_id=seed_test_users["fin"].id,
            actor_username="fin_test",
            actor_role="FIN",
        )
    assert "PAID" in exc_paid.value.message

    # Cancelled order rejected
    order_cancel = _create_priced_order(
        db_session,
        service_type="WAREHOUSE",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=1_500_000,
    )
    cancel_svc = OrderCancellationService(db_session)
    cancel_svc.cancel_order(
        order_cancel.order_code,
        reason="Khách hủy đơn trước khi lưu kho",
        version=order_cancel.version,
        actor_user_id=seed_test_users["mgr"].id,
        actor_username="mgr_test",
        actor_role="MGR",
    )
    with pytest.raises(BusinessRuleViolationError) as exc_cancel:
        pay_svc.record_collection(
            order_cancel.order_code,
            RecordPaymentRequest(
                amount_vnd=500_000,
                actual_paid_at=_past_paid_at(2),
                payment_method="CASH",
            ),
            actor_user_id=seed_test_users["fin"].id,
            actor_username="fin_test",
            actor_role="FIN",
        )
    assert "CANCELLED" in exc_cancel.value.message


def test_pay02_idempotent_replay_and_duplicate_bank_reference_same_order(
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

    tx1 = pay_svc.record_collection(
        order.order_code,
        RecordPaymentRequest(
            amount_vnd=800_000,
            actual_paid_at=_past_paid_at(10),
            payment_method="BANK_TRANSFER",
            reference_code="VCB-001",
            idempotency_key="same-idem-key",
        ),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    assert tx1.idempotent_replay is False

    # Replay with exact same idempotency_key -> returns old tx without adding balance
    replay = pay_svc.record_collection(
        order.order_code,
        RecordPaymentRequest(
            amount_vnd=800_000,
            actual_paid_at=_past_paid_at(10),
            payment_method="BANK_TRANSFER",
            reference_code="VCB-001",
            idempotency_key="same-idem-key",
        ),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    assert replay.idempotent_replay is True
    assert replay.transaction_code == tx1.transaction_code
    assert rec_svc.get_receivable_detail(order.order_code, actor_role="FIN").collected_amount_vnd == 800_000

    # Different idempotency key reusing same normalized BANK_TRANSFER ref (" vcb-001 ") -> rejected pointing to tx1
    with pytest.raises(BusinessRuleViolationError) as exc_dup:
        pay_svc.record_collection(
            order.order_code,
            RecordPaymentRequest(
                amount_vnd=500_000,
                actual_paid_at=_past_paid_at(5),
                payment_method="BANK_TRANSFER",
                reference_code=" vcb-001 ",
                idempotency_key="different-idem-key",
            ),
            actor_user_id=seed_test_users["fin"].id,
            actor_username="fin_test",
            actor_role="FIN",
        )
    assert tx1.transaction_code in exc_dup.value.message


def test_pay02_allows_same_bank_reference_on_different_orders(
    db_session: Session, seed_test_users
):
    o1 = _create_priced_order(
        db_session,
        service_type="FREIGHT",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=1_000_000,
    )
    o2 = _create_priced_order(
        db_session,
        service_type="RENTAL",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=1_000_000,
    )
    pay_svc = PaymentService(db_session)
    t1 = pay_svc.record_collection(
        o1.order_code,
        RecordPaymentRequest(
            amount_vnd=1_000_000,
            actual_paid_at=_past_paid_at(6),
            payment_method="BANK_TRANSFER",
            reference_code="SHARED-BATCH-01",
        ),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    t2 = pay_svc.record_collection(
        o2.order_code,
        RecordPaymentRequest(
            amount_vnd=1_000_000,
            actual_paid_at=_past_paid_at(6),
            payment_method="BANK_TRANSFER",
            reference_code="SHARED-BATCH-01",
        ),
        actor_user_id=seed_test_users["fin"].id,
        actor_username="fin_test",
        actor_role="FIN",
    )
    assert t1.transaction_code != t2.transaction_code


def test_pay02_concurrent_collections_never_exceed_remaining_neg17(tmp_path: Path):
    """
    NFR-05 / NEG-17 concurrency guard:
    Two FIN actors concurrently submit 800,000 VND against an order with 1,200,000 remaining.
    Exactly 1 succeeds; total collected == 800,000 <= 1,200,000.
    """
    db_file = tmp_path / "concurrent_pay02.db"
    conc_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=conc_engine)
    ConcSession = sessionmaker(autocommit=False, autoflush=False, bind=conc_engine)

    with ConcSession() as setup_db:
        pwd_hash = hash_password("password123")
        sal = User(username="sal_conc", password_hash=pwd_hash, full_name="SAL", role="SAL", is_active=True)
        fin1 = User(username="fin_conc_1", password_hash=pwd_hash, full_name="FIN 1", role="FIN", is_active=True)
        fin2 = User(username="fin_conc_2", password_hash=pwd_hash, full_name="FIN 2", role="FIN", is_active=True)
        setup_db.add_all([sal, fin1, fin2])
        setup_db.commit()
        setup_db.refresh(sal)
        setup_db.refresh(fin1)
        setup_db.refresh(fin2)
        order = _create_priced_order(
            setup_db,
            service_type="FREIGHT",
            sal_user_id=sal.id,
            unit_price_vnd=1_200_000,
        )
        setup_db.commit()
        order_code = order.order_code
        fin_actors = [(fin1.id, fin1.username), (fin2.id, fin2.username)]

    def _worker(actor_info):
        uid, uname = actor_info
        with ConcSession() as s:
            return PaymentService(s).record_collection(
                order_code,
                RecordPaymentRequest(
                    amount_vnd=800_000,
                    actual_paid_at=_past_paid_at(2),
                    payment_method="CASH",
                    idempotency_key=f"conc-{uname}",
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
        assert detail.collected_amount_vnd == 800_000
        assert detail.remaining_amount_vnd == 400_000
        assert detail.payment_status == "PARTIALLY_PAID"
        assert len(detail.payment_transactions) == 1
    conc_engine.dispose()
