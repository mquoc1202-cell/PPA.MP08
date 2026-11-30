# Phase 1 Contracts: WHS-02 — Warehouse Inbound Receipt API & SSR

**Feature**: `028-warehouse-inbound-receipt` | **Date**: 2026-11-29  
**Base Paths**: JSON API `/api/v1/warehouse` | SSR Web `/warehouse-lots`

---

## 1. JSON REST API Contracts (`src/api/v1/warehouse_inbound.py` mounted under `/api/v1/warehouse`)

Mọi phản hồi sử dụng chuẩn `ApiResponse[T]` (`{"success": bool, "data": ..., "error": ..., "meta": ...}`).

### 1.1 List Inbound Receipts of a Lot
- **Method & Path**: `GET /api/v1/warehouse/lots/{lot_code}/inbound-receipts`
- **Auth**: `WHS`, `SAL`, `MGR`, `DSP` (200 OK). `FIN`/`ADM` -> 403; Unauthenticated -> 401.
- **Query Params**: `status: Optional[str]` (`DRAFT|POSTED|CANCELLED`).
- **Response 200**: `ApiResponse[List[InboundReceiptSummaryItem]]` with `meta: {"total": int}`.

### 1.2 Create Draft Inbound Receipt (`WHS-02 US1`)
- **Method & Path**: `POST /api/v1/warehouse/lots/{lot_code}/inbound-receipts`
- **Auth**: `WHS` only (403 for `SAL`/`MGR`/`DSP`/`FIN`/`ADM`; 401 for unauthenticated).
- **Content-Type**: `multipart/form-data` (fields `received_at`, `handover_person`, `cargo_condition`, `has_discrepancy`, `discrepancy_reason`, `notes`, `lines_json` + optional `evidence_file`) OR helper JSON endpoint/parser. *(Khuyến nghị dùng `multipart/form-data` hoặc hỗ trợ đồng thời JSON cho `/inbound-receipts` + endpoint upload bằng chứng riêng; cụ thể: thiết kế JSON payload `POST /lots/{lot_code}/inbound-receipts` nhận `InboundReceiptDraftRequest` cho API thuần và `POST /inbound-receipts/{receipt_code}/evidence` nhận `UploadFile`, ĐỒNG THỜI SSR form hỗ trợ `multipart/form-data` trọn gói trong 1 lần bấm Lưu/Xác nhận).*
  - Wait — để thân thiện nhất cho cả OpenAPI `/docs`, contract tests và file upload `NFR-07`:
    - `POST /api/v1/warehouse/lots/{lot_code}/inbound-receipts` -> `application/json` (`InboundReceiptDraftRequest`), returns **201 Created** (`ApiResponse[InboundReceiptDetail]`).
    - `POST /api/v1/warehouse/inbound-receipts/{receipt_code}/evidence` -> `multipart/form-data` (`file: UploadFile`), validates `PDF`/`JPG`/`PNG <= 5 MB` + magic bytes (`NFR-07`), attaches to `DRAFT` receipt, returns **200 OK**.
- **Validation & Error Codes**:
  - `404`: Lot không tồn tại.
  - `400`: Đơn không phải `WAREHOUSE`, đơn/lô đang `COMPLETED`/`CANCELLED`/`DRAFT`/`QUOTED`, thiếu dòng hàng, số lượng `<= 0` hoặc không nguyên, dòng hàng không thuộc lô, trùng dòng hàng trong cùng phiếu, `received_at` trống hoặc vượt quá `+15p` tương lai, tổng thực nhận vượt dự kiến hoặc `has_discrepancy=True` mà thiếu `discrepancy_reason`.
  - **Atomicity**: Mọi lỗi trả 400 không ghi bất kỳ dòng nào và không đổi tồn kho.

### 1.3 Get Inbound Receipt Detail
- **Method & Path**: `GET /api/v1/warehouse/inbound-receipts/{receipt_code}`
- **Auth**: `WHS`, `SAL`, `MGR`, `DSP`.
- **Response 200**: `ApiResponse[InboundReceiptDetail]`.

### 1.4 Update Draft Inbound Receipt (`WHS-02 US2`)
- **Method & Path**: `PUT /api/v1/warehouse/inbound-receipts/{receipt_code}`
- **Auth**: `WHS` only.
- **Body**: `InboundReceiptDraftRequest` (with `version: int`).
- **Response 200**: `ApiResponse[InboundReceiptDetail]`.
- **Errors**: `400` nếu phiếu đang `POSTED` hoặc `CANCELLED` (nhắc chuyển hướng điều chỉnh theo `WHS-05` nếu `POSTED`); `409` nếu `version` xung đột.

### 1.5 Upload / Replace Draft Discrepancy Evidence (`NFR-07`)
- **Method & Path**: `POST /api/v1/warehouse/inbound-receipts/{receipt_code}/evidence`
- **Auth**: `WHS` only.
- **Body**: `multipart/form-data` (`file: UploadFile`, `version: int`).
- **Errors**: `400` nếu định dạng khác `.pdf/.jpg/.jpeg/.png`, sai magic bytes, rỗng `0 byte`, > `5 MB`, hoặc phiếu không còn `DRAFT`.

### 1.6 Download Protected Evidence File (`NFR-01`, `NFR-07`)
- **Method & Path**: `GET /api/v1/warehouse/inbound-receipts/{receipt_code}/evidence`
- **Auth**: `WHS`, `SAL`, `MGR`, `DSP` (403 for `FIN`/`ADM`; 401 unauthenticated).
- **Response 200**: File stream (`Content-Disposition: inline; filename="..."`) với MIME đúng thực tế.

### 1.7 Confirm Inbound Receipt (`DRAFT -> POSTED`) (`WHS-02 US1`, `NFR-05`)
- **Method & Path**: `POST /api/v1/warehouse/inbound-receipts/{receipt_code}/confirm`
- **Auth**: `WHS` only.
- **Body**: `InboundReceiptConfirmRequest` (`version: int`, `idempotency_key: Optional[str]`).
- **Response 200**:
  - Lần đầu từ `DRAFT`: chuyển `POSTED`, cộng `current_stock_quantity` & `total_received_quantity` đúng 1 lần, đặt `has_transactions=True`; nếu lần đầu của lô -> `WarehouseLot: WAITING_RECEIPT -> IN_STORAGE` (`first_inbound_at`), `ServiceOrder: CONFIRMED -> IN_PROGRESS`. Meta `{"idempotent_replay": false}`.
  - Gửi lại trên phiếu đã `POSTED` (hoặc double-submit): trả **200 OK** với chi tiết phiếu `POSTED`, **không tăng tồn kho lần thứ hai**, meta `{"idempotent_replay": true}`.
- **Errors**:
  - `400`: Phiếu đang `CANCELLED`, đơn/lô đã `COMPLETED`/`CANCELLED`, hoặc vi phạm quy tắc chênh lệch (`BR-12`).
  - `409`: Xung đột phiên bản nếu có người khác vừa sửa nội dung `DRAFT` trước đó.

### 1.8 Cancel Draft Inbound Receipt (`DRAFT -> CANCELLED`)
- **Method & Path**: `POST /api/v1/warehouse/inbound-receipts/{receipt_code}/cancel`
- **Auth**: `WHS` only.
- **Body**: `InboundReceiptCancelRequest` (`version: int`, `cancel_reason: Optional[str]`).
- **Response 200**: `ApiResponse[InboundReceiptDetail]`, status `CANCELLED`, tồn kho không đổi.
- **Errors**: `400` nếu phiếu đang `POSTED` (bắt buộc qua `WHS-05`) hoặc đã `CANCELLED`; `409` nếu `version` xung đột.

---

## 2. SSR Web Routes (`src/web/warehouse_inbound.py`, prefixed `/warehouse-lots`)

*(Tuyệt đối không dùng prefix `/warehouse` công khai của `PUB-01`)*

| Method & Path | Role | Action / Output |
|---|---|---|
| `GET /warehouse-lots/{lot_code}/receipts/new` | `WHS` | Hiển thị form lập phiếu nhập `DRAFT` theo `TPL-WHS-001` (`receipt_form.html`, 0px UI) |
| `POST /warehouse-lots/{lot_code}/receipts` | `WHS` | Submit form lập nháp (`multipart/form-data`, kèm `evidence_file` tùy chọn). Thành công -> HTTP 303 về `/warehouse-lots/{lot_code}/receipts/{receipt_code}?success=draft_created`. Lỗi -> HTTP 400 giữ nguyên giá trị nhập trên form! |
| `GET /warehouse-lots/{lot_code}/receipts/{receipt_code}` | `WHS`, `SAL`, `MGR`, `DSP` | Trang chi tiết phiếu nhập (`receipt_detail.html`); form sửa chỉ bật khi `WHS` & `status == DRAFT`; read-only cho `SAL`/`MGR`/`DSP` |
| `POST /warehouse-lots/{lot_code}/receipts/{receipt_code}/update` | `WHS` | Cập nhật phiếu `DRAFT` (`multipart/form-data`). Thành công -> HTTP 303; Lỗi 400/409 giữ nguyên dữ liệu form |
| `POST /warehouse-lots/{lot_code}/receipts/{receipt_code}/confirm` | `WHS` | Xác nhận `DRAFT -> POSTED` (hoặc cảnh báo an toàn nếu phiếu đã `POSTED`). Thành công -> HTTP 303 về `/warehouse-lots/{lot_code}/receipts/{receipt_code}?success=posted` (hoặc `already_posted`) |
| `POST /warehouse-lots/{lot_code}/receipts/{receipt_code}/cancel` | `WHS` | Hủy phiếu `DRAFT -> CANCELLED`. Thành công -> HTTP 303 |
| `GET /warehouse-lots/{lot_code}/receipts/{receipt_code}/evidence` | `WHS`, `SAL`, `MGR`, `DSP` | Tải tệp bằng chứng được bảo vệ quyền |

---

## 3. RBAC Matrix (`NFR-01`) & Public Lookup Isolation (`BR-18`)

| Actor | Xem danh sách & chi tiết phiếu / tải bằng chứng | Tạo `DRAFT` / Sửa `DRAFT` / Hủy `DRAFT` / Xác nhận `POSTED` |
|---|---|---|
| `WHS` | Cho phép (200) | Cho phép (200 / 201 / 303) |
| `SAL`, `MGR`, `DSP` | Cho phép chỉ đọc (200) | Từ chối (`403` + template `error/403.html` trên SSR; nút thao tác bị ẩn) |
| `FIN`, `ADM` | Từ chối (`403`) | Từ chối (`403`) |
| Chưa đăng nhập | API `401` / SSR Redirect `/login` (`303`) | API `401` / SSR Redirect `/login` (`303`) |

- **`PUB-04` (`GET /tra-cuu` / `POST /tra-cuu` / `GET /api/v1/public/progress-lookup`)**: Khi đợt nhập `POSTED` đầu tiên đẩy đơn `CONFIRMED -> IN_PROGRESS` và lô `WAITING_RECEIPT -> IN_STORAGE`, phản hồi `PUB-04` chỉ hiển thị trạng thái tổng quát (`IN_PROGRESS`), **tuyệt đối không xuất hiện** `GRN-`, `handover_person`, `cargo_condition`, `discrepancy_reason`, `evidence_orig_filename`, hay số lượng chi tiết từng dòng hàng nội bộ (`BR-18`).
