from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from src.models.service_order import ServiceOrder
from src.models.warehouse_lot import WarehouseLot

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _login_ssr(client: TestClient, username: str) -> None:
    res = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def _prepare_lot_for_adjustment_ssr(
    client: TestClient, db_session, cancellation_order_factory, *, inbound_qty: int = 100, outbound_qty: int = 80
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
    t_in = (datetime.now(HCM_TZ) + timedelta(hours=1)).isoformat()
    t_out = (datetime.now(HCM_TZ) + timedelta(hours=48)).isoformat()
    lot = client.post(
        "/api/v1/warehouse/lots",
        json={
            "order_code": order_row.order_code,
            "customer_id": order_row.customer_id,
            "expected_inbound_time": t_in,
            "expected_outbound_time": t_out,
            "lines": [
                {
                    "item_code": "SKU-ADJ-SSR",
                    "item_description": "Hàng SSR WHS-05",
                    "counting_unit": "Kiện",
                    "planned_quantity": inbound_qty,
                }
            ],
            "idempotency_key": f"ssr-adj-lot-{order_row.order_code}",
        },
    ).json()["data"]
    lot_line_id = lot["lines"][0]["id"]

    t_in_past = (datetime.now(HCM_TZ) - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S")
    inb = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts",
        json={
            "received_at": t_in_past,
            "handover_person": "Tài xế Nhập SSR",
            "cargo_condition": "Nguyên kiện",
            "lines": [{"warehouse_lot_line_id": lot_line_id, "received_quantity": inbound_qty}],
        },
    ).json()["data"]
    client.post(
        f"/api/v1/warehouse/inbound-receipts/{inb['receipt_code']}/confirm",
        json={"version": inb["version"]},
    )

    t_out_past = (datetime.now(HCM_TZ) - timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%S")
    outb = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/outbound-receipts",
        json={
            "issued_at": t_out_past,
            "recipient_name": "Kho đích Q7",
            "destination_unit": "Q7",
            "lines": [{"warehouse_lot_line_id": lot_line_id, "issued_quantity": outbound_qty}],
        },
    ).json()["data"]
    client.post(
        f"/api/v1/warehouse/outbound-receipts/{outb['receipt_code']}/confirm",
        json={"version": outb["version"]},
    )
    return order_row, lot, inb, outb


def test_us1_ssr_adjustment_form_validation_retain_and_multipart_submit(
    client: TestClient, db_session, cancellation_order_factory
):
    """T009: SSR form đề nghị điều chỉnh giữ giá trị khi 400 (BR-12), tải tệp hợp lệ & chuyển trang chi tiết."""
    _, lot, inb, outb = _prepare_lot_for_adjustment_ssr(
        client, db_session, cancellation_order_factory, inbound_qty=100, outbound_qty=80
    )
    lot_code = lot["lot_code"]
    inb_line_id = inb["lines"][0]["id"]
    out_line_id = outb["lines"][0]["id"]
    now_local = (datetime.now(HCM_TZ) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M")

    # 1. Open form
    form_page = client.get(f"/warehouse-lots/{lot_code}/adjustments/new")
    assert form_page.status_code == 200
    assert inb["receipt_code"] in form_page.text
    assert outb["receipt_code"] in form_page.text

    # 2. Submit invalid decrease 30 (> current stock 20) -> 400 keeps inputs
    bad_post = client.post(
        f"/warehouse-lots/{lot_code}/adjustments",
        data={
            "source_key": f"INBOUND_DECREASE:{inb['receipt_code']}:{inb_line_id}",
            "adjustment_quantity": "30",
            "requested_at": now_local,
            "reason": "Lý do giữ lại khi lỗi 400",
        },
        follow_redirects=False,
    )
    assert bad_post.status_code == 400
    assert "Lý do giữ lại khi lỗi 400" in bad_post.text
    assert 'value="30"' in bad_post.text

    # 3. Submit valid OUTBOUND_RETURN (5) with PDF evidence -> 303 redirect to detail
    ok_post = client.post(
        f"/warehouse-lots/{lot_code}/adjustments",
        data={
            "source_key": f"OUTBOUND_RETURN:{outb['receipt_code']}:{out_line_id}",
            "adjustment_quantity": "5",
            "requested_at": now_local,
            "reason": "Hoàn nhập 5 kiện xuất thừa qua SSR",
        },
        files={"evidence_file": ("ssr_adj.pdf", b"%PDF-1.4\n%SSR PDF", "application/pdf")},
        follow_redirects=False,
    )
    assert ok_post.status_code == 303
    loc = ok_post.headers["location"]
    assert "/warehouse-adjustments/ADJ-" in loc

    # 4. List queue SSR shows newly created PENDING proposal
    queue = client.get("/warehouse-adjustments", params={"lot_code": lot_code})
    assert queue.status_code == 200
    assert "Hoàn nhập 5 kiện xuất thừa qua SSR" in queue.text
    assert "PENDING" in queue.text


def test_us2_ssr_mgr_approval_queue_and_reject_validation(
    client: TestClient, db_session, cancellation_order_factory
):
    """T015: SSR MGR xem hàng đợi, kiểm tra lỗi thiếu lý do từ chối (400) & duyệt POSTED cộng tồn."""
    _, lot, inb, outb = _prepare_lot_for_adjustment_ssr(
        client, db_session, cancellation_order_factory, inbound_qty=100, outbound_qty=80
    )
    lot_code = lot["lot_code"]
    inb_line_id = inb["lines"][0]["id"]
    out_line_id = outb["lines"][0]["id"]
    now_local = (datetime.now(HCM_TZ) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M")

    # WHS creates OUTBOUND_RETURN (5) and INBOUND_DECREASE (10)
    r1 = client.post(
        f"/warehouse-lots/{lot_code}/adjustments",
        data={
            "source_key": f"OUTBOUND_RETURN:{outb['receipt_code']}:{out_line_id}",
            "adjustment_quantity": "5",
            "requested_at": now_local,
            "reason": "Hoàn nhập 5 kiện SSR US2",
        },
        follow_redirects=False,
    )
    adj1_code = r1.headers["location"].split("/warehouse-adjustments/")[1].split("?")[0]

    r2 = client.post(
        f"/warehouse-lots/{lot_code}/adjustments",
        data={
            "source_key": f"INBOUND_DECREASE:{inb['receipt_code']}:{inb_line_id}",
            "adjustment_quantity": "10",
            "requested_at": now_local,
            "reason": "Giảm nhập 10 kiện SSR US2",
        },
        follow_redirects=False,
    )
    adj2_code = r2.headers["location"].split("/warehouse-adjustments/")[1].split("?")[0]

    # Switch to MGR
    _login_ssr(client, "mgr_test")
    detail1 = client.get(f"/warehouse-adjustments/{adj1_code}")
    assert detail1.status_code == 200
    assert "Chấp Nhận &amp; Cập Nhật Tồn Kho" in detail1.text

    # Reject adj2 without mandatory note -> 400 preserves note text
    bad_rej = client.post(
        f"/warehouse-adjustments/{adj2_code}/reject",
        data={"version": "1", "decision_note": "no"},
        follow_redirects=False,
    )
    assert bad_rej.status_code == 400
    assert 'value="no"' in bad_rej.text

    # Approve adj1 -> 303 redirect, status POSTED, lot inventory shows 25 Kiện
    ok_app = client.post(
        f"/warehouse-adjustments/{adj1_code}/approve",
        data={"version": "1", "decision_note": "MGR duyệt hợp lệ"},
        follow_redirects=False,
    )
    assert ok_app.status_code == 303
    after = client.get(f"/warehouse-adjustments/{adj1_code}")
    assert after.status_code == 200
    assert "POSTED" in after.text
    assert "MGR duyệt hợp lệ" in after.text


def test_us3_whs04_ledger_reconciliation_and_pub04_zero_leak(
    client: TestClient, db_session, cancellation_order_factory
):
    """T020: Hợp nhất ADJUSTMENT vào sổ chứng từ WHS-04, banner chờ duyệt WHS-06 & cô lập PUB-04 BR-18."""
    from src.models.service_request import ServiceRequest

    order_row, lot, inb, outb = _prepare_lot_for_adjustment_ssr(
        client, db_session, cancellation_order_factory, inbound_qty=100, outbound_qty=80
    )
    lot_code = lot["lot_code"]
    out_line_id = outb["lines"][0]["id"]
    now_local = (datetime.now(HCM_TZ) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M")

    # 1. WHS creates PENDING OUTBOUND_RETURN (5) -> verify lot detail shows pending warning for WHS-06
    r1 = client.post(
        f"/warehouse-lots/{lot_code}/adjustments",
        data={
            "source_key": f"OUTBOUND_RETURN:{outb['receipt_code']}:{out_line_id}",
            "adjustment_quantity": "5",
            "requested_at": now_local,
            "reason": "Secret Internal Adjustment Reason BR-18",
        },
        follow_redirects=False,
    )
    adj_code = r1.headers["location"].split("/warehouse-adjustments/")[1].split("?")[0]
    lot_page_pending = client.get(f"/warehouse-lots/{lot_code}")
    assert lot_page_pending.status_code == 200
    assert adj_code in lot_page_pending.text
    assert "PENDING" in lot_page_pending.text

    # 2. MGR approves -> stock becomes 25, WHS-04 ledger shows GRN + GIN + ADJ
    _login_ssr(client, "mgr_test")
    assert (
        client.post(
            f"/warehouse-adjustments/{adj_code}/approve",
            data={"version": "1", "decision_note": "Approved for WHS-04 ledger"},
            follow_redirects=False,
        ).status_code
        == 303
    )

    inv_api = client.get(f"/api/v1/warehouse/inventory/{lot_code}")
    assert inv_api.status_code == 200
    inv_data = inv_api.json()["data"]
    assert inv_data["lines"][0]["current_stock_quantity"] == 25
    assert inv_data["lines"][0]["total_received_quantity"] == 100
    assert inv_data["lines"][0]["total_issued_quantity"] == 75

    ledger = {d["receipt_code"]: d for d in inv_data["document_ledger"]}
    assert adj_code in ledger
    assert ledger[adj_code]["doc_type"] == "ADJUSTMENT"
    assert ledger[adj_code]["status"] == "POSTED"
    assert ledger[adj_code]["source_receipt_code"] == outb["receipt_code"]
    assert ledger[adj_code]["stock_delta_display"] == "+5"

    inv_ssr = client.get(f"/warehouse-inventory/{lot_code}")
    assert inv_ssr.status_code == 200
    assert adj_code in inv_ssr.text
    assert "ĐIỀU CHỈNH" in inv_ssr.text
    assert "+5" in inv_ssr.text

    # 3. PUB-04 must NOT leak ADJ code, adjustment reason or MGR note
    req_row = db_session.get(ServiceRequest, order_row.service_request_id)
    assert req_row is not None
    _login_ssr(client, "sal_test")
    token = client.post(
        f"/api/v1/sales/requests/{req_row.request_code}/token/reissue",
        json={"reason": "Test PUB-04 isolation WHS-05"},
    ).json()["data"]["lookup_token"]

    client.get("/logout", follow_redirects=False)
    pub_api = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": req_row.request_code, "lookup_token": token},
    )
    assert pub_api.status_code == 200
    for forbidden in (adj_code, "Secret Internal Adjustment Reason", "Approved for WHS-04 ledger"):
        assert forbidden not in pub_api.text

    pub_ssr = client.post(
        "/lookup",
        data={"lookup_code": req_row.request_code, "lookup_token": token},
    )
    assert pub_ssr.status_code == 200
    for forbidden in (adj_code, "Secret Internal Adjustment Reason", "Approved for WHS-04 ledger"):
        assert forbidden not in pub_ssr.text
