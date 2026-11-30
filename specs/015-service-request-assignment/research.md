# Technical Research: Phân Công Phụ Trách và Nhật Ký Trao Đổi Yêu Cầu Dịch Vụ (SAL-03)

**Feature**: `015-service-request-assignment`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/015-service-request-assignment/spec.md)

## 1. Kiến Trúc Mô Hình Nhật Ký Trao Đổi & Đính Chính (`TPL-SAL-002`)

- **Decision**: Tạo hai bảng chuyên biệt mới cho `SAL-03` là `ServiceRequestAssignmentLog` (`service_request_assignment_logs`) và `ServiceRequestCommunicationLog` (`service_request_communications`), đồng thời giữ nguyên 100% dữ liệu bảng `service_request_clarifications` và `service_request_audit_logs` của `SAL-02` và gộp lịch sử phân công vào dòng thời gian kiểm toán `BR-17` khi hiển thị chi tiết.
- **Rationale**:
  - Tách riêng `ServiceRequestCommunicationLog` cho phép thiết kế đầy đủ các cột đặc thù của `SAL-03`: `entry_type` (`COMMUNICATION` | `AMENDMENT`), self-FK `parent_log_id` trỏ tới bản ghi gốc khi đính chính, `actual_contact_at` (thời gian liên hệ thực tế tách biệt hoàn toàn với `created_at` lưu thời điểm ghi nhận hệ thống theo SRS Mục 5), `next_action`, `next_follow_up_at`, và `amendment_reason`.
  - Tạo mới hai bảng qua `Base.metadata.create_all()` tránh việc sửa `CHECK` constraint trên bảng SQLite đang tồn tại (`service_request_audit_logs`) — giúp không phải dùng `DROP TABLE`, tuân thủ tuyệt đối hiến pháp và `AGENTS.md`.
- **Alternatives Considered**:
  - Mở rộng trực tiếp bảng `service_request_clarifications` bằng nhiều `ALTER TABLE` và ghép chung ý nghĩa bản làm rõ trường dịch vụ (`SAL-02`) với nhật ký chăm sóc khách hàng/đính chính (`SAL-03`): bị từ chối vì `SAL-02` và `SAL-03` có ràng buộc kiểm tra khác nhau (`actual_contact_at` vs `supplemental_details_json` dùng để tính `effective_service_details`) và `CHECK` constraint trên `service_request_audit_logs` sẽ cản trở trên DB đã có sẵn.

## 2. Cơ Chế Kiểm Soát Nhân Sự Phụ Trách Hợp Lệ (`ACTIVE` + Vai Trò `SAL`)

- **Decision**: Bổ sung phương thức truy vấn tại `UserRepository` (`list_active_by_role`, `get_active_by_id_and_role`) để chỉ trả về danh sách và xác nhận tài khoản có `User.is_active == True` và `User.role == 'SAL'`.
- **Rationale**:
  - Tuân thủ đúng SRS Mục 2 ("`MGR` không thay thế `SAL` nếu chưa được gán vai trò `SAL`") và tiêu chí `SAL-03`: không cho phép gán nhân sự `MGR`, `DSP`, `ADM` hay tài khoản đã bị vô hiệu hóa (`is_active == False`).
  - Bảo đảm lịch sử phân công cũ (`previous_assignee_username`, `new_assignee_username`) và tên người tạo trong `ServiceRequestCommunicationLog` luôn được lưu dạng chuỗi tại thời điểm phát sinh (`actor_username`) để nếu nhân sự đó về sau ngừng hoạt động (`is_active=False`) thì lịch sử vẫn hiển thị nguyên vẹn theo `BR-16`.
- **Alternatives Considered**:
  - Lưu chỉ mỗi khóa ngoại `assigned_user_id` mà không chụp `username` vào nhật ký phân công: bị từ chối vì nếu tài khoản bị xóa/đổi tên về sau sẽ làm mất ngữ cảnh `BR-17`.

## 3. Xác Thực Thời Gian Liên Hệ Thực Tế & Ghi Nhận Muộn (SRS Mục 5)

- **Decision**: Chuẩn hóa đầu vào `actual_contact_at` (cho phép ISO/datetime-local từ UI theo `Asia/Ho_Chi_Minh` hoặc mặc định là `now(Asia/Ho_Chi_Minh)` nếu bỏ trống). Kiểm tra `actual_contact_at <= now_utc + timedelta(seconds=60)` (chống tương lai), lưu xuống DB ở dạng UTC naive (`actual_contact_at`) tách biệt hoàn toàn với `created_at` (thời điểm ghi nhận vào hệ thống). `next_follow_up_at` (nếu nhập) là hạn nhắc tương lai hoặc bằng thời điểm thực tế (`>= actual_contact_at`).
- **Rationale**:
  - Cho phép dung sai tối đa 60 giây khi mặc định thời gian hiện tại hoặc lệch đồng hồ trình duyệt nhẹ, đồng thời từ chối dứt khoát mọi thời điểm ở tương lai (ví dụ +2 phút trở lên) theo SRS Mục 5.
  - Hỗ trợ đầy đủ kịch bản "ghi nhận muộn": nhân viên gọi khách từ hôm qua hoặc 2 giờ trước vẫn lưu được `actual_contact_at` trong quá khứ, đồng thời cột `created_at` phản ánh chính xác thời điểm nhân viên nhập lên hệ thống.
  - Thứ tự hiển thị nhật ký sắp xếp theo `(actual_contact_at ASC, created_at ASC, id ASC)` để phản ánh đúng dòng thời gian thực tế, đồng thời hiển thị rõ nhãn `Ghi nhận bổ sung/đính chính` gắn liên kết bản gốc.
- **Alternatives Considered**:
  - Chỉ lưu một cột `created_at`: bị từ chối vì vi phạm quy tắc SRS Mục 5 ("ghi nhận muộn được phép, lưu riêng thời gian nhập").

## 4. Khóa Lạc Quan (Optimistic Concurrency) Khi Phân Công & Bất Biến Dữ Liệu

- **Decision**:
  - Thao tác gán / điều chuyển `assigned_user_id` dùng `ServiceRequestRepository.update_with_version_lock(req.id, version, update_vals)` để tăng `ServiceRequest.version` nguyên tử; nếu `rowcount == 0` -> raise `ConcurrencyConflictError` (HTTP `409 Conflict`).
  - Thao tác `add_communication` và `add_amendment` kiểm tra `req.status not in {'CONFIRMED', 'CLOSED_LOST'}` và chỉ thực hiện `INSERT` vào `service_request_communications` (append-only, không mở endpoint `PUT`/`PATCH`/`DELETE` cho communication log).
- **Rationale**:
  - Giải quyết trực tiếp tình huống hai `SAL` đồng thời nhận cùng một yêu cầu chưa phân công: người thứ hai nhận ngay thông báo xung đột phiên bản (`409`) thay vì ghi đè âm thầm (SRS Mục 5).
  - Bỏ hoàn toàn mọi router `PUT`/`PATCH`/`DELETE` trên `ServiceRequestCommunicationLog` giúp bảo đảm bất biến ở tầng API, Service và Repository.

## 5. Bộ Lọc Hộp Yêu Cầu & Cách Ly `PUB-04` (`BR-18`)

- **Decision**:
  - Sửa nhãn checkbox trong [inbox.html](file:///d:/PPA.MP08_GROUP3/src/templates/sales/requests/inbox.html) từ `Chưa gắn KH` thành `Chưa có người phụ trách` (vì `ServiceRequestRepository.list_inbox_paginated` vốn đang lọc `assigned_user_id IS NULL`) và bổ sung dropdown lọc theo danh sách nhân sự `SAL` đang `ACTIVE` (`assigned_user_id`).
  - Không thay đổi bất kỳ projection nào của `ProgressLookupService` ([progress_lookup_service.py](file:///d:/PPA.MP08_GROUP3/src/services/progress_lookup_service.py)); bổ sung test tích hợp khẳng định `PUB-04` không bao giờ chứa `assigned_user`, `communication_logs`, `next_action` hay `amendment_reason` (`BR-18`).
- **Rationale**:
  - Tận dụng chính xác truy vấn SQLAlchemy đã có sẵn trong `ServiceRequestRepository`, khắc phục điểm lệch UI nhỏ từ `SAL-02` để hộp tiếp nhận hoạt động đồng bộ giữa `SAL-02` và `SAL-03`.
