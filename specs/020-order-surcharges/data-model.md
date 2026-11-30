# Data Model: Ghi Nhận và Duyệt Phụ Phí Phát Sinh Trên Đơn (SAL-08)

**Feature**: `020-order-surcharges`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/020-order-surcharges/spec.md)

## 1. Thực Thể Mới & Mở Rộng (SQLAlchemy ORM / SQLite)

### 1.1. Mở rộng `UserRole` (`src/models/user.py`)

- Bổ sung vai trò `WHS = "WHS"` (Nhân viên Kho) và `FIN = "FIN"` (Kế toán / Tài chính) vào enum `UserRole` và ràng buộc `ck_user_role_valid` (`role IN ('DSP', 'SAL', 'MGR', 'ADM', 'WHS', 'FIN')`).

### 1.2. Mở rộng `ServiceOrder` (`src/models/service_order.py` — Bảng `service_orders`)

| Trường | Kiểu & Ràng Buộc | Mô Tả |
|---|---|---|
| `collected_amount_vnd` | `Integer`, NOT NULL, DEFAULT `0`, `CHECK collected_amount_vnd >= 0` | Tổng đã thu VND (nằm trong danh sách cấm sửa từ `SAL-07`, dùng tính `PAID -> PARTIALLY_PAID` per `BR-13`) |

Và bổ sung vào enum `ServiceOrderAuditAction` + `ck_service_order_audit_action_valid`:
- `SURCHARGE_REQUESTED = "SURCHARGE_REQUESTED"`
- `SURCHARGE_APPROVED = "SURCHARGE_APPROVED"`
- `SURCHARGE_REJECTED = "SURCHARGE_REJECTED"`

### 1.3. Thực thể mới `ServiceOrderSurcharge` (`src/models/order_surcharge.py` — Bảng `service_order_surcharges`)

| Trường | Kiểu & Ràng Buộc | Mô Tả |
|---|---|---|
| `id` | `Integer`, PK, AutoIncrement | Khóa chính |
| `surcharge_code` | `String(30)`, UNIQUE, NOT NULL, INDEX | Mã phụ phí duy nhất (`SUR-YYYYMMDD-XXXXXX`, `BR-01`) |
| `service_order_id` | `Integer`, FK `service_orders.id` (`ON DELETE CASCADE`), NOT NULL, INDEX | Đơn dịch vụ nguồn |
| `service_type` | `String(20)`, NOT NULL, `CHECK IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')` | Loại dịch vụ đồng bộ từ đơn (`NFR-01`) |
| `reason` | `String(500)`, NOT NULL | Lý do phát sinh phụ phí (`3..500` ký tự) |
| `amount_vnd` | `Integer`, NOT NULL, `CHECK amount_vnd > 0` | Số tiền phụ phí nguyên dương VND (`BR-03` / SRS 5) |
| `notes` | `String(1000)`, NULLABLE | Ghi chú bổ sung tùy chọn |
| `status` | `String(20)`, NOT NULL, DEFAULT `'PENDING'`, `CHECK IN ('PENDING', 'APPROVED', 'REJECTED')`, INDEX | Trạng thái duyệt phụ phí |
| `evidence_original_name` | `String(255)`, NOT NULL | Tên tệp gốc đã làm sạch (`NFR-07`) |
| `evidence_stored_name` | `String(100)`, NOT NULL | Tên tệp UUID lưu trong thư mục riêng ngoài `/static` (`NFR-07`) |
| `evidence_content_type` | `String(100)`, NOT NULL | MIME chuẩn hóa (`application/pdf`, `image/jpeg`, `image/png`) |
| `evidence_size_bytes` | `Integer`, NOT NULL, `CHECK evidence_size_bytes > 0` | Kích thước tệp (`<= 5 MB`) |
| `requested_by_user_id` | `Integer`, FK `users.id` (`ON DELETE SET NULL`), NULLABLE | Người đề nghị (`SAL` / `DSP` / `WHS`) |
| `requested_by_username` | `String(50)`, NOT NULL | Snapshot username người đề nghị |
| `requested_by_role` | `String(20)`, NOT NULL | Vai trò tại thời điểm đề nghị |
| `requested_at` | `DateTime`, NOT NULL, UTC naive, INDEX | Thời điểm gửi đề nghị |
| `reviewed_by_user_id` | `Integer`, FK `users.id` (`ON DELETE SET NULL`), NULLABLE | Quản lý `MGR` xử lý |
| `reviewed_by_username` | `String(50)`, NULLABLE | Snapshot username người duyệt |
| `review_notes` | `String(500)`, NULLABLE | Ghi chú quyết định (bắt buộc `>= 3` ký tự khi `REJECTED`) |
| `reviewed_at` | `DateTime`, NULLABLE, UTC naive | Thời điểm duyệt / từ chối |
| `version` | `Integer`, NOT NULL, DEFAULT `1` | Khóa lạc quan chống duyệt trùng đồng thời |

## 2. Pydantic Schemas (`src/schemas/order_surcharge.py` & `src/schemas/service_order.py`)

- **`SurchargeCreateRequest`**:
  - `reason: str` (`min_length=3`, `max_length=500`)
  - `amount_vnd: int` (`gt=0`)
  - `notes: Optional[str]` (`max_length=1000`)
- **`SurchargeDecisionRequest`**:
  - `decision: Literal["APPROVED", "REJECTED"]`
  - `review_notes: Optional[str]` (`max_length=500`)
  - `version: int` (`ge=1`)
- **`OrderSurchargeItem`**:
  - `id`, `surcharge_code`, `order_code`, `service_type`, `reason`, `amount_vnd`, `notes`, `status`, `evidence_original_name`, `evidence_size_bytes`, `requested_by_username`, `requested_by_role`, `requested_at_display`, `reviewed_by_username`, `review_notes`, `reviewed_at_display`, `version`, `can_review: bool = False`, `can_download_evidence: bool = True`.
- **Mở rộng `ServiceOrderDetail`** (`src/schemas/service_order.py`):
  - Bổ sung `surcharges: List[OrderSurchargeItem] = Field(default_factory=list)`
  - Bổ sung `pending_surcharges_count: int = 0`
  - Bổ sung `can_request_surcharge: bool = False` (true khi đơn ở `CONFIRMED`/`IN_PROGRESS` và vai trò hiện hành hợp lệ với `service_type`).
