from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.security import hash_password
from src.core.seed import seed_public_contents
from src.models.user import User
from src.services.service_request_service import ServiceRequestService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _past_iso(hours: int = 2) -> str:
    return (datetime.now(HCM_TZ) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _login(client: TestClient, username: str) -> None:
    res = client.post("/login", data={"username": username, "password": "password123"}, follow_redirects=False)
    assert res.status_code == 303


def test_assignment_and_communication_api_rbac_and_immutability(
    client: TestClient, db_session: Session, seed_test_users
):
    seed_public_contents(db_session)
    sal2 = User(
        username="sal2_api",
        password_hash=hash_password("password123"),
        full_name="SAL Hai API",
        role="SAL",
        is_active=True,
    )
    db_session.add(sal2)
    db_session.flush()

    pub = ServiceRequestService(db_session)
    req = pub.submit_public_request(
        {
            "service_type": "RENTAL",
            "customer_name": "Công ty API SAL-03",
            "contact_name": "Anh Tùng",
            "phone": "0909333444",
            "consent_accepted": True,
            "submission_key": pub.generate_submission_key(),
            "desired_vehicle_type": "Xe tải 8 tấn",
            "expected_start_time": _future_iso(24),
            "expected_end_time": _future_iso(48),
            "rental_purpose": "Vận chuyển máy móc",
        },
        client_ip="127.0.0.1",
    )
    code = req.request_code

    # Unauthenticated -> 401
    assert client.get("/api/v1/sales/intake/assignees").status_code == 401
    assert client.get(f"/api/v1/sales/intake/requests/{code}/communications").status_code == 401

    # DSP & ADM blocked -> 403
    for role_user in ("dsp_test", "adm_test"):
        client.cookies.clear()
        _login(client, role_user)
        assert client.get("/api/v1/sales/intake/assignees").status_code == 403
        assert client.post(
            f"/api/v1/sales/intake/requests/{code}/assignee",
            json={"assignee_user_id": sal2.id, "version": 1},
        ).status_code == 403
        assert client.get(f"/api/v1/sales/intake/requests/{code}/communications").status_code == 403

    # SAL logs in
    client.cookies.clear()
    _login(client, "sal_test")

    assignees_res = client.get("/api/v1/sales/intake/assignees")
    assert assignees_res.status_code == 200
    sal_usernames = {u["username"] for u in assignees_res.json()["data"]}
    assert {"sal_test", "sal2_api"} <= sal_usernames
    assert "dsp_test" not in sal_usernames

    detail_res = client.get(f"/api/v1/sales/intake/requests/{code}")
    ver = detail_res.json()["data"]["version"]

    # Reject assigning DSP user -> 400
    bad_role_assign = client.post(
        f"/api/v1/sales/intake/requests/{code}/assignee",
        json={"assignee_user_id": seed_test_users["dsp"].id, "version": ver},
    )
    assert bad_role_assign.status_code == 400

    # Assign to sal_test -> 200
    ok_assign = client.post(
        f"/api/v1/sales/intake/requests/{code}/assignee",
        json={"assignee_user_id": seed_test_users["sal"].id, "version": ver},
    )
    assert ok_assign.status_code == 200
    detail = ok_assign.json()["data"]
    assert detail["assigned_username"] == "sal_test"
    assert len(detail["assignment_logs"]) == 1

    # Stale version conflict -> 409
    stale_assign = client.post(
        f"/api/v1/sales/intake/requests/{code}/assignee",
        json={"assignee_user_id": sal2.id, "version": ver, "reason": "Xung đột phiên bản"},
    )
    assert stale_assign.status_code == 409

    # Reassign without reason -> 400; with reason -> 200
    no_reason = client.post(
        f"/api/v1/sales/intake/requests/{code}/assignee",
        json={"assignee_user_id": sal2.id, "version": detail["version"]},
    )
    assert no_reason.status_code == 400

    ok_reassign = client.post(
        f"/api/v1/sales/intake/requests/{code}/assignee",
        json={"assignee_user_id": sal2.id, "version": detail["version"], "reason": "Phân công khu vực Đồng Nai"},
    )
    assert ok_reassign.status_code == 200
    assert ok_reassign.json()["data"]["assigned_username"] == "sal2_api"

    # Add communication with future time -> 400
    future_comm = client.post(
        f"/api/v1/sales/intake/requests/{code}/communications",
        json={
            "contact_channel": "PHONE",
            "content": "Thử nhập tương lai",
            "actual_contact_at": _future_iso(3),
        },
    )
    assert future_comm.status_code == 400

    # Add valid late communication -> 201
    ok_comm = client.post(
        f"/api/v1/sales/intake/requests/{code}/communications",
        json={
            "contact_channel": "MEETING",
            "content": "Gặp trực tiếp khách tại văn phòng xác nhận thời gian thuê",
            "actual_contact_at": _past_iso(2),
            "next_action": "Gửi hợp đồng dự thảo",
        },
    )
    assert ok_comm.status_code == 201
    log_id = ok_comm.json()["data"]["id"]

    # Direct edit or delete on communication log must NOT exist (404 / 405)
    assert client.put(f"/api/v1/sales/intake/requests/{code}/communications/{log_id}", json={}).status_code in {404, 405}
    assert client.patch(f"/api/v1/sales/intake/requests/{code}/communications/{log_id}", json={}).status_code in {404, 405}
    assert client.delete(f"/api/v1/sales/intake/requests/{code}/communications/{log_id}").status_code in {404, 405}

    # Add amendment -> 201
    ok_amend = client.post(
        f"/api/v1/sales/intake/requests/{code}/communications/{log_id}/amendments",
        json={
            "contact_channel": "PHONE",
            "content": "Đính chính địa điểm gặp là KCN Biên Hòa",
            "amendment_reason": "Nhầm địa chỉ buổi gặp",
        },
    )
    assert ok_amend.status_code == 201
    assert ok_amend.json()["data"]["entry_type"] == "AMENDMENT"
    assert ok_amend.json()["data"]["parent_log_id"] == log_id

    # MGR read-only check: GET allowed (200), writes forbidden (403)
    client.cookies.clear()
    _login(client, "mgr_test")
    assert client.get("/api/v1/sales/intake/assignees").status_code == 200
    assert client.get(f"/api/v1/sales/intake/requests/{code}/communications").status_code == 200
    assert client.post(
        f"/api/v1/sales/intake/requests/{code}/assignee",
        json={"assignee_user_id": sal2.id, "version": 1},
    ).status_code == 403
    assert client.post(
        f"/api/v1/sales/intake/requests/{code}/communications",
        json={"contact_channel": "PHONE", "content": "MGR không được ghi"},
    ).status_code == 403
    assert client.post(
        f"/api/v1/sales/intake/requests/{code}/communications/{log_id}/amendments",
        json={"content": "MGR không được đính chính", "amendment_reason": "Blocked"},
    ).status_code == 403
