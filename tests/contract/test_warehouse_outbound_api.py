from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from fastapi.testclient import TestClient

from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.warehouse_lot import WarehouseLot, WarehouseLotStatus

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _login(client: TestClient, username: str) -> None:
    res = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def _prepare_stocked_lot_via_api(
    client: TestClient, db_session, cancellation_order_factory, *, stock_qty: int = 25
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

    _login(client, "whs_test")
    t_in = (datetime.now(HCM_TZ) + timedelta(hours=2)).isoformat()
    t_out = (datetime.now(HCM_TZ) + timedelta(hours=48)).isoformat()
    lot_res = client.post(
        "/api/v1/warehouse/lots",
        json={
            "order_code": order_row.order_code,
            "customer_id": order_row.customer_id,
            "expected_inbound_time": t_in,
            "expected_outbound_time": t_out,
            "lines": [
                {
                    "item_code": "SKU-OUT-API",
                    "item_description": "Hàng trung chuyển API",
                    "counting_unit": "Kiện",
                    "planned_quantity": stock_qty,
                }
            ],
            "idempotency_key": f"api-out-lot-{order_row.order_code}",
        },
    )
    assert lot_res.status_code == 201
    lot = lot_res.json()["data"]
    line_id = lot["lines"][0]["id"]

    now_past = (datetime.now(HCM_TZ) - timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%S")
    inb = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts",
        json={
            "received_at": now_past,
            "handover_person": "Tài xế Nhập API",
            "cargo_condition": "Nguyên đai kiện",
            "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": stock_qty}],
        },
    ).json()["data"]
    conf = client.post(
        f"/api/v1/warehouse/inbound-receipts/{inb['receipt_code']}/confirm",
        json={"version": inb["version"]},
    )
    assert conf.status_code == 200
    refreshed_lot = client.get(f"/api/v1/warehouse/lots/{lot['lot_code']}").json()["data"]
    return order_row, refreshed_lot


def test_us1_outbound_receipt_api_create_confirm_replay_and_zero_stock_open_lot(
    client: TestClient, db_session, cancellation_order_factory
):
    order_row, lot = _prepare_stocked_lot_via_api(
        client, db_session, cancellation_order_factory, stock_qty=25
    )
    line_id = lot["lines"][0]["id"]
    now_past = (datetime.now(HCM_TZ) - timedelta(minutes=8)).strftime("%Y-%m-%dT%H:%M:%S")

    # 1. Invalid qty -> 400/422, zero receipts created
    bad_qty = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/outbound-receipts",
        json={
            "issued_at": now_past,
            "recipient_name": "Người nhận A",
            "destination_unit": "Kho nhận Q7",
            "lines": [{"warehouse_lot_line_id": line_id, "issued_quantity": 0}],
        },
    )
    assert bad_qty.status_code in (400, 422)

    # 2. Missing lot -> 404
    missing = client.post(
        "/api/v1/warehouse/lots/LOT-NOT-FOUND/outbound-receipts",
        json={
            "issued_at": now_past,
            "recipient_name": "Người nhận A",
            "destination_unit": "Kho nhận Q7",
            "lines": [{"warehouse_lot_line_id": line_id, "issued_quantity": 5}],
        },
    )
    assert missing.status_code == 404

    # 3. Create DRAFT -> 201, stock stays 25
    created = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/outbound-receipts",
        json={
            "issued_at": now_past,
            "recipient_name": "Nguyễn Thị Giao Nhận",
            "destination_unit": "Chi Nhánh Cần Thơ",
            "lines": [{"warehouse_lot_line_id": line_id, "issued_quantity": 10}],
        },
    )
    assert created.status_code == 201
    rec = created.json()["data"]
    assert rec["status"] == "DRAFT"
    assert rec["receipt_code"].startswith("GIN-")
    assert rec["lines"][0]["live_stock_quantity"] == 25

    lst = client.get(f"/api/v1/warehouse/lots/{lot['lot_code']}/outbound-receipts")
    assert lst.status_code == 200
    assert lst.json()["meta"]["total"] == 1

    # 4. Confirm POSTED -> stock 15; repeat confirm -> 200 idempotent replay
    conf = client.post(
        f"/api/v1/warehouse/outbound-receipts/{rec['receipt_code']}/confirm",
        json={"version": rec["version"], "idempotency_key": "api-out-conf-1"},
    )
    assert conf.status_code == 200
    assert conf.json()["data"]["status"] == "POSTED"
    assert conf.json()["meta"]["idempotent_replay"] is False
    assert conf.json()["data"]["lines"][0]["live_stock_quantity"] == 15

    rep = client.post(
        f"/api/v1/warehouse/outbound-receipts/{rec['receipt_code']}/confirm",
        json={"version": rec["version"], "idempotency_key": "api-out-conf-1"},
    )
    assert rep.status_code == 200
    assert rep.json()["meta"]["idempotent_replay"] is True

    # 5. Outbound remaining 15 -> stock 0 keeps lot IN_STORAGE & order IN_PROGRESS
    d2 = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/outbound-receipts",
        json={
            "issued_at": now_past,
            "recipient_name": "Nguyễn Thị Giao Nhận",
            "destination_unit": "Chi Nhánh Cần Thơ",
            "lines": [{"warehouse_lot_line_id": line_id, "issued_quantity": 15}],
        },
    ).json()["data"]
    c2 = client.post(
        f"/api/v1/warehouse/outbound-receipts/{d2['receipt_code']}/confirm",
        json={"version": d2["version"]},
    )
    assert c2.status_code == 200

    lot_after = client.get(f"/api/v1/warehouse/lots/{lot['lot_code']}").json()["data"]
    assert lot_after["status"] == WarehouseLotStatus.IN_STORAGE.value
    assert lot_after["order_status"] == ServiceOrderStatus.IN_PROGRESS.value
    assert lot_after["lines"][0]["current_stock_quantity"] == 0
    assert lot_after["lines"][0]["total_issued_quantity"] == 25


def test_us2_outbound_api_conflict_edit_cancel_and_transport_candidates(
    client: TestClient, db_session, cancellation_order_factory
):
    order_row, lot = _prepare_stocked_lot_via_api(
        client, db_session, cancellation_order_factory, stock_qty=12
    )
    line_id = lot["lines"][0]["id"]
    now_past = (datetime.now(HCM_TZ) - timedelta(minutes=8)).strftime("%Y-%m-%dT%H:%M:%S")

    freight_ok = cancellation_order_factory("FREIGHT", with_booking=False)
    cand_res = client.get(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/outbound-transport-candidates"
    )
    assert cand_res.status_code == 200
    assert any(item["order_code"] == freight_ok.order_code for item in cand_res.json()["data"])

    # Two DRAFT receipts requesting 8 each out of 12 stock
    d1 = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/outbound-receipts",
        json={
            "issued_at": now_past,
            "recipient_name": "Tài xế 1",
            "destination_unit": "Kho B",
            "linked_transport_order_code": freight_ok.order_code,
            "lines": [{"warehouse_lot_line_id": line_id, "issued_quantity": 8}],
        },
    ).json()["data"]
    d2 = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/outbound-receipts",
        json={
            "issued_at": now_past,
            "recipient_name": "Tài xế 2",
            "destination_unit": "Kho C",
            "lines": [{"warehouse_lot_line_id": line_id, "issued_quantity": 8}],
        },
    ).json()["data"]

    p1 = client.post(
        f"/api/v1/warehouse/outbound-receipts/{d1['receipt_code']}/confirm",
        json={"version": d1["version"]},
    )
    assert p1.status_code == 200

    # Competing confirm 2 fails with 409 showing new stock 4 and keeps d2 DRAFT
    p2_fail = client.post(
        f"/api/v1/warehouse/outbound-receipts/{d2['receipt_code']}/confirm",
        json={"version": d2["version"]},
    )
    assert p2_fail.status_code == 409
    assert "4" in str(p2_fail.json())
    d2_check = client.get(
        f"/api/v1/warehouse/outbound-receipts/{d2['receipt_code']}"
    ).json()["data"]
    assert d2_check["status"] == "DRAFT"
    assert d2_check["lines"][0]["live_stock_quantity"] == 4

    # Cannot edit or cancel POSTED d1 -> 400 citing WHS-05
    bad_edit = client.put(
        f"/api/v1/warehouse/outbound-receipts/{d1['receipt_code']}",
        json={
            "issued_at": now_past,
            "recipient_name": "Sửa lậu",
            "destination_unit": "Kho Z",
            "version": 2,
            "lines": [{"warehouse_lot_line_id": line_id, "issued_quantity": 1}],
        },
    )
    assert bad_edit.status_code == 400
    assert "WHS-05" in str(bad_edit.json())

    # Update d2 to 4, then cancel it cleanly -> CANCELLED
    upd = client.put(
        f"/api/v1/warehouse/outbound-receipts/{d2['receipt_code']}",
        json={
            "issued_at": now_past,
            "recipient_name": "Tài xế 2 Updated",
            "destination_unit": "Kho C",
            "linked_transport_order_code": freight_ok.order_code,
            "version": d2_check["version"],
            "lines": [{"warehouse_lot_line_id": line_id, "issued_quantity": 4}],
        },
    )
    assert upd.status_code == 200
    upd_data = upd.json()["data"]
    assert upd_data["linked_transport"]["order_code"] == freight_ok.order_code

    can = client.post(
        f"/api/v1/warehouse/outbound-receipts/{d2['receipt_code']}/cancel",
        json={"version": upd_data["version"], "cancel_reason": "Khách đổi xe"},
    )
    assert can.status_code == 200
    assert can.json()["data"]["status"] == "CANCELLED"


def test_us3_outbound_api_cross_lot_forgery_and_rbac_matrix(
    client: TestClient, db_session, cancellation_order_factory
):
    _, lot_a = _prepare_stocked_lot_via_api(
        client, db_session, cancellation_order_factory, stock_qty=10
    )
    _, lot_b = _prepare_stocked_lot_via_api(
        client, db_session, cancellation_order_factory, stock_qty=10
    )
    line_a_id = lot_a["lines"][0]["id"]
    line_b_id = lot_b["lines"][0]["id"]
    now_past = (datetime.now(HCM_TZ) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S")

    # Cross-lot line forgery -> 400
    forge = client.post(
        f"/api/v1/warehouse/lots/{lot_a['lot_code']}/outbound-receipts",
        json={
            "issued_at": now_past,
            "recipient_name": "Giả mạo lô B",
            "destination_unit": "Kho B",
            "lines": [{"warehouse_lot_line_id": line_b_id, "issued_quantity": 3}],
        },
    )
    assert forge.status_code == 400

    d1 = client.post(
        f"/api/v1/warehouse/lots/{lot_a['lot_code']}/outbound-receipts",
        json={
            "issued_at": now_past,
            "recipient_name": "Tài xế RBAC Out",
            "destination_unit": "Kho Đích RBAC",
            "lines": [{"warehouse_lot_line_id": line_a_id, "issued_quantity": 3}],
        },
    ).json()["data"]

    # Read-only roles: SAL, MGR -> GET 200, all write ops 403
    for uname in ("sal_test", "mgr_test"):
        _login(client, uname)
        assert client.get(f"/api/v1/warehouse/lots/{lot_a['lot_code']}/outbound-receipts").status_code == 200
        assert client.get(f"/api/v1/warehouse/lots/{lot_a['lot_code']}/outbound-transport-candidates").status_code == 200
        assert client.get(f"/api/v1/warehouse/outbound-receipts/{d1['receipt_code']}").status_code == 200
        assert client.post(
            f"/api/v1/warehouse/lots/{lot_a['lot_code']}/outbound-receipts",
            json={
                "issued_at": now_past,
                "recipient_name": "Trái quyền",
                "destination_unit": "Kho Z",
                "lines": [{"warehouse_lot_line_id": line_a_id, "issued_quantity": 1}],
            },
        ).status_code == 403
        assert client.post(
            f"/api/v1/warehouse/outbound-receipts/{d1['receipt_code']}/confirm",
            json={"version": d1["version"]},
        ).status_code == 403
        assert client.post(
            f"/api/v1/warehouse/outbound-receipts/{d1['receipt_code']}/cancel",
            json={"version": d1["version"]},
        ).status_code == 403

    # DSP (WHS-03 outside scope), FIN, ADM -> 403 on all
    for uname in ("dsp_test", "fin_test", "adm_test"):
        _login(client, uname)
        assert client.get(f"/api/v1/warehouse/lots/{lot_a['lot_code']}/outbound-receipts").status_code == 403
        assert client.get(f"/api/v1/warehouse/outbound-receipts/{d1['receipt_code']}").status_code == 403

    # Anonymous -> 401
    client.get("/logout", follow_redirects=False)
    assert client.get(f"/api/v1/warehouse/lots/{lot_a['lot_code']}/outbound-receipts").status_code == 401


