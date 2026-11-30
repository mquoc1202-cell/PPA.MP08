# Data Model: PAY-01 — Xác định khoản phải thu (Payment Receivable Determination)

**Feature Branch**: `033-payment-receivable-determination`  
**Created**: 2026-11-29

---

## 1. Thực thể cơ sở dữ liệu

### 1.1 Bảng mới: `cancellation_financial_exceptions` (`src/models/payment_exception.py`)

Lưu hồ sơ nghĩa vụ tài chính ngoại lệ được Bộ phận Tài chính (`FIN`) phê duyệt gắn với đơn đã `CANCELLED` (`FR-008`, `BR-17`, `NFR-05`, `NFR-12`). Tuyệt đối tách biệt khỏi tổng phải thu chuẩn (`0 VND` của đơn hủy).

| Trường | Kiểu dữ liệu | Ràng buộc | Ghi chú |
|---|---|---|---|
| `id` | `Integer` | `PRIMARY KEY, AUTOINCREMENT` | Khóa chính |
| `exception_code` | `String(30)` | `NOT NULL, UNIQUE, INDEX` | Định dạng `EXC-YYYYMMDD-XXXXXX` |
| `service_order_id` | `Integer` | `FK -> service_orders.id (ON DELETE RESTRICT), NOT NULL, INDEX` | Đơn hủy liên kết |
| `amount_vnd` | `Integer` | `NOT NULL, CHECK (amount_vnd > 0)` | Số tiền ngoại lệ nguyên VND (`BR-03`) |
| `status` | `String(20)` | `NOT NULL, DEFAULT 'APPROVED', CHECK IN ('APPROVED')` | Trạng thái phê duyệt Tài chính |
| `reason` | `String(1000)` | `NOT NULL` | Lý do & nội dung thỏa thuận ngoại lệ (NFR-12 sanitized) |
| `reference_note` | `String(500)` | `NULLABLE` | Mã biên bản/chứng từ ngoại lệ đối chiếu ngoài hệ thống |
| `approved_by_user_id` | `Integer` | `FK -> users.id (ON DELETE SET NULL), NULLABLE` | Người phê duyệt (`FIN`) |
| `approved_by_username` | `String(50)` | `NOT NULL` | Snapshot username người duyệt |
| `approved_at` | `DateTime` | `NOT NULL, UTC naive, INDEX` | Thời điểm phê duyệt |
| `idempotency_key` | `String(80)` | `NULLABLE, INDEX` | Chống gửi lặp thao tác (`NFR-05`) |
| `created_at` | `DateTime` | `NOT NULL, UTC naive` | Thời điểm tạo bản ghi |

**Unique / Idempotency constraint**:
- Index trên `(service_order_id, idempotency_key)` để đảm bảo cùng đơn + cùng `idempotency_key` luôn replay an toàn trả về bản ghi cũ, không tạo hai khoản ngoại lệ trùng lặp.

---

### 1.2 Cập nhật `ServiceOrderAuditAction` (`src/models/service_order.py`)

Thêm giá trị enum mới cho nhật ký kiểm toán `ServiceOrderAuditLog`:

```python
FINANCE_EXCEPTION_APPROVED = "FINANCE_EXCEPTION_APPROVED"  # PAY-01
```

Cập nhật `CheckConstraint ck_service_order_audit_action_valid` trên bảng `service_order_audit_logs` để chấp nhận `'FINANCE_EXCEPTION_APPROVED'` bên cạnh 10 giá trị hiện hữu.

---

### 1.3 Quan hệ với các bảng hiện hữu (Read / Reuse)

| Bảng hiện hữu | Vai trò trong PAY-01 | Quy tắc sử dụng |
|---|---|---|
| `service_orders` | Nguồn đơn hàng, `locked_quote_code`, `locked_quote_version`, `locked_amount_vnd`, `collected_amount_vnd`, `payment_due_date`, `status` | Chỉ đọc trong PAY-01 (`FIN` không sửa `locked_amount_vnd`) |
| `service_order_lines` | Ảnh chụp bất biến dòng phí báo giá chốt | Chỉ đọc hiển thị chi tiết cấu phần giá chốt |
| `quotes` (via `service_request_id`) | Tham chiếu các báo giá không được chốt (`DRAFT`, `SENT`, `REJECTED`, `EXPIRED`, `SUPERSEDED`) | Chỉ đọc hiển thị danh sách loại trừ khỏi tổng phải thu |
| `service_order_surcharges` | Nguồn phụ phí `APPROVED` (cộng vào tổng phải thu) và `PENDING`/`REJECTED` (tham khảo loại trừ) | Chỉ đọc trong PAY-01; không cho `FIN` thêm/sửa/duyệt |
| `order_customer_snapshots` | Thông tin khách hàng bất biến gắn đơn | Chỉ đọc |

---

## 2. Pydantic Schemas (`src/schemas/payment_receivable.py`)

### 2.1 `ReceivableReferenceQuoteItem`
- `quote_code: str`
- `version_number: int`
- `status: str` (`DRAFT` / `SENT` / `REJECTED` / `EXPIRED` / `SUPERSEDED`)
- `total_amount_vnd: int`
- `exclusion_reason: str` (lý do không cộng vào phải thu chuẩn)

### 2.2 `ReceivableSurchargeBreakdownItem`
- `surcharge_code: str`
- `reason: str`
- `amount_vnd: int`
- `status: str` (`APPROVED` / `PENDING` / `REJECTED`)
- `included_in_receivable: bool` (`True` khi `APPROVED`, `False` khi `PENDING`/`REJECTED`)
- `requested_by_username: str`
- `requested_at_display: str`
- `reviewed_by_username: Optional[str] = None`
- `reviewed_at_display: Optional[str] = None`

### 2.3 `CancellationExceptionItem`
- `id: int`
- `exception_code: str`
- `order_code: str`
- `amount_vnd: int`
- `status: str`
- `reason: str`
- `reference_note: Optional[str] = None`
- `approved_by_username: str`
- `approved_at_display: str`
- `idempotent_replay: bool = False`

### 2.4 `CreateCancellationExceptionRequest`
- `amount_vnd: int = Field(..., gt=0, le=100_000_000_000)` — số nguyên dương VND (`BR-03`)
- `reason: str = Field(..., min_length=3, max_length=1000)` — bắt buộc nhập lý do, khử XSS (`NFR-12`)
- `reference_note: Optional[str] = Field(default=None, max_length=500)` — tham chiếu biên bản ngoại lệ (tùy chọn), khử XSS (`NFR-12`)
- `idempotency_key: Optional[str] = Field(default=None, max_length=80)` — khóa chống lặp (`NFR-05`)

### 2.5 `ReceivableSummaryItem` (Item trong danh sách `FIN`/`SAL`/`MGR`)
- `order_code: str`
- `service_type: str`
- `order_status: str`
- `operational_status: str`
- `snapshot_customer_code: str`
- `snapshot_customer_name: str`
- `locked_quote_code: str`
- `locked_amount_vnd: int`
- `approved_surcharges_vnd: int`
- `pending_surcharges_count: int`
- `total_receivable_vnd: int`
- `collected_amount_vnd: int`
- `remaining_amount_vnd: int`
- `payment_status: str` (`UNPAID` / `PARTIALLY_PAID` / `PAID` / `NOT_APPLICABLE`)
- `payment_due_date_display: str`
- `is_payment_overdue: bool`
- `is_receivable_active: bool`
- `exception_obligations_count: int`
- `exception_total_vnd: int`

### 2.6 `ReceivableAggregateTotals` (Tổng hợp trên tập đơn hiệu lực)
- `active_order_count: int`
- `total_receivable_vnd: int`
- `total_collected_vnd: int`
- `total_remaining_vnd: int`
- `unpaid_count: int`
- `partially_paid_count: int`
- `paid_count: int`

### 2.7 `ReceivableDetail` (Kế thừa/mở rộng `ReceivableSummaryItem`)
- `locked_quote_version: int`
- `confirmed_by_username: str`
- `confirmed_at_display: str`
- `cancelled_at_display: Optional[str] = None`
- `cancellation_reason: Optional[str] = None`
- `locked_quote_lines: List[ServiceOrderLineItem]`
- `approved_surcharges: List[ReceivableSurchargeBreakdownItem]`
- `non_approved_surcharges: List[ReceivableSurchargeBreakdownItem]`
- `reference_other_quotes: List[ReceivableReferenceQuoteItem]`
- `exception_obligations: List[CancellationExceptionItem]`
- `can_edit_pricing_sources: bool = False` (luôn `False` ở PAY-01)
- `can_create_cancellation_exception: bool = False` (`True` CHỈ khi `actor_role == FIN` và `order_status == CANCELLED`)
- `audit_logs: List[ServiceOrderAuditItem]`

### 2.8 `ReceivableCoordinationItem` (DTO tối giản cho `DSP`/`WHS` — FR-009)
- `order_code: str`
- `service_type: str`
- `order_status: str`
- `operational_status: str`
- `snapshot_customer_name: str`
- `payment_status: str`
- `payment_due_date_display: str`
- `is_payment_overdue: bool`
- `has_pending_surcharges: bool`
- `pending_surcharges_count: int`
- `coordination_note: str` (hướng dẫn phối hợp, KHÔNG chứa số tiền, báo giá hay công nợ nhạy cảm)

---

## 3. Quy tắc tính toán & bất biến trạng thái

1. **Đơn hiệu lực (`CONFIRMED`, `IN_PROGRESS`, `COMPLETED`)**:
   - `total_receivable_vnd = locked_amount_vnd + sum(APPROVED surcharges.amount_vnd)`
   - `remaining_amount_vnd = max(0, total_receivable_vnd - collected_amount_vnd)`
   - `payment_status`: `UNPAID` (`collected == 0`), `PAID` (`remaining == 0`), `PARTIALLY_PAID` (`0 < collected < total_receivable`)
   - Chuyển vận hành sang `COMPLETED` không tự sinh khoản thu hay đổi `payment_status` (`BR-06`).
2. **Đơn đã hủy (`CANCELLED`)**:
   - `total_receivable_vnd = 0`, `approved_surcharges_vnd = 0`, `collected_amount_vnd = 0`, `remaining_amount_vnd = 0`
   - `payment_status = "NOT_APPLICABLE"`, `is_payment_overdue = False`, `is_receivable_active = False`
   - `locked_amount_vnd` và `locked_quote_lines` được giữ nguyên để tra cứu lịch sử (`BR-16`).
   - `exception_obligations` lưu riêng nghĩa vụ ngoại lệ được `FIN` phê duyệt; `exception_total_vnd` hiển thị tách biệt, không gộp vào `total_receivable_vnd` chuẩn.
