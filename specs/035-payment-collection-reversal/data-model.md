# Data Model: PAY-03 — Đảo khoản thu nhập sai (Payment Collection Reversal)

**Feature Branch**: `035-payment-collection-reversal`  
**Created**: 2026-11-29

---

## 1. Cập nhật thực thể cơ sở dữ liệu

### 1.1 Mở rộng `PaymentTransaction` (`src/models/payment_transaction.py`)

Bổ sung các trường liên kết đảo khoản thu trên bảng `payment_transactions` (giữ nguyên toàn bộ trường hiện có của PAY-02):

| Trường | Kiểu dữ liệu | Ràng buộc | Ghi chú |
|---|---|---|---|
| `reversed_transaction_id` | `Integer` | `FK -> payment_transactions.id (ON DELETE RESTRICT), NULLABLE, UNIQUE, INDEX` | CHỈ có giá trị ở bản ghi `REVERSAL`, trỏ tới `id` bản ghi thu gốc (`COLLECTION`). Đảm bảo ở tầng DB mỗi bản gốc tối đa 1 bản đảo hiệu lực (`NEG-18`) |
| `reversed_transaction_code` | `String(30)` | `NULLABLE` | Mã giao dịch thu gốc (`PAY-...`) lưu trên bản ghi `REVERSAL` để hiển thị & đối chiếu nhanh |
| `reversed_by_transaction_code` | `String(30)` | `NULLABLE` | Mã bản ghi đảo (`REV-...`) ghi nhận trên bản ghi thu gốc khi chuyển sang `REVERSED` |
| `reversal_reason` | `String(500)` | `NULLABLE` | Lý do đính chính/đảo khoản thu (`NFR-12` sanitized, 3..500 ký tự) |

**Indexes & CheckConstraints bổ sung**:
- `CheckConstraint`: `(transaction_type != 'REVERSAL') OR (reversed_transaction_id IS NOT NULL AND reversal_reason IS NOT NULL AND length(trim(reversal_reason)) >= 3)` (`ck_pay_tx_reversal_req`)
- `Index`: `ix_pay_tx_rev_idem` trên `(reversed_transaction_id, idempotency_key)`

---

### 1.2 Cập nhật `ServiceOrderAuditAction` (`src/models/service_order.py`)

- Thêm `PAYMENT_REVERSED = "PAYMENT_REVERSED"` vào `ServiceOrderAuditAction` và `CheckConstraint ck_service_order_audit_action_valid`.
- Mở rộng hàm auto-migration SQLite trong `src/main.py` để:
  1. Thêm 4 cột mới + `UNIQUE INDEX` `uq_payment_transactions_reversed_tx_id` nếu bảng `payment_transactions` đã tồn tại từ trước.
  2. Mở rộng `ck_service_order_audit_action_valid` thêm `'PAYMENT_REVERSED'`.

---

## 2. Pydantic Schemas (`src/schemas/payment_transaction.py`)

### 2.1 `ReversePaymentRequest`
- `model_config = ConfigDict(extra="forbid")` (chặn mọi nỗ lực truyền thêm `amount_vnd` hoặc đảo một phần).
- `reason: str = Field(..., min_length=3, max_length=500)` — bắt buộc, khử XSS/HTML via `_clean_safe_text`.
- `idempotency_key: Optional[str] = Field(default=None, max_length=80)` — chống lặp thao tác đảo (`NFR-05`).

### 2.2 Mở rộng `PaymentTransactionItem`
Giữ nguyên các trường PAY-02 và bổ sung:
- `reversed_transaction_code: Optional[str] = None` (có giá trị ở bản ghi `REVERSAL`)
- `reversed_by_transaction_code: Optional[str] = None` (có giá trị ở bản ghi `COLLECTION` khi `status == 'REVERSED'`)
- `reversal_reason: Optional[str] = None`
- `is_reversal: bool = False`
- `can_reverse: bool = False` (`True` CHỈ khi `actor_role == 'FIN' and transaction_type == 'COLLECTION' and status == 'POSTED'`)
- `reversal_notice: Optional[str] = None` (khi `is_reversal == True`: `"Đính chính sổ sách nội bộ; không phát sinh lệnh hoàn tiền tại ngân hàng."`)

---

## 3. Chuyển đổi trạng thái & số dư

```text
PaymentTransaction COLLECTION (POSTED) [ServiceOrder.collected_amount_vnd = C]
   ├── FIN confirms full reversal (reason, optional idempotency_key)
   │      ├── Original COLLECTION row -> status = REVERSED, reversed_by_transaction_code = REV-...
   │      ├── New REVERSAL row (REV-...) -> status = POSTED, amount_vnd = orig.amount_vnd,
   │      │      reversed_transaction_id = orig.id, reversal_reason = reason
   │      ├── CAS ServiceOrder.collected_amount_vnd -> C - orig.amount_vnd, version + 1
   │      └── Payment status recalculated: UNPAID (0) / PARTIALLY_PAID (> 0)
   │      └── Operational status (CONFIRMED / IN_PROGRESS / COMPLETED) UNCHANGED (BR-06)
   └── Any 2nd reversal attempt / partial attempt / reversing a REVERSAL row -> BLOCKED (400 / 409)
```
