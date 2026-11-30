# Interface Contracts: WHS-01 — Tạo lô hàng từ đơn kho

**Base Prefix**:
- REST JSON API: `/api/v1/warehouse` (Swagger UI `/docs`)
- SSR Web Views: `/warehouse-lots` (Jinja2 + Bootstrap 5 + `src/static/css/theme.css`; giữ nguyên `/warehouse` cho trang công khai `PUB-01`)

Tất cả API tuân thủ chuẩn `ApiResponse[T]` (`success`, `data`, `error`, `meta`).

---

## 1. JSON API Endpoints

### 1.1 `GET /api/v1/warehouse/orders-pending`

- **Auth & RBAC**: `WHS`, `SAL`, `MGR`, `DSP` (`401` nếu chưa đăng nhập; `403` cho `FIN`, `ADM`).
- **Query Params**: `search` (optional), `page` (`>= 1`), `page_size` (`1..50`).
- **Response `200 OK`**: `ApiResponse[List[WarehousePendingOrderItem]]` kèm `meta={"total", "page", "page_size", "total_pages"}` liệt kê các đơn kho (`WAREHOUSE`) hợp lệ (`CONFIRMED` / `IN_PROGRESS`) kèm trạng thái đã tạo/chuẩn bị lô hay chưa.

### 1.2 `GET /api/v1/warehouse/lots`

- **Auth & RBAC**: `WHS`, `SAL`, `MGR`, `DSP` (`401`/`403` cho vai trò khác).
- **Query Params**: `status` (`WAITING_RECEIPT` / `IN_STORAGE` / `COMPLETED` / `CANCELLED`), `search` (mã lô, mã đơn, tên khách hàng), `page`, `page_size`.
- **Response `200 OK`**: `ApiResponse[List[WarehouseLotSummaryItem]]` kèm `meta` phân trang (`NFR-06`).

### 1.3 `POST /api/v1/warehouse/lots`

- **Auth & RBAC**: `WHS` only (`401` anon; `403` cho `SAL`, `MGR`, `DSP`, `FIN`, `ADM`).
- **Request Body (`WarehouseLotCreateRequest`)**:
  ```json
  {
    "order_code": "ORD-20261129-001",
    "expected_inbound_time": "2026-12-01T08:00:00",
    "expected_outbound_time": "2026-12-03T17:00:00",
    "storage_requirements": "Giữ khô ráo, tránh ánh nắng trực tiếp.",
    "handling_notes": "Kiểm đếm từng kiện trước khi đưa vào vùng chờ.",
    "lines": [
      {
        "item_code": "SKU-ELC-01",
        "item_description": "Thùng linh kiện điện tử",
        "counting_unit": "Kiện",
        "planned_quantity": 20
      }
    ],
    "idempotency_key": "whs01-prep-001"
  }
  ```
- **Validation & Business Rules**:
  - `404 NotFound`: `order_code` không tồn tại.
  - `400 BusinessRuleViolationError`: Đơn không phải `WAREHOUSE`, đơn ở trạng thái `CANCELLED`/`COMPLETED`, cố truyền `customer_id != order.customer_id`, `expected_outbound_time <= expected_inbound_time`, trùng `item_code` giữa các dòng, `planned_quantity <= 0`, hoặc nội dung XSS (`NFR-12`).
  - `201 Created` (hoặc `200 OK` khi chuẩn hóa lô khung / replay trùng lặp `meta={"idempotent_replay": true}`): Trả về đúng **1** `WarehouseLotDetail` duy nhất (1-1 với đơn, tồn kho ban đầu mọi dòng `current_stock_quantity == 0`).

### 1.4 `GET /api/v1/warehouse/lots/{lot_code}`

- **Auth & RBAC**: `WHS`, `SAL`, `MGR`, `DSP` (`401`/`403` cho vai trò khác).
- **Response `200 OK`**: `ApiResponse[WarehouseLotDetail]` gồm `lines`, `unit_totals` (nhóm tách riêng theo từng `counting_unit`), `storage_requirements`, `handling_notes`, `audit_logs`, `can_edit_lot`, `can_add_line`.

### 1.5 `PATCH /api/v1/warehouse/lots/{lot_code}`

- **Auth & RBAC**: `WHS` only (`401`/`403`).
- **Request Body (`WarehouseLotUpdateRequest`)**: Cập nhật yêu cầu bảo quản, ghi chú tiếp nhận, liên hệ giao nhận, hoặc mốc thời gian dự kiến (với khóa lạc quan `version`; từ chối nếu đổi `customer_id`, nếu lô `COMPLETED`/`CANCELLED`, hoặc `expected_outbound_time <= expected_inbound_time`).
- **Response `200 OK`**: `ApiResponse[WarehouseLotDetail]` (tăng `version`, ghi `WarehouseLotAuditLog`).

### 1.6 `POST /api/v1/warehouse/lots/{lot_code}/lines`

- **Auth & RBAC**: `WHS` only (`401`/`403`).
- **Request Body (`WarehouseLotLineInput`)**: Thêm dòng hàng mới vào lô (khi chưa `COMPLETED`/`CANCELLED`; ngay cả sau khi các dòng khác đã có giao dịch). Kiểm tra không trùng `item_code`, đặt `current_stock_quantity = 0`, `has_transactions = False`.
- **Response `201 Created`**: `ApiResponse[WarehouseLotDetail]`.

### 1.7 `PATCH /api/v1/warehouse/lots/{lot_code}/lines/{line_id}`

- **Auth & RBAC**: `WHS` only (`401`/`403`).
- **Request Body (`WarehouseLotLineUpdateRequest`)**:
  - Trước giao dịch (`has_transactions=False`): cho phép sửa `item_code`, `item_description`, `counting_unit`, `planned_quantity`.
  - Sau khi dòng đã phát sinh giao dịch (`has_transactions=True`): chặn **`400 BusinessRuleViolationError`** nếu thay đổi `item_code` hoặc `counting_unit`.
  - `409 ConflictError` nếu sai `version`.
- **Response `200 OK`**: `ApiResponse[WarehouseLotDetail]`.

---

## 2. SSR Web Routes (`src/web/warehouse.py` & Jinja2)

- **`GET /warehouse-lots`**: Hiển thị màn hình **Kho Trung Chuyển (`WHS-01`)** gồm bảng Đơn kho `CONFIRMED` chờ chuẩn bị lô + form nhanh chọn đơn tạo/chuẩn bị lô (chỉ hiển thị cho `WHS`), và danh sách Hồ sơ lô có lọc `status`/`search` + phân trang (`NFR-06`).
- **`POST /warehouse-lots/create`**: `WHS`-only submit tạo/chuẩn bị lô từ đơn kho -> `303 Redirect` `/warehouse-lots/{lot_code}?created=1` (hoặc `&replay=1`), hoặc render HTTP `400` giữ nguyên dữ liệu đã nhập.
- **`GET /warehouse-lots/{lot_code}`**: Màn hình chi tiết hồ sơ lô (`detail.html`), nổi bật khối **Yêu cầu bảo quản & Ghi chú trước khi nhận**, bảng **Tổng hợp theo từng đơn vị đếm** (không gộp khác đơn vị), bảng **Danh sách dòng hàng** (mã hàng, tên, đơn vị đếm, dự kiến, tồn thực tế `0`, trạng thái khóa giao dịch), form sửa lô / thêm dòng / sửa dòng chỉ hiển thị cho `WHS` (và ẩn `item_code`/`counting_unit` chỉnh sửa khi `has_transactions=True`), chế độ chỉ đọc cho `SAL`/`MGR`/`DSP`, và **Nhật ký kiểm toán (`BR-17`)**.
- **`POST /warehouse-lots/{lot_code}/update`**, **`POST /warehouse-lots/{lot_code}/lines`**, **`POST /warehouse-lots/{lot_code}/lines/{line_id}/update`**: `WHS`-only (`403` cho các vai trò khác), thành công -> `303 Redirect`, lỗi validation/nghiệp vụ/version -> render `400`/`409` giữ nguyên dữ liệu form.

---

## 3. Public Lookup Isolation (`PUB-04` / `BR-18`)

- Cổng tra cứu công khai `/api/v1/public/lookup` và `/lookup` không được tiết lộ `item_code`, `storage_requirements`, `handling_notes`, dòng tồn kho hay username nhân viên kho.
