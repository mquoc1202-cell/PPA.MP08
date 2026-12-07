from datetime import datetime, timedelta
import re
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.seed import seed_demo_customers, seed_public_contents
from src.models.service_request import ServiceRequest
from src.services.customer_service import CustomerService
from src.services.service_request_service import ServiceRequestService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _login_ssr(client: TestClient, username: str) -> None:
    res = client.post("/login", data={"username": username, "password": "password123"}, follow_redirects=False)
    assert res.status_code == 303


def _extract_version(html: str) -> int:
    m = re.search(r'name="version"\s+value="(\d+)"', html)
    assert m is not None, "Missing hidden version input in detail page"
    return int(m.group(1))


def test_ssr_intake_workflow_token_coexistence_and_br18_isolation(
    client: TestClient, db_session: Session, seed_test_users
):
    seed_public_contents(db_session)
    seed_demo_customers(db_session)

    # Unauthenticated redirected to /login
    assert client.get("/sales/requests", follow_redirects=False).status_code == 303

    # DSP & ADM blocked with 403
    for forbidden in ("dsp_test", "adm_test"):
        client.cookies.clear()
        _login_ssr(client, forbidden)
        assert client.get("/sales/requests", follow_redirects=False).status_code == 403

    # Seed a WEBSITE request with PUB-02 to inspect unified inbox & BR-18 later
    pub_service = ServiceRequestService(db_session)
    web_req = pub_service.submit_public_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Công ty Website SSR",
            "contact_name": "Chị Lan Web",
            "phone": "0912000777",
            "notes": "Ghi chú gốc từ website",
            "consent_accepted": True,
            "submission_key": pub_service.generate_submission_key(),
            "pickup_location": "Kho Sóng Thần",
            "dropoff_location": "Cảng Hiệp Phước",
            "cargo_description": "Hàng tiêu dùng",
            "estimated_weight_kg": 1500,
            "expected_pickup_time": _future_iso(24),
        },
        client_ip="127.0.0.1",
    )
    old_web_token = web_req.lookup_token
    assert old_web_token is not None

    # SAL logs in
    client.cookies.clear()
    _login_ssr(client, "sal_test")

    # PUB-03 route /sales/requests/token STILL works without colliding with /{request_code}
    token_page = client.get("/sales/requests/token", follow_redirects=False)
    assert token_page.status_code == 200

    # Unified inbox shows WEBSITE request + Asia/Ho_Chi_Minh timezone
    inbox_res = client.get("/sales/requests", follow_redirects=False)
    assert inbox_res.status_code == 200
    assert "no-store" in inbox_res.headers.get("cache-control", "").lower()
    assert web_req.request_code in inbox_res.text
    assert "Asia/Ho_Chi_Minh" in inbox_res.text
    assert "Tạo Yêu Cầu Nội Bộ" in inbox_res.text

    # Unmatched search displays empty state
    empty_res = client.get("/sales/requests?search=KHONG_TON_TAI_XYZ", follow_redirects=False)
    assert empty_res.status_code == 200
    assert "Chưa có dữ liệu nào trong danh mục hoặc không khớp bộ lọc" in empty_res.text

    # Invalid INTERNAL create returns 400 and preserves user input
    bad_create = client.post(
        "/sales/requests/create",
        data={
            "service_type": "FREIGHT",
            "customer_name": "Công ty Giữ Nguyên Form",
            "contact_name": "Anh Duy",
            "phone": "123",
            "pickup_location": "A",
            "dropoff_location": "B",
            "freight_cargo_description": "Hàng thử",
            "freight_estimated_weight_kg": "100",
            "expected_pickup_time": _future_iso(24),
        },
        follow_redirects=False,
    )
    assert bad_create.status_code == 400
    assert "Công ty Giữ Nguyên Form" in bad_create.text

    # ServiceRequestValidationError (e.g. past expected_pickup_time) must return 400, never 500
    past_pickup = (datetime.now(HCM_TZ) - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")
    past_time_create = client.post(
        "/sales/requests/create",
        data={
            "service_type": "FREIGHT",
            "customer_name": "Công ty Giờ Quá Khứ",
            "contact_name": "Anh Duy",
            "phone": "0909123456",
            "pickup_location": "Kho A",
            "dropoff_location": "Kho B",
            "freight_cargo_description": "Hàng thử",
            "freight_estimated_weight_kg": "100",
            "expected_pickup_time": past_pickup,
        },
        follow_redirects=False,
    )
    assert past_time_create.status_code == 400
    assert "Công ty Giờ Quá Khứ" in past_time_create.text

    # Valid INTERNAL create returns 303 and flashes one-time token ONLY on first render
    ok_create = client.post(
        "/sales/requests/create",
        data={
            "service_type": "FREIGHT",
            "customer_name": "Công ty Nội Bộ SSR",
            "contact_name": "Anh Hùng",
            "phone": "0909555444",
            "issue_lookup_token": "true",
            "pickup_location": "Quận 9",
            "dropoff_location": "Đồng Nai",
            "freight_cargo_description": "Thiết bị điện",
            "freight_estimated_weight_kg": "2000",
            "expected_pickup_time": _future_iso(30),
        },
        follow_redirects=False,
    )
    assert ok_create.status_code == 303
    internal_detail_url = ok_create.headers["location"]
    first_detail = client.get(internal_detail_url, follow_redirects=False)
    assert first_detail.status_code == 200
    assert "Token Tra Cứu PUB-04 Mới" in first_detail.text
    # Second view no longer shows one-time token banner
    second_detail = client.get(internal_detail_url.split("?")[0], follow_redirects=False)
    assert second_detail.status_code == 200
    assert "Token Tra Cứu PUB-04 Mới" not in second_detail.text

    # Work on WEBSITE request: NEW -> CLARIFYING -> attach ACTIVE customer -> clarify -> QUOTING
    web_detail = client.get(f"/sales/requests/{web_req.request_code}", follow_redirects=False)
    assert web_detail.status_code == 200
    ver = _extract_version(web_detail.text)

    r1 = client.post(
        f"/sales/requests/{web_req.request_code}/status",
        data={"target_status": "CLARIFYING", "version": str(ver)},
        follow_redirects=False,
    )
    assert r1.status_code == 303

    web_detail = client.get(f"/sales/requests/{web_req.request_code}")
    ver = _extract_version(web_detail.text)
    cust_svc = CustomerService(db_session)
    active_cust, _ = cust_svc.list_customers(status="ACTIVE", search="CUS-DEMO-001")
    r2 = client.post(
        f"/sales/requests/{web_req.request_code}/customer",
        data={"customer_id": str(active_cust[0].id), "version": str(ver)},
        follow_redirects=False,
    )
    assert r2.status_code == 303

    web_detail = client.get(f"/sales/requests/{web_req.request_code}")
    ver = _extract_version(web_detail.text)
    internal_note_secret = "Ghi chú nội bộ SAL cực mật về chiết khấu"
    r3 = client.post(
        f"/sales/requests/{web_req.request_code}/clarifications",
        data={
            "contact_channel": "PHONE",
            "summary": internal_note_secret,
            "supplemental_key": "dropoff_location",
            "supplemental_value": "Cảng Hiệp Phước - Bến 2",
            "version": str(ver),
        },
        follow_redirects=False,
    )
    assert r3.status_code == 303

    web_detail = client.get(f"/sales/requests/{web_req.request_code}")
    assert "Cảng Hiệp Phước" in web_detail.text
    assert "Cảng Hiệp Phước - Bến 2" in web_detail.text
    assert internal_note_secret in web_detail.text
    ver = _extract_version(web_detail.text)

    r4 = client.post(
        f"/sales/requests/{web_req.request_code}/status",
        data={"target_status": "QUOTING", "version": str(ver)},
        follow_redirects=False,
    )
    assert r4.status_code == 303

    # Verified token reissue via SSR -> invalidates old token & activates new token
    verify_text = "Xác minh qua cuộc gọi 0912000777 lúc 10h"
    reissue_res = client.post(
        f"/sales/requests/{web_req.request_code}/token/reissue-verified",
        data={"verification_method": verify_text, "reason": "Khách mất token cũ"},
        follow_redirects=False,
    )
    assert reissue_res.status_code == 303
    reissued_page = client.get(reissue_res.headers["location"], follow_redirects=False)
    assert reissued_page.status_code == 200
    token_match = re.search(r"select-all\">([^<]+)<", reissued_page.text)
    assert token_match is not None
    new_web_token = token_match.group(1).strip()
    assert new_web_token != old_web_token

    # Verify PUB-04 isolation (BR-18): old token rejected 404, new token returns 200, zero leakage of clarifications/audit/sal_test
    pub_client = client
    pub_client.cookies.clear()
    old_lookup = pub_client.post(
        "/lookup",
        data={"lookup_code": web_req.request_code, "lookup_token": old_web_token},
    )
    assert old_lookup.status_code == 404
    pub_ok = pub_client.post(
        "/lookup",
        data={"lookup_code": web_req.request_code, "lookup_token": new_web_token},
    )
    assert pub_ok.status_code == 200
    assert internal_note_secret not in pub_ok.text
    assert verify_text not in pub_ok.text
    assert "sal_test" not in pub_ok.text

    # MGR read-only SSR check: can inspect detail, write controls hidden, POST blocked 403
    _login_ssr(client, "mgr_test")
    mgr_inbox = client.get("/sales/requests", follow_redirects=False)
    assert mgr_inbox.status_code == 200
    assert "Tạo Yêu Cầu Nội Bộ" not in mgr_inbox.text
    assert "Chế Độ Chỉ Đọc (MGR)" in mgr_inbox.text

    mgr_detail = client.get(f"/sales/requests/{web_req.request_code}", follow_redirects=False)
    assert mgr_detail.status_code == 200
    assert "Chỉ Đọc" in mgr_detail.text
    assert client.post(f"/sales/requests/{web_req.request_code}/status", data={"target_status": "CLOSED_LOST", "version": "1", "reason": "No"}, follow_redirects=False).status_code == 403
    assert db_session.query(ServiceRequest).filter(ServiceRequest.request_code == web_req.request_code).first() is not None
