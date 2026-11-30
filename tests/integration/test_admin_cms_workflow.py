from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.seed import seed_public_contents
from src.models.public_content import PublicContent, PublicPageType, PublishStatus


def _login_ssr(client: TestClient, username: str) -> TestClient:
    res = client.post("/login", data={"username": username, "password": "password123"}, follow_redirects=False)
    assert res.status_code == 303
    return res


def test_admin_cms_ssr_rbac_and_redirect_routing(client: TestClient, db_session: Session, seed_test_users):
    """US3 / NFR-01: Guest -> 303 /login; DSP/SAL/MGR -> 403; ADM login routes to /admin/public-contents."""
    seed_public_contents(db_session)

    unauth = client.get("/admin/public-contents", follow_redirects=False)
    assert unauth.status_code == 303
    assert unauth.headers["location"].startswith("/login")

    for forbidden in ("dsp_test", "sal_test", "mgr_test"):
        client.cookies.clear()
        _login_ssr(client, forbidden)
        assert client.get("/admin/public-contents", follow_redirects=False).status_code == 403

    client.cookies.clear()
    login_res = _login_ssr(client, "adm_test")
    assert login_res.headers["location"] == "/admin/public-contents"

    cms_page = client.get("/admin/public-contents", follow_redirects=False)
    assert cms_page.status_code == 200
    assert "no-store" in cms_page.headers.get("cache-control", "").lower()
    assert "Quản Lý Website (CMS)" in cms_page.text

    # ADM blocked on DSP & SAL SSR screens
    assert client.get("/trips", follow_redirects=False).status_code == 403
    assert client.get("/admin/trucks/create", follow_redirects=False).status_code == 403
    assert client.get("/sales/requests/token", follow_redirects=False).status_code == 403


def test_admin_cms_e2e_create_preview_publish_audit_and_br18_isolation(
    client: TestClient, db_session: Session, seed_test_users
):
    """US1, US2, US3, US4: Full ADM workflow, preview DRAFT vs guest 404, publish 200 (zero BR-18 audit leak), guardrails."""
    seed_public_contents(db_session)
    _login_ssr(client, "adm_test")

    # 1. Create DRAFT page with XSS attempt via SSR
    create_res = client.post(
        "/admin/public-contents/create",
        data={
            "slug": "dich-vu-uu-tien-draft",
            "page_type": "CUSTOM",
            "title": "Dịch Vụ Ưu Tiên Tuyến Mới",
            "summary": "Tóm tắt thử nghiệm",
            "body_html": "<p>Thông tin tuyến mới</p><script>alert('xss')</script>",
            "reference_price_note": "Từ 2.500.000 VND (tham khảo)",
            "status": "DRAFT",
            "sort_order": "50",
        },
        follow_redirects=False,
    )
    assert create_res.status_code == 303
    detail_url = create_res.headers["location"].split("?")[0]
    content_id = int(detail_url.rsplit("/", 1)[-1])

    # ADM can preview DRAFT page without script execution
    prev_res = client.get(f"/admin/public-contents/{content_id}/preview", follow_redirects=False)
    assert prev_res.status_code == 200
    assert "CHẾ ĐỘ XEM TRƯỚC NỘI BỘ (ADM)" in prev_res.text
    assert "<script>alert('xss')</script>" not in prev_res.text
    assert "Thông tin tuyến mới" in prev_res.text

    # Separate guest check: direct URL for DRAFT returns 404
    client.cookies.clear()
    assert client.get("/pages/dich-vu-uu-tien-draft", follow_redirects=False).status_code == 404

    # 2. ADM publishes page -> Guest sees 200 without leaking BR-17 audit actor_username ('adm_test')
    _login_ssr(client, "adm_test")
    pub_res = client.post(
        f"/admin/public-contents/{content_id}/status",
        data={"status": "PUBLISHED", "reason": "Phê duyệt công bố"},
        follow_redirects=False,
    )
    assert pub_res.status_code == 303
    detail_view = client.get(f"/admin/public-contents/{content_id}")
    assert detail_view.status_code == 200
    assert "adm_test" in detail_view.text
    assert "Phê duyệt công bố" in detail_view.text

    # Guest views published page; BR-18 guarantees zero internal audit usernames appear publicly
    client.cookies.clear()
    guest_pub = client.get("/pages/dich-vu-uu-tien-draft")
    assert guest_pub.status_code == 200
    assert "Thông tin tuyến mới" in guest_pub.text
    assert "adm_test" not in guest_pub.text
    assert "Phê duyệt công bố" not in guest_pub.text

    # 3. Last contact channel guardrail via SSR edit form preserves user inputs on 400
    _login_ssr(client, "adm_test")
    contact = db_session.query(PublicContent).filter(
        PublicContent.page_type == PublicPageType.CONTACT.value,
        PublicContent.status == PublishStatus.PUBLISHED.value,
    ).one()
    bad_contact_res = client.post(
        f"/admin/public-contents/{contact.id}/edit",
        data={
            "slug": contact.slug,
            "page_type": "CONTACT",
            "title": "Liên hệ mới giữ lại trên form",
            "summary": contact.summary or "",
            "body_html": contact.body_html,
            "status": "PUBLISHED",
            "sort_order": str(contact.sort_order),
            "contact_hotline": "",
            "contact_email": "",
        },
        follow_redirects=False,
    )
    assert bad_contact_res.status_code == 400
    assert "Liên hệ mới giữ lại trên form" in bad_contact_res.text
    assert "Không thể xóa phương thức liên hệ cuối cùng" in bad_contact_res.text
