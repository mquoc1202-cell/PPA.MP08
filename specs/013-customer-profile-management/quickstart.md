# Quickstart Validation Guide: Customer Profile Management (SAL-01)

**Feature**: `013-customer-profile-management` (`SAL-01`)

## Prerequisites

- Python 3.11+ environment with dependencies installed.
- Auth (`UserRole.SAL`, `UserRole.MGR`, `UserRole.DSP`, `UserRole.ADM`) and `ServiceRequest` (`PUB-02`) active.

## Validation Scenarios

1. **Scenario 1 — Tạo, tìm kiếm & kiểm soát xung đột phiên bản (`US1`, `BR-01`)**:
   - Đăng nhập `sal_test`; tạo hồ sơ khách hàng doanh nghiệp `Công ty Logistics Phương Đông`.
   - Kiểm tra hệ thống cấp mã `CUS-...`, `status=ACTIVE`, `version=1`, hiển thị ngay trên danh sách tìm kiếm theo tên/mã/SĐT.
   - Mở 2 thao tác cập nhật với cùng `version=1`: lưu lần 1 thành công (`version=2`); lưu lần 2 vẫn gửi `version=1` -> bị từ chối `409 CONCURRENCY_CONFLICT` không ghi đè âm thầm.
2. **Scenario 2 — Cảnh báo trùng SĐT/email & Chống tự gộp (`US2`)**:
   - Tạo khách hàng A với SĐT `0912345678` và email `contact@company-a.vn`.
   - Thử tạo khách hàng B với SĐT `+84 912-345-678` (chưa xác nhận tạo riêng) -> nhận `409 DUPLICATE_CUSTOMER_DETECTED` hiển thị khách hàng A; **0 hồ sơ mới được tạo và không tự gộp**.
   - Xác nhận `confirm_separate_creation=True` nhưng thiếu lý do -> `400`.
   - Nhập lý do `"Chi nhánh miền Nam dùng chung tổng đài công ty mẹ"` -> tạo thành công khách hàng B với `customer_code` riêng và ghi audit `CREATED_SEPARATE_OVERRIDE`.
3. **Scenario 3 — Ngừng hoạt động không xóa lịch sử, chặn tạo đơn mới & bảo toàn snapshot (`US3`, `BR-16`)**:
   - Gắn 1 `ServiceRequest` (`WEBSITE`) và 1 `OrderCustomerSnapshot` (`ORD-TEST-001`) cho khách hàng A.
   - Sửa tên/SĐT/địa chỉ của khách hàng A -> kiểm tra `OrderCustomerSnapshot` và thông tin ban đầu trên `ServiceRequest` giữ nguyên 100% giá trị cũ.
   - Chuyển khách hàng A sang `INACTIVE` với lý do -> kiểm tra yêu cầu/đơn lịch sử vẫn xem được; gọi kiểm tra tạo đơn/snapshot mới cho khách hàng A `INACTIVE` bị chặn (`BusinessRuleViolationError` / `400`).
4. **Scenario 4 — Phân quyền `SAL` vs `MGR` (read-only) vs `DSP`/`ADM` & Lịch sử `BR-17` (`US4`, `NFR-01`, `BR-18`)**:
   - `MGR` xem danh sách/chi tiết khách hàng + yêu cầu/đơn liên quan + audit `BR-17` (`200 OK`), nhưng bị `403` khi `POST`/`PUT`/`PATCH`.
   - `DSP` & `ADM` bị `403` ở cả đọc và ghi khách hàng; `PUB-04` không rò rỉ dữ liệu khách hàng.

## Automated Verification Command

```powershell
pytest tests/unit/test_customer_service.py tests/contract/test_sales_customer_api.py tests/integration/test_sales_customer_management.py -v
pytest tests/ -q
```
