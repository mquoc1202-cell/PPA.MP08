from datetime import date, datetime, timedelta
import re
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
import pymupdf
from sqlalchemy.orm import Session

from src.core.seed import seed_demo_customers, seed_public_contents
from src.services.customer_service import CustomerService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_request_service import ServiceRequestService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _login_ssr(client: TestClient, username: str) -> None:
    res = client.post("/login", data={"username": username, "password": "password123"}, follow_redirects=False)
    assert res.status_code == 303


def _extract_version(html: str) -> int:
    m = re.search(r'name="version"\s+value="(\d+)"', html)
    assert m is not None
    return int(m.group(1))


def test_ssr_quote_workflow_pdf_mgr_readonly_and_br18_isolation(
    client: TestClient, db_session: Session, seed_test_users
):
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    pub = ServiceRequestService(db_session)
    intake = ServiceRequestIntakeService(db_session)
    cust_svc = CustomerService(db_session)
    cust, _ = cust_svc.list_customers(status="ACTIVE", search="CUS-DEMO-001")

    # Create WEBSITE request, attach ACTIVE customer, move to CLARIFYING
    pub_req = pub.submit_public_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Công ty Bảo Giá SSR",
            "contact_name": "Anh Tâm",
            "phone": "0912345678",
            "consent_accepted": True,
            "submission_key": pub.generate_submission_key(),
            "pickup_location": "Quận 9, TP.HCM",
            "dropoff_location": "Cảng Cát Lái",
            "cargo_description": "Thiết bị công nghiệp",
            "estimated_weight_kg": 2500,
            "expected_pickup_time": _future_iso(24),
        },
        client_ip="127.0.0.1",
    )
    pub_token = pub_req.lookup_token
    assert pub_token is not None
    detail = intake.get_request_detail(pub_req.request_code)
    detail = intake.transition_status(
        pub_req.request_code,
        target_status="CLARIFYING",
        reason=None,
        version=detail.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    intake.attach_customer(
        pub_req.request_code,
        customer_id=cust[0].id,
        version=detail.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )

    # Unauthenticated /sales/quotes -> 303 /login
    assert client.get("/sales/quotes", follow_redirects=False).status_code == 303

    # DSP forbidden
    _login_ssr(client, "dsp_test")
    assert client.get("/sales/quotes", follow_redirects=False).status_code == 403

    # SAL sees "Lập Báo Giá Nháp" button on request detail
    client.cookies.clear()
    _login_ssr(client, "sal_test")
    req_detail_res = client.get(f"/sales/requests/{pub_req.request_code}", follow_redirects=False)
    assert req_detail_res.status_code == 200
    assert "Lập Báo Giá Nháp" in req_detail_res.text

    # Invalid draft submit (zero total) returns 400 and preserves input fields
    bad_create = client.post(
        "/sales/quotes/create",
        data={
            "request_code": pub_req.request_code,
            "valid_until": (date.today() + timedelta(days=5)).isoformat(),
            "expected_schedule_summary": "Ngày mai 09:00",
            "scope_summary": "Phạm vi giữ nguyên khi 400",
            "conditions": "Điều kiện giữ nguyên",
            "line_desc": ["Phí zero"],
            "line_unit": ["Chuyến"],
            "line_qty": ["1"],
            "line_price": ["0"],
            "line_notes": [""],
        },
        follow_redirects=False,
    )
    assert bad_create.status_code == 400
    assert "Phạm vi giữ nguyên khi 400" in bad_create.text

    # Valid draft submit redirects 303 -> detail shows DRAFT & 1,875,002 VND
    secret_internal_note = "Biên lợi nhuận nội bộ cực mật 22%"
    secret_price_str = "1.875.002"
    ok_create = client.post(
        "/sales/quotes/create",
        data={
            "request_code": pub_req.request_code,
            "valid_until": (date.today() + timedelta(days=7)).isoformat(),
            "expected_schedule_summary": "02/12/2026 - 03/12/2026",
            "scope_summary": "Vận tải Quận 9 đi Cảng Cát Lái",
            "conditions": "Chưa VAT, thanh toán trong 15 ngày",
            "internal_notes": secret_internal_note,
            "line_desc": ["Cước vận tải chính"],
            "line_unit": ["Tấn"],
            "line_qty": ["1.5"],
            "line_price": ["1250001"],
            "line_notes": ["Xe thùng kín"],
        },
        follow_redirects=False,
    )
    assert ok_create.status_code == 303
    quote_detail_url = ok_create.headers["location"].split("?")[0]
    quote_code = quote_detail_url.rsplit("/", 1)[-1]

    draft_html = client.get(quote_detail_url).text
    assert secret_price_str in draft_html
    assert "DRAFT" in draft_html

    # Edit draft via SSR POST -> adds second fee line
    edit_page = client.get(f"{quote_detail_url}/edit")
    ver = _extract_version(edit_page.text)
    ok_edit = client.post(
        f"{quote_detail_url}/edit",
        data={
            "version": str(ver),
            "valid_until": (date.today() + timedelta(days=10)).isoformat(),
            "expected_schedule_summary": "02/12/2026 - 03/12/2026",
            "scope_summary": "Vận tải Quận 9 đi Cảng Cát Lái (bốc xếp)",
            "conditions": "Chưa VAT, thanh toán trong 15 ngày",
            "internal_notes": secret_internal_note,
            "line_desc": ["Cước vận tải chính", "Phí bốc xếp"],
            "line_unit": ["Tấn", "Lượt"],
            "line_qty": ["1.5", "1"],
            "line_price": ["1250001", "500000"],
            "line_notes": ["Xe thùng kín", "Nhân công 2 người"],
        },
        follow_redirects=False,
    )
    assert ok_edit.status_code == 303
    edited_html = client.get(quote_detail_url).text
    assert "2.375.002 VND" in edited_html

    # Issue SENT via SSR
    ver = _extract_version(edited_html)
    issue_res = client.post(
        f"{quote_detail_url}/issue",
        data={"version": str(ver)},
        follow_redirects=False,
    )
    assert issue_res.status_code == 303
    issued_html = client.get(quote_detail_url).text
    assert "SENT" in issued_html
    assert "Sửa Nháp" not in issued_html
    assert intake.get_request_detail(pub_req.request_code).status == "QUOTING"

    # Download PDF via SSR and verify TPL-SAL-001 contents
    pdf_res = client.get(f"{quote_detail_url}/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"].startswith("application/pdf")
    doc = pymupdf.open(stream=pdf_res.content, filetype="pdf")
    pdf_text = "\n".join(p.get_text() for p in doc)
    doc.close()
    assert quote_code in pdf_text
    assert "2.375.002 VND" in pdf_text
    assert secret_internal_note not in pdf_text

    # MGR read-only SSR check
    client.cookies.clear()
    _login_ssr(client, "mgr_test")
    assert "Chế Độ Chỉ Đọc (MGR)" in client.get("/sales/quotes").text
    assert quote_code in client.get("/sales/quotes").text
    assert client.get(f"{quote_detail_url}/pdf").status_code == 200
    assert client.post(f"{quote_detail_url}/issue", data={"version": "1"}, follow_redirects=False).status_code == 403

    # PUB-04 BR-18 isolation: zero quote price/condition/notes leakage on public lookup
    client.cookies.clear()
    pub_lookup = client.post("/lookup", data={"lookup_code": pub_req.request_code, "lookup_token": pub_token})
    assert pub_lookup.status_code == 200
    assert quote_code not in pub_lookup.text
    assert "2.375.002" not in pub_lookup.text
    assert secret_internal_note not in pub_lookup.text
