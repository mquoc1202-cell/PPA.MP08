# Research & Architectural Decisions: Public Service & Order Progress Lookup (PUB-04)

**Feature**: `011-public-progress-lookup` (`PUB-04`)  
**Date**: 2026-11-27

## 1. Liên kết Yêu cầu – Đơn dịch vụ (`BR-05`) & Mốc Vận hành Thực tế (`Trip` / `TripEvent` / `TripIssue`)

- **Decision**: Bổ sung trường liên kết 1-1 tùy chọn trên `ServiceRequest` gồm `order_code` (`VARCHAR(30)`, `NULLABLE`, `UNIQUE`, `INDEX`) và `linked_trip_id` (`INTEGER`, `NULLABLE`, `UNIQUE`, `FOREIGN KEY (trips.id) ON DELETE SET NULL`, `INDEX`), kèm auto-migration an toàn trong `src/main.py` cho SQLite hiện hữu. Khi yêu cầu đã phát sinh đơn (`order_code`), cả `request_code` và `order_code` đều ánh xạ về cùng một `ServiceRequest` và cùng bộ `RequestLookupToken` (`BR-05`).
- **Rationale**: Hệ thống hiện tại đã có `ServiceRequest` (PUB-02), `RequestLookupToken` (PUB-03), và vận hành chuyến hàng `Trip`/`TripEvent`/`TripIssue` (TRN-01..05), trong khi phân hệ Báo giá / Đơn dịch vụ tổng hợp chưa phát triển xong. Cách thiết kế 1-1 trên `ServiceRequest` đảm bảo `PUB-04` hoạt động đầy đủ ngay lập tức với cả 2 khóa tra cứu (`REQ-...` và `ORD-...`), giữ bất biến `1 yêu cầu tối đa 1 đơn` ở tầng DB (`UNIQUE`), và đọc trực tiếp mốc vận hành thực tế từ `TripEvent`/`TripIssue` mà không bịa vị trí GPS giả.
- **Alternatives considered**: Tạo bảng `ServiceOrder` rỗng chưa có nghiệp vụ báo giá — bị loại để tránh dư thừa và xung đột schema với sprint bán hàng sau này (`Spec Constitution Principle V - Simplicity`).

## 2. Cơ chế Xác thực Token, Thu hồi / Hết hiệu lực & Chống Oracle (`NFR-03`)

- **Decision**:
  1. Bổ sung cột `expires_at` (`DateTime`, `NULLABLE`, UTC) trên `RequestLookupToken` (kèm auto-migration SQLite trong `src/main.py`). Token chỉ hợp lệ khi `status == 'ACTIVE'` VÀ (`expires_at IS NULL` HOẶC `utcnow < expires_at`) VÀ `LookupTokenService.verify_token()` khớp bằng so sánh constant-time (`hmac.compare_digest` trên SHA-256 hex digest).
  2. Toàn bộ các lỗi sau phải trả về **cùng một HTTP status `404` và cùng một thông báo chung duy nhất**: mã không tồn tại, token sai, token thuộc hồ sơ khác, token đã `REVOKED`, hoặc token đã quá `expires_at`.
- **Rationale**: Tuân thủ tuyệt đối `PUB-04` ("Given mã/token sai, hết hiệu lực hoặc bị thu hồi, Then trả thông báo chung, không cho biết mã tồn tại hay khách nào sở hữu") và chặn triệt để khả năng phân biệt oracle qua HTTP code hoặc nội dung lỗi.
- **Alternatives considered**: Trả `410 Gone` cho token thu hồi và `404 Not Found` cho mã không tồn tại — bị loại vì vô tình tiết lộ sự tồn tại của mã yêu cầu.

## 3. Giới hạn Thử sai theo IP (`NFR-03`: > 10 lần thất bại / IP trong 15 phút)

- **Decision**: Tạo bảng `lookup_attempt_logs` (`LookupAttemptLog`: `id`, `client_ip` indexed, `attempted_at` UTC indexed) lưu mỗi lần tra cứu thất bại (không khớp mã/token hoặc token thu hồi/hết hạn). Trước khi xác thực tra cứu trên `POST /lookup` hoặc `POST /api/v1/public/lookup`, kiểm tra `count_recent_failures_by_ip(client_ip, since=utcnow - 15m)`; nếu `>= 10` (từ lần thử thứ 11 sau 10 lần sai), trả về `RateLimitExceededError` (`429`) với thông báo chặn tạm chung (`"Bạn đã thử tra cứu quá nhiều lần. Vui lòng thử lại sau 15 phút."`). Cơ chế này **chỉ** áp dụng cho endpoint tra cứu (`POST /lookup` và `POST /api/v1/public/lookup`), không áp dụng trên các route công khai khác (`/`, `/about`, `/services`, `/fleet`, `/warehouse`, `/process`, `/faq`, `/contact`, `/pages/*`, `GET /lookup`).
- **Rationale**: Thống nhất với kiến trúc đếm cửa sổ IP trên SQLAlchemy đã dùng cho PUB-02 (`NFR-12`: 5 yêu cầu/IP/10 phút), đảm bảo bền vững giữa các tiến trình/test isolation và không chặn nhầm người dùng đọc thông tin giới thiệu dịch vụ.
- **Alternatives considered**: Đếm trong RAM (`dict`) — bị loại vì mất trạng thái khi restart và không đồng bộ nhiều worker.

## 4. Cô lập Dữ liệu Công khai `BR-18` & `POL-PUB-002` ở Tầng Service/DTO

- **Decision**: Xây dựng hàm chiếu dữ liệu công khai `ProgressLookupService._to_public_progress_view(...)` trả về Pydantic DTO khép kín `PublicProgressView` chỉ chứa: `request_code`, `order_code`, `service_type`, `service_type_label`, `request_status`, `request_status_label`, `public_status`, `public_status_label`, `public_status_badge`, `has_order`, `submitted_at_display`, `last_updated_at_display`, `milestones: List[PublicMilestoneItem]`, `support_contact`. Tuyệt đối không đưa `customer_name`, `contact_name`, `phone_raw`, `phone_normalized`, `email`, `notes`, `client_ip`, `token_hash`, `Trip.sender_phone`, `Trip.recipient_name`, `Trip.discrepancy_notes`, `Trip.delivery_notes`, `Trip.notes`, `Truck.plate_number`, `Driver`, `TripEvidence`, `TripIssue.description` raw text, `TripIssue.handled_by`, hoặc tên tài khoản nhân viên (`recorded_by_user_id` / `username`) vào JSON hay HTML context.
- **Rationale**: Đáp ứng nguyên văn `BR-18` (*"Khách chỉ xem trạng thái công khai, mốc thời gian, loại dịch vụ và thông tin hỗ trợ. Không lộ ghi chú nội bộ, giá vốn, số dư, dữ liệu khách khác, thông tin tài xế riêng tư hoặc tài liệu bàn giao nội bộ"*) và tiêu chí nghiệm thu PUB-04 (*"không trả trường nội bộ trong response dù UI không hiển thị trường đó"*). Các sự kiện `TripEvent` và `TripIssue` được ánh xạ qua bảng nhãn công khai chuẩn hóa an toàn (`_EVENT_PUBLIC_MAP`) thay vì phản chiếu raw text nội bộ.
- **Alternatives considered**: Trả toàn bộ ORM model hoặc ẩn trường bằng CSS/Jinja2 — bị loại vì vi phạm trực tiếp `BR-18` ở payload JSON và HTML source.

## 5. Bảo mật Đường dẫn, Log (`NFR-03`, `NFR-08`) & Caching

- **Decision**: Sử dụng `POST /lookup` (form body) và `POST /api/v1/public/lookup` (JSON body) — **tuyệt đối không** dùng `GET ?token=...`. Bổ sung `/lookup` và `/api/v1/public/lookup` vào middleware `apply_no_cache_headers` (`Cache-Control: no-cache, no-store, must-revalidate, private`) trong `src/core/security.py`. Không ghi log giá trị `lookup_token`, `token_hash`, hay dữ liệu cá nhân (`logger.info` chỉ ghi `client_ip` dạng kỹ thuật hoặc `request_code` thành công mà không log token). Đầu vào `lookup_code` và `lookup_token` được chuẩn hóa và chặn ký tự script/HTML nguy hiểm (`NFR-12`).
- **Rationale**: Loại bỏ hoàn toàn nguy cơ lộ token trong URL/history/reverse-proxy access log/browser bfcache.

## 6. Dữ liệu Mẫu UAT Tái lập được (`01_Public_Website.pdf` Màn hình & Dữ liệu bàn giao)

- **Decision**: Bổ sung hàm idempotent `seed_public_uat_lookup_samples(db)` trong `src/core/seed.py` (gọi từ `seed_initial_data(db)` khi khởi chạy ứng dụng), tạo 4 hồ sơ đại diện rõ ràng phục vụ UAT mà không làm ảnh hưởng các test hiện hữu vốn tự kiểm soát dữ liệu trên `db_session` sạch:
  1. `REQ-UAT-ACTIVE-001` (`order_code="ORD-UAT-2026-001"`, liên kết `Trip` mẫu có `TripEvent` thực tế & 1 `TripIssue` mở) với token `ACTIVE`.
  2. `REQ-UAT-NEW-002` (chưa phát sinh đơn, `order_code=None`) với token `ACTIVE`.
  3. `REQ-UAT-REVOKED-003` với token đã bị thu hồi (`REVOKED`) + `LookupTokenAuditLog`.
  4. `REQ-UAT-EXPIRED-004` với token hết hiệu lực (`expires_at` trong quá khứ).
- **Rationale**: Đáp ứng trọn vẹn yêu cầu *"Bộ dữ liệu UAT phải có nội dung đủ ba dịch vụ, ít nhất một nội dung nháp và các hồ sơ đại diện cho tra cứu thành công, không tìm thấy và hết hiệu lực"* từ `01_Public_Website.pdf`.
