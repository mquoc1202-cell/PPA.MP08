# API & SSR Contracts: PAY-01 — Xác định khoản phải thu

**Feature Branch**: `033-payment-receivable-determination`  
**API Prefix**: `/api/v1/finance`  
**Auth**: Session cookie (HTTP-Only), kiểm tra vai trò phía máy chủ (`NFR-01`)

---

## 1. JSON API Endpoints

### 1.1 `GET /api/v1/finance/receivables`

**Mô tả**: Danh sách xác định khoản phải thu theo đơn cùng tổng hợp số liệu trên tập lọc. Mặc định (`include_cancelled=false`) loại trừ các đơn `CANCELLED` khỏi danh sách cần thu (`BR-13`).

**Phân quyền**: `FIN`, `SAL`, `MGR` (`DSP`, `WHS`, `ADM` → `403`; ẩn danh → `401`).

**Query Parameters**:

| Tham số | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `service_type` | string | null | Lọc `FREIGHT` / `RENTAL` / `WAREHOUSE` |
| `payment_status` | string | null | Lọc `UNPAID` / `PARTIALLY_PAID` / `PAID` / `NOT_APPLICABLE` |
| `order_status` | string | null | Lọc `CONFIRMED` / `IN_PROGRESS` / `COMPLETED` / `CANCELLED` |
| `include_cancelled` | bool | `false` | `true` để xem cả lịch sử đơn hủy |
| `search` | string | null | Tìm theo mã đơn, mã báo giá, tên/mã khách hàng |
| `page` | int ≥ 1 | `1` | Trang |
| `page_size` | int 1..100 | `15` | Kích thước trang |

**Response 200**:

```json
{
  "success": true,
  "data": [
    {
      "order_code": "ORD-20261129-001",
      "service_type": "FREIGHT",
      "order_status": "CONFIRMED",
      "operational_status": "UNASSIGNED",
      "snapshot_customer_code": "CUS-001",
      "snapshot_customer_name": "Công ty ABC",
      "locked_quote_code": "QUO-20261129-001",
      "locked_amount_vnd": 2000000,
      "approved_surcharges_vnd": 200000,
      "pending_surcharges_count": 1,
      "total_receivable_vnd": 2200000,
      "collected_amount_vnd": 0,
      "remaining_amount_vnd": 2200000,
      "payment_status": "UNPAID",
      "payment_due_date_display": "15/12/2026",
      "is_payment_overdue": false,
      "is_receivable_active": true,
      "exception_obligations_count": 0,
      "exception_total_vnd": 0
    }
  ],
  "error": null,
  "meta": {
    "total": 1,
    "page": 1,
    "page_size": 15,
    "total_pages": 1,
    "summary_totals": {
      "active_order_count": 1,
      "total_receivable_vnd": 2200000,
      "total_collected_vnd": 0,
      "total_remaining_vnd": 2200000,
      "unpaid_count": 1,
      "partially_paid_count": 0,
      "paid_count": 0
    }
  }
}
```

---

### 1.2 `GET /api/v1/finance/receivables/{order_code}`

**Mô tả**: Chi tiết cấu phần xác định khoản phải thu của một đơn (giá báo giá chốt, dòng phí gốc, phụ phí `APPROVED`, phụ phí `PENDING`/`REJECTED` bị loại trừ, báo giá nháp/khác trên cùng yêu cầu bị loại trừ, hạn thanh toán, trạng thái thanh toán và hồ sơ ngoại lệ nếu đơn đã hủy).

**Phân quyền**: `FIN`, `SAL`, `MGR` (`DSP`, `WHS`, `ADM` → `403`).

**Response 200**: `ApiResponse[ReceivableDetail]`  
**Response 404**: Không tìm thấy đơn dịch vụ.

---

### 1.3 `GET /api/v1/finance/receivables/{order_code}/coordination`

**Mô tả**: Thông tin phối hợp tối giản cho bộ phận vận hành/kho (`FR-009`), chỉ trả về `ReceivableCoordinationItem` (trạng thái thanh toán, hạn thanh toán, cờ quá hạn, cờ có phụ phí chờ duyệt) mà không làm rò rỉ chi tiết số tiền báo giá/công nợ nhạy cảm.

**Phân quyền**:
- `DSP`: CHỈ đơn có `service_type in {'FREIGHT', 'RENTAL'}` (nếu `WAREHOUSE` → `403`).
- `WHS`: CHỈ đơn có `service_type == 'WAREHOUSE'` (nếu `FREIGHT`/`RENTAL` → `403`).
- `FIN`, `SAL`, `MGR`: được phép xem tất cả.
- `ADM`: `403`.

**Response 200**: `ApiResponse[ReceivableCoordinationItem]`

---

### 1.4 `POST /api/v1/finance/receivables/{order_code}/exceptions`

**Mô tả**: Bộ phận Tài chính (`FIN`) lập và phê duyệt hồ sơ nghĩa vụ tài chính ngoại lệ gắn với đơn đã `CANCELLED` (`FR-008`).

**Phân quyền**: CHỈ `FIN` (`SAL`, `MGR`, `DSP`, `WHS`, `ADM` → `403`).

**Request Body**:

```json
{
  "amount_vnd": 500000,
  "reason": "Phí bồi thường điều xe hủy sát giờ theo biên bản thỏa thuận.",
  "reference_note": "BB-NGOAILE-2026-01",
  "idempotency_key": "fin-exc-001"
}
```

**Status Codes**:
- `201 Created`: Tạo và phê duyệt thành công hồ sơ ngoại lệ (`meta.idempotent_replay = false`).
- `200 OK`: Idempotent replay với cùng `idempotency_key` trên cùng đơn (`meta.idempotent_replay = true`).
- `400 Bad Request`: Đơn chưa ở trạng thái `CANCELLED`, hoặc dữ liệu vi phạm quy tắc nghiệp vụ.
- `422 Unprocessable Entity`: Số tiền ≤ 0, lý do rỗng hoặc chứa ký tự kịch bản nguy hiểm (`NFR-12`).
- `403 Forbidden`: Không phải `FIN`.
- `404 Not Found`: Không tìm thấy đơn.

---

## 2. SSR Web Routes (`src/web/finance_receivables.py`)

| Route | Method | Phân quyền | Template | Ghi chú |
|---|---|---|---|---|
| `/finance/receivables` | `GET` | `FIN`, `SAL`, `MGR` | `finance/receivables/list.html` | Danh sách công nợ xác định + summary KPI cards + bộ lọc (`include_cancelled` mặc định tắt) |
| `/finance/receivables/{order_code}` | `GET` | `FIN`, `SAL`, `MGR` | `finance/receivables/detail.html` | Chi tiết cấu phần phải thu (`BR-13`), phụ phí/báo giá loại trừ, form tạo ngoại lệ (`FIN` + `CANCELLED`) |
| `/finance/receivables/{order_code}/exceptions` | `POST` | `FIN` only | `finance/receivables/detail.html` | Submit tạo & duyệt ngoại lệ (`303` redirect khi thành công, `400` giữ form khi lỗi) |
| `/finance/coordination/{order_code}` | `GET` | `DSP`, `WHS`, `FIN`, `SAL`, `MGR` | `finance/receivables/coordination.html` | Góc nhìn phối hợp tối giản theo loại dịch vụ được cấp quyền (`FR-009`) |
