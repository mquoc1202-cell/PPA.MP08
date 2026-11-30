from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from src.core.seed import seed_demo_customers, seed_public_contents
from src.schemas.quote import QuoteLineInput
from src.services.customer_service import CustomerService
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


def _api_seed_order(
    db_session,
    *,
    service_type: str = "FREIGHT",
    sal_user_id: int,
    unit_price_vnd: int = 2_200_000,
):
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    cust_list, _ = CustomerService(db_session).list_customers(status="ACTIVE", search="CUS-DEMO-001")
    cust = cust_list[0]
    intake = ServiceRequestIntakeService(db_session)
    payload = {
        "service_type": service_type,
        "customer_name": cust.name,
        "contact_name": "Anh Bình",
        "phone": "0912345678",
        "customer_id": cust.id,
    }
    if service_type == "FREIGHT":
        payload.update(
            {
                "pickup_location": "Kho Q7",
                "dropoff_location": "Cảng Cát Lái",
                "cargo_description": "Hàng PAY-02 API",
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
                "rental_purpose": "Thuê xe PAY-02 API",
            }
        )
    else:
        payload.update(
            {
                "cargo_description": "Hàng kho PAY-02 API",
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
        feedback_content="Xác nhận đơn API PAY-02",
        shipper_name="Kho A" if service_type == "FREIGHT" else None,
        shipper_phone="0901112223" if service_type == "FREIGHT" else None,
        consignee_name="Kho B" if service_type == "FREIGHT" else None,
        consignee_phone="0904445556" if service_type == "FREIGHT" else None,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
        actor_role="SAL",
    )


def test_post_and_list_payment_collections_and_evidence_download_api(
    client: TestClient, db_session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("PAYMENT_EVIDENCE_UPLOAD_DIR", str(tmp_path / "pay_ev"))
    order = _api_seed_order(
        db_session,
        service_type="FREIGHT",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=2_200_000,
    )
    _login(client, "fin_test")

    r1 = client.post(
        f"/api/v1/finance/orders/{order.order_code}/payments",
        data={
            "amount_vnd": "1000000",
            "actual_paid_at": _past_paid_iso(10),
            "payment_method": "CASH",
            "notes": "Thu tiền mặt đợt 1",
            "idempotency_key": "api-cash-1",
        },
    )
    assert r1.status_code == 201
    tx1 = r1.json()["data"]
    assert tx1["amount_vnd"] == 1_000_000
    assert tx1["status"] == "POSTED"
    assert tx1["has_evidence"] is False
    assert r1.json()["meta"]["idempotent_replay"] is False

    r2 = client.post(
        f"/api/v1/finance/orders/{order.order_code}/payments",
        data={
            "amount_vnd": "1200000",
            "actual_paid_at": _past_paid_iso(2),
            "payment_method": "BANK_TRANSFER",
            "reference_code": "VCB-API-002",
            "notes": "Thu chuyển khoản đợt 2",
            "idempotency_key": "api-bank-2",
        },
        files={"evidence_file": ("unc_bank.png", PNG_BYTES, "image/png")},
    )
    assert r2.status_code == 201
    tx2 = r2.json()["data"]
    assert tx2["has_evidence"] is True
    assert tx2["evidence_original_name"] == "unc_bank.png"

    list_res = client.get(f"/api/v1/finance/orders/{order.order_code}/payments")
    assert list_res.status_code == 200
    items = list_res.json()["data"]
    assert len(items) == 2

    det_res = client.get(f"/api/v1/finance/payments/{tx2['transaction_code']}")
    assert det_res.status_code == 200
    assert det_res.json()["data"]["reference_code"] == "VCB-API-002"

    ev_res = client.get(f"/api/v1/finance/payments/{tx2['transaction_code']}/evidence")
    assert ev_res.status_code == 200
    assert ev_res.content == PNG_BYTES
    assert ev_res.headers.get("X-Content-Type-Options") == "nosniff"

    rec_res = client.get(f"/api/v1/finance/receivables/{order.order_code}")
    assert rec_res.status_code == 200
    rec_data = rec_res.json()["data"]
    assert rec_data["payment_status"] == "PAID"
    assert rec_data["collected_amount_vnd"] == 2_200_000
    assert rec_data["remaining_amount_vnd"] == 0
    assert rec_data["can_record_payment"] is False
    assert len(rec_data["payment_transactions"]) == 2


def test_api_over_collection_idempotent_replay_duplicate_bank_ref_and_invalid_evidence(
    client: TestClient, db_session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("PAYMENT_EVIDENCE_UPLOAD_DIR", str(tmp_path / "pay_ev_us2"))
    order = _api_seed_order(
        db_session,
        service_type="RENTAL",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=1_200_000,
    )
    _login(client, "fin_test")

    # 1. Over-collection -> 400
    over = client.post(
        f"/api/v1/finance/orders/{order.order_code}/payments",
        data={
            "amount_vnd": "1200001",
            "actual_paid_at": _past_paid_iso(5),
            "payment_method": "CASH",
        },
    )
    assert over.status_code == 400
    assert "vượt quá" in over.json()["error"].lower()

    # 2. Fake .pdf (MZ executable bytes) rejected per NFR-07
    fake = client.post(
        f"/api/v1/finance/orders/{order.order_code}/payments",
        data={
            "amount_vnd": "500000",
            "actual_paid_at": _past_paid_iso(5),
            "payment_method": "CASH",
        },
        files={"evidence_file": ("fake.pdf", b"MZ\x90\x00not_a_pdf", "application/pdf")},
    )
    assert fake.status_code == 400

    # 3. Valid BANK_TRANSFER -> 201, replay with same idempotency_key -> 200
    p1 = client.post(
        f"/api/v1/finance/orders/{order.order_code}/payments",
        data={
            "amount_vnd": "500000",
            "actual_paid_at": _past_paid_iso(4),
            "payment_method": "BANK_TRANSFER",
            "reference_code": "TCB-API-009",
            "idempotency_key": "api-replay-99",
        },
    )
    assert p1.status_code == 201
    tx_code = p1.json()["data"]["transaction_code"]

    p_replay = client.post(
        f"/api/v1/finance/orders/{order.order_code}/payments",
        data={
            "amount_vnd": "500000",
            "actual_paid_at": _past_paid_iso(4),
            "payment_method": "BANK_TRANSFER",
            "reference_code": "TCB-API-009",
            "idempotency_key": "api-replay-99",
        },
    )
    assert p_replay.status_code == 200
    assert p_replay.json()["meta"]["idempotent_replay"] is True
    assert p_replay.json()["data"]["transaction_code"] == tx_code

    # 4. Duplicate BANK_TRANSFER reference on same order (case/whitespace variation) -> 400 citing old tx_code
    dup = client.post(
        f"/api/v1/finance/orders/{order.order_code}/payments",
        data={
            "amount_vnd": "400000",
            "actual_paid_at": _past_paid_iso(2),
            "payment_method": "BANK_TRANSFER",
            "reference_code": "  tcb-api-009  ",
            "idempotency_key": "api-other-100",
        },
    )
    assert dup.status_code == 400
    assert tx_code in dup.json()["error"]


def test_pay02_immutability_and_strict_rbac_no_error_leakage(
    client: TestClient, db_session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("PAYMENT_EVIDENCE_UPLOAD_DIR", str(tmp_path / "pay_ev_us3"))
    order = _api_seed_order(
        db_session,
        service_type="FREIGHT",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=2_000_000,
    )

    # Seed one POSTED payment as FIN
    _login(client, "fin_test")
    created = client.post(
        f"/api/v1/finance/orders/{order.order_code}/payments",
        data={
            "amount_vnd": "900000",
            "actual_paid_at": _past_paid_iso(5),
            "payment_method": "BANK_TRANSFER",
            "reference_code": "SECRET-REF-999",
        },
        files={"evidence_file": ("slip.png", PNG_BYTES, "image/png")},
    )
    assert created.status_code == 201
    tx_code = created.json()["data"]["transaction_code"]

    # BR-14 Immutability: no PUT/PATCH/DELETE allowed on posted payment record
    for method_fn in (client.put, client.patch, client.delete):
        res_mut = method_fn(f"/api/v1/finance/payments/{tx_code}")
        assert res_mut.status_code == 405

    # Anonymous access rejected (401 on API, 303 -> /login on SSR)
    client.cookies.clear()
    assert client.get(f"/api/v1/finance/orders/{order.order_code}/payments").status_code == 401
    assert client.post(
        f"/api/v1/finance/orders/{order.order_code}/payments",
        data={"amount_vnd": "100000", "actual_paid_at": _past_paid_iso(2), "payment_method": "CASH"},
    ).status_code == 401
    assert client.get(f"/api/v1/finance/payments/{tx_code}").status_code == 401
    assert client.get(f"/api/v1/finance/payments/{tx_code}/evidence").status_code == 401
    ssr_anon = client.post(
        f"/finance/receivables/{order.order_code}/payments",
        data={"amount_vnd": "100000", "actual_paid_at": _past_paid_iso(2), "payment_method": "CASH"},
        follow_redirects=False,
    )
    assert ssr_anon.status_code == 303
    assert "/login" in ssr_anon.headers["location"]

    # SAL & MGR: read allowed (ledger + evidence), write forbidden (403) without order data leak
    for ro_user in ("sal_test", "mgr_test"):
        client.cookies.clear()
        _login(client, ro_user)
        assert client.get(f"/api/v1/finance/orders/{order.order_code}/payments").status_code == 200
        assert client.get(f"/api/v1/finance/payments/{tx_code}").status_code == 200
        assert client.get(f"/api/v1/finance/payments/{tx_code}/evidence").status_code == 200
        assert client.get(f"/finance/payments/{tx_code}/evidence").status_code == 200

        ssr_detail = client.get(f"/finance/receivables/{order.order_code}")
        assert ssr_detail.status_code == 200
        assert tx_code in ssr_detail.text
        assert "Xác Nhận Ghi Thu Tiền (FIN)" not in ssr_detail.text

        res_write = client.post(
            f"/api/v1/finance/orders/{order.order_code}/payments",
            data={"amount_vnd": "100000", "actual_paid_at": _past_paid_iso(2), "payment_method": "CASH"},
        )
        assert res_write.status_code == 403
        assert order.order_code not in res_write.json()["error"]
        assert "2,000,000" not in res_write.json()["error"]

        ssr_write = client.post(
            f"/finance/receivables/{order.order_code}/payments",
            data={"amount_vnd": "100000", "actual_paid_at": _past_paid_iso(2), "payment_method": "CASH"},
        )
        assert ssr_write.status_code == 403

    # DSP, WHS, ADM: all read & write & evidence blocked (403), no info leak on real or missing codes
    for blocked_user in ("dsp_test", "whs_test", "adm_test"):
        client.cookies.clear()
        _login(client, blocked_user)
        for target_code in (order.order_code, "ORD-NONEXISTENT-999"):
            r_list = client.get(f"/api/v1/finance/orders/{target_code}/payments")
            assert r_list.status_code == 403
            assert target_code not in r_list.json()["error"]

            r_post = client.post(
                f"/api/v1/finance/orders/{target_code}/payments",
                data={"amount_vnd": "100000", "actual_paid_at": _past_paid_iso(2), "payment_method": "CASH"},
            )
            assert r_post.status_code == 403
            assert target_code not in r_post.json()["error"]

        r_det = client.get(f"/api/v1/finance/payments/{tx_code}")
        assert r_det.status_code == 403
        assert tx_code not in r_det.json()["error"]

        r_ev = client.get(f"/api/v1/finance/payments/{tx_code}/evidence")
        assert r_ev.status_code == 403
        assert client.get(f"/finance/payments/{tx_code}/evidence").status_code == 403
