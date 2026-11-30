from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.models.lookup_token import RequestLookupToken
from src.models.service_request import ServiceRequest, ServiceRequestStatus
from src.models.trip import Trip, TripStatus
from src.models.trip_event import TripEvent, TripEventType
from src.models.trip_issue import IssueStatus, TripIssue

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _seed_linked_request_via_api(client: TestClient, db_session: Session, sub_key: str) -> tuple[str, str, str]:
    res = client.post(
        "/api/v1/public/requests",
        json={
            "service_type": "FREIGHT",
            "customer_name": "Công ty API Lookup Bí Mật",
            "contact_name": "Nguyễn Văn Secret",
            "phone": "0912345678",
            "email": "secret-api@example.vn",
            "notes": "SECRET_CUSTOMER_API_NOTE",
            "consent_accepted": True,
            "submission_key": sub_key,
            "pickup_location": "Quận 7, TP.HCM",
            "dropoff_location": "Bình Dương",
            "cargo_description": "Thiết bị mẫu",
            "estimated_weight_kg": 900,
            "expected_pickup_time": _future_iso(24),
        },
        headers={"X-Forwarded-For": "203.0.113.200"},
    )
    assert res.status_code == 201
    req_code = res.json()["data"]["request_code"]
    token = res.json()["data"]["lookup_token"]

    req_row = db_session.query(ServiceRequest).filter(ServiceRequest.request_code == req_code).one()
    now = datetime.now(timezone.utc)
    trip = Trip(
        reference_code=f"TRIP-{sub_key}",
        sender_name="Sender Confidential",
        sender_phone="0900111222",
        pickup_address="Depot A",
        delivery_address="Depot B",
        cargo_weight_kg=900,
        cargo_type="Hàng mẫu",
        status=TripStatus.IN_TRANSIT.value,
        notes="SECRET_TRIP_COST_NOTE",
    )
    db_session.add(trip)
    db_session.flush()
    db_session.add_all([
        TripEvent(
            trip_id=trip.id,
            event_type=TripEventType.PICKUP_CONFIRMED.value,
            from_status=TripStatus.ASSIGNED.value,
            to_status=TripStatus.PICKED_UP.value,
            actual_time=now - timedelta(hours=2),
            recorded_at=now - timedelta(hours=2),
            notes="SECRET_EVENT_NOTE",
        ),
        TripIssue(
            trip_id=trip.id,
            issue_type="TRAFFIC_DELAY",
            description="SECRET_RAW_ISSUE_DESC",
            handled_by="SECRET_HANDLER_USER",
            status=IssueStatus.OPEN.value,
            occurred_at=now - timedelta(hours=1),
        ),
    ])
    order_code = f"ORD-API-{req_code[-6:]}"
    req_row.order_code = order_code
    req_row.linked_trip_id = trip.id
    req_row.status = ServiceRequestStatus.CONFIRMED.value
    db_session.commit()
    return req_code, order_code, token


def test_public_lookup_api_success_br18_and_no_store(client: TestClient, db_session: Session):
    """US1 & US2: POST /api/v1/public/lookup supports REQ- & ORD- with BR-18 allowlist and no-store."""
    req_code, order_code, token = _seed_linked_request_via_api(client, db_session, "api_lookup_01")

    res_req = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": req_code, "lookup_token": token},
        headers={"X-Forwarded-For": "198.51.100.10"},
    )
    assert res_req.status_code == 200
    assert "no-store" in res_req.headers.get("cache-control", "").lower()
    body_req = res_req.json()
    assert body_req["success"] is True
    assert body_req["meta"]["lookup_matched_by"] == "REQUEST_CODE"
    assert body_req["data"]["request_code"] == req_code
    assert body_req["data"]["order_code"] == order_code
    assert body_req["data"]["has_order"] is True
    assert body_req["data"]["public_status"] == "DELAYED_OR_ISSUE"

    # Lookup via order_code with exact same token
    res_ord = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": order_code.lower(), "lookup_token": token},
        headers={"X-Forwarded-For": "198.51.100.10"},
    )
    assert res_ord.status_code == 200
    assert res_ord.json()["meta"]["lookup_matched_by"] == "ORDER_CODE"
    assert res_ord.json()["data"]["request_code"] == req_code

    # Strict BR-18 check on raw JSON payload
    for forbidden in [
        "Công ty API Lookup Bí Mật",
        "Nguyễn Văn Secret",
        "0912345678",
        "secret-api@example.vn",
        "SECRET_CUSTOMER_API_NOTE",
        "203.0.113.200",
        "SECRET_TRIP_COST_NOTE",
        "SECRET_EVENT_NOTE",
        "SECRET_RAW_ISSUE_DESC",
        "SECRET_HANDLER_USER",
        token,
    ]:
        assert forbidden not in res_ord.text


def test_public_lookup_api_anti_oracle_xss_and_rate_limit(client: TestClient, db_session: Session, seed_test_users):
    """US2 & US3: Identical 404 across 4 failure modes, XSS 422 rejection, and 429 after 10 fails/IP/15m."""
    req_code, _, token = _seed_linked_request_via_api(client, db_session, "api_lookup_02")
    req_revoked, _, tok_revoked = _seed_linked_request_via_api(client, db_session, "api_lookup_03")
    req_expired, _, tok_expired = _seed_linked_request_via_api(client, db_session, "api_lookup_04")

    # Revoke req_revoked via SAL API
    client.post("/api/v1/auth/login", json={"username": "sal_test", "password": "password123"})
    client.post(f"/api/v1/sales/requests/{req_revoked}/token/revoke", json={"reason": "Thu hồi test oracle"})
    client.cookies.clear()

    # Expire req_expired in DB
    exp_row = db_session.query(ServiceRequest).filter(ServiceRequest.request_code == req_expired).one()
    tok_row = db_session.query(RequestLookupToken).filter(RequestLookupToken.service_request_id == exp_row.id).one()
    tok_row.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db_session.commit()

    # All 4 invalid cases return identical 404 & identical error object
    cases = [
        ("REQ-DOES-NOT-EXIST", token, "198.51.100.31"),
        (req_code, "WrongTokenValue12345", "198.51.100.32"),
        (req_revoked, tok_revoked, "198.51.100.33"),
        (req_expired, tok_expired, "198.51.100.34"),
    ]
    responses = [
        client.post(
            "/api/v1/public/lookup",
            json={"lookup_code": c_code, "lookup_token": c_tok},
            headers={"X-Forwarded-For": c_ip},
        )
        for c_code, c_tok, c_ip in cases
    ]
    for r in responses:
        assert r.status_code == 404
    first_json = responses[0].json()
    for r in responses[1:]:
        assert r.json() == first_json

    # NFR-12 XSS payload rejected cleanly
    xss_res = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": "<script>alert(1)</script>", "lookup_token": token},
        headers={"X-Forwarded-For": "198.51.100.35"},
    )
    assert xss_res.status_code in (400, 422)

    # NFR-03: 10 failures from same IP -> 11th returns 429
    flood_ip = "198.51.100.99"
    for _ in range(10):
        fail_res = client.post(
            "/api/v1/public/lookup",
            json={"lookup_code": req_code, "lookup_token": "WrongTokenAttemptXYZ"},
            headers={"X-Forwarded-For": flood_ip},
        )
        assert fail_res.status_code == 404

    blocked_res = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": req_code, "lookup_token": token},
        headers={"X-Forwarded-For": flood_ip},
    )
    assert blocked_res.status_code == 429
    assert blocked_res.json()["error"]["code"] == "LOOKUP_RATE_LIMITED"
