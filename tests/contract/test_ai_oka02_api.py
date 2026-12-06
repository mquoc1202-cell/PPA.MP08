from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _login(client: TestClient, username: str):
    resp = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303)


def test_ai_oka02_api_contract_and_rbac(
    client: TestClient, db_session: Session, seed_test_users
):
    assert (
        client.post(
            "/api/v1/ai/oka-02/recommend",
            json={"situation": "Hủy đơn trước thực hiện"},
        ).status_code
        == 401
    )

    _login(client, "mgr_test")
    rec_resp = client.post(
        "/api/v1/ai/oka-02/recommend",
        json={"situation": "Đảo khoản thu thanh toán sai số tiền FIN-03"},
    )
    assert rec_resp.status_code == 200
    recs = rec_resp.json()["data"]["recommendations"]
    assert len(recs) >= 1
    fin_doc_id = next(r["doc_id"] for r in recs if r["template_code"] == "TPL-FIN-REV-001")
    assert client.get(f"/api/v1/ai/oka-02/templates/{fin_doc_id}").status_code == 200

    # DSP cannot open FIN template -> 403
    _login(client, "dsp_test")
    assert client.get(f"/api/v1/ai/oka-02/templates/{fin_doc_id}").status_code == 403

    dsp_rec = client.post(
        "/api/v1/ai/oka-02/recommend",
        json={"situation": "Xe hỏng giữa đường lập biên bản sự cố vận tải"},
    )
    assert dsp_rec.status_code == 200
    assert dsp_rec.json()["data"]["recommendations"][0]["template_code"] == "TPL-TRN-001"
