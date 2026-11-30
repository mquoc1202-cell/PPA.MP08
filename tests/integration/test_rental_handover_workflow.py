from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from fastapi.testclient import TestClient

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _login_ssr(client: TestClient, username: str) -> None:
    res = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def test_ssr_handover_confirmation_form_retention_and_schedule_order_sync(
    client: TestClient, rental_reservation_factory
):
    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51H-SSRHO1", capacity_kg=3500)

    _login_ssr(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    res_post = client.post(
        f"/rentals/{rental.rental_code}/reserve",
        data={"truck_id": str(truck.id), "start_time": s1, "end_time": e1, "version": "1"},
        follow_redirects=False,
    )
    assert res_post.status_code == 303

    # Detail page displays RNT-03 handover form for RESERVED rental
    detail_page = client.get(f"/rentals/{rental.rental_code}")
    assert detail_page.status_code == 200
    assert 'action="/rentals/' + rental.rental_code + '/handover"' in detail_page.text

    # 1. SSR 400 on invalid attachment retains valid form values
    bad_ssr = client.post(
        f"/rentals/{rental.rental_code}/handover",
        data={
            "actual_handover_at": s1,
            "receiver_name": "Người Nhận Cần Giữ Lại",
            "receiver_phone": "0912345678",
            "odometer_km": "8800",
            "body_condition": "Thân xe nguyên trạng giữ lại",
            "fuel_level": "Đầy bình",
            "accessories": "Bánh dự phòng giữ lại",
            "idempotency_key": "ssr-bad-key",
            "version": "2",
        },
        files=[("files", ("fake.png", b"not-a-real-png", "image/png"))],
        follow_redirects=False,
    )
    assert bad_ssr.status_code == 400
    assert "Người Nhận Cần Giữ Lại" in bad_ssr.text
    assert "Thân xe nguyên trạng giữ lại" in bad_ssr.text

    # 2. Valid SSR handover -> 303 & updates /schedule + /sales/orders/{order_code}
    now_str = datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M")
    ok_ssr = client.post(
        f"/rentals/{rental.rental_code}/handover",
        data={
            "actual_handover_at": now_str,
            "receiver_name": "Phạm Văn Giao Nhận",
            "receiver_phone": "0912345678",
            "odometer_km": "8800",
            "body_condition": "Thân xe tốt không móp méo",
            "fuel_level": "4/4 bình",
            "accessories": "Lốp dự phòng, bộ dụng cụ, bình cứu hỏa",
            "idempotency_key": "ssr-ok-key-1",
            "version": "2",
        },
        files=[("files", ("handover_ok.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )
    assert ok_ssr.status_code == 303
    assert "handed_over=1" in ok_ssr.headers["location"]

    after_page = client.get(ok_ssr.headers["location"])
    assert "HANDED_OVER" in after_page.text
    assert "Phạm Văn Giao Nhận" in after_page.text
    assert "8.800" in after_page.text or "8800" in after_page.text

    # /schedule displays IN_PROGRESS ("ĐANG THỰC HIỆN") booking for the truck
    sched = client.get(f"/schedule?resource_type=truck&resource_id={truck.id}")
    assert rental.rental_code in sched.text
    assert "ĐANG THỰC HIỆN" in sched.text

    # /sales/orders/{order_code} shows IN_PROGRESS & HANDED_OVER
    _login_ssr(client, "sal_test")
    so_page = client.get(f"/sales/orders/{order_row.order_code}")
    assert "Đơn: IN_PROGRESS" in so_page.text
    assert "Vận hành: HANDED_OVER" in so_page.text


def test_ssr_us2_out_of_window_then_rnt02_modify_and_idempotent_double_submit(
    client: TestClient, rental_reservation_factory
):
    _, _, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51H-SSRUS2", capacity_kg=3500)

    _login_ssr(client, "dsp_test")
    f_start = (datetime.now(HCM_TZ) + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M")
    f_end = (datetime.now(HCM_TZ) + timedelta(hours=27)).strftime("%Y-%m-%dT%H:%M")
    client.post(
        f"/rentals/{rental.rental_code}/reserve",
        data={"truck_id": str(truck.id), "start_time": f_start, "end_time": f_end, "version": "1"},
        follow_redirects=False,
    )

    now_str = datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M")
    # 1. Handover outside reserved window fails 400 and preserves input
    oow = client.post(
        f"/rentals/{rental.rental_code}/handover",
        data={
            "actual_handover_at": now_str,
            "receiver_name": "Nhận Ngoài Khung",
            "odometer_km": "120",
            "body_condition": "Tốt giữ lại",
            "fuel_level": "Đầy",
            "accessories": "Đủ",
            "idempotency_key": "ssr-us2-key",
            "version": "2",
        },
        files=[("files", ("p.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )
    assert oow.status_code == 400
    assert "Nhận Ngoài Khung" in oow.text
    assert "RNT-02" in oow.text

    # 2. Reschedule via RNT-02 then confirm handover + idempotent double submit -> ?handed_over=1&replay=1
    s_new = (datetime.now(HCM_TZ) - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M")
    mod = client.post(
        f"/rentals/{rental.rental_code}/modify-reservation",
        data={
            "truck_id": str(truck.id),
            "start_time": s_new,
            "end_time": f_end,
            "reason": "Khách nhận sớm nên đổi lịch giữ",
            "customer_communication_note": "Đã xác nhận với khách qua điện thoại",
            "version": "2",
        },
        follow_redirects=False,
    )
    assert mod.status_code == 303

    ho1 = client.post(
        f"/rentals/{rental.rental_code}/handover",
        data={
            "actual_handover_at": now_str,
            "receiver_name": "Nhận Đúng Khung",
            "odometer_km": "120",
            "body_condition": "Tốt",
            "fuel_level": "Đầy",
            "accessories": "Đủ",
            "idempotency_key": "ssr-us2-key",
            "version": "3",
        },
        files=[("files", ("p.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )
    assert ho1.status_code == 303
    assert "handed_over=1" in ho1.headers["location"]

    ho_replay = client.post(
        f"/rentals/{rental.rental_code}/handover",
        data={
            "actual_handover_at": now_str,
            "receiver_name": "Nhận Đúng Khung",
            "odometer_km": "120",
            "body_condition": "Tốt",
            "fuel_level": "Đầy",
            "accessories": "Đủ",
            "idempotency_key": "ssr-us2-key",
            "version": "3",
        },
        files=[("files", ("p.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )
    assert ho_replay.status_code == 303
    assert "replay=1" in ho_replay.headers["location"]


def test_ssr_us3_addendum_xss_sal_mgr_readonly_and_pub04_isolation(
    client: TestClient, db_session, rental_reservation_factory
):
    from src.models.service_request import ServiceRequest

    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51H-SSRUS3", capacity_kg=3500)

    _login_ssr(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    client.post(
        f"/rentals/{rental.rental_code}/reserve",
        data={"truck_id": str(truck.id), "start_time": s1, "end_time": e1, "version": "1"},
        follow_redirects=False,
    )

    now_str = datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M")
    client.post(
        f"/rentals/{rental.rental_code}/handover",
        data={
            "actual_handover_at": now_str,
            "receiver_name": "SECRET_RECIPIENT_TPL",
            "receiver_phone": "0988777666",
            "odometer_km": "44321",
            "body_condition": "SECRET_BODY_SCRATCH_INFO",
            "fuel_level": "SECRET_FUEL_QUARTER",
            "accessories": "SECRET_ACCESSORIES_KIT",
            "idempotency_key": "ssr-us3-key",
            "version": "2",
        },
        files=[("files", ("secret_ho_photo.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )

    # 1. Invalid addendum note preserves input with HTTP 400
    bad_note = client.post(
        f"/rentals/{rental.rental_code}/handover-notes",
        data={"note": "<script>x</script>"},
        follow_redirects=False,
    )
    assert bad_note.status_code == 400
    assert "<script>x</script>" not in bad_note.text or "&lt;script&gt;" in bad_note.text

    # Valid addendum note redirects 303
    ok_note = client.post(
        f"/rentals/{rental.rental_code}/handover-notes",
        data={"note": "INTERNAL_ADDENDUM_NOTE_ABC123"},
        follow_redirects=False,
    )
    assert ok_note.status_code == 303
    after_note = client.get(ok_note.headers["location"])
    assert "INTERNAL_ADDENDUM_NOTE_ABC123" in after_note.text

    # 2. SAL & MGR see read-only confirmed protocol & can download evidence, without DSP write forms, and get 403 on SSR POST
    for ro_user in ("sal_test", "mgr_test"):
        _login_ssr(client, ro_user)
        ro_page = client.get(f"/rentals/{rental.rental_code}")
        assert ro_page.status_code == 200
        assert "SECRET_RECIPIENT_TPL" in ro_page.text
        assert "INTERNAL_ADDENDUM_NOTE_ABC123" in ro_page.text
        assert f'action="/rentals/{rental.rental_code}/handover"' not in ro_page.text
        assert f'action="/rentals/{rental.rental_code}/handover-notes"' not in ro_page.text
        assert client.post(
            f"/rentals/{rental.rental_code}/handover-notes",
            data={"note": "Trái quyền"},
            follow_redirects=False,
        ).status_code == 403

    # 3. PUB-04 public lookup shows safe handover milestone without internal handover details (BR-18)
    _login_ssr(client, "sal_test")
    req_code = db_session.query(ServiceRequest).filter(ServiceRequest.id == order_row.service_request_id).one().request_code
    raw_token = client.post(
        f"/api/v1/sales/requests/{req_code}/token/reissue",
        json={"reason": "Verify RNT-03 PUB-04 BR-18 isolation"},
    ).json()["data"]["lookup_token"]

    client.get("/logout", follow_redirects=False)
    pub = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": order_row.order_code, "lookup_token": raw_token},
    )
    assert pub.status_code == 200
    pub_text = pub.text
    assert "RENTAL_HANDED_OVER" in pub_text
    assert "SECRET_RECIPIENT_TPL" not in pub_text
    assert "44321" not in pub_text
    assert "SECRET_BODY_SCRATCH_INFO" not in pub_text
    assert "SECRET_FUEL_QUARTER" not in pub_text
    assert "SECRET_ACCESSORIES_KIT" not in pub_text
    assert "secret_ho_photo.png" not in pub_text
    assert "INTERNAL_ADDENDUM_NOTE_ABC123" not in pub_text
    assert "51H-SSRUS3" not in pub_text


