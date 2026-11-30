from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _login(client: TestClient, username: str) -> None:
    res = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def test_rentals_api_list_filter_and_reserve_happy_path(
    client: TestClient, rental_reservation_factory
):
    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](
        plate_number="51E-35100", truck_type="Xe tải 3.5T", capacity_kg=3500
    )

    _login(client, "dsp_test")

    list_res = client.get(f"/api/v1/rentals?status=UNASSIGNED&search={rental.rental_code}")
    assert list_res.status_code == 200
    list_body = list_res.json()
    assert list_body["success"] is True
    assert list_body["meta"]["total_items"] == 1
    assert list_body["data"][0]["order_code"] == order_row.order_code

    detail_res = client.get(f"/api/v1/rentals/{rental.rental_code}")
    assert detail_res.status_code == 200
    detail_data = detail_res.json()["data"]
    assert detail_data["can_reserve"] is True

    start_iso = (datetime.now(HCM_TZ) + timedelta(hours=36)).strftime("%Y-%m-%dT%H:%M")
    end_iso = (datetime.now(HCM_TZ) + timedelta(hours=60)).strftime("%Y-%m-%dT%H:%M")
    avail_res = client.get(
        f"/api/v1/rentals/{rental.rental_code}/available-trucks",
        params={
            "truck_type": "3.5T",
            "min_capacity_kg": 3000,
            "start_time": start_iso,
            "end_time": end_iso,
        },
    )
    assert avail_res.status_code == 200
    avail_items = avail_res.json()["data"]
    assert any(t["id"] == truck.id for t in avail_items)

    reserve_res = client.post(
        f"/api/v1/rentals/{rental.rental_code}/reserve",
        json={
            "truck_id": truck.id,
            "start_time": start_iso,
            "end_time": end_iso,
            "notes": "Giữ xe theo hợp đồng thuê tự lái",
            "version": detail_data["version"],
        },
    )
    assert reserve_res.status_code == 200
    res_data = reserve_res.json()["data"]
    assert res_data["status"] == "RESERVED"
    assert res_data["assigned_truck_id"] == truck.id
    assert res_data["assigned_truck_plate"] == "51E-35100"
    assert len(res_data["audit_logs"]) == 1
    assert res_data["audit_logs"][0]["action"] == "RESERVE_CREATED"


def test_rentals_api_conflict_409_validation_400_idempotency_and_rbac_matrix(
    client: TestClient, test_app, rental_reservation_factory
):
    _, _, rental1 = rental_reservation_factory["create_rental"]()
    _, _, rental2 = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51E-88001", capacity_kg=5000)

    start_iso = (datetime.now(HCM_TZ) + timedelta(hours=36)).strftime("%Y-%m-%dT%H:%M")
    end_iso = (datetime.now(HCM_TZ) + timedelta(hours=60)).strftime("%Y-%m-%dT%H:%M")

    # 1. Anonymous caller -> 401
    with TestClient(test_app) as anon:
        assert anon.get("/api/v1/rentals").status_code == 401
        assert anon.get(f"/api/v1/rentals/{rental1.rental_code}/available-trucks").status_code == 401
        assert anon.post(
            f"/api/v1/rentals/{rental1.rental_code}/reserve",
            json={"truck_id": truck.id, "start_time": start_iso, "end_time": end_iso, "version": 1},
        ).status_code == 401

    # 2. Read allowed for SAL/MGR; forbidden for WHS/FIN/ADM; write/search forbidden for ALL non-DSP
    for role_user in ("whs_test", "fin_test", "adm_test"):
        _login(client, role_user)
        assert client.get("/api/v1/rentals").status_code == 403
        assert client.get(f"/api/v1/rentals/{rental1.rental_code}").status_code == 403

    for role_user in ("sal_test", "mgr_test"):
        _login(client, role_user)
        assert client.get("/api/v1/rentals").status_code == 200
        d = client.get(f"/api/v1/rentals/{rental1.rental_code}")
        assert d.status_code == 200
        assert d.json()["data"]["can_reserve"] is False
        assert client.get(f"/api/v1/rentals/{rental1.rental_code}/available-trucks").status_code == 403
        assert client.post(
            f"/api/v1/rentals/{rental1.rental_code}/reserve",
            json={"truck_id": truck.id, "start_time": start_iso, "end_time": end_iso, "version": 1},
        ).status_code == 403

    # 3. DSP reserves rental1 -> idempotent replay -> overlapping rental2 returns 409 ScheduleConflictError
    _login(client, "dsp_test")
    assert client.post(
        f"/api/v1/rentals/{rental1.rental_code}/reserve",
        json={"truck_id": truck.id, "start_time": end_iso, "end_time": start_iso, "version": 1},
    ).status_code == 400

    ok_res = client.post(
        f"/api/v1/rentals/{rental1.rental_code}/reserve",
        json={"truck_id": truck.id, "start_time": start_iso, "end_time": end_iso, "version": 1},
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["meta"]["idempotent_replay"] is False

    replay_res = client.post(
        f"/api/v1/rentals/{rental1.rental_code}/reserve",
        json={"truck_id": truck.id, "start_time": start_iso, "end_time": end_iso, "version": 1},
    )
    assert replay_res.status_code == 200
    assert replay_res.json()["data"]["idempotent_replay"] is True

    conflict_res = client.post(
        f"/api/v1/rentals/{rental2.rental_code}/reserve",
        json={"truck_id": truck.id, "start_time": start_iso, "end_time": end_iso, "version": 1},
    )
    assert conflict_res.status_code == 409
    c_body = conflict_res.json()
    assert c_body["data"]["conflicting_bookings"][0]["reference_code"] == rental1.rental_code

