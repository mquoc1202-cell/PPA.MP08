from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from src.core.seed import seed_demo_customers, seed_public_contents
from src.schemas.quote import QuoteLineInput
from src.services.customer_service import CustomerService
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


def _api_seed_order(
    db_session,
    *,
    service_type: str = "FREIGHT",
    sal_user_id: int,
    unit_price_vnd: int = 2_200_000,
):
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    cust = CustomerService(db_session).list_customers(status="ACTIVE", search="CUS-DEMO-001")[0][0]
    intake = ServiceRequestIntakeService(db_session)
    payload = {
        "service_type": service_type,
        "customer_name": cust.name,
        "contact_name": "Anh Hùng",
        "phone": "0912345678",
        "customer_id": cust.id,
    }
    if service_type == "FREIGHT":
        payload.update(
            {
                "pickup_location": "Kho Q7",
                "dropoff_location": "Cảng Cát Lái",
                "cargo_description": "Hàng PAY-03 API",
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
                "rental_purpose": "Thuê xe PAY-03 API",
            }
        )
    else:
        payload.update(
            {
                "cargo_description": "Hàng kho PAY-03 API",
                "expected_inbound_time": _future_iso(24),
                "expected_outbound_time": _future_iso(96),
                "lot_lines": [{"item_description": "Kiện", "counting_unit": "CARTON", "quantity": 5}],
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
    qsvc = QuoteService(db_session)
    today_hcm = datetime.now(HCM_TZ).date()
    draft = qsvc.create_draft_quote(
        request_code=clar.request_code,
        scope_summary=f"Phạm vi API {service_type}",
        expected_schedule_summary="08/12/2026",
        valid_until=today_hcm + timedelta(days=5),
        conditions="Thanh toán đúng hạn",
        internal_notes=None,
        lines=[
            QuoteLineInput(
                description="Cước chính API",
                unit="Chuyến",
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
    return ServiceOrderService(db_session).confirm_quote_and_create_order(
        issued.quote_code,
        payment_due_date=today_hcm + timedelta(days=7),
        quote_version=issued.version,
        contact_channel="PHONE",
        feedback_content="Xác nhận đơn API PAY-03",
        shipper_name="Kho A" if service_type == "FREIGHT" else None,
        shipper_phone="0901112223" if service_type == "FREIGHT" else None,
        consignee_name="Kho B" if service_type == "FREIGHT" else None,
        consignee_phone="0904445556" if service_type == "FREIGHT" else None,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
        actor_role="SAL",
    )


def test_post_reverse_payment_and_linked_ledger_api(
    client: TestClient, db_session, seed_test_users
):
    order = _api_seed_order(
        db_session,
        service_type="FREIGHT",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=2_200_000,
    )
    _login(client, "fin_test")

    col_res = client.post(
        f"/api/v1/finance/orders/{order.order_code}/payments",
        data={
            "amount_vnd": "1000000",
            "actual_paid_at": _past_paid_iso(10),
            "payment_method": "CASH",
            "notes": "Thu sai số tiền",
        },
    )
    assert col_res.status_code == 201
    orig_code = col_res.json()["data"]["transaction_code"]

    rev_res = client.post(
        f"/api/v1/finance/payments/{orig_code}/reverse",
        json={
            "reason": "Đính chính do nhập nhầm số tiền thu từ khách hàng",
            "idempotency_key": "api-rev-1",
        },
    )
    assert rev_res.status_code == 201
    rev_data = rev_res.json()["data"]
    assert rev_data["transaction_type"] == "REVERSAL"
    assert rev_data["reversed_transaction_code"] == orig_code
    assert rev_data["amount_vnd"] == 1_000_000
    assert rev_data["can_reverse"] is False
    assert rev_res.json()["meta"]["idempotent_replay"] is False

    list_res = client.get(f"/api/v1/finance/orders/{order.order_code}/payments")
    assert list_res.status_code == 200
    tx_map = {t["transaction_code"]: t for t in list_res.json()["data"]}
    assert tx_map[orig_code]["status"] == "REVERSED"
    assert tx_map[orig_code]["reversed_by_transaction_code"] == rev_data["transaction_code"]
    assert tx_map[orig_code]["can_reverse"] is False
    assert tx_map[rev_data["transaction_code"]]["is_reversal"] is True

    rec_res = client.get(f"/api/v1/finance/receivables/{order.order_code}")
    assert rec_res.status_code == 200
    rec_data = rec_res.json()["data"]
    assert rec_data["collected_amount_vnd"] == 0
    assert rec_data["remaining_amount_vnd"] == 2_200_000
    assert rec_data["payment_status"] == "UNPAID"
    assert len(rec_data["payment_transactions"]) == 2


def test_api_rejects_second_reversal_reversal_of_reversal_partial_amount_and_supports_replay(
    client: TestClient, db_session, seed_test_users
):
    order = _api_seed_order(
        db_session,
        service_type="RENTAL",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=1_800_000,
    )
    _login(client, "fin_test")

    col = client.post(
        f"/api/v1/finance/orders/{order.order_code}/payments",
        data={
            "amount_vnd": "900000",
            "actual_paid_at": _past_paid_iso(10),
            "payment_method": "CASH",
        },
    )
    assert col.status_code == 201
    orig_code = col.json()["data"]["transaction_code"]

    # Partial amount attempt rejected with 400 (extra="forbid")
    partial_res = client.post(
        f"/api/v1/finance/payments/{orig_code}/reverse",
        json={"reason": "Thử đảo một phần", "amount_vnd": 300000},
    )
    assert partial_res.status_code == 400

    # First reversal -> 201
    r1 = client.post(
        f"/api/v1/finance/payments/{orig_code}/reverse",
        json={"reason": "Đảo toàn bộ khoản thu sai", "idempotency_key": "idem-api-rev-99"},
    )
    assert r1.status_code == 201
    rev_code = r1.json()["data"]["transaction_code"]

    # Idempotent replay -> 200
    r_rep = client.post(
        f"/api/v1/finance/payments/{orig_code}/reverse",
        json={"reason": "Đảo toàn bộ khoản thu sai", "idempotency_key": "idem-api-rev-99"},
    )
    assert r_rep.status_code == 200
    assert r_rep.json()["meta"]["idempotent_replay"] is True
    assert r_rep.json()["data"]["transaction_code"] == rev_code

    # Second reversal with new key -> 400 citing rev_code
    r2 = client.post(
        f"/api/v1/finance/payments/{orig_code}/reverse",
        json={"reason": "Cố tình đảo lần hai", "idempotency_key": "idem-api-rev-100"},
    )
    assert r2.status_code == 400
    assert rev_code in r2.json()["error"]

    # Reversing a REVERSAL -> 400
    r_rev = client.post(
        f"/api/v1/finance/payments/{rev_code}/reverse",
        json={"reason": "Cố tình đảo bản ghi đảo"},
    )
    assert r_rev.status_code == 400


def test_pay03_rbac_strict_isolation_and_immutability(
    client: TestClient, db_session, seed_test_users
):
    order = _api_seed_order(
        db_session,
        service_type="FREIGHT",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=2_000_000,
    )
    _login(client, "fin_test")
    c1 = client.post(
        f"/api/v1/finance/orders/{order.order_code}/payments",
        data={
            "amount_vnd": "800000",
            "actual_paid_at": _past_paid_iso(10),
            "payment_method": "CASH",
        },
    )
    assert c1.status_code == 201
    tx1_code = c1.json()["data"]["transaction_code"]

    c2 = client.post(
        f"/api/v1/finance/orders/{order.order_code}/payments",
        data={
            "amount_vnd": "500000",
            "actual_paid_at": _past_paid_iso(8),
            "payment_method": "CASH",
        },
    )
    assert c2.status_code == 201
    tx2_code = c2.json()["data"]["transaction_code"]

    r_done = client.post(
        f"/api/v1/finance/payments/{tx2_code}/reverse",
        json={"reason": "Lý do đảo nội bộ kiểm thử phân quyền"},
    )
    assert r_done.status_code == 201
    rev_code = r_done.json()["data"]["transaction_code"]

    # BR-14 Immutability on REVERSAL record as well
    for method_fn in (client.put, client.patch, client.delete):
        assert method_fn(f"/api/v1/finance/payments/{rev_code}").status_code == 405

    # Anonymous rejected
    client.cookies.clear()
    assert client.post(
        f"/api/v1/finance/payments/{tx1_code}/reverse",
        json={"reason": "Ẩn danh thử đảo"},
    ).status_code == 401
    ssr_anon = client.post(
        f"/finance/payments/{tx1_code}/reverse",
        data={"order_code": order.order_code, "reason": "Ẩn danh thử đảo SSR"},
        follow_redirects=False,
    )
    assert ssr_anon.status_code == 303
    assert "/login" in ssr_anon.headers["location"]

    # SAL & MGR read-only: can see linked ledger in SSR, cannot reverse via API or SSR, and no FIN reverse action button rendered
    for ro_user in ("sal_test", "mgr_test"):
        client.cookies.clear()
        _login(client, ro_user)
        ssr_view = client.get(f"/finance/receivables/{order.order_code}")
        assert ssr_view.status_code == 200
        assert rev_code in ssr_view.text
        assert "Lý do đảo nội bộ kiểm thử phân quyền" in ssr_view.text
        assert "Xác Nhận Đảo Toàn Phần" not in ssr_view.text

        api_block = client.post(
            f"/api/v1/finance/payments/{tx1_code}/reverse",
            json={"reason": "SAL/MGR thử đảo trái quyền"},
        )
        assert api_block.status_code == 403
        assert tx1_code not in api_block.json()["error"]
        assert order.order_code not in api_block.json()["error"]

        ssr_block = client.post(
            f"/finance/payments/{tx1_code}/reverse",
            data={"order_code": order.order_code, "reason": "Thử đảo trái quyền SSR"},
        )
        assert ssr_block.status_code == 403

    # DSP, WHS, ADM blocked 403 on real and missing codes without leaking anything
    for blocked_user in ("dsp_test", "whs_test", "adm_test"):
        client.cookies.clear()
        _login(client, blocked_user)
        for target_tx in (tx1_code, "PAY-NONEXISTENT-999"):
            res_blk = client.post(
                f"/api/v1/finance/payments/{target_tx}/reverse",
                json={"reason": "Vai trò ngoài FIN thử đảo"},
            )
            assert res_blk.status_code == 403
            assert target_tx not in res_blk.json()["error"]
            assert order.order_code not in res_blk.json()["error"]
