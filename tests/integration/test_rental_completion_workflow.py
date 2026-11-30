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


def test_ssr_completion_happy_path_form_retention_and_order_sync(
    client: TestClient, db_session, rental_reservation_factory
):
    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51H-SSRCMP1", capacity_kg=3500)

    _login_ssr(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    client.post(
        f"/rentals/{rental.rental_code}/reserve",
        data={"truck_id": str(truck.id), "start_time": s1, "end_time": e1, "version": "1"},
        follow_redirects=False,
    )
    client.post(
        f"/rentals/{rental.rental_code}/handover",
        data={
            "actual_handover_at": s1,
            "receiver_name": "Nhận SSR",
            "odometer_km": "1000",
            "body_condition": "Tốt",
            "fuel_level": "Đầy",
            "accessories": "Đủ",
            "version": "2",
        },
        files=[("files", ("ho.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )
    now_str = datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M")
    client.post(
        f"/rentals/{rental.rental_code}/return",
        data={
            "actual_return_at": now_str,
            "return_person_name": "Trả SSR",
            "return_odometer_km": "1200",
            "return_body_condition": "Tốt",
            "return_fuel_level": "Đầy",
            "return_accessories": "Đủ",
            "version": "3",
        },
        files=[("files", ("ret.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )

    page = client.get(f"/rentals/{rental.rental_code}")
    assert page.status_code == 200
    assert f'action="/rentals/{rental.rental_code}/complete"' in page.text

    # XSS / invalid version returns 400/409 retaining note
    bad = client.post(
        f"/rentals/{rental.rental_code}/complete",
        data={"completion_note": "<script>alert(1)</script>", "version": "4"},
        follow_redirects=False,
    )
    assert bad.status_code == 400

    # Valid SSR complete -> 303 ?completed=1, /rentals detail & /orders detail both show COMPLETED & UNPAID preserved
    ok = client.post(
        f"/rentals/{rental.rental_code}/complete",
        data={"completion_note": "Ghi chú chốt SSR hợp lệ", "version": "4"},
        follow_redirects=False,
    )
    assert ok.status_code == 303
    assert f"/rentals/{rental.rental_code}?completed=1" in ok.headers["location"]

    after_page = client.get(ok.headers["location"])
    assert after_page.status_code == 200
    assert "COMPLETED" in after_page.text
    assert "Ghi chú chốt SSR hợp lệ" in after_page.text

    _login_ssr(client, "sal_test")
    ord_page = client.get(f"/sales/orders/{order_row.order_code}")
    assert ord_page.status_code == 200
    assert "COMPLETED" in ord_page.text
    assert "UNPAID" in ord_page.text or "Chưa thu" in ord_page.text


def test_ssr_us2_surcharge_decisions_and_readonly_payment_card(
    client: TestClient, db_session, rental_reservation_factory
):
    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51H-SSRUS2", capacity_kg=3500)
    order_row.collected_amount_vnd = 250_000
    db_session.commit()

    _login_ssr(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    client.post(f"/rentals/{rental.rental_code}/reserve", data={"truck_id": str(truck.id), "start_time": s1, "end_time": e1, "version": "1"}, follow_redirects=False)
    client.post(
        f"/rentals/{rental.rental_code}/handover",
        data={"actual_handover_at": s1, "receiver_name": "Nhận US2", "odometer_km": "1000", "body_condition": "Tốt", "fuel_level": "Đầy", "accessories": "Đủ", "version": "2"},
        files=[("files", ("ho.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )
    client.post(
        f"/rentals/{rental.rental_code}/return",
        data={"actual_return_at": datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M"), "return_person_name": "Trả US2", "return_odometer_km": "1100", "return_body_condition": "Tốt", "return_fuel_level": "Đầy", "return_accessories": "Đủ", "version": "3"},
        files=[("files", ("ret.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )

    s_app = client.post(
        f"/api/v1/sales/orders/{order_row.order_code}/surcharges",
        data={"reason": "Phụ phí chờ bốc hàng US2", "amount_vnd": "350000"},
        files={"evidence_file": ("app.png", PNG_BYTES, "image/png")},
    ).json()["data"]["surcharge_code"]
    s_rej = client.post(
        f"/api/v1/sales/orders/{order_row.order_code}/surcharges",
        data={"reason": "Phụ phí từ chối US2 SSR", "amount_vnd": "200000"},
        files={"evidence_file": ("rej.png", PNG_BYTES, "image/png")},
    ).json()["data"]["surcharge_code"]

    _login_ssr(client, "mgr_test")
    client.post(f"/api/v1/sales/surcharges/{s_app}/decision", json={"decision": "APPROVED", "review_notes": "Đồng ý US2 SSR", "version": 1})
    client.post(f"/api/v1/sales/surcharges/{s_rej}/decision", json={"decision": "REJECTED", "review_notes": "Không đồng ý US2 SSR", "version": 1})

    page = client.get(f"/rentals/{rental.rental_code}")
    assert page.status_code == 200
    assert "#rnt05-surcharges-financial" in page.text or "rnt05-surcharges-financial" in page.text
    assert "Phụ phí chờ bốc hàng US2" in page.text
    assert "Phụ phí từ chối US2 SSR" in page.text
    assert "Đồng ý US2 SSR" in page.text
    assert "PARTIALLY_PAID" in page.text
    assert "/collections" not in page.text


def test_ssr_us3_immutability_exception_workflow_rbac_and_pub04_isolation(
    client: TestClient, db_session, rental_reservation_factory
):
    from src.models.service_request import ServiceRequest

    _, order_row, rental = rental_reservation_factory["create_rental"]()
    truck = rental_reservation_factory["create_truck"](plate_number="51H-US3PRIV", capacity_kg=3500)

    _login_ssr(client, "dsp_test")
    s1 = (datetime.now(HCM_TZ) - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M")
    e1 = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    client.post(f"/rentals/{rental.rental_code}/reserve", data={"truck_id": str(truck.id), "start_time": s1, "end_time": e1, "version": "1"}, follow_redirects=False)
    client.post(
        f"/rentals/{rental.rental_code}/handover",
        data={"actual_handover_at": s1, "receiver_name": "SECRET_HO_US3", "odometer_km": "1000", "body_condition": "Tốt", "fuel_level": "Đầy", "accessories": "Đủ", "version": "2"},
        files=[("files", ("secret_ho.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )
    client.post(
        f"/rentals/{rental.rental_code}/return",
        data={"actual_return_at": datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M"), "return_person_name": "SECRET_RET_US3", "return_odometer_km": "1450", "return_body_condition": "SECRET_BODY_US3", "return_fuel_level": "1/2", "return_accessories": "Đủ", "version": "3"},
        files=[("files", ("secret_ret.png", PNG_BYTES, "image/png"))],
        follow_redirects=False,
    )
    client.post(
        f"/rentals/{rental.rental_code}/complete",
        data={"completion_note": "SECRET_COMPLETION_NOTE_US3", "version": "4"},
        follow_redirects=False,
    )

    # Complete locks out handover/return notes & completion form; opens exception form for DSP/SAL
    locked_page = client.get(f"/rentals/{rental.rental_code}")
    assert locked_page.status_code == 200
    assert f'action="/rentals/{rental.rental_code}/complete"' not in locked_page.text
    assert f'action="/rentals/{rental.rental_code}/return-notes"' not in locked_page.text
    assert f'action="/rentals/{rental.rental_code}/completion-exceptions"' in locked_page.text

    # Invalid XSS exception input returns 400 and preserves fields
    bad_ex = client.post(
        f"/rentals/{rental.rental_code}/completion-exceptions",
        data={
            "category": "ODO_ERROR",
            "title": "SECRET_TITLE_KEEP_US3",
            "description": "<script>alert(1)</script> mô tả bị giữ lại",
            "proposed_resolution": "Đề xuất xử lý ngoại lệ giữ lại form",
        },
        follow_redirects=False,
    )
    assert bad_ex.status_code == 400
    assert "SECRET_TITLE_KEEP_US3" in bad_ex.text

    # SAL submits valid SSR completion exception -> 303 ?exception_created=1
    _login_ssr(client, "sal_test")
    ok_ex = client.post(
        f"/rentals/{rental.rental_code}/completion-exceptions",
        data={
            "category": "MISSING_DOCUMENT",
            "title": "SECRET_EXC_TITLE_US3",
            "description": "SECRET_EXC_DESC_US3 bổ sung chứng từ hậu kiểm sau khi đã đóng.",
            "proposed_resolution": "SECRET_EXC_PLAN_US3 trình MGR phê duyệt lưu hồ sơ đối soát.",
        },
        files={"evidence_file": ("secret_exc.png", PNG_BYTES, "image/png")},
        follow_redirects=False,
    )
    assert ok_ex.status_code == 303
    assert "exception_created=1" in ok_ex.headers["location"]

    # Extract exception_code from page as MGR and decide APPROVED
    _login_ssr(client, "mgr_test")
    mgr_page = client.get(ok_ex.headers["location"])
    assert mgr_page.status_code == 200
    assert "SECRET_EXC_TITLE_US3" in mgr_page.text
    import re

    m = re.search(rf"/rentals/{rental.rental_code}/completion-exceptions/(RCE-[A-Z0-9-]+)/decision", mgr_page.text)
    assert m is not None
    exc_code = m.group(1)

    dec_ok = client.post(
        f"/rentals/{rental.rental_code}/completion-exceptions/{exc_code}/decision",
        data={"decision": "APPROVED", "review_notes": "SECRET_MGR_NOTE_US3 chấp thuận xử lý ngoại lệ.", "version": "1"},
        follow_redirects=False,
    )
    assert dec_ok.status_code == 303
    assert "exception_decided=1" in dec_ok.headers["location"]

    # Non-MGR cannot POST decision SSR
    _login_ssr(client, "dsp_test")
    assert client.post(
        f"/rentals/{rental.rental_code}/completion-exceptions/{exc_code}/decision",
        data={"decision": "REJECTED", "review_notes": "Thử DSP duyệt", "version": "2"},
        follow_redirects=False,
    ).status_code == 403

    # PUB-04 exposes RENTAL_COMPLETED & COMPLETED overall status without leaking internal details (BR-18)
    _login_ssr(client, "sal_test")
    req_code = db_session.query(ServiceRequest).filter(ServiceRequest.id == order_row.service_request_id).one().request_code
    raw_token = client.post(
        f"/api/v1/sales/requests/{req_code}/token/reissue",
        json={"reason": "Verify RNT-05 PUB-04 BR-18 isolation"},
    ).json()["data"]["lookup_token"]

    client.get("/logout", follow_redirects=False)
    pub = client.post(
        "/api/v1/public/lookup",
        json={"lookup_code": order_row.order_code, "lookup_token": raw_token},
    )
    assert pub.status_code == 200
    pub_json = pub.json()["data"]
    assert pub_json["public_status"] == "COMPLETED"
    pub_text = pub.text
    assert "RENTAL_COMPLETED" in pub_text
    for secret in (
        "SECRET_HO_US3",
        "SECRET_RET_US3",
        "SECRET_BODY_US3",
        "SECRET_COMPLETION_NOTE_US3",
        "SECRET_EXC_TITLE_US3",
        "SECRET_EXC_DESC_US3",
        "SECRET_EXC_PLAN_US3",
        "SECRET_MGR_NOTE_US3",
        "51H-US3PRIV",
        "1450",
    ):
        assert secret not in pub_text
