from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.models.trip import Trip


def test_oka04_ssr_workflow_context_assistant(
    client: TestClient, db_session: Session, seed_test_users
):
    t = Trip(
        reference_code="TRP-SSR-OKA04",
        sender_name="Cty SSR",
        sender_phone="0906111222",
        pickup_address="Kho Thủ Đức",
        delivery_address="KCN VSIP",
        cargo_weight_kg=1200,
        cargo_type="Hàng công nghiệp",
        status="UNASSIGNED",
    )
    db_session.add(t)
    db_session.commit()

    client.post(
        "/login",
        data={"username": "dsp_test", "password": "password123"},
        follow_redirects=False,
    )

    page = client.get("/knowledge/context")
    assert page.status_code == 200
    assert "OKA-04" in page.text

    post_resp = client.post(
        "/knowledge/context",
        data={
            "entity_type": "TRIP",
            "entity_code": "TRP-SSR-OKA04",
            "expected_status": "UNASSIGNED",
        },
    )
    assert post_resp.status_code == 200
    assert "TRP-SSR-OKA04" in post_resp.text
    assert "UNASSIGNED" in post_resp.text
    assert "Đi tới thao tác" in post_resp.text
