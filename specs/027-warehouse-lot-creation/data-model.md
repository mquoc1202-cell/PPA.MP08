# Data Model: WHS-01 — Tạo lô hàng từ đơn kho (Warehouse Lot Creation & Preparation)

**Feature Branch**: `027-warehouse-lot-creation` | **Date**: 2026-11-29 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/027-warehouse-lot-creation/spec.md)

---

## 1. Extended Existing Entities

### 1.1 `WarehouseLot` (`src/models/warehouse_lot.py` — Bảng `warehouse_lots`)

Giữ nguyên toàn bộ các cột hiện có từ `SAL-06` (`id`, `lot_code`, `customer_id`, `status`, `cargo_description`, `expected_inbound_time`, `expected_outbound_time`, `contact_name`, `contact_phone`, `created_at`, `updated_at`) và mở rộng các cột phục vụ `WHS-01`:

| Field Name | SQL Type | Null | Default | Constraints / Purpose |
| :--- | :--- | :---: | :---: | :--- |
| `storage_requirements` | `String(2000)` | Y | `NULL` | Yêu cầu bảo quản hàng hóa xem trước khi nhận (`WHS-01`/`WHS-02`) |
| `handling_notes` | `String(2000)` | Y | `NULL` | Ghi chú bốc xếp / lưu ý đặc biệt tại kho |
| `prepared_by_user_id` | `Integer` FK -> `users.id` | Y | `NULL` | `ON DELETE SET NULL`; ID nhân viên `WHS` tạo/chuẩn bị lô |
| `prepared_by_username` | `String(50)` | Y | `NULL` | Username nhân viên `WHS` chuẩn bị lô |
| `prepared_at` | `DateTime` | Y | `NULL` | Thời điểm `WHS` chốt chuẩn bị hồ sơ lô (`UTC naive`) |
| `preparation_idempotency_key` | `String(80)` | Y | `NULL` | `INDEX`; Khóa chống tạo lặp/đồng thời (`NFR-05`) |
| `version` | `Integer` | N | `1` | Kiểm soát đồng thời khóa lạc quan |

- **Relationships**:
  - `customer`: `relationship("Customer", foreign_keys=[customer_id])`
  - `lines`: `relationship("WarehouseLotLine", back_populates="warehouse_lot", cascade="all, delete-orphan", order_by="WarehouseLotLine.id.asc()")`
  - `audit_logs`: `relationship("WarehouseLotAuditLog", back_populates="warehouse_lot", cascade="all, delete-orphan", order_by="WarehouseLotAuditLog.created_at.desc(), WarehouseLotAuditLog.id.desc()")`

### 1.2 `WarehouseLotLine` (`src/models/warehouse_lot.py` — Bảng `warehouse_lot_lines`)

Mở rộng thực thể dòng hàng trong lô (`warehouse_lot_lines`):

| Field Name | SQL Type | Null | Default | Constraints / Purpose |
| :--- | :--- | :---: | :---: | :--- |
| `item_code` | `String(60)` | Y | `NULL` | Mã hàng hóa chuẩn hóa uppercase trong phạm vi lô; bắt buộc 2..60 ký tự qua `WHS-01` |
| `item_description` | `String(300)` | N | — | Tên / mô tả hàng hóa |
| `counting_unit` | `String(30)` | N | — | Đơn vị đếm (`Kiện`, `Pallet`, `Thùng`,...) — không cộng gộp khác đơn vị |
| `planned_quantity` | `Integer` | N | — | `CHECK (planned_quantity > 0)` |
| `current_stock_quantity` | `Integer` | N | `0` | `CHECK (current_stock_quantity >= 0)`; luôn `= 0` khi chưa có phiếu nhập |
| `has_transactions` | `Boolean` | N | `False` | `True` khi dòng đã phát sinh phiếu nhập/xuất -> khóa đổi `item_code` và `counting_unit` |

---

## 2. New Entity

### 2.1 `WarehouseLotAuditLog` (`src/models/warehouse_lot_audit.py` — Bảng `warehouse_lot_audits`)

Nhật ký kiểm toán bất biến (`BR-17`) cho vòng đời hồ sơ lô kho (`WHS-01`..`WHS-06`):

| Field Name | SQL Type | Null | Default | Constraints / Purpose |
| :--- | :--- | :---: | :---: | :--- |
| `id` | `Integer` PK | N | Auto | Khóa chính |
| `warehouse_lot_id` | `Integer` FK -> `warehouse_lots.id` | N | — | `ON DELETE CASCADE`, `INDEX` |
| `action` | `String(40)` | N | — | `CHECK IN ('LOT_CREATED', 'LOT_PREPARED', 'LOT_UPDATED', 'LINE_ADDED', 'LINE_UPDATED', 'LOT_IN_STORAGE', 'LOT_COMPLETED', 'LOT_CANCELLED')` |
| `previous_status` | `String(20)` | Y | `NULL` | Trạng thái trước khi thay đổi |
| `new_status` | `String(20)` | N | — | Trạng thái sau thao tác |
| `actor_user_id` | `Integer` FK -> `users.id` | Y | `NULL` | `ON DELETE SET NULL` |
| `actor_username` | `String(50)` | N | — | Username thực hiện |
| `actor_role` | `String(20)` | N | — | Vai trò thực hiện (`WHS`) |
| `change_summary` | `String(1500)` | N | — | Tóm tắt nội dung khởi tạo / chỉnh sửa |
| `created_at` | `DateTime` | N | UTC now | `INDEX`, UTC naive |

---

## 3. Pydantic DTOs (`src/schemas/warehouse.py`)

### 3.1 Input DTOs (`extra="forbid"`, NFR-12 XSS-sanitized)

- **`WarehouseLotLineInput`**:
  - `item_code: str` (`2..60` ký tự chữ/số/gạch ngang/gạch dưới/chấm, chuẩn hóa uppercase)
  - `item_description: str` (`2..300` ký tự, lọc XSS)
  - `counting_unit: str` (`1..30` ký tự, lọc XSS)
  - `planned_quantity: int = Field(..., ge=1)`
- **`WarehouseLotCreateRequest`**:
  - `order_code: str` (`5..30` ký tự, uppercase)
  - `customer_id: Optional[int] = Field(default=None, ge=1)` (nếu truyền và khác `order.customer_id` -> từ chối)
  - `expected_inbound_time: Optional[datetime] = None` (fallback về thời điểm trên đơn nếu giữ nguyên)
  - `expected_outbound_time: Optional[datetime] = None` (bắt buộc `> expected_inbound_time`)
  - `storage_requirements: Optional[str] = Field(default=None, max_length=2000)`
  - `handling_notes: Optional[str] = Field(default=None, max_length=2000)`
  - `lines: List[WarehouseLotLineInput]` (`min_length=1`, không trùng `item_code`)
  - `idempotency_key: Optional[str] = Field(default=None, max_length=80)`
- **`WarehouseLotUpdateRequest`**:
  - `customer_id: Optional[int] = Field(default=None, ge=1)` (từ chối nếu khác khách của lô)
  - `expected_inbound_time: Optional[datetime] = None`
  - `expected_outbound_time: Optional[datetime] = None`
  - `contact_name: Optional[str] = Field(default=None, max_length=200)`
  - `contact_phone: Optional[str] = Field(default=None, max_length=20)`
  - `storage_requirements: Optional[str] = Field(default=None, max_length=2000)`
  - `handling_notes: Optional[str] = Field(default=None, max_length=2000)`
  - `version: int = Field(..., ge=1)`
- **`WarehouseLotLineUpdateRequest`**:
  - `item_code: Optional[str] = Field(default=None, max_length=60)` (bị từ chối nếu dòng `has_transactions=True` và đổi giá trị)
  - `item_description: Optional[str] = Field(default=None, max_length=300)`
  - `counting_unit: Optional[str] = Field(default=None, max_length=30)` (bị từ chối nếu dòng `has_transactions=True` và đổi giá trị)
  - `planned_quantity: Optional[int] = Field(default=None, ge=1)`
  - `version: int = Field(..., ge=1)`

### 3.2 Output Projections

- **`WarehousePendingOrderItem`**: Thông tin đơn kho `CONFIRMED` chờ chuẩn bị lô (`order_code`, `status`, `customer_name`, `customer_code`, `linked_lot_code`, `lot_prepared`, `expected_schedule_display`).
- **`WarehouseLotLineItem`**: `id`, `item_code`, `item_description`, `counting_unit`, `planned_quantity`, `current_stock_quantity`, `has_transactions`, `can_edit_identity` (`not has_transactions and lot_editable`).
- **`WarehouseUnitTotalItem`**: `counting_unit`, `line_count`, `total_planned_quantity`, `total_current_stock` (tổng tách riêng từng đơn vị đếm, không bao giờ gộp khác đơn vị).
- **`WarehouseLotAuditItem`**: `id`, `action`, `previous_status`, `new_status`, `actor_username`, `actor_role`, `change_summary`, `created_at_display`.
- **`WarehouseLotSummaryItem`**: Dùng cho danh sách phân trang (`id`, `lot_code`, `order_code`, `order_status`, `status`, `customer_id`, `customer_name`, `customer_code`, `cargo_description`, `expected_inbound_display`, `expected_outbound_display`, `line_count`, `is_prepared`, `version`).
- **`WarehouseLotDetail`**: Kế thừa `WarehouseLotSummaryItem`, bổ sung `contact_name`, `contact_phone`, `expected_inbound_iso`, `expected_outbound_iso`, `storage_requirements`, `handling_notes`, `prepared_by_username`, `prepared_at_display`, `can_edit_lot`, `can_add_line`, `edit_block_reason`, `lines`, `unit_totals`, `audit_logs`, `idempotent_replay`.

---

## 4. State & Invariants (`BR-10` / `WHS-01`)

```text
ServiceOrder (WAREHOUSE, CONFIRMED, not CANCELLED/COMPLETED)
   └── 1-1 ──▶ WarehouseLot (WAITING_RECEIPT, customer_id locked, stock=0)
                  ├── Before 1st transaction (has_transactions=False):
                  │      can edit item_code, item_description, counting_unit, planned_quantity, notes
                  ├── After line transaction (has_transactions=True):
                  │      item_code & counting_unit LOCKED on used line; adding NEW lines still allowed
                  └── Terminal (COMPLETED / CANCELLED): all lot/line edits locked
```
