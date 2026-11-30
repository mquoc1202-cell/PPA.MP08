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


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _login_ssr(client: TestClient, username: str) -> None:
    res = client.post("/login", data={"username": username, "password": "password123"}, follow_redirects=False)
    assert res.status_code == 303


def _extract_version(html: str) -> int:
    m = re.search(r'name="version"\s+value="(\d+)"', html)
    assert m is not None
    return int(m.group(1))


def test_ssr_quote_versioning_rejection_acceptance_evidence_and_br18(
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
            "customer_name": "Công ty Phản Hồi SSR",
            "contact_name": "Anh Khánh",
            "phone": "0912345678",
            "consent_accepted": True,
            "submission_key": pub.generate_submission_key(),
            "pickup_location": "Biên Hòa",
            "dropoff_location": "Cảng Cát Lái",
            "cargo_description": "Bao bì giấy",
            "estimated_weight_kg": 1600,
            "expected_pickup_time": _future_iso(24),
        },
        client_ip="127.0.0.1",
    )
    pub_token = pub_req.lookup_token
    assert pub_token is not None
    d = intake.get_request_detail(pub_req.request_code)
    d = intake.transition_status(pub_req.request_code, target_status="CLARIFYING", reason=None, version=d.version, actor_user_id=seed_test_users["sal"].id, actor_username="sal_test")
    intake.attach_customer(pub_req.request_code, customer_id=cust[0].id, version=d.version, actor_user_id=seed_test_users["sal"].id, actor_username="sal_test")

    _login_ssr(client, "sal_test")
    valid_date = (date.today() + timedelta(days=7)).isoformat()

    # Create & Issue v1
    c1 = client.post(
        "/sales/quotes/create",
        data={
            "request_code": pub_req.request_code,
            "valid_until": valid_date,
            "expected_schedule_summary": "03/12/2026",
            "scope_summary": "Biên Hòa -> Cát Lái v1",
            "conditions": "Thanh toán 15 ngày",
            "line_desc": ["Cước vận tải v1"],
            "line_unit": ["Chuyến"],
            "line_qty": ["1"],
            "line_price": ["4000000"],
            "line_notes": [""],
        },
        follow_redirects=False,
    )
    assert c1.status_code == 303
    v1_url = c1.headers["location"].split("?")[0]
    v1_code = v1_url.rsplit("/", 1)[-1]
    ver1 = _extract_version(client.get(v1_url).text)
    assert client.post(f"{v1_url}/issue", data={"version": str(ver1)}, follow_redirects=False).status_code == 303

    # Revise v1 -> opens /v2/edit, edit & issue v2 (supersedes v1)
    rev1 = client.post(f"{v1_url}/revise", follow_redirects=False)
    assert rev1.status_code == 303
    v2_edit_url = rev1.headers["location"]
    assert v2_edit_url.endswith("/edit")
    v2_url = v2_edit_url.rsplit("/edit", 1)[0]
    v2_code = v2_url.rsplit("/", 1)[-1]

    ver2 = _extract_version(client.get(v2_edit_url).text)
    client.post(
        v2_edit_url,
        data={
            "version": str(ver2),
            "valid_until": valid_date,
            "expected_schedule_summary": "03/12/2026",
            "scope_summary": "Biên Hòa -> Cát Lái v2",
            "conditions": "Thanh toán 15 ngày",
            "line_desc": ["Cước vận tải v2"],
            "line_unit": ["Chuyến"],
            "line_qty": ["1"],
            "line_price": ["3700000"],
            "line_notes": [""],
        },
        follow_redirects=False,
    )
    ver2 = _extract_version(client.get(v2_url).text)
    assert client.post(f"{v2_url}/issue", data={"version": str(ver2)}, follow_redirects=False).status_code == 303

    # v1 is now SUPERSEDED; submitting feedback on v1 returns 400
    assert (
        client.post(
            f"{v1_url}/feedback",
            data={"outcome": "ACCEPTED", "contact_channel": "PHONE", "version": "2", "feedback_content": "Try stale"},
            follow_redirects=False,
        ).status_code
        == 400
    )

    # Record REJECTED feedback on v2
    reject_reason_secret = "Khách chê giá 3.7tr hơi cao, xin giá 3.4tr"
    ver2 = _extract_version(client.get(v2_url).text)
    rej_res = client.post(
        f"{v2_url}/feedback",
        data={"outcome": "REJECTED", "contact_channel": "PHONE", "version": str(ver2), "feedback_content": reject_reason_secret},
        follow_redirects=False,
    )
    assert rej_res.status_code == 303
    assert "REJECTED" in client.get(v2_url).text

    # Revise rejected v2 -> v3 -> issue v3 -> record ACCEPTED with PNG attachment
    rev2 = client.post(f"{v2_url}/revise", follow_redirects=False)
    v3_edit_url = rev2.headers["location"]
    v3_url = v3_edit_url.rsplit("/edit", 1)[0]
    v3_code = v3_url.rsplit("/", 1)[-1]
    ver3 = _extract_version(client.get(v3_edit_url).text)
    client.post(
        v3_edit_url,
        data={
            "version": str(ver3),
            "valid_until": valid_date,
            "expected_schedule_summary": "03/12/2026",
            "scope_summary": "Biên Hòa -> Cát Lái v3 chốt",
            "conditions": "Thanh toán 15 ngày",
            "line_desc": ["Cước vận tải chốt"],
            "line_unit": ["Chuyến"],
            "line_qty": ["1"],
            "line_price": ["3400000"],
            "line_notes": [""],
        },
        follow_redirects=False,
    )
    ver3 = _extract_version(client.get(v3_url).text)
    assert client.post(f"{v3_url}/issue", data={"version": str(ver3)}, follow_redirects=False).status_code == 303

    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR_ACCEPT_EVIDENCE"
    accept_text_secret = "Khách gửi ảnh ký duyệt PO chốt v3"
    ver3 = _extract_version(client.get(v3_url).text)
    acc_res = client.post(
        f"{v3_url}/feedback",
        data={"outcome": "ACCEPTED", "contact_channel": "EMAIL", "version": str(ver3), "feedback_content": accept_text_secret},
        files={"evidence_file": ("po_ky_duyet.png", png_bytes, "image/png")},
        follow_redirects=False,
    )
    assert acc_res.status_code == 303
    v3_html = client.get(v3_url).text
    assert "ACCEPTED" in v3_html
    assert "po_ky_duyet.png" in v3_html
    assert "Tạo Phiên Bản Điều Chỉnh" not in v3_html

    # Download evidence via SSR matches exact uploaded PNG
    ev_res = client.get(f"{v3_url}/feedback/evidence")
    assert ev_res.status_code == 200
    assert ev_res.content == png_bytes

    # Request detail shows full version lineage (v1 SUPERSEDED, v2 REJECTED, v3 ACCEPTED)
    req_html = client.get(f"/sales/requests/{pub_req.request_code}").text
    assert v1_code in req_html and v2_code in req_html and v3_code in req_html

    # MGR read-only check & PUB-04 BR-18 isolation check
    client.cookies.clear()
    _login_ssr(client, "mgr_test")
    assert client.get(f"{v3_url}/feedback/evidence").status_code == 200
    assert "Lưu Phản Hồi Khách Hàng" not in client.get(v3_url).text

    client.cookies.clear()
    pub_lookup = client.post("/lookup", data={"lookup_code": pub_req.request_code, "lookup_token": pub_token})
    assert pub_lookup.status_code == 200
    assert v1_code not in pub_lookup.text
    assert v3_code not in pub_lookup.text
    assert reject_reason_secret not in pub_lookup.text
    assert accept_text_secret not in pub_lookup.text
    assert "po_ky_duyet.png" not in pub_lookup.text
