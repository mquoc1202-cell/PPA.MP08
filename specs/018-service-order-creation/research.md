# Technical Research: Xác Nhận Báo Giá và Tạo Đơn Dịch Vụ (SAL-06)

**Feature**: `018-service-order-creation`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/018-service-order-creation/spec.md)

## 1. Kiến Trúc Giao Dịch Nguyên Tử & Chống Trùng Đơn (`BR-05`, `NFR-05`)

- **Decision**: Thực thi toàn bộ chuỗi xác nhận (`Quote` `SENT → ACCEPTED` + lưu `QuoteFeedback` nếu chưa có + `OrderCustomerSnapshot` + `ServiceOrder` + `ServiceOrderLine` + bản ghi vận hành `Trip`/`RentalRecord`/`WarehouseLot` + `ServiceRequest → CONFIRMED` + audit `BR-17`) trong **duy nhất 1 transaction** SQLAlchemy không commit trung gian, đồng thời đặt ràng buộc `UNIQUE` trên `ServiceOrder.service_request_id` và `ServiceOrder.quote_id` + kiểm tra idempotency theo `service_request_id` (và `idempotency_key` nếu gửi lại cùng thao tác).
- **Rationale**:
  - `CustomerService.create_order_snapshot_for_active_customer()` hiện tại tự gọi `self.db.commit()` bên trong. Nếu gọi trực tiếp, khi bước tạo `Trip` hoặc `WarehouseLot` lỗi phía sau thì snapshot và báo giá đã commit trước đó sẽ vi phạm điều kiện "Không để thao tác báo thành công một phần" (`SAL-06 AC4`). Vì vậy, `OrderService` tự thêm `OrderCustomerSnapshot` vào cùng session `self.db.add(snapshot); self.db.flush()` rồi chỉ `self.db.commit()` một lần duy nhất ở cuối.
  - Ràng buộc `UNIQUE(service_request_id)` ở tầng DB kết hợp `update_with_version_lock` trên `Quote` / `ServiceRequest` bảo đảm hai nhân viên bấm đồng thời hoặc mạng gửi lại lặp (`IntegrityError`) tuyệt đối không thể tạo 2 đơn trên cùng 1 yêu cầu (`BR-05`, `NFR-05`).
- **Alternatives Considered**:
  - Chấp thuận `Quote` ở bước 1 (commit), rồi tạo đơn ở bước 2 (commit): bị từ chối vì trái quy tắc `BR-05` ("Việc ghi nhận chấp thuận và tạo đơn phải nhất quán, không để chấp thuận thành công nhưng sinh hai đơn" / hoặc chấp thuận thành công mà chưa có đơn khi lỗi).

## 2. Hỗ Trợ Cả Hai Lộ Trình Xác Nhận (`SENT` Trực Tiếp & `ACCEPTED` Từ `SAL-05`)

- **Decision**:
  - **Lộ trình A**: Báo giá đang ở trạng thái `SENT` còn hiệu lực (`valid_until >= today_hcm`), người dùng đính kèm nội dung/tệp bằng chứng (`NFR-07`) + ngày đến hạn thanh toán + thông tin giao nhận/thuê/kho -> giao dịch vừa chuyển `SENT → ACCEPTED` + lưu `QuoteFeedback`, vừa tạo `ServiceOrder CONFIRMED` + bản ghi vận hành.
  - **Lộ trình B**: Báo giá đã được ghi nhận `ACCEPTED` trước đó ở `SAL-05` (đã có `QuoteFeedback` hợp lệ) và `service_request.order_code` còn `None` -> `SAL-06` nhận dạng đã có `ACCEPTED` feedback hợp lệ, không đòi upload lại bằng chứng (nhưng vẫn kiểm tra khách `ACTIVE`, đủ thông tin đơn và `payment_due_date >= today_hcm`) rồi tạo `ServiceOrder CONFIRMED` + đưa `ServiceRequest` sang `CONFIRMED`.
  - **Gửi lại cùng thao tác (`BR-05`)**: Nếu yêu cầu đã có `ServiceOrder` được sinh từ chính báo giá đó, lời gọi gửi lại trả về thông tin đơn đã tồn tại với cờ `idempotent_replay=True` (không sinh đơn thứ hai).
- **Rationale**: Phù hợp liền mạch cả với người dùng đi tuần tự `SAL-05 → SAL-06` lẫn luồng xác nhận một chạm trực tiếp trong `SAL-06 AC1`.

## 3. Khởi Tạo Bản Ghi Vận Hành Theo Từng Loại Dịch Vụ (SRS Mục 4.2)

- **Decision**:
  - **`FREIGHT`**: Khởi tạo bản ghi `Trip` ([trip.py](file:///d:/PPA.MP08_GROUP3/src/models/trip.py)) với `status='UNASSIGNED'`, `assigned_truck_id=None`, `assigned_driver_id=None`, lấy `pickup_address`, `delivery_address`, `cargo_weight_kg` (nguyên dương `>= 1`), `cargo_type` từ chi tiết hiệu lực yêu cầu (hoặc giá trị bổ sung lúc tạo đơn) và `sender_name`/`sender_phone` (người giao hàng). Gắn `ServiceRequest.linked_trip_id = trip.id`.
  - **`RENTAL`**: Tạo model `RentalRecord` (`src/models/rental_record.py`, bảng `rental_records`) với `status='UNASSIGNED'`, `assigned_truck_id=None`, `desired_vehicle_type`, `expected_start_time < expected_end_time`, `rental_purpose`, `recipient_name`, `recipient_phone`.
  - **`WAREHOUSE`**: Tạo models `WarehouseLot` & `WarehouseLotLine` (`src/models/warehouse_lot.py`, bảng `warehouse_lots`, `warehouse_lot_lines`) với `status='WAITING_RECEIPT'`, `expected_inbound_time < expected_outbound_time`, `cargo_description`, sao chép từng `RequestLotLine` với đơn vị đếm cố định và số lượng nguyên dương `BR-10` (`current_stock_quantity=0` theo `BR-11`).
- **Rationale**: Tách biệt rõ ràng hai trường `ServiceOrder.status` (`CONFIRMED`) và `ServiceOrder.operational_status` (`UNASSIGNED` / `WAITING_RECEIPT`) đúng theo quy định SRS Mục 4.2 ("không dùng chung một trường để chứa hai ý nghĩa"), đồng thời nối trực tiếp với mô hình `Trip` và tra cứu `PUB-04` hiện hữu.

## 4. Tích Hợp `PUB-04` (`BR-18`) & Phân Quyền (`NFR-01`)

- **Decision**: Gán `ServiceRequest.order_code = order.order_code` và `ServiceRequest.status = 'CONFIRMED'` trong cùng transaction giúp khách hàng tra cứu bằng mã đơn `ORD-...` hoặc mã yêu cầu `REQ-...` trên `PUB-04` (`ServiceRequestRepository.get_by_request_or_order_code` đã hỗ trợ sẵn). `ProgressLookupService` giữ nguyên quy tắc `BR-18` không lộ `locked_amount_vnd`, `payment_due_date` hay bằng chứng. RBAC tại `/api/v1/sales/orders*` và `/sales/orders*` cho phép `SAL` (tạo đơn + xem), `MGR` (chỉ đọc), chặn `DSP`/`WHS`/`FIN`/`ADM` ở nghiệp vụ thương mại chốt đơn (hoặc cho `DSP` xem sau ở module vận hành riêng).
- **Rationale**: Bảo đảm `BR-18` và `NFR-01` nhất quán 100% với các module trước.
