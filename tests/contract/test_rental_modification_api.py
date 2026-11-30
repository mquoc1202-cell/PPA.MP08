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


def test_rental_modification_api_available_modify_and_swap_truck(
    client: TestClient, rental_reservation_factory
):
    _, _, rental = rental_reservation_factory["create_rental"]()
    truck_a = rental_reservation_factory["create_truck"](plate_number="51G-10001", capacity_kg=3500)
    truck_b = rental_reservation_factory["create_truck"](plate_number="51G-20002", capacity_kg=5000)

    _login(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M")
    res_init = client.post(
        f"/api/v1/rentals/{rental.rental_code}/reserve",
        json={"truck_id": truck_a.id, "start_time": s1, "end_time": e1, "version": 1},
    ).json()["data"]
    assert res_init["can_modify_reservation"] is True
    assert res_init["can_release_reservation"] is True

    # mode=modify lists truck_a and truck_b
    avail = client.get(
        f"/api/v1/rentals/{rental.rental_code}/available-trucks",
        params={"mode": "modify", "start_time": s1, "end_time": e1},
    )
    assert avail.status_code == 200
    assert {t["id"] for t in avail.json()["data"]} == {truck_a.id, truck_b.id}

    s2 = (datetime.now(HCM_TZ) + timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M")
    e2 = (datetime.now(HCM_TZ) + timedelta(hours=60)).strftime("%Y-%m-%dT%H:%M")
    mod_res = client.post(
        f"/api/v1/rentals/{rental.rental_code}/modify-reservation",
        json={
            "truck_id": truck_b.id,
            "start_time": s2,
            "end_time": e2,
            "reason": "Đổi sang xe 5T cho phù hợp lịch vận hành mới",
            "customer_communication_note": "Khách hàng đồng ý đổi biển số xe qua điện thoại",
            "version": res_init["version"],
        },
    )
    assert mod_res.status_code == 200
    body = mod_res.json()["data"]
    assert body["status"] == "RESERVED"
    assert body["assigned_truck_id"] == truck_b.id
    assert body["assigned_truck_plate"] == "51G-20002"
    assert body["audit_logs"][0]["action"] == "RESERVE_UPDATED"
    assert "Khách hàng đồng ý" in (body["audit_logs"][0]["customer_communication_note"] or "")


def test_rental_modification_api_conflict_preserves_old_and_release_returns_unassigned(
    client: TestClient, rental_reservation_factory
):
    _, _, r1 = rental_reservation_factory["create_rental"]()
    _, _, r2 = rental_reservation_factory["create_rental"]()
    truck_a = rental_reservation_factory["create_truck"](plate_number="51G-KEEP1", capacity_kg=3500)
    truck_busy = rental_reservation_factory["create_truck"](plate_number="51G-BUSY1", capacity_kg=5000)

    _login(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M")
    client.post(f"/api/v1/rentals/{r1.rental_code}/reserve", json={"truck_id": truck_a.id, "start_time": s1, "end_time": e1, "version": 1})
    client.post(f"/api/v1/rentals/{r2.rental_code}/reserve", json={"truck_id": truck_busy.id, "start_time": s1, "end_time": e1, "version": 1})

    # Modify r1 -> truck_busy returns 409 Conflict with conflicting_bookings AND r1 keeps truck_a
    c409 = client.post(
        f"/api/v1/rentals/{r1.rental_code}/modify-reservation",
        json={
            "truck_id": truck_busy.id,
            "start_time": s1,
            "end_time": e1,
            "reason": "Cố đổi sang xe đang bị giữ bởi đơn khác",
            "customer_communication_note": "Thông báo dự kiến đổi",
            "version": 2,
        },
    )
    assert c409.status_code == 409
    assert c409.json()["data"]["conflicting_bookings"][0]["reference_code"] == r2.rental_code
    still_r1 = client.get(f"/api/v1/rentals/{r1.rental_code}").json()["data"]
    assert still_r1["assigned_truck_id"] == truck_a.id
    assert still_r1["status"] == "RESERVED"

    # Release r1 -> UNASSIGNED & Order stays CONFIRMED
    rel = client.post(
        f"/api/v1/rentals/{r1.rental_code}/release-reservation",
        json={
            "reason": "Khách tạm dừng lịch nhận xe để xem xét lại",
            "customer_communication_note": "Khách xác nhận tạm trả lịch giữ xe",
            "version": still_r1["version"],
        },
    )
    assert rel.status_code == 200
    rel_data = rel.json()["data"]
    assert rel_data["status"] == "UNASSIGNED"
    assert rel_data["assigned_truck_id"] is None
    assert rel_data["order_status"] == "CONFIRMED"
    assert rel_data["audit_logs"][0]["action"] == "RESERVE_RELEASED"


def test_rental_modification_api_forbids_commercial_fields_and_enforces_rbac_matrix(
    client: TestClient, rental_reservation_factory
):
    _, _, rental = rental_reservation_factory["create_rental"]()
    truck_a = rental_reservation_factory["create_truck"](plate_number="51G-RBAC1", capacity_kg=3500)
    truck_b = rental_reservation_factory["create_truck"](plate_number="51G-RBAC2", capacity_kg=5000)

    _login(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M")
    r_init = client.post(
        f"/api/v1/rentals/{rental.rental_code}/reserve",
        json={"truck_id": truck_a.id, "start_time": s1, "end_time": e1, "version": 1},
    ).json()["data"]

    # 1. Commercial immutability (extra="forbid") on modify-reservation & release-reservation
    res_extra_mod = client.post(
        f"/api/v1/rentals/{rental.rental_code}/modify-reservation",
        json={
            "truck_id": truck_b.id,
            "start_time": s1,
            "end_time": e1,
            "reason": "Thử sửa giá cùng lúc đổi xe",
            "customer_communication_note": "Trao đổi thử sửa giá",
            "version": r_init["version"],
            "locked_amount_vnd": 9999999,
            "scope_summary": "Phạm vi bị sửa trái phép",
        },
    )
    assert res_extra_mod.status_code in (400, 422)

    res_extra_rel = client.post(
        f"/api/v1/rentals/{rental.rental_code}/release-reservation",
        json={
            "reason": "Thử gửi field thương mại khi bỏ giữ",
            "customer_communication_note": "Trao đổi thử sửa giá khi bỏ giữ",
            "version": r_init["version"],
            "locked_amount_vnd": 0,
        },
    )
    assert res_extra_rel.status_code in (400, 422)

    # 2. Short reason / communication note rejected with 400/422
    res_short = client.post(
        f"/api/v1/rentals/{rental.rental_code}/modify-reservation",
        json={
            "truck_id": truck_b.id,
            "start_time": s1,
            "end_time": e1,
            "reason": "abc",
            "customer_communication_note": "ok",
            "version": r_init["version"],
        },
    )
    assert res_short.status_code in (400, 422)

    # 3. Anonymous -> 401 on both RNT-02 endpoints
    client.get("/logout", follow_redirects=False)
    for ep, body in (
        (
            "modify-reservation",
            {
                "truck_id": truck_b.id,
                "start_time": s1,
                "end_time": e1,
                "reason": "Chưa đăng nhập",
                "customer_communication_note": "Chưa đăng nhập",
                "version": r_init["version"],
            },
        ),
        (
            "release-reservation",
            {
                "reason": "Chưa đăng nhập",
                "customer_communication_note": "Chưa đăng nhập",
                "version": r_init["version"],
            },
        ),
    ):
        anon_res = client.post(f"/api/v1/rentals/{rental.rental_code}/{ep}", json=body)
        assert anon_res.status_code == 401

    # 4. Non-DSP roles -> 403 Forbidden on both RNT-02 endpoints
    for uname in ("sal_test", "mgr_test", "whs_test", "fin_test", "adm_test"):
        _login(client, uname)
        r_m = client.post(
            f"/api/v1/rentals/{rental.rental_code}/modify-reservation",
            json={
                "truck_id": truck_b.id,
                "start_time": s1,
                "end_time": e1,
                "reason": "Vai trò ngoài DSP thử đổi",
                "customer_communication_note": "Trao đổi trái quyền",
                "version": r_init["version"],
            },
        )
        assert r_m.status_code == 403
        r_r = client.post(
            f"/api/v1/rentals/{rental.rental_code}/release-reservation",
            json={
                "reason": "Vai trò ngoài DSP thử bỏ giữ",
                "customer_communication_note": "Trao đổi trái quyền",
                "version": r_init["version"],
            },
        )
        assert r_r.status_code == 403


