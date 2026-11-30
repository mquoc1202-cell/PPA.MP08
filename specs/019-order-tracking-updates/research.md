# Technical Research: Theo Dõi và Cập Nhật Đơn Dịch Vụ (SAL-07)

**Feature**: `019-order-tracking-updates`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/019-order-tracking-updates/spec.md)

## 1. Tổng Hợp Trạng Thái Sống, Phân Công & Mốc Thực Tế Từ Bản Ghi Vận Hành (SRS Mục 4.2)

- **Decision**: Mở rộng `ServiceOrderRepository._base_detail_query()` và `list_paginated()` eager-load thêm `Trip.truck`, `Trip.driver`, `Trip.events`, `Trip.issues`, `RentalRecord.assigned_truck`, và `WarehouseLot.lines`. Tại tầng `ServiceOrderService`, hàm đọc chi tiết và danh sách tính toán động trạng thái chung hiệu lực (`CONFIRMED` / `IN_PROGRESS` / `COMPLETED` / `CANCELLED`), trạng thái chi tiết vận hành hiện hành, cờ cảnh báo (`has_open_issues`, `is_delayed`), thông tin phân công hiện hành (biển số xe, loại xe, mã/tên tài xế), và dòng thời gian các mốc thực tế (`TripEvent` + `TripIssue` / mốc khởi tạo vận hành) mà **không tự ghi đè trạng thái ở HTTP GET**.
- **Rationale**:
  - Phân hệ vận tải (`TRN-02`..`TRN-05`) cập nhật trực tiếp bảng `trips` (`TripStatus`: `ASSIGNED` / `PICKED_UP` / `IN_TRANSIT` / `DELIVERED` / `COMPLETED` / `CANCELLED`), `trip_events` và `trip_issues`. Đọc tổng hợp trực tiếp từ thực thể liên kết giúp màn hình `SAL-07` phản ánh chính xác 100% thực tế vận hành mà không phụ thuộc đồng bộ hai chiều dễ lệch dữ liệu.
- **Alternatives Considered**:
  - Sao chép lặp trạng thái từ `Trip` sang `ServiceOrder` mỗi khi `TRN` đổi trạng thái: có rủi ro lệch đồng bộ nếu `TRN` hoặc unit test chỉnh trực tiếp bảng `trips`; đọc động từ liên kết an toàn và đơn giản hơn.

## 2. Công Thức Tổng Hợp Tài Chính Đơn (`BR-13`, SRS Mục 4.3)

- **Decision**: Áp dụng hàm tính động `_compute_financial_summary(order, effective_status, today_hcm)` ngay trong `ServiceOrderService`:
  - `base_locked_amount_vnd = int(order.locked_amount_vnd)` (làm tròn đồng VND, tuyệt đối không dùng `float`).
  - `approved_surcharges_vnd = 0` và `collected_amount_vnd = 0` (tách thành helper riêng sẵn sàng kết nối bảng phụ phí `SAL-08` và khoản thu `FIN` ở giai đoạn kế tiếp).
  - Nếu `effective_status == 'CANCELLED'`: `total_receivable_vnd = 0`, `remaining_amount_vnd = 0`, `payment_status = 'NOT_APPLICABLE'`, `is_payment_overdue = False` (`BR-13` / SRS 4.3).
  - Nếu đơn chưa hủy: `total_receivable_vnd = base_locked_amount_vnd + approved_surcharges_vnd`, `remaining_amount_vnd = max(0, total_receivable_vnd - collected_amount_vnd)`, `payment_status = 'UNPAID' | 'PARTIALLY_PAID' | 'PAID'`, `is_payment_overdue = (today_hcm > order.payment_due_date and remaining_amount_vnd > 0)`.
- **Rationale**: Tuân thủ chính xác `BR-13` và SRS Mục 4.3, sẵn sàng mở rộng không cần sửa cấu trúc DTO khi triển khai `SAL-08` và `FIN`.

## 3. Nhật Ký Liên Hệ (`TPL-SAL-002`), Chống Sửa Trường Cấm & Optimistic Locking (SRS Mục 5)

- **Decision**:
  - Thêm cột `contact_notes`, `contact_updated_by_username`, `contact_updated_at` trên `service_orders` (kèm auto-migration an toàn trong `src/main.py`) và bảng bất biến `service_order_contact_notes` lưu toàn bộ các lần cập nhật liên hệ/đề nghị phối hợp (`contact_channel`, `entry_type`: `'CONTACT_NOTE' | 'CHANGE_COORDINATION'`, `content`, `reason`, `impact_summary`, `previous_note_snapshot`, `actual_contact_at`, `actor_user_id`, `actor_username`, `created_at`).
  - Khóa cập nhật theo phiên bản (`WHERE id = :id AND version = :expected_version`): mọi thao tác lưu khi `order.version` đã thay đổi đều trả `409 Conflict` (`ConcurrencyConflictError`), không ghi đè âm thầm.
  - Rà soát từ chối tường minh mọi trường bị cấm trên API và form POST (`status`, `operational_status`, `locked_amount_vnd`, `payment_due_date`, `scope_summary`, `conditions`, `assigned_truck_id`, `assigned_driver_id`, `collected_amount_vnd`, `approved_surcharges_vnd`, `service_type`, `lines`) với HTTP `400 Bad Request` (`BusinessRuleViolationError`).
- **Rationale**: Đáp ứng đồng thời `SAL-07` ("SAL được sửa ghi chú liên hệ, không tự sửa trạng thái giao nhận, khoản thu hoặc giá đã chốt"), `TPL-SAL-002`, `BR-17` và `SRS Mục 5`.
