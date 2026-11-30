from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _login_ssr(client: TestClient, username: str) -> None:
    res = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def test_ssr_modify_reservation_and_sync_shared_schedule(
    client: TestClient, rental_reservation_factory
):
    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck_a = rental_reservation_factory["create_truck"](plate_number="51H-11101", capacity_kg=3500)
    truck_b = rental_reservation_factory["create_truck"](plate_number="51H-22202", capacity_kg=5000)

    _login_ssr(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M")
    assert (
        client.post(
            f"/rentals/{rental.rental_code}/reserve",
            data={"truck_id": str(truck_a.id), "start_time": s1, "end_time": e1, "version": "1"},
            follow_redirects=False,
        ).status_code
        == 303
    )

    page = client.get(f"/rentals/{rental.rental_code}")
    assert page.status_code == 200
    assert "51H-22202" in page.text

    s2 = (datetime.now(HCM_TZ) + timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M")
    e2 = (datetime.now(HCM_TZ) + timedelta(hours=54)).strftime("%Y-%m-%dT%H:%M")
    mod_res = client.post(
        f"/rentals/{rental.rental_code}/modify-reservation",
        data={
            "truck_id": str(truck_b.id),
            "start_time": s2,
            "end_time": e2,
            "reason": "Điều chuyển xe 51H-22202 thay cho 51H-11101",
            "customer_communication_note": "Đã thông báo khách qua email xác nhận đổi xe",
            "version": "2",
        },
        follow_redirects=False,
    )
    assert mod_res.status_code == 303
    assert "modified=1" in mod_res.headers["location"]

    after = client.get(mod_res.headers["location"])
    assert after.status_code == 200
    assert "51H-22202" in after.text
    assert "Đã thông báo khách qua email" in after.text

    # Shared /schedule clears truck_a and shows rental on truck_b
    sched_a = client.get(f"/schedule?resource_type=truck&resource_id={truck_a.id}")
    assert rental.rental_code not in sched_a.text
    sched_b = client.get(f"/schedule?resource_type=truck&resource_id={truck_b.id}")
    assert rental.rental_code in sched_b.text

    # Sales order tracking shows updated truck
    _login_ssr(client, "sal_test")
    so_page = client.get(f"/sales/orders/{order_row.order_code}")
    assert so_page.status_code == 200
    assert "51H-22202" in so_page.text


def test_ssr_modify_conflict_rollback_and_release_to_unassigned(
    client: TestClient, rental_reservation_factory
):
    _, order1, r1 = rental_reservation_factory["create_rental"]()
    _, _, r2 = rental_reservation_factory["create_rental"]()
    truck_a = rental_reservation_factory["create_truck"](plate_number="51H-SAFE1", capacity_kg=3500)
    truck_busy = rental_reservation_factory["create_truck"](plate_number="51H-CONF1", capacity_kg=5000)

    _login_ssr(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M")
    client.post(f"/rentals/{r1.rental_code}/reserve", data={"truck_id": str(truck_a.id), "start_time": s1, "end_time": e1, "version": "1"})
    client.post(f"/rentals/{r2.rental_code}/reserve", data={"truck_id": str(truck_busy.id), "start_time": s1, "end_time": e1, "version": "1"})

    # 1. SSR 409 conflict on modify preserves form inputs & keeps truck_a reserved
    c409 = client.post(
        f"/rentals/{r1.rental_code}/modify-reservation",
        data={
            "truck_id": str(truck_busy.id),
            "start_time": s1,
            "end_time": e1,
            "reason": "Lý do giữ lại khi 409",
            "customer_communication_note": "Trao đổi giữ lại khi 409",
            "version": "2",
        },
        follow_redirects=False,
    )
    assert c409.status_code == 409
    assert r2.rental_code in c409.text
    assert "Lý do giữ lại khi 409" in c409.text
    assert "51H-SAFE1" in client.get(f"/rentals/{r1.rental_code}").text

    # 2. SSR release returns r1 to UNASSIGNED, clears /schedule, leaves Order CONFIRMED
    rel = client.post(
        f"/rentals/{r1.rental_code}/release-reservation",
        data={
            "reason": "Khách hàng hoãn kế hoạch nhận xe",
            "customer_communication_note": "Đã gọi anh Bình chốt tạm bỏ giữ",
            "version": "2",
        },
        follow_redirects=False,
    )
    assert rel.status_code == 303
    assert "released=1" in rel.headers["location"]

    after = client.get(rel.headers["location"])
    assert "UNASSIGNED" in after.text
    assert r1.rental_code not in client.get(f"/schedule?resource_type=truck&resource_id={truck_a.id}").text

    _login_ssr(client, "sal_test")
    so_page = client.get(f"/sales/orders/{order1.order_code}")
    assert "Đơn: CONFIRMED" in so_page.text
    assert "Vận hành: UNASSIGNED" in so_page.text


def test_ssr_input_retention_sal_mgr_readonly_and_pub04_privacy(
    client: TestClient, db_session, rental_reservation_factory
):
    from src.models.service_request import ServiceRequest

    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck_a = rental_reservation_factory["create_truck"](plate_number="51H-PRIV1", capacity_kg=3500)
    truck_b = rental_reservation_factory["create_truck"](plate_number="51H-PRIV2", capacity_kg=5000)

    _login_ssr(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M")
    client.post(f"/rentals/{rental.rental_code}/reserve", data={"truck_id": str(truck_a.id), "start_time": s1, "end_time": e1, "version": "1"})

    # 1. SSR 400 preserves user input on missing customer_communication_note (modify & release)
    bad_mod = client.post(
        f"/rentals/{rental.rental_code}/modify-reservation",
        data={
            "truck_id": str(truck_b.id),
            "start_time": s1,
            "end_time": e1,
            "reason": "Lý do hợp lệ cần được giữ nguyên",
            "customer_communication_note": "ngắn",
            "version": "2",
        },
        follow_redirects=False,
    )
    assert bad_mod.status_code == 400
    assert "Lý do hợp lệ cần được giữ nguyên" in bad_mod.text

    bad_rel = client.post(
        f"/rentals/{rental.rental_code}/release-reservation",
        data={
            "reason": "Lý do bỏ giữ hợp lệ giữ lại",
            "customer_communication_note": "x",
            "version": "2",
        },
        follow_redirects=False,
    )
    assert bad_rel.status_code == 400
    assert "Lý do bỏ giữ hợp lệ giữ lại" in bad_rel.text

    # Perform valid swap with secret internal negotiation note & check PUB-04 isolation (BR-18)
    ok_mod = client.post(
        f"/rentals/{rental.rental_code}/modify-reservation",
        data={
            "truck_id": str(truck_b.id),
            "start_time": s1,
            "end_time": e1,
            "reason": "INTERNAL_SECRET_REASON_X99",
            "customer_communication_note": "INTERNAL_COMM_NOTE_Z88",
            "version": "2",
        },
        follow_redirects=False,
    )
    assert ok_mod.status_code == 303

    # 2. SAL & MGR see read-only page (no modify/release forms) and get 403 on SSR POST
    for ro_user in ("sal_test", "mgr_test"):
        _login_ssr(client, ro_user)
        ro_page = client.get(f"/rentals/{rental.rental_code}")
        assert ro_page.status_code == 200
        assert "51H-PRIV2" in ro_page.text
        assert 'action="/rentals/' + rental.rental_code + '/modify-reservation"' not in ro_page.text
        assert 'action="/rentals/' + rental.rental_code + '/release-reservation"' not in ro_page.text
        for ep, form_data in (
            (
                "modify-reservation",
                {
                    "truck_id": str(truck_a.id),
                    "start_time": s1,
                    "end_time": e1,
                    "reason": "Cố tình submit SSR trái quyền",
                    "customer_communication_note": "Trao đổi trái quyền",
                    "version": "3",
                },
            ),
            (
                "release-reservation",
                {
                    "reason": "Cố tình release SSR trái quyền",
                    "customer_communication_note": "Trao đổi trái quyền",
                    "version": "3",
                },
            ),
        ):
            r403 = client.post(f"/rentals/{rental.rental_code}/{ep}", data=form_data, follow_redirects=False)
            assert r403.status_code == 403

    # 3. PUB-04 lookup omits internal reason, customer_communication_note, and truck plate (BR-18)
    _login_ssr(client, "sal_test")
    req_code = db_session.query(ServiceRequest).filter(ServiceRequest.id == order_row.service_request_id).one().request_code
    tok_res = client.post(
        f"/api/v1/sales/requests/{req_code}/token/reissue",
        json={"reason": "Verify RNT-02 PUB-04 privacy isolation"},
    )
    assert tok_res.status_code == 200
    raw_token = tok_res.json()["data"]["lookup_token"]

    client.get("/logout", follow_redirects=False)
    pub = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": order_row.order_code, "lookup_token": raw_token},
    )
    assert pub.status_code == 200
    pub_text = pub.text
    assert "INTERNAL_SECRET_REASON_X99" not in pub_text
    assert "INTERNAL_COMM_NOTE_Z88" not in pub_text
    assert "51H-PRIV2" not in pub_text


