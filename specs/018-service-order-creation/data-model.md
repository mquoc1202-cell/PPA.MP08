# Data Model: Xác Nhận Báo Giá và Tạo Đơn Dịch Vụ (SAL-06)

**Feature**: `018-service-order-creation`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/018-service-order-creation/spec.md)

## 1. Thực Thể Mới & Tích Hợp (SQLAlchemy ORM / SQLite)

### 1.1. `ServiceOrder` (`src/models/service_order.py` — Bảng `service_orders`)

| Trường | Kiểu & Ràng Buộc | Mô Tả |
|---|---|---|
| `id` | `Integer`, PK, AutoIncrement | Khóa chính |
| `order_code` | `String(30)`, UNIQUE, NOT NULL, INDEX | Mã đơn duy nhất (`ORD-YYYYMMDD-XXXXXX`, `BR-01`) |
| `service_request_id` | `Integer`, FK `service_requests.id` (`ON DELETE RESTRICT`), UNIQUE, NOT NULL, INDEX | Khóa 1-1 chống sinh đơn thứ hai (`BR-05`) |
| `quote_id` | `Integer`, FK `quotes.id` (`ON DELETE RESTRICT`), UNIQUE, NOT NULL, INDEX | Báo giá `ACCEPTED` tạo nên đơn này |
| `customer_id` | `Integer`, FK `customers.id` (`ON DELETE RESTRICT`), NOT NULL, INDEX | Hồ sơ khách hàng `ACTIVE` tại thời điểm chốt |
| `customer_snapshot_id` | `Integer`, FK `order_customer_snapshots.id` (`ON DELETE RESTRICT`), UNIQUE, NOT NULL | Bản chụp khách hàng bất biến (`SAL-01` / `BR-16`) |
| `service_type` | `String(20)`, NOT NULL, `CHECK IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')` | Khóa theo yêu cầu/báo giá (`BR-02`) |
| `status` | `String(20)`, NOT NULL, DEFAULT `'CONFIRMED'`, `CHECK IN ('CONFIRMED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')`, INDEX | Trạng thái chung của đơn (SRS Mục 4.2) |
| `operational_status` | `String(30)`, NOT NULL | Trạng thái chi tiết vận hành khởi tạo (`UNASSIGNED` hoặc `WAITING_RECEIPT`, tách biệt khỏi `status` per SRS 4.2) |
| `locked_quote_code` | `String(30)`, NOT NULL | Snapshot mã báo giá chốt |
| `locked_quote_version` | `Integer`, NOT NULL, `>= 1` | Snapshot phiên bản báo giá chốt |
| `locked_amount_vnd` | `Integer`, NOT NULL, `CHECK locked_amount_vnd > 0` | Snapshot tổng giá trị chốt VND (`BR-03` / `BR-13`) |
| `scope_summary` | `String(1000)`, NOT NULL | Snapshot phạm vi công việc |
| `committed_schedule_summary` | `String(300)`, NOT NULL | Thời gian cam kết thực hiện đơn |
| `conditions` | `String(2000)`, NOT NULL | Snapshot điều kiện áp dụng |
| `service_snapshot_json` | `Text`, NOT NULL | Snapshot JSON thông tin giao nhận/thuê/kho chốt |
| `payment_due_date` | `Date`, NOT NULL, INDEX | Ngày đến hạn thanh toán do `SAL` nhập |
| `linked_trip_id` | `Integer`, FK `trips.id` (`ON DELETE RESTRICT`), NULLABLE, UNIQUE | Chuyến vận tải `UNASSIGNED` nếu `FREIGHT` |
| `linked_rental_id` | `Integer`, FK `rental_records.id` (`ON DELETE RESTRICT`), NULLABLE, UNIQUE | Hồ sơ thuê `UNASSIGNED` nếu `RENTAL` |
| `linked_warehouse_lot_id` | `Integer`, FK `warehouse_lots.id` (`ON DELETE RESTRICT`), NULLABLE, UNIQUE | Lô kho `WAITING_RECEIPT` nếu `WAREHOUSE` |
| `confirmed_by_user_id` | `Integer`, FK `users.id` (`ON DELETE SET NULL`), NULLABLE | Nhân viên `SAL` xác nhận đơn |
| `confirmed_by_username` | `String(50)`, NOT NULL | Snapshot người xác nhận |
| `confirmed_at` | `DateTime`, NOT NULL, UTC naive, INDEX | Thời điểm xác nhận đơn |
| `version` | `Integer`, NOT NULL, default 1 | Khóa lạc quan |

### 1.2. `ServiceOrderLine` (`src/models/service_order.py` — Bảng `service_order_lines`)
Snapshot bất biến các dòng phí từ báo giá `ACCEPTED`:
- `id` (PK), `service_order_id` (`FK service_orders.id ON DELETE CASCADE`, INDEX), `line_order`, `description`, `unit`, `quantity` (`Numeric(14, 4)`), `unit_price_vnd` (`Integer`), `line_amount_vnd` (`Integer`), `notes` (`String(500)` nullable).

### 1.3. `ServiceOrderAuditLog` (`src/models/service_order.py` — Bảng `service_order_audit_logs`)
Nhật ký kiểm toán `BR-17` của đơn:
- `id` (PK), `service_order_id` (`FK service_orders.id ON DELETE CASCADE`, INDEX), `action` (`CHECK IN ('CREATED_CONFIRMED', 'NOTE_UPDATED', 'CANCELLED')`), `previous_status`, `new_status`, `actor_user_id`, `actor_username`, `reason`, `change_summary`, `created_at`.

### 1.4. `RentalRecord` (`src/models/rental_record.py` — Bảng `rental_records`)
Bản ghi vận hành khởi tạo cho dịch vụ `RENTAL` (SRS Mục 4.2 & 5):
- `id` (PK), `rental_code` (`String(30)`, UNIQUE, `RNT-YYYYMMDD-XXXXXX`), `customer_id` (`FK customers.id`, NOT NULL)
- `status` (`String(20)`, NOT NULL, DEFAULT `'UNASSIGNED'`, `CHECK IN ('UNASSIGNED', 'RESERVED', 'HANDED_OVER', 'RETURNED', 'COMPLETED', 'CANCELLED')`)
- `desired_vehicle_type` (`String(150)`, NOT NULL), `expected_start_time` (`DateTime`, NOT NULL), `expected_end_time` (`DateTime`, NOT NULL), `rental_purpose` (`String(500)`, NOT NULL)
- `recipient_name` (`String(200)`, NOT NULL), `recipient_phone` (`String(20)`, NOT NULL)
- `assigned_truck_id` (`FK trucks.id`, NULLABLE), `created_at`, `updated_at`.

### 1.5. `WarehouseLot` & `WarehouseLotLine` (`src/models/warehouse_lot.py`)
Bản ghi vận hành khởi tạo cho dịch vụ `WAREHOUSE` (SRS Mục 4.2, 5, `BR-10`, `BR-11`):
- **`warehouse_lots`**: `id` (PK), `lot_code` (`String(30)`, UNIQUE, `LOT-YYYYMMDD-XXXXXX`), `customer_id` (`FK customers.id`, NOT NULL), `status` (`String(20)`, NOT NULL, DEFAULT `'WAITING_RECEIPT'`, `CHECK IN ('WAITING_RECEIPT', 'IN_STORAGE', 'COMPLETED', 'CANCELLED')`), `cargo_description` (`String(500)`, NOT NULL), `expected_inbound_time` (`DateTime`, NOT NULL), `expected_outbound_time` (`DateTime`, NOT NULL), `contact_name` (`String(200)`, NOT NULL), `contact_phone` (`String(20)`, NOT NULL), `created_at`, `updated_at`.
- **`warehouse_lot_lines`**: `id` (PK), `warehouse_lot_id` (`FK warehouse_lots.id ON DELETE CASCADE`, INDEX), `item_description` (`String(300)`, NOT NULL), `counting_unit` (`String(30)`, NOT NULL), `planned_quantity` (`Integer`, NOT NULL, `CHECK planned_quantity > 0`), `current_stock_quantity` (`Integer`, NOT NULL, DEFAULT 0, `CHECK current_stock_quantity >= 0`).

## 2. Pydantic Schemas (`src/schemas/service_order.py`)

- **`ConfirmQuoteOrderRequest`**:
  - `payment_due_date: date`
  - `committed_schedule_summary: Optional[str]` (`max_length=300`)
  - `contact_channel: Optional[Literal["PHONE", "EMAIL", "MEETING", "OTHER"]] = "EMAIL"` (dùng nếu báo giá đang `SENT` cần ghi nhận `ACCEPTED` đồng thời)
  - `actual_feedback_at: Optional[str] = None`
  - `feedback_content: Optional[str]` (`max_length=2000`)
  - `quote_version: int` (`ge=1`)
  - `shipper_name: Optional[str]` (`max_length=100` — dùng cho `FREIGHT`)
  - `shipper_phone: Optional[str]` (`max_length=20` — dùng cho `FREIGHT`)
  - `consignee_name: Optional[str]` (`max_length=100` — dùng cho `FREIGHT`)
  - `consignee_phone: Optional[str]` (`max_length=20` — dùng cho `FREIGHT`)
- **`ServiceOrderLineItem`**: `id`, `line_order`, `description`, `unit`, `quantity`, `unit_price_vnd`, `line_amount_vnd`, `notes`.
- **`ServiceOrderSummaryItem`**: `id`, `order_code`, `service_type`, `status`, `operational_status`, `operational_record_code`, `request_code`, `locked_quote_code`, `locked_quote_version`, `snapshot_customer_code`, `snapshot_customer_name`, `locked_amount_vnd`, `payment_due_date_display`, `confirmed_by_username`, `confirmed_at_display`.
- **`ServiceOrderDetail`** (kế thừa `ServiceOrderSummaryItem`): `snapshot_contact_name`, `snapshot_phone`, `snapshot_email`, `snapshot_address`, `scope_summary`, `committed_schedule_summary`, `conditions`, `payment_due_date_iso`, `tax_notice`, `service_snapshot: Dict[str, Any]`, `lines: List[ServiceOrderLineItem]`, `audit_logs`, `idempotent_replay: bool = False`.
- Mở rộng **`QuoteDetail`** (`src/schemas/quote.py`) và **`SalesRequestDetail`** (`src/schemas/sales_request.py`):
  - `QuoteDetail.can_confirm_order: bool = False` (true khi `effective_status in {'SENT', 'ACCEPTED'}` và yêu cầu chưa có `order_code`).
  - `QuoteDetail.order_code: Optional[str] = None`.
