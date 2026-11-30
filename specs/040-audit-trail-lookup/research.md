# Research: Tra cứu lịch sử thao tác (ADM-04)

## 1. Tổng hợp trực tiếp từ các bảng audit bất biến hiện có
- **Decision**: Truy vấn và chuẩn hóa trực tiếp từ 11 nguồn audit nghiệp vụ hiện có (`ServiceRequestAuditLog`, `QuoteAuditLog`, `ServiceOrderAuditLog`, `TripEvent`, `RentalAuditLog`, `WarehouseLotAuditLog`, `PaymentTransaction`, `PaymentDueDateAuditLog`, `AccountAuditLog`, `CatalogAuditLog`, `PublicContentAuditLog`) trong `AuditLookupRepository` thành mô hình `UnifiedAuditEntry`.
- **Rationale**: Không nhân bản dữ liệu sang bảng thứ hai (tránh lệch dữ liệu khi có module mới ghi vào bảng gốc), bảo toàn 100% tính bất biến (read-only), và bao phủ toàn bộ các thao tác trọng yếu của `ADM-04` (báo giá/tạo đơn, phân lịch, giao nhận, kho, thu/đảo tiền, hủy đơn, đổi quyền, danh mục).
- **Alternatives considered**: Tạo bảng `global_audit_logs` riêng và sửa toàn bộ 11 service cũ để ghi kép (bị loại vì rủi ro bỏ sót và nhân bản dữ liệu).

## 2. Múi giờ `Asia/Ho_Chi_Minh` & Quy đổi khoảng ngày
- **Decision**: Dữ liệu `created_at` lưu dạng naive UTC. Khi lọc `from_date` / `to_date` theo múi giờ `Asia/Ho_Chi_Minh` (`UTC+7`), `from_date` bắt đầu từ `00:00:00+07:00` (tức `17:00:00` UTC ngày hôm trước) và `to_date` kết thúc ở `23:59:59.999999+07:00` (tức `16:59:59.999999` UTC cùng ngày), đồng thời hiển thị `created_at_vn` (`Asia/Ho_Chi_Minh`).
- **Rationale**: Đáp ứng yêu cầu lọc và hiển thị theo múi giờ hệ thống `Asia/Ho_Chi_Minh` mà không bỏ sót giao dịch cuối ngày.

## 3. Làm sạch dữ liệu & Chống lộ thông tin nhạy cảm (`NFR-08`)
- **Decision**: Áp dụng hàm `_sanitize_text()` loại bỏ/escape mọi thẻ HTML/script nguy hiểm (kết hợp autoescaping của Jinja2) và che giấu/không bao giờ trích xuất các trường mật khẩu, `password_hash`, `token`, `secret`.
- **Rationale**: Đảm bảo tiêu chí *"Audit không chứa secret, token tra cứu, mật khẩu hoặc toàn bộ tệp cá nhân. Nội dung thay đổi đã được làm sạch không được thực thi như HTML/script."*

## 4. Phân quyền tra cứu & mở đối tượng nguồn
- **Decision**: Chỉ `MGR` và `ADM` được truy cập `/audit-logs` và `/api/v1/audit-logs`. Liên kết `source_url` chỉ được gắn khi vai trò hiện tại của người dùng được phép xem đối tượng nguồn (ví dụ: `MGR` mở `/sales/orders/{code}`, `/trips/{id}`, `/rentals/{id}`, `/warehouse-lots/{code}`, `/finance/receivables/{code}`; `ADM` mở `/admin/users/{id}`, `/admin/catalogs`, `/admin/public-contents/{id}`).
- **Rationale**: Đáp ứng chặt chẽ `NFR-01` và tiêu chí *"Có thể từ lịch sử mở đối tượng nguồn nếu còn quyền xem"*.
