from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo
from fastapi.testclient import TestClient

from src.models.order_surcharge import SurchargeStatus
from src.models.service_request import ServiceRequest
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


def _login_ssr(client: TestClient, username: str) -> None:
    res = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _ssr_seed_order(
    db_session,
    *,
    service_type: str,
    sal_user_id: int,
    unit_price_vnd: int,
):
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    cust_list, _ = CustomerService(db_session).list_customers(status="ACTIVE", search="CUS-DEMO-001")
    cust = cust_list[0]
    intake = ServiceRequestIntakeService(db_session)
    payload = {
        "service_type": service_type,
        "customer_name": cust.name,
        "contact_name": "Chị Hoa",
        "phone": "0912345678",
        "customer_id": cust.id,
    }
    if service_type == "FREIGHT":
        payload.update(
            {
                "pickup_location": "Kho A",
                "dropoff_location": "Kho B",
                "cargo_description": "Hàng SSR PAY-01",
                "estimated_weight_kg": 1000,
                "expected_pickup_time": _future_iso(24),
            }
        )
    else:
        payload.update(
            {
                "cargo_description": "Hàng kho SSR PAY-01",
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
    qsvc = QuoteService(db_session)
    today_hcm = datetime.now(HCM_TZ).date()
    d = qsvc.create_draft_quote(
        request_code=clar.request_code,
        scope_summary=f"Phạm vi SSR {service_type}",
        expected_schedule_summary="06/12/2026",
        valid_until=today_hcm + timedelta(days=5),
        conditions="Thanh toán đúng hạn",
        internal_notes=None,
        lines=[QuoteLineInput(description="Cước SSR", unit="Gói", quantity=Decimal("1"), unit_price_vnd=unit_price_vnd)],
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    issued = qsvc.issue_quote(d.quote_code, version=d.version, actor_user_id=sal_user_id, actor_username="sal_test")
    return ServiceOrderService(db_session).confirm_quote_and_create_order(
        issued.quote_code,
        payment_due_date=today_hcm + timedelta(days=10),
        quote_version=issued.version,
        contact_channel="EMAIL",
        feedback_content="Xác nhận SSR PAY-01",
        shipper_name="Kho A" if service_type == "FREIGHT" else None,
        shipper_phone="0901112223" if service_type == "FREIGHT" else None,
        consignee_name="Kho B" if service_type == "FREIGHT" else None,
        consignee_phone="0904445556" if service_type == "FREIGHT" else None,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
        actor_role="SAL",
    )


def test_pay01_e2e_ssr_receivables_exceptions_coordination_and_pub04_isolation(
    client: TestClient, db_session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("SURCHARGE_EVIDENCE_UPLOAD_DIR", str(tmp_path))
    sal = seed_test_users["sal"]
    mgr = seed_test_users["mgr"]

    f_order = _ssr_seed_order(db_session, service_type="FREIGHT", sal_user_id=sal.id, unit_price_vnd=2_000_000)
    w_order = _ssr_seed_order(db_session, service_type="WAREHOUSE", sal_user_id=sal.id, unit_price_vnd=3_000_000)

    sur_svc = SurchargeService(db_session)
    s1 = sur_svc.create_surcharge(
        f_order.order_code,
        reason="Phụ phí bốc dỡ",
        amount_vnd=200_000,
        evidence_filename="e1.png",
        evidence_bytes=PNG_BYTES,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    sur_svc.review_surcharge(
        s1.surcharge_code,
        decision=SurchargeStatus.APPROVED.value,
        review_notes="OK",
        version=s1.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )

    # Cancel warehouse order cleanly so FIN can add exceptional financial obligation
    c_svc = OrderCancellationService(db_session)
    c_svc.cancel_order(
        w_order.order_code,
        reason="Khách hủy đơn kho SSR PAY-01",
        version=w_order.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )
    db_session.commit()

    # 1. FIN views /finance/receivables & detail
    _login_ssr(client, "fin_test")
    lst = client.get("/finance/receivables")
    assert lst.status_code == 200
    assert 'href="/finance/receivables"' in lst.text
    assert f_order.order_code in lst.text
    assert w_order.order_code not in lst.text

    det_f = client.get(f"/finance/receivables/{f_order.order_code}")
    assert det_f.status_code == 200
    assert "2.200.000" in det_f.text
    assert "2.000.000" in det_f.text
    assert "200.000" in det_f.text

    # 2. FIN submits invalid/XSS exception on cancelled order -> 400 retains input, valid -> 303
    bad_exc = client.post(
        f"/finance/receivables/{w_order.order_code}/exceptions",
        data={
            "amount_vnd": "400000",
            "reason": "<script>alert(1)</script> Giữ lại text này",
            "reference_note": "REF-SSR-KEEP",
            "idempotency_key": "ssr-exc-bad",
        },
        follow_redirects=False,
    )
    assert bad_exc.status_code == 400
    assert "REF-SSR-KEEP" in bad_exc.text

    ok_exc = client.post(
        f"/finance/receivables/{w_order.order_code}/exceptions",
        data={
            "amount_vnd": "450000",
            "reason": "SECRET_FINANCE_EXCEPTION_PAY01",
            "reference_note": "BB-SSR-01",
            "idempotency_key": "ssr-exc-ok",
        },
        follow_redirects=False,
    )
    assert ok_exc.status_code == 303
    det_w = client.get(ok_exc.headers["location"])
    assert det_w.status_code == 200
    assert "NOT_APPLICABLE" in det_w.text
    assert "SECRET_FINANCE_EXCEPTION_PAY01" in det_w.text

    # 3. SAL/MGR read-only (no exception submit action)
    _login_ssr(client, "sal_test")
    assert client.get(f"/finance/receivables/{f_order.order_code}").status_code == 200
    assert client.post(
        f"/finance/receivables/{w_order.order_code}/exceptions",
        data={"amount_vnd": "100000", "reason": "Hack"},
        follow_redirects=False,
    ).status_code == 403

    # 4. DSP/WHS coordination pages scoped to service type, zero monetary figures
    _login_ssr(client, "dsp_test")
    assert client.get("/finance/receivables", follow_redirects=False).status_code == 403
    coord_f = client.get(f"/finance/coordination/{f_order.order_code}")
    assert coord_f.status_code == 200
    assert "2.200.000" not in coord_f.text
    assert client.get(f"/finance/coordination/{w_order.order_code}", follow_redirects=False).status_code == 403

    _login_ssr(client, "whs_test")
    coord_w = client.get(f"/finance/coordination/{w_order.order_code}")
    assert coord_w.status_code == 200
    assert "SECRET_FINANCE_EXCEPTION_PAY01" not in coord_w.text
    assert client.get(f"/finance/coordination/{f_order.order_code}", follow_redirects=False).status_code == 403

    # 5. ADM blocked
    _login_ssr(client, "adm_test")
    assert client.get("/finance/receivables", follow_redirects=False).status_code == 403

    # 6. PUB-04 isolation: no locked amounts, surcharges, balances, or finance exception leaked
    _login_ssr(client, "sal_test")
    req_row = db_session.get(ServiceRequest, f_order.request_code if hasattr(f_order, "request_code") else None)
    if req_row is None:
        from src.models.service_order import ServiceOrder
        ord_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == f_order.order_code).one()
        req_code = db_session.get(ServiceRequest, ord_row.service_request_id).request_code
    else:
        req_code = req_row.request_code
    raw_token = client.post(
        f"/api/v1/sales/requests/{req_code}/token/reissue",
        json={"reason": "Verify PAY-01 PUB-04 BR-18 isolation"},
    ).json()["data"]["lookup_token"]
    client.get("/logout", follow_redirects=False)

    pub = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": f_order.order_code, "lookup_token": raw_token},
    )
    assert pub.status_code == 200
    for secret in ("2200000", "2000000", "200000", "UNPAID", s1.surcharge_code, "Phụ phí bốc dỡ"):
        assert secret not in pub.text
