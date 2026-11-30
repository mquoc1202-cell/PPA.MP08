# Research & Technical Decisions: 010-public-request-confirmation (PUB-03)

**Feature**: Website Công Khai — Nhận Mã, Token Tra Cứu và Hướng Dẫn Sau Khi Gửi (`PUB-03`)  
**Date**: 2026-11-27

## 1. Sinh và Băm Token Tra Cứu (`NFR-03`)

- **Decision**: Sử dụng `secrets.token_urlsafe(24)` để tạo token ngẫu nhiên mật mã học có độ dài **192 bit** (`24` bytes ngẫu nhiên → `32` ký tự ASCII an toàn), vượt chuẩn tối thiểu 128 bit của `NFR-03`. Lưu trữ bản băm **SHA-256** (`hashlib.sha256(raw_token.encode("utf-8")).hexdigest()`, 64 ký tự hex) trong cột `request_lookup_tokens.token_hash` và kiểm chứng bằng `hmac.compare_digest()` (chống timing attack).
- **Rationale**: So với bcrypt (vốn thiết kế chậm cho mật khẩu người dùng nhập và giới hạn 72 bytes), SHA-256 trên token ngẫu nhiên 192 bit không thể bị tấn công từ điển hay vét cạn ($2^{192}$ khả năng), đồng thời giúp `token_hash` có thể đánh chỉ mục (`UNIQUE INDEX`) và tra cứu nhanh O(1) ở `PUB-04` đáp ứng `NFR-04` (`p95 <= 2s`).
- **Alternatives considered**: `uuid4()` (chỉ 122 bit ngẫu nhiên — **không đạt chuẩn >= 128 bit** của `NFR-03`); `bcrypt` (quá chậm khi tra cứu và không index tìm kiếm trực tiếp theo bản băm được).

## 2. Cơ chế Truyền Token Một Lần Không Qua URL hay Log (`NFR-03`, `NFR-08`)

- **Decision**:
  - Trên luồng web SSR (`POST /requests/new` → `303 /requests/confirmation`): lưu `last_submitted_request_code` và `last_submitted_lookup_token` vào HTTP-Only signed session cookie (`request.session`), tuyệt đối **không** gắn vào query string hoặc path của URL redirect. Khi người dùng mở lại `GET /requests/new` để gửi yêu cầu mới, xóa khóa xác nhận cũ khỏi session.
  - Trên REST API (`POST /api/v1/public/requests`): trả `lookup_token` trong JSON body của phản hồi tạo mới (`201 Created`); với các lần gửi lặp lại cùng `submission_key` (`200 OK`), không thể giải mã lại bản băm nên trả `lookup_token: null` kèm thông báo hướng dẫn (hoặc trên web SSR giữ tạm trong session trình duyệt hiện hành).
  - Trong toàn bộ hệ thống (`ServiceRequestService`, `LookupTokenService`, `sales_tokens.py`, `public.py`): cấm truyền token bản rõ hoặc `token_hash` vào `logger.info`/`warning`/`error`.
- **Rationale**: Đáp ứng đồng thời PRG pattern, `NFR-03` ("Token không ở URL/log"), `NFR-08` ("Không log token tra cứu") và đảm bảo không lưu token bản rõ ở cơ sở dữ liệu.
- **Alternatives considered**: Mã hóa đối xứng token trong DB để giải mã hiển thị lại — trái với yêu cầu "lưu token dạng băm" của `NFR-03`.

## 3. Thu hồi và Cấp lại Token bởi `SAL` (`NFR-03`, `BR-17`)

- **Decision**: Xây dựng cặp bảng `request_lookup_tokens` và `lookup_token_audit_logs`. Khi nhân viên `SAL` thực hiện thu hồi hoặc cấp lại (bắt buộc nhập lý do xác minh thủ công >= 3 ký tự), `LookupTokenRepository` chạy trong một transaction: chuyển toàn bộ token `ACTIVE` hiện tại của `ServiceRequest` sang `REVOKED` (gán `revoked_at`), thêm bản ghi token mới ở trạng thái `ACTIVE` (nếu là cấp lại), và ghi một dòng vào `lookup_token_audit_logs` (`action`, `actor_user_id`, `actor_username`, `reason`, `created_at`).
- **Rationale**: Đảm bảo tại bất kỳ thời điểm nào một yêu cầu chỉ có tối đa 1 token `ACTIVE`, vô hiệu hóa ngay lập tức token cũ bị lộ hoặc mất, và lưu đủ bằng chứng kiểm toán `BR-17`.
- **Alternatives considered**: Ghi đè trực tiếp cột `token_hash` trên bảng `service_requests` — làm mất lịch sử thời điểm cấp/thu hồi và không tách bạch nhật ký kiểm toán `BR-17`.

## 4. Điểm vào nội bộ tối giản cho `SAL`

- **Decision**: Cung cấp song song REST API `/api/v1/sales/requests/{request_code}/token/*` và trang web nội bộ `/sales/requests/token` (bảo vệ bởi `Depends(require_role(["SAL"]))`, gắn `Cache-Control: no-store` qua `setup_security_middleware` và liên kết điều hướng trên `base.html` chỉ hiển thị khi `current_user.role == 'SAL'`).
- **Rationale**: Cho phép kiểm thử và vận hành trọn vẹn luồng thu hồi/cấp lại bởi `SAL` ngay trong `PUB-03` trước khi module đầy đủ của `02_Sales_and_Service_Orders` được triển khai.
- **Alternatives considered**: Chỉ làm API nội bộ không có giao diện — khó thao tác khi kiểm thử UAT theo quy trình `SAL` xác minh thủ công.
