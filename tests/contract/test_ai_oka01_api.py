from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _login(client: TestClient, username: str):
    resp = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303)


def test_ai_oka01_api_contract_and_rbac(
    client: TestClient, db_session: Session, seed_test_users
):
    # Unauthenticated -> 401
    assert (
        client.post("/api/v1/ai/oka-01/ask", json={"question": "Điều kiện hủy đơn?"}).status_code
        == 401
    )

    # MGR asks about FIN policy (restricted to FIN, MGR, ADM)
    _login(client, "mgr_test")
    mgr_ask = client.post(
        "/api/v1/ai/oka-01/ask",
        json={"question": "Chính sách đảo khoản thu reversal và TPL-FIN-REV-001?"},
    )
    assert mgr_ask.status_code == 200
    mgr_data = mgr_ask.json()["data"]
    assert mgr_data["insufficient_evidence"] is False
    fin_chunk_id = next(
        c["chunk_id"] for c in mgr_data["citations"] if c["doc_code"] == "POL-FIN-001"
    )
    assert client.get(f"/api/v1/ai/oka-01/chunks/{fin_chunk_id}").status_code == 200

    # DSP asks -> succeeds for DSP-allowed docs, but gets 403 trying to open FIN chunk
    _login(client, "dsp_test")
    dsp_ask = client.post(
        "/api/v1/ai/oka-01/ask",
        json={"question": "Quy trình ghi nhận sự cố vận tải dùng mẫu TPL-TRN-001?"},
    )
    assert dsp_ask.status_code == 200
    assert len(dsp_ask.json()["data"]["citations"]) >= 1
    assert client.get(f"/api/v1/ai/oka-01/chunks/{fin_chunk_id}").status_code == 403

    # SAL cannot ingest documents or read metrics -> 403
    _login(client, "sal_test")
    assert (
        client.post(
            "/api/v1/ai/oka-01/documents",
            json={
                "doc_code": "POL-TEST-001",
                "title": "Test",
                "doc_type": "POLICY",
                "content_markdown": "# 1. Test\nNoi dung test dai hon 10 ky tu.",
            },
        ).status_code
        == 403
    )
    assert client.get("/api/v1/ai/oka-01/metrics").status_code == 403

    # Feedback on turn
    sal_ask = client.post(
        "/api/v1/ai/oka-01/ask",
        json={"question": "Điều kiện hủy đơn trước thực hiện?"},
    )
    assert sal_ask.status_code == 200
    turn_id = sal_ask.json()["data"]["turn_id"]
    fb_resp = client.post(
        f"/api/v1/ai/oka-01/turns/{turn_id}/feedback",
        json={"feedback_status": "CORRECT", "feedback_note": "Rõ ràng"},
    )
    assert fb_resp.status_code == 200
    assert fb_resp.json()["data"]["feedback_status"] == "CORRECT"

    # MGR reads metrics -> 200
    _login(client, "mgr_test")
    m_resp = client.get("/api/v1/ai/oka-01/metrics")
    assert m_resp.status_code == 200
    m_data = m_resp.json()["data"]
    assert m_data["total_turns"] >= 3
    assert m_data["correct_count"] >= 1
    assert m_data["active_document_count"] >= 9
