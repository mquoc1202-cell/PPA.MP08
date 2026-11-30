from fastapi.testclient import TestClient


def _login_ssr(client: TestClient, username: str) -> None:
    res = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def test_ssr_sal_propose_and_mgr_cancel_across_all_service_types(
    client: TestClient, cancellation_order_factory
):
    for service_type, with_booking in [
        ("FREIGHT", True),
        ("RENTAL", True),
        ("WAREHOUSE", False),
    ]:
        detail = cancellation_order_factory(service_type, with_booking=with_booking)

        _login_ssr(client, "sal_test")
        prop_res = client.post(
            f"/sales/orders/{detail.order_code}/cancel-requests",
            data={
                "reason": f"Khách đề nghị hủy đơn {service_type} trước vận hành",
                "impact_summary": "Chưa thực hiện ngoài hiện trường",
            },
            follow_redirects=False,
        )
        assert prop_res.status_code == 303
        assert "cancel_proposed=" in prop_res.headers["location"]

        _login_ssr(client, "mgr_test")
        page = client.get(f"/sales/orders/{detail.order_code}")
        assert page.status_code == 200
        assert "PENDING_REVIEW" in page.text

        cancel_res = client.post(
            f"/sales/orders/{detail.order_code}/cancel",
            data={
                "reason": f"MGR xác nhận hủy đơn {service_type} trước khi triển khai",
                "version": str(detail.version),
            },
            follow_redirects=False,
        )
        assert cancel_res.status_code == 303
        assert "cancelled=1" in cancel_res.headers["location"]

        after = client.get(cancel_res.headers["location"])
        assert after.status_code == 200
        assert "CANCELLED" in after.text
        assert "MGR xác nhận hủy đơn" in after.text


def test_ssr_rejection_surcharge_block_and_form_preservation(
    client: TestClient, db_session, seed_test_users, cancellation_order_factory, tmp_path, monkeypatch
):
    from src.services.surcharge_service import SurchargeService

    monkeypatch.setenv("SURCHARGE_EVIDENCE_UPLOAD_DIR", str(tmp_path))
    detail = cancellation_order_factory("FREIGHT", with_booking=False)

    # 1. Invalid short reason on SAL SSR proposal -> HTTP 400 preserving input
    _login_ssr(client, "sal_test")
    bad_prop = client.post(
        f"/sales/orders/{detail.order_code}/cancel-requests",
        data={"reason": "abc", "impact_summary": "Giữ lại thông tin ảnh hưởng"},
        follow_redirects=False,
    )
    assert bad_prop.status_code == 400
    assert "Giữ lại thông tin ảnh hưởng" in bad_prop.text

    # Valid SAL proposal -> PENDING_REVIEW
    ok_prop = client.post(
        f"/sales/orders/{detail.order_code}/cancel-requests",
        data={"reason": "Khách dự kiến đổi kho nhận hàng"},
        follow_redirects=False,
    )
    assert ok_prop.status_code == 303
    cancel_code = ok_prop.headers["location"].split("cancel_proposed=")[1]

    # 2. MGR rejects proposal via SSR -> order remains CONFIRMED
    _login_ssr(client, "mgr_test")
    rej_res = client.post(
        f"/sales/cancellations/{cancel_code}/reject",
        data={"review_notes": "Điều phối vẫn kịp đổi kho cùng tuyến", "version": "1"},
        follow_redirects=False,
    )
    assert rej_res.status_code == 303
    assert f"cancel_rejected={cancel_code}" in rej_res.headers["location"]
    page = client.get(rej_res.headers["location"])
    assert "REJECTED" in page.text
    assert "Đơn: CONFIRMED" in page.text

    # 3. SAL-08 PENDING surcharge blocks MGR cancellation via SSR -> HTTP 400
    SurchargeService(db_session).create_surcharge(
        detail.order_code,
        reason="Phí phát sinh cần xử lý trước",
        amount_vnd=250_000,
        notes=None,
        evidence_filename="receipt.png",
        evidence_bytes=b"\x89PNG\r\n\x1a\n" + b"\x00" * 32,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
        actor_role="SAL",
    )
    blocked_cancel = client.post(
        f"/sales/orders/{detail.order_code}/cancel",
        data={"reason": "Cố hủy khi còn phụ phí PENDING", "version": str(detail.version)},
        follow_redirects=False,
    )
    assert blocked_cancel.status_code == 400
    assert "SAL-08" in blocked_cancel.text


def test_pub04_cancelled_sync_across_all_services_without_br18_leak(
    client: TestClient, db_session, seed_test_users, cancellation_order_factory
):
    from src.models.service_request import ServiceRequest
    from src.services.lookup_token_service import LookupTokenService
    from src.services.order_cancellation_service import OrderCancellationService

    mgr = seed_test_users["mgr"]
    secret_reason = "SECRET-REASON-BI-MAT-KHONG-DUOC-LO"
    svc = OrderCancellationService(db_session)
    token_svc = LookupTokenService(db_session)

    for service_type in ("FREIGHT", "RENTAL", "WAREHOUSE"):
        detail = cancellation_order_factory(service_type, with_booking=(service_type != "WAREHOUSE"))
        reissued = token_svc.reissue_token_by_sal(
            detail.request_code,
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
            reason="Cấp lại token tra cứu công khai kiểm thử PUB-04",
        )
        raw_token = reissued.lookup_token
        db_session.commit()

        svc.cancel_order(
            detail.order_code,
            reason=secret_reason,
            version=detail.version,
            actor_user_id=mgr.id,
            actor_username=mgr.username,
            actor_role="MGR",
        )

        # Public API PUB-04 must show CANCELLED for all 3 service types without leaking BR-18 secrets
        client.get("/logout", follow_redirects=False)
        api_res = client.post(
            "/api/v1/public/lookup",
            json={"lookup_code": detail.order_code, "lookup_token": raw_token},
        )
        assert api_res.status_code == 200
        body = api_res.json()["data"]
        assert body["public_status"] == "CANCELLED"
        assert body["public_status_badge"] == "secondary"
        api_text = api_res.text
        assert secret_reason not in api_text
        assert "mgr_test" not in api_text
        assert "10000000" not in api_text
        assert "10.000.000" not in api_text

        # Public HTML page PUB-04
        html_res = client.post(
            "/lookup",
            data={"lookup_code": detail.request_code, "lookup_token": raw_token},
        )
        assert html_res.status_code == 200
        assert "CANCELLED" in html_res.text or "Đã hủy" in html_res.text
        assert secret_reason not in html_res.text
        assert "mgr_test" not in html_res.text
        assert "10.000.000" not in html_res.text


