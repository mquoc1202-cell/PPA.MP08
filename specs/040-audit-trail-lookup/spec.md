# Feature Specification: Tra cứu lịch sử thao tác (ADM-04)

**Feature Branch**: `040-audit-trail-lookup`

**Created**: 2026-11-29

**Status**: Draft

**Input**: User description: "tạo module cho ADM-04" (from `docs/07_Administration_and_Reporting.pdf`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Tra cứu và lọc nhật ký kiểm toán nghiệp vụ tập trung (Priority: P1)

Là quản lý (`MGR`), tôi muốn tra cứu tập trung lịch sử thao tác và lọc theo loại đối tượng, mã đối tượng, người thực hiện, hành động và khoảng thời gian để kiểm tra ai đã thay đổi hồ sơ, thay đổi giá trị trước/sau ra sao và vì lý do gì.

**Why this priority**: Đây là năng lực cốt lõi của `ADM-04` giúp quản lý đối chiếu sự cố, kiểm soát tuân thủ (`BR-17`) trên toàn bộ các phân hệ nghiệp vụ.

**Independent Test**: Đăng nhập bằng tài khoản `MGR`, mở trang Tra cứu lịch sử thao tác, lọc theo loại đối tượng (ví dụ đơn hàng, phiếu kho, thanh toán, tài khoản), mã đối tượng, người thực hiện, hành động và khoảng ngày, xác nhận hiển thị đúng giá trị trước/sau, lý do và thời gian theo `Asia/Ho_Chi_Minh`.

**Acceptance Scenarios**:

1. **Given** quản lý `MGR` đang ở màn hình Tra cứu lịch sử thao tác, **When** lọc theo loại đối tượng, mã đối tượng, người thực hiện, hành động hoặc khoảng thời gian (`from_date` đến `to_date`), **Then** hệ thống trả về danh sách bản ghi kiểm toán khớp điều kiện (phân trang) kèm thời gian (`Asia/Ho_Chi_Minh`), người thực hiện, đối tượng, hành động, giá trị trước/sau và lý do (`BR-17`).
2. **Given** hệ thống đã phát sinh các thao tác xác nhận báo giá/tạo đơn, phân lịch chuyến hàng, giao nhận, nhập/xuất/điều chỉnh kho, thu/đảo tiền, hủy đơn và đổi quyền tài khoản, **When** `MGR` tra cứu trên màn hình lịch sử thao tác, **Then** tất cả các loại sự kiện nghiệp vụ này đều xuất hiện đầy đủ trong kết quả tra cứu.
3. **Given** từ một dòng lịch sử kiểm toán có liên kết đối tượng nguồn (ví dụ đơn dịch vụ, chuyến hàng, lô kho, yêu cầu, tài khoản), **When** người xem có quyền xem đối tượng đó và nhấn mở liên kết, **Then** hệ thống điều hướng đến trang chi tiết đối tượng nguồn; nếu người xem không có quyền xem đối tượng nguồn đó thì không cấp quyền vượt phạm vi.

---

### User Story 2 - Tính bất biến, phân quyền chặt chẽ và làm sạch dữ liệu an toàn (Priority: P1)

Là quản trị an toàn và kiểm toán, tôi muốn đảm bảo nhật ký kiểm toán không thể bị sửa hoặc xóa qua giao diện hay điểm truy cập dữ liệu, người không có thẩm quyền không đọc được toàn bộ audit, và nội dung audit không chứa mật khẩu/token/secret hay mã độc thực thi được.

**Why this priority**: Nếu audit có thể bị sửa/xóa, lộ token/mật khẩu, hoặc bị chèn mã HTML/script thì toàn bộ giá trị pháp lý và an toàn thông tin của nhật ký bị vô hiệu (`BR-17`, `NFR-01`, `NFR-08`).

**Independent Test**: Kiểm tra bằng tài khoản `SAL`, `DSP`, `WHS`, `FIN` và chưa đăng nhập (`GST`) truy cập màn hình/API tra cứu audit toàn hệ thống (phải bị từ chối `403`/`401`), thử gọi các thao tác sửa/xóa audit (không tồn tại hoặc bị từ chối), và kiểm tra nội dung chứa thẻ `<script>` hoặc dữ liệu nhạy cảm được làm sạch/ẩn an toàn.

**Acceptance Scenarios**:

1. **Given** nhân viên thuộc vai trò `SAL`, `DSP`, `WHS`, `FIN` hoặc người dùng chưa đăng nhập (`GST`), **When** truy cập màn hình hoặc API tra cứu toàn bộ lịch sử thao tác, **Then** hệ thống từ chối với mã `403` (hoặc `401` nếu chưa đăng nhập).
2. **Given** bất kỳ người dùng nào (kể cả `MGR` hoặc `ADM`), **When** tìm kiếm trên giao diện hoặc gọi API nhằm sửa hoặc xóa bản ghi kiểm toán, **Then** không có chức năng sửa/xóa audit nào được cung cấp và mọi yêu cầu chỉnh sửa/xóa đều bị từ chối.
3. **Given** một bản ghi kiểm toán có chứa ký tự đặc biệt HTML/script (ví dụ `<script>alert(1)</script>`) trong lý do hoặc nội dung ghi chú, **When** hiển thị trên giao diện và trả về qua API, **Then** nội dung được làm sạch/escape an toàn để không thực thi như HTML/script, đồng thời tuyệt đối không chứa mật khẩu, chuỗi băm mật khẩu, secret hay token tra cứu công khai.
4. **Given** nhu cầu phân biệt nhật ký kỹ thuật và kiểm toán nghiệp vụ, **When** xem dữ liệu trên màn hình `ADM-04`, **Then** hệ thống chỉ hiển thị nhật ký kiểm toán nghiệp vụ (`BUSINESS_AUDIT`), tách biệt rõ với log kỹ thuật vận hành hệ thống.

---

### Edge Cases

- Khi khoảng thời gian lọc có `from_date > to_date`, hệ thống báo lỗi validation rõ ràng theo trường và giữ nguyên bộ lọc đã nhập.
- Khi lọc theo múi giờ `Asia/Ho_Chi_Minh`, ngày kết thúc (`to_date`) phải bao gồm hết cuối ngày (`23:59:59`) theo giờ Việt Nam quy đổi về UTC để không bỏ sót thao tác cuối ngày.
- Khi một đối tượng nguồn có lịch sử từ phân hệ khác mà người xem hiện tại không có quyền xem (ví dụ `ADM` xem audit tổng hợp nhưng không có quyền vào chi tiết đơn hàng kinh doanh), hệ thống vẫn hiển thị dòng audit tóm tắt an toàn hoặc ẩn/chặn liên kết mở chi tiết đối tượng nguồn theo đúng quyền.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cung cấp màn hình và API tra cứu nhật ký kiểm toán nghiệp vụ tập trung dành cho `MGR` (và `ADM` trong phạm vi được cấp), chặn toàn bộ các vai trò không có thẩm quyền (`SAL`, `DSP`, `WHS`, `FIN` nhận `403`; `GST` nhận `401`).
- **FR-002**: Hệ thống PHẢI hỗ trợ lọc nhật ký kiểm toán theo loại đối tượng (`ENTITY_TYPE`), mã đối tượng (`entity_code`), người thực hiện (`actor`), hành động (`action`), và khoảng thời gian (`from_date` đến `to_date` theo `Asia/Ho_Chi_Minh`) kèm phân trang.
- **FR-003**: Kết quả tra cứu PHẢI tổng hợp đầy đủ các thao tác trọng yếu theo `BR-17` từ các phân hệ: xác nhận báo giá/tạo đơn, phân lịch vận tải/thuê xe, giao nhận/sự cố chuyến hàng, nhập/xuất/điều chỉnh kho, thu/đảo tiền, hủy đơn, quản lý tài khoản/đổi quyền và quản lý danh mục.
- **FR-004**: Mỗi bản ghi hiển thị PHẢI có đầy đủ: thời điểm thực hiện (`Asia/Ho_Chi_Minh`), người thực hiện, loại & mã đối tượng, hành động, giá trị trước/sau cần thiết, lý do (nếu có) và phân loại `BUSINESS_AUDIT` (tách biệt với log kỹ thuật).
- **FR-005**: Hệ thống TUYỆT ĐỐI KHÔNG cung cấp bất kỳ giao diện hoặc API nào cho phép sửa hoặc xóa bản ghi kiểm toán.
- **FR-006**: Dữ liệu kiểm toán trả về PHẢI được làm sạch (`sanitize`/escape) để ngăn thực thi HTML/script, và TUYỆT ĐỐI KHÔNG chứa mật khẩu, chuỗi băm mật khẩu, secret cấu hình, token tra cứu công khai hay tệp cá nhân nhạy cảm (`NFR-08`).
- **FR-007**: Hệ thống PHẢI cung cấp đường dẫn mở đối tượng nguồn từ dòng lịch sử khi và chỉ khi người dùng hiện tại có quyền truy cập đối tượng nguồn đó.

### Key Entities *(include if feature involves data)*

- **Bản ghi kiểm toán hợp nhất (`UnifiedAuditEntry`)**: Khung nhìn chuẩn hóa tổng hợp các bản ghi kiểm toán bất biến từ các bảng audit nghiệp vụ (`ServiceRequestAuditLog`, `QuoteAuditLog`, `ServiceOrderAuditLog`, `TripEvent`, `RentalAuditLog`, `WarehouseLotAuditLog`, `PaymentDueDateAuditLog`, `AccountAuditLog`, `CatalogAuditLog`, `PublicContentAuditLog`), gồm `audit_category` (`BUSINESS_AUDIT`), `entity_type`, `entity_code`, `action`, `actor_username`, `before_value`, `after_value`, `reason`, `source_url`, `created_at`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Quản lý `MGR` tìm thấy lịch sử thay đổi của một hồ sơ bất kỳ theo mã đối tượng hoặc người thực hiện trong dưới 2 giây (`NFR-04`).
- **SC-002**: 100% thao tác nghiệp vụ trọng yếu (xác nhận đơn, phân lịch, giao nhận, kho, thu/đảo tiền, hủy đơn, đổi quyền) đều tra cứu được trong `ADM-04`.
- **SC-003**: 100% yêu cầu sửa/xóa audit hoặc truy cập audit toàn hệ thống từ vai trò không được phép (`SAL`, `DSP`, `WHS`, `FIN`, `GST`) bị chặn chính xác.
- **SC-004**: 0 trường hợp rò rỉ secret/token/mật khẩu hoặc thực thi payload `<script>` trong màn hình và API `ADM-04`.

## Assumptions

- Nguồn dữ liệu kiểm toán được tổng hợp trực tiếp từ các bảng audit bất biến hiện có trong hệ thống thay vì nhân bản dữ liệu sang một bảng phụ dễ bị lệch.
- Cả `MGR` và `ADM` được phép truy cập trung tâm tra cứu `ADM-04`, trong khi link mở đối tượng nguồn vẫn tuân theo phân quyền của từng phân hệ (ví dụ `MGR` mở được đơn hàng/kho/tài chính, không mở trang sửa quyền `ADM`).
- Múi giờ lọc và hiển thị chuẩn là `Asia/Ho_Chi_Minh`.
