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


def test_ssr_whs01_create_lot_idempotent_and_validation_form_retention(
    client: TestClient, db_session, cancellation_order_factory
):
    order_row = _make_unlinked_whs_order(db_session, cancellation_order_factory)
    _login_ssr(client, "whs_test")

    t_in = (datetime.now(HCM_TZ) + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M")
    t_out = (datetime.now(HCM_TZ) + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M")

    # 1. XSS / invalid planned_quantity -> 400 and retains user inputs
    bad = client.post(
        "/warehouse-lots/create",
        data={
            "order_code": order_row.order_code,
            "expected_inbound_time": t_in,
            "expected_outbound_time": t_out,
            "storage_requirements": "Lưu giữ nguyên form khi lỗi 400",
            "item_code": "SKU-SSR-01",
            "item_description": "<script>alert(1)</script> Hàng lỗi",
            "counting_unit": "Kiện",
            "planned_quantity": "25",
            "idempotency_key": "ssr-bad-1",
        },
        follow_redirects=False,
    )
    assert bad.status_code == 400
    assert "Lưu giữ nguyên form khi lỗi 400" in bad.text
    assert "SKU-SSR-01" in bad.text

    # 2. Valid create -> 303 ?created=1, shows stock=0 and storage requirements
    ok = client.post(
        "/warehouse-lots/create",
        data={
            "order_code": order_row.order_code,
            "expected_inbound_time": t_in,
            "expected_outbound_time": t_out,
            "storage_requirements": "Khu khô ráo, tránh ẩm.",
            "handling_notes": "Kiểm đếm từng kiện khi nhập.",
            "item_code": "SKU-SSR-01",
            "item_description": "Thùng phụ tùng xe tải",
            "counting_unit": "Kiện",
            "planned_quantity": "60",
            "idempotency_key": "ssr-ok-1",
        },
        follow_redirects=False,
    )
    assert ok.status_code == 303
    assert "/warehouse-lots/LOT-" in ok.headers["location"]
    assert "created=1" in ok.headers["location"]

    detail_page = client.get(ok.headers["location"])
    assert detail_page.status_code == 200
    assert "SKU-SSR-01" in detail_page.text
    assert "Khu khô ráo, tránh ẩm." in detail_page.text
    assert "60" in detail_page.text

    # 3. Duplicate submit on same order redirects with ?replay=1 and creates no 2nd lot
    rep = client.post(
        "/warehouse-lots/create",
        data={
            "order_code": order_row.order_code,
            "expected_inbound_time": t_in,
            "expected_outbound_time": t_out,
            "item_code": "SKU-SSR-DUP",
            "item_description": "Thử tạo trùng",
            "counting_unit": "Kiện",
            "planned_quantity": "10",
            "idempotency_key": "ssr-ok-2",
        },
        follow_redirects=False,
    )
    assert rep.status_code == 303
    assert "replay=1" in rep.headers["location"]


def test_ssr_us2_lines_storage_notes_unit_totals_and_transaction_lock_ui(
    client: TestClient, db_session, cancellation_order_factory
):
    from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine

    order_row = _make_unlinked_whs_order(db_session, cancellation_order_factory)
    _login_ssr(client, "whs_test")

    t_in = (datetime.now(HCM_TZ) + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M")
    t_out = (datetime.now(HCM_TZ) + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M")
    cr = client.post(
        "/warehouse-lots/create",
        data={
            "order_code": order_row.order_code,
            "expected_inbound_time": t_in,
            "expected_outbound_time": t_out,
            "item_code": "SKU-U2-01",
            "item_description": "Hàng kiện US2",
            "counting_unit": "Kiện",
            "planned_quantity": "15",
            "idempotency_key": "ssr-us2-cr",
        },
        follow_redirects=False,
    )
    lot_url = cr.headers["location"].split("?")[0]
    lot_code = lot_url.rsplit("/", 1)[-1]

    # 1. Update storage notes SSR
    upd = client.post(
        f"{lot_url}/update",
        data={
            "storage_requirements": "Kệ cao tránh ẩm nước US2.",
            "handling_notes": "Kiểm mã vạch trước khi chất.",
            "version": "1",
        },
        follow_redirects=False,
    )
    assert upd.status_code == 303

    # 2. Add Pallet line SSR -> shows separate Kiện & Pallet rows
    ad = client.post(
        f"{lot_url}/lines",
        data={
            "item_code": "SKU-U2-PAL",
            "item_description": "Pallet máy",
            "counting_unit": "Pallet",
            "planned_quantity": "3",
            "version": "2",
        },
        follow_redirects=False,
    )
    assert ad.status_code == 303
    page = client.get(lot_url)
    assert "Kệ cao tránh ẩm nước US2." in page.text
    assert "15 Kiện" in page.text
    assert "3 Pallet" in page.text

    # 3. Mark first line has_transactions=True -> attempt to change item_code returns 400 preserving form
    lot_row = db_session.query(WarehouseLot).filter(WarehouseLot.lot_code == lot_code).one()
    line1 = (
        db_session.query(WarehouseLotLine)
        .filter(WarehouseLotLine.warehouse_lot_id == lot_row.id)
        .order_by(WarehouseLotLine.id.asc())
        .first()
    )
    line1.has_transactions = True
    db_session.commit()

    locked = client.post(
        f"{lot_url}/lines/{line1.id}/update",
        data={
            "item_code": "SKU-TAMPER",
            "item_description": "Giữ tên form khi bị chặn",
            "counting_unit": "Bao",
            "planned_quantity": "15",
            "version": "3",
        },
        follow_redirects=False,
    )
    assert locked.status_code == 400
    assert "Giữ tên form khi bị chặn" in locked.text


def test_ssr_us3_navbar_readonly_rbac_public_warehouse_and_pub04_isolation(
    client: TestClient, db_session, cancellation_order_factory
):
    from src.models.service_request import ServiceRequest

    order_row = _make_unlinked_whs_order(db_session, cancellation_order_factory)
    _login_ssr(client, "whs_test")

    t_in = (datetime.now(HCM_TZ) + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M")
    t_out = (datetime.now(HCM_TZ) + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M")
    cr = client.post(
        "/warehouse-lots/create",
        data={
            "order_code": order_row.order_code,
            "expected_inbound_time": t_in,
            "expected_outbound_time": t_out,
            "storage_requirements": "SECRET_STORAGE_REQ_WHS01",
            "handling_notes": "SECRET_HANDLING_NOTE_WHS01",
            "item_code": "SECRET-SKU-WHS01",
            "item_description": "SECRET_CARGO_NAME_WHS01",
            "counting_unit": "Kiện",
            "planned_quantity": "50",
            "idempotency_key": "ssr-us3-1",
        },
        follow_redirects=False,
    )
    lot_url = cr.headers["location"].split("?")[0]
    lot_code = lot_url.rsplit("/", 1)[-1]

    # WHS sees /warehouse-lots link in navbar & filtered list
    lst = client.get(f"/warehouse-lots?status=WAITING_RECEIPT&search={lot_code}")
    assert lst.status_code == 200
    assert 'href="/warehouse-lots"' in lst.text
    assert lot_code in lst.text
    assert order_row.order_code in lst.text

    # Read-only users (SAL/MGR) see storage requirements preview WITHOUT edit/add forms, and 403 on write POST
    for ro_user in ("sal_test", "mgr_test"):
        _login_ssr(client, ro_user)
        ro_page = client.get(lot_url)
        assert ro_page.status_code == 200
        assert "SECRET_STORAGE_REQ_WHS01" in ro_page.text
        assert "SECRET-SKU-WHS01" in ro_page.text
        assert f'action="/warehouse-lots/{lot_code}/update"' not in ro_page.text
        assert f'action="/warehouse-lots/{lot_code}/lines"' not in ro_page.text
        assert client.post(
            "/warehouse-lots/create",
            data={
                "order_code": order_row.order_code,
                "item_code": "X",
                "item_description": "X",
                "counting_unit": "Kiện",
                "planned_quantity": "1",
            },
            follow_redirects=False,
        ).status_code == 403

    # DSP/FIN/ADM blocked 403 on /warehouse-lots (DSP only sees WHS-04 /warehouse-inventory in navbar)
    for denied_user in ("dsp_test", "fin_test", "adm_test"):
        _login_ssr(client, denied_user)
        assert client.get("/warehouse-lots", follow_redirects=False).status_code == 403
        assert client.get(lot_url, follow_redirects=False).status_code == 403

    _login_ssr(client, "dsp_test")
    dash_dsp = client.get("/dashboard")
    assert dash_dsp.status_code == 200
    assert 'href="/warehouse-inventory"' in dash_dsp.text
    assert 'href="/warehouse-lots"' not in dash_dsp.text
    assert 'href="/warehouse-adjustments"' not in dash_dsp.text

    # Public /warehouse (PUB-01) remains publicly accessible & unaffected
    client.get("/logout", follow_redirects=False)
    pub_whs = client.get("/warehouse")
    assert pub_whs.status_code == 200
    assert "SECRET-SKU-WHS01" not in pub_whs.text

    # PUB-04 public progress lookup never exposes internal WHS-01 lot lines/storage notes (BR-18)
    _login_ssr(client, "sal_test")
    req_code = db_session.query(ServiceRequest).filter(ServiceRequest.id == order_row.service_request_id).one().request_code
    raw_token = client.post(
        f"/api/v1/sales/requests/{req_code}/token/reissue",
        json={"reason": "Verify WHS-01 PUB-04 BR-18 isolation"},
    ).json()["data"]["lookup_token"]

    client.get("/logout", follow_redirects=False)
    pub = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": order_row.order_code, "lookup_token": raw_token},
    )
    assert pub.status_code == 200
    pub_text = pub.text
    for secret in (
        "SECRET_STORAGE_REQ_WHS01",
        "SECRET_HANDLING_NOTE_WHS01",
        "SECRET-SKU-WHS01",
        "SECRET_CARGO_NAME_WHS01",
    ):
        assert secret not in pub_text


# ---------------------------------------------------------------------------
# WHS-06 E2E SSR Workflow, PUB-04 Isolation & Concurrent Close (T027 & T032)
# ---------------------------------------------------------------------------

def test_full_whs06_e2e_ssr_workflow_and_pub04_isolation(
    client: TestClient, db_session, cancellation_order_factory
):
    from src.models.service_request import ServiceRequest

    order_row = _make_unlinked_whs_order(db_session, cancellation_order_factory)
    _login_ssr(client, "whs_test")

    t_in = (datetime.now(HCM_TZ) + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")
    t_out = (datetime.now(HCM_TZ) + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M")
    cr = client.post(
        "/warehouse-lots/create",
        data={
            "order_code": order_row.order_code,
            "expected_inbound_time": t_in,
            "expected_outbound_time": t_out,
            "item_code": "SKU-E2E-06",
            "item_description": "Hàng quy trình khép kín WHS-06",
            "counting_unit": "Kiện",
            "planned_quantity": "100",
            "idempotency_key": "ssr-e2e-whs06-create",
        },
        follow_redirects=False,
    )
    assert cr.status_code == 303
    lot_url = cr.headers["location"].split("?")[0]
    lot_code = lot_url.rsplit("/", 1)[-1]

    # GRN 100 -> confirm
    rec_dt = (datetime.now(HCM_TZ) - timedelta(minutes=20)).strftime("%Y-%m-%dT%H:%M:%S")
    det0 = client.get(f"/api/v1/warehouse/lots/{lot_code}").json()["data"]
    line_id = det0["lines"][0]["id"]
    inb = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/inbound-receipts",
        json={
            "received_at": rec_dt,
            "handover_person": "Tài xế E2E",
            "cargo_condition": "Nguyên đai kiện",
            "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": 100}],
        },
    ).json()["data"]
    assert (
        client.post(
            f"/api/v1/warehouse/inbound-receipts/{inb['receipt_code']}/confirm",
            json={"version": inb["version"]},
        ).status_code
        == 200
    )

    # While stock == 100 -> GET /close shows stock blocker, POST /close returns 400 and keeps note
    close_get_blk = client.get(f"/warehouse-lots/{lot_code}/close")
    assert close_get_blk.status_code == 200
    assert "SKU-E2E-06" in close_get_blk.text

    det_in_storage = client.get(f"/api/v1/warehouse/lots/{lot_code}").json()["data"]
    close_post_blk = client.post(
        f"/warehouse-lots/{lot_code}/close",
        data={
            "version": str(det_in_storage["version"]),
            "no_more_inbound_confirmed": "true",
            "completion_note": "Ghi chú giữ nguyên khi còn tồn",
            "idempotency_key": "ssr-e2e-close-blk",
        },
        follow_redirects=False,
    )
    assert close_post_blk.status_code == 400
    assert "Ghi chú giữ nguyên khi còn tồn" in close_post_blk.text

    # GIN 100 -> stock becomes 0
    iss_dt = (datetime.now(HCM_TZ) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S")
    out = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/outbound-receipts",
        json={
            "issued_at": iss_dt,
            "recipient_name": "Khách E2E",
            "destination_unit": "Kho nhận E2E",
            "lines": [{"warehouse_lot_line_id": line_id, "issued_quantity": 100}],
        },
    ).json()["data"]
    assert (
        client.post(
            f"/api/v1/warehouse/outbound-receipts/{out['receipt_code']}/confirm",
            json={"version": out["version"]},
        ).status_code
        == 200
    )

    # Detail shows close button for WHS when IN_STORAGE
    det_html_open = client.get(f"/warehouse-lots/{lot_code}")
    assert det_html_open.status_code == 200
    assert f"/warehouse-lots/{lot_code}/close" in det_html_open.text

    # Readiness clear -> GET /close -> XSS rejected cleanly (400 + retained input) -> valid submit (303)
    det_ready = client.get(f"/api/v1/warehouse/lots/{lot_code}").json()["data"]
    xss_try = client.post(
        f"/warehouse-lots/{lot_code}/close",
        data={
            "version": str(det_ready["version"]),
            "no_more_inbound_confirmed": "true",
            "completion_note": "<script>alert('xss')</script> Nội dung không hợp lệ",
            "idempotency_key": "ssr-e2e-close-xss",
        },
        follow_redirects=False,
    )
    assert xss_try.status_code == 400
    assert "Nội dung không hợp lệ" in xss_try.text

    ok_close = client.post(
        f"/warehouse-lots/{lot_code}/close",
        data={
            "version": str(det_ready["version"]),
            "no_more_inbound_confirmed": "true",
            "completion_note": "INTERNAL_CLOSE_SECRET_WHS06",
            "idempotency_key": "ssr-e2e-close-ok",
        },
        follow_redirects=False,
    )
    assert ok_close.status_code == 303
    assert "closed=1" in ok_close.headers["location"]

    # Detail page now shows COMPLETED banner, completion note, and LOT_COMPLETED audit
    det_html_done = client.get(ok_close.headers["location"])
    assert det_html_done.status_code == 200
    assert "COMPLETED" in det_html_done.text
    assert "INTERNAL_CLOSE_SECRET_WHS06" in det_html_done.text
    assert "LOT_COMPLETED" in det_html_done.text

    # History readable by MGR/SAL, blocked for DSP (403) & new inbound blocked
    for ro_user in ("mgr_test", "sal_test"):
        _login_ssr(client, ro_user)
        ro_det = client.get(f"/warehouse-lots/{lot_code}")
        assert ro_det.status_code == 200
        assert "LOT_COMPLETED" in ro_det.text
        assert f"/warehouse-lots/{lot_code}/close" not in ro_det.text

    _login_ssr(client, "dsp_test")
    assert client.get(f"/warehouse-lots/{lot_code}", follow_redirects=False).status_code == 403

    _login_ssr(client, "whs_test")
    blocked_grn = client.post(
        f"/api/v1/warehouse/lots/{lot_code}/inbound-receipts",
        json={
            "received_at": rec_dt,
            "handover_person": "Sau hoàn tất",
            "cargo_condition": "Test",
            "lines": [{"warehouse_lot_line_id": line_id, "received_quantity": 5}],
        },
    )
    assert blocked_grn.status_code == 400

    # PUB-04 BR-18 isolation check: shows COMPLETED milestone/status, ZERO internal leakage
    req_row = db_session.get(ServiceRequest, order_row.service_request_id)

    _login_ssr(client, "sal_test")
    raw_token = client.post(
        f"/api/v1/sales/requests/{req_row.request_code}/token/reissue",
        json={"reason": "Verify WHS-06 PUB-04 BR-18 isolation"},
    ).json()["data"]["lookup_token"]
    client.get("/logout", follow_redirects=False)

    pub_res = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": order_row.order_code, "lookup_token": raw_token},
    )
    assert pub_res.status_code == 200
    pub_json = pub_res.json()["data"]
    assert pub_json["public_status"] == "COMPLETED"
    stage_codes = [m["stage_code"] for m in pub_json["milestones"]]
    assert "WAREHOUSE_COMPLETED" in stage_codes
    pub_text = pub_res.text
    assert "INTERNAL_CLOSE_SECRET_WHS06" not in pub_text
    assert "whs_test" not in pub_text
    assert inb["receipt_code"] not in pub_text
    assert out["receipt_code"] not in pub_text


def test_concurrent_complete_lot(
    db_session, seed_test_users, cancellation_order_factory
):
    from concurrent.futures import ThreadPoolExecutor
    from sqlalchemy.orm import sessionmaker
    from src.core.exceptions import ConflictError
    from src.models.warehouse_lot import WarehouseLotStatus
    from src.schemas.warehouse import WarehouseLotCompleteRequest, WarehouseLotCreateRequest, WarehouseLotLineInput
    from src.schemas.warehouse_inbound import InboundReceiptConfirmRequest, InboundReceiptDraftRequest, InboundReceiptLineInput
    from src.schemas.warehouse_outbound import OutboundReceiptConfirmRequest, OutboundReceiptDraftRequest, OutboundReceiptLineInput
    from src.services.warehouse_inbound_service import WarehouseInboundService
    from src.services.warehouse_outbound_service import WarehouseOutboundService
    from src.services.warehouse_service import WarehouseService

    whs = seed_test_users["whs"]
    order_row = _make_unlinked_whs_order(db_session, cancellation_order_factory)
    whs_svc = WarehouseService(db_session)
    lot = whs_svc.create_or_prepare_lot(
        WarehouseLotCreateRequest(
            order_code=order_row.order_code,
            lines=[
                WarehouseLotLineInput(
                    item_code="SKU-CONC-06",
                    item_description="Hàng test đồng thời",
                    counting_unit="Kiện",
                    planned_quantity=20,
                )
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    line_id = lot.lines[0].id
    inb = WarehouseInboundService(db_session).create_draft_receipt(
        lot.lot_code,
        InboundReceiptDraftRequest(
            received_at=(datetime.now(HCM_TZ) - timedelta(minutes=20)).replace(tzinfo=None, second=0, microsecond=0),
            handover_person="Race In",
            cargo_condition="OK",
            lines=[InboundReceiptLineInput(warehouse_lot_line_id=line_id, received_quantity=20)],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    WarehouseInboundService(db_session).confirm_receipt(
        inb.receipt_code,
        InboundReceiptConfirmRequest(version=inb.version),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    out = WarehouseOutboundService(db_session).create_draft_receipt(
        lot.lot_code,
        OutboundReceiptDraftRequest(
            issued_at=(datetime.now(HCM_TZ) - timedelta(minutes=10)).replace(tzinfo=None, second=0, microsecond=0),
            recipient_name="Race Out",
            destination_unit="Kho đích",
            lines=[OutboundReceiptLineInput(warehouse_lot_line_id=line_id, issued_quantity=20)],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    WarehouseOutboundService(db_session).confirm_receipt(
        out.receipt_code,
        OutboundReceiptConfirmRequest(version=out.version),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )

    ready = whs_svc.get_lot_detail(lot.lot_code, actor_role="WHS")
    target_version = ready.version
    lot_code = ready.lot_code
    whs_id, whs_name = whs.id, whs.username

    WorkerSession = sessionmaker(
        bind=db_session.get_bind(), autoflush=False, autocommit=False, expire_on_commit=False
    )

    def _close_worker(idx: int):
        local_db = WorkerSession()
        try:
            res = WarehouseService(local_db).complete_lot(
                lot_code,
                WarehouseLotCompleteRequest(
                    version=target_version,
                    no_more_inbound_confirmed=True,
                    idempotency_key=f"conc-key-{idx}",
                ),
                actor_user_id=whs_id,
                actor_username=whs_name,
                actor_role="WHS",
            )
            return ("OK", res.status)
        except ConflictError:
            return ("CONFLICT", None)
        finally:
            local_db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(_close_worker, [1, 2]))

    assert sorted(o[0] for o in outcomes) == ["CONFLICT", "OK"]
    db_session.expire_all()
    final_lot = whs_svc.get_lot_detail(lot_code, actor_role="WHS")
    assert final_lot.status == WarehouseLotStatus.COMPLETED.value
