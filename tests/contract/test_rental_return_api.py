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


def test_rental_return_api_happy_path_validation_and_download(
    client: TestClient, rental_reservation_factory
):
    _, _, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51G-RETAPI1", capacity_kg=3500)

    _login(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    r_res = client.post(
        f"/api/v1/rentals/{rental.rental_code}/reserve",
        json={"truck_id": truck.id, "start_time": s1, "end_time": e1, "version": 1},
    ).json()["data"]

    ho = client.post(
        f"/api/v1/rentals/{rental.rental_code}/handover",
        data={
            "actual_handover_at": s1,
            "receiver_name": "Bên Nhận API",
            "odometer_km": "10000",
            "body_condition": "Nguyên vẹn lúc giao",
            "fuel_level": "Đầy",
            "accessories": "Đủ",
            "version": str(r_res["version"]),
        },
        files=[("files", ("ho.png", PNG_BYTES, "image/png"))],
    ).json()["data"]

    # 1. Invalid ODO < handover_odometer_km -> 400
    now_str = datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M")
    bad_odo = client.post(
        f"/api/v1/rentals/{rental.rental_code}/return",
        data={
            "actual_return_at": now_str,
            "return_person_name": "Bên Trả",
            "return_odometer_km": "9900",
            "return_body_condition": "Tốt",
            "return_fuel_level": "1/2",
            "return_accessories": "Đủ",
            "version": str(ho["version"]),
        },
        files=[("files", ("ret.png", PNG_BYTES, "image/png"))],
    )
    assert bad_odo.status_code == 400

    # 2. Valid return -> 200 & handover evidence + return evidence kept separately
    ok_ret = client.post(
        f"/api/v1/rentals/{rental.rental_code}/return",
        data={
            "actual_return_at": now_str,
            "return_person_name": "Bên Trả API",
            "return_odometer_km": "10350",
            "return_body_condition": "Bình thường",
            "return_fuel_level": "1/2 bình",
            "return_accessories": "Đủ phụ kiện",
            "idempotency_key": "api-ret-1",
            "version": str(ho["version"]),
        },
        files=[("files", ("ret.png", PNG_BYTES, "image/png"))],
    )
    assert ok_ret.status_code == 200
    d = ok_ret.json()["data"]
    assert d["status"] == "RETURNED"
    assert d["order_status"] == "IN_PROGRESS"
    assert d["distance_traveled_km"] == 350
    assert d["handover_odometer_km"] == 10000
    assert len(d["handover_evidences"]) == 1
    assert len(d["return_evidences"]) == 1

    # Download RETURN evidence works
    dl = client.get(d["return_evidences"][0]["download_url"])
    assert dl.status_code == 200
    assert dl.content == PNG_BYTES


def test_rental_return_api_overdue_late_sal08_maintenance_and_rbac_matrix(
    client: TestClient, db_session, rental_reservation_factory
):
    from datetime import timezone
    from src.models.booking import BookingStatus, ResourceBooking
    from src.models.rental_record import RentalRecord

    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51G-US2US3", capacity_kg=3500)

    _login(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    r_res = client.post(
        f"/api/v1/rentals/{rental.rental_code}/reserve",
        json={"truck_id": truck.id, "start_time": s1, "end_time": e1, "version": 1},
    ).json()["data"]
    ho = client.post(
        f"/api/v1/rentals/{rental.rental_code}/handover",
        data={
            "actual_handover_at": s1,
            "receiver_name": "Bên Nhận",
            "odometer_km": "1000",
            "body_condition": "Tốt",
            "fuel_level": "Đầy",
            "accessories": "Đủ",
            "version": str(r_res["version"]),
        },
        files=[("files", ("ho.png", PNG_BYTES, "image/png"))],
    ).json()["data"]

    # Force reserved_end_time into past so rental is overdue
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    r_row = db_session.query(RentalRecord).filter(RentalRecord.id == rental.id).one()
    r_row.reserved_start_time = now_utc - timedelta(hours=10)
    r_row.reserved_end_time = now_utc - timedelta(hours=2)
    r_row.actual_handover_at = now_utc - timedelta(hours=10)
    b_row = db_session.query(ResourceBooking).filter(ResourceBooking.reference_code == rental.rental_code).one()
    b_row.start_time = now_utc - timedelta(hours=10)
    b_row.end_time = now_utc - timedelta(hours=2)
    db_session.commit()

    ov_api = client.get(f"/api/v1/rentals/{rental.rental_code}").json()["data"]
    assert ov_api["is_overdue"] is True
    assert ov_api["overdue_minutes"] >= 120

    # Late return + needs_maintenance=true -> 200, truck MAINTENANCE, late_minutes >= 120
    now_str = datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M")
    ret = client.post(
        f"/api/v1/rentals/{rental.rental_code}/return",
        data={
            "actual_return_at": now_str,
            "return_person_name": "Trả Muộn",
            "return_odometer_km": "1200",
            "return_body_condition": "Xước nhẹ",
            "return_fuel_level": "1/4",
            "return_accessories": "Đủ",
            "needs_maintenance": "true",
            "maintenance_note": "Sơn lại cản trước",
            "idempotency_key": "api-ret-us23",
            "version": str(ho["version"]),
        },
        files=[("files", ("ret.png", PNG_BYTES, "image/png"))],
    )
    assert ret.status_code == 200
    d_ret = ret.json()["data"]
    assert d_ret["late_minutes"] >= 119
    assert d_ret["maintenance_applied"] is True
    ev_id = d_ret["return_evidences"][0]["id"]

    # Replay with same idempotency_key -> 200 meta.idempotent_replay=True
    rep = client.post(
        f"/api/v1/rentals/{rental.rental_code}/return",
        data={
            "actual_return_at": now_str,
            "return_person_name": "Trả Muộn",
            "return_odometer_km": "1200",
            "return_body_condition": "Xước nhẹ",
            "return_fuel_level": "1/4",
            "return_accessories": "Đủ",
            "idempotency_key": "api-ret-us23",
            "version": str(ho["version"]),
        },
        files=[("files", ("ret.png", PNG_BYTES, "image/png"))],
    )
    assert rep.status_code == 200
    assert rep.json()["meta"]["idempotent_replay"] is True

    # SAL-08 surcharge created by DSP -> reflected on RentalDetail.surcharge_count
    sur = client.post(
        f"/api/v1/sales/orders/{order_row.order_code}/surcharges",
        data={
            "reason": "Phụ phí trả xe muộn 2 giờ theo đề xuất DSP",
            "amount_vnd": "300000",
            "notes": "Đối chiếu RNT-04 trả muộn",
        },
        files={"evidence_file": ("surcharge.png", PNG_BYTES, "image/png")},
    )
    assert sur.status_code == 201
    after_sur = client.get(f"/api/v1/rentals/{rental.rental_code}").json()["data"]
    assert after_sur["surcharge_count"] == 1
    assert after_sur["pending_surcharge_count"] == 1

    # Return addendum note API
    bad_rn = client.post(
        f"/api/v1/rentals/{rental.rental_code}/return-notes",
        json={"note": "<script>alert(1)</script>"},
    )
    assert bad_rn.status_code in (400, 422)
    ok_rn = client.post(
        f"/api/v1/rentals/{rental.rental_code}/return-notes",
        json={"note": "Ghi chú bổ sung nhận lại hợp lệ từ DSP."},
    )
    assert ok_rn.status_code == 200
    assert len(ok_rn.json()["data"]["return_notes"]) == 1

    # Complete 401/403 RBAC matrix
    client.get("/logout", follow_redirects=False)
    assert client.post(
        f"/api/v1/rentals/{rental.rental_code}/return",
        data={"actual_return_at": now_str, "return_person_name": "X", "return_odometer_km": "1", "return_body_condition": "X", "return_fuel_level": "X", "return_accessories": "X", "version": "1"},
        files=[("files", ("x.png", PNG_BYTES, "image/png"))],
    ).status_code == 401
    assert client.post(f"/api/v1/rentals/{rental.rental_code}/return-notes", json={"note": "Anon note"}).status_code == 401

    for uname in ("sal_test", "mgr_test", "whs_test", "fin_test", "adm_test"):
        _login(client, uname)
        assert client.post(
            f"/api/v1/rentals/{rental.rental_code}/return",
            data={"actual_return_at": now_str, "return_person_name": "X", "return_odometer_km": "1", "return_body_condition": "X", "return_fuel_level": "X", "return_accessories": "X", "version": "1"},
            files=[("files", ("x.png", PNG_BYTES, "image/png"))],
        ).status_code == 403
        assert client.post(
            f"/api/v1/rentals/{rental.rental_code}/return-notes",
            json={"note": "Trái quyền"},
        ).status_code == 403
        dl_st = client.get(f"/api/v1/rentals/{rental.rental_code}/evidence/{ev_id}/download").status_code
        assert dl_st == (200 if uname in ("sal_test", "mgr_test") else 403)

