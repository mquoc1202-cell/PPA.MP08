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


def test_ssr_return_comparison_form_retention_and_schedule_completion(
    client: TestClient, rental_reservation_factory
):
    _, order_row, rental = rental_reservation_factory["create_rental"]()
    _, _, next_rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51H-SSRRET1", capacity_kg=3500)

    _login_ssr(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    client.post(f"/rentals/{rental.rental_code}/reserve", data={"truck_id": str(truck.id), "start_time": s1, "end_time": e1, "version": "1"}, follow_redirects=False)
    client.post(
        f"/rentals/{rental.rental_code}/handover",
        data={
            "actual_handover_at": s1,
            "receiver_name": "Người Nhận SSR",
            "odometer_km": "2000",
            "body_condition": "Thân xe nguyên trạng lúc giao",
            "fuel_level": "Đầy",
            "accessories": "Đủ",
            "version": "2",
        },
        files=[("files", ("ho.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )

    # Detail page renders return form + handover baseline comparison
    page = client.get(f"/rentals/{rental.rental_code}")
    assert page.status_code == 200
    assert f'action="/rentals/{rental.rental_code}/return"' in page.text

    # 1. Invalid ODO < 2000 returns 400 and preserves input
    now_str = datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M")
    bad = client.post(
        f"/rentals/{rental.rental_code}/return",
        data={
            "actual_return_at": now_str,
            "return_person_name": "Người Trả Cần Giữ",
            "return_odometer_km": "1500",
            "return_body_condition": "Mô tả giữ lại khi 400",
            "return_fuel_level": "1/2",
            "return_accessories": "Đủ",
            "version": "3",
        },
        files=[("files", ("ret.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )
    assert bad.status_code == 400
    assert "Người Trả Cần Giữ" in bad.text
    assert "Mô tả giữ lại khi 400" in bad.text

    # 2. Valid SSR return -> 303 ?returned=1, /schedule shows COMPLETED, next rental can reserve freed truck
    ok = client.post(
        f"/rentals/{rental.rental_code}/return",
        data={
            "actual_return_at": now_str,
            "return_person_name": "Nguyễn Trả SSR",
            "return_odometer_km": "2350",
            "return_body_condition": "Xe sạch sẽ nguyên vẹn",
            "return_fuel_level": "Đầy",
            "return_accessories": "Đủ phụ kiện",
            "idempotency_key": "ssr-ret-1",
            "version": "3",
        },
        files=[("files", ("ret.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )
    assert ok.status_code == 303
    assert "returned=1" in ok.headers["location"]

    after = client.get(ok.headers["location"])
    assert "RETURNED" in after.text
    assert "2.000" in after.text or "2000" in after.text
    assert "2.350" in after.text or "2350" in after.text
    assert "350" in after.text

    # Truck is released from /schedule active occupancy (booking transitioned IN_PROGRESS -> COMPLETED)
    sched = client.get(f"/schedule?resource_type=truck&resource_id={truck.id}")
    assert sched.status_code == 200
    assert rental.rental_code not in sched.text

    # Order stays IN_PROGRESS until RNT-05
    _login_ssr(client, "sal_test")
    so_page = client.get(f"/sales/orders/{order_row.order_code}")
    assert "Đơn: IN_PROGRESS" in so_page.text
    assert "Vận hành: RETURNED" in so_page.text

    # Next rental can reserve same truck cleanly
    _login_ssr(client, "dsp_test")
    s_next = (datetime.now(HCM_TZ) + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")
    e_next = (datetime.now(HCM_TZ) + timedelta(hours=10)).strftime("%Y-%m-%dT%H:%M")
    res_next = client.post(
        f"/rentals/{next_rental.rental_code}/reserve",
        data={"truck_id": str(truck.id), "start_time": s_next, "end_time": e_next, "version": "1"},
        follow_redirects=False,
    )
    assert res_next.status_code == 303


def test_ssr_us2_us3_overdue_late_maint_blocked_notes_rbac_and_pub04_privacy(
    client: TestClient, db_session, rental_reservation_factory
):
    from datetime import timezone
    from src.models.booking import BookingStatus, ResourceBooking, ResourceType, ServiceType
    from src.models.rental_record import RentalRecord
    from src.models.service_request import ServiceRequest

    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51H-RETPRIV", capacity_kg=3500)

    _login_ssr(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    client.post(f"/rentals/{rental.rental_code}/reserve", data={"truck_id": str(truck.id), "start_time": s1, "end_time": e1, "version": "1"}, follow_redirects=False)
    client.post(
        f"/rentals/{rental.rental_code}/handover",
        data={"actual_handover_at": s1, "receiver_name": "R3_NAME", "odometer_km": "500", "body_condition": "Tốt", "fuel_level": "Đầy", "accessories": "Đủ", "version": "2"},
        files=[("files", ("ho.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    r_row = db_session.query(RentalRecord).filter(RentalRecord.id == rental.id).one()
    r_row.reserved_start_time = now_utc - timedelta(hours=8)
    r_row.reserved_end_time = now_utc - timedelta(hours=2)
    r_row.actual_handover_at = now_utc - timedelta(hours=8)
    b_row = db_session.query(ResourceBooking).filter(ResourceBooking.reference_code == rental.rental_code).one()
    b_row.start_time = now_utc - timedelta(hours=8)
    b_row.end_time = now_utc - timedelta(hours=2)
    db_session.add(
        ResourceBooking(
            resource_type=ResourceType.TRUCK.value,
            resource_id=truck.id,
            reference_code="ORD-FUT-SSR",
            service_type=ServiceType.RENTAL.value,
            start_time=now_utc + timedelta(hours=12),
            end_time=now_utc + timedelta(hours=36),
            status=BookingStatus.CONFIRMED.value,
        )
    )
    db_session.commit()

    # Overdue appears on /rentals list and detail page
    assert "QUÁ HẠN" in client.get("/rentals").text
    assert "rnt04-overdue-banner" in client.get(f"/rentals/{rental.rental_code}").text

    # Return late WITH needs_maintenance=on while future booking exists -> ?returned=1&maint_blocked=1
    now_str = datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M")
    ret_res = client.post(
        f"/rentals/{rental.rental_code}/return",
        data={
            "actual_return_at": now_str,
            "return_person_name": "SECRET_RET_PERSON_R4",
            "return_odometer_km": "888",
            "return_body_condition": "SECRET_RET_DAMAGE_R4",
            "return_fuel_level": "SECRET_RET_FUEL_R4",
            "return_accessories": "SECRET_RET_KIT_R4",
            "needs_maintenance": "on",
            "maintenance_note": "SECRET_MAINT_NOTE_R4",
            "idempotency_key": "ssr-us23-ret",
            "version": "3",
        },
        files=[("files", ("secret_ret_evidence.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )
    assert ret_res.status_code == 303
    assert "returned=1" in ret_res.headers["location"]
    assert "maint_blocked=1" in ret_res.headers["location"]

    after_ret = client.get(ret_res.headers["location"])
    assert "RETURNED" in after_ret.text
    assert "TRẢ MUỘN" in after_ret.text
    assert "ORD-FUT-SSR" in after_ret.text
    assert "rnt04-confirmed-return" in after_ret.text

    # Idempotent SSR double-submit -> ?returned=1&replay=1
    rep_res = client.post(
        f"/rentals/{rental.rental_code}/return",
        data={
            "actual_return_at": now_str,
            "return_person_name": "SECRET_RET_PERSON_R4",
            "return_odometer_km": "888",
            "return_body_condition": "SECRET_RET_DAMAGE_R4",
            "return_fuel_level": "SECRET_RET_FUEL_R4",
            "return_accessories": "SECRET_RET_KIT_R4",
            "idempotency_key": "ssr-us23-ret",
            "version": "3",
        },
        files=[("files", ("secret_ret_evidence.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )
    assert rep_res.status_code == 303
    assert "replay=1" in rep_res.headers["location"]

    # Return addendum note: 400 preserves input & escapes XSS, 303 succeeds
    bad_note = client.post(
        f"/rentals/{rental.rental_code}/return-notes",
        data={"note": "<script>alert(9)</script>abc"},
        follow_redirects=False,
    )
    assert bad_note.status_code == 400
    assert "<script>alert(9)</script>" not in bad_note.text

    ok_note = client.post(
        f"/rentals/{rental.rental_code}/return-notes",
        data={"note": "SECRET_RETURN_NOTE_R4"},
        follow_redirects=False,
    )
    assert ok_note.status_code == 303
    assert "SECRET_RETURN_NOTE_R4" in client.get(ok_note.headers["location"]).text

    # SAL & MGR read-only view (no return form, no return-notes form) + 403 on SSR POST
    for ro_user in ("sal_test", "mgr_test"):
        _login_ssr(client, ro_user)
        ro_page = client.get(f"/rentals/{rental.rental_code}")
        assert ro_page.status_code == 200
        assert "SECRET_RET_PERSON_R4" in ro_page.text
        assert f'action="/rentals/{rental.rental_code}/return"' not in ro_page.text
        assert f'action="/rentals/{rental.rental_code}/return-notes"' not in ro_page.text
        assert client.post(
            f"/rentals/{rental.rental_code}/return-notes",
            data={"note": "Trái quyền"},
            follow_redirects=False,
        ).status_code == 403

    # PUB-04 lookup exposes RENTAL_RETURNED without leaking internal return/comparison fields (BR-18)
    _login_ssr(client, "sal_test")
    req_code = db_session.query(ServiceRequest).filter(ServiceRequest.id == order_row.service_request_id).one().request_code
    raw_token = client.post(
        f"/api/v1/sales/requests/{req_code}/token/reissue",
        json={"reason": "Verify RNT-04 PUB-04 BR-18 isolation"},
    ).json()["data"]["lookup_token"]

    client.get("/logout", follow_redirects=False)
    pub = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": order_row.order_code, "lookup_token": raw_token},
    )
    assert pub.status_code == 200
    pub_text = pub.text
    assert "RENTAL_RETURNED" in pub_text
    for secret in (
        "SECRET_RET_PERSON_R4",
        "888",
        "SECRET_RET_DAMAGE_R4",
        "SECRET_RET_FUEL_R4",
        "SECRET_RET_KIT_R4",
        "SECRET_MAINT_NOTE_R4",
        "secret_ret_evidence.png",
        "SECRET_RETURN_NOTE_R4",
        "51H-RETPRIV",
    ):
        assert secret not in pub_text

