# Research & Architectural Decisions: Public Website Content Management (PUB-05)

**Feature**: `012-public-content-management` (`PUB-05`)  
**Date**: 2026-11-27

## 1. Bổ sung Vai trò `ADM` và Tách Quyền Rõ Ràng (`NFR-01`, `00_Overall_SRS.pdf`)

- **Decision**: Thêm `ADM = "ADM"` vào enum `UserRole` và `CheckConstraint("role IN ('DSP', 'SAL', 'MGR', 'ADM')", name="ck_user_role_valid")` trong `src/models/user.py`. Bổ sung kiểm tra migrate bảng `users` an toàn trong `src/main.py` (`lifespan`) khi CSDL SQLite cũ chưa có `'ADM'` trong ràng buộc CHECK. Khi đăng nhập tại `POST /login`, nếu không có tham số `next`, tài khoản `ADM` điều hướng thẳng tới `/admin/public-contents` (và giữ nguyên quyền truy cập `/dashboard` đọc tổng quan hệ thống nếu cần hoặc link từ thanh điều hướng dành riêng cho `ADM`).
- **Rationale**: Toàn bộ route điều phối/xe/tài xế (`admin_trucks.py`, `admin_drivers.py`, `schedule.py`), vận hành chuyến (`trips.py`), và token kinh doanh (`sales_tokens.py`, `sales_requests.py`) đã áp dụng `require_role(["DSP"])`, `require_role(["DSP", "SAL", "MGR"])`, hoặc `require_role(["SAL"])`. Nhờ đó `ADM` mặc nhiên bị chặn (`403`) ở mọi thao tác nghiệp vụ kinh doanh/điều phối theo đúng `00_Overall_SRS.pdf`, và chỉ duy nhất `ADM` được `require_role(["ADM"])` cho phép truy cập các endpoint `/admin/public-contents*` và `/api/v1/admin/public-contents*`.
- **Alternatives considered**: Dùng chung vai trò `MGR` cho CMS — bị loại vì vi phạm bảng phân quyền `00_Overall_SRS.pdf` (*"MGR không thay thế... ADM"* và *"tài khoản không có quyền không sửa được qua API"*).

## 2. Lịch sử Thay đổi Bất biến `PublicContentAuditLog` (`BR-17` & `BR-18`)

- **Decision**: Tạo bảng mới `public_content_audit_logs` (`PublicContentAuditLog`: `id`, `public_content_id`, `action` IN `('CREATED', 'UPDATED', 'PUBLISHED', 'HIDDEN', 'SET_DRAFT')`, `previous_status`, `new_status`, `actor_user_id`, `actor_username`, `change_summary`, `created_at` UTC). Mỗi giao dịch tạo mới, cập nhật nội dung, hoặc chuyển trạng thái do `ADM` thực hiện phải ghi `PublicContent.updated_by = actor_username` đồng thời chèn bản ghi `PublicContentAuditLog` trong cùng một transaction ACID.
- **Rationale**: Tuân thủ `BR-17` (*"Mọi lần đổi trạng thái... phải lưu người thực hiện, thời gian, đối tượng, hành động, giá trị trước/sau"*), đồng thời `PublicContentView` công khai (`PUB-01`) không chứa `updated_by` hay `audit_logs`, bảo vệ tuyệt đối `BR-18`.

## 3. Rào chắn Bảo vệ Website Đang Phục vụ Khách hàng (`FR-005`, `FR-006`, `FR-007`, `BR-16`)

- **Decision**:
  1. **Không xóa cứng (`BR-16`)**: Không cung cấp thao tác `DELETE` bản ghi `PublicContent`; quản trị viên dùng trạng thái `HIDDEN` hoặc `DRAFT`. Nhờ tách biệt hoàn toàn khóa ngoại giữa `PublicContent` và `ServiceRequest` (`PUB-02`), việc ẩn dịch vụ không bao giờ làm mất hay hỏng bất kỳ `ServiceRequest` hoặc `RequestLookupToken` nào.
  2. **Chặn ẩn trang dịch vụ `PUBLISHED` cuối cùng (`FR-006`)**: Trước khi lưu bản ghi mới/chỉnh sửa hoặc đổi trạng thái khiến một mục đang `page_type='SERVICE'` và `status='PUBLISHED'` không còn là `(SERVICE, PUBLISHED)`: đếm số bản ghi `(page_type='SERVICE', status='PUBLISHED', id != target_id)`. Nếu số lượng `== 0`, ném `BusinessRuleViolationError` (`400`) và rollback.
  3. **Chặn ẩn/xóa phương thức liên hệ cuối cùng (`FR-007`)**: Trước khi lưu hoặc đổi trạng thái bản ghi `CONTACT`:
     - Nếu đang chuyển một `CONTACT` từ `PUBLISHED` sang `DRAFT`/`HIDDEN` (hoặc đổi loại trang) mà không còn bản ghi `CONTACT` nào khác ở trạng thái `PUBLISHED`, từ chối ngay (`400`).
     - Nếu bản ghi `CONTACT` ở trạng thái `PUBLISHED` (hoặc sắp xuất bản sang `PUBLISHED`), kiểm tra cấu trúc liên hệ trong `metadata` phải có ít nhất **một** phương thức liên hệ hợp lệ còn bật (`hotline` hoặc `email` hợp lệ không rỗng); nếu cả hai đều trống, từ chối lưu (`400`).
- **Rationale**: Ngăn chặn sai sót vận hành làm website công khai mất sạch dịch vụ hoặc mất hoàn toàn kênh liên hệ trong lúc đang phục vụ khách `GST`.

## 4. Làm sạch HTML `NFR-12`, Chỉnh sửa Cấu trúc Thân thiện & Chế độ Xem trước (`Preview`)

- **Decision**: Tái sử dụng và nâng cấp bộ lọc allowlist `_AllowlistHTMLSanitizer` trong `PublicContentService.sanitize_html()` (chặn `<script>`, `<iframe>`, `javascript:`, `data:`, mọi thuộc tính sự kiện `on*`), áp dụng ngay cả khi lưu (`CmsContentService`) lẫn khi hiển thị (`PublicContentService`). Với văn bản thuần (`title`, `summary`, `reference_price_note`, `slug`), chuẩn hóa khoảng trắng và chặn thẻ HTML/script thô (`NFR-12`). Đồng thời cung cấp chế độ `Preview` chỉ cho `ADM` qua `GET /admin/public-contents/{id}/preview` (SSR kế thừa `public_base.html` gắn banner cảnh báo nội bộ, tắt cache `no-store`) và `GET /api/v1/admin/public-contents/{id}/preview` (JSON DTO), giữ nguyên chặn `404` cho khách `GST` khi truy cập `DRAFT`/`HIDDEN` qua URL công khai.
- **Rationale**: Quản trị viên xem chính xác giao diện trang sau khi xuất bản trước khi nhấn `PUBLISHED`, trong khi trang công khai không hề rò rỉ bản nháp.

## 5. Bảo vệ `Cache-Control: no-store` & Chuẩn UI Admin `0px` Design DNA (`NFR-06`)

- **Decision**: Bổ sung `/api/v1/admin` vào middleware `apply_no_cache_headers` trong `src/core/security.py` (cạnh `/admin/` đã có sẵn). Giao diện quản trị `src/templates/admin/public_contents/` kế thừa `base.html`, sử dụng `0px` border-radius (`theme.css`), bảng `table-light`, badge màu chuẩn (`PUBLISHED` xanh lá, `DRAFT` vàng cam, `HIDDEN` xám), form bảo toàn dữ liệu khi lỗi `400`, hộp xác nhận modal cho thao tác chuyển sang `HIDDEN`, và thiết kế responsive chuẩn desktop `1366×768` (`NFR-06`).
