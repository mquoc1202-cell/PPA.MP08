from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from src.core.seed import seed_demo_customers, seed_public_contents
from src.schemas.quote import QuoteLineInput
from src.services.customer_service import CustomerService
from src.services.lookup_token_service import LookupTokenService
from src.services.quote_service import QuoteService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_order_service import ServiceOrderService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _login(client: TestClient, username: str) -> None:
    res = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _past_paid_iso(minutes_ago: int = 5) -> str:
    return (datetime.now(HCM_TZ) - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M")


def test_pay02_ssr_workflow_form_retention_and_pub04_isolation(
    client: TestClient, db_session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("PAYMENT_EVIDENCE_UPLOAD_DIR", str(tmp_path / "pay_e2e_ev"))
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    cust = CustomerService(db_session).list_customers(status="ACTIVE", search="CUS-DEMO-001")[0][0]

    intake = ServiceRequestIntakeService(db_session)
    req = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": cust.name,
            "contact_name": "Chị Mai",
            "phone": "0912345678",
            "customer_id": cust.id,
            "pickup_location": "Kho Bình Tân",
            "dropoff_location": "Cảng Hiệp Phước",
            "cargo_description": "Linh kiện điện tử E2E PAY-02",
            "estimated_weight_kg": 1000,
            "expected_pickup_time": _future_iso(24),
        },
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    clar = intake.transition_status(
        req.request_code,
        target_status="CLARIFYING",
        reason=None,
        version=req.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    today_hcm = datetime.now(HCM_TZ).date()
    qsvc = QuoteService(db_session)
    draft = qsvc.create_draft_quote(
        request_code=clar.request_code,
        scope_summary="Vận tải nội địa E2E PAY-02",
        expected_schedule_summary="10/12/2026",
        valid_until=today_hcm + timedelta(days=5),
        conditions="Thanh toán chuyển khoản hoặc tiền mặt",
        internal_notes=None,
        lines=[
            QuoteLineInput(
                description="Cước chính E2E",
                unit="Chuyến",
                quantity=Decimal("1"),
                unit_price_vnd=2_200_000,
            )
        ],
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    issued = qsvc.issue_quote(
        draft.quote_code,
        version=draft.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    order = ServiceOrderService(db_session).confirm_quote_and_create_order(
        issued.quote_code,
        payment_due_date=today_hcm + timedelta(days=10),
        quote_version=issued.version,
        contact_channel="PHONE",
        feedback_content="Xác nhận đơn E2E PAY-02",
        shipper_name="Kho A",
        shipper_phone="0901112223",
        consignee_name="Kho B",
        consignee_phone="0904445556",
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
        actor_role="SAL",
    )
    raw_lookup_token = LookupTokenService(db_session).reissue_token_by_sal(
        req.request_code,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
        reason="Cấp token tra cứu E2E",
        verification_method="E2E test",
    ).lookup_token

    _login(client, "fin_test")

    # 1. Detail page initially shows empty state & collection form
    page0 = client.get(f"/finance/receivables/{order.order_code}")
    assert page0.status_code == 200
    assert "Chưa có giao dịch thu tiền nào được ghi nhận" in page0.text
    assert "Xác Nhận Ghi Thu Tiền (FIN)" in page0.text

    # 2. Submit CASH 1,000,000 -> 303 redirect
    post1 = client.post(
        f"/finance/receivables/{order.order_code}/payments",
        data={
            "amount_vnd": "1000000",
            "actual_paid_at": _past_paid_iso(10),
            "payment_method": "CASH",
            "notes": "Thu tiền mặt đợt 1 SSR",
            "idempotency_key": "ssr-cash-1",
        },
        follow_redirects=False,
    )
    assert post1.status_code == 303
    assert "payment_recorded=1" in post1.headers["location"]

    page1 = client.get(post1.headers["location"])
    assert page1.status_code == 200
    assert "PARTIALLY_PAID" in page1.text
    assert "1.000.000" in page1.text
    assert "1.200.000" in page1.text

    # 3. Submit over-collection 1,500,000 -> HTTP 400 re-renders preserving user inputs
    bad_post = client.post(
        f"/finance/receivables/{order.order_code}/payments",
        data={
            "amount_vnd": "1500000",
            "actual_paid_at": _past_paid_iso(3),
            "payment_method": "BANK_TRANSFER",
            "reference_code": "KEEP-THIS-REF",
            "notes": "KEEP-THIS-NOTE",
            "idempotency_key": "ssr-bad-over",
        },
    )
    assert bad_post.status_code == 400
    assert "KEEP-THIS-REF" in bad_post.text
    assert "KEEP-THIS-NOTE" in bad_post.text
    assert 'value="1500000"' in bad_post.text

    # 4. Submit remaining 1,200,000 BANK_TRANSFER with PNG evidence -> 303 -> PAID & form hidden
    post2 = client.post(
        f"/finance/receivables/{order.order_code}/payments",
        data={
            "amount_vnd": "1200000",
            "actual_paid_at": _past_paid_iso(2),
            "payment_method": "BANK_TRANSFER",
            "reference_code": "VCB-E2E-777",
            "notes": "Tất toán chuyển khoản nội bộ E2E",
            "idempotency_key": "ssr-bank-2",
        },
        files={"evidence_file": ("e2e_bank.png", PNG_BYTES, "image/png")},
        follow_redirects=False,
    )
    assert post2.status_code == 303
    page2 = client.get(post2.headers["location"])
    assert page2.status_code == 200
    assert "PAID" in page2.text
    assert "VCB-E2E-777" in page2.text
    assert "e2e_bank.png" in page2.text
    assert "Xác Nhận Ghi Thu Tiền (FIN)" not in page2.text

    # 5. BR-18 PUB-04 isolation check: public progress lookup MUST NOT leak payment ledger
    client.cookies.clear()
    pub_res = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": req.request_code, "lookup_token": raw_lookup_token},
    )
    assert pub_res.status_code == 200
    pub_text = pub_res.text
    assert "VCB-E2E-777" not in pub_text
    assert "Tất toán chuyển khoản nội bộ E2E" not in pub_text
    assert "2200000" not in pub_text
    assert "1200000" not in pub_text
    assert "1000000" not in pub_text
    assert "PAY-" not in pub_text
