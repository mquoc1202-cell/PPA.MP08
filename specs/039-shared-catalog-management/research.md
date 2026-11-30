# Research: Quản lý danh mục dùng chung (ADM-03)

## 1. Thiết kế mô hình danh mục thống nhất
- **Decision**: Sử dụng bảng `shared_catalog_items` (chứa `category`, `code`, `name`, `description`, `status`, `is_system_locked`, `updated_at`) cho 3 nhóm (`SERVICE_TYPE`, `VEHICLE_TYPE`, `CARGO_UNIT`), bảng `shared_facility_configs` cho thông tin kho trung chuyển/liên hệ dùng chung, và `catalog_audit_logs` cho nhật ký kiểm toán `BR-17`.
- **Rationale**: Gom 3 danh mục có cấu trúc đồng nhất vào một bảng có ràng buộc `UNIQUE(category, code)` giúp tái sử dụng repository, service, validation và UI thống nhất, tránh tạo 3 bộ CRUD trùng lặp.
- **Alternatives considered**: Tạo 3 bảng riêng `service_types`, `vehicle_types`, `cargo_units` (bị loại vì gây trùng lặp code mà không mang lại lợi ích nghiệp vụ thêm).

## 2. Chống đổi ý nghĩa đơn vị đếm hàng đã giao dịch
- **Decision**: Trước khi cho phép đổi `name` của một mục thuộc `CARGO_UNIT`, kiểm tra xem `code` hoặc `name` hiện tại của đơn vị đó đã xuất hiện trong các dòng hàng lịch sử (`warehouse_lot_lines`, `warehouse_inbound_receipt_lines`, `warehouse_outbound_receipt_lines`, `request_lot_lines`) hay chưa. Nếu đã có phát sinh giao dịch, chặn đổi `name` với HTTP `409 Conflict` và hướng dẫn tạo mã mới. Luôn khóa không cho sửa `code` của mọi danh mục sau khi tạo (`BR-01`).
- **Rationale**: Đáp ứng tiêu chí chấp nhận ADM-03: *"Không đổi ý nghĩa đơn vị của dòng hàng đã giao dịch bằng cách sửa tên/mã danh mục; cần mã mới cho ý nghĩa mới"*.

## 3. Bảo vệ 3 loại dịch vụ cố định & UAT Readiness
- **Decision**: Seed tự động 3 loại dịch vụ `FREIGHT`, `RENTAL`, `WAREHOUSE` với `is_system_locked=True` và `status="ACTIVE"`. Mọi yêu cầu chuyển sang `INACTIVE` hoặc xóa trên các bản ghi `is_system_locked=True` đều bị từ chối với `409 Conflict`.
- **Rationale**: Đảm bảo cả 3 dịch vụ luôn cấu hình sẵn sàng cho UAT và không bị tắt để né yêu cầu Must.

## 4. Quyền đọc vs quyền ghi
- **Decision**: Chỉ `ADM` được truy cập trang quản trị `/admin/catalogs` và các endpoint ghi (`POST`/`PUT`/`PATCH`). Các endpoint đọc danh mục `ACTIVE` (nếu cần cho dropdown nội bộ) mở cho nhân viên đã đăng nhập (`get_current_user`), còn `GST` bị chặn `401`.
- **Rationale**: Đáp ứng `NFR-01` và tách bạch `ADM-03` khỏi `TRN-01` (`DSP`) và `PUB-05` (`ADM` CMS).
