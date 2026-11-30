from fastapi.testclient import TestClient


def _login(client: TestClient, username: str) -> None:
    res = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def test_sales_cancellation_api_propose_and_cancel_happy_path(
    client: TestClient, cancellation_order_factory
):
    order_detail = cancellation_order_factory("FREIGHT", with_booking=True)

    # SAL proposes cancellation -> 201 PENDING_REVIEW
    _login(client, "sal_test")
    prop_res = client.post(
        f"/api/v1/sales/orders/{order_detail.order_code}/cancel-requests",
        json={
            "reason": "Khách yêu cầu dừng đơn trước khi xe xuất bãi",
            "impact_summary": "Giải phóng xe và tài xế đang giữ lịch",
        },
    )
    assert prop_res.status_code == 201
    prop_body = prop_res.json()
    assert prop_body["success"] is True
    assert prop_body["data"]["status"] == "PENDING_REVIEW"
    assert prop_body["data"]["order_code"] == order_detail.order_code
    assert prop_body["data"]["cancellation_code"].startswith("CAN-")

    # MGR confirms atomic cancellation -> 200 ServiceOrderDetail CANCELLED
    _login(client, "mgr_test")
    cancel_res = client.post(
        f"/api/v1/sales/orders/{order_detail.order_code}/cancel",
        json={
            "reason": "Quản lý chấp thuận hủy đơn trước thực hiện",
            "version": order_detail.version,
        },
    )
    assert cancel_res.status_code == 200
    cancel_body = cancel_res.json()
    assert cancel_body["success"] is True
    data = cancel_body["data"]
    assert data["status"] == "CANCELLED"
    assert data["operational_status"] == "CANCELLED"
    assert data["financial"]["total_receivable_vnd"] == 0
    assert data["financial"]["payment_status"] == "NOT_APPLICABLE"
    assert data["cancelled_by_username"] == "mgr_test"
    assert data["cancellation_requests"][0]["status"] == "EXECUTED"


def test_sales_cancellation_api_reject_proposal_and_guardrail_errors(
    client: TestClient, db_session, seed_test_users, cancellation_order_factory
):
    from src.models.service_order import ServiceOrder

    # MGR rejects SAL proposal -> 200 REJECTED, duplicate -> 409
    detail = cancellation_order_factory("FREIGHT", with_booking=False)
    _login(client, "sal_test")
    prop = client.post(
        f"/api/v1/sales/orders/{detail.order_code}/cancel-requests",
        json={"reason": "Khách hàng phân vân dời lịch"},
    ).json()["data"]

    _login(client, "mgr_test")
    bad_rej = client.post(
        f"/api/v1/sales/cancellations/{prop['cancellation_code']}/reject",
        json={"review_notes": "no", "version": prop["version"]},
    )
    assert bad_rej.status_code in (400, 422)

    ok_rej = client.post(
        f"/api/v1/sales/cancellations/{prop['cancellation_code']}/reject",
        json={"review_notes": "Khách chốt tiếp tục đi hàng đúng hạn", "version": prop["version"]},
    )
    assert ok_rej.status_code == 200
    assert ok_rej.json()["data"]["status"] == "REJECTED"

    conflict_rej = client.post(
        f"/api/v1/sales/cancellations/{prop['cancellation_code']}/reject",
        json={"review_notes": "Từ chối lần hai với version cũ", "version": prop["version"]},
    )
    assert conflict_rej.status_code == 409

    # Wrong version on cancel -> 409; collected_amount > 0 -> 400
    stale_cancel = client.post(
        f"/api/v1/sales/orders/{detail.order_code}/cancel",
        json={"reason": "Hủy với version cũ", "version": 999},
    )
    assert stale_cancel.status_code == 409

    order_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == detail.order_code).one()
    order_row.collected_amount_vnd = 100_000
    db_session.commit()
    paid_cancel = client.post(
        f"/api/v1/sales/orders/{detail.order_code}/cancel",
        json={"reason": "Cố hủy đơn đã thu tiền", "version": detail.version},
    )
    assert paid_cancel.status_code == 400


def test_sales_cancellation_api_rbac_matrix(
    client: TestClient, test_app, cancellation_order_factory
):
    detail = cancellation_order_factory("FREIGHT", with_booking=False)

    # Unauthenticated client -> 401 across all 3 endpoints
    with TestClient(test_app) as anon:
        assert anon.post(
            f"/api/v1/sales/orders/{detail.order_code}/cancel-requests",
            json={"reason": "Ẩn danh đề xuất hủy"},
        ).status_code == 401
        assert anon.post(
            f"/api/v1/sales/orders/{detail.order_code}/cancel",
            json={"reason": "Ẩn danh hủy đơn", "version": detail.version},
        ).status_code == 401
        assert anon.post(
            "/api/v1/sales/cancellations/CAN-20261128-9999/reject",
            json={"review_notes": "Ẩn danh từ chối", "version": 1},
        ).status_code == 401

    # Role matrix for cancel-requests (SAL only)
    for role_user in ("mgr_test", "dsp_test", "whs_test", "fin_test", "adm_test"):
        _login(client, role_user)
        res = client.post(
            f"/api/v1/sales/orders/{detail.order_code}/cancel-requests",
            json={"reason": "Vai trò trái quyền đề xuất hủy"},
        )
        assert res.status_code == 403

    _login(client, "sal_test")
    prop = client.post(
        f"/api/v1/sales/orders/{detail.order_code}/cancel-requests",
        json={"reason": "Đề xuất hủy từ SAL hợp lệ"},
    ).json()["data"]

    # Role matrix for cancel & reject (MGR only)
    for role_user in ("sal_test", "dsp_test", "whs_test", "fin_test", "adm_test"):
        _login(client, role_user)
        assert client.post(
            f"/api/v1/sales/orders/{detail.order_code}/cancel",
            json={"reason": "Không phải MGR hủy đơn", "version": detail.version},
        ).status_code == 403
        assert client.post(
            f"/api/v1/sales/cancellations/{prop['cancellation_code']}/reject",
            json={"review_notes": "Không phải MGR từ chối", "version": prop["version"]},
        ).status_code == 403


