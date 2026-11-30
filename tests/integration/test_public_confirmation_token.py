from datetime import datetime, timedelta
import logging
import re
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.seed import seed_public_contents
from src.models.lookup_token import LookupTokenStatus, RequestLookupToken
from src.models.service_request import ServiceRequest
from src.services.lookup_token_service import LookupTokenService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _extract_submission_key(html: str) -> str:
    match = re.search(r'name="submission_key"\s+value="([^"]+)"', html)
    assert match is not None, "Missing hidden submission_key in form"
    return match.group(1)


def _extract_plaintext_token(html: str) -> str:
    match = re.search(r'id="lookupTokenValue"[^>]*>([^<]+)<', html)
    assert match is not None, "Missing #lookupTokenValue element on confirmation page"
    return match.group(1).strip()


def test_ssr_confirmation_displays_token_once_protects_double_submit_and_hides_from_logs(
    client: TestClient, db_session: Session, caplog
):
    """US1 & NFR-03/08: Full SSR submit -> 303 confirmation shows token once, double-submit preserves token."""
    caplog.set_level(logging.DEBUG)
    seed_public_contents(db_session)

    form_res = client.get("/requests/new?service=FREIGHT")
    assert form_res.status_code == 200
    sub_key = _extract_submission_key(form_res.text)

    payload = {
        "service_type": "FREIGHT",
        "submission_key": sub_key,
        "customer_name": "Công ty Vận Tải Phương Nam",
        "contact_name": "Lê Thị Mai",
        "phone": "0909888777",
        "email": "mai@phuongnam.vn",
        "notes": "Hàng dễ vỡ",
        "pickup_location": "Quận 7, TP.HCM",
        "dropoff_location": "Bình Dương",
        "freight_cargo_description": "Thiết bị gốm sứ",
        "freight_estimated_weight_kg": "750",
        "expected_pickup_time": _future_iso(24),
        "consent_accepted": "true",
    }
    post1 = client.post("/requests/new", data=payload, follow_redirects=False)
    assert post1.status_code == 303
    assert post1.headers["location"] == "/requests/confirmation"
    # No token or code in redirect URL
    assert "token=" not in post1.headers["location"]
    assert "REQ-" not in post1.headers["location"]

    conf1 = client.get("/requests/confirmation", follow_redirects=False)
    assert conf1.status_code == 200
    assert "no-store" in conf1.headers.get("cache-control", "").lower()
    assert "TOKEN TRA CỨU BẢO MẬT (NFR-03)" in conf1.text
    assert "Sao Chép Token" in conf1.text
    assert "chưa phải xác nhận cung cấp dịch vụ, chưa giữ xe và chưa chốt báo giá" in conf1.text

    plaintext_token = _extract_plaintext_token(conf1.text)
    assert len(plaintext_token) >= 22

    # Only hash exists in database, never plaintext
    req_row = db_session.query(ServiceRequest).one()
    tok_row = db_session.query(RequestLookupToken).filter(
        RequestLookupToken.service_request_id == req_row.id
    ).one()
    assert tok_row.token_hash != plaintext_token
    assert LookupTokenService(db_session).verify_token(plaintext_token, tok_row.token_hash) is True

    # Double submit with same submission_key in same session MUST NOT lose session token
    post2 = client.post("/requests/new", data=payload, follow_redirects=False)
    assert post2.status_code == 303
    conf2 = client.get("/requests/confirmation", follow_redirects=False)
    assert conf2.status_code == 200
    assert _extract_plaintext_token(conf2.text) == plaintext_token

    # Starting a brand new form clears previous receipt & token from session
    client.get("/requests/new")
    conf_after_clear = client.get("/requests/confirmation", follow_redirects=False)
    assert conf_after_clear.status_code == 303
    assert conf_after_clear.headers["location"] == "/requests/new"

    # NFR-08: Plaintext token and hash never appear in logs
    combined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert plaintext_token not in combined_logs
    assert tok_row.token_hash not in combined_logs


def test_ssr_validation_failure_shows_no_fake_code_or_token(client: TestClient, db_session: Session):
    """US2: Validation failure stays on form with 400 and shows zero fake code/token."""
    seed_public_contents(db_session)
    form_res = client.get("/requests/new?service=FREIGHT")
    sub_key = _extract_submission_key(form_res.text)

    bad_res = client.post(
        "/requests/new",
        data={
            "service_type": "FREIGHT",
            "submission_key": sub_key,
            "customer_name": "Khách lỗi",
            "contact_name": "A",
            "phone": "0912345678",
            "pickup_location": "HCM",
            "dropoff_location": "Long An",
            "cargo_description": "Hàng mẫu",
            "estimated_weight_kg": "200",
            "expected_pickup_time": _future_iso(24),
            # Missing consent_accepted
        },
        follow_redirects=False,
    )
    assert bad_res.status_code == 400
    assert "lookupTokenValue" not in bad_res.text
    assert "REQ-" not in bad_res.text
    assert db_session.query(RequestLookupToken).count() == 0


def test_sal_ssr_token_management_ui_and_rbac(client: TestClient, db_session: Session, seed_test_users):
    """US3 / BR-17: SAL SSR screen requires SAL role, reissues with one-time display, revokes with audit trail."""
    seed_public_contents(db_session)

    # Create a public request first
    form_res = client.get("/requests/new?service=FREIGHT")
    sub_key = _extract_submission_key(form_res.text)
    client.post(
        "/requests/new",
        data={
            "service_type": "FREIGHT",
            "submission_key": sub_key,
            "customer_name": "Công ty Minh Long",
            "contact_name": "Vũ Hoàng",
            "phone": "0912345678",
            "pickup_location": "HCM",
            "dropoff_location": "Cần Thơ",
            "freight_cargo_description": "Nông sản",
            "freight_estimated_weight_kg": "1200",
            "expected_pickup_time": _future_iso(24),
            "consent_accepted": "true",
        },
        follow_redirects=False,
    )
    req_row = db_session.query(ServiceRequest).one()

    # Clear guest session before testing auth guards
    client.cookies.clear()

    # 1. Unauthenticated -> 303 /login
    unauth = client.get(f"/sales/requests/token?request_code={req_row.request_code}", follow_redirects=False)
    assert unauth.status_code == 303
    assert unauth.headers["location"].startswith("/login")

    # 2. DSP user -> 403
    client.post("/login", data={"username": "dsp_test", "password": "password123"}, follow_redirects=False)
    dsp_res = client.get(f"/sales/requests/token?request_code={req_row.request_code}", follow_redirects=False)
    assert dsp_res.status_code == 403

    # 3. SAL user -> 200, reissue displays token once, revoke updates audit trail
    client.post("/login", data={"username": "sal_test", "password": "password123"}, follow_redirects=False)
    sal_page = client.get(f"/sales/requests/token?request_code={req_row.request_code}", follow_redirects=False)
    assert sal_page.status_code == 200
    assert "no-store" in sal_page.headers.get("cache-control", "").lower()
    assert req_row.request_code in sal_page.text

    reissue_res = client.post(
        f"/sales/requests/{req_row.request_code}/token/reissue",
        data={"reason": "Khách hàng xác minh qua số điện thoại đăng ký"},
        follow_redirects=False,
    )
    assert reissue_res.status_code == 200
    assert "no-store" in reissue_res.headers.get("cache-control", "").lower()
    assert "TOKEN TRA CỨU MỚI (CHỈ HIỂN THỊ MỘT LẦN CHO SAL)" in reissue_res.text
    assert "sal_test" in reissue_res.text

    # Refreshing page again should NOT keep displaying the one-time token banner
    reissue_view_second = client.get(f"/sales/requests/token?request_code={req_row.request_code}", follow_redirects=False)
    assert reissue_view_second.status_code == 200
    assert "TOKEN TRA CỨU MỚI (CHỈ HIỂN THỊ MỘT LẦN CHO SAL)" not in reissue_view_second.text

    # Revoke active token via SSR
    revoke_res = client.post(
        f"/sales/requests/{req_row.request_code}/token/revoke",
        data={"reason": "Khách hàng yêu cầu hủy token tra cứu"},
        follow_redirects=False,
    )
    assert revoke_res.status_code == 200
    assert "no-store" in revoke_res.headers.get("cache-control", "").lower()
    assert LookupTokenStatus.REVOKED.value in revoke_res.text
    assert "Khách hàng yêu cầu hủy token tra cứu" in revoke_res.text
