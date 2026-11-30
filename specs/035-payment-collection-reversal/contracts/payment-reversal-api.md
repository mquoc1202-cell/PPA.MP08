# API & SSR Contracts: PAY-03 — Đảo khoản thu nhập sai

**Feature Branch**: `035-payment-collection-reversal`  
**API Prefix**: `/api/v1/finance`  
**Auth**: Session cookie (HTTP-Only), kiểm tra quyền server-side trước khi đọc DB (`NFR-01`)

---

## 1. JSON API Endpoint (`src/api/v1/finance_payments.py`)

### 1.1 `POST /api/v1/finance/payments/{transaction_code}/reverse`

**Mô tả**: `FIN` đảo toàn bộ một giao dịch thu gốc (`COLLECTION`) đang ở trạng thái `POSTED` chưa bị đảo, giữ nguyên bản gốc và đánh dấu `REVERSED`, sinh bản ghi đảo `REV-...` toàn phần liên kết hai chiều, trừ ròng `ServiceOrder.collected_amount_vnd` và ghi audit `PAYMENT_REVERSED`.

**Phân quyền**: CHỈ `FIN` (`SAL`, `MGR`, `DSP`, `WHS`, `ADM` → `403 Forbidden` trước khi truy vấn DB; ẩn danh → `401 Unauthorized`).

**Request JSON Body (`ReversePaymentRequest`)**:

| Field | Kiểu | Bắt buộc | Validation |
|---|---|---|---|
| `reason` | string | ✓ | 3..500 ký tự sau trim, khử XSS (`NFR-12`) |
| `idempotency_key` | string | ✗ | Tối đa 80 ký tự (`NFR-05`) |
| *(extra fields)* | — | Cấm | Từ chối `amount_vnd` / mọi trường ngoài schema (`400`) |

**Status Codes**:
- `201 Created`: Đảo thành công, trả về `ApiResponse[PaymentTransactionItem]` của bản ghi đảo `REV-...` (`meta.idempotent_replay = false`).
- `200 OK`: Idempotent replay với cùng `idempotency_key` trên cùng giao dịch gốc (`meta.idempotent_replay = true`).
- `400 Bad Request`: Giao dịch gốc đã bị đảo trước đó (nêu rõ mã `REV-...`), bản ghi được chọn là `REVERSAL`, lý do vi phạm độ dài / `NFR-12`, hoặc cố truyền thêm số tiền đảo một phần.
- `409 Conflict`: Xung đột đồng thời khi hai phiên `FIN` cùng đảo đồng thời (`NFR-05` / `NEG-18`).
- `403 Forbidden`: Không phải `FIN` (không rò rỉ dữ liệu giao dịch hay đơn).
- `404 Not Found`: Không tìm thấy mã giao dịch (chỉ trả về cho `FIN`).

---

## 2. SSR Web Route (`src/web/finance_payments.py`)

| Route | Method | Phân quyền | Hành vi |
|---|---|---|---|
| `/finance/payments/{transaction_code}/reverse` | `POST` | `FIN` only | Submit form đảo khoản thu (kèm `order_code`, `reason`, `idempotency_key`); thành công → `303` redirect `/finance/receivables/{order_code}?payment_reversed=1&tx={rev_code}` (hoặc `&replay=1`); lỗi 400/409 → re-render `detail.html` giữ nguyên `reversal_form_data` (`transaction_code`, `reason`, `idempotency_key`) |

---

## 3. Mở rộng hiển thị hiện có (`PAY-01` / `PAY-02` / `BR-14`)

- `GET /api/v1/finance/orders/{order_code}/payments`, `GET /api/v1/finance/payments/{transaction_code}`, và `GET /api/v1/finance/receivables/{order_code}` trả về cả bản ghi `COLLECTION` (`POSTED` / `REVERSED`) và `REVERSAL` (`POSTED`) với `reversed_transaction_code`, `reversed_by_transaction_code`, `reversal_reason`, `is_reversal`, `can_reverse`, `reversal_notice`.
- Không mở endpoint `PUT`, `PATCH`, `DELETE` trên `/api/v1/finance/payments/{transaction_code}` (`BR-14`).
