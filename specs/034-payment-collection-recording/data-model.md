# Data Model: PAY-02 — Ghi nhận thu tiền (Payment Collection Recording)

**Feature Branch**: `034-payment-collection-recording`  
**Created**: 2026-11-29

---

## 1. Thực thể cơ sở dữ liệu

### 1.1 Bảng mới: `payment_transactions` (`src/models/payment_transaction.py`)

Lưu các giao dịch thu tiền thực tế (`COLLECTION` ở PAY-02; dự phòng `REVERSAL` ở PAY-03) gắn với `ServiceOrder`. Bản ghi `POSTED` là bất biến (`BR-14`, `BR-16`).

| Trường | Kiểu dữ liệu | Ràng buộc | Ghi chú |
|---|---|---|---|
| `id` | `Integer` | `PRIMARY KEY, AUTOINCREMENT` | Khóa chính |
| `transaction_code` | `String(30)` | `NOT NULL, UNIQUE, INDEX` | Định dạng `PAY-YYYYMMDD-XXXXXX` |
| `service_order_id` | `Integer` | `FK -> service_orders.id (ON DELETE RESTRICT), NOT NULL, INDEX` | Đơn dịch vụ liên kết |
| `transaction_type` | `String(20)` | `NOT NULL, DEFAULT 'COLLECTION', CHECK IN ('COLLECTION', 'REVERSAL')` | PAY-02 luôn tạo `'COLLECTION'` |
| `status` | `String(20)` | `NOT NULL, DEFAULT 'POSTED', CHECK IN ('POSTED', 'REVERSED')` | Trạng thái bản ghi thu |
| `amount_vnd` | `Integer` | `NOT NULL, CHECK (amount_vnd > 0)` | Số tiền thu nguyên dương VND (`BR-03`) |
| `actual_paid_at` | `DateTime` | `NOT NULL, UTC naive, INDEX` | Thời điểm thực tế nhận tiền (không quá hiện tại +15 phút) |
| `payment_method` | `String(20)` | `NOT NULL, CHECK IN ('CASH', 'BANK_TRANSFER')` | Phương thức thu tiền |
| `reference_code` | `String(120)` | `NULLABLE` | Tham chiếu chứng từ; bắt buộc khi `BANK_TRANSFER` |
| `normalized_reference_key` | `String(120)` | `NULLABLE, INDEX` | Chuẩn hóa `strip().upper()` cho `BANK_TRANSFER` để chống trùng trên cùng đơn |
| `notes` | `String(1000)` | `NULLABLE` | Ghi chú nội bộ (NFR-12 sanitized) |
| `evidence_orig_name` | `String(255)` | `NULLABLE` | Tên gốc tệp bằng chứng (tùy chọn, NFR-07) |
| `evidence_stored_name` | `String(255)` | `NULLABLE` | Tên lưu trữ an toàn (UUID) |
| `evidence_content_type` | `String(100)` | `NULLABLE` | MIME type kiểm chứng qua magic bytes |
| `evidence_size_bytes` | `Integer` | `NULLABLE, CHECK (evidence_size_bytes IS NULL OR (evidence_size_bytes > 0 AND evidence_size_bytes <= 5242880))` | Dung lượng tối đa 5 MB (`NFR-07`) |
| `recorded_by_user_id` | `Integer` | `FK -> users.id (ON DELETE SET NULL), NULLABLE` | Nhân viên Tài chính ghi nhận |
| `recorded_by_username` | `String(50)` | `NOT NULL` | Snapshot username người ghi |
| `recorded_at` | `DateTime` | `NOT NULL, UTC naive, INDEX` | Thời điểm xác nhận ghi sổ hệ thống |
| `idempotency_key` | `String(80)` | `NULLABLE, INDEX` | Khóa chống gửi lặp thao tác (`NFR-05`) |
| `created_at` | `DateTime` | `NOT NULL, UTC naive` | Thời điểm tạo bản ghi |

**Indexes & CheckConstraints**:
- `CheckConstraint`: `amount_vnd > 0` (`ck_pay_tx_amount_pos`)
- `CheckConstraint`: `transaction_type IN ('COLLECTION', 'REVERSAL')` (`ck_pay_tx_type_valid`)
- `CheckConstraint`: `status IN ('POSTED', 'REVERSED')` (`ck_pay_tx_status_valid`)
- `CheckConstraint`: `payment_method IN ('CASH', 'BANK_TRANSFER')` (`ck_pay_tx_method_valid`)
- `CheckConstraint`: `(payment_method != 'BANK_TRANSFER') OR (reference_code IS NOT NULL AND length(trim(reference_code)) > 0)` (`ck_pay_tx_bank_ref_req`)
- `CheckConstraint`: `evidence_size_bytes IS NULL OR (evidence_size_bytes > 0 AND evidence_size_bytes <= 5242880)` (`ck_pay_tx_evidence_size`)
- `Index`: `ix_pay_tx_order_idem` trên `(service_order_id, idempotency_key)`
- `Index`: `ix_pay_tx_order_bank_ref` trên `(service_order_id, normalized_reference_key)`

---

### 1.2 Cập nhật `ServiceOrder` & `ServiceOrderAuditAction` (`src/models/service_order.py`)

- Thêm `PAYMENT_RECORDED = "PAYMENT_RECORDED"` vào `ServiceOrderAuditAction` và `CheckConstraint ck_service_order_audit_action_valid`.
- Thêm relationship `payment_transactions` trên `ServiceOrder` (sắp xếp `recorded_at DESC, id DESC`).

---

## 2. Pydantic Schemas (`src/schemas/payment_transaction.py` & mở rộng `src/schemas/payment_receivable.py`)

### 2.1 `RecordPaymentRequest` (`src/schemas/payment_transaction.py`)
- `amount_vnd: int = Field(..., gt=0, le=100_000_000_000)` — số nguyên dương VND (`BR-03`)
- `actual_paid_at: datetime` — parse thành UTC naive từ `Asia/Ho_Chi_Minh` nếu chưa có timezone, kiểm tra không vượt hiện tại +15 phút
- `payment_method: Literal["CASH", "BANK_TRANSFER"]`
- `reference_code: Optional[str] = Field(default=None, max_length=120)` — **bắt buộc** (min_len=2) khi `payment_method == "BANK_TRANSFER"`, khử XSS (`NFR-12`)
- `notes: Optional[str] = Field(default=None, max_length=1000)` — khử XSS (`NFR-12`)
- `idempotency_key: Optional[str] = Field(default=None, max_length=80)` — chống lặp (`NFR-05`)

### 2.2 `PaymentTransactionItem` (`src/schemas/payment_transaction.py`)
- `id: int`
- `transaction_code: str`
- `order_code: str`
- `transaction_type: str`
- `status: str`
- `amount_vnd: int`
- `actual_paid_at_display: str`
- `payment_method: str`
- `reference_code: Optional[str] = None`
- `notes: Optional[str] = None`
- `has_evidence: bool`
- `evidence_original_name: Optional[str] = None`
- `evidence_size_bytes: Optional[int] = None`
- `recorded_by_username: str`
- `recorded_at_display: str`
- `internal_record_notice: str` (`"Bản ghi thu tiền nội bộ do Tài chính nhập; không phải xác nhận tiền từ ngân hàng hay hóa đơn kế toán."`)
- `idempotent_replay: bool = False`

### 2.3 Mở rộng `ReceivableDetail` (`src/schemas/payment_receivable.py`)
- `payment_transactions: List[PaymentTransactionItem] = Field(default_factory=list)`
- `can_record_payment: bool = False` (`True` CHỈ khi `actor_role == 'FIN' and is_receivable_active and remaining_amount_vnd > 0`)

---

## 3. Quan hệ & Vòng đời dữ liệu

```text
ServiceOrder (CONFIRMED / IN_PROGRESS / COMPLETED)
   ├── remaining_amount_vnd > 0
   │      └── FIN records PaymentTransaction (POSTED, COLLECTION)
   │             └── CAS update ServiceOrder.collected_amount_vnd (+amount_vnd, version+1)
   │             └── Recalculate payment_status: PARTIALLY_PAID (remaining > 0) / PAID (remaining == 0)
   │             └── ServiceOrder.status & operational_status UNCHANGED (BR-06)
   └── CANCELLED or remaining_amount_vnd == 0
          └── Payment recording BLOCKED (HTTP 400)
```
