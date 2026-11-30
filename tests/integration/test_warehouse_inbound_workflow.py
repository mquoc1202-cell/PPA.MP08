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


def _prepare_lot_ssr(client: TestClient, db_session, cancellation_order_factory):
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
    res = client.post(
        "/api/v1/warehouse/lots",
        json={
            "order_code": order_row.order_code,
            "customer_id": order_row.customer_id,
            "expected_inbound_time": t_in,
            "expected_outbound_time": t_out,
            "lines": [
                {
                    "item_code": "SKU-SSR-W2",
                    "item_description": "Thùng vật tư trung chuyển",
                    "counting_unit": "Kiện",
                    "planned_quantity": 40,
                }
            ],
            "idempotency_key": f"ssr-lot-{order_row.order_code}",
        },
    )
    assert res.status_code == 201
    return order_row, res.json()["data"]


def test_us1_ssr_draft_creation_form_retention_and_posted_sync(
    client: TestClient, db_session, cancellation_order_factory
):
    order_row, lot = _prepare_lot_ssr(client, db_session, cancellation_order_factory)
    lot_code = lot["lot_code"]
    line_id = lot["lines"][0]["id"]
    now_local = (datetime.now(HCM_TZ) - timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M")

    # 1. Form page opens cleanly
    form_get = client.get(f"/warehouse-lots/{lot_code}/receipts/new")
    assert form_get.status_code == 200
    assert "SKU-SSR-W2" in form_get.text

    # 2. Invalid quantity (0) -> HTTP 400 with user inputs retained
    bad_post = client.post(
        f"/warehouse-lots/{lot_code}/receipts",
        data={
            "received_at": now_local,
            "handover_person": "Tài xế Giữ Form",
            "cargo_condition": "Nguyên đai nguyên kiện giữ form",
            "notes": "Ghi chú không bị mất khi 400",
            f"qty_{line_id}": "0",
        },
        follow_redirects=False,
    )
    assert bad_post.status_code == 400
    assert "Tài xế Giữ Form" in bad_post.text
    assert "Ghi chú không bị mất khi 400" in bad_post.text

    # 3. Valid DRAFT submit -> 303 redirect to receipt detail
    ok_post = client.post(
        f"/warehouse-lots/{lot_code}/receipts",
        data={
            "received_at": now_local,
            "handover_person": "Nguyễn Văn Giao SSR",
            "cargo_condition": "Hàng khô sạch",
            "notes": "Đợt 1 kiểm đếm",
            f"qty_{line_id}": "15",
        },
        follow_redirects=False,
    )
    assert ok_post.status_code == 303
    loc = ok_post.headers["location"]
    assert f"/warehouse-lots/{lot_code}/receipts/GRN-" in loc

    receipt_code = loc.split("/receipts/")[1].split("?")[0]
    detail_get = client.get(loc)
    assert detail_get.status_code == 200
    assert receipt_code in detail_get.text
    assert "DRAFT" in detail_get.text
    assert "Nguyễn Văn Giao SSR" in detail_get.text

    # 4. Lot detail shows open DRAFT alert (WHS-06 readiness) & stock=0
    lot_page = client.get(f"/warehouse-lots/{lot_code}")
    assert lot_page.status_code == 200
    assert receipt_code in lot_page.text

    # 5. Confirm POSTED via SSR -> 303 -> lot IN_STORAGE, order IN_PROGRESS, stock=15
    conf_post = client.post(
        f"/warehouse-lots/{lot_code}/receipts/{receipt_code}/confirm",
        data={"version": "1", "idempotency_key": "ssr-confirm-1"},
        follow_redirects=False,
    )
    assert conf_post.status_code == 303
    posted_page = client.get(conf_post.headers["location"])
    assert posted_page.status_code == 200
    assert "POSTED" in posted_page.text

    # Repeat confirm via SSR does NOT increment stock again
    rep_post = client.post(
        f"/warehouse-lots/{lot_code}/receipts/{receipt_code}/confirm",
        data={"version": "1", "idempotency_key": "ssr-confirm-1"},
        follow_redirects=False,
    )
    assert rep_post.status_code == 303
    assert "already_posted=1" in rep_post.headers["location"]

    lot_api = client.get(f"/api/v1/warehouse/lots/{lot_code}").json()["data"]
    assert lot_api["status"] == WarehouseLotStatus.IN_STORAGE.value
    assert lot_api["order_status"] == ServiceOrderStatus.IN_PROGRESS.value
    assert lot_api["lines"][0]["current_stock_quantity"] == 15


def test_us2_ssr_multi_batch_discrepancy_evidence_edit_cancel_and_posted_lock(
    client: TestClient, db_session, cancellation_order_factory
):
    order_row, lot = _prepare_lot_ssr(client, db_session, cancellation_order_factory)
    lot_code = lot["lot_code"]
    line_id = lot["lines"][0]["id"]  # planned=40
    now_local = (datetime.now(HCM_TZ) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M")

    # Batch 1: 25 units -> POSTED
    d1_res = client.post(
        f"/warehouse-lots/{lot_code}/receipts",
        data={
            "received_at": now_local,
            "handover_person": "Giao đợt 1",
            "cargo_condition": "Nguyên đai kiện",
            f"qty_{line_id}": "25",
        },
        follow_redirects=False,
    )
    assert d1_res.status_code == 303
    r1_code = d1_res.headers["location"].split("/receipts/")[1].split("?")[0]
    p1_res = client.post(
        f"/warehouse-lots/{lot_code}/receipts/{r1_code}/confirm",
        data={"version": "1"},
        follow_redirects=False,
    )
    assert p1_res.status_code == 303

    # POSTED receipt UI shows lock + WHS-05 note and hides confirm/cancel buttons
    p1_view = client.get(f"/warehouse-lots/{lot_code}/receipts/{r1_code}")
    assert "WHS-05" in p1_view.text
    assert 'data-bs-target="#confirmPostedModal"' not in p1_view.text

    # Batch 2: 20 units (cumulative 45 > 40 planned) without reason -> HTTP 400 retains input
    bad_d2 = client.post(
        f"/warehouse-lots/{lot_code}/receipts",
        data={
            "received_at": now_local,
            "handover_person": "Giao đợt 2 giữ form",
            "cargo_condition": "Dư 5 kiện",
            f"qty_{line_id}": "20",
        },
        follow_redirects=False,
    )
    assert bad_d2.status_code == 400
    assert "Giao đợt 2 giữ form" in bad_d2.text

    # Valid Batch 2 with discrepancy reason & NFR-07 PDF evidence
    valid_pdf = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
    d2_res = client.post(
        f"/warehouse-lots/{lot_code}/receipts",
        data={
            "received_at": now_local,
            "handover_person": "Giao đợt 2 SSR",
            "cargo_condition": "Dư 5 kiện có biên bản",
            "has_discrepancy": "1",
            "discrepancy_reason": "Khách giao vượt 5 kiện bổ sung",
            f"qty_{line_id}": "20",
        },
        files={"evidence_file": ("bb_chenh_lech.pdf", valid_pdf, "application/pdf")},
        follow_redirects=False,
    )
    assert d2_res.status_code == 303
    r2_code = d2_res.headers["location"].split("/receipts/")[1].split("?")[0]

    # Edit page opens & updates DRAFT cleanly
    edit_get = client.get(f"/warehouse-lots/{lot_code}/receipts/{r2_code}/edit")
    assert edit_get.status_code == 200
    assert "Giao đợt 2 SSR" in edit_get.text

    upd_res = client.post(
        f"/warehouse-lots/{lot_code}/receipts/{r2_code}/update",
        data={
            "version": "1",
            "received_at": now_local,
            "handover_person": "Giao đợt 2 Đã Sửa",
            "cargo_condition": "Dư 5 kiện có biên bản",
            "has_discrepancy": "1",
            "discrepancy_reason": "Đã đối soát ký biên bản +5 kiện",
            f"qty_{line_id}": "20",
        },
        follow_redirects=False,
    )
    assert upd_res.status_code == 303

    conf2 = client.post(
        f"/warehouse-lots/{lot_code}/receipts/{r2_code}/confirm",
        data={"version": "2"},
        follow_redirects=False,
    )
    assert conf2.status_code == 303

    ev_dl = client.get(f"/warehouse-lots/{lot_code}/receipts/{r2_code}/evidence")
    assert ev_dl.status_code == 200
    assert ev_dl.content == valid_pdf

    # Lot detail displays Planned=40, Total Received=45, Stock=45, Variance=+5
    lot_view = client.get(f"/warehouse-lots/{lot_code}")
    assert lot_view.status_code == 200
    assert "45" in lot_view.text
    assert "+5" in lot_view.text

    # Cancel a 3rd DRAFT receipt via SSR
    d3_res = client.post(
        f"/warehouse-lots/{lot_code}/receipts",
        data={
            "received_at": now_local,
            "handover_person": "Xe hủy",
            "cargo_condition": "Nhầm",
            "has_discrepancy": "1",
            "discrepancy_reason": "Sẽ hủy nháp",
            f"qty_{line_id}": "3",
        },
        follow_redirects=False,
    )
    r3_code = d3_res.headers["location"].split("/receipts/")[1].split("?")[0]
    can3 = client.post(
        f"/warehouse-lots/{lot_code}/receipts/{r3_code}/cancel",
        data={"version": "1", "cancel_reason": "Nhập nhầm lô"},
        follow_redirects=False,
    )
    assert can3.status_code == 303
    can3_view = client.get(can3.headers["location"])
    assert "CANCELLED" in can3_view.text


def test_us3_ssr_rbac_readonly_evidence_acl_and_pub04_br18_isolation(
    client: TestClient, db_session, cancellation_order_factory
):
    from src.models.service_request import ServiceRequest
    from src.services.lookup_token_service import LookupTokenService

    order_row, lot = _prepare_lot_ssr(client, db_session, cancellation_order_factory)
    lot_code = lot["lot_code"]
    line_id = lot["lines"][0]["id"]
    now_local = (datetime.now(HCM_TZ) - timedelta(minutes=12)).strftime("%Y-%m-%dT%H:%M")

    # Issue a fresh lookup token on parent ServiceRequest for PUB-04 check
    req_row = db_session.get(ServiceRequest, order_row.service_request_id)
    _login_ssr(client, "sal_test")
    reissue_res = client.post(
        f"/api/v1/sales/requests/{req_row.request_code}/token/reissue",
        json={"reason": "Test PUB-04 BR-18"},
    )
    assert reissue_res.status_code == 200
    raw_token = reissue_res.json()["data"]["lookup_token"]
    _login_ssr(client, "whs_test")

    # Create + confirm receipt with sensitive internal details & evidence
    valid_png = b"\x89PNG\r\n\x1a\n" + b"2" * 48
    secret_handover = "SECRET-TAI-XE-NOI-BO-999"
    secret_condition = "SECRET-VO-THUNG-MOP-MEO"
    secret_reason = "SECRET-LY-DO-LECH-KHONG-HIEN-PUBLIC"
    secret_filename = "secret_internal_evidence.png"

    d_res = client.post(
        f"/warehouse-lots/{lot_code}/receipts",
        data={
            "received_at": now_local,
            "handover_person": secret_handover,
            "cargo_condition": secret_condition,
            "has_discrepancy": "1",
            "discrepancy_reason": secret_reason,
            f"qty_{line_id}": "10",
        },
        files={"evidence_file": (secret_filename, valid_png, "image/png")},
        follow_redirects=False,
    )
    assert d_res.status_code == 303
    r_code = d_res.headers["location"].split("/receipts/")[1].split("?")[0]
    conf = client.post(
        f"/warehouse-lots/{lot_code}/receipts/{r_code}/confirm",
        data={"version": "1"},
        follow_redirects=False,
    )
    assert conf.status_code == 303

    # Read-only SSR roles (SAL, MGR): view allowed, buttons hidden, POST write returns 403
    for uname in ("sal_test", "mgr_test"):
        _login_ssr(client, uname)
        lot_page = client.get(f"/warehouse-lots/{lot_code}")
        assert lot_page.status_code == 200
        assert "Lập Phiếu Nhập Mới" not in lot_page.text
        rec_page = client.get(f"/warehouse-lots/{lot_code}/receipts/{r_code}")
        assert rec_page.status_code == 200
        assert "Sửa Phiếu Nháp" not in rec_page.text
        assert client.get(f"/warehouse-lots/{lot_code}/receipts/{r_code}/evidence").status_code == 200
        assert client.get(f"/warehouse-lots/{lot_code}/receipts/new").status_code == 403
        assert client.post(
            f"/warehouse-lots/{lot_code}/receipts/{r_code}/confirm",
            data={"version": "2"},
            follow_redirects=False,
        ).status_code == 403

    # DSP/FIN/ADM -> 403
    for uname in ("dsp_test", "fin_test", "adm_test"):
        _login_ssr(client, uname)
        assert client.get(f"/warehouse-lots/{lot_code}/receipts/{r_code}").status_code == 403
        assert client.get(f"/warehouse-lots/{lot_code}/receipts/{r_code}/evidence").status_code == 403

    # Anonymous -> 303 redirect to /login
    client.get("/logout", follow_redirects=False)
    anon = client.get(f"/warehouse-lots/{lot_code}/receipts/{r_code}", follow_redirects=False)
    assert anon.status_code == 303
    assert "/login" in anon.headers["location"]
    anon_ev = client.get(
        f"/warehouse-lots/{lot_code}/receipts/{r_code}/evidence", follow_redirects=False
    )
    assert anon_ev.status_code == 303
    assert "/login" in anon_ev.headers["location"]

    # PUB-04 BR-18 Isolation: shows generic IN_PROGRESS / WAREHOUSE_IN_STORAGE, never leaks internal receipt details
    pub_api = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": req_row.request_code, "lookup_token": raw_token},
    )
    assert pub_api.status_code == 200
    body_text = pub_api.text
    pub_json = pub_api.json()
    assert pub_json["data"]["public_status"] == "IN_PROGRESS"
    milestone_codes = [m["stage_code"] for m in pub_json["data"]["milestones"]]
    assert "WAREHOUSE_IN_STORAGE" in milestone_codes
    for sensitive in (r_code, secret_handover, secret_condition, secret_reason, secret_filename):
        assert sensitive not in body_text

    pub_html = client.post(
        "/lookup",
        data={"lookup_code": req_row.request_code, "lookup_token": raw_token},
    )
    assert pub_html.status_code == 200
    for sensitive in (r_code, secret_handover, secret_condition, secret_reason, secret_filename):
        assert sensitive not in pub_html.text


