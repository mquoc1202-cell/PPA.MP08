from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.models.lookup_token import LookupTokenStatus, RequestLookupToken

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _login_user(client: TestClient, username: str, password: str = "password123") -> None:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200


def _create_public_request_via_api(client: TestClient, submission_key: str) -> tuple[str, str]:
    payload = {
        "service_type": "FREIGHT",
        "customer_name": "Công ty Cổ phần Logistics API Test",
        "contact_name": "Trần Minh Khoa",
        "phone": "0912345678",
        "consent_accepted": True,
        "submission_key": submission_key,
        "pickup_location": "Quận 1, TP.HCM",
        "dropoff_location": "Cảng Cát Lái",
        "cargo_description": "Thiết bị công nghiệp",
        "estimated_weight_kg": 1500,
        "expected_pickup_time": _future_iso(24),
    }
    res1 = client.post("/api/v1/public/requests", json=payload, headers={"X-Forwarded-For": "198.51.100.21"})
    assert res1.status_code == 201
    body1 = res1.json()
    assert body1["success"] is True
    assert body1["data"]["lookup_token"]
    assert body1["data"]["lookup_token_notice"]

    # Idempotent replay does NOT mint or leak a duplicate token
    res2 = client.post("/api/v1/public/requests", json=payload, headers={"X-Forwarded-For": "198.51.100.21"})
    assert res2.status_code == 200
    body2 = res2.json()
    assert body2["meta"]["duplicate"] is True
    assert body2["data"]["request_code"] == body1["data"]["request_code"]
    assert body2["data"]["lookup_token"] is None

    return body1["data"]["request_code"], body1["data"]["lookup_token"]


def test_public_request_api_failed_validation_creates_no_token(client: TestClient, db_session: Session):
    """US2: Failed validation never returns a request_code or lookup_token and stores zero tokens."""
    res = client.post(
        "/api/v1/public/requests",
        json={
            "service_type": "FREIGHT",
            "customer_name": "Khách thiếu đồng ý",
            "contact_name": "A",
            "phone": "0912345678",
            "consent_accepted": False,
            "submission_key": "api_fail_tok_01",
            "pickup_location": "HCM",
            "dropoff_location": "Long An",
            "cargo_description": "Hàng mẫu",
            "estimated_weight_kg": 200,
            "expected_pickup_time": _future_iso(12),
        },
        headers={"X-Forwarded-For": "198.51.100.22"},
    )
    assert res.status_code in (400, 422)
    assert "REQ-" not in res.text
    assert db_session.query(RequestLookupToken).count() == 0


def test_sal_token_api_rbac_and_lifecycle(client: TestClient, db_session: Session, seed_test_users):
    """US3: Unauthenticated -> 401; DSP/MGR -> 403; SAL -> 200 inspect/reissue/revoke."""
    request_code, initial_token = _create_public_request_via_api(client, "api_sal_tok_sub_01")

    # 1. Unauthenticated access blocked with 401
    unauth_get = client.get(f"/api/v1/sales/requests/{request_code}/token")
    assert unauth_get.status_code == 401
    unauth_post = client.post(
        f"/api/v1/sales/requests/{request_code}/token/reissue",
        json={"reason": "Khách gọi hotline"},
    )
    assert unauth_post.status_code == 401

    # 2. DSP and MGR cannot inspect or manage lookup tokens (403)
    for forbidden_user in ("dsp_test", "mgr_test"):
        _login_user(client, forbidden_user)
        assert client.get(f"/api/v1/sales/requests/{request_code}/token").status_code == 403
        assert (
            client.post(
                f"/api/v1/sales/requests/{request_code}/token/reissue",
                json={"reason": "Thử vượt quyền"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/sales/requests/{request_code}/token/revoke",
                json={"reason": "Thử vượt quyền"},
            ).status_code
            == 403
        )

    # 3. SAL gets full metadata + audit log, never sees existing plaintext token on GET
    _login_user(client, "sal_test")
    sal_get = client.get(f"/api/v1/sales/requests/{request_code}/token")
    assert sal_get.status_code == 200
    assert "no-store" in sal_get.headers.get("cache-control", "").lower()
    sal_body = sal_get.json()
    assert sal_body["success"] is True
    assert sal_body["data"]["request_code"] == request_code
    assert sal_body["data"]["active_token_status"] == LookupTokenStatus.ACTIVE.value
    assert initial_token not in sal_get.text

    # 4. Short reason rejected (400/422)
    short_reason_res = client.post(
        f"/api/v1/sales/requests/{request_code}/token/reissue",
        json={"reason": "ab"},
    )
    assert short_reason_res.status_code in (400, 422)

    # 5. Unknown request code -> 404
    not_found_res = client.get("/api/v1/sales/requests/REQ-NOT-EXISTS/token")
    assert not_found_res.status_code == 404

    # 6. SAL reissues token -> returns new plaintext token once, revokes old
    reissue_res = client.post(
        f"/api/v1/sales/requests/{request_code}/token/reissue",
        json={"reason": "Đã xác minh CMND và SĐT khách hàng"},
    )
    assert reissue_res.status_code == 200
    assert "no-store" in reissue_res.headers.get("cache-control", "").lower()
    reissue_body = reissue_res.json()
    new_token = reissue_body["data"]["lookup_token"]
    assert new_token
    assert new_token != initial_token
    assert reissue_body["data"]["summary"]["active_token_status"] == LookupTokenStatus.ACTIVE.value
    assert len(reissue_body["data"]["summary"]["audit_logs"]) == 2

    # 7. SAL revokes active token -> status becomes REVOKED
    revoke_res = client.post(
        f"/api/v1/sales/requests/{request_code}/token/revoke",
        json={"reason": "Khách báo lộ token qua email chuyển tiếp"},
    )
    assert revoke_res.status_code == 200
    revoke_body = revoke_res.json()
    assert revoke_body["data"]["active_token_status"] == LookupTokenStatus.REVOKED.value
    assert len(revoke_body["data"]["audit_logs"]) == 3
