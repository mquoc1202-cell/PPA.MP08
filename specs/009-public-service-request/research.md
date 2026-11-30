# Research & Technical Decisions: 009-public-service-request (PUB-02)

**Feature**: Website Công Khai — Gửi Yêu Cầu Dịch Vụ (`PUB-02`)  
**Date**: 2026-11-27

## 1. Lưu trữ dữ liệu theo 3 loại dịch vụ (`BR-02`, `BR-10`)

- **Decision**: Lưu thông tin chung của yêu cầu trong bảng `service_requests` (`ServiceRequest`), phần chi tiết riêng theo từng loại dịch vụ lưu dạng JSON cấu trúc trong `service_details_json` (đã validate nghiêm ngặt qua Pydantic theo `service_type`), riêng các dòng hàng của dịch vụ **Kho (`WAREHOUSE`)** lưu trong bảng con chuẩn hóa `request_lot_lines` (`RequestLotLine`) với `counting_unit` và `quantity > 0`.
- **Rationale**: `BR-10` yêu cầu từng dòng hàng kho dùng đơn vị đếm cố định (kiện/thùng/pallet) với số lượng nguyên dương và tuyệt đối không cộng chéo hoặc quy đổi đơn vị. Tách `request_lot_lines` ngay từ `PUB-02` giúp `BR-10` được kiểm soát cả ở tầng DB (`CheckConstraint("quantity > 0")`) lẫn tầng schema, đồng thời sẵn sàng cho các phân hệ Kinh doanh (`02_Sales_and_Service_Orders`) và Kho (`05_Transshipment_Warehouse`) kế thừa.
- **Alternatives considered**: Nhét toàn bộ trường của 3 dịch vụ thành 15+ cột nullable trong `service_requests` hoặc nhúng lot lines vào JSON — khó ép ràng buộc `quantity > 0` ở DB cho nhiều dòng hàng kho và gây thừa cột rỗng cho mỗi loại dịch vụ.

## 2. Chống gửi trùng khi mạng chậm (Idempotency Key)

- **Decision**: Mỗi lần mở biểu mẫu mới (`GET /requests/new`) sinh một `submission_key` ngẫu nhiên (`secrets.token_urlsafe(24)`) gắn vào input ẩn của form. Cột `ServiceRequest.submission_key` có ràng buộc `UNIQUE`. Khi nhận `POST /requests/new` (hoặc `POST /api/v1/public/requests`):
  1. Kiểm tra `get_by_submission_key(submission_key)` trước bước kiểm tra rate limit; nếu đã tồn tại, trả về ngay `PublicServiceRequestReceipt` của bản ghi đã lưu mà không tạo bản ghi mới và không cộng thêm lượt vào bộ đếm rate limit.
  2. Nếu chưa tồn tại nhưng xảy ra tranh chấp đồng thời giữa 2 request trùng `submission_key`, bắt `IntegrityError`, rollback session và đọc lại bản ghi vừa được commit để trả về cùng kết quả.
- **Rationale**: Đáp ứng chính xác tiêu chí chấp nhận thứ 3 của `PUB-02` ("Given mạng chậm và khách bấm gửi lại cùng lần gửi, Then chỉ tạo một hồ sơ và trả cùng kết quả. Lần gửi có chủ đích mới được cấp khóa thao tác mới"). Giao diện cũng vô hiệu hóa tạm thời nút gửi khi đang submit nhưng chốt an toàn nằm ở backend.
- **Alternatives considered**: Dựa vào `disabled` trên nút JS ở frontend hoặc so khớp nội dung trùng trong 30 giây — không chống được gửi lặp cấp HTTP/mạng và có thể chặn nhầm hai yêu cầu giống nhau có chủ đích.

## 3. Giới hạn tần suất 5 yêu cầu / IP trong 10 phút (`NFR-12`)

- **Decision**: Truy vấn trực tiếp số lượng bản ghi trong bảng `service_requests` theo `client_ip` và cửa sổ `created_at >= now_utc - timedelta(minutes=10)` (`ServiceRequestRepository.count_recent_by_ip`). Khi số lượng `>= 5` (đối với yêu cầu mới chưa có `submission_key`), từ chối tạo bản ghi với HTTP `429 Too Many Requests` và thông báo rõ thời gian thử lại (không ảnh hưởng bất kỳ route `GET` công khai nào của `PUB-01`).
- **Rationale**: Lưu vết `client_ip` + `created_at` ngay trong DB đảm bảo chính xác qua nhiều worker hoặc khi khởi động lại server, dễ kiểm thử tích hợp bằng cách chèn trước 5 bản ghi cùng IP trong `db_session` mà không phụ thuộc Redis hay biến toàn cục khó reset trong `pytest`.
- **Alternatives considered**: Bộ đếm in-memory dictionary theo IP — mất trạng thái khi restart, không đồng bộ giữa các process và dễ rò rỉ bộ nhớ.

## 4. Xác nhận dữ liệu & Bảo vệ đầu vào (`POL-COM-001`, `NFR-12`, `BR-18`)

- **Decision**:
  - **Chuẩn hóa & làm sạch chuỗi**: Mọi chuỗi đầu vào đi qua `sanitize_plain_text()` để loại bỏ khoảng trắng đầu/cuối (`00_Overall_SRS.pdf`), loại bỏ hoàn toàn khối `<script>...</script>` / `<style>...</style>` / thẻ HTML nguy hiểm và escape ký tự đặc biệt để không bao giờ thực thi script (`NFR-12`).
  - **Chuẩn hóa điện thoại**: Chấp nhận dấu `+` ở đầu (tùy chọn) và các ký tự phân cách khoảng trắng/dấu gạch khi nhập, chuẩn hóa về dạng `^\+?[0-9]{8,15}$`; từ chối nếu sau chuẩn hóa không đủ 8–15 chữ số. Không tự động gộp khách hàng khi trùng SĐT (`00_Overall_SRS.pdf` Quy ước kiểm tra).
  - **Múi giờ `Asia/Ho_Chi_Minh`**: Mọi mốc thời gian dự kiến người dùng nhập (không kèm timezone từ `<input type="datetime-local">`) được hiểu là giờ `Asia/Ho_Chi_Minh` (`UTC+7`), so sánh hợp lệ ở hiện tại/tương lai (cho phép sai số nhỏ 5 phút cho độ trễ điền form, tuyệt đối chặn ngày quá khứ rõ rệt), sau đó lưu chuẩn UTC vào database.
  - **Bảo vệ màn hình xác nhận**: Sau khi `POST /requests/new` thành công, lưu `last_submitted_request_code` vào signed session cookie (`request.session`) và redirect `303` sang `GET /requests/confirmation`, tránh đưa `request_code` vào URL (`NFR-03` / `BR-01`) để không thể dò mã yêu cầu qua URL.
- **Rationale**: Đáp ứng đồng thời PRG pattern (tránh double-POST khi F5), bảo vệ thông tin khách hàng (`BR-18`), và chuẩn bị sẵn sàng để `PUB-03` bổ sung hiển thị token tra cứu 128-bit trên trang xác nhận.
- **Alternatives considered**: Redirect tới `/requests/submitted/{request_code}` — đưa mã hồ sơ vào URL tạo rủi ro đoán mã xem trộm thông tin khách khác nếu không có token xác thực (`BR-01`).

## 5. Tách biệt trang giữ chỗ của PUB-01

- **Decision**: Nâng cấp trực tiếp route `GET /requests/new` trong `src/web/public.py` từ `request_placeholder.html` sang `request_form.html`, giữ nguyên tương thích 100% query `?service=FREIGHT|RENTAL|WAREHOUSE` mà tất cả CTA từ `PUB-01` đang trỏ tới.
- **Rationale**: Bảo toàn toàn bộ liên kết từ `PUB-01` không phải sửa bất kỳ template nào của `008`.
- **Alternatives considered**: Tạo URL mới `/requests/create` — làm các nút CTA từ `008` vẫn dẫn vào trang giữ chỗ cũ.
