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


def _prepare_lot_for_adjustment_api(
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

    _login(client, "whs_test")
    t_in = (datetime.now(HCM_TZ) + timedelta(hours=1)).isoformat()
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
                    "item_code": "SKU-ADJ-API",
                    "item_description": "Hàng chuẩn API WHS-05",
                    "counting_unit": "Kiện",
                    "planned_quantity": inbound_qty,
                }
            ],
            "idempotency_key": f"api-adj-lot-{order_row.order_code}",
        },
    )
    assert lot_res.status_code == 201
    lot = lot_res.json()["data"]
    lot_line_id = lot["lines"][0]["id"]

    t_in_past = (datetime.now(HCM_TZ) - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S")
    inb = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/inbound-receipts",
        json={
            "received_at": t_in_past,
            "handover_person": "Tài xế Nhập API",
            "cargo_condition": "Nguyên kiện",
            "lines": [{"warehouse_lot_line_id": lot_line_id, "received_quantity": inbound_qty}],
        },
    ).json()["data"]
    assert (
        client.post(
            f"/api/v1/warehouse/inbound-receipts/{inb['receipt_code']}/confirm",
            json={"version": inb["version"]},
        ).status_code
        == 200
    )

    t_out_past = (datetime.now(HCM_TZ) - timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%S")
    outb = client.post(
        f"/api/v1/warehouse/lots/{lot['lot_code']}/outbound-receipts",
        json={
            "issued_at": t_out_past,
            "recipient_name": "Kho Q7",
            "destination_unit": "Q7",
            "lines": [{"warehouse_lot_line_id": lot_line_id, "issued_quantity": outbound_qty}],
        },
    ).json()["data"]
    assert (
        client.post(
            f"/api/v1/warehouse/outbound-receipts/{outb['receipt_code']}/confirm",
            json={"version": outb["version"]},
        ).status_code
        == 200
    )
    return order_row, lot, inb, outb


def test_us1_adjustment_proposal_sources_evidence_api_contracts(
    client: TestClient, db_session, cancellation_order_factory
):
    """T008: Contract API lập đề nghị PENDING, danh sách nguồn, upload/download evidence NFR-07 & BR-12 400."""
    _, lot, inb, outb = _prepare_lot_for_adjustment_api(
        client, db_session, cancellation_order_factory, inbound_qty=100, outbound_qty=80
    )
    lot_code = lot["lot_code"]
    inb_line_id = inb["lines"][0]["id"]
    out_line_id = outb["lines"][0]["id"]
    now_iso = (datetime.now(HCM_TZ) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S")

    # 1. Get selectable sources
    src_res = client.get(f"/api/v1/warehouse/lots/{lot_code}/adjustments/sources")
    assert src_res.status_code == 200
    sources = src_res.json()["data"]
    assert len(sources) == 2

    # 2. Over-stock inbound decrease (30 when stock=20) -> 400
    bad_dec = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/adjustments",
        json={
            "adjustment_type": "INBOUND_DECREASE",
            "source_receipt_code": inb["receipt_code"],
            "source_line_id": inb_line_id,
            "adjustment_quantity": 30,
            "requested_at": now_iso,
            "reason": "Giảm nhập vượt tồn",
        },
    )
    assert bad_dec.status_code == 400

    # 3. XSS reason -> 400/422
    bad_xss = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/adjustments",
        json={
            "adjustment_type": "OUTBOUND_RETURN",
            "source_receipt_code": outb["receipt_code"],
            "source_line_id": out_line_id,
            "adjustment_quantity": 5,
            "requested_at": now_iso,
            "reason": "<script>alert(1)</script>",
        },
    )
    assert bad_xss.status_code in (400, 422)

    # 4. Valid OUTBOUND_RETURN (5) -> 201 PENDING
    ok_res = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/adjustments",
        json={
            "adjustment_type": "OUTBOUND_RETURN",
            "source_receipt_code": outb["receipt_code"],
            "source_line_id": out_line_id,
            "adjustment_quantity": 5,
            "requested_at": now_iso,
            "reason": "Hoàn nhập 5 kiện do đếm nhầm lúc xuất",
        },
    )
    assert ok_res.status_code == 201
    adj = ok_res.json()["data"]
    adj_code = adj["adjustment_code"]
    assert adj["status"] == "PENDING"
    assert adj["adjustment_quantity"] == 5

    # 5. Upload PNG evidence -> 200; download evidence -> 200; invalid file -> 400
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"0" * 64
    bad_ev = client.post(
        f"/api/v1/warehouse/adjustments/{adj_code}/evidence",
        data={"version": str(adj["version"])},
        files={"evidence": ("virus.exe", b"MZ-bad", "application/octet-stream")},
    )
    assert bad_ev.status_code == 400

    up_ev = client.post(
        f"/api/v1/warehouse/adjustments/{adj_code}/evidence",
        data={"version": str(adj["version"])},
        files={"evidence": ("evidence.png", png_bytes, "image/png")},
    )
    assert up_ev.status_code == 200
    assert up_ev.json()["data"]["has_evidence"] is True

    dl_ev = client.get(f"/api/v1/warehouse/adjustments/{adj_code}/evidence")
    assert dl_ev.status_code == 200
    assert dl_ev.content == png_bytes

    # 6. Queue list & lot list show pending item
    q_res = client.get("/api/v1/warehouse/adjustments", params={"lot_code": lot_code, "status": "PENDING"})
    assert q_res.status_code == 200
    assert q_res.json()["meta"]["total"] == 1
    assert client.get(f"/api/v1/warehouse/lots/{lot_code}/adjustments").json()["meta"]["pending_count"] == 1
    assert client.get("/api/v1/warehouse/adjustments/ADJ-NOPE-000").status_code == 404


def test_us2_mgr_approve_reject_and_idempotency_api_contracts(
    client: TestClient, db_session, cancellation_order_factory
):
    """T014: API POST .../approve & .../reject bởi MGR, idempotent_replay, và validate lỗi."""
    _, lot, inb, outb = _prepare_lot_for_adjustment_api(
        client, db_session, cancellation_order_factory, inbound_qty=100, outbound_qty=80
    )
    lot_code = lot["lot_code"]
    inb_line_id = inb["lines"][0]["id"]
    out_line_id = outb["lines"][0]["id"]
    now_iso = (datetime.now(HCM_TZ) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S")

    # WHS creates two proposals: +5 return and -10 inbound decrease
    p_ret = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/adjustments",
        json={
            "adjustment_type": "OUTBOUND_RETURN",
            "source_receipt_code": outb["receipt_code"],
            "source_line_id": out_line_id,
            "adjustment_quantity": 5,
            "requested_at": now_iso,
            "reason": "Hoàn nhập 5 kiện qua API",
        },
    ).json()["data"]
    p_dec = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/adjustments",
        json={
            "adjustment_type": "INBOUND_DECREASE",
            "source_receipt_code": inb["receipt_code"],
            "source_line_id": inb_line_id,
            "adjustment_quantity": 10,
            "requested_at": now_iso,
            "reason": "Giảm nhập 10 kiện qua API",
        },
    ).json()["data"]

    _login(client, "mgr_test")

    # Reject without mandatory reason -> 400/422
    bad_rej = client.post(
        f"/api/v1/warehouse/adjustments/{p_dec['adjustment_code']}/reject",
        json={"version": p_dec["version"], "decision_note": ""},
    )
    assert bad_rej.status_code in (400, 422)

    # Approve p_ret (+5 -> stock 25)
    app_res = client.post(
        f"/api/v1/warehouse/adjustments/{p_ret['adjustment_code']}/approve",
        json={
            "version": p_ret["version"],
            "decision_note": "MGR duyệt hoàn nhập",
            "idempotency_key": "api-mgr-ret-1",
        },
    )
    assert app_res.status_code == 200
    app_body = app_res.json()
    assert app_body["data"]["status"] == "POSTED"
    assert app_body["data"]["current_lot_stock_quantity"] == 25
    assert app_body["meta"]["idempotent_replay"] is False

    # Replay approve with same idempotency_key -> 200 idempotent_replay=True
    replay_res = client.post(
        f"/api/v1/warehouse/adjustments/{p_ret['adjustment_code']}/approve",
        json={
            "version": p_ret["version"],
            "decision_note": "MGR duyệt hoàn nhập",
            "idempotency_key": "api-mgr-ret-1",
        },
    )
    assert replay_res.status_code == 200
    assert replay_res.json()["meta"]["idempotent_replay"] is True
    assert replay_res.json()["data"]["current_lot_stock_quantity"] == 25

    # Reject p_dec validly -> 200 REJECTED, pending_count=0
    rej_res = client.post(
        f"/api/v1/warehouse/adjustments/{p_dec['adjustment_code']}/reject",
        json={"version": p_dec["version"], "decision_note": "Không đủ căn cứ giảm nhập"},
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["data"]["status"] == "REJECTED"
    assert client.get(f"/api/v1/warehouse/lots/{lot_code}/adjustments").json()["meta"]["pending_count"] == 0


def test_us3_rbac_matrix_separation_of_duties_and_whs06_pending_count(
    client: TestClient, db_session, cancellation_order_factory
):
    """T019: Ma trận RBAC 7 vai trò, phân tách WHS lập vs MGR duyệt, tải chứng từ & pending_count cho WHS-06."""
    _, lot, inb, outb = _prepare_lot_for_adjustment_api(
        client, db_session, cancellation_order_factory, inbound_qty=100, outbound_qty=80
    )
    lot_code = lot["lot_code"]
    inb_line_id = inb["lines"][0]["id"]
    out_line_id = outb["lines"][0]["id"]
    now_iso = (datetime.now(HCM_TZ) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S")

    # WHS creates PENDING proposal + attaches PDF evidence
    prop = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/adjustments",
        json={
            "adjustment_type": "OUTBOUND_RETURN",
            "source_receipt_code": outb["receipt_code"],
            "source_line_id": out_line_id,
            "adjustment_quantity": 5,
            "requested_at": now_iso,
            "reason": "Kiểm tra phân quyền NFR-01",
        },
    ).json()["data"]
    adj_code = prop["adjustment_code"]
    client.post(
        f"/api/v1/warehouse/adjustments/{adj_code}/evidence",
        data={"version": str(prop["version"])},
        files={"evidence": ("rbac.pdf", b"%PDF-1.4\n%RBAC PDF", "application/pdf")},
    )
    assert client.get(f"/api/v1/warehouse/lots/{lot_code}/adjustments").json()["meta"]["pending_count"] == 1

    # WHS cannot self-approve or reject -> 403
    assert (
        client.post(
            f"/api/v1/warehouse/adjustments/{adj_code}/approve",
            json={"version": 2, "decision_note": "Self"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/warehouse/adjustments/{adj_code}/reject",
            json={"version": 2, "decision_note": "Self"},
        ).status_code
        == 403
    )
    assert client.post(f"/warehouse-adjustments/{adj_code}/approve", data={"version": "2"}, follow_redirects=False).status_code == 403

    # MGR single-role cannot create proposal (403), CAN read/download
    _login(client, "mgr_test")
    assert client.get(f"/api/v1/warehouse/lots/{lot_code}/adjustments/sources").status_code == 403
    assert (
        client.post(
            f"/api/v1/warehouse/lots/{lot_code}/adjustments",
            json={
                "adjustment_type": "INBOUND_DECREASE",
                "source_receipt_code": inb["receipt_code"],
                "source_line_id": inb_line_id,
                "adjustment_quantity": 1,
                "requested_at": now_iso,
                "reason": "MGR thử lập hộ WHS",
            },
        ).status_code
        == 403
    )
    assert client.get(f"/warehouse-lots/{lot_code}/adjustments/new", follow_redirects=False).status_code == 403
    assert client.get(f"/api/v1/warehouse/adjustments/{adj_code}/evidence").status_code == 200

    # SAL CAN read/download (200), CANNOT propose/approve/reject (403)
    _login(client, "sal_test")
    assert client.get("/api/v1/warehouse/adjustments").status_code == 200
    assert client.get(f"/api/v1/warehouse/adjustments/{adj_code}").status_code == 200
    assert client.get(f"/api/v1/warehouse/adjustments/{adj_code}/evidence").status_code == 200
    assert client.get("/warehouse-adjustments").status_code == 200
    assert (
        client.post(
            f"/api/v1/warehouse/adjustments/{adj_code}/approve",
            json={"version": 2},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/warehouse/lots/{lot_code}/adjustments",
            json={
                "adjustment_type": "INBOUND_DECREASE",
                "source_receipt_code": inb["receipt_code"],
                "source_line_id": inb_line_id,
                "adjustment_quantity": 1,
                "requested_at": now_iso,
                "reason": "SAL thử lập",
            },
        ).status_code
        == 403
    )

    # DSP, FIN & ADM completely forbidden (403) on WHS-05 read, write, evidence download & SSR
    for blocked_user in ("dsp_test", "fin_test", "adm_test"):
        _login(client, blocked_user)
        assert client.get("/api/v1/warehouse/adjustments").status_code == 403
        assert client.get(f"/api/v1/warehouse/adjustments/{adj_code}").status_code == 403
        assert client.get(f"/api/v1/warehouse/adjustments/{adj_code}/evidence").status_code == 403
        assert client.get("/warehouse-adjustments", follow_redirects=False).status_code == 403

    # Anonymous blocked (401 API, 303 -> /login SSR)
    client.get("/logout", follow_redirects=False)
    assert client.get("/api/v1/warehouse/adjustments").status_code == 401
    assert client.get(f"/api/v1/warehouse/adjustments/{adj_code}/evidence").status_code == 401
    anon_ssr = client.get("/warehouse-adjustments", follow_redirects=False)
    assert anon_ssr.status_code == 303 and "/login" in anon_ssr.headers["location"]
