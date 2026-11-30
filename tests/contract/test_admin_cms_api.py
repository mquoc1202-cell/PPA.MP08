from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.seed import seed_public_contents
from src.models.public_content import PublicContent, PublicPageType, PublishStatus


def _login(client: TestClient, username: str) -> None:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": "password123"})
    assert res.status_code == 200


def test_admin_cms_api_rbac_and_adm_role_isolation(client: TestClient, db_session: Session, seed_test_users):
    """US3 / NFR-01: Unauthenticated -> 401; DSP/SAL/MGR -> 403; ADM -> 200 CMS & 403 on ops/sales APIs."""
    seed_public_contents(db_session)
    sample = db_session.query(PublicContent).first()

    # 1. Unauthenticated access blocked with 401
    assert client.get("/api/v1/admin/public-contents").status_code == 401
    assert client.post("/api/v1/admin/public-contents", json={}).status_code == 401
    assert client.get(f"/api/v1/admin/public-contents/{sample.id}/preview").status_code == 401

    # 2. DSP, SAL, MGR blocked with 403 across all CMS routes
    for role_user in ("dsp_test", "sal_test", "mgr_test"):
        _login(client, role_user)
        assert client.get("/api/v1/admin/public-contents").status_code == 403
        assert client.get(f"/api/v1/admin/public-contents/{sample.id}").status_code == 403
        assert client.get(f"/api/v1/admin/public-contents/{sample.id}/preview").status_code == 403
        assert (
            client.post(
                "/api/v1/admin/public-contents",
                json={
                    "slug": "unauth-test-page",
                    "page_type": "CUSTOM",
                    "title": "Blocked",
                    "body_html": "<p>Test</p>",
                    "status": "DRAFT",
                },
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/v1/admin/public-contents/{sample.id}/status",
                json={"status": "HIDDEN"},
            ).status_code
            == 403
        )

    # 3. ADM can operate CMS with no-store headers, and CANNOT access DSP/SAL operational endpoints
    _login(client, "adm_test")
    list_res = client.get("/api/v1/admin/public-contents?status=PUBLISHED")
    assert list_res.status_code == 200
    assert "no-store" in list_res.headers.get("cache-control", "").lower()
    assert list_res.json()["meta"]["total_items"] >= 1

    # ADM blocked from DSP truck mutation & SAL token API
    assert (
        client.post(
            "/api/v1/trucks",
            json={"plate_number": "29A-999.99", "truck_type": "5T", "capacity_kg": 5000},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/sales/requests/REQ-UNKNOWN/token").status_code == 403


def test_admin_cms_api_crud_xss_guardrails_and_audit(client: TestClient, db_session: Session, seed_test_users):
    """US1, US2, US3, US4: CRUD, XSS sanitization, last-service guardrail (400), preview, BR-17 audit."""
    seed_public_contents(db_session)
    _login(client, "adm_test")

    # Create DRAFT with script payload (NFR-12)
    create_res = client.post(
        "/api/v1/admin/public-contents",
        json={
            "slug": "huong-dan-moi-2026",
            "page_type": "FAQ",
            "title": "Hướng dẫn câu hỏi thường gặp",
            "summary": "Cập nhật theo FAQ-PUB-001",
            "body_html": "<p>Nội dung chuẩn</p><script>alert(1)</script>",
            "status": "DRAFT",
            "sort_order": 30,
        },
    )
    assert create_res.status_code == 201
    created_data = create_res.json()["data"]
    assert "<script>" not in created_data["body_html"]
    assert len(created_data["audit_logs"]) == 1

    content_id = created_data["id"]

    # Preview DRAFT item as ADM returns 200
    prev_res = client.get(f"/api/v1/admin/public-contents/{content_id}/preview")
    assert prev_res.status_code == 200
    assert prev_res.json()["data"]["is_published"] is False

    # Publish via PATCH status
    pub_res = client.patch(
        f"/api/v1/admin/public-contents/{content_id}/status",
        json={"status": "PUBLISHED", "reason": "Công bố FAQ mới"},
    )
    assert pub_res.status_code == 200
    assert [a["action"] for a in pub_res.json()["data"]["audit_logs"]] == ["PUBLISHED", "CREATED"]

    # Verify last-service protection returns 400
    services = db_session.query(PublicContent).filter(
        PublicContent.page_type == PublicPageType.SERVICE.value,
        PublicContent.status == PublishStatus.PUBLISHED.value,
    ).all()
    assert client.patch(f"/api/v1/admin/public-contents/{services[0].id}/status", json={"status": "HIDDEN"}).status_code == 200
    assert client.patch(f"/api/v1/admin/public-contents/{services[1].id}/status", json={"status": "HIDDEN"}).status_code == 200
    last_res = client.patch(f"/api/v1/admin/public-contents/{services[2].id}/status", json={"status": "HIDDEN"})
    assert last_res.status_code == 400
