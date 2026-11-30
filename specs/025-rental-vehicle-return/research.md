# Technical Research: Ghi Nhận Trả Xe (RNT-04)

**Feature**: `025-rental-vehicle-return` | **Date**: 2026-11-28

## 1. Lưu trữ tách bạch phần bàn giao (`RNT-03`) và phần nhận lại (`RNT-04`)

* **Decision**: Lưu toàn bộ dữ liệu phần nhận lại vào một nhóm cột riêng biệt (`actual_return_at`, `return_recorded_at`, `return_by_*`, `return_person_name`, `return_person_phone`, `return_odometer_km`, `return_body_condition`, `return_fuel_level`, `return_accessories`, `return_needs_maintenance`, `return_maintenance_note`, `late_minutes`, `return_idempotency_key`) trên `RentalRecord`, lưu tệp bằng chứng nhận lại vào `RentalEvidence` với `stage='RETURN'`, và lưu ghi chú bổ sung sau khi trả vào `RentalHandoverNote` với `stage='RETURN'`.
* **Rationale**: Tuân thủ đúng quy định của `TPL-RNT-001` (*"phần nhận lại không ghi đè phần bàn giao"*): mọi cột bàn giao từ `RNT-03` và mọi tệp `RentalEvidence(stage='HANDOVER')` không bao giờ bị ghi đè hay xóa khi `confirm_return` chạy `UPDATE rental_records WHERE status='HANDED_OVER' AND version=:v`. Việc tái sử dụng `RentalEvidence` và `RentalHandoverNote` theo `stage` giúp giữ 0 duplicate model/endpoint tải file (`/rentals/{code}/evidence/{id}/download` hoạt động tự nhiên cho cả `HANDOVER` lẫn `RETURN`).
* **Alternatives considered**: Tạo thêm hai bảng `rental_return_evidences` và `rental_return_notes` tách rời. Bị loại vì cấu trúc cột giống hệt bảng hiện có đã hỗ trợ sẵn `stage='RETURN'`.

## 2. Giải phóng xe tại thời điểm trả thực tế (`actual_return_at`) & xử lý `TRN-01 MAINTENANCE`

* **Decision**:
  1. Trong transaction của `confirm_return`, sau khi cập nhật `RentalRecord -> RETURNED`, gọi `booking_repo.complete_rental_bookings_inline(reference_code=rental.rental_code, service_type='RENTAL', completed_time=actual_return_utc, now_utc=now_utc)` để đặt `ResourceBooking.status = 'COMPLETED'` và cập nhật `ResourceBooking.end_time = actual_return_utc`. Khi `actual_return_at < reserved_end_time` (trả sớm), xe được giải phóng ngay từ `actual_return_utc`; khi trả muộn, khoảng chiếm dụng thực tế được ghi nhận đầy đủ tới `actual_return_utc`.
  2. Vì `ServiceOrder` chỉ đóng sang `COMPLETED` tại `RNT-05` (sau khi xử lý hết phụ phí), `confirm_return` cập nhật `ServiceOrder.operational_status = 'RETURNED'` nhưng giữ nguyên `ServiceOrder.status = 'IN_PROGRESS'`.
  3. **Tích hợp `TRN-01 MAINTENANCE` sau commit trả xe**:
     * Chỉ thực hiện chuyển trạng thái xe nếu `payload.needs_maintenance == True`.
     * Vì `RNT-04` yêu cầu *"Xe cần kiểm tra/sửa được đặt MAINTENANCE sau khi xử lý lịch tương lai theo TRN-01"*, hệ thống chạy `confirm_return` commit `RETURNED` + giải phóng booking trước, rồi dùng `TruckService(truck_repo, booking_repo).change_truck_status(truck.id, TruckStatus.MAINTENANCE)` kiểm tra `get_future_or_active_bookings(TRUCK, truck_id)`.
     * Nếu `ScheduleConflictError` xảy ra (tức là xe vẫn còn lịch `CONFIRMED`/`IN_PROGRESS` tương lai của đơn khác), `confirm_return` KHÔNG rollback kết quả `RETURNED` mà trả về `RentalDetail` kèm `maintenance_applied=False`, `maintenance_block_reason=...` và `maintenance_conflicting_bookings=[...]` (chỉ dẫn `DSP` xử lý lịch tương lai theo `TRN-01`/`RNT-02` trước rồi đặt bảo dưỡng).
* **Rationale**: Tránh trường hợp một xe vừa bị hư hỏng vừa có lịch tương lai bị giữ kẹt ở trạng thái `HANDED_OVER` chỉ vì không thể tự động chuyển sang `MAINTENANCE`, đồng thời tuyệt đối không âm thầm đặt `MAINTENANCE` khi còn khách tương lai đang giữ lịch.

## 3. Cờ quá hạn khi đang `HANDED_OVER` (`BR-09`), tính thời gian trả muộn & tích hợp `SAL-08`

* **Decision**:
  * **Cờ quá hạn (`is_overdue`, `overdue_minutes`)**: Được tính động mỗi khi đọc `RentalSummaryItem` / `RentalDetail` khi `rental.status == 'HANDED_OVER'` và `rental.reserved_end_time` đã nhỏ hơn `now_utc`: `is_overdue = True`, `overdue_minutes = int((now_utc - rental.reserved_end_time).total_seconds() // 60)`.
  * Khi `is_overdue == True`, trên `RentalDetail` tự động truy vấn và trả kèm `overdue_future_conflicts` (các `ResourceBooking` `CONFIRMED` khác của cùng xe có `start_time >= now_utc` hoặc cắt qua thời điểm hiện tại) để `DSP` xử lý xung đột tương lai theo `BR-09`; còn xe tự nhiên bị khóa khỏi mọi thao tác giữ/phân công tiếp theo nhờ `booking_repo.get_unreleased_blocking_bookings` (đã khóa cả `BookingStatus.IN_PROGRESS` lẫn `RentalStatus.HANDED_OVER`).
  * **Thời lượng trả muộn khi trả (`late_minutes`)**: Lưu giá trị tĩnh khi xác nhận trả: `max(0, int((actual_return_utc - rental.reserved_end_time).total_seconds() // 60))` nếu `rental.reserved_end_time` có mặt. Tuyệt đối KHÔNG tự động tạo hoặc cộng tiền phạt vào `ServiceOrder`.
  * **Kết nối `SAL-08`**: `SurchargeService` đã cho phép vai trò `DSP` tạo đề nghị phụ phí cho đơn `RENTAL` qua `POST /api/v1/sales/orders/{order_code}/surcharges` và `POST /sales/orders/{order_code}/surcharges`. Trên `RentalDetail`, đọc danh sách phụ phí hiện có của `ServiceOrder` (hiển thị tóm tắt trạng thái `PENDING`/`APPROVED`/`REJECTED`) và hiển thị khối điều hướng/tạo nhanh đề nghị phụ phí `SAL-08` gắn mã đơn khi `late_minutes > 0` hoặc phát hiện hư hỏng/thiếu phụ kiện.

## 4. Cô lập tra cứu công khai `PUB-04` (`BR-18`)

* **Decision**: Mở rộng `ProgressLookupService._build_timeline_and_status()` để khi `linked_rental_status in {'RETURNED', 'COMPLETED'}` và `actual_return_at` khác `None`, chỉ xuất một `PublicMilestoneItem(stage_code="RENTAL_RETURNED", title="Đã trả xe thuê", occurred_at_display=...)` cùng câu mô tả chung `"Phương tiện thuê đã được hoàn trả về đơn vị vận hành."`, không xuất ODO, hư hỏng, nhiên liệu, cảnh báo quá hạn, phút trả muộn, phụ phí nội bộ hay tệp bằng chứng (`BR-18`).
