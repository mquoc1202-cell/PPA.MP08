# Quickstart Validation Guide: Ghi Nhận và Duyệt Phụ Phí Trên Đơn (SAL-08)

**Feature**: `020-order-surcharges`  
**Prerequisites**: Module `SAL-06`, `SAL-07`, `TRN-04` và `PUB-04` đang hoạt động.

## 1. Chạy Kiểm Thử Tự Động

Chạy bộ test đơn vị, hợp đồng API và tích hợp SSR cho `SAL-08`:

```powershell
pytest tests/unit/test_order_surcharge_service.py tests/contract/test_sales_surcharges_api.py tests/integration/test_sales_surcharges_workflow.py -v
```

Chạy hồi quy toàn hệ thống:

```powershell
pytest tests/ -q
```

## 2. Kịch Bản Xác Minh End-to-End

1. **Đề nghị phụ phí theo phạm vi vai trò (`US1`)**:
   - Đăng nhập `DSP` đề nghị phụ phí trên đơn `FREIGHT` kèm file PNG hợp lệ -> `201 PENDING`; thử đề nghị trên đơn `WAREHOUSE` -> bị chặn `403`.
   - Đăng nhập `WHS` đề nghị phụ phí trên đơn `WAREHOUSE` -> `201 PENDING`; thử đề nghị trên đơn `FREIGHT` -> bị chặn `403`.
   - Thử đề nghị lên đơn `COMPLETED`/`CANCELLED` hoặc với tệp giả HTML -> `400`.

2. **Duyệt phụ phí `MGR`, cộng công nợ `BR-13` & bất biến (`US2`)**:
   - Đăng nhập `MGR`, mở `/sales/surcharges` và duyệt `APPROVED` phụ phí `1.500.000 VND`:
     - Trên đơn trước đó đã `PAID` (`collected_amount_vnd == locked_amount_vnd`), `total_receivable_vnd` tăng thêm `1.500.000`, `remaining_amount_vnd = 1.500.000`, trạng thái thanh toán chuyển về `PARTIALLY_PAID`.
     - Gửi lại lệnh duyệt hoặc duyệt đồng thời với `version` cũ -> `409 Conflict` / `400`, tổng phải thu không cộng lần hai.
   - Duyệt `REJECTED` phụ phí khác kèm lý do -> tổng phải thu giữ nguyên.

3. **Chặn hoàn tất đơn khi còn `PENDING`, RBAC & `PUB-04` (`US3`)**:
   - Đơn `FREIGHT` đang ở chuyến `DELIVERED` có 1 phụ phí `PENDING`: `DSP` gọi hoàn tất chuyến (`TRN-04`) bị chặn `400`; sau khi `MGR` duyệt/từ chối hết phụ phí `PENDING`, `DSP` hoàn tất chuyến thành công.
   - Tải `/sales/surcharges/{code}/evidence` dưới `ADM` hoặc `WHS` (trên đơn `FREIGHT`) bị `403`; `PUB-04` tra cứu mã đơn `ORD-...` không lộ lý do, số tiền phụ phí hay tệp bằng chứng (`BR-18`).
