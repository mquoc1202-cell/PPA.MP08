from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo
from fastapi.testclient import TestClient

from src.models.order_surcharge import SurchargeStatus
from src.schemas.quote import QuoteLineInput
from src.services.customer_service import CustomerService
from src.services.order_cancellation_service import OrderCancellationService
from src.services.quote_service import QuoteService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_order_service import ServiceOrderService
from src.services.surcharge_service import SurchargeService
from src.core.seed import seed_demo_customers, seed_public_contents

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


def _api_seed_order(
    db_session,
    *,
    service_type: str = "FREIGHT",
    sal_user_id: int,
    unit_price_vnd: int = 2_000_000,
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
                "cargo_description": "Hàng PAY-01 API",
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
                "rental_purpose": "Thuê xe PAY-01 API",
            }
        )
    else:
        payload.update(
            {
                "cargo_description": "Hàng kho PAY-01 API",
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
    d1 = qsvc.create_draft_quote(
        request_code=clar.request_code,
        scope_summary=f"Bản nháp cũ {service_type}",
        expected_schedule_summary="03/12/2026",
        valid_until=today_hcm + timedelta(days=5),
        conditions="Điều kiện cũ",
        internal_notes=None,
        lines=[QuoteLineInput(description="Cước cũ", unit="Gói", quantity=Decimal("1"), unit_price_vnd=1_500_000)],
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    qsvc.issue_quote(d1.quote_code, version=d1.version, actor_user_id=sal_user_id, actor_username="sal_test")
    d2 = qsvc.create_draft_quote(
        request_code=clar.request_code,
        scope_summary=f"Phạm vi chính {service_type}",
        expected_schedule_summary="05/12/2026",
        valid_until=today_hcm + timedelta(days=5),
        conditions="Thanh toán 10 ngày",
        internal_notes=None,
        lines=[QuoteLineInput(description="Cước chính thức", unit="Gói", quantity=Decimal("1"), unit_price_vnd=unit_price_vnd)],
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    issued = qsvc.issue_quote(d2.quote_code, version=d2.version, actor_user_id=sal_user_id, actor_username="sal_test")
    return ServiceOrderService(db_session).confirm_quote_and_create_order(
        issued.quote_code,
        payment_due_date=today_hcm + timedelta(days=10),
        quote_version=issued.version,
        contact_channel="EMAIL",
        feedback_content="Xác nhận API PAY-01",
        shipper_name="Kho A" if service_type == "FREIGHT" else None,
        shipper_phone="0901112223" if service_type == "FREIGHT" else None,
        consignee_name="Kho B" if service_type == "FREIGHT" else None,
        consignee_phone="0904445556" if service_type == "FREIGHT" else None,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
        actor_role="SAL",
    )


def test_list_and_detail_receivables_api_contract(
    client: TestClient, db_session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("SURCHARGE_EVIDENCE_UPLOAD_DIR", str(tmp_path))
    sal = seed_test_users["sal"]
    mgr = seed_test_users["mgr"]
    order = _api_seed_order(db_session, service_type="FREIGHT", sal_user_id=sal.id, unit_price_vnd=2_000_000)

    sur_svc = SurchargeService(db_session)
    s_app = sur_svc.create_surcharge(
        order.order_code,
        reason="Phụ phí nâng hạ",
        amount_vnd=200_000,
        evidence_filename="p1.png",
        evidence_bytes=PNG_BYTES,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    sur_svc.review_surcharge(
        s_app.surcharge_code,
        decision=SurchargeStatus.APPROVED.value,
        review_notes="OK",
        version=s_app.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )
    sur_svc.create_surcharge(
        order.order_code,
        reason="Phụ phí chờ duyệt",
        amount_vnd=100_000,
        evidence_filename="p2.png",
        evidence_bytes=PNG_BYTES,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    db_session.commit()

    _login(client, "fin_test")
    lst = client.get(f"/api/v1/finance/receivables?search={order.order_code}")
    assert lst.status_code == 200
    body = lst.json()
    assert body["meta"]["summary_totals"]["total_receivable_vnd"] == 2_200_000
    assert body["data"][0]["order_code"] == order.order_code
    assert body["data"][0]["total_receivable_vnd"] == 2_200_000

    det = client.get(f"/api/v1/finance/receivables/{order.order_code}")
    assert det.status_code == 200
    d = det.json()["data"]
    assert d["locked_amount_vnd"] == 2_000_000
    assert d["approved_surcharges_vnd"] == 200_000
    assert d["total_receivable_vnd"] == 2_200_000
    assert len(d["approved_surcharges"]) == 1
    assert len(d["non_approved_surcharges"]) == 1
    assert len(d["reference_other_quotes"]) == 1
    assert d["can_edit_pricing_sources"] is False


def test_cancelled_order_exclusion_exception_and_fin_mutation_block(
    client: TestClient, db_session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("SURCHARGE_EVIDENCE_UPLOAD_DIR", str(tmp_path))
    sal = seed_test_users["sal"]
    mgr = seed_test_users["mgr"]
    order_open = _api_seed_order(db_session, service_type="FREIGHT", sal_user_id=sal.id, unit_price_vnd=2_000_000)
    order_cancel = _api_seed_order(db_session, service_type="RENTAL", sal_user_id=sal.id, unit_price_vnd=3_000_000)

    # Create a pending surcharge on open order to verify FIN cannot review/approve it
    sur = SurchargeService(db_session).create_surcharge(
        order_open.order_code,
        reason="Phụ phí FIN không được tự duyệt",
        amount_vnd=150_000,
        evidence_filename="p3.png",
        evidence_bytes=PNG_BYTES,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )

    c_svc = OrderCancellationService(db_session)
    c_svc.cancel_order(
        order_cancel.order_code,
        reason="Hủy đơn RENTAL PAY-01",
        version=order_cancel.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )
    db_session.commit()

    _login(client, "fin_test")
    # Default list excludes cancelled order
    lst = client.get("/api/v1/finance/receivables").json()
    codes = [it["order_code"] for it in lst["data"]]
    assert order_open.order_code in codes
    assert order_cancel.order_code not in codes

    # Including cancelled orders surfaces it for historical audit
    lst_all = client.get("/api/v1/finance/receivables?include_cancelled=true").json()
    assert order_cancel.order_code in [it["order_code"] for it in lst_all["data"]]

    # FR-005: FIN cannot modify quotes or propose/review surcharges
    assert (
        client.post(
            f"/api/v1/sales/surcharges/{sur.surcharge_code}/decision",
            json={"decision": "APPROVED", "review_notes": "Hack", "version": sur.version},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/sales/orders/{order_open.order_code}/surcharges",
            data={"reason": "FIN tự tạo phụ phí", "amount_vnd": "100000"},
        ).status_code
        == 403
    )

    # Create cancellation exception (201) + idempotent replay (200)
    exc_res = client.post(
        f"/api/v1/finance/receivables/{order_cancel.order_code}/exceptions",
        json={
            "amount_vnd": 450_000,
            "reason": "Phí hủy muộn thỏa thuận ngoại lệ với khách.",
            "reference_note": "BB-FIN-2026",
            "idempotency_key": "api-exc-01",
        },
    )
    assert exc_res.status_code == 201
    assert exc_res.json()["data"]["amount_vnd"] == 450_000
    assert exc_res.json()["meta"]["idempotent_replay"] is False

    rep_res = client.post(
        f"/api/v1/finance/receivables/{order_cancel.order_code}/exceptions",
        json={
            "amount_vnd": 450_000,
            "reason": "Gửi lặp",
            "idempotency_key": "api-exc-01",
        },
    )
    assert rep_res.status_code == 200
    assert rep_res.json()["meta"]["idempotent_replay"] is True


def test_pay01_full_rbac_matrix_fin_sal_mgr_dsp_whs_adm_anon(
    client: TestClient, db_session, seed_test_users
):
    sal = seed_test_users["sal"]
    freight_order = _api_seed_order(db_session, service_type="FREIGHT", sal_user_id=sal.id, unit_price_vnd=2_000_000)
    rental_order = _api_seed_order(db_session, service_type="RENTAL", sal_user_id=sal.id, unit_price_vnd=3_000_000)
    whs_order = _api_seed_order(db_session, service_type="WAREHOUSE", sal_user_id=sal.id, unit_price_vnd=4_000_000)
    db_session.commit()

    # FIN, SAL, MGR can read receivables list & detail
    for reader in ("fin_test", "sal_test", "mgr_test"):
        _login(client, reader)
        assert client.get("/api/v1/finance/receivables").status_code == 200
        assert client.get(f"/api/v1/finance/receivables/{freight_order.order_code}").status_code == 200

    # SAL & MGR cannot create financial exceptions (FIN only)
    for ro in ("sal_test", "mgr_test"):
        _login(client, ro)
        assert (
            client.post(
                f"/api/v1/finance/receivables/{freight_order.order_code}/exceptions",
                json={"amount_vnd": 100_000, "reason": "Trái quyền"},
            ).status_code
            == 403
        )

    # DSP: blocked from /receivables, allowed on /coordination ONLY for FREIGHT/RENTAL, blocked on WAREHOUSE
    _login(client, "dsp_test")
    assert client.get("/api/v1/finance/receivables").status_code == 403
    assert client.get(f"/api/v1/finance/receivables/{freight_order.order_code}").status_code == 403
    dsp_f = client.get(f"/api/v1/finance/receivables/{freight_order.order_code}/coordination")
    assert dsp_f.status_code == 200
    assert "total_receivable_vnd" not in dsp_f.json()["data"]
    assert "locked_amount_vnd" not in dsp_f.json()["data"]
    assert client.get(f"/api/v1/finance/receivables/{rental_order.order_code}/coordination").status_code == 200
    assert client.get(f"/api/v1/finance/receivables/{whs_order.order_code}/coordination").status_code == 403

    # WHS: blocked from /receivables, allowed on /coordination ONLY for WAREHOUSE, blocked on FREIGHT/RENTAL
    _login(client, "whs_test")
    assert client.get("/api/v1/finance/receivables").status_code == 403
    whs_w = client.get(f"/api/v1/finance/receivables/{whs_order.order_code}/coordination")
    assert whs_w.status_code == 200
    assert "total_receivable_vnd" not in whs_w.json()["data"]
    assert client.get(f"/api/v1/finance/receivables/{freight_order.order_code}/coordination").status_code == 403
    assert client.get(f"/api/v1/finance/receivables/{rental_order.order_code}/coordination").status_code == 403

    # ADM blocked everywhere
    _login(client, "adm_test")
    assert client.get("/api/v1/finance/receivables").status_code == 403
    assert client.get(f"/api/v1/finance/receivables/{freight_order.order_code}/coordination").status_code == 403

    # Anonymous blocked
    client.get("/logout", follow_redirects=False)
    assert client.get("/api/v1/finance/receivables").status_code in (401, 403)
