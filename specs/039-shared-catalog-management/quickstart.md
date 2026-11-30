# Quickstart Validation: Quản lý danh mục dùng chung (ADM-03)

1. Đăng nhập bằng `adm_user` (`ADM`) và mở **Danh Mục Dùng Chung** (`/admin/catalogs`).
2. Kiểm tra 3 loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`) đang `ACTIVE` và nút vô hiệu hóa bị khóa/từ chối (`409`).
3. Thêm mới một loại xe (`VEHICLE_TYPE`, ví dụ `XE_2T`) và một đơn vị đếm hàng (`CARGO_UNIT`, ví dụ `BAO_50KG`).
4. Ngừng dùng (`INACTIVE`) một mục và xác nhận mục đó không còn xuất hiện trong danh sách `ACTIVE`, nhưng vẫn lưu vết lịch sử.
5. Thử sửa tên một `CARGO_UNIT` đã có dòng hàng giao dịch → hệ thống từ chối (`409`).
6. Cập nhật thông tin kho/liên hệ dùng chung và kiểm tra bảng audit `BR-17`.
7. Chạy `pytest tests/unit/test_shared_catalog_service.py tests/contract/test_admin_catalogs_api.py tests/integration/test_admin_catalogs_workflow.py -v`.
