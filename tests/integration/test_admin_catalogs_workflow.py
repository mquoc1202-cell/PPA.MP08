from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def test_admin_catalogs_ssr_workflow_and_rbac(client: TestClient, db_session: Session, seed_test_users):
    # Non-ADM blocked with 403
    client.post("/login", data={"username": "dsp_test", "password": "password123"}, follow_redirects=False)
    assert client.get("/admin/catalogs").status_code == 403

    # ADM accesses /admin/catalogs
    client.post("/login", data={"username": "adm_test", "password": "password123"}, follow_redirects=False)
    page = client.get("/admin/catalogs")
    assert page.status_code == 200
    assert "FREIGHT" in page.text
    assert "RENTAL" in page.text
    assert "WAREHOUSE" in page.text
    assert "/admin/catalogs" in page.text

    # Create VEHICLE_TYPE via SSR form
    create_res = client.post(
        "/admin/catalogs/create",
        data={
            "category": "VEHICLE_TYPE",
            "code": "XE_3_5T",
            "name": "Xe tải 3.5 Tấn",
            "description": "Xe trung tải",
        },
        follow_redirects=False,
    )
    assert create_res.status_code == 303

    after = client.get("/admin/catalogs?category=VEHICLE_TYPE")
    assert after.status_code == 200
    assert "XE_3_5T" in after.text
    assert "Xe tải 3.5 Tấn" in after.text
