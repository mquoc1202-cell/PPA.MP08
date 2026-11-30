# Research & Architectural Decisions: Customer Profile Management (SAL-01)

**Feature**: `013-customer-profile-management` (`SAL-01`)  
**Date**: 2026-11-28

## 1. Chuẩn hóa Số Điện Thoại & Phát hiện Trùng lặp Không Tự Gộp (`SAL-01`, `Mục 5 SRS`)

- **Decision**: Chuẩn hóa số điện thoại bằng `ServiceRequestService.normalize_phone()` (`+` đầu tùy chọn và `8–15` chữ số), đồng thời tính tập khóa đối chiếu `phone_match_candidates(normalized)` quy đổi tương đương giữa dạng `0xxxxxxxxx` và `+84xxxxxxxxx`/`84xxxxxxxxx`. Email được chuẩn hóa `strip().lower()`. Khi tạo mới hoặc cập nhật gây trùng SĐT hoặc email khác rỗng với bất kỳ hồ sơ nào (trừ chính ID đang sửa):
  - Nếu chưa có `confirm_separate_creation=True`: dừng thao tác, trả cảnh báo `DUPLICATE_CUSTOMER_DETECTED` (`HTTP 409`) kèm danh sách hồ sơ nghi trùng để `SAL` chọn dùng lại hoặc xác nhận tạo riêng.
  - Nếu `confirm_separate_creation=True`: bắt buộc `separate_creation_reason` (3–500 ký tự, khử HTML/script `NFR-12`), sau đó cấp mã khách hàng mới độc lập (`CUS-...`) và ghi nhận lý do vào `CustomerAuditLog` (`CREATED_SEPARATE_OVERRIDE` / `UPDATED_SEPARATE_OVERRIDE`).
- **Rationale**: Tuân thủ tuyệt đối quy ước *"Không coi việc khớp điện thoại là đủ để tự gộp khách hàng"* (`00_Overall_SRS.pdf`) và tiêu chí chấp nhận của `SAL-01`. Tách biệt kiểm tra tương đương `0`/`+84` giúp không bỏ lỡ cảnh báo khi nhân viên nhập `0912345678` trong khi hồ sơ cũ lưu `+84912345678`.
- **Alternatives considered**: Dùng `UNIQUE(phone_normalized)` trên bảng `customers` — bị loại vì hai đơn vị/chi nhánh hợp lệ có thể dùng chung số hotline khi được nhân viên xác nhận lý do tạo riêng.

## 2. Bảo toàn Snapshot Đơn Đã Chốt & Chặn Tạo Đơn cho Khách Hàng `INACTIVE` (`BR-16`, `SAL-01`)

- **Decision**:
  1. Gắn `ServiceRequest.customer_id` (`ForeignKey("customers.id", ondelete="SET NULL")`, nullable, indexed) để tra cứu các yêu cầu thuộc khách hàng mà không ghi đè dữ liệu gốc khách gửi từ `WEBSITE`.
  2. Tạo bảng `order_customer_snapshots` (`OrderCustomerSnapshot`: `id`, `customer_id`, `service_request_id`, `order_code` `UNIQUE`, `service_type`, `order_status`, `snapshot_customer_code`, `snapshot_customer_type`, `snapshot_customer_name`, `snapshot_contact_name`, `snapshot_phone`, `snapshot_email`, `snapshot_address`, `created_at`). Hàm `CustomerService.create_order_snapshot_guard()` bắt buộc kiểm tra `Customer.status == 'ACTIVE'` trước khi phát sinh bản ghi đơn/snapshot mới (`FR-006`).
  3. Khi `Customer` bị cập nhật tên/người liên hệ/SĐT/email/địa chỉ, chỉ bảng `customers` thay đổi; `OrderCustomerSnapshot` và thông tin ban đầu trên `ServiceRequest` (`PUB-02`) hoàn toàn bất biến.
- **Rationale**: Đáp ứng nguyên văn tiêu chí `SAL-01`: *"Sửa thông tin khách không âm thầm thay snapshot của đơn đã chốt"* và *"không tạo đơn mới cho hồ sơ ngừng hoạt động"*, đồng thời sẵn sàng cho module lập báo giá/tạo đơn `SAL-04`–`SAL-06`.

## 3. Kiểm soát Xung đột Cập nhật Đồng thời (Optimistic Locking — `Mục 5 SRS`)

- **Decision**: Thêm cột `version` (`Integer`, `NOT NULL`, `DEFAULT 1`) trên `Customer`. Mọi biểu mẫu chỉnh sửa và payload `PUT` đều gửi kèm `version`. Ở tầng Repository, thực thi `UPDATE customers SET ..., version = version + 1 WHERE id = :id AND version = :expected_version`. Nếu `rowcount == 0` khi `id` vẫn tồn tại, ném `ConcurrencyConflictError` (`HTTP 409 Conflict` / SSR cảnh báo `409` yêu cầu tải lại hồ sơ mới nhất).
- **Rationale**: Tuân thủ đúng quy ước kiểm tra mục 5 SRS (*"Khi hai người cập nhật cùng hồ sơ đã thay đổi, người lưu sau nhận thông báo tải lại hoặc giải quyết xung đột; không âm thầm ghi đè"*).

## 4. Phân quyền `SAL` Thao tác / `MGR` Chỉ đọc (`NFR-01`) & Bảo mật `BR-18`

- **Decision**:
  - Đọc (`GET /sales/customers`, `GET /sales/customers/{id}`, `GET /api/v1/sales/customers*`): `require_role([UserRole.SAL.value, UserRole.MGR.value])`.
  - Tạo/Sửa/Đổi trạng thái (`POST`/`PUT`/`PATCH` trên `/sales/customers*` và `/api/v1/sales/customers*`): `require_role([UserRole.SAL.value])`.
  - `DSP`, `ADM`, và khách vãng lai bị từ chối ở backend (`401`/`303`/`403`).
  - Giao diện công khai (`PUB-01`–`PUB-04`) tuyệt đối không truy vấn hay trả `Customer`, `CustomerAuditLog`, hay `OrderCustomerSnapshot` (`BR-18`).

## 5. Nhật ký Kiểm toán Bất biến (`CustomerAuditLog`, `BR-17`) & Không Xóa cứng (`BR-16`)

- **Decision**: Không cung cấp thao tác `DELETE` hồ sơ khách hàng; thay thế bằng chuyển đổi `ACTIVE` ⇄ `INACTIVE` bắt buộc lý do (`3–500` ký tự). Mọi thay đổi (`CREATED`, `CREATED_SEPARATE_OVERRIDE`, `UPDATED`, `UPDATED_SEPARATE_OVERRIDE`, `DEACTIVATED`, `REACTIVATED`) ghi đồng thời vào `customer_audit_logs` trong cùng transaction ACID với bảng `customers`, lưu `actor_user_id`, `actor_username`, `previous_status`, `new_status`, `reason`, tóm tắt thay đổi và thời điểm `Asia/Ho_Chi_Minh`.
