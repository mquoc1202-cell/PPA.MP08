# Phase 1 Contracts: WHS-05 — Warehouse Document Adjustment API & SSR

**Feature**: `031-warehouse-document-adjustment` | **Date**: 2026-11-29  
**Base Paths**: JSON API `/api/v1/warehouse/adjustments` & `/api/v1/warehouse/lots/{lot_code}/adjustments` | SSR Web `/warehouse-adjustments` & `/warehouse-lots/{lot_code}/adjustments`

---

## 1. JSON REST API Contracts (`src/api/v1/warehouse_adjustments.py`)

Mọi phản hồi sử dụng `ApiResponse[T]` (`{"success": bool, "data": ..., "error": ..., "meta": ...}`).

| Method & Path | Roles | Description & Status Codes |
|---|---|---|
| `GET /api/v1/warehouse/adjustments` | `WHS`, `MGR`, `SAL`, `DSP` | Tra cứu danh sách & hàng đợi điều chỉnh phân trang (`lot_code`, `status`, `adjustment_type`, `page`, `page_size`). `400` nếu filter sai/XSS; `403` cho `FIN`/`ADM`; `401` nếu chưa đăng nhập. |
| `GET /api/v1/warehouse/lots/{lot_code}/adjustments` | `WHS`, `MGR`, `SAL`, `DSP` | Danh sách điều chỉnh của một lô kèm `meta.pending_count` (phục vụ `WHS-06`) và `meta.total`. `404` nếu `lot_code` không tồn tại. |
| `GET /api/v1/warehouse/lots/{lot_code}/adjustments/sources` | `WHS` | Danh sách dòng nguồn `POSTED` (`GRN-`/`GIN-`) còn khả năng điều chỉnh kèm `remaining_adjustable_quantity` và `max_allowed_decrease`. `400` nếu lô/đơn đã đóng. |
| `POST /api/v1/warehouse/lots/{lot_code}/adjustments` | `WHS` only | Lập đề nghị điều chỉnh `PENDING` (`201 Created`). Trả `400` nếu vi phạm `BR-12`/`NEG-13`/`NFR-12`, chứng từ nguồn không `POSTED`, hoặc đơn/lô không `IN_PROGRESS`/`IN_STORAGE`. Trả `403` cho `MGR` đơn vai trò, `SAL`, `DSP`, `FIN`, `ADM`. |
| `GET /api/v1/warehouse/adjustments/{adjustment_code}` | `WHS`, `MGR`, `SAL`, `DSP` | Chi tiết đối chiếu chứng từ điều chỉnh, nguồn, lý do, quyết định `MGR`. `404` nếu không tồn tại. |
| `POST /api/v1/warehouse/adjustments/{adjustment_code}/evidence` | `WHS` only | Tải lên/cập nhật tệp bằng chứng (`PDF`/`JPG`/`PNG` ≤ `5 MB`, `NFR-07`) khi đang `PENDING`. |
| `GET /api/v1/warehouse/adjustments/{adjustment_code}/evidence` | `WHS`, `MGR`, `SAL`, `DSP` | Tải tệp bằng chứng có kiểm tra quyền (`FileResponse`). `404` nếu không có tệp. |
| `POST /api/v1/warehouse/adjustments/{adjustment_code}/approve` | `MGR` only | Phê duyệt `PENDING -> POSTED` (`200 OK`), tái kiểm tra `BR-12` + cập nhật tồn nguyên tử. Gửi lặp cùng `decision_idempotency_key` trả `200` (`meta.idempotent_replay=true`, không tác động tồn lần 2). Xung đột version/đã xử lý/không đủ tồn tại thời điểm duyệt -> `409`/`400`. `403` cho `WHS` hoặc vai trò khác. |
| `POST /api/v1/warehouse/adjustments/{adjustment_code}/reject` | `MGR` only | Từ chối `PENDING -> REJECTED` (`200 OK`, bắt buộc `decision_note`), không đổi tồn và không tiêu hao nguồn. `403` cho vai trò khác `MGR`. |

---

## 2. SSR Web Routes (`src/web/warehouse_adjustments.py`)

| Method & Path | Roles | Behavior |
|---|---|---|
| `GET /warehouse-adjustments` | `WHS`, `MGR`, `SAL`, `DSP` | Hàng đợi phê duyệt `MGR` & danh sách điều chỉnh (`warehouse/adjustments_list.html`, `0px`), lọc theo `lot_code`, `status`, `adjustment_type`. |
| `GET /warehouse-lots/{lot_code}/adjustments/new` | `WHS` only | Form lập đề nghị điều chỉnh (`warehouse/adjustment_form.html`, `0px`), liệt kê dòng nguồn `GRN-`/`GIN-` `POSTED`, số lượng còn điều chỉnh & hướng dẫn `BR-12`. Chặn `400` rõ ràng nếu lô `COMPLETED`/`CANCELLED`/`WAITING_RECEIPT`. |
| `POST /warehouse-lots/{lot_code}/adjustments` | `WHS` only | Submit form `multipart/form-data` (kèm file bằng chứng `PDF`/`JPG`/`PNG` ≤ `5 MB`). Thành công redirect `303 -> /warehouse-adjustments/{adjustment_code}?success=true`. Lỗi nghiệp vụ/validation/file -> trả `400` giữ nguyên input đã nhập. |
| `GET /warehouse-adjustments/{adjustment_code}` | `WHS`, `MGR`, `SAL`, `DSP` | Trang chi tiết chứng từ điều chỉnh (`warehouse/adjustment_detail.html`, `0px`), hiển thị chứng từ nguồn, tồn lô hiện tại, nút Chấp nhận / Từ chối chỉ hiển thị cho `MGR` khi `PENDING`. |
| `POST /warehouse-adjustments/{adjustment_code}/approve` | `MGR` only | Chấp nhận điều chỉnh -> `303` redirect kèm thông báo thành công; lỗi `400`/`409` render lại detail với alert lỗi rõ ràng. |
| `POST /warehouse-adjustments/{adjustment_code}/reject` | `MGR` only | Từ chối điều chỉnh -> `303` redirect; thiếu lý do từ chối render `400` giữ nguyên nội dung nhập. |
| `GET /warehouse-adjustments/{adjustment_code}/evidence` | `WHS`, `MGR`, `SAL`, `DSP` | Tải tệp bằng chứng được bảo vệ quyền. |

---

## 3. RBAC Matrix (`NFR-01`) & Isolation (`BR-18`)

| Actor | Lập đề nghị (`POST`) | Duyệt / Từ chối (`POST`) | Xem hàng đợi, chi tiết & tải bằng chứng (`GET`) | `WHS-04` Ledger & `PUB-04` |
|---|---|---|---|---|
| `WHS` | Cho phép (`201`/`303`) | Bị từ chối (`403`) | Cho phép (`200`) | Hiển thị `ADJUSTMENT` |
| `MGR` | Bị từ chối (`403` nếu không kiêm `WHS`) | Cho phép (`200`/`303`) | Cho phép (`200`) | Hiển thị `ADJUSTMENT` |
| `SAL`, `DSP` | Bị từ chối (`403`) | Bị từ chối (`403`) | Cho phép chỉ đọc (`200`) | Hiển thị `ADJUSTMENT` |
| `FIN`, `ADM` | Bị từ chối (`403`) | Bị từ chối (`403`) | Bị từ chối (`403`) | - |
| Chưa đăng nhập | API `401` / SSR `303 -> /login` | API `401` / SSR `303 -> /login` | API `401` / SSR `303 -> /login` | `PUB-04` tuyệt đối không rò rỉ `ADJ-`, lý do, số lượng điều chỉnh (`BR-18`) |
