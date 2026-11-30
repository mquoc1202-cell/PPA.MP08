# Phase 1 Contracts: WHS-04 — Warehouse Inventory & Transport Linkage Lookup API & SSR

**Feature**: `030-warehouse-inventory-transport-lookup` | **Date**: 2026-11-29  
**Base Paths**: JSON API `/api/v1/warehouse/inventory` | SSR Web `/warehouse-inventory`

---

## 1. JSON REST API Contracts (`src/api/v1/warehouse_inventory.py`)

Mọi phản hồi sử dụng `ApiResponse[T]` (`{"success": bool, "data": ..., "error": ..., "meta": ...}`).

### 1.1 Multi-Criteria Warehouse Inventory Search
- **Method & Path**: `GET /api/v1/warehouse/inventory`
- **Auth**: `WHS`, `DSP`, `SAL`, `MGR` (`200 OK`). `FIN`/`ADM` -> `403`; Unauthenticated -> `401`.
- **Query Params**:
  - `lot_code: Optional[str]`
  - `customer_query: Optional[str]`
  - `inbound_from: Optional[date]` (`YYYY-MM-DD`)
  - `inbound_to: Optional[date]` (`YYYY-MM-DD`)
  - `status: Optional[str]` (`WAITING_RECEIPT | IN_STORAGE | COMPLETED | CANCELLED`)
  - `transport_order_code: Optional[str]`
  - `page: int = 1`, `page_size: int = 15`
- **Response 200**: `ApiResponse[List[WarehouseInventorySummaryItem]]` với `meta: {"total", "page", "page_size", "total_pages", "age_disclaimer"}`.
- **Errors**: `400` nếu `inbound_from > inbound_to`, `status` ngoài danh mục hợp lệ, hoặc chuỗi chứa XSS (`NFR-12`).

### 1.2 Lot Inventory Reconciliation, Lot Age & Transport Linkage Detail
- **Method & Path**: `GET /api/v1/warehouse/inventory/{lot_code}`
- **Auth**: `WHS`, `DSP`, `SAL`, `MGR` (`200 OK`). `FIN`/`ADM` -> `403`; Unauthenticated -> `401`.
- **Response 200**: `ApiResponse[WarehouseInventoryDetail]` gồm:
  - Dòng hàng với `planned / total_received / total_issued / current_stock`
  - Tổng hợp theo từng `counting_unit` riêng (`Kiện` vs `Pallet`)
  - Ngày nhập đầu, tuổi lưu kho theo ngày lịch + `age_disclaimer` bắt buộc
  - `document_ledger` hợp nhất phiếu nhập (`GRN-`) & xuất (`GIN-`)
  - `transport_linkages` (chỉ thông tin điều phối giao nhận, trạng thái `WHS` & `DSP` độc lập, `is_link_locked=True` sau `POSTED`, không lộ danh bạ khách hàng rộng/tài chính cho `WHS`)
  - `audit_logs` (`BR-17`)
- **Errors**: `404` nếu `lot_code` không tồn tại.

---

## 2. SSR Web Routes (`src/web/warehouse_inventory.py`)

*(Độc lập hoàn toàn với `/warehouse` công khai của `PUB-01` và không xung đột `/warehouse-lots/{lot_code}`)*

| Method & Path | Role | Action / Output |
|---|---|---|
| `GET /warehouse-inventory` | `WHS`, `DSP`, `SAL`, `MGR` | Trang tra cứu tổng hợp tồn kho & liên kết vận tải (`inventory_list.html`, `0px` UI), hiển thị bộ lọc 5 tiêu chí, bảng phân trang với cột ngày nhập đầu & tuổi lô (+ chú thích non-FIFO/non-package), không gộp khác đơn vị. Lỗi bộ lọc trả `400` giữ nguyên giá trị nhập. |
| `GET /warehouse-inventory/{lot_code}` | `WHS`, `DSP`, `SAL`, `MGR` | Trang đối chiếu chi tiết lô (`inventory_detail.html`, `0px` UI): bảng dự kiến/nhập/xuất/tồn từng dòng, tuổi lô + disclaimer, bảng đối chiếu vận tải đa-phiếu-một-đơn (`is_link_locked`), nhật ký chứng từ hợp nhất & nhật ký kiểm toán `BR-17`. |

---

## 3. RBAC Matrix (`NFR-01`) & Scope Boundaries (`BR-18`)

| Actor | `/warehouse-inventory*` & `/api/v1/warehouse/inventory*` | `/sales/customers` / Danh mục toàn bộ khách hàng |
|---|---|---|
| `WHS` | Đọc & đối chiếu tồn + thông tin vận tải điều phối liên quan (`200`) | Bị từ chối (`403` — không mở rộng quyền xem toàn bộ khách hàng) |
| `DSP`, `SAL`, `MGR` | Đọc & đối chiếu tồn + liên kết vận tải (`200`) | Theo quyền hiện hữu của từng vai trò |
| `FIN`, `ADM` | Từ chối (`403`) | - |
| Chưa đăng nhập | API `401` / SSR Redirect `/login` (`303`) | - |

- **Public Lookup `PUB-04`**: Tuyệt đối không rò rỉ `lot_age_days`, tổng nhập/xuất/tồn, mã `GRN-`/`GIN-`, hay liên kết vận tải nội bộ (`BR-18`).
