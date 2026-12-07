from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def test_oka02_ssr_workflow_recommend_and_view_detail(
    client: TestClient, db_session: Session, seed_test_users
):
    client.post(
        "/login",
        data={"username": "sal_test", "password": "password123"},
        follow_redirects=False,
    )

    page = client.get("/knowledge/templates")
    assert page.status_code == 200
    assert "OKA-02" in page.text

    search_resp = client.post(
        "/knowledge/templates",
        data={"situation": "Khách hàng đề nghị hủy đơn dịch vụ trước khi giao hàng"},
    )
    assert search_resp.status_code == 200
    assert "TPL-ORD-CAN-001" in search_resp.text
    assert "ACTIVE" in search_resp.text
