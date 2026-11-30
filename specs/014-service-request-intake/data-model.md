# Data Model: Sales Service Request Intake & Clarification (SAL-02)

**Feature**: `014-service-request-intake` (`SAL-02`)  
**Date**: 2026-11-28

## 1. Entity Relationship Overview

```text
ServiceRequest (existing PUB-02/04/SAL-01 — extended for SAL-02)
 ├── assigned_user_id (NULLABLE FK -> users.id ON DELETE SET NULL)
 ├── linked_from_request_id (NULLABLE FK -> service_requests.id ON DELETE SET NULL, BR-02)
 ├── closed_reason (String(500), NULLABLE, for CLOSED_LOST)
 ├── version (Integer >= 1, Optimistic Concurrency)
 │
 ├── 1:N ──> ServiceRequestClarification (NEW — TPL-SAL-002, never mutates raw customer fields)
 │             ├── contact_channel ('PHONE'|'EMAIL'|'MEETING'|'OTHER')
 │             ├── summary (String(1000))
 │             ├── supplemental_details_json (Text, NULLABLE)
 │             └── actor_user_id, actor_username, created_at
 │
 ├── 1:N ──> ServiceRequestAuditLog (NEW — BR-17)
 │             ├── action ('CREATED_INTERNAL'|'CUSTOMER_ATTACHED'|'CLARIFICATION_ADDED'|'STATUS_CHANGED'|'CLOSED_LOST'|'TOKEN_REISSUED')
 │             ├── previous_status, new_status, actor_user_id, actor_username, reason, change_summary, created_at
 │
 └── 1:N ──> RequestLookupToken / LookupTokenAuditLog (extended with verification_method)
```

---

## 2. Database Entity Specifications

### 2.1 `ServiceRequest` (Mở rộng `src/models/service_request.py`)

| Column | Type / Constraints | Description & Invariants |
|--------|--------------------|--------------------------|
| `assigned_user_id` | `Integer`, `ForeignKey("users.id", ondelete="SET NULL")`, `NULLABLE`, `INDEX` | Nhân viên `SAL` đang tiếp nhận xử lý (hiển thị ở hộp yêu cầu). |
| `linked_from_request_id` | `Integer`, `ForeignKey("service_requests.id", ondelete="SET NULL")`, `NULLABLE`, `INDEX` | Liên kết tới yêu cầu nguồn cũ khi tạo yêu cầu mới để đổi loại dịch vụ theo `BR-02`. |
| `closed_reason` | `String(500)`, `NULLABLE` | Lý do đóng không tiếp tục khi trạng thái là `CLOSED_LOST` (`BR-17`). |
| `version` | `Integer`, `NOT NULL`, `DEFAULT 1`, `CHECK version >= 1` | Bộ đếm phiên bản chống ghi đè đồng thời (Optimistic Locking). |

### 2.2 `ServiceRequestClarification` (`src/models/service_request_clarification.py`)

| Column | Type / Constraints | Description |
|--------|--------------------|-------------|
| `id` | `Integer`, PK, Auto-increment | Khóa chính tự tăng. |
| `service_request_id` | `Integer`, `ForeignKey("service_requests.id", ondelete="CASCADE")`, `NOT NULL`, `INDEX` | Yêu cầu dịch vụ được bổ sung thông tin làm rõ. |
| `contact_channel` | `String(30)`, `NOT NULL`, `CHECK IN ('PHONE', 'EMAIL', 'MEETING', 'OTHER')` | Kênh tiếp xúc làm rõ (`TPL-SAL-002`). |
| `summary` | `String(1000)`, `NOT NULL`, `length 1..1000` | Nội dung tóm tắt trao đổi làm rõ. |
| `supplemental_details_json` | `Text`, `NULLABLE` | JSON các thông tin dịch vụ bổ sung (điểm giao/nhận, khối lượng, thể tích, loại xe, thời gian...) lưu tách biệt khỏi `service_details_json` gốc. |
| `actor_user_id` | `Integer`, `ForeignKey("users.id", ondelete="SET NULL")`, `NULLABLE` | ID nhân viên `SAL` ghi nhận. |
| `actor_username` | `String(50)`, `NOT NULL`, `length 1..50` | Tài khoản nhân viên ghi nhận. |
| `created_at` | `DateTime`, `NOT NULL`, UTC, `INDEX` | Thời điểm ghi nhận (`Asia/Ho_Chi_Minh`). |

### 2.3 `ServiceRequestAuditLog` (`src/models/service_request_audit.py`)

| Column | Type / Constraints | Description |
|--------|--------------------|-------------|
| `id` | `Integer`, PK, Auto-increment | Khóa chính tự tăng. |
| `service_request_id` | `Integer`, `ForeignKey("service_requests.id", ondelete="CASCADE")`, `NOT NULL`, `INDEX` | Yêu cầu tương ứng. |
| `action` | `String(30)`, `NOT NULL`, `CHECK IN ('CREATED_INTERNAL', 'CUSTOMER_ATTACHED', 'CLARIFICATION_ADDED', 'STATUS_CHANGED', 'CLOSED_LOST', 'TOKEN_REISSUED')` | Loại sự kiện kiểm toán (`BR-17`). |
| `previous_status` | `String(20)`, `NULLABLE` | Trạng thái trước thao tác. |
| `new_status` | `String(20)`, `NOT NULL` | Trạng thái sau thao tác. |
| `actor_user_id` | `Integer`, `ForeignKey("users.id", ondelete="SET NULL")`, `NULLABLE` | ID người thực hiện. |
| `actor_username` | `String(50)`, `NOT NULL`, `length 1..50` | Tên tài khoản người thực hiện. |
| `reason` | `String(500)`, `NULLABLE` | Lý do (bắt buộc khi `CLOSED_LOST`, hoàn về `CLARIFYING`, hoặc cấp lại token). |
| `change_summary` | `String(1000)`, `NULLABLE` | Tóm tắt thay đổi (mã KH gắn vào, kênh xác minh thủ công, v.v.). |
| `created_at` | `DateTime`, `NOT NULL`, UTC, `INDEX` | Thời điểm ghi nhận. |

### 2.4 `LookupTokenAuditLog` (Mở rộng `src/models/lookup_token.py`)

| Column | Type / Constraints | Description |
|--------|--------------------|-------------|
| `verification_method` | `String(200)`, `NULLABLE` | Cách xác minh danh tính thủ công khi `SAL` cấp lại/thu hồi token (`NFR-03` & `SAL-02`). |

---

## 3. Pydantic Validation & Output Schemas (`src/schemas/sales_request.py`)

- **`InternalServiceRequestCreate`**: nhận đầu vào chuẩn `FREIGHT`/`RENTAL`/`WAREHOUSE` như `PUB-02` cộng tùy chọn `customer_id: Optional[int]`, `linked_from_request_id: Optional[int]`, `issue_lookup_token: bool = True`.
- **`AttachCustomerRequest`**: `customer_id: int >= 1`, `version: int >= 1`.
- **`AddClarificationRequest`**: `contact_channel: Literal["PHONE", "EMAIL", "MEETING", "OTHER"]`, `summary: str` (`min_length=3`, `max_length=1000`), `supplemental_details: Optional[Dict[str, Any]] = None`, `version: int >= 1`.
- **`TransitionRequestStatusPayload`**: `target_status: Literal["CLARIFYING", "QUOTING", "CLOSED_LOST"]`, `reason: Optional[str] = Field(default=None, max_length=500)`, `version: int >= 1`.
- **`VerifiedTokenReissueRequest`**: `verification_method: str` (`min_length=3`, `max_length=200`), `reason: str` (`min_length=3`, `max_length=500`).
- **`SalesRequestInboxItem`** & **`SalesRequestDetail`**: DTO nội bộ cho `SAL`/`MGR` hiển thị riêng phần `original_customer_name`/`original_service_details` (bất biến từ lúc tiếp nhận) và danh sách `clarifications`, `audit_logs`, `token_status`, `customer_summary` (`SAL-01`).
