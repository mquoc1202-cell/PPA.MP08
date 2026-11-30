from datetime import datetime, timedelta
import re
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


def _login_ssr(client: TestClient, username: str) -> None:
    res = client.post("/login", data={"username": username, "password": "password123"}, follow_redirects=False)
    assert res.status_code == 303


def _extract_version(html: str) -> int:
    m = re.search(r'name="version"\s+value="(\d+)"', html)
    assert m is not None
    return int(m.group(1))


def test_ssr_assignment_communication_amendment_mgr_readonly_and_br18(
    client: TestClient, db_session: Session, seed_test_users
):
    seed_public_contents(db_session)
    sal2 = User(
        username="sal2_ssr",
        password_hash=hash_password("password123"),
        full_name="Nguyễn SAL Hai",
        role="SAL",
        is_active=True,
    )
    db_session.add(sal2)
    db_session.flush()

    pub = ServiceRequestService(db_session)
    web_req = pub.submit_public_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Công ty SSR SAL-03",
            "contact_name": "Chị Ngọc",
            "phone": "0915222333",
            "consent_accepted": True,
            "submission_key": pub.generate_submission_key(),
            "pickup_location": "Cảng Hải Phòng",
            "dropoff_location": "KCN Bắc Ninh",
            "cargo_description": "Bao bì công nghiệp",
            "estimated_weight_kg": 2200,
            "expected_pickup_time": _future_iso(24),
        },
        client_ip="127.0.0.1",
    )
    code = web_req.request_code
    token = web_req.lookup_token
    assert token is not None

    _login_ssr(client, "sal_test")

    # 1. Unassigned filter lists the WEBSITE request
    unassigned_inbox = client.get("/sales/requests?unassigned=true", follow_redirects=False)
    assert unassigned_inbox.status_code == 200
    assert code in unassigned_inbox.text
    assert "Chưa có người phụ trách" in unassigned_inbox.text

    # 2. Assign to sal_test -> leaves unassigned list, appears under assigned_user_id filter
    detail_page = client.get(f"/sales/requests/{code}", follow_redirects=False)
    ver = _extract_version(detail_page.text)
    assign_res = client.post(
        f"/sales/requests/{code}/assign",
        data={"assignee_user_id": str(seed_test_users["sal"].id), "version": str(ver), "reason": "Nhận xử lý"},
        follow_redirects=False,
    )
    assert assign_res.status_code == 303

    assert code not in client.get("/sales/requests?unassigned=true").text
    assert code in client.get(f"/sales/requests?assigned_user_id={seed_test_users['sal'].id}").text

    # 3. Reassign to sal2_ssr with reason
    ver = _extract_version(client.get(f"/sales/requests/{code}").text)
    reassign_res = client.post(
        f"/sales/requests/{code}/assign",
        data={
            "assignee_user_id": str(sal2.id),
            "version": str(ver),
            "reason": "Bàn giao khu vực miền Bắc cho sal2_ssr",
        },
        follow_redirects=False,
    )
    assert reassign_res.status_code == 303
    after_reassign = client.get(reassign_res.headers["location"]).text
    assert "sal2_ssr" in after_reassign
    assert "REASSIGNED" in after_reassign

    # 4. Future actual_contact_at returns 400 and preserves entered content & next_action
    bad_comm = client.post(
        f"/sales/requests/{code}/communications",
        data={
            "contact_channel": "PHONE",
            "content": "Nội dung giữ nguyên khi lỗi ngày",
            "actual_contact_at": _future_iso(5),
            "next_action": "Gọi lại xác nhận giờ bốc",
        },
        follow_redirects=False,
    )
    assert bad_comm.status_code == 400
    assert "Nội dung giữ nguyên khi lỗi ngày" in bad_comm.text
    assert "Gọi lại xác nhận giờ bốc" in bad_comm.text

    # 5. Late valid communication + amendment preserve original log
    orig_secret_text = "Khách xác nhận cước tham khảo nội bộ 12 triệu tại cổng B"
    next_action_secret = "Việc nội bộ SAL: kiểm tra xe 5 tấn trống"
    ok_comm = client.post(
        f"/sales/requests/{code}/communications",
        data={
            "contact_channel": "EMAIL",
            "content": orig_secret_text,
            "actual_contact_at": _past_iso(2),
            "next_action": next_action_secret,
            "next_follow_up_at": _future_iso(12),
        },
        follow_redirects=False,
    )
    assert ok_comm.status_code == 303
    comm_page = client.get(ok_comm.headers["location"]).text
    assert orig_secret_text in comm_page
    assert next_action_secret in comm_page
    assert "Thực tế:" in comm_page
    assert "Ghi lúc:" in comm_page

    log_match = re.search(r"/communications/(\d+)/amend", comm_page)
    assert log_match is not None
    log_id = log_match.group(1)

    amend_secret = "Đính chính nội bộ: cước tham khảo thực tế là cổng A"
    amend_reason = "Khách nhắn lại nhầm tên cổng"
    amend_res = client.post(
        f"/sales/requests/{code}/communications/{log_id}/amend",
        data={
            "contact_channel": "PHONE",
            "amendment_reason": amend_reason,
            "content": amend_secret,
            "next_action": "Cập nhật báo giá cổng A",
        },
        follow_redirects=False,
    )
    assert amend_res.status_code == 303
    amended_page = client.get(amend_res.headers["location"]).text
    assert orig_secret_text in amended_page
    assert amend_secret in amended_page
    assert f"Đính chính #{log_id}" in amended_page
    assert amend_reason in amended_page

    # 6. MGR read-only SSR checks
    client.cookies.clear()
    _login_ssr(client, "mgr_test")
    mgr_detail = client.get(f"/sales/requests/{code}", follow_redirects=False)
    assert mgr_detail.status_code == 200
    assert orig_secret_text in mgr_detail.text
    assert "Lưu Nhật Ký Trao Đổi" not in mgr_detail.text
    assert "Gán phụ trách" not in mgr_detail.text
    assert client.post(
        f"/sales/requests/{code}/assign",
        data={"assignee_user_id": str(seed_test_users["sal"].id), "version": "1", "reason": "Blocked"},
        follow_redirects=False,
    ).status_code == 403

    # 7. BR-18 Public PUB-04 isolation: ZERO leakage of assignee, communications, next_action, or amendment
    client.cookies.clear()
    pub_res = client.post("/lookup", data={"lookup_code": code, "lookup_token": token})
    assert pub_res.status_code == 200
    assert "sal2_ssr" not in pub_res.text
    assert orig_secret_text not in pub_res.text
    assert next_action_secret not in pub_res.text
    assert amend_secret not in pub_res.text
    assert amend_reason not in pub_res.text
