from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def test_dashboard_ssr_role_scoped_views(client: TestClient, db_session: Session, seed_test_users):
    # MGR sees full ADM-05 sections
    client.post("/login", data={"username": "mgr_test", "password": "password123"}, follow_redirects=False)
    mgr_page = client.get("/dashboard?from_date=2026-11-01&to_date=2026-11-30")
    assert mgr_page.status_code == 200
    assert "CÔNG NỢ PHẢI THU" in mgr_page.text
    assert "Tổng giá trị đơn đã hoàn tất" in mgr_page.text
    assert "KHO TRUNG CHUYỂN" in mgr_page.text

    # DSP does NOT see Công nợ phải thu
    client.post("/login", data={"username": "dsp_test", "password": "password123"}, follow_redirects=False)
    dsp_page = client.get("/dashboard")
    assert dsp_page.status_code == 200
    assert "CHUYẾN VẬN TẢI" in dsp_page.text
    assert "CÔNG NỢ PHẢI THU" not in dsp_page.text

    # FIN sees Công nợ phải thu, not Kho trung chuyển
    client.post("/login", data={"username": "fin_test", "password": "password123"}, follow_redirects=False)
    fin_page = client.get("/dashboard")
    assert fin_page.status_code == 200
    assert "CÔNG NỢ PHẢI THU" in fin_page.text
    assert "KHO TRUNG CHUYỂN" not in fin_page.text

    # WHS sees Kho trung chuyển, not Công nợ phải thu
    client.post("/login", data={"username": "whs_test", "password": "password123"}, follow_redirects=False)
    whs_page = client.get("/dashboard")
    assert whs_page.status_code == 200
    assert "KHO TRUNG CHUYỂN" in whs_page.text
    assert "CÔNG NỢ PHẢI THU" not in whs_page.text
