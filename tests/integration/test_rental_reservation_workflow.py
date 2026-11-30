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


def test_ssr_rental_search_reserve_schedule_and_sales_order_sync(
    client: TestClient, rental_reservation_factory
):
    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](
        plate_number="51F-50001", truck_type="Xe tải 5T", capacity_kg=5000
    )

    _login_ssr(client, "dsp_test")

    list_page = client.get(f"/rentals?search={rental.rental_code}")
    assert list_page.status_code == 200
    assert rental.rental_code in list_page.text
    assert order_row.order_code in list_page.text

    start_val = (datetime.now(HCM_TZ) + timedelta(hours=28)).strftime("%Y-%m-%dT%H:%M")
    end_val = (datetime.now(HCM_TZ) + timedelta(hours=52)).strftime("%Y-%m-%dT%H:%M")

    detail_page = client.get(
        f"/rentals/{rental.rental_code}",
        params={
            "truck_type": "5T",
            "min_capacity_kg": "4000",
            "start_time": start_val,
            "end_time": end_val,
        },
    )
    assert detail_page.status_code == 200
    assert "51F-50001" in detail_page.text

    reserve_res = client.post(
        f"/rentals/{rental.rental_code}/reserve",
        data={
            "truck_id": str(truck.id),
            "start_time": start_val,
            "end_time": end_val,
            "notes": "Giữ xe 5T cho đơn thuê",
            "version": str(rental.version),
        },
        follow_redirects=False,
    )
    assert reserve_res.status_code == 303
    assert "reserved=1" in reserve_res.headers["location"]

    after_page = client.get(reserve_res.headers["location"])
    assert after_page.status_code == 200
    assert "RESERVED" in after_page.text
    assert "51F-50001" in after_page.text

    # Shared /schedule displays RENTAL booking
    sched_page = client.get(f"/schedule?resource_type=truck&resource_id={truck.id}")
    assert sched_page.status_code == 200
    assert rental.rental_code in sched_page.text
    assert "RENTAL" in sched_page.text

    # SAL/MGR /sales/orders/{order_code} reflects RESERVED assignment cleanly
    _login_ssr(client, "sal_test")
    sal_order = client.get(f"/sales/orders/{order_row.order_code}")
    assert sal_order.status_code == 200
    assert "RESERVED" in sal_order.text
    assert "51F-50001" in sal_order.text


def test_ssr_409_conflict_rendering_sal_mgr_readonly_and_pub04_isolation(
    client: TestClient, db_session, seed_test_users, rental_reservation_factory
):
    from src.services.lookup_token_service import LookupTokenService

    detail1, _, rental1 = rental_reservation_factory["create_rental"]()
    _, _, rental2 = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51F-99901", capacity_kg=5000)

    start_val = (datetime.now(HCM_TZ) + timedelta(hours=32)).strftime("%Y-%m-%dT%H:%M")
    end_val = (datetime.now(HCM_TZ) + timedelta(hours=56)).strftime("%Y-%m-%dT%H:%M")

    # 1. DSP reserves rental1, then submits rental2 against SAME truck -> HTTP 409 conflict table rendered + form notes preserved
    _login_ssr(client, "dsp_test")
    ok = client.post(
        f"/rentals/{rental1.rental_code}/reserve",
        data={
            "truck_id": str(truck.id),
            "start_time": start_val,
            "end_time": end_val,
            "notes": "Giữ cho đơn 1",
            "version": "1",
        },
        follow_redirects=False,
    )
    assert ok.status_code == 303

    c409 = client.post(
        f"/rentals/{rental2.rental_code}/reserve",
        data={
            "truck_id": str(truck.id),
            "start_time": start_val,
            "end_time": end_val,
            "notes": "Ghi chú giữ nguyên khi 409",
            "version": "1",
        },
        follow_redirects=False,
    )
    assert c409.status_code == 409
    assert rental1.rental_code in c409.text
    assert "Ghi chú giữ nguyên khi 409" in c409.text

    # 2. SAL & MGR read-only check on /rentals/{rental_code} and 403 when attempting SSR POST reserve
    for ro_user in ("sal_test", "mgr_test"):
        _login_ssr(client, ro_user)
        ro_page = client.get(f"/rentals/{rental2.rental_code}")
        assert ro_page.status_code == 200
        assert "Chế độ chỉ đọc" in ro_page.text
        assert "Xác Nhận Giữ Xe (RNT-01)" not in ro_page.text
        ro_post = client.post(
            f"/rentals/{rental2.rental_code}/reserve",
            data={"truck_id": str(truck.id), "start_time": start_val, "end_time": end_val, "version": "1"},
            follow_redirects=False,
        )
        assert ro_post.status_code == 403

    # 3. BR-18 Privacy: PUB-04 never exposes assigned truck plate or internal rental notes
    token_svc = LookupTokenService(db_session)
    raw_token = token_svc.reissue_token_by_sal(
        detail1.request_code,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
        reason="Kiểm tra PUB-04 BR-18",
    ).lookup_token
    db_session.commit()
    client.get("/logout", follow_redirects=False)
    pub_res = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": detail1.order_code, "lookup_token": raw_token},
    )
    assert pub_res.status_code == 200
    assert "51F-99901" not in pub_res.text
    assert "Giữ cho đơn 1" not in pub_res.text

