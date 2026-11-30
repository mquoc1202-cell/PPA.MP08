# Data Model: Customer Profile Management (SAL-01)

**Feature**: `013-customer-profile-management` (`SAL-01`)  
**Date**: 2026-11-28

## 1. Entity Relationship Overview

```text
Customer (NEW — SAL-01)
 ├── id (PK)
 ├── customer_code (UNIQUE, CUS-..., immutable BR-01)
 ├── customer_type ('INDIVIDUAL' | 'BUSINESS')
 ├── name, contact_name, phone_raw, phone_normalized, email, address, notes
 ├── status ('ACTIVE' | 'INACTIVE')
 ├── version (Integer >= 1, Optimistic Locking)
 ├── created_by_user_id, updated_by_username, created_at, updated_at
 │
 ├── 1:N ──> CustomerAuditLog (NEW — BR-17)
 │             ├── action ('CREATED'|'CREATED_SEPARATE_OVERRIDE'|'UPDATED'|'UPDATED_SEPARATE_OVERRIDE'|'DEACTIVATED'|'REACTIVATED')
 │             ├── previous_status, new_status, actor_user_id, actor_username, reason, change_summary, created_at
 │
 ├── 1:N ──> ServiceRequest (existing PUB-02, extended)
 │             └── customer_id (NULLABLE FK -> customers.id ON DELETE SET NULL)
 │
 └── 1:N ──> OrderCustomerSnapshot (NEW — Immutable order snapshot BR-16/SAL-01)
               ├── order_code (UNIQUE, NOT NULL)
               ├── service_request_id (NULLABLE UNIQUE FK -> service_requests.id)
               └── snapshot_customer_* (frozen copy at order creation)
```

---

## 2. Database Entity Specifications

### 2.1 `Customer` (`src/models/customer.py`)

| Column | Type / Constraints | Description & Invariants |
|--------|--------------------|--------------------------|
| `id` | `Integer`, PK, Auto-increment | Khóa chính tự tăng. |
| `customer_code` | `String(30)`, `NOT NULL`, `UNIQUE`, `INDEX` | Mã khách hàng duy nhất do hệ thống cấp (`CUS-YYYYMMDD-XXXXXX`), bất biến (`BR-01`). |
| `customer_type` | `String(20)`, `NOT NULL`, `CHECK IN ('INDIVIDUAL', 'BUSINESS')` | Phân loại khách hàng cá nhân hoặc doanh nghiệp. |
| `name` | `String(200)`, `NOT NULL`, `length 1..200` | Tên cá nhân hoặc tổ chức/doanh nghiệp. |
| `contact_name` | `String(200)`, `NOT NULL`, `length 1..200` | Tên người liên hệ chính. |
| `phone_raw` | `String(30)`, `NOT NULL` | Số điện thoại gốc nhập vào. |
| `phone_normalized` | `String(20)`, `NOT NULL`, `INDEX` | Số điện thoại sau chuẩn hóa (`+` đầu tùy chọn và `8–15` chữ số). |
| `email` | `String(200)`, `NULLABLE`, `INDEX` | Email liên hệ tùy chọn (lưu chữ thường, chuẩn định dạng email). |
| `address` | `String(300)`, `NULLABLE` | Địa chỉ liên hệ tùy chọn. |
| `notes` | `String(2000)`, `NULLABLE` | Ghi chú nội bộ tối đa 2.000 ký tự. |
| `status` | `String(20)`, `NOT NULL`, `DEFAULT 'ACTIVE'`, `CHECK IN ('ACTIVE', 'INACTIVE')`, `INDEX` | Trạng thái hoạt động (cấm xóa cứng `BR-16`). |
| `version` | `Integer`, `NOT NULL`, `DEFAULT 1` | Bộ đếm phiên bản chống ghi đè đồng thời (Optimistic Locking). |
| `created_by_user_id` | `Integer`, `ForeignKey("users.id", ondelete="SET NULL")`, `NULLABLE` | ID nhân viên `SAL` tạo hồ sơ. |
| `updated_by_username` | `String(50)`, `NULLABLE` | Tài khoản cập nhật gần nhất. |
| `created_at`, `updated_at` | `DateTime`, `NOT NULL`, UTC | Thời điểm tạo và cập nhật gần nhất. |

### 2.2 `CustomerAuditLog` (`src/models/customer_audit.py`)

| Column | Type / Constraints | Description |
|--------|--------------------|-------------|
| `id` | `Integer`, PK, Auto-increment | Khóa chính tự tăng. |
| `customer_id` | `Integer`, `ForeignKey("customers.id", ondelete="CASCADE")`, `NOT NULL`, `INDEX` | Liên kết tới `customers.id`. |
| `action` | `String(30)`, `NOT NULL`, `CHECK IN ('CREATED', 'CREATED_SEPARATE_OVERRIDE', 'UPDATED', 'UPDATED_SEPARATE_OVERRIDE', 'DEACTIVATED', 'REACTIVATED')` | Hành động kiểm toán `BR-17`. |
| `previous_status` | `String(20)`, `NULLABLE`, `CHECK IN ('ACTIVE', 'INACTIVE')` | Trạng thái trước thao tác. |
| `new_status` | `String(20)`, `NOT NULL`, `CHECK IN ('ACTIVE', 'INACTIVE')` | Trạng thái sau thao tác. |
| `actor_user_id` | `Integer`, `ForeignKey("users.id", ondelete="SET NULL")`, `NULLABLE` | ID người thực hiện. |
| `actor_username` | `String(50)`, `NOT NULL`, `length 1..50` | Tên tài khoản người thực hiện. |
| `reason` | `String(500)`, `NULLABLE` | Lý do bắt buộc khi xác nhận tạo riêng bất chấp trùng SĐT/email hoặc khi chuyển `ACTIVE`/`INACTIVE`. |
| `change_summary` | `String(1000)`, `NULLABLE` | Tóm tắt trường thay đổi (giá trị trước → sau). |
| `created_at` | `DateTime`, `NOT NULL`, UTC, `INDEX` | Thời điểm ghi nhận (hiển thị theo `Asia/Ho_Chi_Minh`). |

### 2.3 `ServiceRequest.customer_id` & `OrderCustomerSnapshot`

- **`ServiceRequest` (Mở rộng `src/models/service_request.py`)**:
  - `ServiceRequest.customer_id`: `Integer`, `ForeignKey("customers.id", ondelete="SET NULL")`, `NULLABLE`, `INDEX`.
- **`OrderCustomerSnapshot` (`src/models/order_snapshot.py`)**:
  - `id`: `Integer`, PK, Auto-increment
  - `customer_id`: `Integer`, `ForeignKey("customers.id", ondelete="RESTRICT")`, `NOT NULL`, `INDEX`
  - `service_request_id`: `Integer`, `ForeignKey("service_requests.id", ondelete="SET NULL")`, `NULLABLE`, `UNIQUE`, `INDEX`
  - `order_code`: `String(30)`, `NOT NULL`, `UNIQUE`, `INDEX`
  - `service_type`: `String(20)`, `NOT NULL`, `CHECK IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')`
  - `order_status`: `String(20)`, `NOT NULL`, `DEFAULT 'CONFIRMED'`, `CHECK IN ('CONFIRMED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')`
  - `snapshot_customer_code`: `String(30)`, `NOT NULL`
  - `snapshot_customer_type`: `String(20)`, `NOT NULL`
  - `snapshot_customer_name`: `String(200)`, `NOT NULL`
  - `snapshot_contact_name`: `String(200)`, `NOT NULL`
  - `snapshot_phone`: `String(20)`, `NOT NULL`
  - `snapshot_email`: `String(200)`, `NULLABLE`
  - `snapshot_address`: `String(300)`, `NULLABLE`
  - `created_at`: `DateTime`, `NOT NULL`, UTC

---

## 3. Pydantic Validation & Output Schemas (`src/schemas/customer.py`)

- **`CustomerCreateRequest`**:
  - `customer_type: Literal["INDIVIDUAL", "BUSINESS"]`
  - `name: str` (`min_length=1`, `max_length=200`, khử script/HTML `NFR-12`)
  - `contact_name: str` (`min_length=1`, `max_length=200`, khử script/HTML `NFR-12`)
  - `phone: str` (`min_length=8`, `max_length=30`, chuẩn hóa `+` tùy chọn & 8–15 chữ số)
  - `email: Optional[str] = Field(default=None, max_length=200)`
  - `address: Optional[str] = Field(default=None, max_length=300)`
  - `notes: Optional[str] = Field(default=None, max_length=2000)`
  - `confirm_separate_creation: bool = False`
  - `separate_creation_reason: Optional[str] = Field(default=None, max_length=500)`
- **`CustomerUpdateRequest`** (cùng quy chuẩn validation + `version: int >= 1` bắt buộc để chống ghi đè đồng thời).
- **`CustomerStatusRequest`**: `status: Literal["ACTIVE", "INACTIVE"]`, `reason: str` (`min_length=3`, `max_length=500`).
- **`DuplicateCustomerCandidate`**: `id`, `customer_code`, `customer_type`, `name`, `contact_name`, `phone_normalized`, `email`, `status`, `match_reason`.
- **`CustomerRelatedRequestItem`**: `request_code`, `source`, `service_type`, `status`, `order_code`, `created_at_display`.
- **`CustomerRelatedOrderItem`**: `order_code`, `service_type`, `order_status`, `snapshot_customer_name`, `snapshot_contact_name`, `snapshot_phone`, `created_at_display`.
- **`CustomerAuditItem`**: `id`, `action`, `previous_status`, `new_status`, `actor_username`, `reason`, `change_summary`, `created_at_display`.
- **`CustomerSummary`** & **`CustomerDetail`** (gồm toàn bộ trường `Customer`, `related_requests`, `related_orders`, `audit_logs`).
