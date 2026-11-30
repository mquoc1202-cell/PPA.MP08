from datetime import date, datetime, timedelta
import re
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.seed import seed_demo_customers, seed_public_contents
from src.models.driver import Driver, DriverStatus
from src.models.truck import Truck, TruckStatus
from src.services.customer_service import CustomerService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_request_service import ServiceRequestService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _login_ssr(client: TestClient, username: str) -> None:
    res = client.post("/login", data={"username": username, "password": "password123"}, follow_redirects=False)
    assert res.status_code == 303


def _extract_version(html: str) -> int:
    m = re.search(r'name="version"\s+value="(\d+)"', html)
    assert m is not None
    return int(m.group(1))


def test_ssr_order_tracking_trn_sync_contact_updates_conflict_policy_and_pub04_isolation(
    client: TestClient, db_session: Session, seed_test_users
):
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    pub = ServiceRequestService(db_session)
    intake = ServiceRequestIntakeService(db_session)
    cust, _ = CustomerService(db_session).list_customers(status="ACTIVE", search="CUS-DEMO-001")

    pub_req = pub.submit_public_request(
        {
            "service_type": "FREIGHT",
            "customer_name": cust[0].name,
            "contact_name": "Chị Mai",
            "phone": "0912345678",
            "consent_accepted": True,
            "submission_key": pub.generate_submission_key(),
            "pickup_location": "Bình Dương",
            "dropoff_location": "Cát Lái",
            "cargo_description": "Bao bì công nghiệp",
            "estimated_weight_kg": 1800,
            "expected_pickup_time": _future_iso(24),
        },
        client_ip="127.0.0.1",
    )
    req_detail = intake.get_request_detail(pub_req.request_code)
    req_detail = intake.transition_status(
        pub_req.request_code,
        target_status="CLARIFYING",
        reason=None,
        version=req_detail.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    intake.attach_customer(
        pub_req.request_code,
        customer_id=cust[0].id,
        version=req_detail.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )

    _login_ssr(client, "sal_test")
    valid_until = (date.today() + timedelta(days=5)).isoformat()
    due_date = (date.today() + timedelta(days=7)).isoformat()
    c1 = client.post(
        "/sales/quotes/create",
        data={
            "request_code": pub_req.request_code,
            "valid_until": valid_until,
            "expected_schedule_summary": "03/12/2026",
            "scope_summary": "Bình Dương - Cát Lái",
            "conditions": "Thanh toán 7 ngày",
            "line_desc": ["Cước vận tải"],
            "line_unit": ["Chuyến"],
            "line_qty": ["1"],
            "line_price": ["7800000"],
            "line_notes": [""],
        },
        follow_redirects=False,
    )
    quote_url = c1.headers["location"].split("?")[0]
    quote_code = quote_url.rsplit("/", 1)[-1]
    ver = _extract_version(client.get(quote_url).text)
    client.post(f"{quote_url}/issue", data={"version": str(ver)}, follow_redirects=False)
    confirm_html = client.get(f"/sales/quotes/{quote_code}/confirm-order").text
    q_ver = int(re.search(r'name="quote_version"\s+value="(\d+)"', confirm_html).group(1))
    order_res = client.post(
        f"/sales/quotes/{quote_code}/confirm-order",
        data={
            "payment_due_date": due_date,
            "quote_version": str(q_ver),
            "feedback_content": "Chốt đơn theo dõi SAL-07",
            "shipper_name": "Kho BD",
            "shipper_phone": "0901112223",
            "consignee_name": "Cảng CL",
            "consignee_phone": "0904445556",
        },
        follow_redirects=False,
    )
    order_url = order_res.headers["location"].split("?")[0]
    order_code = order_url.rsplit("/", 1)[-1]

    # Seed ACTIVE truck & driver, dispatch via DSP API so SAL-07 displays live assignment & pickup milestone
    truck = Truck(
        plate_number="61A-555.66",
        normalized_plate="61A55566",
        truck_type="Xe tải 3.5T",
        capacity_kg=3500,
        status=TruckStatus.ACTIVE.value,
    )
    driver = Driver(
        driver_code="DRV-702",
        full_name="Lê Minh Điều Phối",
        phone_number="0909555666",
        status=DriverStatus.ACTIVE.value,
    )
    db_session.add_all([truck, driver])
    db_session.commit()

    order_api = client.get(f"/api/v1/sales/orders/{order_code}").json()["data"]
    trip_code = order_api["operational_record_code"]
    _login_ssr(client, "dsp_test")
    trip_list = client.get(f"/api/v1/trips?search={trip_code}").json()["data"]
    trip_id = trip_list[0]["id"]
    start_dt = (datetime.now() + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S")
    end_dt = (datetime.now() + timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%S")
    assign_res = client.post(
        f"/api/v1/trips/{trip_id}/assign",
        json={
            "truck_id": truck.id,
            "driver_id": driver.id,
            "start_time": start_dt,
            "end_time": end_dt,
        },
    )
    assert assign_res.status_code == 200

    # SAL opens SSR tracking page -> sees truck plate, driver, POL-SAL-002 guidance, BR-13 financials
    _login_ssr(client, "sal_test")
    page_res = client.get(order_url)
    assert page_res.status_code == 200
    assert "61A-555.66" in page_res.text
    assert "Lê Minh Điều Phối" in page_res.text
    assert "7.800.000" in page_res.text
    assert "UNPAID" in page_res.text
    assert "POL-SAL-002" in page_res.text
    assert f"linked_from_request_id={req_detail.id}" in page_res.text

    # US2: SAL submits contact note via SSR
    order_ver = _extract_version(page_res.text)
    post_note = client.post(
        f"{order_url}/contact-notes",
        data={
            "contact_notes": "Ghi chú nội bộ SAL-07 tuyệt mật",
            "contact_channel": "PHONE",
            "entry_type": "CONTACT_NOTE",
            "reason": "Nhắc giờ xe vào cổng",
            "version": str(order_ver),
        },
        follow_redirects=False,
    )
    assert post_note.status_code == 303
    after_page = client.get(order_url)
    assert "Ghi chú nội bộ SAL-07 tuyệt mật" in after_page.text

    # US2: Stale version submits on SSR -> 409 Conflict preserving user entered content
    conflict_ssr = client.post(
        f"{order_url}/contact-notes",
        data={
            "contact_notes": "Nội dung xung đột giữ nguyên trên form",
            "contact_channel": "EMAIL",
            "entry_type": "CONTACT_NOTE",
            "version": str(order_ver),
        },
        follow_redirects=False,
    )
    assert conflict_ssr.status_code == 409
    assert "Nội dung xung đột giữ nguyên trên form" in conflict_ssr.text
    assert "alert-danger" in conflict_ssr.text

    # US3: SSR form rejects extra forbidden field (locked_amount_vnd) with 400
    forbid_ssr = client.post(
        f"{order_url}/contact-notes",
        data={
            "contact_notes": "Thử tiêm trường giá",
            "version": str(order_ver + 1),
            "locked_amount_vnd": "1000",
        },
        follow_redirects=False,
    )
    assert forbid_ssr.status_code == 400

    # US3: MGR read-only UI (form hidden, POST returns 403)
    _login_ssr(client, "mgr_test")
    mgr_page = client.get(order_url)
    assert mgr_page.status_code == 200
    assert f'action="{order_url}/contact-notes"' not in mgr_page.text
    assert (
        client.post(
            f"{order_url}/contact-notes",
            data={"contact_notes": "MGR thử lưu", "version": str(order_ver + 1)},
            follow_redirects=False,
        ).status_code
        == 403
    )

    # US3 BR-18: PUB-04 lookup does NOT expose contact_notes, driver phone or locked_amount_vnd
    client.get("/logout", follow_redirects=False)
    lookup_res = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": order_code, "lookup_token": pub_req.lookup_token},
    )
    assert lookup_res.status_code == 200
    assert "Ghi chú nội bộ SAL-07 tuyệt mật" not in lookup_res.text
    assert "7.800.000" not in lookup_res.text
    assert "0909555666" not in lookup_res.text
