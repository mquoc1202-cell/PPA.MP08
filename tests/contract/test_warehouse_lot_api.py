from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from fastapi.testclient import TestClient

from src.models.service_order import ServiceOrder
from src.models.warehouse_lot import WarehouseLot

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _login(client: TestClient, username: str) -> None:
    res = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def _make_unlinked_whs_order(db_session, cancellation_order_factory) -> ServiceOrder:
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
    return order_row


def test_warehouse_lot_api_us1_create_1_to_1_replay_and_validation(
    client: TestClient, db_session, cancellation_order_factory
):
    order_row = _make_unlinked_whs_order(db_session, cancellation_order_factory)
    rental_order = cancellation_order_factory("RENTAL", with_booking=False)

    _login(client, "whs_test")

    # 1. Wrong customer_id -> 400
    bad_cust = client.post(
        "/api/v1/warehouse/lots",
        json={
            "order_code": order_row.order_code,
            "customer_id": order_row.customer_id + 100,
            "lines": [
                {
                    "item_code": "SKU-01",
                    "item_description": "Hàng điện tử",
                    "counting_unit": "Kiện",
                    "planned_quantity": 30,
                }
            ],
        },
    )
    assert bad_cust.status_code == 400

    # 2. Wrong service type -> 400
    bad_type = client.post(
        "/api/v1/warehouse/lots",
        json={
            "order_code": rental_order.order_code,
            "lines": [
                {
                    "item_code": "SKU-02",
                    "item_description": "Hàng sai loại đơn",
                    "counting_unit": "Kiện",
                    "planned_quantity": 10,
                }
            ],
        },
    )
    assert bad_type.status_code == 400

    # 3. Missing order -> 404
    not_found = client.post(
        "/api/v1/warehouse/lots",
        json={
            "order_code": "ORD-NONE-0001",
            "lines": [
                {
                    "item_code": "SKU-03",
                    "item_description": "Hàng không thấy đơn",
                    "counting_unit": "Kiện",
                    "planned_quantity": 10,
                }
            ],
        },
    )
    assert not_found.status_code == 404

    # 4. Valid 1-1 creation -> 201, stock=0, storage_requirements saved
    t_in = (datetime.now(HCM_TZ) + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S")
    t_out = (datetime.now(HCM_TZ) + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%S")
    ok = client.post(
        "/api/v1/warehouse/lots",
        json={
            "order_code": order_row.order_code,
            "expected_inbound_time": t_in,
            "expected_outbound_time": t_out,
            "storage_requirements": "Bảo quản nơi thoáng mát, không xếp chồng quá 3 lớp.",
            "handling_notes": "Xe tải 3.5T dỡ tại cửa kho B.",
            "lines": [
                {
                    "item_code": "sku-api-01",
                    "item_description": "Thùng thiết bị mạng",
                    "counting_unit": "Kiện",
                    "planned_quantity": 40,
                }
            ],
            "idempotency_key": "api-whs01-1",
        },
    )
    assert ok.status_code == 201
    body = ok.json()
    assert body["data"]["status"] == "WAITING_RECEIPT"
    assert body["data"]["lines"][0]["item_code"] == "SKU-API-01"
    assert body["data"]["lines"][0]["current_stock_quantity"] == 0
    assert body["meta"]["idempotent_replay"] is False

    # 5. Repeat create -> 200 idempotent_replay=True, same lot_code
    rep = client.post(
        "/api/v1/warehouse/lots",
        json={
            "order_code": order_row.order_code,
            "lines": [
                {
                    "item_code": "SKU-API-02",
                    "item_description": "Thử lặp lại",
                    "counting_unit": "Kiện",
                    "planned_quantity": 5,
                }
            ],
            "idempotency_key": "api-whs01-2",
        },
    )
    assert rep.status_code == 200
    assert rep.json()["meta"]["idempotent_replay"] is True
    assert rep.json()["data"]["lot_code"] == body["data"]["lot_code"]


def test_warehouse_lot_api_us2_lines_storage_lock_and_unit_totals(
    client: TestClient, db_session, cancellation_order_factory
):
    from src.models.warehouse_lot import WarehouseLotLine

    order_row = _make_unlinked_whs_order(db_session, cancellation_order_factory)
    _login(client, "whs_test")

    cr = client.post(
        "/api/v1/warehouse/lots",
        json={
            "order_code": order_row.order_code,
            "lines": [
                {
                    "item_code": "SKU-A1",
                    "item_description": "Hàng A ban đầu",
                    "counting_unit": "Kiện",
                    "planned_quantity": 20,
                }
            ],
        },
    ).json()["data"]
    lot_code = cr["lot_code"]
    line_id = cr["lines"][0]["id"]

    # Update storage requirements
    upd = client.patch(
        f"/api/v1/warehouse/lots/{lot_code}",
        json={
            "storage_requirements": "Nhiệt độ <= 25C, khô ráo.",
            "handling_notes": "Xe nâng 2 tấn dỡ hàng.",
            "version": cr["version"],
        },
    )
    assert upd.status_code == 200
    assert upd.json()["data"]["storage_requirements"] == "Nhiệt độ <= 25C, khô ráo."
    ver = upd.json()["data"]["version"]

    # Pre-transaction line edit + add second line with different counting_unit (Pallet)
    ed = client.patch(
        f"/api/v1/warehouse/lots/{lot_code}/lines/{line_id}",
        json={"item_code": "SKU-A1-NEW", "planned_quantity": 30, "version": ver},
    )
    assert ed.status_code == 200
    assert ed.json()["data"]["lines"][0]["item_code"] == "SKU-A1-NEW"
    ver = ed.json()["data"]["version"]

    ad = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/lines",
        json={
            "item_code": "SKU-B1",
            "item_description": "Máy đóng pallet",
            "counting_unit": "Pallet",
            "planned_quantity": 4,
            "version": ver,
        },
    )
    assert ad.status_code == 201
    unit_map = {u["counting_unit"]: u for u in ad.json()["data"]["unit_totals"]}
    assert set(unit_map.keys()) == {"Kiện", "Pallet"}
    assert unit_map["Kiện"]["total_planned_quantity"] == 30
    assert unit_map["Pallet"]["total_planned_quantity"] == 4
    ver = ad.json()["data"]["version"]

    # Mark line_id as having transactions -> changing item_code or counting_unit returns 400
    line_row = db_session.get(WarehouseLotLine, line_id)
    line_row.has_transactions = True
    db_session.commit()

    locked_res = client.patch(
        f"/api/v1/warehouse/lots/{lot_code}/lines/{line_id}",
        json={"item_code": "SKU-ILLEGAL", "counting_unit": "Bao", "version": ver},
    )
    assert locked_res.status_code == 400

    # Adding NEW line remains allowed -> 201
    new_line = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/lines",
        json={
            "item_code": "SKU-C1",
            "item_description": "Hàng bổ sung sau giao dịch",
            "counting_unit": "Thùng",
            "planned_quantity": 12,
            "version": ver,
        },
    )
    assert new_line.status_code == 201


def test_warehouse_lot_api_us3_list_detail_and_full_rbac_matrix(
    client: TestClient, db_session, cancellation_order_factory
):
    order_row = _make_unlinked_whs_order(db_session, cancellation_order_factory)
    _login(client, "whs_test")

    lot = client.post(
        "/api/v1/warehouse/lots",
        json={
            "order_code": order_row.order_code,
            "storage_requirements": "Yêu cầu API US3",
            "lines": [
                {
                    "item_code": "SKU-R3",
                    "item_description": "Hàng API RBAC",
                    "counting_unit": "Kiện",
                    "planned_quantity": 10,
                }
            ],
        },
    ).json()["data"]
    lot_code = lot["lot_code"]
    line_id = lot["lines"][0]["id"]

    # Read endpoints succeed for WHS/SAL/MGR
    for reader in ("whs_test", "sal_test", "mgr_test"):
        _login(client, reader)
        assert client.get("/api/v1/warehouse/orders-pending").status_code == 200
        res_list = client.get(f"/api/v1/warehouse/lots?search={lot_code}&status=WAITING_RECEIPT")
        assert res_list.status_code == 200
        assert res_list.json()["meta"]["total"] == 1
        assert client.get(f"/api/v1/warehouse/lots/{lot_code}").status_code == 200

    # Write endpoints -> 403 for SAL/MGR/DSP/FIN/ADM; 403 read too for DSP/FIN/ADM
    for ro in ("sal_test", "mgr_test", "dsp_test", "fin_test", "adm_test"):
        _login(client, ro)
        assert client.post(
            "/api/v1/warehouse/lots",
            json={
                "order_code": order_row.order_code,
                "lines": [{"item_code": "X", "item_description": "XX", "counting_unit": "Kiện", "planned_quantity": 1}],
            },
        ).status_code == 403
        assert client.patch(
            f"/api/v1/warehouse/lots/{lot_code}",
            json={"storage_requirements": "Hack", "version": 1},
        ).status_code == 403
        assert client.post(
            f"/api/v1/warehouse/lots/{lot_code}/lines",
            json={"item_code": "XX", "item_description": "XX", "counting_unit": "Kiện", "planned_quantity": 1},
        ).status_code == 403
        assert client.patch(
            f"/api/v1/warehouse/lots/{lot_code}/lines/{line_id}",
            json={"planned_quantity": 99, "version": 1},
        ).status_code == 403

    for denied in ("dsp_test", "fin_test", "adm_test"):
        _login(client, denied)
        assert client.get("/api/v1/warehouse/orders-pending").status_code == 403
        assert client.get("/api/v1/warehouse/lots").status_code == 403
        assert client.get(f"/api/v1/warehouse/lots/{lot_code}").status_code == 403

    # Anon -> 401
    client.get("/logout", follow_redirects=False)
    assert client.get("/api/v1/warehouse/lots").status_code == 401
    assert client.post("/api/v1/warehouse/lots", json={"order_code": order_row.order_code, "lines": []}).status_code in (401, 403)


# ---------------------------------------------------------------------------
# WHS-06 US1: Completion API Contract Tests
# ---------------------------------------------------------------------------

def _api_setup_zero_stock_in_storage_lot(client: TestClient, db_session, cancellation_order_factory, *, qty: int = 50, outbound_qty: int = 50):
    order_row = _make_unlinked_whs_order(db_session, cancellation_order_factory)
    _login(client, "whs_test")

    t_in = (datetime.now(HCM_TZ) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S")
    t_out = (datetime.now(HCM_TZ) + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%S")
    cr = client.post(
        "/api/v1/warehouse/lots",
        json={
            "order_code": order_row.order_code,
            "expected_inbound_time": t_in,
            "expected_outbound_time": t_out,
            "lines": [
                {
                    "item_code": "SKU-API-CLOSE",
                    "item_description": "Hàng kiểm tra đóng lô API",
                    "counting_unit": "Kiện",
                    "planned_quantity": qty,
                }
            ],
        },
    ).json()["data"]
    lot_code = cr["lot_code"]
    line_id = cr["lines"][0]["id"]

    rec_dt = (datetime.now(HCM_TZ) - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S")
    inb_draft = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/inbound-receipts",
        json={
            "received_at": rec_dt,
            "handover_person": "Tài xế API",
            "cargo_condition": "Nguyên vẹn",
            "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": qty}],
        },
    ).json()["data"]
    client.post(
        f"/api/v1/warehouse/inbound-receipts/{inb_draft['receipt_code']}/confirm",
        json={"version": inb_draft["version"]},
    )

    if outbound_qty > 0:
        iss_dt = (datetime.now(HCM_TZ) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S")
        out_draft = client.post(
            f"/api/v1/warehouse/lots/{lot_code}/outbound-receipts",
            json={
                "issued_at": iss_dt,
                "recipient_name": "Người nhận API",
                "destination_unit": "Kho đích API",
                "lines": [{"warehouse_lot_line_id": line_id, "issued_quantity": outbound_qty}],
            },
        ).json()["data"]
        client.post(
            f"/api/v1/warehouse/outbound-receipts/{out_draft['receipt_code']}/confirm",
            json={"version": out_draft["version"]},
        )

    detail = client.get(f"/api/v1/warehouse/lots/{lot_code}").json()["data"]
    return detail, order_row


def test_get_completion_readiness_all_clear(
    client: TestClient, db_session, cancellation_order_factory
):
    detail, order_row = _api_setup_zero_stock_in_storage_lot(
        client, db_session, cancellation_order_factory
    )
    res = client.get(f"/api/v1/warehouse/lots/{detail['lot_code']}/completion-readiness")
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["can_complete"] is True
    assert data["lot_status"] == "IN_STORAGE"
    assert data["order_code"] == order_row.order_code
    assert data["lines_with_stock"] == []
    assert data["open_draft_inbound_codes"] == []
    assert data["open_draft_outbound_codes"] == []
    assert data["pending_adjustment_codes"] == []
    assert data["pending_surcharge_codes"] == []


def test_post_complete_lot_success_and_idempotent_replay(
    client: TestClient, db_session, cancellation_order_factory
):
    detail, order_row = _api_setup_zero_stock_in_storage_lot(
        client, db_session, cancellation_order_factory
    )
    lot_code = detail["lot_code"]

    res = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/complete",
        json={
            "version": detail["version"],
            "no_more_inbound_confirmed": True,
            "completion_note": "Đóng lô qua API thành công.",
            "idempotency_key": "api-close-key-01",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["data"]["status"] == "COMPLETED"
    assert body["data"]["completed_by_username"] == "whs_test"
    assert body["data"]["completed_at_display"] is not None
    assert body["data"]["completion_note"] == "Đóng lô qua API thành công."
    assert body["meta"]["idempotent_replay"] is False

    # Replay same key
    rep = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/complete",
        json={
            "version": detail["version"],
            "no_more_inbound_confirmed": True,
            "completion_note": "Gửi lặp",
            "idempotency_key": "api-close-key-01",
        },
    )
    assert rep.status_code == 200
    assert rep.json()["meta"]["idempotent_replay"] is True
    assert rep.json()["data"]["status"] == "COMPLETED"


def test_post_complete_lot_version_conflict(
    client: TestClient, db_session, cancellation_order_factory
):
    detail, _ = _api_setup_zero_stock_in_storage_lot(
        client, db_session, cancellation_order_factory
    )
    res = client.post(
        f"/api/v1/warehouse/lots/{detail['lot_code']}/complete",
        json={
            "version": detail["version"] + 99,
            "no_more_inbound_confirmed": True,
            "idempotency_key": "api-close-stale-ver",
        },
    )
    assert res.status_code == 409


def test_post_complete_lot_forbidden_non_whs(
    client: TestClient, db_session, cancellation_order_factory
):
    detail, _ = _api_setup_zero_stock_in_storage_lot(
        client, db_session, cancellation_order_factory
    )
    for role_user in ("mgr_test", "sal_test", "dsp_test", "fin_test", "adm_test"):
        _login(client, role_user)
        res = client.post(
            f"/api/v1/warehouse/lots/{detail['lot_code']}/complete",
            json={
                "version": detail["version"],
                "no_more_inbound_confirmed": True,
            },
        )
        assert res.status_code == 403


# ---------------------------------------------------------------------------
# WHS-06 US2 & US3: API Blocking & RBAC / History Tests
# ---------------------------------------------------------------------------

def test_readiness_and_complete_blocked_by_stock_drafts_and_waiting_receipt(
    client: TestClient, db_session, cancellation_order_factory
):
    # 1. Stock remaining > 0 -> can_complete=False, lines_with_stock populated
    detail_stock, _ = _api_setup_zero_stock_in_storage_lot(
        client, db_session, cancellation_order_factory, qty=60, outbound_qty=20
    )
    r_stock = client.get(f"/api/v1/warehouse/lots/{detail_stock['lot_code']}/completion-readiness")
    assert r_stock.status_code == 200
    assert r_stock.json()["data"]["can_complete"] is False
    assert len(r_stock.json()["data"]["lines_with_stock"]) == 1
    assert r_stock.json()["data"]["lines_with_stock"][0]["current_stock_quantity"] == 40

    c_stock = client.post(
        f"/api/v1/warehouse/lots/{detail_stock['lot_code']}/complete",
        json={"version": detail_stock["version"], "no_more_inbound_confirmed": True},
    )
    assert c_stock.status_code == 400

    # 2. Zero stock with DRAFT inbound & DRAFT outbound -> listed in readiness, 400 on complete
    detail_zero, _ = _api_setup_zero_stock_in_storage_lot(
        client, db_session, cancellation_order_factory, qty=30, outbound_qty=30
    )
    lot_code = detail_zero["lot_code"]
    line_id = detail_zero["lines"][0]["id"]
    rec_dt = (datetime.now(HCM_TZ) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S")
    inb = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/inbound-receipts",
        json={
            "received_at": rec_dt,
            "handover_person": "Draft API",
            "cargo_condition": "Nguyên vẹn",
            "has_discrepancy": True,
            "discrepancy_reason": "Nhập bổ sung kiểm tra draft API",
            "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": 5}],
        },
    ).json()["data"]
    out = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/outbound-receipts",
        json={
            "issued_at": rec_dt,
            "recipient_name": "Draft Out API",
            "destination_unit": "Kho API",
            "lines": [{"warehouse_lot_line_id": line_id, "issued_quantity": 2}],
        },
    ).json()["data"]

    r_draft = client.get(f"/api/v1/warehouse/lots/{lot_code}/completion-readiness").json()["data"]
    assert r_draft["can_complete"] is False
    assert inb["receipt_code"] in r_draft["open_draft_inbound_codes"]
    assert out["receipt_code"] in r_draft["open_draft_outbound_codes"]

    latest = client.get(f"/api/v1/warehouse/lots/{lot_code}").json()["data"]
    assert (
        client.post(
            f"/api/v1/warehouse/lots/{lot_code}/complete",
            json={"version": latest["version"], "no_more_inbound_confirmed": True},
        ).status_code
        == 400
    )

    # 3. WAITING_RECEIPT lot -> 400 on complete
    ord_wait = _make_unlinked_whs_order(db_session, cancellation_order_factory)
    lot_wait = client.post(
        "/api/v1/warehouse/lots",
        json={
            "order_code": ord_wait.order_code,
            "lines": [
                {
                    "item_code": "SKU-WAIT",
                    "item_description": "Chờ nhập",
                    "counting_unit": "Kiện",
                    "planned_quantity": 10,
                }
            ],
        },
    ).json()["data"]
    assert (
        client.post(
            f"/api/v1/warehouse/lots/{lot_wait['lot_code']}/complete",
            json={"version": lot_wait["version"], "no_more_inbound_confirmed": True},
        ).status_code
        == 400
    )


def test_completed_lot_read_roles_unauthenticated_and_close_page_rbac(
    client: TestClient, db_session, cancellation_order_factory
):
    detail, _ = _api_setup_zero_stock_in_storage_lot(
        client, db_session, cancellation_order_factory
    )
    lot_code = detail["lot_code"]

    # Complete as WHS
    res = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/complete",
        json={
            "version": detail["version"],
            "no_more_inbound_confirmed": True,
            "completion_note": "Ghi chú đóng nội bộ WHS",
            "idempotency_key": "api-rbac-close",
        },
    )
    assert res.status_code == 200

    # WHS, MGR, SAL can read completed lot detail & readiness; DSP blocked (403)
    for reader in ("whs_test", "mgr_test", "sal_test"):
        _login(client, reader)
        det = client.get(f"/api/v1/warehouse/lots/{lot_code}")
        assert det.status_code == 200
        assert det.json()["data"]["status"] == "COMPLETED"
        assert det.json()["data"]["completed_by_username"] == "whs_test"
        rd = client.get(f"/api/v1/warehouse/lots/{lot_code}/completion-readiness")
        assert rd.status_code == 200
        assert rd.json()["data"]["can_complete"] is False

    _login(client, "dsp_test")
    assert client.get(f"/api/v1/warehouse/lots/{lot_code}").status_code == 403
    assert client.get(f"/api/v1/warehouse/lots/{lot_code}/completion-readiness").status_code == 403

    # Non-WHS denied /close SSR page -> 403
    for non_whs in ("mgr_test", "sal_test", "dsp_test", "fin_test", "adm_test"):
        _login(client, non_whs)
        assert client.get(f"/warehouse-lots/{lot_code}/close", follow_redirects=False).status_code == 403

    # Unauthenticated -> 401 on API, 303/401 on SSR
    client.get("/logout", follow_redirects=False)
    assert client.post(
        f"/api/v1/warehouse/lots/{lot_code}/complete",
        json={"version": 1, "no_more_inbound_confirmed": True},
    ).status_code in (401, 403)
    ssr_anon = client.get(f"/warehouse-lots/{lot_code}/close", follow_redirects=False)
    assert ssr_anon.status_code in (303, 307, 401, 403)
