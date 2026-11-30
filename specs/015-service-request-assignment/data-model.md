# Data Model: Phân Công Phụ Trách và Nhật Ký Trao Đổi (SAL-03)

**Feature**: `015-service-request-assignment`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/015-service-request-assignment/spec.md)

## 1. Thực Thể Mở Rộng & Thực Thể Mới (SQLAlchemy ORM / SQLite)

### 1.1. `ServiceRequest` (Đã có trong `src/models/service_request.py`)
Bổ sung quan hệ (relationship) trỏ tới các bảng mới của `SAL-03` (không đổi cấu trúc cột đã có):
- `assignment_logs`: `relationship("ServiceRequestAssignmentLog", back_populates="service_request", cascade="all, delete-orphan", order_by="ServiceRequestAssignmentLog.created_at.desc()")`
- `communication_logs`: `relationship("ServiceRequestCommunicationLog", back_populates="service_request", cascade="all, delete-orphan", order_by="ServiceRequestCommunicationLog.actual_contact_at.asc(), ServiceRequestCommunicationLog.id.asc()")`

> Ràng buộc nghiệp vụ trên `ServiceRequest.assigned_user_id`:
> - Có thể là `NULL` khi mới tiếp nhận từ `WEBSITE` (`UNASSIGNED`).
> - Khi gán hoặc điều chuyển qua `SAL-03`: bắt buộc tham chiếu `users.id` của người dùng có `is_active == True` và `role == 'SAL'`.
> - Khi `ServiceRequest.status IN ('CONFIRMED', 'CLOSED_LOST')`: đóng băng phân công và nhật ký trao đổi (cấm mọi thao tác thay đổi).

### 1.2. `ServiceRequestAssignmentLog` (Mới — `src/models/service_request_assignment.py`)
Bảng `service_request_assignment_logs` lưu lịch sử bất biến mọi lần gán mới / điều chuyển người phụ trách (`BR-17`):

| Trường | Kiểu & Ràng Buộc | Mô Tả |
|---|---|---|
| `id` | `Integer`, PK, AutoIncrement | Khóa chính |
| `service_request_id` | `Integer`, FK `service_requests.id` (`ON DELETE CASCADE`), NOT NULL, INDEX | Yêu cầu được phân công |
| `action` | `String(20)`, NOT NULL, `CHECK action IN ('ASSIGNED', 'REASSIGNED')` | Gán lần đầu hay điều chuyển |
| `previous_assignee_user_id` | `Integer`, FK `users.id` (`ON DELETE SET NULL`), NULLABLE | ID người phụ trách trước (`NULL` nếu mới gán) |
| `previous_assignee_username` | `String(50)`, NULLABLE | Tên tài khoản người phụ trách trước (snapshot bất biến) |
| `new_assignee_user_id` | `Integer`, FK `users.id` (`ON DELETE SET NULL`), NULLABLE | ID người phụ trách mới |
| `new_assignee_username` | `String(50)`, NOT NULL, `length 1..50` | Tên tài khoản người phụ trách mới (snapshot bất biến) |
| `reason` | `String(500)`, NULLABLE | Lý do điều chuyển (bắt buộc 3–500 ký tự khi `action == 'REASSIGNED'`) |
| `actor_user_id` | `Integer`, FK `users.id` (`ON DELETE SET NULL`), NULLABLE | ID nhân viên `SAL` thực hiện thao tác |
| `actor_username` | `String(50)`, NOT NULL, `length 1..50` | Tên tài khoản thực hiện |
| `created_at` | `DateTime`, NOT NULL, UTC naive, INDEX | Thời điểm ghi nhận phân công |

### 1.3. `ServiceRequestCommunicationLog` (Mới — `src/models/service_request_communication.py`)
Bảng `service_request_communications` lưu bất biến toàn bộ nhật ký liên hệ đa kênh và các bản đính chính (`TPL-SAL-002`, `BR-16`, `BR-17`, SRS Mục 5):

| Trường | Kiểu & Ràng Buộc | Mô Tả |
|---|---|---|
| `id` | `Integer`, PK, AutoIncrement | Khóa chính |
| `service_request_id` | `Integer`, FK `service_requests.id` (`ON DELETE CASCADE`), NOT NULL, INDEX | Yêu cầu liên quan |
| `entry_type` | `String(20)`, NOT NULL, `CHECK entry_type IN ('COMMUNICATION', 'AMENDMENT')` | Bản ghi trao đổi gốc hay bản đính chính |
| `parent_log_id` | `Integer`, FK `service_request_communications.id` (`ON DELETE SET NULL`), NULLABLE, INDEX | Tham chiếu bản ghi được đính chính (bắt buộc nếu `entry_type == 'AMENDMENT'`) |
| `contact_channel` | `String(20)`, NOT NULL, `CHECK contact_channel IN ('PHONE', 'EMAIL', 'MEETING', 'OTHER')` | Kênh liên hệ thực tế |
| `content` | `String(2000)`, NOT NULL, `length 3..2000` | Nội dung trao đổi hoặc nội dung đính chính |
| `actual_contact_at` | `DateTime`, NOT NULL, UTC naive, INDEX | Thời gian liên hệ thực tế (bắt buộc không ở tương lai; cho phép ghi muộn) |
| `next_action` | `String(500)`, NULLABLE | Việc cần làm tiếp theo với khách hàng |
| `next_follow_up_at` | `DateTime`, NULLABLE | Thời hạn nhắc tiếp theo dự kiến (nếu có) |
| `amendment_reason` | `String(500)`, NULLABLE | Lý do đính chính (bắt buộc 3–500 ký tự khi `entry_type == 'AMENDMENT'`) |
| `actor_user_id` | `Integer`, FK `users.id` (`ON DELETE SET NULL`), NULLABLE | ID nhân viên `SAL` tạo bản ghi |
| `actor_username` | `String(50)`, NOT NULL, `length 1..50` | Tên tài khoản tạo bản ghi |
| `created_at` | `DateTime`, NOT NULL, UTC naive, INDEX | Thời điểm ghi nhận lên hệ thống (luôn tách biệt với `actual_contact_at`) |

## 2. Sơ Đồ Quan Hệ & Ràng Buộc Tính Toán

```text
User (role='SAL', is_active=True)
  ├──< ServiceRequest.assigned_user_id
  ├──< ServiceRequestAssignmentLog (previous / new / actor)
  └──< ServiceRequestCommunicationLog (actor)

ServiceRequest
  ├──< ServiceRequestAssignmentLog (append-only, BR-17)
  ├──< ServiceRequestCommunicationLog (append-only, TPL-SAL-002)
  │       └──< ServiceRequestCommunicationLog (self-FK parent_log_id cho AMENDMENT)
  ├──< ServiceRequestClarification (giữ nguyên từ SAL-02)
  └──< ServiceRequestAuditLog (giữ nguyên từ SAL-02)
```

## 3. Pydantic DTOs (`src/schemas/sales_assignment.py`)

- **`AssignRequestPayload`**:
  - `assignee_user_id: int` (`ge=1`)
  - `version: int` (`ge=1`)
  - `reason: Optional[str]` (`max_length=500`, bắt buộc 3–500 ký tự nếu đang có người phụ trách khác trước đó)
- **`CommunicationLogCreate`**:
  - `contact_channel: Literal["PHONE", "EMAIL", "MEETING", "OTHER"]`
  - `content: str` (`min_length=3, max_length=2000`)
  - `actual_contact_at: Optional[str]` (chuỗi ISO/datetime-local theo `Asia/Ho_Chi_Minh`; mặc định hiện tại nếu rỗng)
  - `next_action: Optional[str]` (`max_length=500`)
  - `next_follow_up_at: Optional[str]`
- **`CommunicationAmendmentCreate`**:
  - `contact_channel: Literal["PHONE", "EMAIL", "MEETING", "OTHER"] = "OTHER"`
  - `content: str` (`min_length=3, max_length=2000`)
  - `amendment_reason: str` (`min_length=3, max_length=500`)
  - `actual_contact_at: Optional[str]` (mặc định thời điểm thực tế hiệu lực nếu không sửa lại)
  - `next_action: Optional[str]` (`max_length=500`)
  - `next_follow_up_at: Optional[str]`
- **`SalesAssigneeOption`**: `id: int`, `username: str`, `full_name: str`
- **`CommunicationLogItem`**: `id: int`, `entry_type: str`, `parent_log_id: Optional[int]`, `contact_channel: str`, `content: str`, `actual_contact_at_display: str`, `recorded_at_display: str`, `next_action: Optional[str]`, `next_follow_up_at_display: Optional[str]`, `amendment_reason: Optional[str]`, `actor_username: str`
- **`AssignmentLogItem`**: `id: int`, `action: str`, `previous_assignee_username: Optional[str]`, `new_assignee_username: str`, `reason: Optional[str]`, `actor_username: str`, `created_at_display: str`

Bổ sung vào `SalesRequestDetail` (`src/schemas/sales_request.py`):
- `assigned_user_id: Optional[int] = None`
- `assigned_full_name: Optional[str] = None`
- `communication_logs: List[CommunicationLogItem] = []`
- `assignment_logs: List[AssignmentLogItem] = []`
(Lưu ý: giữ nguyên `audit_logs`, có thể hợp nhất sự kiện phân công vào `assignment_logs` + `audit_logs` để giao diện hiển thị mạch lạc).
