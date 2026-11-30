from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from src.models.service_order import ServiceOrder
from src.models.warehouse_lot import WarehouseLot
from src.schemas.warehouse_inventory import AGE_DISCLAIMER

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _login_ssr(client: TestClient, username: str) -> None:
    res = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def _prepare_lot_ssr(
    client: TestClient, db_session, cancellation_order_factory, *, freight_code: str | None = None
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
                    "item_code": "SKU-SSR-K",
                    "item_description": "Kiện SSR Inventory",
                    "counting_unit": "Kiện",
                    "planned_quantity": 25,
                },
                {
                    "item_code": "SKU-SSR-P",
                    "item_description": "Pallet SSR Inventory",
                    "counting_unit": "Pallet",
                    "planned_quantity": 5,
                },
            ],
            "idempotency_key": f"ssr-inv-{order_row.order_code}",
        },
    )
    assert lot_res.status_code == 201
    lot = lot_res.json()["data"]
    line1_id = lot["lines"][0]["id"]
    line2_id = lot["lines"][1]["id"]

    now_iso = (datetime.now(HCM_TZ) - timedelta(minutes=25)).strftime("%Y-%m-%dT%H:%M:%S")
    inb = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts",
        json={
            "received_at": now_iso,
            "handover_person": "Tài xế Nhập SSR",
            "cargo_condition": "Nguyên đai kiện",
            "lines": [
                {"warehouse_lot_line_id": line1_id, "received_quantity": 25},
                {"warehouse_lot_line_id": line2_id, "received_quantity": 5},
            ],
        },
    ).json()["data"]
    client.post(
        f"/api/v1/warehouse/inbound-receipts/{inb['receipt_code']}/confirm",
        json={"version": inb["version"]},
    )

    out_iso = (datetime.now(HCM_TZ) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S")
    out1 = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/outbound-receipts",
        json={
            "issued_at": out_iso,
            "recipient_name": "Kho đích Q7",
            "destination_unit": "Q7",
            "linked_transport_order_code": freight_code,
            "lines": [{"warehouse_lot_line_id": line1_id, "issued_quantity": 10}],
        },
    ).json()["data"]
    client.post(
        f"/api/v1/warehouse/outbound-receipts/{out1['receipt_code']}/confirm",
        json={"version": out1["version"]},
    )
    return order_row, lot, inb["receipt_code"], out1["receipt_code"]


def test_us1_ssr_warehouse_inventory_list_filters_and_disclaimer(
    client: TestClient, db_session, cancellation_order_factory
):
    """T006: SSR GET /warehouse-inventory hiển thị bộ lọc 5 tiêu chí, tách đơn vị, tuổi lô + disclaimer."""
    freight = cancellation_order_factory("FREIGHT", with_booking=False)
    order_row, lot, _, _ = _prepare_lot_ssr(
        client, db_session, cancellation_order_factory, freight_code=freight.order_code
    )
    lot_code = lot["lot_code"]

    page = client.get("/warehouse-inventory", params={"lot_code": lot_code})
    assert page.status_code == 200
    assert lot_code in page.text
    assert AGE_DISCLAIMER in page.text
    assert "Kiện" in page.text
    assert "Pallet" in page.text
    assert freight.order_code in page.text

    # Empty state with unmatched lot_code
    empty = client.get("/warehouse-inventory", params={"lot_code": "LOT-EMPTY-9999"})
    assert empty.status_code == 200
    assert "bi-inbox" in empty.text

    # Invalid filter retains values and returns 400
    invalid = client.get(
        "/warehouse-inventory",
        params={
            "lot_code": lot_code,
            "inbound_from": "2026-12-10",
            "inbound_to": "2026-12-01",
        },
    )
    assert invalid.status_code == 400
    assert lot_code in invalid.text
    assert "2026-12-10" in invalid.text
    assert "2026-12-01" in invalid.text


def test_us2_ssr_warehouse_inventory_detail_reconciliation_ledger_and_linkage(
    client: TestClient, db_session, cancellation_order_factory
):
    """T014: SSR GET /warehouse-inventory/{lot_code} hiển thị bảng đối chiếu, sổ chứng từ, liên kết vận tải & 404."""
    freight = cancellation_order_factory("FREIGHT", with_booking=False)
    _, lot, grn_code, gin_code = _prepare_lot_ssr(
        client, db_session, cancellation_order_factory, freight_code=freight.order_code
    )
    lot_code = lot["lot_code"]

    detail_page = client.get(f"/warehouse-inventory/{lot_code}")
    assert detail_page.status_code == 200
    assert lot_code in detail_page.text
    assert AGE_DISCLAIMER in detail_page.text
    assert grn_code in detail_page.text
    assert gin_code in detail_page.text
    assert freight.order_code in detail_page.text
    assert "Đã khóa (POSTED)" in detail_page.text
    assert "SKU-SSR-K" in detail_page.text
    assert "SKU-SSR-P" in detail_page.text

    not_found = client.get("/warehouse-inventory/LOT-MISSING-404")
    assert not_found.status_code == 404


def test_us3_pub04_zero_leak_and_navigation_cross_links(
    client: TestClient, db_session, cancellation_order_factory
):
    """T018: PUB-04 không rò rỉ dữ liệu tồn kho/tuổi lô/GRN/GIN/vận tải nội bộ và link điều hướng WHS-04 hoạt động."""
    from src.models.service_request import ServiceRequest

    freight = cancellation_order_factory("FREIGHT", with_booking=False)
    order_row, lot, grn_code, gin_code = _prepare_lot_ssr(
        client, db_session, cancellation_order_factory, freight_code=freight.order_code
    )
    lot_code = lot["lot_code"]

    # Verify cross-links from WHS-01 list & detail pages to WHS-04
    lots_list = client.get("/warehouse-lots")
    assert lots_list.status_code == 200
    assert "/warehouse-inventory" in lots_list.text

    lot_page = client.get(f"/warehouse-lots/{lot_code}")
    assert lot_page.status_code == 200
    assert f"/warehouse-inventory/{lot_code}" in lot_page.text

    # Reissue public lookup token via SAL and query PUB-04
    req_row = db_session.get(ServiceRequest, order_row.service_request_id)
    assert req_row is not None
    _login_ssr(client, "sal_test")
    reissue = client.post(
        f"/api/v1/sales/requests/{req_row.request_code}/token/reissue",
        json={"reason": "Test WHS-04 PUB-04 isolation"},
    )
    assert reissue.status_code == 200
    token = reissue.json()["data"]["lookup_token"]

    client.get("/logout", follow_redirects=False)
    pub_api = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": req_row.request_code, "lookup_token": token},
    )
    assert pub_api.status_code == 200
    pub_text = pub_api.text
    for internal_secret in (
        "lot_age_days",
        grn_code,
        gin_code,
        lot_code,
        freight.order_code,
        "total_received_quantity",
        "current_stock_quantity",
    ):
        assert internal_secret not in pub_text

    pub_ssr = client.post(
        "/lookup",
        data={"lookup_code": req_row.request_code, "lookup_token": token},
    )
    assert pub_ssr.status_code == 200
    for internal_secret in (grn_code, gin_code, lot_code, freight.order_code):
        assert internal_secret not in pub_ssr.text
