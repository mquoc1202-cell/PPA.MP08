from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from fastapi.testclient import TestClient

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def _login(client: TestClient, username: str) -> None:
    res = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def test_rental_handover_api_multipart_happy_path_validation_and_download(
    client: TestClient, rental_reservation_factory
):
    _, _, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51G-HO001", capacity_kg=3500)

    _login(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    r_init = client.post(
        f"/api/v1/rentals/{rental.rental_code}/reserve",
        json={"truck_id": truck.id, "start_time": s1, "end_time": e1, "version": 1},
    )
    assert r_init.status_code == 200
    version = r_init.json()["data"]["version"]

    # 1. Invalid file extension / spoofed signature -> 400
    bad_file_res = client.post(
        f"/api/v1/rentals/{rental.rental_code}/handover",
        data={
            "actual_handover_at": s1,
            "receiver_name": "Nguyễn Văn A",
            "odometer_km": "100",
            "body_condition": "Nguyên vẹn",
            "fuel_level": "Đầy bình",
            "accessories": "Đủ phụ kiện",
            "version": str(version),
        },
        files=[("files", ("bad.exe", b"MZ\x90\x00not_image", "application/octet-stream"))],
    )
    assert bad_file_res.status_code == 400

    # 2. Negative ODO -> 400/422
    bad_odo_res = client.post(
        f"/api/v1/rentals/{rental.rental_code}/handover",
        data={
            "actual_handover_at": s1,
            "receiver_name": "Nguyễn Văn A",
            "odometer_km": "-5",
            "body_condition": "Nguyên vẹn",
            "fuel_level": "Đầy bình",
            "accessories": "Đủ phụ kiện",
            "version": str(version),
        },
        files=[("files", ("ok.png", PNG_BYTES, "image/png"))],
    )
    assert bad_odo_res.status_code in (400, 422)

    # 3. Valid multipart/form-data handover -> 200
    now_str = datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M")
    ok_res = client.post(
        f"/api/v1/rentals/{rental.rental_code}/handover",
        data={
            "actual_handover_at": now_str,
            "receiver_name": "Nguyễn Văn A",
            "receiver_phone": "0909888777",
            "odometer_km": "15200",
            "body_condition": "Sơn mới 98%, lốp tốt",
            "fuel_level": "75% bình",
            "accessories": "Lốp dự phòng, con đội, bình PCCC",
            "idempotency_key": "api-ho-key-1",
            "version": str(version),
        },
        files=[
            ("files", ("exterior.png", PNG_BYTES, "image/png")),
            ("files", ("signed_doc.pdf", PDF_BYTES, "application/pdf")),
        ],
    )
    assert ok_res.status_code == 200
    body = ok_res.json()
    assert body["success"] is True
    data = body["data"]
    assert data["status"] == "HANDED_OVER"
    assert data["order_status"] == "IN_PROGRESS"
    assert data["handover_receiver_name"] == "Nguyễn Văn A"
    assert data["handover_odometer_km"] == 15200
    assert len(data["handover_evidences"]) == 2
    assert data["audit_logs"][0]["action"] == "HANDED_OVER"

    # 4. Download attached evidence works for authorized DSP/SAL/MGR
    dl_url = data["handover_evidences"][0]["download_url"]
    dl_res = client.get(dl_url)
    assert dl_res.status_code == 200
    assert dl_res.content == PNG_BYTES


def test_rental_handover_api_out_of_window_idempotent_replay_and_br09_conflict(
    client: TestClient, db_session, rental_reservation_factory
):
    from datetime import timezone
    from src.models.booking import BookingStatus, ResourceBooking, ResourceType, ServiceType

    _, _, r1 = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51G-US2API", capacity_kg=3500)

    _login(client, "dsp_test")
    future_s = (datetime.now(HCM_TZ) + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M")
    future_e = (datetime.now(HCM_TZ) + timedelta(hours=27)).strftime("%Y-%m-%dT%H:%M")
    res1 = client.post(
        f"/api/v1/rentals/{r1.rental_code}/reserve",
        json={"truck_id": truck.id, "start_time": future_s, "end_time": future_e, "version": 1},
    ).json()["data"]

    # 1. Handover at now when reserved starts +3h -> 400 (out of window, instructs RNT-02)
    now_str = datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M")
    r_oow = client.post(
        f"/api/v1/rentals/{r1.rental_code}/handover",
        data={
            "actual_handover_at": now_str,
            "receiver_name": "Khách đến sớm",
            "odometer_km": "100",
            "body_condition": "Tốt",
            "fuel_level": "Đầy",
            "accessories": "Đủ",
            "version": str(res1["version"]),
        },
        files=[("files", ("p.png", PNG_BYTES, "image/png"))],
    )
    assert r_oow.status_code == 400

    # Adjust window via RNT-02 so handover is in-window
    s_adj = (datetime.now(HCM_TZ) - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M")
    mod = client.post(
        f"/api/v1/rentals/{r1.rental_code}/modify-reservation",
        json={
            "truck_id": truck.id,
            "start_time": s_adj,
            "end_time": future_e,
            "reason": "Điều chỉnh giờ giữ trước bàn giao",
            "customer_communication_note": "Đã gọi khách xác nhận",
            "version": res1["version"],
        },
    ).json()["data"]

    # 2. Active IN_PROGRESS booking on same truck -> 409 Conflict (BR-09)
    blocker = ResourceBooking(
        resource_type=ResourceType.TRUCK.value,
        resource_id=truck.id,
        reference_code="TRP-API-BR09",
        service_type=ServiceType.FREIGHT.value,
        start_time=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=10),
        end_time=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1),
        status=BookingStatus.IN_PROGRESS.value,
    )
    db_session.add(blocker)
    db_session.commit()

    r409 = client.post(
        f"/api/v1/rentals/{r1.rental_code}/handover",
        data={
            "actual_handover_at": now_str,
            "receiver_name": "Khách hợp lệ",
            "odometer_km": "500",
            "body_condition": "Tốt",
            "fuel_level": "Đầy",
            "accessories": "Đủ",
            "idempotency_key": "api-replay-us2",
            "version": str(mod["version"]),
        },
        files=[("files", ("p.png", PNG_BYTES, "image/png"))],
    )
    assert r409.status_code == 409

    # Clear blocker -> 200 then duplicate key replay -> 200 with meta.idempotent_replay=True
    blocker.status = BookingStatus.COMPLETED.value
    db_session.commit()

    first_ok = client.post(
        f"/api/v1/rentals/{r1.rental_code}/handover",
        data={
            "actual_handover_at": now_str,
            "receiver_name": "Khách hợp lệ",
            "odometer_km": "500",
            "body_condition": "Tốt",
            "fuel_level": "Đầy",
            "accessories": "Đủ",
            "idempotency_key": "api-replay-us2",
            "version": str(mod["version"]),
        },
        files=[("files", ("p.png", PNG_BYTES, "image/png"))],
    )
    assert first_ok.status_code == 200
    assert first_ok.json()["meta"]["idempotent_replay"] is False

    replay_ok = client.post(
        f"/api/v1/rentals/{r1.rental_code}/handover",
        data={
            "actual_handover_at": now_str,
            "receiver_name": "Khách hợp lệ",
            "odometer_km": "500",
            "body_condition": "Tốt",
            "fuel_level": "Đầy",
            "accessories": "Đủ",
            "idempotency_key": "api-replay-us2",
            "version": str(mod["version"]),
        },
        files=[("files", ("p.png", PNG_BYTES, "image/png"))],
    )
    assert replay_ok.status_code == 200
    assert replay_ok.json()["meta"]["idempotent_replay"] is True
    assert len(replay_ok.json()["data"]["handover_evidences"]) == 1


def test_rental_handover_api_addendum_notes_and_complete_rbac_matrix(
    client: TestClient, rental_reservation_factory
):
    _, _, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51G-US3RBAC", capacity_kg=3500)

    _login(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    r_init = client.post(
        f"/api/v1/rentals/{rental.rental_code}/reserve",
        json={"truck_id": truck.id, "start_time": s1, "end_time": e1, "version": 1},
    ).json()["data"]

    # Confirm handover
    now_str = datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M")
    ho = client.post(
        f"/api/v1/rentals/{rental.rental_code}/handover",
        data={
            "actual_handover_at": now_str,
            "receiver_name": "Lê Minh Giám Sát",
            "odometer_km": "10200",
            "body_condition": "Nguyên vẹn",
            "fuel_level": "Đầy",
            "accessories": "Đủ",
            "idempotency_key": "us3-rbac-key",
            "version": str(r_init["version"]),
        },
        files=[("files", ("doc.png", PNG_BYTES, "image/png"))],
    ).json()["data"]
    ev_id = ho["handover_evidences"][0]["id"]

    # 1. DSP appends addendum note; XSS script note rejected 422/400
    bad_note = client.post(
        f"/api/v1/rentals/{rental.rental_code}/handover-notes",
        json={"note": "<script>alert(1)</script> ghi chú độc hại"},
    )
    assert bad_note.status_code in (400, 422)

    ok_note = client.post(
        f"/api/v1/rentals/{rental.rental_code}/handover-notes",
        json={"note": "Ghi chú bổ sung hợp lệ có tác giả và dấu thời gian."},
    )
    assert ok_note.status_code == 200
    ok_data = ok_note.json()["data"]
    assert len(ok_data["handover_notes"]) == 1
    assert ok_data["handover_notes"][0]["author_username"] == "dsp_test"

    # 2. Anonymous -> 401 across handover, notes, and evidence download
    client.get("/logout", follow_redirects=False)
    assert client.post(
        f"/api/v1/rentals/{rental.rental_code}/handover",
        data={"actual_handover_at": now_str, "receiver_name": "X", "odometer_km": "1", "body_condition": "X", "fuel_level": "X", "accessories": "X", "version": "1"},
        files=[("files", ("x.png", PNG_BYTES, "image/png"))],
    ).status_code == 401
    assert client.post(f"/api/v1/rentals/{rental.rental_code}/handover-notes", json={"note": "Chưa đăng nhập"}).status_code == 401
    assert client.get(f"/api/v1/rentals/{rental.rental_code}/evidence/{ev_id}/download").status_code == 401

    # 3. Complete RBAC matrix: SAL/MGR read + download only (403 on write); WHS/FIN/ADM 403 on read & write
    for uname in ("sal_test", "mgr_test", "whs_test", "fin_test", "adm_test"):
        _login(client, uname)
        assert client.post(
            f"/api/v1/rentals/{rental.rental_code}/handover",
            data={"actual_handover_at": now_str, "receiver_name": "X", "odometer_km": "1", "body_condition": "X", "fuel_level": "X", "accessories": "X", "version": str(ho["version"])},
            files=[("files", ("x.png", PNG_BYTES, "image/png"))],
        ).status_code == 403
        assert client.post(
            f"/api/v1/rentals/{rental.rental_code}/handover-notes",
            json={"note": "Thử ghi chú trái quyền"},
        ).status_code == 403
        dl_status = client.get(f"/api/v1/rentals/{rental.rental_code}/evidence/{ev_id}/download").status_code
        if uname in ("sal_test", "mgr_test"):
            assert dl_status == 200
        else:
            assert dl_status == 403


