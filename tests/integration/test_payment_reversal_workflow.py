from datetime import datetime, timedelta
from decimal import Decimal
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


def test_pay03_ssr_reversal_error_retention_sal09_br15_and_pub04_isolation(
    client: TestClient, db_session, seed_test_users
):
    """
    E2E SSR PAY-03 workflow:
    1. FIN records erroneous BANK_TRANSFER (1,000,000) via SSR.
    2. Invalid XSS/short reversal reason fails HTTP 400 preserving reversal_form_data & leaving panel visible.
    3. Valid reversal redirects 303, renders REV-..., REVERSED original, UNPAID (collected=0, remaining=2,200,000).
    4. BR-15 (SAL-09): Pre-execution order whose collected_amount_vnd is reversed back to 0 can now be cancelled by MGR!
    5. BR-18 (PUB-04): Public lookup exposes NO reversal or payment info.
    """
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    cust = CustomerService(db_session).list_customers(status="ACTIVE", search="CUS-DEMO-001")[0][0]

    intake = ServiceRequestIntakeService(db_session)
    req = intake.create_internal_request(
        {
            "service_type": "WAREHOUSE",
            "customer_name": cust.name,
            "contact_name": "Chị Lan",
            "phone": "0912345678",
            "customer_id": cust.id,
            "cargo_description": "Hàng kho E2E PAY-03",
            "expected_inbound_time": _future_iso(24),
            "expected_outbound_time": _future_iso(96),
            "lot_lines": [{"item_description": "Thùng", "counting_unit": "CARTON", "quantity": 10}],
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
        scope_summary="Kho ngắn hạn E2E PAY-03",
        expected_schedule_summary="12/12/2026",
        valid_until=today_hcm + timedelta(days=5),
        conditions="Thanh toán đúng hạn",
        internal_notes=None,
        lines=[
            QuoteLineInput(
                description="Phí lưu kho E2E",
                unit="Lô",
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
        contact_channel="EMAIL",
        feedback_content="Xác nhận đơn E2E PAY-03",
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
        actor_role="SAL",
    )
    raw_lookup_token = LookupTokenService(db_session).reissue_token_by_sal(
        req.request_code,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
        reason="Cấp token tra cứu E2E PAY-03",
        verification_method="E2E test",
    ).lookup_token

    _login(client, "fin_test")

    # 1. Record erroneous payment via API so we capture its tx code cleanly
    c_res = client.post(
        f"/api/v1/finance/orders/{order.order_code}/payments",
        data={
            "amount_vnd": "1000000",
            "actual_paid_at": _past_paid_iso(10),
            "payment_method": "BANK_TRANSFER",
            "reference_code": "VCB-ERR-555",
            "notes": "Chuyển nhầm từ hợp đồng khác",
        },
    )
    assert c_res.status_code == 201
    orig_tx = c_res.json()["data"]["transaction_code"]

    # 2. Invalid XSS reversal submission via SSR -> HTTP 400 preserves input & keeps reversal panel open
    bad_rev = client.post(
        f"/finance/payments/{orig_tx}/reverse",
        data={
            "order_code": order.order_code,
            "reason": "<script>alert(1)</script> lý do lỗi",
            "idempotency_key": "ssr-rev-bad",
        },
    )
    assert bad_rev.status_code == 400
    assert 'id="pay_reverse_panel" class="border border-danger bg-light p-3 mb-4 "' in bad_rev.text
    assert "NFR-12" in bad_rev.text

    # 3. Valid reversal via SSR -> 303 -> detail displays REV-..., REVERSED, UNPAID, remaining 2.200.000
    good_rev = client.post(
        f"/finance/payments/{orig_tx}/reverse",
        data={
            "order_code": order.order_code,
            "reason": "Đảo khoản thu nhập nhầm đơn khách hàng khác",
            "idempotency_key": "ssr-rev-ok",
        },
        follow_redirects=False,
    )
    assert good_rev.status_code == 303
    assert "payment_reversed=1" in good_rev.headers["location"]

    page_after = client.get(good_rev.headers["location"])
    assert page_after.status_code == 200
    assert "REVERSED" in page_after.text
    assert "REVERSAL" in page_after.text
    assert "Đảo khoản thu nhập nhầm đơn khách hàng khác" in page_after.text
    assert "2.200.000" in page_after.text
    assert "UNPAID" in page_after.text

    # 4. PUB-04 isolation (BR-18) before cancellation
    client.cookies.clear()
    pub_res = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": req.request_code, "lookup_token": raw_lookup_token},
    )
    assert pub_res.status_code == 200
    pub_text = pub_res.text
    assert "REV-" not in pub_text
    assert "PAY-" not in pub_text
    assert "Đảo khoản thu nhập nhầm đơn khách hàng khác" not in pub_text
    assert "VCB-ERR-555" not in pub_text

    # 5. BR-15 (SAL-09): Since collected_amount_vnd returned to 0 and warehouse lot is WAITING_RECEIPT, MGR can cancel!
    _login(client, "mgr_test")
    det_order = client.get(f"/api/v1/sales/orders/{order.order_code}").json()["data"]
    cancel_res = client.post(
        f"/api/v1/sales/orders/{order.order_code}/cancel",
        json={
            "reason": "Khách hủy đơn sau khi đã đảo khoản thu nhập nhầm",
            "version": det_order["version"],
        },
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["data"]["status"] == "CANCELLED"
