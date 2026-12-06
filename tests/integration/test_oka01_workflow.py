from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.models.knowledge_base import KnowledgeQaTurn


def test_oka01_ssr_workflow_ask_cite_and_feedback(
    client: TestClient, db_session: Session, seed_test_users
):
    client.post(
        "/login",
        data={"username": "sal_test", "password": "password123"},
        follow_redirects=False,
    )

    home = client.get("/knowledge")
    assert home.status_code == 200
    assert "OKA-01" in home.text

    ask_resp = client.post(
        "/knowledge/ask",
        data={"question": "Điều kiện hủy đơn trước thực hiện và biểu mẫu cần dùng?"},
    )
    assert ask_resp.status_code == 200
    assert "POL-ORD-001" in ask_resp.text
    assert "TPL-ORD-CAN-001" in ask_resp.text

    turn = (
        db_session.query(KnowledgeQaTurn)
        .order_by(KnowledgeQaTurn.id.desc())
        .first()
    )
    assert turn is not None

    fb_resp = client.post(
        f"/knowledge/turns/{turn.id}/feedback",
        data={"feedback_status": "CORRECT", "feedback_note": "Chính xác"},
        follow_redirects=True,
    )
    assert fb_resp.status_code == 200
    assert "CORRECT" in fb_resp.text
