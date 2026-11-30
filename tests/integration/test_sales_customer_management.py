from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.seed import seed_demo_customers, seed_public_contents
from src.models.customer import Customer
from src.models.service_request import ServiceRequest
from src.services.customer_service import CustomerService
from src.services.service_request_service import ServiceRequestService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _login_ssr(client: TestClient, username: str) -> None:
    res = client.post("/login", data={"username": username, "password": "password123"}, follow_redirects=False)
    assert res.status_code == 303


def test_ssr_customer_workflow_duplicate_warning_rbac_and_br18_isolation(
    client: TestClient, db_session: Session, seed_test_users
):
    """US1–US4: SSR flow, duplicate warning + separate override + input preservation, MGR read-only, PUB-04 BR-18 isolation."""
    seed_public_contents(db_session)
    seed_demo_customers(db_session)

    # Unauthenticated -> 303 /login
    assert client.get("/sales/customers", follow_redirects=False).status_code == 303

    # DSP & ADM blocked with 403
    for forbidden in ("dsp_test", "adm_test"):
        client.cookies.clear()
        _login_ssr(client, forbidden)
        assert client.get("/sales/customers", follow_redirects=False).status_code == 403

    # SAL logs in, sees Customers nav & seeded CUS-DEMO-001
    client.cookies.clear()
    _login_ssr(client, "sal_test")
    list_res = client.get("/sales/customers", follow_redirects=False)
    assert list_res.status_code == 200
    assert "no-store" in list_res.headers.get("cache-control", "").lower()
    assert "CUS-DEMO-001" in list_res.text
    assert "Thêm Khách Hàng Mới" in list_res.text

    # Invalid create (<script> XSS or missing phone) -> 400 preserving entered name
    bad_res = client.post(
        "/sales/customers/create",
        data={
            "customer_type": "BUSINESS",
            "name": "Công ty Bảo Toàn Nhập Liệu",
            "contact_name": "Anh Tâm",
            "phone": "123",
            "email": "tam@baotoan.vn",
        },
        follow_redirects=False,
    )
    assert bad_res.status_code == 400
    assert "Công ty Bảo Toàn Nhập Liệu" in bad_res.text

    # Matching seeded phone +84 912-345-678 -> 409 warning showing CUS-DEMO-001 without creating duplicate
    dup_res = client.post(
        "/sales/customers/create",
        data={
            "customer_type": "BUSINESS",
            "name": "Công ty Trùng SĐT Demo",
            "contact_name": "Chị Linh",
            "phone": "+84 912 345 678",
        },
        follow_redirects=False,
    )
    assert dup_res.status_code == 409
    assert "CUS-DEMO-001" in dup_res.text
    assert "Cảnh Báo Trùng Số Điện Thoại / Email" in dup_res.text
    assert "Công ty Trùng SĐT Demo" in dup_res.text

    # Submit again confirming separate creation with reason -> 303 redirect to detail
    ok_res = client.post(
        "/sales/customers/create",
        data={
            "customer_type": "BUSINESS",
            "name": "Công ty Con Độc Lập",
            "contact_name": "Chị Linh",
            "phone": "+84 912 345 678",
            "email": "linh@con-doclap.vn",
            "address": "Khu CNC, TP.Thủ Đức",
            "notes": "INTERNAL_CUSTOMER_PRIVATE_NOTE_BR18",
            "confirm_separate_creation": "true",
            "separate_creation_reason": "Đơn vị thành viên hạch toán riêng",
        },
        follow_redirects=False,
    )
    assert ok_res.status_code == 303
    detail_url = ok_res.headers["location"].split("?")[0]
    new_cust_id = int(detail_url.rsplit("/", 1)[-1])

    # Attach a WEBSITE ServiceRequest + OrderCustomerSnapshot and check detail page + PUB-04 BR-18 isolation
    receipt = ServiceRequestService(db_session).submit_public_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Tên Gửi Website",
            "contact_name": "Liên hệ Web",
            "phone": "0912345678",
            "consent_accepted": True,
            "submission_key": "sal01_int_pub04_check",
            "pickup_location": "HCM",
            "dropoff_location": "Cần Thơ",
            "cargo_description": "Hàng mẫu",
            "estimated_weight_kg": 700,
            "expected_pickup_time": _future_iso(24),
        },
        client_ip="10.0.8.8",
    )
    req_row = db_session.query(ServiceRequest).filter(ServiceRequest.request_code == receipt.request_code).one()
    req_row.customer_id = new_cust_id
    req_row.order_code = "ORD-INT-2026-88"
    db_session.commit()
    CustomerService(db_session).create_order_snapshot_for_active_customer(
        customer_id=new_cust_id,
        order_code="ORD-INT-2026-88",
        service_type="FREIGHT",
        service_request_id=req_row.id,
    )

    detail_res = client.get(f"/sales/customers/{new_cust_id}")
    assert detail_res.status_code == 200
    assert receipt.request_code in detail_res.text
    assert "ORD-INT-2026-88" in detail_res.text
    assert "CREATED_SEPARATE_OVERRIDE" in detail_res.text
    assert "Đơn vị thành viên hạch toán riêng" in detail_res.text

    # BR-18: Verify PUB-04 lookup does NOT leak internal Customer profile/notes/separate reason
    new_cust = db_session.query(Customer).filter(Customer.id == new_cust_id).one()
    lookup_res = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": "ORD-INT-2026-88", "lookup_token": receipt.lookup_token},
        headers={"X-Forwarded-For": "203.0.113.150"},
    )
    assert lookup_res.status_code == 200
    for forbidden in [
        new_cust.customer_code,
        "Công ty Con Độc Lập",
        "INTERNAL_CUSTOMER_PRIVATE_NOTE_BR18",
        "Đơn vị thành viên hạch toán riêng",
        "Khu CNC, TP.Thủ Đức",
    ]:
        assert forbidden not in lookup_res.text

    # MGR reads list/detail cleanly (read-only UI, no create button) and gets 403 on edit/status POST
    client.cookies.clear()
    _login_ssr(client, "mgr_test")
    mgr_list = client.get("/sales/customers")
    assert mgr_list.status_code == 200
    assert "Thêm Khách Hàng Mới" not in mgr_list.text
    assert client.get(f"/sales/customers/{new_cust_id}").status_code == 200
    assert client.post(f"/sales/customers/{new_cust_id}/status", data={"status": "INACTIVE", "reason": "Blocked"}).status_code == 403
