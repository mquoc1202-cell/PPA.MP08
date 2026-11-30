# Quickstart Validation Guide: Xác Nhận Báo Giá và Tạo Đơn Dịch Vụ (SAL-06)

**Feature**: `018-service-order-creation`  
**Prerequisites**: Module `SAL-01`..`SAL-05`, `TRN-01`, `TRN-02` và `PUB-04` đang hoạt động.

## 1. Chạy Kiểm Thử Tự Động

Chạy bộ test đơn vị, hợp đồng API và tích hợp SSR cho `SAL-06`:

```powershell
pytest tests/unit/test_service_order_service.py tests/contract/test_sales_orders_api.py tests/integration/test_sales_orders_workflow.py -v
```

Chạy kiểm tra hồi quy toàn hệ thống:

```powershell
pytest tests/ -q
```

## 2. Kịch Bản Xác Minh End-to-End

1. **Xác nhận báo giá `SENT` trực tiếp & Báo giá đã `ACCEPTED` (`US1`)**:
   - Tạo 3 yêu cầu hợp lệ cho 3 loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`), gắn khách `ACTIVE`, phát hành báo giá `SENT` còn hạn.
   - Đăng nhập `SAL`, mở `/sales/quotes/{quote_code}/confirm-order`, nhập ngày đến hạn thanh toán, đính kèm bằng chứng chấp thuận (hoặc mở từ báo giá đã `ACCEPTED` ở `SAL-05`) và xác nhận:
     - `FREIGHT`: sinh 1 `ServiceOrder` `CONFIRMED` + `Trip` `UNASSIGNED` (`assigned_truck_id=None`, `assigned_driver_id=None`), yêu cầu sang `CONFIRMED`.
     - `RENTAL`: sinh 1 `ServiceOrder` `CONFIRMED` + `RentalRecord` `UNASSIGNED` (`assigned_truck_id=None`).
     - `WAREHOUSE`: sinh 1 `ServiceOrder` `CONFIRMED` + `WarehouseLot` `WAITING_RECEIPT` kèm các dòng hàng `BR-10` (`current_stock_quantity=0`).
   - Sau đó sửa tên/SĐT khách hàng trong `SAL-01` -> kiểm tra `/sales/orders/{order_code}` vẫn giữ nguyên bản chụp cũ (`BR-16`).

2. **Chống trùng đơn `BR-05` & Rollback toàn phần (`US2`)**:
   - Gửi lại thao tác xác nhận trên cùng báo giá -> trả về đúng `order_code` đã tạo, tổng số `ServiceOrder` cho yêu cầu vẫn là `1`.
   - Thử xác nhận trên báo giá có `payment_due_date` ở quá khứ hoặc khách hàng vừa bị chuyển `INACTIVE` -> trả `400`, báo giá `SENT` không bị chuyển `ACCEPTED` dở dang.

3. **RBAC (`NFR-01`) & Tra cứu công khai `PUB-04` (`BR-18`) (`US3`)**:
   - `MGR` xem `/sales/orders` và `/sales/orders/{order_code}` được (`200`), nút xác nhận bị ẩn và `POST confirm-order` trả `403`.
   - `DSP`/`ADM` bị chặn `403` khi gọi `confirm-order` và `/sales/orders`.
   - Khách hàng tra cứu `POST /lookup` với `lookup_code = order_code` (`ORD-...`) và `lookup_token` -> trả `200`, hiển thị `CONFIRMED` và không lộ `locked_amount_vnd`, `payment_due_date` hay bằng chứng (`BR-18`).
