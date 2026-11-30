# Technical Research: Quản Lý Phiên Bản và Phản Hồi Báo Giá (SAL-05)

**Feature**: `017-quote-versioning-feedback`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/017-quote-versioning-feedback/spec.md)

## 1. Kế Thừa Phiên Bản Báo Giá (`revise`) & Khóa Sau `ACCEPTED` (`BR-04`)

- **Decision**: Khai thác trực tiếp cột `parent_quote_id` đã dự phòng sẵn trên model `Quote` ([quote.py](file:///d:/PPA.MP08_GROUP3/src/models/quote.py)) để liên kết bản nháp điều chỉnh (`DRAFT`) với phiên bản trước (`SENT`, `REJECTED` hoặc `EXPIRED`). Nếu yêu cầu dịch vụ đã tồn tại bất kỳ bản báo giá `ACCEPTED` hoặc đã có `order_code`, hệ thống chặn cả tạo bản nháp mới, nhân bản `revise` lẫn phát hành `issue_quote` trên cùng yêu cầu đó (`SAL-05 AC5`).
- **Rationale**:
  - Không phải thêm bảng hay `ALTER TABLE` lên `quotes`; mọi `version_number` của cùng `service_request_id` được truy vấn mạch lạc thành bảng lịch sử phiên bản kèm `parent_quote_code`.
  - Khi nhân bản từ bản nguồn đã hết hạn (`valid_until < today_hcm`), hệ thống tự nâng `valid_until` mặc định lên `today_hcm + 7 ngày` để `SAL` chỉnh sửa và phát hành thuận tiện mà vẫn có thể tự nhập ngày khác.
- **Alternatives Considered**:
  - Cho phép sửa trực tiếp bản `SENT`/`REJECTED`/`EXPIRED` bằng nút edit: bị từ chối vì vi phạm nghiêm trọng SRS Mục 4.1, `TPL-SAL-001` và `SAL-05 AC1`.

## 2. Xác Thực Phản Hồi `ACCEPTED` / `REJECTED` Theo `BR-04` & SRS Mục 5

- **Decision**: Ghi nhận phản hồi vào bảng bất biến riêng `quote_feedbacks` (`QuoteFeedback` quan hệ 1-1 với `Quote`) thông qua `multipart/form-data` trên cả SSR (`/sales/quotes/{quote_code}/feedback`) lẫn REST API (`/api/v1/sales/quotes/{quote_code}/feedback`). Kiểm tra đồng thời tại `QuoteService.record_feedback`:
  1. `Quote.status == 'SENT'` (chặn `DRAFT`, `SUPERSEDED`, `ACCEPTED`, `REJECTED`).
  2. `now(Asia/Ho_Chi_Minh) <= datetime.combine(Quote.valid_until, time(23, 59, 59), tzinfo=HCM_TZ)` (`BR-04`).
  3. `Quote.version == payload.version` (chống gửi 2 lần / 2 người thao tác song song — trả `409 Conflict`).
  4. Yêu cầu chưa có bản `ACCEPTED` hoặc `order_code`; nếu `outcome == 'ACCEPTED'`, kiểm tra lại `Customer.status == 'ACTIVE'`.
  5. `actual_feedback_at` không vượt quá `now_utc + 60s` (`SRS Mục 5`), cho phép ghi nhận muộn và lưu tách biệt với `created_at` (thời điểm nhập hệ thống).
  6. Ít nhất một trong hai: `feedback_content` (`>= 3` ký tự sau `sanitize_plain_text`) hoặc `evidence_file` hợp lệ.
- **Rationale**: Đáp ứng đồng thời `BR-04`, `BR-17`, `NFR-05` và yêu cầu "chặn chấp thuận bản cũ, bản nháp hoặc quá hiệu lực kể cả gọi API trực tiếp".

## 3. Lưu Trữ & Tải Tệp Bằng Chứng An Toàn (`NFR-07`)

- **Decision**: Khác với `DeliveryService` lưu trong `src/static/uploads/`, tệp bằng chứng phản hồi báo giá (`SAL-05`) chứa thông tin thương mại/khách hàng nội bộ cần bảo vệ quyền tải (`NFR-07`: *"tải file nghiệp vụ cần đúng quyền"*). Do đó:
  - Lưu tệp ngoài thư mục `/static` công khai (thư mục cấu hình `QUOTE_FEEDBACK_UPLOAD_DIR`, mặc định `storage/quote_feedback`, hoặc qua biến môi trường trong test `tmp_path`).
  - Kiểm tra cả phần mở rộng (`.pdf`, `.jpg`, `.jpeg`, `.png`), dung lượng (`1 .. 5 * 1024 * 1024` bytes = tối đa 5 MB), và chữ ký magic bytes thực tế (`%PDF-`, `\xff\xd8\xff`, `\x89PNG\r\n\x1a\n`) ở backend để chống đổi đuôi file `.exe`/`.html`.
  - Lưu tên tệp trên đĩa bằng `uuid4().hex + safe_ext` (không lưu trực tiếp tên file do người dùng gửi làm đường dẫn vật lý, chống path traversal `../`).
  - Cung cấp endpoint tải file qua RBAC (`SAL` + `MGR`), trả header `Content-Disposition: attachment; filename="..."`, `X-Content-Type-Options: nosniff` và `apply_no_cache_headers`.
- **Rationale**: Bảo vệ tuyệt đối chống thực thi script/HTML và rò rỉ tệp qua URL tĩnh (`NFR-07`, `NFR-01`, `BR-18`).

## 4. Tích Hợp Giao Diện Lịch Sử Phiên Bản & Phản Hồi

- **Decision**: Mở rộng [detail.html](file:///d:/PPA.MP08_GROUP3/src/templates/sales/quotes/detail.html) với:
  - Nút **"Tạo Phiên Bản Điều Chỉnh (Nháp Mới)"** cho `SAL` khi báo giá là `SENT`/`REJECTED`/`EXPIRED` và yêu cầu chưa có bản `ACCEPTED`/đơn.
  - Card **Ghi Nhận Phản Hồi Khách Hàng (`ACCEPTED` / `REJECTED`)** (form `enctype="multipart/form-data"` ẩn đối với `MGR` hoặc khi báo giá không còn `SENT` còn hạn) và hiển thị kết quả phản hồi + liên kết tải tệp bằng chứng đã lưu.
  - Card **Lịch Sử Các Phiên Bản Báo Giá Trên Yêu Cầu** hiển thị đủ tất cả phiên bản `v1..vn`, nguồn kế thừa (`từ v1`), trạng thái hiệu lực và tổng tiền VND, đồng thời hiển thị bảng phiên bản báo giá này trên trang chi tiết yêu cầu [requests/detail.html](file:///d:/PPA.MP08_GROUP3/src/templates/sales/requests/detail.html).
- **Rationale**: Cho phép đối chiếu nhanh mọi lần điều chỉnh và phương án chốt cuối cùng trực tiếp từ cả hai màn hình `Yêu cầu` và `Báo giá`.
