# Phase 1 Contracts: WHS-03 — Warehouse Outbound Release API & SSR

**Feature**: `029-warehouse-outbound-release` | **Date**: 2026-11-29  
**Base Paths**: JSON API `/api/v1/warehouse` | SSR Web `/warehouse-lots`

---

## 1. JSON REST API Contracts (`src/api/v1/warehouse_outbound.py` mounted under `/api/v1/warehouse`)

Mọi phản hồi sử dụng chuẩn `ApiResponse[T]` (`{"success": bool, "data": ..., "error": ..., "meta": ...}`).

### 1.1 List Outbound Receipts of a Lot
- **Method & Path**: `GET /api/v1/warehouse/lots/{lot_code}/outbound-receipts`
- **Auth**: `WHS`, `SAL`, `MGR`, `DSP` (200 OK). `FIN`/`ADM` -> 403; Unauthenticated -> 401.
- **Query Params**: `status: Optional[str]` (`DRAFT|POSTED|CANCELLED`).
- **Response 200**: `ApiResponse[List[OutboundReceiptSummaryItem]]` with `meta: {"total": int}`.

### 1.2 List Eligible Linked Transport Orders (`WHS-03` / `WHS-04` coordination helper)
- **Method & Path**: `GET /api/v1/warehouse/lots/{lot_code}/outbound-transport-candidates`
- **Auth**: `WHS`, `SAL`, `MGR`, `DSP`.
- **Response 200**: `ApiResponse[List[OutboundTransportSummary]]` (strict coordination fields only: `FREIGHT` orders belonging to `lot.customer_id`, non-`CANCELLED`, warehouse pickup address).

### 1.3 Create Draft Outbound Receipt (`WHS-03 US1`)
- **Method & Path**: `POST /api/v1/warehouse/lots/{lot_code}/outbound-receipts`
- **Auth**: `WHS` only (403 for `SAL`/`MGR`/`DSP`/`FIN`/`ADM`; 401 unauthenticated).
- **Body**: `OutboundReceiptDraftRequest`.
- **Behavior**: Creates `DRAFT` receipt **without** deducting or reserving `current_stock_quantity`. Returns `non_reserving_notice` + current live stock per line.
- **Response 201**: `ApiResponse[OutboundReceiptDetail]`.
- **Validation & Error Codes**:
  - `404`: Lot hoặc đơn vận tải liên kết không tồn tại.
  - `400`: Lô/đơn kho `COMPLETED`/`CANCELLED`, thiếu dòng hàng, số lượng `<= 0` hoặc không nguyên, `warehouse_lot_line_id` thuộc lô khác (`BR-10`), trùng dòng hàng, `issued_at` > `+15p`, đơn vận tải không phải `FREIGHT` / khác khách hàng / `CANCELLED` / không lấy tại kho.

### 1.4 Get Outbound Receipt Detail
- **Method & Path**: `GET /api/v1/warehouse/outbound-receipts/{receipt_code}`
- **Auth**: `WHS`, `SAL`, `MGR`, `DSP`.
- **Response 200**: `ApiResponse[OutboundReceiptDetail]` (always refreshes live `live_stock_quantity` per line + `non_reserving_notice` when `DRAFT`).

### 1.5 Update Draft Outbound Receipt (`WHS-03 US2`)
- **Method & Path**: `PUT /api/v1/warehouse/outbound-receipts/{receipt_code}`
- **Auth**: `WHS` only.
- **Body**: `OutboundReceiptDraftRequest` (with `version: int`).
- **Response 200**: `ApiResponse[OutboundReceiptDetail]`.
- **Errors**: `400` nếu phiếu đang `POSTED` (hướng dẫn sang `WHS-05`) hoặc `CANCELLED`, hoặc vi phạm ràng buộc dòng/vận tải; `409` nếu xung đột `version`.

### 1.6 Confirm Outbound Receipt (`DRAFT -> POSTED`) (`WHS-03 US1/US2`, `NFR-05`)
- **Method & Path**: `POST /api/v1/warehouse/outbound-receipts/{receipt_code}/confirm`
- **Auth**: `WHS` only.
- **Body**: `OutboundReceiptConfirmRequest` (`version: int`, `idempotency_key: Optional[str]`).
- **Response 200**:
  - Lần đầu từ `DRAFT` khi toàn bộ dòng đủ tồn: chuyển `POSTED`, trừ `current_stock_quantity`, cộng `total_issued_quantity`, đặt `has_transactions=True`. Kể cả khi tồn về `0`, giữ lô `IN_STORAGE` và đơn kho `IN_PROGRESS`. Meta `{"idempotent_replay": false}`.
  - Xác nhận lặp lại trên phiếu đã `POSTED`: trả **200 OK** với meta `{"idempotent_replay": true}`, không trừ tồn lần hai.
- **Errors**:
  - `409 Conflict`: Thiếu tồn trên bất kỳ dòng nào tại thời điểm ghi nhận (hoặc cạnh tranh đồng thời). Transaction rollback toàn phần, phiếu giữ nguyên `DRAFT`, thông báo lỗi liệt kê chi tiết tồn kho hiện tại mới nhất từng dòng thiếu; hoặc xung đột `version`.
  - `400 Bad Request`: Phiếu đang `CANCELLED`, lô/đơn đã `COMPLETED`/`CANCELLED`, hoặc dòng hàng/liên kết không còn hợp lệ.

### 1.7 Cancel Draft Outbound Receipt (`DRAFT -> CANCELLED`)
- **Method & Path**: `POST /api/v1/warehouse/outbound-receipts/{receipt_code}/cancel`
- **Auth**: `WHS` only.
- **Body**: `OutboundReceiptCancelRequest` (`version: int`, `cancel_reason: Optional[str]`).
- **Response 200**: `ApiResponse[OutboundReceiptDetail]`, `CANCELLED`, tồn kho không đổi.
- **Errors**: `400` nếu phiếu `POSTED` (hướng dẫn `WHS-05`) hoặc đã `CANCELLED`; `409` nếu `version` xung đột.

---

## 2. SSR Web Routes (`src/web/warehouse_outbound.py`, prefixed `/warehouse-lots`)

*(Tuyệt đối không dùng prefix `/warehouse` công khai của `PUB-01`)*

| Method & Path | Role | Action / Output |
|---|---|---|
| `GET /warehouse-lots/{lot_code}/outbound-receipts/new` | `WHS` | Form lập phiếu xuất nháp `DRAFT` theo `TPL-WHS-001` (`outbound_form.html`, hiển thị tồn hiện tại + cảnh báo không giữ tồn, dropdown đơn vận tải hợp lệ) |
| `POST /warehouse-lots/{lot_code}/outbound-receipts` | `WHS` | Submit tạo `DRAFT`. Thành công -> `303` `/warehouse-lots/{lot_code}/outbound-receipts/{receipt_code}?created=1`. Lỗi -> `400` giữ nguyên dữ liệu form! |
| `GET /warehouse-lots/{lot_code}/outbound-receipts/{receipt_code}` | `WHS`, `SAL`, `MGR`, `DSP` | Chi tiết phiếu xuất (`outbound_detail.html`) luôn hiển thị tồn hiện tại mới nhất trên từng dòng; nút thao tác chỉ hiện với `WHS` khi `DRAFT` |
| `GET /warehouse-lots/{lot_code}/outbound-receipts/{receipt_code}/edit` | `WHS` | Form sửa `DRAFT` (`outbound_form.html`); chặn nếu `POSTED` (hướng dẫn `WHS-05`) hoặc `CANCELLED` |
| `POST /warehouse-lots/{lot_code}/outbound-receipts/{receipt_code}/update` | `WHS` | Cập nhật `DRAFT`. Thành công -> `303`; lỗi `400/409` giữ nguyên giá trị nhập |
| `POST /warehouse-lots/{lot_code}/outbound-receipts/{receipt_code}/confirm` | `WHS` | Xác nhận `DRAFT -> POSTED`. Đủ tồn -> `303 ?posted=1` (hoặc `?already_posted=1`). Thiếu tồn / cạnh tranh -> `409` render `outbound_detail.html` giữ phiếu `DRAFT` kèm bảng tồn mới nhất & thông báo lỗi rõ ràng |
| `POST /warehouse-lots/{lot_code}/outbound-receipts/{receipt_code}/cancel` | `WHS` | Hủy `DRAFT -> CANCELLED` (`303 ?cancelled=1`; lỗi `400/409` trên `POSTED` render banner hướng dẫn `WHS-05`) |

---

## 3. RBAC Matrix (`NFR-01`) & Public Lookup Isolation (`BR-18`)

| Actor | Xem phiếu xuất của lô & liên kết vận tải giao nhận | Tạo `DRAFT` / Sửa `DRAFT` / Hủy `DRAFT` / Xác nhận `POSTED` |
|---|---|---|
| `WHS` | Cho phép (`200`) | Cho phép (`200 / 201 / 303`) |
| `DSP`, `SAL`, `MGR` | Cho phép chỉ đọc (`200`) | Từ chối (`403` + `error/403.html` trên SSR; ẩn nút thao tác) |
| `FIN`, `ADM` | Từ chối (`403`) | Từ chối (`403`) |
| Chưa đăng nhập | API `401` / SSR Redirect `/login` (`303`) | API `401` / SSR Redirect `/login` (`303`) |

- **`PUB-04` (`POST /api/v1/public/lookup`, `POST /lookup`)**: Không bao giờ tiết lộ mã `GIN-`, `recipient_name`, `destination_unit`, `linked_transport_order_code`, số lượng xuất hay tồn kho chi tiết (`BR-18`).
