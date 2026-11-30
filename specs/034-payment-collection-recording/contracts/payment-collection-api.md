# API & SSR Contracts: PAY-02 — Ghi nhận thu tiền

**Feature Branch**: `034-payment-collection-recording`  
**API Prefix**: `/api/v1/finance`  
**Auth**: Session cookie (HTTP-Only), kiểm tra quyền server-side (`NFR-01`)

---

## 1. JSON API Endpoints (`src/api/v1/finance_payments.py`)

### 1.1 `GET /api/v1/finance/orders/{order_code}/payments`

**Mô tả**: Lấy danh sách giao dịch thu tiền (`POSTED`) của một đơn dịch vụ.  
**Phân quyền**: `FIN`, `SAL`, `MGR` (`DSP`, `WHS`, `ADM` → `403`; ẩn danh → `401`).  
**Response 200**: `ApiResponse[List[PaymentTransactionItem]]`

---

### 1.2 `POST /api/v1/finance/orders/{order_code}/payments`

**Mô tả**: `FIN` ghi nhận một lần thu tiền (`CASH` hoặc `BANK_TRANSFER`) cho đơn còn số phải thu. Hỗ trợ `multipart/form-data` để đính kèm `evidence_file` tùy chọn (`NFR-07`).

**Phân quyền**: CHỈ `FIN` (`SAL`, `MGR`, `DSP`, `WHS`, `ADM` → `403` trước khi chạm dữ liệu đơn để không rò rỉ thông tin).

**Form Fields**:

| Field | Kiểu | Bắt buộc | Validation |
|---|---|---|---|
| `amount_vnd` | int | ✓ | Số nguyên dương VND (> 0, ≤ `remaining_amount_vnd`) |
| `actual_paid_at` | string (ISO) | ✓ | Thời điểm thực tế (không vượt hiện tại +15 phút) |
| `payment_method` | string | ✓ | `CASH` hoặc `BANK_TRANSFER` |
| `reference_code` | string | Bắt buộc nếu `BANK_TRANSFER` | 2..120 ký tự, không trùng tham chiếu trên cùng đơn |
| `notes` | string | ✗ | Tối đa 1.000 ký tự (`NFR-12`) |
| `idempotency_key` | string | ✗ | Tối đa 80 ký tự (`NFR-05`) |
| `evidence_file` | UploadFile | ✗ | `PDF`/`JPG`/`PNG` ≤ `5 MB` (`NFR-07`) |

**Status Codes**:
- `201 Created`: Tạo thành công `POSTED` transaction (`meta.idempotent_replay = false`).
- `200 OK`: Idempotent replay với cùng `idempotency_key` trên cùng đơn (`meta.idempotent_replay = true`).
- `400 Bad Request`: Đơn `CANCELLED` / đã `PAID`, vượt số còn phải thu (`NEG-17`), thiếu tham chiếu chuyển khoản, trùng tham chiếu chuyển khoản trên cùng đơn (nêu rõ mã giao dịch cũ), tệp bằng chứng không hợp lệ hoặc vi phạm `NFR-12`.
- `409 Conflict`: Xung đột đồng thời khi hai người ghi cùng lúc (`NFR-05`).
- `403 Forbidden`: Không phải `FIN` (thông báo chung không lộ dữ liệu đơn).
- `404 Not Found`: Không tìm thấy đơn (chỉ trả về cho `FIN`).

---

### 1.3 `GET /api/v1/finance/payments/{transaction_code}`

**Mô tả**: Xem chi tiết một giao dịch thu tiền bất biến.  
**Phân quyền**: `FIN`, `SAL`, `MGR` (`DSP`, `WHS`, `ADM` → `403`).

---

### 1.4 `GET /api/v1/finance/payments/{transaction_code}/evidence`

**Mô tả**: Tải tệp bằng chứng đính kèm giao dịch thu tiền với `X-Content-Type-Options: nosniff`.  
**Phân quyền**: `FIN`, `SAL`, `MGR` (`DSP`, `WHS`, `ADM` → `403`).

---

## 2. SSR Web Routes (`src/web/finance_payments.py`)

| Route | Method | Phân quyền | Hành vi |
|---|---|---|---|
| `/finance/receivables/{order_code}/payments` | `POST` | `FIN` only | Submit form ghi thu tiền; thành công → `303` redirect `/finance/receivables/{order_code}?payment_recorded=1` (hoặc `&replay=1`); lỗi 400/409 → re-render `detail.html` giữ nguyên giá trị nhập |
| `/finance/payments/{transaction_code}/evidence` | `GET` | `FIN`, `SAL`, `MGR` | Tải tệp bằng chứng đính kèm an toàn (`nosniff`) |

---

## 3. Quy tắc Bất biến (`BR-14`)

- Không mở endpoint `PUT`, `PATCH` hoặc `DELETE` trên `/api/v1/finance/payments/{transaction_code}`.
- Mọi bản ghi `POSTED` không cho phép chỉnh sửa hoặc xóa từ giao diện hay tầng nghiệp vụ.
