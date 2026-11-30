import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.seed import seed_public_contents
from src.models.driver import Driver, DriverStatus
from src.models.public_content import PublicContent, PublicPageType, PublishStatus
from src.models.truck import Truck, TruckStatus


@pytest.fixture
def seeded_public(db_session: Session):
    """Seed public website contents plus internal Truck/Driver records to test BR-18 isolation."""
    seed_public_contents(db_session)
    internal_truck = Truck(
        plate_number="29C-777.66",
        normalized_plate="29C77766",
        truck_type="Xe Nội Bộ Bí Mật",
        capacity_kg=9999,
        description="Ghi chú nội bộ không được lộ ra ngoài",
        status=TruckStatus.ACTIVE.value,
    )
    internal_driver = Driver(
        driver_code="TX_SECRET",
        full_name="Tài Xế Riêng Tư",
        phone_number="0999888777",
        status=DriverStatus.ACTIVE.value,
    )
    db_session.add_all([internal_truck, internal_driver])
    db_session.flush()
    return db_session


def test_public_pages_accessible_without_login(client: TestClient, seeded_public):
    """US1 / FR-001: Guest (GST) can view all published PUB-01 sections without authentication."""
    routes = [
        "/",
        "/about",
        "/services",
        "/services/van-tai-noi-dia",
        "/services/thue-xe-tu-lai",
        "/services/kho-luu-ngan-han",
        "/fleet",
        "/warehouse",
        "/process",
        "/faq",
        "/contact",
    ]
    for path in routes:
        res = client.get(path, follow_redirects=False)
        assert res.status_code == 200, f"Expected 200 for {path}, got {res.status_code}"

    home_html = client.get("/").text
    assert "Vận Tải Hàng Hóa Nội Địa" in home_html
    assert "Cho Thuê Xe Tải Không Kèm Tài Xế" in home_html
    assert "Kho Lưu Ngắn Hạn" in home_html
    assert "Đăng Nhập" in home_html

    services_html = client.get("/services").text
    assert "Giá tham khảo" in services_html


def test_service_request_preselection_and_contact_links(client: TestClient, seeded_public):
    """US2 / FR-006 / FR-007: Service detail links to /requests/new?service=... and direct tel/mailto."""
    detail = client.get("/services/van-tai-noi-dia")
    assert detail.status_code == 200
    assert "/requests/new?service=FREIGHT" in detail.text
    assert "tel:19001088" in detail.text
    assert "mailto:contact@freight-logistics.vn" in detail.text

    for code in ("FREIGHT", "RENTAL", "WAREHOUSE"):
        req_page = client.get(f"/requests/new?service={code}")
        assert req_page.status_code == 200
        assert code in req_page.text


def test_draft_and_hidden_pages_return_404(client: TestClient, seeded_public):
    """US3 / FR-003: Direct access to DRAFT or HIDDEN content must return 404 without leaking text."""
    for hidden_path in (
        "/pages/khuyen-mai-nhap",
        "/pages/dich-vu-cu-an",
        "/services/khuyen-mai-nhap",
        "/services/non-existent-slug",
    ):
        res = client.get(hidden_path, follow_redirects=False)
        assert res.status_code == 404
        assert "Nội dung nháp chưa được duyệt" not in res.text
        assert "Trang này đã chuyển sang trạng thái HIDDEN" not in res.text


def test_xss_payload_sanitized_in_rendered_page(client: TestClient, seeded_public: Session):
    """US3 / NFR-12: Script tags in CMS body_html must be stripped before rendering."""
    malicious = PublicContent(
        slug="xss-check-page",
        page_type=PublicPageType.CUSTOM.value,
        title="Trang kiểm thử an toàn",
        summary="Kiểm tra làm sạch HTML",
        body_html='<p>Nội dung an toàn</p><script>window.__xss=1;</script><a href="javascript:alert(1)">Link</a>',
        status=PublishStatus.PUBLISHED.value,
        sort_order=99,
        updated_by="admin_secret",
    )
    seeded_public.add(malicious)
    seeded_public.flush()

    res = client.get("/pages/xss-check-page")
    assert res.status_code == 200
    assert "Nội dung an toàn" in res.text
    assert "window.__xss" not in res.text
    assert "javascript:alert" not in res.text
    assert "admin_secret" not in res.text


def test_no_internal_operational_data_leaked(client: TestClient, seeded_public):
    """US3 / BR-18 & ORG-COM-001: Public pages never leak internal Truck/Driver/notes/ERP menus."""
    for path in ("/", "/fleet", "/warehouse", "/services"):
        html = client.get(path).text
        assert "29C-777.66" not in html
        assert "Ghi chú nội bộ không được lộ ra ngoài" not in html
        assert "Tài Xế Riêng Tư" not in html
        assert "0999888777" not in html
        assert "/admin/trucks" not in html
        assert "/admin/drivers" not in html
