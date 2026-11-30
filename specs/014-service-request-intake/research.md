# Research & Architectural Decisions: Sales Service Request Intake & Clarification (SAL-02)

**Feature**: `014-service-request-intake` (`SAL-02`)  
**Date**: 2026-11-28

## 1. Bảo toàn Dữ liệu Gốc `WEBSITE` & Lưu Làm rõ Bổ sung (`TPL-SAL-002`, `BR-17`)

- **Decision**: Giữ nguyên bất biến các cột gốc của `ServiceRequest` (`customer_name`, `contact_name`, `phone_raw`, `phone_normalized`, `email`, `notes`, `service_details_json`, `request_lot_lines`) sau khi tạo. Mọi thông tin trao đổi, xác nhận hoặc bổ sung chi tiết dịch vụ của `SAL` được ghi vào bảng mới `service_request_clarifications` (`ServiceRequestClarification`: `contact_channel`, `summary`, `supplemental_details_json`, `actor_user_id`, `actor_username`, `created_at`). Khi kiểm tra đủ điều kiện sang `QUOTING`, service kết hợp lớp chi tiết gốc với bản bổ sung mới nhất mà không ghi đè cột gốc.
- **Rationale**: Tuân thủ đúng tiêu chí `SAL-02` (*"Yêu cầu website giữ nguyên thông tin khách gửi ban đầu; thông tin làm rõ được lưu bổ sung với người/thời gian, không ghi đè mất nguồn gốc"*) và `TPL-SAL-002`.

## 2. Tạo Yêu cầu Nội bộ `INTERNAL` Tái sử dụng Logic Kiểm tra `PUB-02` (`BR-02`, `BR-10`, `NFR-12`)

- **Decision**: Mở rộng `ServiceRequest` với `assigned_user_id`, `linked_from_request_id` (liên kết `BR-02` khi đóng yêu cầu cũ để đổi loại dịch vụ), `closed_reason` (`CLOSED_LOST`), `version` (optimistic locking). Tái sử dụng bộ chuẩn hóa/kiểm tra `ServiceRequestService._validate_and_prepare` cho tạo mới `INTERNAL` (`source='INTERNAL'`, tự cấp mã `REQ-...`, tự tạo `submission_key` nếu chưa truyền), đồng thời cho phép gắn sẵn `customer_id` nếu khách hàng đang `ACTIVE` (`SAL-01`) và tự động cấp token 192-bit qua `LookupTokenService.issue_initial_token()`.
- **Rationale**: Tránh trùng lặp code validation giữa `PUB-02` và `SAL-02`, bảo đảm 100% quy tắc `BR-02`, `BR-10`, `Asia/Ho_Chi_Minh` và `NFR-12` XSS được áp dụng đồng nhất.

## 3. Máy Trạng thái Yêu cầu Mục 4.1 `SRS tổng thể` & Kiểm soát `QUOTING`

- **Decision**: Khóa cứng ma trận chuyển đổi trạng thái trong `ServiceRequestIntakeService.transition_status`:
  - `NEW` ➔ `CLARIFYING` | `CLOSED_LOST`
  - `CLARIFYING` ➔ `QUOTING` | `CLOSED_LOST`
  - `QUOTING` ➔ `CLARIFYING` | `CLOSED_LOST`
  - `CONFIRMED` & `CLOSED_LOST`: trạng thái khóa (không cho hạ cấp hoặc mở lại).
  - Ràng buộc bổ sung:
    - Chuyển sang `QUOTING` BẮT BUỘC phải có `ServiceRequest.customer_id` trỏ tới `Customer` đang `ACTIVE` (`SAL-01`) và chi tiết dịch vụ hợp nhất đủ mọi trường bắt buộc.
    - Chuyển sang `CLOSED_LOST` BẮT BUỘC nhập `reason` (`3–500` ký tự), lưu vào `closed_reason` và `ServiceRequestAuditLog` (`BR-17`), không xóa cứng (`BR-16`).
    - Cập nhật/chuyển trạng thái dùng optimistic version check (`WHERE id = :id AND version = :v`) tránh ghi đè đồng thời (`409 CONCURRENCY_CONFLICT`).

## 4. Xác minh Thủ công & Cấp lại Token Trong Luồng `SAL-02` (`NFR-03`, `NFR-08`)

- **Decision**: Mở rộng `LookupTokenAuditLog` thêm cột nullable `verification_method VARCHAR(200)` (migration SQLite an toàn trong `src/main.py`) và bổ sung endpoint `POST /api/v1/sales/intake/requests/{request_code}/token/reissue` + SSR `POST /sales/requests/{request_code}/token/reissue-verified` yêu cầu bắt buộc `verification_method` (`3–200` ký tự) và `reason` (`3–500` ký tự). Thao tác thu hồi ngay toàn bộ token `ACTIVE` cũ, sinh token 192-bit mới hiển thị một lần trên response/template, ghi cả `LookupTokenAuditLog` và `ServiceRequestAuditLog(action='TOKEN_REISSUED')`, tuyệt đối không log token bản rõ hay hash (`NFR-08`). Giữ nguyên route PUB-03 `/api/v1/sales/requests/{request_code}/token/*` tương thích 100% với bộ test hiện hữu.
- **Rationale**: Đáp ứng đầy đủ tiêu chí mới của `SAL-02` về ghi nhận cách xác minh thủ công mà không phá vỡ hợp đồng đã kiểm thử của `PUB-03`.

## 5. Phân quyền `SAL` Thao tác / `MGR` Chỉ đọc (`NFR-01`) & Bảo mật `PUB-04` (`BR-18`)

- **Decision**:
  - Đọc (`GET /sales/requests`, `GET /sales/requests/{code}`, `GET /api/v1/sales/intake/requests*`): `require_role([SAL, MGR])`.
  - Ghi (tạo `INTERNAL`, gắn `Customer`, thêm `Clarification`, chuyển trạng thái, cấp lại token): `require_role([SAL])`.
  - `DSP`, `ADM`, `GST` bị chặn `401`/`303`/`403`.
  - `ProgressLookupService` (`PUB-04`) không đọc `ServiceRequestClarification`, `ServiceRequestAuditLog`, `closed_reason`, hay `verification_method`, bảo toàn tuyệt đối `BR-18`.
