from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from src.models.service_order import ServiceOrder
from src.models.warehouse_lot import WarehouseLot
from src.schemas.warehouse_inventory import AGE_DISCLAIMER

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _login(client: TestClient, username: str) -> None:
    res = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def _prepare_lot_with_inbound_and_outbound(
    client: TestClient,
    db_session,
    cancellation_order_factory,
    *,
    freight_order_code: str | None = None,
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
            "storage_requirements": "Nhiệt độ thường",
            "lines": [
                {
                    "item_code": "SKU-INV-KIEN",
                    "item_description": "Hàng kiện đồng bộ",
                    "counting_unit": "Kiện",
                    "planned_quantity": 20,
                },
                {
                    "item_code": "SKU-INV-PLT",
                    "item_description": "Hàng pallet đồng bộ",
                    "counting_unit": "Pallet",
                    "planned_quantity": 4,
                },
            ],
            "idempotency_key": f"api-inv-lot-{order_row.order_code}",
        },
    )
    assert lot_res.status_code == 201
    lot = lot_res.json()["data"]
    line1_id = lot["lines"][0]["id"]
    line2_id = lot["lines"][1]["id"]

    now_past = (datetime.now(HCM_TZ) - timedelta(minutes=25)).strftime("%Y-%m-%dT%H:%M:%S")
    inb = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts",
        json={
            "received_at": now_past,
            "handover_person": "Tài xế Nhập API",
            "cargo_condition": "Nguyên đai kiện",
            "lines": [
                {"warehouse_lot_line_id": line1_id, "received_quantity": 20},
                {"warehouse_lot_line_id": line2_id, "received_quantity": 4},
            ],
        },
    ).json()["data"]
    conf_inb = client.post(
        f"/api/v1/warehouse/inbound-receipts/{inb['receipt_code']}/confirm",
        json={"version": inb["version"]},
    )
    assert conf_inb.status_code == 200

    out_time = (datetime.now(HCM_TZ) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S")
    out1 = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/outbound-receipts",
        json={
            "issued_at": out_time,
            "recipient_name": "Người nhận đợt 1",
            "destination_unit": "Kho Q7",
            "linked_transport_order_code": freight_order_code,
            "lines": [{"warehouse_lot_line_id": line1_id, "issued_quantity": 6}],
        },
    ).json()["data"]
    conf_out1 = client.post(
        f"/api/v1/warehouse/outbound-receipts/{out1['receipt_code']}/confirm",
        json={"version": out1["version"]},
    )
    assert conf_out1.status_code == 200

    return order_row, lot, inb["receipt_code"], out1["receipt_code"]


def test_us1_inventory_search_and_detail_api_contracts(
    client: TestClient, db_session, cancellation_order_factory
):
    """T005: Contract GET /api/v1/warehouse/inventory & /api/v1/warehouse/inventory/{lot_code}."""
    freight = cancellation_order_factory("FREIGHT", with_booking=False)
    order_row, lot, grn_code, gin_code = _prepare_lot_with_inbound_and_outbound(
        client, db_session, cancellation_order_factory, freight_order_code=freight.order_code
    )
    lot_code = lot["lot_code"]
    today_str = datetime.now(HCM_TZ).date().isoformat()

    res = client.get(
        "/api/v1/warehouse/inventory",
        params={
            "lot_code": lot_code,
            "inbound_from": today_str,
            "inbound_to": today_str,
            "status": "IN_STORAGE",
            "transport_order_code": freight.order_code,
            "page": 1,
            "page_size": 10,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert body["meta"]["total"] == 1
    assert body["meta"]["age_disclaimer"] == AGE_DISCLAIMER
    item = body["data"][0]
    assert item["lot_code"] == lot_code
    assert item["has_current_stock"] is True
    assert item["lot_age_days"] == 0
    assert freight.order_code in item["linked_transport_codes"]

    # Validation errors -> 400
    bad_range = client.get(
        "/api/v1/warehouse/inventory",
        params={"inbound_from": "2026-12-10", "inbound_to": "2026-12-01"},
    )
    assert bad_range.status_code == 400

    bad_status = client.get(
        "/api/v1/warehouse/inventory",
        params={"status": "INVALID_STATUS"},
    )
    assert bad_status.status_code in (400, 422)

    bad_xss = client.get(
        "/api/v1/warehouse/inventory",
        params={"customer_query": "<script>alert(1)</script>"},
    )
    assert bad_xss.status_code in (400, 422)

    # Not found -> 404
    not_found = client.get("/api/v1/warehouse/inventory/LOT-NOPE-000")
    assert not_found.status_code == 404

    # Detail -> 200 with reconciliation, unit separation, ledger, linkage
    det_res = client.get(f"/api/v1/warehouse/inventory/{lot_code}")
    assert det_res.status_code == 200
    det = det_res.json()["data"]
    assert det["lot_code"] == lot_code
    assert det["age_disclaimer"] == AGE_DISCLAIMER
    assert len(det["unit_totals"]) == 2
    doc_codes = {d["receipt_code"] for d in det["document_ledger"]}
    assert grn_code in doc_codes
    assert gin_code in doc_codes


def test_us2_transport_linkage_and_ledger_contract_multi_outbound_same_order(
    client: TestClient, db_session, cancellation_order_factory
):
    """T013: 1 FREIGHT order gắn nhiều phiếu xuất cùng lô, độc lập trạng thái WHS/DSP, khóa liên kết sau POSTED."""
    freight = cancellation_order_factory("FREIGHT", with_booking=False)
    order_row, lot, grn_code, gin1_code = _prepare_lot_with_inbound_and_outbound(
        client, db_session, cancellation_order_factory, freight_order_code=freight.order_code
    )
    lot_code = lot["lot_code"]
    line2_id = lot["lines"][1]["id"]

    # Create & confirm 2nd outbound receipt attached to SAME FREIGHT order
    out_time2 = (datetime.now(HCM_TZ) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S")
    out2 = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/outbound-receipts",
        json={
            "issued_at": out_time2,
            "recipient_name": "Người nhận đợt 2",
            "destination_unit": "Kho Q7",
            "linked_transport_order_code": freight.order_code,
            "lines": [{"warehouse_lot_line_id": line2_id, "issued_quantity": 2}],
        },
    ).json()["data"]
    assert client.post(
        f"/api/v1/warehouse/outbound-receipts/{out2['receipt_code']}/confirm",
        json={"version": out2["version"]},
    ).status_code == 200

    det_res = client.get(f"/api/v1/warehouse/inventory/{lot_code}")
    assert det_res.status_code == 200
    det = det_res.json()["data"]

    assert len(det["transport_linkages"]) == 1
    tl = det["transport_linkages"][0]
    assert tl["transport_order_code"] == freight.order_code
    assert tl["trip_status"] == "UNASSIGNED"
    assert len(tl["outbound_receipts"]) == 2
    assert all(r["is_link_locked"] is True for r in tl["outbound_receipts"])
    assert {r["receipt_code"] for r in tl["outbound_receipts"]} == {gin1_code, out2["receipt_code"]}

    lines_map = {ln["item_code"]: ln for ln in det["lines"]}
    assert lines_map["SKU-INV-KIEN"]["current_stock_quantity"] == 14
    assert lines_map["SKU-INV-PLT"]["current_stock_quantity"] == 2
    assert len(det["audit_logs"]) >= 4


def test_us3_rbac_matrix_and_least_privilege_boundaries(
    client: TestClient, db_session, cancellation_order_factory
):
    """T017: RBAC 7 vai trò & Least Privilege (không lộ tài chính/danh bạ KH rộng, WHS vẫn 403 /sales/customers)."""
    freight = cancellation_order_factory("FREIGHT", with_booking=False)
    _, lot, _, _ = _prepare_lot_with_inbound_and_outbound(
        client, db_session, cancellation_order_factory, freight_order_code=freight.order_code
    )
    lot_code = lot["lot_code"]

    # Anonymous blocked
    client.get("/logout", follow_redirects=False)
    assert client.get("/api/v1/warehouse/inventory").status_code == 401
    assert client.get(f"/api/v1/warehouse/inventory/{lot_code}").status_code == 401
    ssr_anon = client.get("/warehouse-inventory", follow_redirects=False)
    assert ssr_anon.status_code == 303 and "/login" in ssr_anon.headers["location"]

    # Forbidden roles (FIN, ADM -> 403)
    for forbidden_user in ("fin_test", "adm_test"):
        _login(client, forbidden_user)
        assert client.get("/api/v1/warehouse/inventory").status_code == 403
        assert client.get(f"/api/v1/warehouse/inventory/{lot_code}").status_code == 403
        assert client.get("/warehouse-inventory", follow_redirects=False).status_code == 403
        assert client.get(f"/warehouse-inventory/{lot_code}", follow_redirects=False).status_code == 403

    # Allowed roles (WHS, DSP, SAL, MGR -> 200)
    for allowed_user in ("whs_test", "dsp_test", "sal_test", "mgr_test"):
        _login(client, allowed_user)
        assert client.get("/api/v1/warehouse/inventory", params={"lot_code": lot_code}).status_code == 200
        det_res = client.get(f"/api/v1/warehouse/inventory/{lot_code}")
        assert det_res.status_code == 200
        payload_text = det_res.text
        # Least privilege: never expose order locked_amount_vnd or customer tax_code/email/phone in inventory payload
        assert "locked_amount_vnd" not in payload_text
        assert '"tax_code"' not in payload_text
        assert '"email"' not in payload_text
        assert client.get("/warehouse-inventory").status_code == 200
        assert client.get(f"/warehouse-inventory/{lot_code}").status_code == 200

    # WHS scope boundary: WHS still gets 403 on broad customer directory /sales/customers
    _login(client, "whs_test")
    assert client.get("/sales/customers", follow_redirects=False).status_code == 403
