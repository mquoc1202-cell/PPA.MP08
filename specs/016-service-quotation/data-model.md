# Data Model: Lập và Kiểm Tra Báo Giá Dịch Vụ (SAL-04)

**Feature**: `016-service-quotation`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/016-service-quotation/spec.md)

## 1. Thực Thể Cơ Sở Dữ Liệu (SQLAlchemy ORM / SQLite)

### 1.1. `Quote` (`src/models/quote.py` — Bảng `quotes`)

| Trường | Kiểu & Ràng Buộc | Mô Tả |
|---|---|---|
| `id` | `Integer`, PK, AutoIncrement | Khóa chính |
| `quote_code` | `String(30)`, UNIQUE, NOT NULL, INDEX | Mã báo giá duy nhất do hệ thống cấp (`QUO-YYYYMMDD-XXXXXX`, `BR-01`) |
| `service_request_id` | `Integer`, FK `service_requests.id` (`ON DELETE RESTRICT`), NOT NULL, INDEX | Yêu cầu dịch vụ nguồn |
| `customer_id` | `Integer`, FK `customers.id` (`ON DELETE RESTRICT`), NOT NULL, INDEX | Hồ sơ khách hàng `ACTIVE` tại thời điểm lập |
| `version_number` | `Integer`, NOT NULL, `>= 1` | Số phiên bản báo giá trên cùng một `service_request_id` (unique pair `(service_request_id, version_number)`) |
| `service_type` | `String(20)`, NOT NULL, `CHECK IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')` | Khóa theo loại dịch vụ của `ServiceRequest` (`BR-02`) |
| `status` | `String(20)`, NOT NULL, `CHECK IN ('DRAFT', 'SENT', 'SUPERSEDED', 'ACCEPTED', 'REJECTED')`, INDEX | Trạng thái lưu DB theo SRS 4.1 (`EXPIRED` tính động khi đọc) |
| `scope_summary` | `String(1000)`, NOT NULL, `length 3..1000` | Phạm vi công việc báo giá (`TPL-SAL-001`) |
| `expected_schedule_summary` | `String(300)`, NOT NULL, `length 3..300` | Thời gian thực hiện dự kiến |
| `valid_until` | `Date`, NOT NULL, INDEX | Ngày hết hiệu lực (hiệu lực đến `23:59:59 Asia/Ho_Chi_Minh` theo `BR-04`) |
| `conditions` | `String(2000)`, NOT NULL, `length 3..2000` | Điều kiện áp dụng báo giá (`TPL-SAL-001`) |
| `internal_notes` | `String(2000)`, NULLABLE | Ghi chú nội bộ (không xuất PDF khách hàng nếu không thuộc điều kiện, cấm lộ `PUB-04`) |
| `total_amount_vnd` | `Integer`, NOT NULL, `>= 1` | Tổng giá trị báo giá bằng VND đã làm tròn đồng (`BR-03`) |
| `version` | `Integer`, NOT NULL, `default 1` | Khóa lạc quan chống ghi đè đồng thời trên `DRAFT` |
| `created_by_user_id` | `Integer`, FK `users.id` (`ON DELETE SET NULL`), NULLABLE | Nhân viên `SAL` tạo nháp |
| `created_by_username` | `String(50)`, NOT NULL | Snapshot tên người tạo |
| `issued_by_user_id` | `Integer`, FK `users.id` (`ON DELETE SET NULL`), NULLABLE | Nhân viên `SAL` phát hành `SENT` |
| `issued_by_username` | `String(50)`, NULLABLE | Snapshot người phát hành |
| `issued_at` | `DateTime`, NULLABLE | Thời điểm phát hành `SENT` (UTC naive) |
| `parent_quote_id` | `Integer`, FK `quotes.id` (`ON DELETE SET NULL`), NULLABLE | Dự phòng liên kết bản trước (dùng cho `SAL-05`) |
| `created_at` | `DateTime`, NOT NULL, UTC naive, INDEX | Thời điểm tạo |
| `updated_at` | `DateTime`, NOT NULL, UTC naive | Thời điểm cập nhật cuối |

Relationships:
- `service_request`: `relationship("ServiceRequest", foreign_keys=[service_request_id])`
- `customer`: `relationship("Customer", foreign_keys=[customer_id])`
- `lines`: `relationship("QuoteLine", back_populates="quote", cascade="all, delete-orphan", order_by="QuoteLine.line_order.asc(), QuoteLine.id.asc()")`
- `audit_logs`: `relationship("QuoteAuditLog", back_populates="quote", cascade="all, delete-orphan", order_by="QuoteAuditLog.created_at.desc(), QuoteAuditLog.id.desc()")`

### 1.2. `QuoteLine` (`src/models/quote.py` — Bảng `quote_lines`)

| Trường | Kiểu & Ràng Buộc | Mô Tả |
|---|---|---|
| `id` | `Integer`, PK, AutoIncrement | Khóa chính |
| `quote_id` | `Integer`, FK `quotes.id` (`ON DELETE CASCADE`), NOT NULL, INDEX | Khóa ngoại tới `quotes` |
| `line_order` | `Integer`, NOT NULL, `>= 1` | Thứ tự hiển thị dòng |
| `description` | `String(300)`, NOT NULL, `length 1..300` | Tên / mô tả hạng mục phí |
| `unit` | `String(50)`, NOT NULL, `length 1..50` | Đơn vị tính (Chuyến, Tấn, Pallet, Ngày...) |
| `quantity` | `Numeric(14, 4, asdecimal=True)`, NOT NULL, `CHECK quantity > 0` | Số lượng dương (`BR-03`) |
| `unit_price_vnd` | `Integer`, NOT NULL, `CHECK unit_price_vnd >= 0` | Đơn giá VND không âm (`BR-03`) |
| `line_amount_vnd` | `Integer`, NOT NULL, `CHECK line_amount_vnd >= 0` | Thành tiền làm tròn đến đồng bằng `Decimal` `ROUND_HALF_UP` (`BR-03`) |
| `notes` | `String(500)`, NULLABLE | Ghi chú dòng tùy chọn |

### 1.3. `QuoteAuditLog` (`src/models/quote_audit.py` — Bảng `quote_audit_logs`)

| Trường | Kiểu & Ràng Buộc | Mô Tả |
|---|---|---|
| `id` | `Integer`, PK, AutoIncrement | Khóa chính |
| `quote_id` | `Integer`, FK `quotes.id` (`ON DELETE CASCADE`), NOT NULL, INDEX | Báo giá liên quan |
| `action` | `String(30)`, NOT NULL, `CHECK IN ('DRAFT_CREATED', 'DRAFT_UPDATED', 'ISSUED', 'SUPERSEDED', 'ACCEPTED', 'REJECTED')` | Loại sự kiện vòng đời |
| `previous_status` | `String(20)`, NULLABLE | Trạng thái trước |
| `new_status` | `String(20)`, NOT NULL | Trạng thái sau |
| `total_amount_vnd` | `Integer`, NOT NULL | Tổng tiền VND tại thời điểm sự kiện (`BR-17`) |
| `actor_user_id` | `Integer`, FK `users.id` (`ON DELETE SET NULL`), NULLABLE | ID nhân sự thực hiện |
| `actor_username` | `String(50)`, NOT NULL, `length 1..50` | Snapshot tài khoản thực hiện |
| `change_summary` | `String(1000)`, NULLABLE | Tóm tắt thay đổi |
| `created_at` | `DateTime`, NOT NULL, UTC naive, INDEX | Thời điểm ghi nhận |

## 2. Pydantic Schemas (`src/schemas/quote.py`)

- **`QuoteLineInput`**:
  - `description: str` (`min_length=1, max_length=300`)
  - `unit: str` (`min_length=1, max_length=50`)
  - `quantity: Decimal` (`gt=Decimal("0")`)
  - `unit_price_vnd: int` (`ge=0`)
  - `notes: Optional[str]` (`max_length=500`)
- **`QuoteCreateRequest`**:
  - `request_code: str` (`min_length=3, max_length=30`)
  - `scope_summary: str` (`min_length=3, max_length=1000`)
  - `expected_schedule_summary: str` (`min_length=3, max_length=300`)
  - `valid_until: date`
  - `conditions: str` (`min_length=3, max_length=2000`)
  - `internal_notes: Optional[str]` (`max_length=2000`)
  - `lines: List[QuoteLineInput]` (`min_length=1`)
- **`QuoteDraftUpdateRequest`**:
  - `version: int` (`ge=1`)
  - `scope_summary: str` (`min_length=3, max_length=1000`)
  - `expected_schedule_summary: str` (`min_length=3, max_length=300`)
  - `valid_until: date`
  - `conditions: str` (`min_length=3, max_length=2000`)
  - `internal_notes: Optional[str]` (`max_length=2000`)
  - `lines: List[QuoteLineInput]` (`min_length=1`)
- **`QuoteIssueRequest`**:
  - `version: int` (`ge=1`)
- **`QuoteLineOutput`**: `id: int`, `line_order: int`, `description: str`, `unit: str`, `quantity: str`, `unit_price_vnd: int`, `line_amount_vnd: int`, `notes: Optional[str]`
- **`QuoteAuditItem`**: `id: int`, `action: str`, `previous_status: Optional[str]`, `new_status: str`, `total_amount_vnd: int`, `actor_username: str`, `change_summary: Optional[str]`, `created_at_display: str`
- **`QuoteSummaryItem`**: `id: int`, `quote_code: str`, `version_number: int`, `request_code: str`, `customer_code: str`, `customer_name: str`, `service_type: str`, `status: str`, `effective_status: str`, `is_expired: bool`, `total_amount_vnd: int`, `valid_until_display: str`, `created_by_username: str`, `created_at_display: str`
- **`QuoteDetail`** (kế thừa `QuoteSummaryItem`): bổ sung `customer_contact_name`, `customer_phone`, `customer_email`, `scope_summary`, `expected_schedule_summary`, `valid_until_iso`, `conditions`, `internal_notes`, `tax_notice: str`, `version: int`, `issued_by_username: Optional[str]`, `issued_at_display: Optional[str]`, `lines: List[QuoteLineOutput]`, `audit_logs: List[QuoteAuditItem]`.
