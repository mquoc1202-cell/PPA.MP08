# Data Model: Public Service & Order Progress Lookup (PUB-04)

**Feature**: `011-public-progress-lookup` (`PUB-04`)  
**Date**: 2026-11-27

## 1. Entity Relationship Overview

```text
ServiceRequest (existing PUB-02, extended for BR-05 1-1 link)
 ├── id (PK)
 ├── request_code (UNIQUE, REQ-...)
 ├── order_code (NULLABLE, UNIQUE, INDEX, ORD-...)          <-- NEW (BR-05)
 ├── linked_trip_id (NULLABLE, UNIQUE, FK -> trips.id)      <-- NEW (1-1 Trip milestones)
 │
 ├── 1:N ──> RequestLookupToken (existing PUB-03, extended)
 │             ├── status ('ACTIVE' | 'REVOKED')
 │             ├── token_hash (SHA-256 hex, 64 chars)
 │             └── expires_at (DateTime, NULLABLE, UTC)       <-- NEW (Expired token check)
 │
 └── 0:1 ──> Trip (existing TRN-01..05)
               ├── TripEvent (actual_time, event_type, to_status)
               └── TripIssue (status, occurred_at, resolved_at)

LookupAttemptLog (NEW — NFR-03 rate limit tracking)
 ├── id (PK)
 ├── client_ip (String(64), NOT NULL, INDEX)
 └── attempted_at (DateTime, NOT NULL, UTC, INDEX)
```

---

## 2. Database Entity Specifications

### 2.1 `ServiceRequest` (Mở rộng `src/models/service_request.py`)

| Column | Type / Constraints | Description & Invariants |
|--------|--------------------|--------------------------|
| `order_code` | `String(30)`, `NULLABLE`, `UNIQUE`, `INDEX` | Mã đơn dịch vụ duy nhất liên kết 1-1 từ yêu cầu khi đã xác nhận đơn (`BR-05`). Cho phép tra cứu cùng token với `request_code`. |
| `linked_trip_id` | `Integer`, `ForeignKey("trips.id", ondelete="SET NULL")`, `NULLABLE`, `UNIQUE`, `INDEX` | Liên kết 1-1 tùy chọn tới chuyến vận hành thực tế để trích xuất mốc `TripEvent`/`TripIssue` công khai (`BR-05`). |

*(Giữ nguyên toàn bộ các trường hiện có của `ServiceRequest` theo `009-public-service-request/data-model.md`).*

### 2.2 `RequestLookupToken` (Mở rộng `src/models/lookup_token.py`)

| Column | Type / Constraints | Description & Invariants |
|--------|--------------------|--------------------------|
| `expires_at` | `DateTime`, `NULLABLE`, `UTC` | Mốc hết hiệu lực tùy chọn của token tra cứu (`NFR-03`). Khi `expires_at IS NOT NULL` và `utcnow >= expires_at`, token được xem là hết hiệu lực và bị từ chối với thông báo chung. |

*(Giữ nguyên `id`, `service_request_id`, `token_hash`, `status`, `issued_at`, `revoked_at`, `issued_by_user_id` theo `010-public-request-confirmation/data-model.md`).*

### 2.3 `LookupAttemptLog` (Bảng mới trong `src/models/lookup_attempt.py`)

Theo dõi các lượt tra cứu thất bại để thi hành giới hạn **tối đa 10 lần thất bại / IP trong 15 phút** (`NFR-03`).

| Column | Type / Constraints | Description & Invariants |
|--------|--------------------|--------------------------|
| `id` | `Integer`, PK, Auto-increment | Khóa chính tự tăng. |
| `client_ip` | `String(64)`, `NOT NULL`, `INDEX` | Địa chỉ IP nguồn gửi yêu cầu tra cứu thất bại (chỉ dùng nội bộ để đếm ngưỡng `NFR-03`, tuyệt đối không trả ra response công khai `BR-18`). |
| `attempted_at` | `DateTime`, `NOT NULL`, `UTC`, `INDEX` | Thời điểm UTC ghi nhận lần tra cứu thất bại; dùng cho truy vấn cửa sổ trượt 15 phút gần nhất. |

---

## 3. Pydantic Validation & `BR-18` Public Output Schemas (`src/schemas/progress_lookup.py`)

### 3.1 Input Schema: `PublicLookupRequest`
- `lookup_code: str` (`min_length=3`, `max_length=40`): Chuẩn hóa `strip().upper()`. Từ chối nếu chứa `<`, `>`, hoặc chuỗi script/HTML nguy hiểm (`NFR-12`). Cho phép cả định dạng `REQ-...` và `ORD-...`.
- `lookup_token: str` (`min_length=8`, `max_length=128`): Chuẩn hóa `strip()` (giữ nguyên phân biệt hoa/thường để băm SHA-256). Từ chối nếu chứa ký tự điều khiển hoặc HTML/script (`NFR-12`).

### 3.2 Output Allowlist Schemas (`BR-18` & `POL-PUB-002`)

**`PublicMilestoneItem`**:
- `title: str`: Nhãn mốc công khai chuẩn hóa tiếng Việt (ví dụ: `"Đã tiếp nhận yêu cầu"`, `"Đã phát sinh đơn dịch vụ"`, `"Đã phân công vận chuyển"`, `"Đã nhận hàng"`, `"Đang vận chuyển"`, `"Ghi nhận chậm tiến độ / Đang xử lý sự cố"`, `"Sự cố đã được xử lý"`, `"Đã giao hàng"`, `"Hoàn thành dịch vụ"`, `"Yêu cầu đã đóng"`).
- `stage_code: str`: Mã giai đoạn công khai (ví dụ `REQUEST_RECEIVED`, `ORDER_CREATED`, `TRIP_ASSIGNED`, `PICKED_UP`, `IN_TRANSIT`, `ISSUE_OPEN`, `ISSUE_RESOLVED`, `DELIVERED`, `COMPLETED`, `CANCELLED`).
- `occurred_at_display: str`: Chuỗi thời gian thực tế định dạng `DD/MM/YYYY HH:MM (Asia/Ho_Chi_Minh)` (không tạo GPS giả).
- `detail: Optional[str]`: Mô tả công khai trung lập an toàn (tuyệt đối không lấy `TripEvent.notes` nội bộ, `TripIssue.description` thô, hay tên nhân viên/tài xế).

**`PublicSupportInfo`**:
- `hotline: Optional[str]`
- `email: Optional[str]`
- `working_hours: Optional[str]`
- `guidance_note: str` (Hướng dẫn liên hệ `SAL` khi cần xác minh/cấp lại token theo `POL-PUB-002`)

**`PublicProgressView`** *(Allowlist duy nhất được phép trả về — cấm tuyệt đối mọi trường nội bộ theo `BR-18`)*:
- `request_code: str`
- `order_code: Optional[str] = None`
- `service_type: str` (`FREIGHT` | `RENTAL` | `WAREHOUSE`)
- `service_type_label: str`
- `request_status: str`
- `request_status_label: str`
- `public_status: str` (`RECEIVED` | `IN_PROGRESS` | `DELAYED_OR_ISSUE` | `DELIVERED` | `COMPLETED` | `CANCELLED` | `CLOSED`)
- `public_status_label: str`
- `public_status_badge: str` (`primary` | `warning` | `success` | `secondary` | `danger`)
- `has_order: bool`
- `submitted_at_display: str`
- `last_updated_at_display: str`
- `milestones: List[PublicMilestoneItem]`
- `support_info: PublicSupportInfo`

### 3.3 Forbidden Fields Guarantee (`BR-18`)
Các trường sau **TUYỆT ĐỐI KHÔNG** được có mặt trong `PublicProgressView`, HTML response hay bất kỳ API response nào của PUB-04:
- `id`, `client_ip`, `submission_key`, `token_hash`, `issued_by_user_id`
- `customer_name`, `contact_name`, `phone_raw`, `phone_normalized`, `email`, `notes` (dữ liệu định danh cá nhân / ghi chú tiếp nhận)
- `Trip.sender_name`, `Trip.sender_phone`, `Trip.recipient_name`, `Trip.discrepancy_notes`, `Trip.delivery_notes`, `Trip.notes`, `Trip.assigned_truck_id`, `Trip.assigned_driver_id`
- `Truck.plate_number`, `Driver.full_name`, `Driver.phone`, `Driver.license_number`
- `TripEvidence`, `TripIssue.description`, `TripIssue.handled_by`, `TripIssue.resolution_notes`
- Thông tin tài chính/báo giá/số dư/giá vốn.
