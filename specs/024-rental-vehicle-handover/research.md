# Technical Research: Lập Biên Bản Bàn Giao Xe (RNT-03)

**Feature**: `024-rental-vehicle-handover` | **Date**: 2026-11-28

## 1. Mô hình lưu trữ biên bản bàn giao & bất biến dữ liệu (`FR-005`, `FR-010`, `FR-011`)

* **Decision**: Lưu dữ liệu cốt lõi của lần bàn giao (`actual_handover_at`, `handover_recorded_at`, `handover_by_*`, `handover_receiver_name`, `handover_receiver_phone`, `handover_odometer_km`, `handover_body_condition`, `handover_fuel_level`, `handover_accessories`, `handover_idempotency_key`, `identity_verification_*`) trên `RentalRecord`, lưu tệp bằng chứng trong bảng `rental_evidences` (`RentalEvidence`) và lưu ghi chú bổ sung sau xác nhận trong bảng `rental_handover_notes` (`RentalHandoverNote`).
* **Rationale**:
  1. `04_Vehicle_Rental.pdf` quy định `1 đơn thuê = 1 RentalRecord = 1 xe`; `RNT-04` (nhận lại xe) cần đối chiếu trực tiếp `handover_odometer_km`, `actual_handover_at` và tình trạng lúc giao mà không ghi đè dữ liệu phần bàn giao (`TPL-RNT-001`).
  2. Tách `RentalHandoverNote` thành bảng con `append-only` tách biệt hoàn toàn khỏi các cột gốc của `RentalRecord` và `RentalEvidence` giúp tính bất biến được thực thi ở cả tầng schema lẫn service (mọi UPDATE vào `RentalRecord` từ `RNT-03` đều có điều kiện `status = 'RESERVED'`).
  3. Dùng bảng `rental_handover_notes` thay vì nới lỏng `CHECK` constraint trên `rental_audit_logs` tránh rủi ro xung đột nâng cấp DB SQLite hiện có (do SQLite không hỗ trợ `ALTER TABLE ... ALTER CONSTRAINT`).
* **Alternatives considered**: Tạo thêm bảng `rental_handover_protocols` 1-1 riêng. Bị loại vì làm tăng JOIN không cần thiết khi `RentalRecord` vốn đã là root aggregate 1-1 theo `RNT-01`–`RNT-05` và sẽ cần truy vấn thẳng `actual_handover_at`/`handover_odometer_km` ở `RNT-04`/`BR-09`.

## 2. Xác thực tệp đính kèm chuẩn `NFR-07` (PDF/JPG/PNG, tối đa 5 MB)

* **Decision**: Kiểm tra tất cả tệp tải lên **trước khi chạm vào DB transaction hoặc ghi xuống ổ đĩa**:
  * Yêu cầu ít nhất `1` tệp cho mỗi lượt xác nhận bàn giao (`files` non-empty).
  * Dung lượng từng tệp: `1 byte <= len(content) <= 5 * 1024 * 1024` (`5 MB` theo `NFR-07` — lưu ý `DeliveryService` cũ dùng 10 MB nên `RNT-03` dùng đúng chuẩn SRS 5 MB như `QuoteService`).
  * Định dạng & Magic Bytes (`ALLOWED_EVIDENCE_SIGNATURES`):
    * `.pdf`: `application/pdf`, bắt đầu bằng `b"%PDF"`
    * `.jpg` / `.jpeg`: `image/jpeg`, bắt đầu bằng `b"\xff\xd8\xff"`
    * `.png`: `image/png`, bắt đầu bằng `b"\x89PNG\r\n\x1a\n"`
  * Lưu trữ: `src/static/uploads/rental_evidence/{rental_code}/{uuid4().hex}{ext}` (loại bỏ ký tự nguy hiểm trên `file_name` gốc, tên vật lý trên đĩa không chứa input người dùng và không có quyền thực thi).
  * Tải tệp (`download`): Qua route xác thực (`DSP`, `SAL`, `MGR` được xem; không phục vụ link trực tiếp nếu chưa đăng nhập; với tệp đánh dấu `is_identity_copy=True` kiểm tra thêm `retention_expires_at` chưa hết hạn và giới hạn vai trò `DSP`/`MGR`).
* **Rationale**: Tránh ghi tệp rác ra đĩa khi có lỗi validation/conflict và ngăn giả mạo phần mở rộng tệp thực thi `.exe`/`.html`.

## 3. Chính sách giấy tờ định danh khách hàng (`FR-007`)

* **Decision**: Mặc định form bàn giao không hiển thị/không yêu cầu upload bản sao CCCD/CMND/GPLX (`identity_verification_required = False`). Nếu hợp đồng/quy trình đặc thù có bật cờ yêu cầu xác minh định danh (`identity_verification_required = True`), hệ thống mới chấp nhận tệp xác minh kèm ghi chú `identity_verification_note` và thiết lập bắt buộc hạn lưu trữ `identity_doc_retention_until` (mặc định tối đa theo cấu hình phê duyệt, ví dụ `+90 ngày` sau ngày kết thúc kỳ thuê dự kiến hoặc do người dùng chỉ định trong giới hạn hợp lệ) và chặn đính kèm bản sao giấy tờ định danh khi cờ xác minh chưa bật.
* **Rationale**: Tuân thủ đúng chữ văn bản đặc tả `RNT-03`: *"Không lưu bản sao giấy tờ định danh nếu hợp đồng và quy trình xác minh không yêu cầu; khi cần lưu phải áp dụng quyền và thời hạn lưu trữ đã phê duyệt"*.

## 4. Kiến trúc đồng thời, sẵn sàng thực tế (`BR-09`), khóa khung giờ & gửi lặp an toàn (`NFR-05`)

* **Decision**:
  1. Toàn bộ thao tác `confirm_handover` lấy `_RESERVATION_LOCK` (cùng lock process-level dùng bởi `RNT-01` và `RNT-02` trong `src/services/rental_reservation_service.py`) và chạy `self.db.expire_all()` đầu khóa để đọc trạng thái mới nhất từ SQLite.
  2. **Kiểm tra lặp thao tác (Idempotency)**: Nếu `rental.status == 'HANDED_OVER'` và `idempotency_key` gửi lên khớp `rental.handover_idempotency_key` (non-empty), trả về `RentalDetail(..., idempotent_replay=True)` mà không tạo file mới hay báo lỗi giả.
  3. **Kiểm tra trạng thái & phiên bản**: Bắt buộc `order.status == 'CONFIRMED'` và `rental.status == 'RESERVED'`; đối chiếu `rental.version == payload.version` (lệch trả `409 Conflict`).
  4. **Kiểm tra khung thời gian giữ xe**: Quy đổi `actual_handover_at` (mặc định nhận theo múi giờ `Asia/Ho_Chi_Minh` khi client gửi chuỗi không kèm tz) về UTC naive; chặn nếu `actual_handover_utc > now_utc + timedelta(seconds=60)` (ở tương lai) hoặc `actual_handover_utc < rental.reserved_start_time` hoặc `actual_handover_utc >= rental.reserved_end_time` (ngoài khung lịch đã giữ -> báo `400 BusinessRuleViolationError` hướng dẫn dùng `RNT-02` điều chỉnh lịch hợp lệ trước).
  5. **Kiểm tra sẵn sàng xe (`BR-08` & `BR-09`)**:
     * Xe gắn (`assigned_truck`) phải tồn tại và `status == 'ACTIVE'`.
     * Không tồn tại `ResourceBooking` đang `IN_PROGRESS` hoặc hồ sơ chưa giải phóng khác (`exclude_reference_code=rental.rental_code`) qua `booking_repo.get_unreleased_blocking_bookings(...)`.
     * Không tồn tại hồ sơ thuê khác đang `HANDED_OVER` dùng chung `assigned_truck_id` (`rental_repo.has_active_handover_for_truck(...)`).
     * Không tồn tại `ResourceBooking` `CONFIRMED` của đơn khác cắt vào khung giữ chỗ hiện tại.
  6. **Cập nhật nguyên tử**: Lưu tệp ra đĩa sau khi toàn bộ check logic PASS -> trong SQLAlchemy transaction thực hiện `confirm_handover_with_version_lock(...)`, `booking_repo.transition_bookings_status_inline(rental.rental_code, CONFIRMED -> IN_PROGRESS)`, `rental_repo.sync_order_status_and_operational(rental.id, 'IN_PROGRESS', 'HANDED_OVER')`, `add_evidence(...)`, `add_audit_log(HANDED_OVER)` -> `commit()`. Nếu DB lỗi bất ngờ -> `rollback()` và xóa tệp mới ghi dở để tránh tệp mồ côi.

## 5. Bảo mật tra cứu công khai `PUB-04` (`BR-18`)

* **Decision**: Kiểm tra `ProgressLookupService._build_timeline_and_status()` để khi một `ServiceOrder` loại `RENTAL` chuyển sang `IN_PROGRESS` / `HANDED_OVER`, khách tra cứu bằng `order_code` + `lookup_token` chỉ thấy trạng thái công khai (`"Đang thực hiện"`) và mốc thời gian giao xe công khai (`RENTAL_HANDED_OVER` chỉ gồm `actual_handover_at` và câu mô tả chung `"Xe thuê đã được bàn giao theo hợp đồng."`), tuyệt đối không đính kèm `handover_receiver_name`, `handover_by_username`, `handover_odometer_km`, tình trạng thân xe, nhiên liệu, phụ kiện, biển số xe, đường dẫn tệp hay ghi chú bổ sung.
* **Rationale**: Đáp ứng triệt để `BR-18` và mục 6 của `RNT-03`.
