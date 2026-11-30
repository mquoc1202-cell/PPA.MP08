from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from fastapi.testclient import TestClient

from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.warehouse_lot import WarehouseLot, WarehouseLotStatus

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _login_ssr(client: TestClient, username: str) -> None:
    res = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def _prepare_stocked_lot_ssr(
    client: TestClient, db_session, cancellation_order_factory, *, stock_qty: int = 30
):
    detail = cancellation_order_factory("WAREHOUSE", with_booking=False)
    order_row = (
        db_session.query(ServiceOrder)
        .filter(ServiceOrder.order_code == detail.order_code)
        .one()
    )
    if order_row.linked_warehouse_lot_id is not None:
        old_lot = db_session.get(WarehouseLot, order_row.linked_warehouse_lot_id)
        order_row.linked_warehouse_lot_id = None
        db_session.flush()
        if old_lot is not None:
            db_session.delete(old_lot)
        db_session.commit()
        db_session.refresh(order_row)

    _login_ssr(client, "whs_test")
    t_in = (datetime.now(HCM_TZ) + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")
    t_out = (datetime.now(HCM_TZ) + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M")
    lot_res = client.post(
        "/api/v1/warehouse/lots",
        json={
            "order_code": order_row.order_code,
            "customer_id": order_row.customer_id,
            "expected_inbound_time": t_in,
            "expected_outbound_time": t_out,
            "lines": [
                {
                    "item_code": "SKU-OUT-SSR",
                    "item_description": "Hàng trung chuyển SSR",
                    "counting_unit": "Kiện",
                    "planned_quantity": stock_qty,
                }
            ],
            "idempotency_key": f"ssr-out-lot-{order_row.order_code}",
        },
    )
    assert lot_res.status_code == 201
    lot = lot_res.json()["data"]
    line_id = lot["lines"][0]["id"]

    now_iso = (datetime.now(HCM_TZ) - timedelta(minutes=20)).strftime("%Y-%m-%dT%H:%M:%S")
    inb = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts",
        json={
            "received_at": now_iso,
            "handover_person": "Tài xế Nhập SSR",
            "cargo_condition": "Nguyên đai kiện",
            "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": stock_qty}],
        },
    ).json()["data"]
    client.post(
        f"/api/v1/warehouse/inbound-receipts/{inb['receipt_code']}/confirm",
        json={"version": inb["version"]},
    )
    refreshed = client.get(f"/api/v1/warehouse/lots/{lot['lot_code']}").json()["data"]
    return order_row, refreshed


def test_us1_ssr_outbound_draft_non_reserving_posted_and_zero_stock_open(
    client: TestClient, db_session, cancellation_order_factory
):
    order_row, lot = _prepare_stocked_lot_ssr(
        client, db_session, cancellation_order_factory, stock_qty=30
    )
    lot_code = lot["lot_code"]
    line_id = lot["lines"][0]["id"]
    now_local = (datetime.now(HCM_TZ) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M")

    # 1. Open form: shows live stock & explicit non-reserving DRAFT notice
    form_get = client.get(f"/warehouse-lots/{lot_code}/outbound-receipts/new")
    assert form_get.status_code == 200
    assert "SKU-OUT-SSR" in form_get.text
    assert "30" in form_get.text
    assert "không giữ trước" in form_get.text.lower()

    # 2. Invalid qty 0 -> 400 keeps user inputs
    bad_post = client.post(
        f"/warehouse-lots/{lot_code}/outbound-receipts",
        data={
            "issued_at": now_local,
            "recipient_name": "Người Nhận Giữ Form",
            "destination_unit": "Kho Nhận Giữ Form",
            "notes": "Ghi chú giữ form xuất",
            f"qty_{line_id}": "0",
        },
        follow_redirects=False,
    )
    assert bad_post.status_code == 400
    assert "Người Nhận Giữ Form" in bad_post.text
    assert "Ghi chú giữ form xuất" in bad_post.text

    # 3. Valid DRAFT submit -> 303 redirect, stock stays 30
    ok_post = client.post(
        f"/warehouse-lots/{lot_code}/outbound-receipts",
        data={
            "issued_at": now_local,
            "recipient_name": "Trần Thị Nhận",
            "destination_unit": "Điểm Giao Miền Tây",
            "notes": "Xuất đợt 1",
            f"qty_{line_id}": "12",
        },
        follow_redirects=False,
    )
    assert ok_post.status_code == 303
    loc = ok_post.headers["location"]
    receipt_code = loc.split("/outbound-receipts/")[1].split("?")[0]

    detail_get = client.get(loc)
    assert detail_get.status_code == 200
    assert receipt_code in detail_get.text
    assert "DRAFT" in detail_get.text
    assert "không giữ trước" in detail_get.text.lower()

    # 4. Confirm POSTED -> 303, stock becomes 18; repeat confirm -> ?already_posted=1
    conf = client.post(
        f"/warehouse-lots/{lot_code}/outbound-receipts/{receipt_code}/confirm",
        data={"version": "1", "idempotency_key": "ssr-out-1"},
        follow_redirects=False,
    )
    assert conf.status_code == 303
    assert "posted=1" in conf.headers["location"]

    rep = client.post(
        f"/warehouse-lots/{lot_code}/outbound-receipts/{receipt_code}/confirm",
        data={"version": "1", "idempotency_key": "ssr-out-1"},
        follow_redirects=False,
    )
    assert rep.status_code == 303
    assert "already_posted=1" in rep.headers["location"]

    # 5. Confirm remaining 18 -> stock 0 keeps lot IN_STORAGE & allows WHS-02 next inbound batch
    d2 = client.post(
        f"/warehouse-lots/{lot_code}/outbound-receipts",
        data={
            "issued_at": now_local,
            "recipient_name": "Trần Thị Nhận",
            "destination_unit": "Điểm Giao Miền Tây",
            f"qty_{line_id}": "18",
        },
        follow_redirects=False,
    )
    r2_code = d2.headers["location"].split("/outbound-receipts/")[1].split("?")[0]
    c2 = client.post(
        f"/warehouse-lots/{lot_code}/outbound-receipts/{r2_code}/confirm",
        data={"version": "1"},
        follow_redirects=False,
    )
    assert c2.status_code == 303

    lot_after = client.get(f"/api/v1/warehouse/lots/{lot_code}").json()["data"]
    assert lot_after["status"] == WarehouseLotStatus.IN_STORAGE.value
    assert lot_after["order_status"] == ServiceOrderStatus.IN_PROGRESS.value
    assert lot_after["lines"][0]["current_stock_quantity"] == 0
    assert lot_after["can_create_receipt"] is True


def test_us2_ssr_competing_409_refreshed_stock_edit_cancel_and_posted_lock(
    client: TestClient, db_session, cancellation_order_factory
):
    order_row, lot = _prepare_stocked_lot_ssr(
        client, db_session, cancellation_order_factory, stock_qty=14
    )
    lot_code = lot["lot_code"]
    line_id = lot["lines"][0]["id"]
    now_local = (datetime.now(HCM_TZ) - timedelta(minutes=8)).strftime("%Y-%m-%dT%H:%M")

    freight_ok = cancellation_order_factory("FREIGHT", with_booking=False)

    # Create 2 competing DRAFTs (9 each out of 14 stock)
    r1 = client.post(
        f"/warehouse-lots/{lot_code}/outbound-receipts",
        data={
            "issued_at": now_local,
            "recipient_name": "Người nhận SSR 1",
            "destination_unit": "Kho SSR 1",
            "linked_transport_order_code": freight_ok.order_code,
            f"qty_{line_id}": "9",
        },
        follow_redirects=False,
    )
    assert r1.status_code == 303
    r1_code = r1.headers["location"].split("/outbound-receipts/")[1].split("?")[0]

    r2 = client.post(
        f"/warehouse-lots/{lot_code}/outbound-receipts",
        data={
            "issued_at": now_local,
            "recipient_name": "Người nhận SSR 2",
            "destination_unit": "Kho SSR 2",
            f"qty_{line_id}": "9",
        },
        follow_redirects=False,
    )
    assert r2.status_code == 303
    r2_code = r2.headers["location"].split("/outbound-receipts/")[1].split("?")[0]

    # Confirm 1 -> 303 POSTED (remaining stock = 5)
    c1 = client.post(
        f"/warehouse-lots/{lot_code}/outbound-receipts/{r1_code}/confirm",
        data={"version": "1"},
        follow_redirects=False,
    )
    assert c1.status_code == 303
    p1_view = client.get(c1.headers["location"])
    assert "WHS-05" in p1_view.text
    assert freight_ok.order_code in p1_view.text
    assert 'data-bs-target="#confirmOutboundModal"' not in p1_view.text

    # Confirm 2 -> 409 Conflict keeping r2 DRAFT & displaying new remaining stock 5
    c2_fail = client.post(
        f"/warehouse-lots/{lot_code}/outbound-receipts/{r2_code}/confirm",
        data={"version": "1"},
        follow_redirects=False,
    )
    assert c2_fail.status_code == 409
    assert "DRAFT" in c2_fail.text
    assert "5" in c2_fail.text

    # Edit r2 to valid 5 via SSR & confirm OR cancel cleanly
    edit_get = client.get(f"/warehouse-lots/{lot_code}/outbound-receipts/{r2_code}/edit")
    assert edit_get.status_code == 200
    assert freight_ok.order_code in edit_get.text

    upd_post = client.post(
        f"/warehouse-lots/{lot_code}/outbound-receipts/{r2_code}/update",
        data={
            "version": "1",
            "issued_at": now_local,
            "recipient_name": "Người nhận SSR 2 Đã Sửa",
            "destination_unit": "Kho SSR 2",
            "linked_transport_order_code": freight_ok.order_code,
            f"qty_{line_id}": "5",
        },
        follow_redirects=False,
    )
    assert upd_post.status_code == 303

    can_post = client.post(
        f"/warehouse-lots/{lot_code}/outbound-receipts/{r2_code}/cancel",
        data={"version": "2", "cancel_reason": "Hủy qua SSR"},
        follow_redirects=False,
    )
    assert can_post.status_code == 303
    assert "CANCELLED" in client.get(can_post.headers["location"]).text


def test_us3_ssr_rbac_readonly_and_pub04_br18_isolation(
    client: TestClient, db_session, cancellation_order_factory
):
    from src.models.service_request import ServiceRequest

    order_row, lot = _prepare_stocked_lot_ssr(
        client, db_session, cancellation_order_factory, stock_qty=20
    )
    lot_code = lot["lot_code"]
    line_id = lot["lines"][0]["id"]
    now_local = (datetime.now(HCM_TZ) - timedelta(minutes=8)).strftime("%Y-%m-%dT%H:%M")

    # Reissue token on parent request for PUB-04 BR-18 check
    req_row = db_session.get(ServiceRequest, order_row.service_request_id)
    _login_ssr(client, "sal_test")
    raw_token = client.post(
        f"/api/v1/sales/requests/{req_row.request_code}/token/reissue",
        json={"reason": "Verify WHS-03 PUB-04 isolation"},
    ).json()["data"]["lookup_token"]

    _login_ssr(client, "whs_test")
    freight_ok = cancellation_order_factory("FREIGHT", with_booking=False)
    secret_recipient = "SECRET-RECIPIENT-WHS03-888"
    secret_dest = "SECRET-DEST-UNIT-WHS03-888"
    secret_notes = "SECRET-OUTBOUND-INTERNAL-NOTE"

    d_res = client.post(
        f"/warehouse-lots/{lot_code}/outbound-receipts",
        data={
            "issued_at": now_local,
            "recipient_name": secret_recipient,
            "destination_unit": secret_dest,
            "linked_transport_order_code": freight_ok.order_code,
            "notes": secret_notes,
            f"qty_{line_id}": "8",
        },
        follow_redirects=False,
    )
    r_code = d_res.headers["location"].split("/outbound-receipts/")[1].split("?")[0]
    client.post(
        f"/warehouse-lots/{lot_code}/outbound-receipts/{r_code}/confirm",
        data={"version": "1"},
        follow_redirects=False,
    )

    # SAL, MGR: read-only SSR
    for uname in ("sal_test", "mgr_test"):
        _login_ssr(client, uname)
        lot_page = client.get(f"/warehouse-lots/{lot_code}")
        assert lot_page.status_code == 200
        assert "Lập Phiếu Xuất Kho" not in lot_page.text
        rec_page = client.get(f"/warehouse-lots/{lot_code}/outbound-receipts/{r_code}")
        assert rec_page.status_code == 200
        assert "Sửa Phiếu Nháp" not in rec_page.text
        assert client.get(f"/warehouse-lots/{lot_code}/outbound-receipts/new").status_code == 403
        assert client.post(
            f"/warehouse-lots/{lot_code}/outbound-receipts/{r_code}/confirm",
            data={"version": "2"},
            follow_redirects=False,
        ).status_code == 403

    # DSP (WHS-03 out of scope), FIN, ADM -> 403
    for uname in ("dsp_test", "fin_test", "adm_test"):
        _login_ssr(client, uname)
        assert client.get(f"/warehouse-lots/{lot_code}/outbound-receipts/{r_code}").status_code == 403

    # Anonymous -> 303 redirect to /login
    client.get("/logout", follow_redirects=False)
    anon = client.get(f"/warehouse-lots/{lot_code}/outbound-receipts/{r_code}", follow_redirects=False)
    assert anon.status_code == 303
    assert "/login" in anon.headers["location"]

    # PUB-04 BR-18 Isolation: public lookup never exposes internal outbound details
    pub_api = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": req_row.request_code, "lookup_token": raw_token},
    )
    assert pub_api.status_code == 200
    assert pub_api.json()["data"]["public_status"] == "IN_PROGRESS"
    for secret in (r_code, secret_recipient, secret_dest, secret_notes, freight_ok.order_code):
        assert secret not in pub_api.text

    pub_html = client.post(
        "/lookup",
        data={"lookup_code": req_row.request_code, "lookup_token": raw_token},
    )
    assert pub_html.status_code == 200
    for secret in (r_code, secret_recipient, secret_dest, secret_notes, freight_ok.order_code):
        assert secret not in pub_html.text


