from datetime import date, datetime, timedelta
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.seed import seed_demo_customers, seed_public_contents
from src.services.customer_service import CustomerService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_request_service import ServiceRequestService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 48


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _login_ssr(client: TestClient, username: str) -> None:
    res = client.post("/login", data={"username": username, "password": "password123"}, follow_redirects=False)
    assert res.status_code == 303


def _extract_version(html: str) -> int:
    m = re.search(r'name="(?:version|quote_version)"\s+value="(\d+)"', html)
    assert m is not None
    return int(m.group(1))


def test_ssr_surcharge_proposal_mgr_approval_br13_and_pub04_isolation(
    client: TestClient, db_session: Session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("SURCHARGE_EVIDENCE_UPLOAD_DIR", str(tmp_path))
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    pub = ServiceRequestService(db_session)
    intake = ServiceRequestIntakeService(db_session)
    cust, _ = CustomerService(db_session).list_customers(status="ACTIVE", search="CUS-DEMO-001")

    pub_req = pub.submit_public_request(
        {
            "service_type": "WAREHOUSE",
            "customer_name": cust[0].name,
            "contact_name": "Anh Bình",
            "phone": "0912345678",
            "consent_accepted": True,
            "submission_key": pub.generate_submission_key(),
            "cargo_description": "Hàng điện lạnh",
            "expected_inbound_time": _future_iso(24),
            "expected_outbound_time": _future_iso(96),
            "lot_lines": [{"item_description": "Pallet lạnh", "counting_unit": "PALLET", "quantity": 8}],
        },
        client_ip="127.0.0.1",
    )
    req_d = intake.get_request_detail(pub_req.request_code)
    req_d = intake.transition_status(
        pub_req.request_code,
        target_status="CLARIFYING",
        reason=None,
        version=req_d.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    intake.attach_customer(
        pub_req.request_code,
        customer_id=cust[0].id,
        version=req_d.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )

    _login_ssr(client, "sal_test")
    valid_until = (date.today() + timedelta(days=5)).isoformat()
    due_date = (date.today() + timedelta(days=7)).isoformat()
    c1 = client.post(
        "/sales/quotes/create",
        data={
            "request_code": pub_req.request_code,
            "valid_until": valid_until,
            "expected_schedule_summary": "04/12/2026",
            "scope_summary": "Kho lưu 8 pallet",
            "conditions": "Thanh toán 7 ngày",
            "line_desc": ["Phí lưu kho"],
            "line_unit": ["Lô"],
            "line_qty": ["1"],
            "line_price": ["4000000"],
            "line_notes": [""],
        },
        follow_redirects=False,
    )
    quote_url = c1.headers["location"].split("?")[0]
    quote_code = quote_url.rsplit("/", 1)[-1]
    ver = _extract_version(client.get(quote_url).text)
    client.post(f"{quote_url}/issue", data={"version": str(ver)}, follow_redirects=False)
    q_ver = _extract_version(client.get(f"/sales/quotes/{quote_code}/confirm-order").text)
    order_res = client.post(
        f"/sales/quotes/{quote_code}/confirm-order",
        data={
            "payment_due_date": due_date,
            "quote_version": str(q_ver),
            "feedback_content": "Đồng ý lưu kho",
        },
        follow_redirects=False,
    )
    order_url = order_res.headers["location"].split("?")[0]
    order_code = order_url.rsplit("/", 1)[-1]

    # WHS accesses /sales/surcharges and proposes a WAREHOUSE surcharge via SSR
    _login_ssr(client, "whs_test")
    whs_list = client.get("/sales/surcharges")
    assert whs_list.status_code == 200
    assert "Duyệt (APPROVED)" not in whs_list.text  # MGR buttons hidden for WHS

    bad_whs = client.post(
        f"/sales/orders/{order_code}/surcharges",
        data={"reason": "Phụ phí thiếu file", "amount_vnd": "500000", "notes": "Giữ nguyên note khi 400"},
        follow_redirects=False,
    )
    assert bad_whs.status_code == 400

    ok_whs = client.post(
        f"/sales/orders/{order_code}/surcharges",
        data={"reason": "Phí đóng gói lại pallet hỏng", "amount_vnd": "900000", "notes": "Khách yêu cầu"},
        files={"evidence_file": ("pallet.png", PNG_BYTES, "image/png")},
        follow_redirects=False,
    )
    assert ok_whs.status_code == 303

    # MGR logs in -> sees SUR- in /sales/surcharges, downloads evidence, approves it -> BR-13 updates
    _login_ssr(client, "mgr_test")
    mgr_list = client.get("/sales/surcharges?status=PENDING")
    assert mgr_list.status_code == 200
    m = re.search(r"(SUR-\d{8}-[A-F0-9]+)", mgr_list.text)
    assert m is not None
    sur_code = m.group(1)

    dl = client.get(f"/sales/surcharges/{sur_code}/evidence")
    assert dl.status_code == 200
    assert dl.headers.get("x-content-type-options") == "nosniff"
    assert dl.content == PNG_BYTES

    dec = client.post(
        f"/sales/surcharges/{sur_code}/decision",
        data={"decision": "APPROVED", "review_notes": "Duyệt theo ảnh kho", "version": "1"},
        follow_redirects=False,
    )
    assert dec.status_code == 303

    # Order detail reflects total_receivable = 4.900.000
    order_detail_html = client.get(order_url).text
    assert "4.900.000" in order_detail_html
    assert "Phí đóng gói lại pallet hỏng" in order_detail_html

    # PUB-04 isolation: no surcharge reason, amount, or evidence filename leaked (BR-18)
    client.get("/logout", follow_redirects=False)
    lookup_res = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": order_code, "lookup_token": pub_req.lookup_token},
    )
    assert lookup_res.status_code == 200
    assert "Phí đóng gói lại pallet hỏng" not in lookup_res.text
    assert "900000" not in lookup_res.text
    assert "4.900.000" not in lookup_res.text
    assert "pallet.png" not in lookup_res.text
