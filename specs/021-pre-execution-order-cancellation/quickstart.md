# Quickstart Validation Guide: Hủy Đơn Trước Thực Hiện (SAL-09)

**Feature**: `021-pre-execution-order-cancellation`  
**Prerequisites**: Module `SAL-06`, `SAL-07`, `SAL-08`, `TRN-02` và `PUB-04` đang hoạt động.

## 1. Chạy Kiểm Thử Tự Động

Chạy bộ test đơn vị, hợp đồng API và tích hợp SSR cho `SAL-09`:

```powershell
pytest tests/unit/test_order_cancellation_service.py tests/contract/test_sales_cancellation_api.py tests/integration/test_sales_cancellation_workflow.py -v
```

Chạy hồi quy toàn hệ thống:

```powershell
pytest tests/ -q
```

## 2. Kịch Bản Xác Minh End-to-End

1. **Đề nghị hủy `SAL` & `MGR` chốt hủy giải phóng lịch nguồn lực (`US1`)**:
   - Tạo đơn `FREIGHT`, `DSP` gán xe + tài xế (`ASSIGNED`, `ResourceBooking CONFIRMED`).
   - `SAL` mở `/sales/orders/{order_code}` và gửi đề nghị hủy (`PENDING_REVIEW`) — không tự chuyển đơn sang `CANCELLED`.
   - `MGR` mở `/sales/orders/{order_code}`, nhập lý do hủy và xác nhận hủy:
     - `ServiceOrder` & `Trip` đồng thời chuyển `CANCELLED`.
     - `ResourceBooking` giải phóng (`CANCELLED`) — chiếc xe và tài xế đó gán được ngay cho một chuyến khác cùng khung giờ!
     - `total_receivable_vnd == 0`, `payment_status == 'NOT_APPLICABLE'`, giá trị báo giá chốt & bằng chứng vẫn giữ nguyên (`BR-16`, `BR-17`).

2. **Chặn hủy vi phạm `BR-15` & phụ phí `PENDING`/`APPROVED` (`US2`)**:
   - Chuyến đã `PICKED_UP` hoặc đơn có `collected_amount_vnd > 0` hoặc đơn có phụ phí `PENDING`/`APPROVED` -> `MGR` hủy bị chặn `400`, toàn bộ dữ liệu giữ nguyên.
   - Hủy lại đơn đã hủy hoặc hủy thiếu lý do -> `400`; stale `version` -> `409 Conflict`.

3. **Khóa yêu cầu nguồn `CONFIRMED`, RBAC (`NFR-01`) & `PUB-04` (`BR-18`) (`US3`)**:
   - Kiểm tra `ServiceRequest` vẫn ở `CONFIRMED`; thử lập báo giá hoặc tạo đơn lại từ yêu cầu/báo giá cũ bị chặn `400` (`BR-05`).
   - `SAL`/`DSP`/`WHS`/`FIN`/`ADM` gọi `POST .../cancel` bị chặn `403`.
   - `PUB-04` (`POST /api/v1/public/lookup`) tra cứu đơn đã hủy thuộc cả `FREIGHT`, `RENTAL`, `WAREHOUSE` hiển thị `public_status == 'CANCELLED'` nhưng tuyệt đối không lộ `cancellation_reason`, giá chốt hay ghi chú nội bộ (`BR-18`).
