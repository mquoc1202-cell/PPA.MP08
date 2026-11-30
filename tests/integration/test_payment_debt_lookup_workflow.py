from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from src.core.seed import seed_demo_customers, seed_public_contents
from src.models.service_order import ServiceOrder
from src.schemas.quote import QuoteLineInput
from src.services.customer_service import CustomerService
from src.services.lookup_token_service import LookupTokenService
from src.services.quote_service import QuoteService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_order_service import ServiceOrderService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _login(client: TestClient, username: str) -> None:
    res = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def test_pay04_ssr_lookup_filters_due_date_extension_and_pub04_isolation(
    client: TestClient, db_session, seed_test_users
):
    """
    E2E SSR PAY-04 workflow:
    1. Seed an overdue order (due yesterday) & a non-overdue order (due today).
    2. Validate multi-filter GET /finance/receivables (overdue_status=OVERDUE, customer_id, due_date_from..to).
    3. Verify invalid date range due_date_from > due_date_to renders HTTP 400 clean banner.
    4. SAL opens detail, fails XSS reason (HTTP 400 retains input), then updates due date -> 303 redirect,
       history preserves "Đã quá hạn trước khi sửa" and order overdue badge disappears.
    5. Verify PUB-04 does NOT expose debt/due-date history (BR-18).
    """
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    cust = CustomerService(db_session).list_customers(status="ACTIVE", search="CUS-DEMO-001")[0][0]
    today_hcm = datetime.now(HCM_TZ).date()

    intake = ServiceRequestIntakeService(db_session)
    req = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": cust.name,
            "contact_name": "Chị Lan",
            "phone": "0912345678",
            "customer_id": cust.id,
            "pickup_location": "Kho A",
            "dropoff_location": "Kho B",
            "cargo_description": "Hàng hóa E2E PAY-04",
            "estimated_weight_kg": 1200,
            "expected_pickup_time": _future_iso(24),
        },
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    clar = intake.transition_status(
        req.request_code,
        target_status="CLARIFYING",
        reason=None,
        version=req.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    qsvc = QuoteService(db_session)
    draft = qsvc.create_draft_quote(
        request_code=clar.request_code,
        scope_summary="Vận tải E2E PAY-04",
        expected_schedule_summary="14/12/2026",
        valid_until=today_hcm + timedelta(days=5),
        conditions="Thanh toán đúng hạn",
        internal_notes=None,
        lines=[
            QuoteLineInput(
                description="Cước chính E2E PAY-04",
                unit="Chuyến",
                quantity=Decimal("1"),
                unit_price_vnd=2_200_000,
            )
        ],
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    issued = qsvc.issue_quote(
        draft.quote_code,
        version=draft.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    order = ServiceOrderService(db_session).confirm_quote_and_create_order(
        issued.quote_code,
        payment_due_date=today_hcm,
        quote_version=issued.version,
        contact_channel="PHONE",
        feedback_content="Xác nhận E2E PAY-04",
        shipper_name="Kho A",
        shipper_phone="0901112223",
        consignee_name="Kho B",
        consignee_phone="0904445556",
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
        actor_role="SAL",
    )
    so_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == order.order_code).one()
    so_row.payment_due_date = today_hcm - timedelta(days=2)
    db_session.commit()

    raw_lookup_token = LookupTokenService(db_session).reissue_token_by_sal(
        req.request_code,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
        reason="Cấp token tra cứu E2E PAY-04",
        verification_method="E2E test",
    ).lookup_token

    _login(client, "sal_test")

    # 1. Overdue list filter shows the order + overdue KPI
    list_res = client.get(
        f"/finance/receivables?customer_id={cust.id}&overdue_status=OVERDUE&due_date_from={(today_hcm - timedelta(days=5)).isoformat()}&due_date_to={today_hcm.isoformat()}"
    )
    assert list_res.status_code == 200
    assert order.order_code in list_res.text
    assert "1 quá hạn" in list_res.text
    assert "2.200.000 VND" in list_res.text

    # 2. Invalid date range renders HTTP 400 clean alert
    bad_filter = client.get(
        f"/finance/receivables?due_date_from={(today_hcm + timedelta(days=5)).isoformat()}&due_date_to={today_hcm.isoformat()}"
    )
    assert bad_filter.status_code == 400

    # 3. Detail view & invalid XSS due date update preserves inputs
    new_due = (today_hcm + timedelta(days=7)).isoformat()
    bad_due = client.post(
        f"/finance/receivables/{order.order_code}/due-date",
        data={
            "payment_due_date": new_due,
            "reason": "<script>alert(9)</script> gia hạn lỗi",
            "version": "1",
            "idempotency_key": "ssr-due-bad",
        },
    )
    assert bad_due.status_code == 400
    assert f'value="{new_due}"' in bad_due.text
    assert "NFR-12" in bad_due.text

    # 4. Valid due date update -> 303 -> history keeps "Đã quá hạn trước khi sửa"
    good_due = client.post(
        f"/finance/receivables/{order.order_code}/due-date",
        data={
            "payment_due_date": new_due,
            "reason": "Khách ký phụ lục gia hạn thanh toán 7 ngày",
            "version": "1",
            "idempotency_key": "ssr-due-ok",
        },
        follow_redirects=False,
    )
    assert good_due.status_code == 303
    assert "due_date_updated=1" in good_due.headers["location"]

    page_after = client.get(good_due.headers["location"])
    assert page_after.status_code == 200
    assert "Đã quá hạn trước khi sửa" in page_after.text
    assert "Khách ký phụ lục gia hạn thanh toán 7 ngày" in page_after.text
    assert "Đang quá hạn" not in page_after.text

    # 5. PUB-04 isolation (BR-18)
    client.cookies.clear()
    pub_res = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": req.request_code, "lookup_token": raw_lookup_token},
    )
    assert pub_res.status_code == 200
    assert "Khách ký phụ lục gia hạn thanh toán 7 ngày" not in pub_res.text
    assert "2200000" not in pub_res.text
    assert "Đã quá hạn" not in pub_res.text
