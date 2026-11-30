# Quickstart Validation Guide: Theo Dõi và Cập Nhật Đơn Dịch Vụ (SAL-07)

**Feature**: `019-order-tracking-updates`  
**Prerequisites**: Module `SAL-01`..`SAL-06`, `TRN-01`..`TRN-05`, và `PUB-04` đang hoạt động.

## 1. Chạy Kiểm Thử Tự Động

Chạy bộ test đơn vị, hợp đồng API và tích hợp SSR cho `SAL-07`:

```powershell
pytest tests/unit/test_order_tracking_service.py tests/contract/test_sales_order_tracking_api.py tests/integration/test_sales_order_tracking_workflow.py -v
```

Chạy hồi quy toàn hệ thống:

```powershell
pytest tests/ -q
```

## 2. Kịch Bản Xác Minh End-to-End

1. **Theo dõi tình hình vận hành, phân công, mốc thực tế & công nợ (`US1`)**:
   - Tạo đơn `FREIGHT` từ `SAL-06`, sau đó điều phối viên `DSP` gán xe/tài xế (`TRN-02`), xác nhận nhận hàng (`PICKUP_CONFIRMED` -> `IN_TRANSIT`) và ghi nhận sự cố (`TRN-05`).
   - Đăng nhập `SAL` hoặc `MGR`, mở `/sales/orders/{order_code}`:
     - Trạng thái chung phản ánh `IN_PROGRESS`, trạng thái vận hành hiển thị chi tiết tương ứng, hiển thị biển số xe, tài xế, cờ cảnh báo sự cố/trễ và dòng thời gian mốc thực tế.
     - Bảng công nợ `BR-13` hiển thị đúng `locked_amount_vnd`, phụ phí đã duyệt (`0`), tổng phải thu, đã thu (`0`), còn lại, trạng thái `UNPAID` và cảnh báo quá hạn nếu ngày hiện tại > `payment_due_date`.
   - Kiểm tra lọc `/sales/orders?payment_status=OVERDUE` hoặc `status=IN_PROGRESS`.

2. **Cập nhật ghi chú liên hệ & chống ghi đè đồng thời (`US2`)**:
   - Đăng nhập `SAL`, cập nhật `contact_notes` kèm kênh liên hệ trên `/sales/orders/{order_code}` -> lưu thành công, tăng `version`, thêm bản ghi bất biến trong bảng lịch sử liên hệ và `ServiceOrderAuditLog` (`BR-17`).
   - Mở hai phiên làm việc với cùng `version`, phiên 1 lưu trước -> phiên 2 gửi lưu bằng `version` cũ nhận HTTP `409 Conflict` kèm thông báo tải lại và vẫn giữ lại nội dung đã nhập trên form.

3. **Chặn sửa trường cấm (`POL-SAL-002`), RBAC (`NFR-01`) & cách ly `PUB-04` (`BR-18`) (`US3`)**:
   - Gửi trực tiếp `PUT /api/v1/sales/orders/{order_code}/contact-notes` (hoặc POST form SSR) kèm trường `locked_amount_vnd`, `status`, `operational_status` hoặc `collected_amount_vnd` -> trả `400`, dữ liệu đơn không bị sửa.
   - `MGR` xem `/sales/orders/{order_code}` ở chế độ chỉ đọc (không thấy form sửa ghi chú, bị chặn `403` khi gọi endpoint cập nhật).
   - Tra cứu `PUB-04` bằng mã `ORD-...` không lộ `contact_notes`, `ServiceOrderContactNote`, biển số xe/tài xế riêng tư hay số dư công nợ (`BR-18`).
