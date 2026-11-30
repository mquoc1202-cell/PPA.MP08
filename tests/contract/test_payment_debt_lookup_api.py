from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from src.core.seed import seed_demo_customers, seed_public_contents
from src.models.service_order import ServiceOrder
from src.schemas.customer import CustomerCreateRequest
from src.schemas.quote import QuoteLineInput
from src.services.customer_service import CustomerService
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


def _api_seed_order(
    db_session,
    *,
    customer_search: str = "CUS-DEMO-001",
    service_type: str = "FREIGHT",
    sal_user_id: int,
    unit_price_vnd: int = 2_000_000,
    due_days_offset: int = 0,
):
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    csvc = CustomerService(db_session)
    found = csvc.list_customers(status="ACTIVE", search=customer_search)[0]
    if found:
        cust = found[0]
    else:
        cust = csvc.create_customer(
            CustomerCreateRequest(
                customer_type="BUSINESS",
                name=f"Khách hàng {customer_search}",
                contact_name="Anh Nam",
                phone="0939111222",
            ),
            actor_user_id=sal_user_id,
            actor_username="sal_test",
        )
    intake = ServiceRequestIntakeService(db_session)
    payload = {
        "service_type": service_type,
        "customer_name": cust.name,
        "contact_name": "Chị Hoa",
        "phone": "0912345678",
        "customer_id": cust.id,
    }
    if service_type == "FREIGHT":
        payload.update(
            {
                "pickup_location": "Kho Q7",
                "dropoff_location": "Cảng Cát Lái",
                "cargo_description": "Hàng PAY-04 API",
                "estimated_weight_kg": 1500,
                "expected_pickup_time": _future_iso(24),
            }
        )
    elif service_type == "RENTAL":
        payload.update(
            {
                "desired_vehicle_type": "Xe 3.5T",
                "expected_start_time": _future_iso(24),
                "expected_end_time": _future_iso(72),
                "rental_purpose": "Thuê xe PAY-04 API",
            }
        )
    else:
        payload.update(
            {
                "cargo_description": "Hàng kho PAY-04 API",
                "expected_inbound_time": _future_iso(24),
                "expected_outbound_time": _future_iso(96),
                "lot_lines": [{"item_description": "Kiện", "counting_unit": "CARTON", "quantity": 5}],
            }
        )

    req = intake.create_internal_request(payload, actor_user_id=sal_user_id, actor_username="sal_test")
    clar = intake.transition_status(
        req.request_code,
        target_status="CLARIFYING",
        reason=None,
        version=req.version,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    qsvc = QuoteService(db_session)
    today_hcm = datetime.now(HCM_TZ).date()
    draft = qsvc.create_draft_quote(
        request_code=clar.request_code,
        scope_summary=f"Phạm vi API {service_type}",
        expected_schedule_summary="11/12/2026",
        valid_until=today_hcm + timedelta(days=5),
        conditions="Thanh toán đúng hạn",
        internal_notes=None,
        lines=[
            QuoteLineInput(
                description="Cước chính API",
                unit="Chuyến",
                quantity=Decimal("1"),
                unit_price_vnd=unit_price_vnd,
            )
        ],
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    issued = qsvc.issue_quote(
        draft.quote_code,
        version=draft.version,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    order = ServiceOrderService(db_session).confirm_quote_and_create_order(
        issued.quote_code,
        payment_due_date=today_hcm,
        quote_version=issued.version,
        contact_channel="PHONE",
        feedback_content="Xác nhận đơn PAY-04 API",
        shipper_name="Kho A" if service_type == "FREIGHT" else None,
        shipper_phone="0901112223" if service_type == "FREIGHT" else None,
        consignee_name="Kho B" if service_type == "FREIGHT" else None,
        consignee_phone="0904445556" if service_type == "FREIGHT" else None,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
        actor_role="SAL",
    )
    if due_days_offset != 0:
        so_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == order.order_code).one()
        so_row.payment_due_date = today_hcm + timedelta(days=due_days_offset)
        db_session.commit()
    return order, cust.id


def test_get_receivables_lookup_filters_and_overdue_totals_api(
    client: TestClient, db_session, seed_test_users
):
    today_hcm = datetime.now(HCM_TZ).date()
    o_over, cust1_id = _api_seed_order(
        db_session,
        customer_search="CUS-DEMO-001",
        service_type="FREIGHT",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=2_200_000,
        due_days_offset=-1,
    )
    o_cur, _ = _api_seed_order(
        db_session,
        customer_search="CUS-DEMO-002",
        service_type="RENTAL",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=1_000_000,
        due_days_offset=0,
    )
    _login(client, "fin_test")

    res_ov = client.get(
        f"/api/v1/finance/receivables?customer_id={cust1_id}&overdue_only=true"
    )
    assert res_ov.status_code == 200
    body_ov = res_ov.json()
    assert [r["order_code"] for r in body_ov["data"]] == [o_over.order_code]
    assert body_ov["meta"]["summary_totals"]["overdue_count"] == 1
    assert body_ov["meta"]["summary_totals"]["overdue_remaining_vnd"] == 2_200_000
    assert body_ov["meta"]["summary_totals"]["snapshot_at_display"] != ""

    res_not_ov = client.get("/api/v1/finance/receivables?overdue_only=false")
    assert res_not_ov.status_code == 200
    assert [r["order_code"] for r in res_not_ov.json()["data"]] == [o_cur.order_code]

    res_bad_range = client.get(
        f"/api/v1/finance/receivables?due_date_from={(today_hcm + timedelta(days=3)).isoformat()}&due_date_to={today_hcm.isoformat()}"
    )
    assert res_bad_range.status_code == 400


def test_patch_due_date_and_history_api(
    client: TestClient, db_session, seed_test_users
):
    today_hcm = datetime.now(HCM_TZ).date()
    order, _ = _api_seed_order(
        db_session,
        service_type="FREIGHT",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=1_800_000,
        due_days_offset=-1,
    )
    _login(client, "sal_test")

    det0 = client.get(f"/api/v1/finance/receivables/{order.order_code}").json()["data"]
    assert det0["is_payment_overdue"] is True
    assert det0["can_update_due_date"] is True

    new_due = (today_hcm + timedelta(days=6)).isoformat()
    patch_res = client.patch(
        f"/api/v1/finance/receivables/{order.order_code}/due-date",
        json={
            "payment_due_date": new_due,
            "reason": "SAL gia hạn cho khách hàng theo công văn",
            "version": det0["version"],
            "idempotency_key": "api-due-1",
        },
    )
    assert patch_res.status_code == 200
    chg = patch_res.json()["data"]
    assert chg["was_overdue_before"] is True
    assert chg["updated_by_role"] == "SAL"

    # Stale version conflict -> 409
    stale = client.patch(
        f"/api/v1/finance/receivables/{order.order_code}/due-date",
        json={
            "payment_due_date": (today_hcm + timedelta(days=8)).isoformat(),
            "reason": "Ghi đè sai version",
            "version": det0["version"],
            "idempotency_key": "api-due-stale",
        },
    )
    assert stale.status_code == 409

    det1 = client.get(f"/api/v1/finance/receivables/{order.order_code}").json()["data"]
    assert det1["is_payment_overdue"] is False
    assert len(det1["due_date_history"]) == 1
    assert det1["due_date_history"][0]["was_overdue_before"] is True


def test_pay04_rbac_sal_fin_vs_mgr_readonly_and_blocked_roles(
    client: TestClient, db_session, seed_test_users
):
    today_hcm = datetime.now(HCM_TZ).date()
    order, _ = _api_seed_order(
        db_session,
        service_type="FREIGHT",
        sal_user_id=seed_test_users["sal"].id,
        unit_price_vnd=1_500_000,
        due_days_offset=0,
    )
    future_due = (today_hcm + timedelta(days=5)).isoformat()

    # Anonymous rejected
    client.cookies.clear()
    assert client.get("/api/v1/finance/receivables").status_code == 401
    assert client.patch(
        f"/api/v1/finance/receivables/{order.order_code}/due-date",
        json={"payment_due_date": future_due, "reason": "Ẩn danh thử đổi", "version": 1},
    ).status_code == 401

    # MGR: read-only on list & detail; CANNOT update due date (403)
    _login(client, "mgr_test")
    assert client.get("/api/v1/finance/receivables").status_code == 200
    ssr_det = client.get(f"/finance/receivables/{order.order_code}")
    assert ssr_det.status_code == 200
    assert "Cập Nhật Hạn Thanh Toán" not in ssr_det.text

    mgr_patch = client.patch(
        f"/api/v1/finance/receivables/{order.order_code}/due-date",
        json={"payment_due_date": future_due, "reason": "MGR thử sửa hạn", "version": 1},
    )
    assert mgr_patch.status_code == 403
    assert order.order_code not in mgr_patch.json()["error"]

    mgr_ssr_post = client.post(
        f"/finance/receivables/{order.order_code}/due-date",
        data={"payment_due_date": future_due, "reason": "MGR thử sửa hạn SSR", "version": "1"},
    )
    assert mgr_ssr_post.status_code == 403

    # DSP, WHS, ADM blocked on list & due-date update without leaking order codes
    for blocked in ("dsp_test", "whs_test", "adm_test"):
        client.cookies.clear()
        _login(client, blocked)
        assert client.get("/api/v1/finance/receivables").status_code == 403
        for target_code in (order.order_code, "ORD-NONEXISTENT-999"):
            blk = client.patch(
                f"/api/v1/finance/receivables/{target_code}/due-date",
                json={"payment_due_date": future_due, "reason": "Sai quyền sửa hạn", "version": 1},
            )
            assert blk.status_code == 403
            assert target_code not in blk.json()["error"]
