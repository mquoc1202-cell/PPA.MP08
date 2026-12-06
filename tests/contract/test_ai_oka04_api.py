from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.models.trip import Trip


def _login(client: TestClient, username: str):
    resp = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303)


def test_ai_oka04_api_contract_and_rbac(
    client: TestClient, db_session: Session, seed_test_users
):
    t = Trip(
        reference_code="TRP-API-OKA04",
        sender_name="Cty API",
        sender_phone="0907222333",
        pickup_address="Kho A",
        delivery_address="Kho B",
        cargo_weight_kg=500,
        cargo_type="Hàng khô",
        status="UNASSIGNED",
    )
    db_session.add(t)
    db_session.commit()

    # Unauthenticated -> 401
    assert (
        client.post(
            "/api/v1/ai/oka-04/next-step",
            json={"entity_type": "TRIP", "entity_code": "TRP-API-OKA04"},
        ).status_code
        == 401
    )

    # DSP gets actionable link
    _login(client, "dsp_test")
    r_dsp = client.post(
        "/api/v1/ai/oka-04/next-step",
        json={"entity_type": "TRIP", "entity_code": "TRP-API-OKA04", "expected_status": "UNASSIGNED"},
    )
    assert r_dsp.status_code == 200
    d_dsp = r_dsp.json()["data"]
    assert d_dsp["stale_context"] is False
    assert d_dsp["checklist"][0]["can_execute"] is True
    assert d_dsp["checklist"][0]["action_url"] is not None

    # SAL sees read-only checklist without action_url
    _login(client, "sal_test")
    r_sal = client.post(
        "/api/v1/ai/oka-04/next-step",
        json={"entity_type": "TRIP", "entity_code": "TRP-API-OKA04", "expected_status": "UNASSIGNED"},
    )
    assert r_sal.status_code == 200
    d_sal = r_sal.json()["data"]
    assert d_sal["checklist"][0]["can_execute"] is False
    assert d_sal["checklist"][0]["action_url"] is None

    # Stale context detection
    r_stale = client.post(
        "/api/v1/ai/oka-04/next-step",
        json={"entity_type": "TRIP", "entity_code": "TRP-API-OKA04", "expected_status": "IN_TRANSIT"},
    )
    assert r_stale.status_code == 200
    assert r_stale.json()["data"]["stale_context"] is True
