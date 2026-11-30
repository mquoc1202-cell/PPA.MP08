from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from fastapi.testclient import TestClient

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _login(client: TestClient, username: str) -> None:
    res = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def _prepare_returned_via_api(
    client: TestClient, rental_reservation_factory, *, plate_number: str
):
    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number=plate_number, capacity_kg=3500)
    _login(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    r1 = client.post(
        f"/api/v1/rentals/{rental.rental_code}/reserve",
        json={"truck_id": truck.id, "start_time": s1, "end_time": e1, "version": 1},
    ).json()["data"]
    ho = client.post(
        f"/api/v1/rentals/{rental.rental_code}/handover",
        data={
            "actual_handover_at": s1,
            "receiver_name": "Bên Nhận RNT05",
            "odometer_km": "1000",
            "body_condition": "Tốt",
            "fuel_level": "Đầy",
            "accessories": "Đủ",
            "version": str(r1["version"]),
        },
        files=[("files", ("ho.png", PNG_BYTES, "image/png"))],
    ).json()["data"]
    ret = client.post(
        f"/api/v1/rentals/{rental.rental_code}/return",
        data={
            "actual_return_at": datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M"),
            "return_person_name": "Bên Trả RNT05",
            "return_odometer_km": "1150",
            "return_body_condition": "Tốt",
            "return_fuel_level": "3/4",
            "return_accessories": "Đủ",
            "version": str(ho["version"]),
        },
        files=[("files", ("ret.png", PNG_BYTES, "image/png"))],
    ).json()["data"]
    return order_row, rental, truck, ret


def test_rental_completion_api_us1_happy_path_gates_and_balance_preserved(
    client: TestClient, db_session, rental_reservation_factory
):
    order_row, rental, _, ret = _prepare_returned_via_api(
        client, rental_reservation_factory, plate_number="51G-CMPAPI1"
    )
    order_row.collected_amount_vnd = 400_000
    db_session.commit()

    # 1. Create PENDING surcharge via SAL-08 -> POST /complete blocked 400
    sur_res = client.post(
        f"/api/v1/sales/orders/{order_row.order_code}/surcharges",
        data={"reason": "Phụ phí chờ duyệt", "amount_vnd": "200000"},
        files={"evidence_file": ("sur.png", PNG_BYTES, "image/png")},
    )
    assert sur_res.status_code == 201
    surcharge_code = sur_res.json()["data"]["surcharge_code"]

    blocked = client.post(
        f"/api/v1/rentals/{rental.rental_code}/complete",
        json={"completion_note": "Thử đóng sớm", "version": ret["version"]},
    )
    assert blocked.status_code == 400

    # 2. MGR approves surcharge
    _login(client, "mgr_test")
    dec = client.post(
        f"/api/v1/sales/surcharges/{surcharge_code}/decision",
        json={"decision": "APPROVED", "review_notes": "Đồng ý phụ phí phát sinh", "version": 1},
    )
    assert dec.status_code == 200

    # 3. Stale version -> 409; valid DSP complete -> 200 COMPLETED & preserves PARTIALLY_PAID balance
    _login(client, "dsp_test")
    stale = client.post(
        f"/api/v1/rentals/{rental.rental_code}/complete",
        json={"version": 999},
    )
    assert stale.status_code == 409

    ok = client.post(
        f"/api/v1/rentals/{rental.rental_code}/complete",
        json={
            "completion_note": "Chốt hoàn tất hợp lệ",
            "idempotency_key": "api-cmp-1",
            "version": ret["version"],
        },
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["data"]["status"] == "COMPLETED"
    assert body["data"]["order_status"] == "COMPLETED"
    assert body["meta"]["idempotent_replay"] is False

    # 4. Duplicate idempotency_key -> 200 meta.idempotent_replay=True
    rep = client.post(
        f"/api/v1/rentals/{rental.rental_code}/complete",
        json={
            "completion_note": "Gửi lại",
            "idempotency_key": "api-cmp-1",
            "version": ret["version"],
        },
    )
    assert rep.status_code == 200
    assert rep.json()["meta"]["idempotent_replay"] is True

    # 5. Linked Sales Order shows COMPLETED while payment_status remains PARTIALLY_PAID
    _login(client, "sal_test")
    ord_detail = client.get(f"/api/v1/sales/orders/{order_row.order_code}").json()["data"]
    assert ord_detail["status"] == "COMPLETED"
    assert ord_detail["financial"]["collected_amount_vnd"] == 400_000
    assert ord_detail["payment_status"] == "PARTIALLY_PAID"
    assert ord_detail["financial"]["approved_surcharges_vnd"] == 200_000


def test_rental_completion_api_us2_surcharges_and_payment_summary_read_only(
    client: TestClient, db_session, rental_reservation_factory
):
    order_row, rental, _, ret = _prepare_returned_via_api(
        client, rental_reservation_factory, plate_number="51G-US2API"
    )
    order_row.collected_amount_vnd = 300_000
    db_session.commit()
    base_locked = int(order_row.locked_amount_vnd)

    s_app = client.post(
        f"/api/v1/sales/orders/{order_row.order_code}/surcharges",
        data={"reason": "Phụ phí duyệt US2", "amount_vnd": "400000"},
        files={"evidence_file": ("app.png", PNG_BYTES, "image/png")},
    ).json()["data"]["surcharge_code"]
    s_rej = client.post(
        f"/api/v1/sales/orders/{order_row.order_code}/surcharges",
        data={"reason": "Phụ phí từ chối US2", "amount_vnd": "150000"},
        files={"evidence_file": ("rej.png", PNG_BYTES, "image/png")},
    ).json()["data"]["surcharge_code"]

    _login(client, "mgr_test")
    client.post(
        f"/api/v1/sales/surcharges/{s_app}/decision",
        json={"decision": "APPROVED", "review_notes": "Duyệt hợp lệ US2", "version": 1},
    )
    client.post(
        f"/api/v1/sales/surcharges/{s_rej}/decision",
        json={"decision": "REJECTED", "review_notes": "Từ chối do không hợp lệ", "version": 1},
    )

    detail_res = client.get(f"/api/v1/rentals/{rental.rental_code}")
    assert detail_res.status_code == 200
    data = detail_res.json()["data"]
    assert len(data["surcharges"]) == 2
    ps = data["payment_summary"]
    assert ps["base_locked_amount_vnd"] == base_locked
    assert ps["approved_surcharge_vnd"] == 400_000
    assert ps["rejected_surcharge_vnd"] == 150_000
    assert ps["total_receivable_vnd"] == base_locked + 400_000
    assert ps["collected_amount_vnd"] == 300_000
    assert ps["payment_status"] == "PARTIALLY_PAID"


def test_rental_completion_api_us3_exceptions_immutability_and_rbac_matrix(
    client: TestClient, rental_reservation_factory
):
    _, rental, _, ret = _prepare_returned_via_api(
        client, rental_reservation_factory, plate_number="51G-US3API"
    )
    done = client.post(
        f"/api/v1/rentals/{rental.rental_code}/complete",
        json={"completion_note": "Đóng API US3", "version": ret["version"]},
    )
    assert done.status_code == 200

    # Immutable after COMPLETED
    assert client.post(
        f"/api/v1/rentals/{rental.rental_code}/return-notes",
        json={"note": "Thử thêm ghi chú trả sau chốt"},
    ).status_code == 400

    # Anon -> 401
    client.get("/logout", follow_redirects=False)
    assert client.post(
        f"/api/v1/rentals/{rental.rental_code}/complete",
        json={"version": 5},
    ).status_code == 401
    assert client.post(
        f"/api/v1/rentals/{rental.rental_code}/completion-exceptions",
        data={"category": "OTHER", "title": "Anon", "description": "1234567890", "proposed_resolution": "1234567890"},
    ).status_code == 401

    # Non-DSP/SAL roles cannot create exception -> 403
    for ro in ("mgr_test", "whs_test", "fin_test", "adm_test"):
        _login(client, ro)
        assert client.post(
            f"/api/v1/rentals/{rental.rental_code}/complete",
            json={"version": 5},
        ).status_code == 403
        assert client.post(
            f"/api/v1/rentals/{rental.rental_code}/completion-exceptions",
            data={
                "category": "OTHER",
                "title": "Thử lập trái quyền",
                "description": "Nội dung thử quyền trên API",
                "proposed_resolution": "Đề xuất xử lý ngoại lệ thử",
            },
        ).status_code == 403

    # DSP creates exception with PNG evidence -> 201
    _login(client, "dsp_test")
    cr = client.post(
        f"/api/v1/rentals/{rental.rental_code}/completion-exceptions",
        data={
            "category": "BILLING_DISCREPANCY",
            "title": "Chênh lệch đối soát sau chốt",
            "description": "Phát hiện sai sót nhỏ trong bảng đối soát nội bộ sau khi đóng.",
            "proposed_resolution": "Xin MGR phê duyệt ghi nhận bổ sung ngoại lệ đối soát.",
            "reference_amount_vnd": "120000",
        },
        files={"evidence_file": ("proof_ex.png", PNG_BYTES, "image/png")},
    )
    assert cr.status_code == 201
    ex_data = cr.json()["data"]
    assert ex_data["status"] == "PENDING"
    ex_code = ex_data["exception_code"]

    # Evidence downloadable by DSP/SAL/MGR; forbidden for WHS/FIN/ADM
    for ok_user in ("dsp_test", "sal_test", "mgr_test"):
        _login(client, ok_user)
        dl = client.get(f"/api/v1/rentals/{rental.rental_code}/completion-exceptions/{ex_code}/evidence")
        assert dl.status_code == 200
        assert dl.content == PNG_BYTES

    for bad_user in ("dsp_test", "sal_test", "whs_test", "fin_test", "adm_test"):
        _login(client, bad_user)
        assert client.post(
            f"/api/v1/rentals/{rental.rental_code}/completion-exceptions/{ex_code}/decision",
            json={"decision": "APPROVED", "review_notes": "Thử duyệt trái quyền", "version": 1},
        ).status_code == 403

    # MGR approves -> 200 APPROVED, stale/double review -> 400/409
    _login(client, "mgr_test")
    dec = client.post(
        f"/api/v1/rentals/{rental.rental_code}/completion-exceptions/{ex_code}/decision",
        json={
            "decision": "APPROVED",
            "review_notes": "Phê duyệt xử lý ngoại lệ nội bộ theo chứng từ.",
            "version": 1,
        },
    )
    assert dec.status_code == 200
    assert dec.json()["data"]["status"] == "APPROVED"

    again = client.post(
        f"/api/v1/rentals/{rental.rental_code}/completion-exceptions/{ex_code}/decision",
        json={"decision": "REJECTED", "review_notes": "Thử đảo ngược", "version": 2},
    )
    assert again.status_code == 400
