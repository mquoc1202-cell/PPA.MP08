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


def test_ssr_confirm_quote_to_service_order_workflow(
    client: TestClient, db_session: Session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("QUOTE_FEEDBACK_UPLOAD_DIR", str(tmp_path))
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    pub = ServiceRequestService(db_session)
    intake = ServiceRequestIntakeService(db_session)
    cust_svc = CustomerService(db_session)
    cust, _ = cust_svc.list_customers(status="ACTIVE", search="CUS-DEMO-001")

    pub_req = pub.submit_public_request(
        {
            "service_type": "FREIGHT",
            "customer_name": cust[0].name,
            "contact_name": "Anh Hải",
            "phone": "0912345678",
            "consent_accepted": True,
            "submission_key": pub.generate_submission_key(),
            "pickup_location": "Thủ Đức, TP.HCM",
            "dropoff_location": "Vũng Tàu",
            "cargo_description": "Vật tư xây dựng",
            "estimated_weight_kg": 3200,
            "expected_pickup_time": _future_iso(24),
        },
        client_ip="127.0.0.1",
    )
    detail_req = intake.get_request_detail(pub_req.request_code)
    detail_req = intake.transition_status(
        pub_req.request_code,
        target_status="CLARIFYING",
        reason=None,
        version=detail_req.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    intake.attach_customer(
        pub_req.request_code,
        customer_id=cust[0].id,
        version=detail_req.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )

    _login_ssr(client, "sal_test")
    valid_until = (date.today() + timedelta(days=7)).isoformat()
    due_date = (date.today() + timedelta(days=12)).isoformat()

    c1 = client.post(
        "/sales/quotes/create",
        data={
            "request_code": pub_req.request_code,
            "valid_until": valid_until,
            "expected_schedule_summary": "Giao trong ngày",
            "scope_summary": "Thủ Đức - Vũng Tàu",
            "conditions": "Thanh toán theo hợp đồng",
            "line_desc": ["Cước vận tải chính"],
            "line_unit": ["Chuyến"],
            "line_qty": ["1"],
            "line_price": ["6200000"],
            "line_notes": [""],
        },
        follow_redirects=False,
    )
    assert c1.status_code == 303
    quote_url = c1.headers["location"].split("?")[0]
    quote_code = quote_url.rsplit("/", 1)[-1]
    ver = _extract_version(client.get(quote_url).text)
    assert client.post(f"{quote_url}/issue", data={"version": str(ver)}, follow_redirects=False).status_code == 303

    quote_detail_html = client.get(quote_url).text
    assert f"/sales/quotes/{quote_code}/confirm-order" in quote_detail_html

    confirm_page = client.get(f"/sales/quotes/{quote_code}/confirm-order")
    assert confirm_page.status_code == 200
    q_ver = _extract_version(confirm_page.text)

    submit_res = client.post(
        f"/sales/quotes/{quote_code}/confirm-order",
        data={
            "payment_due_date": due_date,
            "quote_version": str(q_ver),
            "contact_channel": "EMAIL",
            "feedback_content": "Chốt đơn trên SSR",
            "shipper_name": "Kho Thủ Đức",
            "shipper_phone": "0907778889",
            "consignee_name": "Công trình Vũng Tàu",
            "consignee_phone": "0905556667",
        },
        files={"evidence_file": ("po.png", PNG_BYTES, "image/png")},
        follow_redirects=False,
    )
    assert submit_res.status_code == 303
    order_url = submit_res.headers["location"].split("?")[0]
    assert order_url.startswith("/sales/orders/ORD-")

    order_page = client.get(order_url)
    assert order_page.status_code == 200
    assert "CONFIRMED" in order_page.text
    assert "UNASSIGNED" in order_page.text
    assert "6.200.000" in order_page.text

    # Order list filters & displays created order
    order_code = order_url.rsplit("/", 1)[-1]
    list_page = client.get(f"/sales/orders?search={order_code}")
    assert list_page.status_code == 200
    assert order_code in list_page.text
    assert pub_req.request_code in list_page.text

    # MGR can view list/detail (read-only), confirm CTA hidden, confirm endpoint returns 403
    _login_ssr(client, "mgr_test")
    mgr_list = client.get("/sales/orders")
    assert mgr_list.status_code == 200
    assert "Chế Độ Chỉ Đọc (MGR)" in mgr_list.text
    mgr_quote_page = client.get(quote_url)
    assert mgr_quote_page.status_code == 200
    assert "/confirm-order" not in mgr_quote_page.text
    assert client.get(f"/sales/quotes/{quote_code}/confirm-order").status_code == 403

    # PUB-04 lookup by ORD- code with lookup_token exposes CONFIRMED milestone without leaking financial/due-date secrets (BR-18)
    client.get("/logout", follow_redirects=False)
    lookup_res = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": order_code, "lookup_token": pub_req.lookup_token},
    )
    assert lookup_res.status_code == 200
    lookup_text = lookup_res.text
    assert order_code in lookup_text
    assert "CONFIRMED" in lookup_text
    assert "6200000" not in lookup_text
    assert "6.200.000" not in lookup_text
    assert due_date not in lookup_text
    assert "payment_due_date" not in lookup_text
    assert "Chốt đơn trên SSR" not in lookup_text


def test_ssr_confirm_order_form_preserves_inputs_on_400_error(
    client: TestClient, db_session: Session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("QUOTE_FEEDBACK_UPLOAD_DIR", str(tmp_path))
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    cust_svc = CustomerService(db_session)
    cust, _ = cust_svc.list_customers(status="ACTIVE", search="CUS-DEMO-001")
    intake = ServiceRequestIntakeService(db_session)
    req = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": cust[0].name,
            "contact_name": "Anh Toàn",
            "phone": "0912345678",
            "customer_id": cust[0].id,
            "pickup_location": "Quận 9",
            "dropoff_location": "Đồng Nai",
            "cargo_description": "Bao bì",
            "estimated_weight_kg": 800,
            "expected_pickup_time": _future_iso(24),
        },
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    intake.transition_status(
        req.request_code,
        target_status="CLARIFYING",
        reason=None,
        version=req.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )

    _login_ssr(client, "sal_test")
    valid_until = (date.today() + timedelta(days=5)).isoformat()
    c1 = client.post(
        "/sales/quotes/create",
        data={
            "request_code": req.request_code,
            "valid_until": valid_until,
            "expected_schedule_summary": "Ngày mai",
            "scope_summary": "Quận 9 - Đồng Nai",
            "conditions": "Chưa VAT",
            "line_desc": ["Cước vận chuyển"],
            "line_unit": ["Chuyến"],
            "line_qty": ["1"],
            "line_price": ["2500000"],
            "line_notes": [""],
        },
        follow_redirects=False,
    )
    quote_url = c1.headers["location"].split("?")[0]
    quote_code = quote_url.rsplit("/", 1)[-1]
    ver = _extract_version(client.get(quote_url).text)
    client.post(f"{quote_url}/issue", data={"version": str(ver)}, follow_redirects=False)
    q_ver = _extract_version(client.get(f"/sales/quotes/{quote_code}/confirm-order").text)

    # Submit past payment_due_date -> expect 400 and preserved input fields
    past_due = (date.today() - timedelta(days=3)).isoformat()
    bad_res = client.post(
        f"/sales/quotes/{quote_code}/confirm-order",
        data={
            "payment_due_date": past_due,
            "quote_version": str(q_ver),
            "committed_schedule_summary": "Cam kết giao lúc 09:00",
            "contact_channel": "PHONE",
            "feedback_content": "Giữ nguyên ghi chú này khi lỗi",
            "shipper_name": "Kho Quận 9 Giữ Nguyên",
            "shipper_phone": "0901234567",
            "consignee_name": "Kho Đồng Nai Giữ Nguyên",
            "consignee_phone": "0907654321",
        },
        follow_redirects=False,
    )
    assert bad_res.status_code == 400
    assert "alert-danger" in bad_res.text
    assert "Kho Quận 9 Giữ Nguyên" in bad_res.text
    assert "Kho Đồng Nai Giữ Nguyên" in bad_res.text
    assert "Giữ nguyên ghi chú này khi lỗi" in bad_res.text
    assert past_due in bad_res.text
