# Data Model: PAY-04 — Tra cứu công nợ và lịch sử

**Feature Branch**: `036-payment-debt-history-lookup`  
**Created**: 2026-11-29

---

## 1. Thực thể cơ sở dữ liệu

### 1.1 Bảng mới: `payment_due_date_logs` (`src/models/payment_due_date_log.py`)

Bản ghi kiểm toán bất biến cho mọi lần cập nhật ngày đến hạn thanh toán trên đơn dịch vụ (`BR-17`, PAY-04).

| Trường | Kiểu dữ liệu | Ràng buộc | Ghi chú |
|---|---|---|---|
| `id` | `Integer` | `PRIMARY KEY, AUTOINCREMENT` | Khóa chính |
| `service_order_id` | `Integer` | `FK -> service_orders.id (ON DELETE CASCADE), NOT NULL, INDEX` | Đơn dịch vụ được cập nhật hạn |
| `previous_due_date` | `Date` | `NOT NULL` | Ngày đến hạn trước khi đổi |
| `new_due_date` | `Date` | `NOT NULL` | Ngày đến hạn mới |
| `was_overdue_before` | `Boolean` | `NOT NULL, DEFAULT False` | Đánh dấu đơn đã từng quá hạn trước khi sửa (`True` nếu trước khi sửa `today_hcm > previous_due_date` và `remaining > 0`) |
| `remaining_amount_snapshot_vnd` | `Integer` | `NOT NULL, CHECK (>= 0)` | Số còn phải thu tại thời điểm đổi hạn |
| `reason` | `String(500)` | `NOT NULL` | Lý do gia hạn/điều chỉnh (`NFR-12` sanitized, 3..500 ký tự) |
| `updated_by_user_id` | `Integer` | `FK -> users.id (ON DELETE SET NULL), NULLABLE` | `SAL` hoặc `FIN` thực hiện |
| `updated_by_username` | `String(50)` | `NOT NULL` | Snapshot username |
| `updated_by_role` | `String(20)` | `NOT NULL` | Snapshot role (`SAL` hoặc `FIN`) |
| `idempotency_key` | `String(80)` | `NULLABLE, INDEX` | Khóa chống gửi lặp (`NFR-05`) |
| `created_at` | `DateTime` | `NOT NULL, UTC naive, INDEX` | Thời điểm cập nhật |

**Indexes & CheckConstraints**:
- `CheckConstraint`: `remaining_amount_snapshot_vnd >= 0` (`ck_pay_due_log_rem_nonneg`)
- `CheckConstraint`: `length(trim(reason)) >= 3` (`ck_pay_due_log_reason_len`)
- `Index`: `ix_pay_due_log_order_idem` trên `(service_order_id, idempotency_key)`

---

### 1.2 Cập nhật `ServiceOrder` & `ServiceOrderAuditAction` (`src/models/service_order.py`)

- Thêm `PAYMENT_DUE_DATE_UPDATED = "PAYMENT_DUE_DATE_UPDATED"` vào `ServiceOrderAuditAction` và `CheckConstraint ck_service_order_audit_action_valid` (kèm auto-migration SQLite trong `src/main.py`).
- Thêm relationship `due_date_logs` trên `ServiceOrder` (sắp xếp `created_at DESC, id DESC`).

---

## 2. Pydantic Schemas (`src/schemas/payment_receivable.py`)

### 2.1 `UpdatePaymentDueDateRequest`
- `payment_due_date: date` — ngày đến hạn mới (định dạng `YYYY-MM-DD`).
- `reason: str = Field(..., min_length=3, max_length=500)` — lý do bắt buộc, khử XSS (`NFR-12`).
- `version: int = Field(..., ge=1)` — optimistic locking (`NFR-05`).
- `idempotency_key: Optional[str] = Field(default=None, max_length=80)` — chống lặp (`NFR-05`).

### 2.2 `DueDateChangeItem`
- `id: int`
- `order_code: str`
- `previous_due_date_display: str`
- `new_due_date_display: str`
- `was_overdue_before: bool`
- `remaining_amount_snapshot_vnd: int`
- `reason: str`
- `updated_by_username: str`
- `updated_by_role: str`
- `created_at_display: str`
- `idempotent_replay: bool = False`

### 2.3 Mở rộng `ReceivableSummaryItem`, `ReceivableAggregateTotals`, `ReceivableDetail`
- `ReceivableSummaryItem`: thêm `customer_id: int = 0` và `payment_due_date_iso: str = ""`.
- `ReceivableAggregateTotals`: thêm `overdue_count: int = 0`, `overdue_remaining_vnd: int = 0`, `snapshot_at_display: str = ""`.
- `ReceivableDetail`: thêm `version: int = 1`, `due_date_history: List[DueDateChangeItem] = Field(default_factory=list)`, `can_update_due_date: bool = False` (`True` CHỈ khi `actor_role in {'SAL', 'FIN'} and is_receivable_active`).
