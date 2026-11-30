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


def _prepare_lot_via_api(client: TestClient, db_session, cancellation_order_factory):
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
    res = client.post(
        "/api/v1/warehouse/lots",
        json={
            "order_code": order_row.order_code,
            "customer_id": order_row.customer_id,
            "expected_inbound_time": t_in,
            "expected_outbound_time": t_out,
            "lines": [
                {
                    "item_code": "SKU-API-01",
                    "item_description": "Kiện hàng mẫu API",
                    "counting_unit": "Kiện",
                    "planned_quantity": 20,
                }
            ],
            "idempotency_key": f"api-lot-{order_row.order_code}",
        },
    )
    assert res.status_code == 201
    return order_row, res.json()["data"]


def test_us1_inbound_receipt_api_create_confirm_replay_and_validation(
    client: TestClient, db_session, cancellation_order_factory
):
    order_row, lot = _prepare_lot_via_api(client, db_session, cancellation_order_factory)
    line_id = lot["lines"][0]["id"]
    now_past = (datetime.now(HCM_TZ) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S")

    # 1. Invalid quantity 0 -> 422/400, zero receipts saved
    bad_qty = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts",
        json={
            "received_at": now_past,
            "handover_person": "Tài xế A",
            "cargo_condition": "Nguyên đai kiện",
            "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": 0}],
        },
    )
    assert bad_qty.status_code in (400, 422)

    # 2. Missing lot -> 404
    missing = client.post(
        "/api/v1/warehouse/lots/LOT-NOT-FOUND/inbound-receipts",
        json={
            "received_at": now_past,
            "handover_person": "Tài xế A",
            "cargo_condition": "Nguyên đai kiện",
            "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": 5}],
        },
    )
    assert missing.status_code == 404

    # 3. Create valid DRAFT -> 201
    created = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts",
        json={
            "received_at": now_past,
            "handover_person": "Tài xế Bình",
            "cargo_condition": "Nguyên vẹn",
            "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": 12}],
        },
    )
    assert created.status_code == 201
    rec = created.json()["data"]
    assert rec["status"] == "DRAFT"
    assert rec["receipt_code"].startswith("GRN-")

    # 4. List & detail before confirm: stock still 0
    lst = client.get(f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts")
    assert lst.status_code == 200
    assert lst.json()["meta"]["total"] == 1
    lot_check = client.get(f"/api/v1/warehouse/lots/{lot['lot_code']}").json()["data"]
    assert lot_check["lines"][0]["current_stock_quantity"] == 0
    assert lot_check["open_draft_receipt_count"] == 1

    # 5. Confirm POSTED -> 200, stock=12, lot=IN_STORAGE, order=IN_PROGRESS
    conf = client.post(
        f"/api/v1/warehouse/inbound-receipts/{rec['receipt_code']}/confirm",
        json={"version": rec["version"], "idempotency_key": "api-conf-1"},
    )
    assert conf.status_code == 200
    assert conf.json()["data"]["status"] == "POSTED"
    assert conf.json()["meta"]["idempotent_replay"] is False

    # 6. Confirm repeat -> 200 idempotent replay, stock remains 12
    rep = client.post(
        f"/api/v1/warehouse/inbound-receipts/{rec['receipt_code']}/confirm",
        json={"version": rec["version"], "idempotency_key": "api-conf-1"},
    )
    assert rep.status_code == 200
    assert rep.json()["meta"]["idempotent_replay"] is True

    lot_after = client.get(f"/api/v1/warehouse/lots/{lot['lot_code']}").json()["data"]
    assert lot_after["status"] == WarehouseLotStatus.IN_STORAGE.value
    assert lot_after["order_status"] == ServiceOrderStatus.IN_PROGRESS.value
    assert lot_after["lines"][0]["current_stock_quantity"] == 12
    assert lot_after["lines"][0]["total_received_quantity"] == 12
    assert lot_after["open_draft_receipt_count"] == 0


def test_us2_inbound_receipt_api_edit_cancel_evidence_and_variance(
    client: TestClient, db_session, cancellation_order_factory
):
    order_row, lot = _prepare_lot_via_api(client, db_session, cancellation_order_factory)
    line_id = lot["lines"][0]["id"]  # planned=20
    now_past = (datetime.now(HCM_TZ) - timedelta(minutes=8)).strftime("%Y-%m-%dT%H:%M:%S")

    # 1. Batch 1 POSTED (15)
    c1 = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts",
        json={
            "received_at": now_past,
            "handover_person": "Tài xế 1",
            "cargo_condition": "Nguyên đai kiện",
            "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": 15}],
        },
    ).json()["data"]
    p1 = client.post(
        f"/api/v1/warehouse/inbound-receipts/{c1['receipt_code']}/confirm",
        json={"version": c1["version"]},
    ).json()["data"]

    # PUT & cancel on POSTED rejected -> 400 citing WHS-05
    bad_edit = client.put(
        f"/api/v1/warehouse/inbound-receipts/{p1['receipt_code']}",
        json={
            "received_at": now_past,
            "handover_person": "Sửa lậu",
            "cargo_condition": "Nguyên đai kiện",
            "version": p1["version"],
            "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": 10}],
        },
    )
    assert bad_edit.status_code == 400
    assert "WHS-05" in str(bad_edit.json())

    bad_cancel = client.post(
        f"/api/v1/warehouse/inbound-receipts/{p1['receipt_code']}/cancel",
        json={"version": p1["version"], "cancel_reason": "Hủy lậu"},
    )
    assert bad_cancel.status_code == 400
    assert "WHS-05" in str(bad_cancel.json())

    # 2. Batch 2 (10 units -> 15+10=25 > 20 planned) without reason -> 400
    no_reason = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts",
        json={
            "received_at": now_past,
            "handover_person": "Tài xế 2",
            "cargo_condition": "Dư hàng",
            "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": 10}],
        },
    )
    assert no_reason.status_code == 400

    # Valid DRAFT 2 -> PUT edit -> upload invalid/valid NFR-07 evidence
    d2 = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts",
        json={
            "received_at": now_past,
            "handover_person": "Tài xế 2",
            "cargo_condition": "Giao dư 5 kiện",
            "has_discrepancy": True,
            "discrepancy_reason": "Khách gửi thêm 5 kiện dự phòng",
            "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": 10}],
        },
    ).json()["data"]

    upd = client.put(
        f"/api/v1/warehouse/inbound-receipts/{d2['receipt_code']}",
        json={
            "received_at": now_past,
            "handover_person": "Tài xế 2 Updated",
            "cargo_condition": "Giao dư 5 kiện đã ký biên bản",
            "has_discrepancy": True,
            "discrepancy_reason": "Đã lập biên bản chênh lệch thực nhận +5 kiện",
            "version": d2["version"],
            "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": 10}],
        },
    )
    assert upd.status_code == 200
    upd_rec = upd.json()["data"]

    # Fake PDF magic bytes -> 400
    fake_pdf = client.post(
        f"/api/v1/warehouse/inbound-receipts/{d2['receipt_code']}/evidence",
        data={"version": str(upd_rec["version"])},
        files={"file": ("spoof.pdf", b"NOTAPDF_CONTENT", "application/pdf")},
    )
    assert fake_pdf.status_code == 400

    # Valid PNG magic bytes -> 200 & downloadable
    valid_png = b"\x89PNG\r\n\x1a\n" + b"0" * 64
    ok_ev = client.post(
        f"/api/v1/warehouse/inbound-receipts/{d2['receipt_code']}/evidence",
        data={"version": str(upd_rec["version"])},
        files={"file": ("bien_ban_lech.png", valid_png, "image/png")},
    )
    assert ok_ev.status_code == 200
    ev_rec = ok_ev.json()["data"]
    assert ev_rec["has_evidence"] is True

    dl = client.get(f"/api/v1/warehouse/inbound-receipts/{d2['receipt_code']}/evidence")
    assert dl.status_code == 200
    assert dl.content == valid_png

    # 3. Create 3rd DRAFT & cancel it
    d3 = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts",
        json={
            "received_at": now_past,
            "handover_person": "Xe 3",
            "cargo_condition": "Hỏng nhẹ",
            "has_discrepancy": True,
            "discrepancy_reason": "Sẽ hủy phiếu nháp này",
            "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": 2}],
        },
    ).json()["data"]
    can3 = client.post(
        f"/api/v1/warehouse/inbound-receipts/{d3['receipt_code']}/cancel",
        json={"version": d3["version"], "cancel_reason": "Hủy nháp đúng quy trình"},
    )
    assert can3.status_code == 200
    assert can3.json()["data"]["status"] == "CANCELLED"


def test_us3_inbound_receipt_api_full_rbac_matrix(
    client: TestClient, db_session, cancellation_order_factory
):
    order_row, lot = _prepare_lot_via_api(client, db_session, cancellation_order_factory)
    line_id = lot["lines"][0]["id"]
    now_past = (datetime.now(HCM_TZ) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S")

    d1 = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts",
        json={
            "received_at": now_past,
            "handover_person": "Tài xế RBAC",
            "cargo_condition": "Nguyên kiện",
            "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": 5}],
        },
    ).json()["data"]
    valid_png = b"\x89PNG\r\n\x1a\n" + b"1" * 32
    client.post(
        f"/api/v1/warehouse/inbound-receipts/{d1['receipt_code']}/evidence",
        data={"version": str(d1["version"])},
        files={"file": ("rbac_test.png", valid_png, "image/png")},
    )

    # Read-only roles (SAL, MGR): GET allowed, all write ops 403
    for uname in ("sal_test", "mgr_test"):
        _login(client, uname)
        assert client.get(f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts").status_code == 200
        assert client.get(f"/api/v1/warehouse/inbound-receipts/{d1['receipt_code']}").status_code == 200
        assert client.get(f"/api/v1/warehouse/inbound-receipts/{d1['receipt_code']}/evidence").status_code == 200
        assert client.post(
            f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts",
            json={
                "received_at": now_past,
                "handover_person": "Trái quyền",
                "cargo_condition": "Nguyên",
                "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": 1}],
            },
        ).status_code == 403
        assert client.post(
            f"/api/v1/warehouse/inbound-receipts/{d1['receipt_code']}/confirm",
            json={"version": 2},
        ).status_code == 403
        assert client.post(
            f"/api/v1/warehouse/inbound-receipts/{d1['receipt_code']}/cancel",
            json={"version": 2},
        ).status_code == 403

    # Non-WHS-02 roles (DSP, FIN, ADM): 403 on both read and write
    for uname in ("dsp_test", "fin_test", "adm_test"):
        _login(client, uname)
        assert client.get(f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts").status_code == 403
        assert client.get(f"/api/v1/warehouse/inbound-receipts/{d1['receipt_code']}").status_code == 403
        assert client.get(f"/api/v1/warehouse/inbound-receipts/{d1['receipt_code']}/evidence").status_code == 403

    # Unauthenticated -> 401
    client.get("/logout", follow_redirects=False)
    assert client.get(f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts").status_code == 401
    assert client.get(f"/api/v1/warehouse/inbound-receipts/{d1['receipt_code']}/evidence").status_code == 401


