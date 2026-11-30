# Research & Technical Decisions: 008-public-website-info (PUB-01)

**Feature**: Website Công Khai — Thông Tin Công Ty và Dịch Vụ (`PUB-01`)  
**Date**: 2026-11-27

## 1. Tích hợp điểm vào `/` với `007-default-login-routing`

- **Decision**: Chuyển `GET /` từ `root_entry_view()` trong `src/web/dashboard.py` sang `src/web/public.py` để phục vụ Trang chủ Website Công Khai (`200 OK`) cho khách truy cập (`GST`). Cung cấp nút **"Đăng nhập nội bộ"** trỏ về `/login` trên thanh điều hướng công khai; nếu phiên nội bộ đang hoạt động (`get_current_user_optional`), hiển thị thêm nút **"Vào Bảng điều khiển"** (`/dashboard`) để nhân viên quay lại không gian làm việc trong 1 cú nhấp.
- **Rationale**: Tuân thủ lựa chọn `Q1: A` của người dùng và phù hợp với tên gọi "Trang chủ" trong `01_Public_Website.pdf`. Đồng thời bảo toàn 100% cơ chế bảo mật của `007` đối với `/dashboard`, `/admin/*`, `/trips*`, `/schedule*`, banner phiên đang hoạt động trên `/login`, và header `Cache-Control: no-store` cho các trang nội bộ. Lưu ý gỡ `"/"` khỏi danh sách ép `no-store` trong `setup_security_middleware` (`src/core/security.py`) vì `/` là trang công khai không chứa dữ liệu nhạy cảm.
- **Alternatives considered**: Giữ `/` redirect `/login` và đặt website công khai tại `/public` — đã bị loại theo lựa chọn `Q1: A` vì làm trải nghiệm khách vãng lai truy cập domain chính bị cản bởi màn hình đăng nhập nội bộ.

## 2. Lưu trữ nội dung động & tách khỏi giao diện (`GUIDE-PUB-001`)

- **Decision**: Tạo bảng `public_contents` (`PublicContent` SQLAlchemy model) lưu trữ toàn bộ nội dung công khai theo `page_type`, `slug`, `service_code`, `title`, `summary`, `body_html`, `reference_price_note`, `metadata_json`, `status` (`DRAFT` / `PUBLISHED` / `HIDDEN`), `sort_order`. Khởi tạo dữ liệu mẫu idempotent trong `src/core/seed.py` khi bảng trống.
- **Rationale**: `GUIDE-PUB-001` yêu cầu không mã hóa cứng nội dung dịch vụ vào giao diện và `PUB-01` bắt buộc kiểm thử trường hợp nội dung ở trạng thái `DRAFT`/`HIDDEN` không được hiển thị kể cả khi truy cập trực tiếp đường dẫn. Mô hình `public_contents` đáp ứng trực tiếp PUB-01 hôm nay và làm nền tảng sẵn sàng cho màn hình CMS nội bộ (`PUB-05`) sau này mà không cần đổi cấu trúc DB.
- **Alternatives considered**: Lưu nội dung trong file YAML/Markdown tĩnh — khó quản lý trạng thái `DRAFT`/`PUBLISHED`/`HIDDEN` nhất quán khi nâng cấp lên `PUB-05` có phân quyền `ADM` và lịch sử cập nhật.

## 3. Làm sạch nội dung HTML chống XSS (`NFR-12`)

- **Decision**: Xây dựng `sanitize_html()` trong `src/services/public_content_service.py` sử dụng `html.parser.HTMLParser` từ thư viện chuẩn Python với cơ chế **allowlist** nghiêm ngặt: chỉ cho phép các thẻ định dạng an toàn (`p`, `br`, `strong`, `b`, `em`, `i`, `ul`, `ol`, `li`, `h2`, `h3`, `h4`, `blockquote`, `table`, `thead`, `tbody`, `tr`, `th`, `td`, `a`), loại bỏ hoàn toàn thẻ nguy hiểm (`script`, `style`, `iframe`, `object`, `embed`, `svg`, `form`, `input`) cùng toàn bộ nội dung bên trong `script`/`style`, loại bỏ mọi thuộc tính `on*` (như `onload`, `onerror`, `onclick`) và kiểm tra URL trong `href` chỉ cho phép `http://`, `https://`, `mailto:`, `tel:`, hoặc đường dẫn nội bộ `/...`.
- **Rationale**: `requirements.txt` hiện không có `bleach` hay `nh3`. Dùng `html.parser` chuẩn của Python đảm bảo không phát sinh rủi ro cài đặt thư viện mới ngoài danh mục được duyệt, xử lý nhanh, dễ unit test toàn diện với các payload XSS phổ biến.
- **Alternatives considered**: Thêm gói `nh3` hoặc `bleach` vào `requirements.txt` — không cần thiết ở quy mô nội dung văn bản PUB-01 và `bleach` đã ở trạng thái deprecated.

## 4. Tách biệt dữ liệu vận hành nội bộ (`BR-18` & `ORG-COM-001`)

- **Decision**: Các trang `/fleet`, `/warehouse`, `/services` tuyệt đối không import hay truy vấn các bảng `trucks`, `drivers`, `resource_bookings`, `trips`, `trip_issues`. Toàn bộ thông số loại xe/tải trọng tham khảo và kho lưu ngắn hạn được đọc từ `PublicContent` (`FLEET_REF`, `WAREHOUSE_REF`, `SERVICE`) và thông qua DTO `PublicContentView` đã loại bỏ các trường quản trị (`updated_by`, `status` nội bộ khi render công khai).
- **Rationale**: `ORG-COM-001` quy định rõ không dùng hồ sơ công ty để suy ra giá chốt hoặc khả năng phục vụ thực tế tại thời điểm giao dịch, và `BR-18` cấm lộ dữ liệu nội bộ/tài xế riêng tư/số dư/ghi chú nội bộ cho khách `GST`.
- **Alternatives considered**: Truy vấn tổng hợp từ bảng `trucks` với filter công khai — dễ gây hiểu lầm về khả năng trống xe thực tế và có nguy cơ rò rỉ dữ liệu nếu thiếu filter.

## 5. Chuyển tiếp sang biểu mẫu yêu cầu dịch vụ (`PUB-01` → `PUB-02`)

- **Decision**: Các nút hành động trên `/services` và `/services/{slug}` trỏ về `/requests/new?service={FREIGHT|RENTAL|WAREHOUSE}`. Route `GET /requests/new` thuộc router công khai nhận tham số `service` (tùy chọn), kiểm tra hợp lệ theo danh sách 3 dịch vụ, và render `src/templates/public/request_placeholder.html` hiển thị loại dịch vụ đã chọn sẵn, giải thích tính năng gửi yêu cầu trực tuyến sẽ hoàn thiện ở `PUB-02`, kèm nút gọi hotline / gửi email trực tiếp (`Q2: A`).
- **Rationale**: Đáp ứng tiêu chí chấp nhận của PUB-01 ("đi đến form theo loại dịch vụ", "loại dịch vụ được chọn sẵn khi phù hợp") mà không cần triển khai sớm logic lưu `ServiceRequest` và token `NFR-03` của `PUB-02`/`PUB-03`.
- **Alternatives considered**: Chuyển thẳng xuống anchor `#contact` — khó kiểm thử truyền tham số loại dịch vụ được chọn sẵn và phải sửa lại toàn bộ URL CTA khi làm PUB-02.

## 6. Giao diện công khai tuân thủ BMW Design DNA & `NFR-06`

- **Decision**: Tạo `src/templates/public_base.html` sử dụng chung `/static/css/theme.css`, Bootstrap 5.3, Bootstrap Icons 1.11+, GSAP 3.12 (tôn trọng `prefers-reduced-motion`), đảm bảo góc vuông `0px`, bảng màu `#1c69d4` / `#1a2129` / `#f8f9fa`, và kiểm tra responsive không tràn ngang ở `390 px` (mobile) và `1366×768` (desktop).
- **Rationale**: `src/templates/base.html` hiện chứa menu điều hướng nội bộ (`Quản Lý Đội Xe`, `Quản Lý Tài Xế`, `Chuyến Hàng`, `Lịch Trình`, `API Docs`) dành riêng cho nhân viên đã đăng nhập. Tách `public_base.html` đảm bảo khách `GST` chỉ nhìn thấy thanh điều hướng công khai gọn gàng trong khi vẫn giữ 100% tính đồng nhất thị giác theo Principle VI.
- **Alternatives considered**: Dùng chung `base.html` với nhiều điều kiện `{% if current_user %}` — dễ rò rỉ cấu trúc menu nội bộ hoặc làm rối template.
