from datetime import datetime, timedelta, timezone
import logging
import re
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.seed import seed_public_contents, seed_public_uat_lookup_samples
from src.models.lookup_attempt import LookupAttemptLog
from src.models.service_request import ServiceRequest, ServiceRequestStatus
from src.models.trip import Trip, TripStatus
from src.models.trip_event import TripEvent, TripEventType
from src.models.trip_issue import IssueStatus, TripIssue

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _extract_submission_key(html: str) -> str:
    match = re.search(r'name="submission_key"\s+value="([^"]+)"', html)
    assert match is not None
    return match.group(1)


def _extract_plaintext_token(html: str) -> str:
    match = re.search(r'id="lookupTokenValue"[^>]*>([^<]+)<', html)
    assert match is not None
    return match.group(1).strip()


def test_ssr_public_lookup_full_journey_br18_nfr03_and_nfr08(client: TestClient, db_session: Session, caplog):
    """US1, US2, US4: Submit request -> receipt CTA -> /lookup POST (no URL token, no-store, BR-18, NFR-08)."""
    caplog.set_level(logging.DEBUG)
    seed_public_contents(db_session)

    # Check navigation link on Home page
    home_res = client.get("/")
    assert home_res.status_code == 200
    assert 'href="/lookup"' in home_res.text
    assert "Tra Cứu Tiến Độ" in home_res.text

    # Submit request via SSR PUB-02 -> get receipt token
    form_res = client.get("/requests/new?service=FREIGHT")
    sub_key = _extract_submission_key(form_res.text)
    client.post(
        "/requests/new",
        data={
            "service_type": "FREIGHT",
            "submission_key": sub_key,
            "customer_name": "Công ty Vận Tải SSR Bí Mật",
            "contact_name": "Chị Lan Riêng Tư",
            "phone": "0912345678",
            "email": "ssr-private@example.vn",
            "notes": "SSR_SECRET_CUSTOMER_NOTE",
            "pickup_location": "Quận 7, TP.HCM",
            "dropoff_location": "Long An",
            "freight_cargo_description": "Hàng tiêu dùng",
            "freight_estimated_weight_kg": "1000",
            "expected_pickup_time": _future_iso(24),
            "consent_accepted": "true",
        },
        headers={"X-Forwarded-For": "198.51.100.12"},
        follow_redirects=False,
    )
    conf_res = client.get("/requests/confirmation", follow_redirects=False)
    assert conf_res.status_code == 200
    assert 'href="/lookup"' in conf_res.text
    plaintext_token = _extract_plaintext_token(conf_res.text)

    req_row = db_session.query(ServiceRequest).one()

    # Link 1-1 Order and Trip with internal fields that must stay hidden under BR-18
    now = datetime.now(timezone.utc)
    trip = Trip(
        reference_code="TRIP-SSR-001",
        sender_name="Sender SSR Private",
        sender_phone="0987000111",
        pickup_address="Depot X",
        delivery_address="Depot Y",
        cargo_weight_kg=1000,
        cargo_type="Hàng tiêu dùng",
        status=TripStatus.PICKED_UP.value,
        notes="SSR_TRIP_COST_SECRET",
    )
    db_session.add(trip)
    db_session.flush()
    db_session.add(
        TripEvent(
            trip_id=trip.id,
            event_type=TripEventType.PICKUP_CONFIRMED.value,
            from_status=TripStatus.ASSIGNED.value,
            to_status=TripStatus.PICKED_UP.value,
            actual_time=now - timedelta(hours=1),
            recorded_at=now - timedelta(hours=1),
            notes="SSR_INTERNAL_EVENT_NOTE",
        )
    )
    req_row.order_code = "ORD-SSR-2026-01"
    req_row.linked_trip_id = trip.id
    req_row.status = ServiceRequestStatus.CONFIRMED.value
    db_session.commit()

    # Visit /lookup cleanly
    lookup_get = client.get("/lookup")
    assert lookup_get.status_code == 200
    assert "no-store" in lookup_get.headers.get("cache-control", "").lower()
    assert "FAQ-PUB-001" in lookup_get.text

    # Submit lookup using ORD-SSR-2026-01 + token in POST body
    lookup_post = client.post(
        "/lookup",
        data={"lookup_code": "ORD-SSR-2026-01", "lookup_token": plaintext_token},
        headers={"X-Forwarded-For": "198.51.100.13"},
        follow_redirects=False,
    )
    assert lookup_post.status_code == 200
    assert "no-store" in lookup_post.headers.get("cache-control", "").lower()
    assert plaintext_token not in str(lookup_post.url)
    assert req_row.request_code in lookup_post.text
    assert "ORD-SSR-2026-01" in lookup_post.text
    assert "Đã nhận hàng" in lookup_post.text
    assert "Asia/Ho_Chi_Minh" in lookup_post.text

    # BR-18: internal/PII data must not appear in HTML source
    for secret_str in [
        "Công ty Vận Tải SSR Bí Mật",
        "Chị Lan Riêng Tư",
        "ssr-private@example.vn",
        "SSR_SECRET_CUSTOMER_NOTE",
        "SSR_TRIP_COST_SECRET",
        "SSR_INTERNAL_EVENT_NOTE",
        "198.51.100.12",
    ]:
        assert secret_str not in lookup_post.text

    # NFR-08: token never logged
    logs_text = "\n".join(rec.getMessage() for rec in caplog.records)
    assert plaintext_token not in logs_text


def test_ssr_rate_limit_blocks_lookup_only_and_xss_exempt_from_counter(client: TestClient, db_session: Session):
    """US2 & US3: Empty/XSS submit returns 400 safely; 10 fail blocks /lookup (429) without blocking public pages."""
    seed_public_contents(db_session)
    flood_ip = "198.51.100.77"

    # Empty & XSS inputs return 400 and do not consume failure counter
    empty_res = client.post(
        "/lookup",
        data={"lookup_code": "", "lookup_token": ""},
        headers={"X-Forwarded-For": flood_ip},
    )
    assert empty_res.status_code == 400
    xss_res = client.post(
        "/lookup",
        data={"lookup_code": "<script>alert(9)</script>", "lookup_token": "some-token-1234"},
        headers={"X-Forwarded-For": flood_ip},
    )
    assert xss_res.status_code == 400
    assert "<script>alert(9)</script>" not in xss_res.text
    assert db_session.query(LookupAttemptLog).count() == 0

    # 10 failed lookups -> 11th blocked with 429
    for _ in range(10):
        r = client.post(
            "/lookup",
            data={"lookup_code": "REQ-MISSING-01", "lookup_token": "InvalidToken12345"},
            headers={"X-Forwarded-For": flood_ip},
        )
        assert r.status_code == 404

    blocked = client.post(
        "/lookup",
        data={"lookup_code": "REQ-MISSING-01", "lookup_token": "InvalidToken12345"},
        headers={"X-Forwarded-For": flood_ip},
    )
    assert blocked.status_code == 429

    # All public informational pages remain 200 OK for that IP
    for path in ["/", "/about", "/services", "/faq", "/contact"]:
        page = client.get(path, headers={"X-Forwarded-For": flood_ip})
        assert page.status_code == 200, f"Public info page {path} should not be blocked when /lookup is rate limited"


def test_uat_representative_seed_profiles(client: TestClient, db_session: Session):
    """US4 & FR-012: UAT seed provides active (request & order), no-order, revoked, and expired lookup profiles."""
    seed_public_contents(db_session)
    seed_public_uat_lookup_samples(db_session)

    # 1. Active with linked order & Trip milestones via ORD-UAT-2026-001
    ok_ord = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": "ORD-UAT-2026-001", "lookup_token": "UAT-Active-Lookup-Token-2026-001"},
        headers={"X-Forwarded-For": "203.0.113.210"},
    )
    assert ok_ord.status_code == 200
    assert ok_ord.json()["data"]["request_code"] == "REQ-UAT-ACTIVE-001"
    assert ok_ord.json()["data"]["public_status"] == "DELAYED_OR_ISSUE"

    # 2. Active without order yet
    ok_new = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": "REQ-UAT-NEW-002", "lookup_token": "UAT-New-Lookup-Token-2026-002"},
        headers={"X-Forwarded-For": "203.0.113.211"},
    )
    assert ok_new.status_code == 200
    assert ok_new.json()["data"]["has_order"] is False

    # 3. Revoked & 4. Expired -> uniform 404
    revoked_res = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": "REQ-UAT-REVOKED-003", "lookup_token": "UAT-Revoked-Lookup-Token-2026-003"},
        headers={"X-Forwarded-For": "203.0.113.212"},
    )
    expired_res = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": "REQ-UAT-EXPIRED-004", "lookup_token": "UAT-Expired-Lookup-Token-2026-004"},
        headers={"X-Forwarded-For": "203.0.113.213"},
    )
    assert revoked_res.status_code == 404
    assert expired_res.status_code == 404
    assert revoked_res.json() == expired_res.json()
