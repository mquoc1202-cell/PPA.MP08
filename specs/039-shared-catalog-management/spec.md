# Feature Specification: Quản lý danh mục dùng chung (ADM-03)

**Feature Branch**: `039-shared-catalog-management`

**Created**: 2026-11-29

**Status**: Draft

**Input**: User description: "tạo module cho ADM-03" (from `docs/07_Administration_and_Reporting.pdf`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Quản trị danh mục loại xe và đơn vị đếm hàng (Priority: P1)

Là quản trị hệ thống (`ADM`), tôi muốn thêm, sửa và ngừng sử dụng các mục trong danh mục loại xe và đơn vị đếm hàng với mã duy nhất và tên hiển thị rõ ràng để các phân hệ vận tải, kinh doanh và kho dùng thống nhất cùng một bộ định nghĩa.

**Why this priority**: Loại xe và đơn vị đếm hàng là dữ liệu nền dùng xuyên suốt từ tiếp nhận yêu cầu, báo giá, tạo xe cho đến nhập/xuất kho; nếu không chuẩn hóa tập trung thì dữ liệu giữa các phân hệ sẽ sai lệch.

**Independent Test**: Quản trị viên `ADM` tạo mới một loại xe và một đơn vị đếm hàng, cập nhật thông tin hợp lệ và chuyển trạng thái ngừng dùng (`INACTIVE`), xác nhận dữ liệu lưu đúng, có audit và kiểm tra ràng buộc mã duy nhất, tên không rỗng.

**Acceptance Scenarios**:

1. **Given** quản trị viên `ADM` đang ở trang quản lý danh mục dùng chung, **When** thêm mới một loại xe hoặc đơn vị đếm hàng với mã duy nhất (chuẩn hóa khoảng trắng/hoa thường), tên không rỗng và trạng thái `ACTIVE`, **Then** mục danh mục được tạo thành công và ghi nhận nhật ký kiểm toán (`BR-17`).
2. **Given** một mã danh mục đã tồn tại trong cùng nhóm danh mục, **When** `ADM` tạo mới trùng mã hoặc gửi tên rỗng/chỉ có khoảng trắng, **Then** hệ thống từ chối, báo lỗi rõ ràng theo trường và giữ nguyên dữ liệu đã nhập.
3. **Given** người dùng không có vai trò `ADM` (như `SAL`, `DSP`, `WHS`, `FIN`, `MGR`), **When** truy cập màn hình hoặc gửi yêu cầu thay đổi danh mục dùng chung, **Then** hệ thống từ chối với lỗi không đủ quyền (`403`).

---

### User Story 2 - Bảo toàn lịch sử giao dịch và ngăn đổi ý nghĩa đơn vị đã sử dụng (Priority: P1)

Là quản trị hệ thống (`ADM`) và kiểm toán nghiệp vụ, tôi muốn danh mục đã ngừng dùng không thể được chọn khi tạo hồ sơ mới nhưng vẫn hiển thị đúng tên lịch sử, đồng thời hệ thống ngăn việc sửa mã hoặc đổi ý nghĩa/tên của đơn vị đếm hàng đã phát sinh giao dịch để tránh làm sai lệch số liệu kho và đơn hàng cũ.

**Why this priority**: Đổi tên đơn vị (ví dụ từ "Thùng" sang "Pallet") trên dữ liệu đã giao dịch sẽ phá hỏng toàn bộ tính toàn vẹn tồn kho và báo giá lịch sử; đây là guardrail bắt buộc của `ADM-03` và `BR-16`.

**Independent Test**: Tạo đơn vị đếm hàng gắn với dữ liệu giao dịch (hoặc dòng hàng), thử sửa tên/mã đơn vị đó (phải bị chặn và hướng dẫn tạo mã mới), sau đó chuyển đơn vị sang `INACTIVE` và xác nhận danh mục `INACTIVE` không xuất hiện ở lựa chọn tạo mới nhưng hồ sơ cũ vẫn hiển thị đúng.

**Acceptance Scenarios**:

1. **Given** một loại xe hoặc đơn vị đếm hàng đã được chuyển sang trạng thái ngừng dùng (`INACTIVE`), **When** nhân viên mở danh sách lựa chọn để tạo mới hồ sơ xe, yêu cầu hoặc dòng hàng kho, **Then** mục `INACTIVE` không còn được phép chọn mới, nhưng các hồ sơ lịch sử đã lưu trước đó vẫn hiển thị đầy đủ tên và thông tin snapshot.
2. **Given** một đơn vị đếm hàng đã được tham chiếu trong giao dịch (như dòng yêu cầu, báo giá, đơn dịch vụ hoặc dòng lô kho), **When** `ADM` cố gắng sửa tên hoặc mã làm thay đổi ý nghĩa của đơn vị đó, **Then** hệ thống từ chối thao tác, giải thích không được đổi ý nghĩa đơn vị đã giao dịch và hướng dẫn tạo mã mới nếu cần ý nghĩa mới.
3. **Given** một mục danh mục bất kỳ đã từng được sử dụng, **When** `ADM` muốn loại bỏ khỏi danh sách chọn mới, **Then** hệ thống chỉ cho phép ngừng dùng (`INACTIVE`), không cho phép xóa cứng (`BR-16`).

---

### User Story 3 - Cấu hình sẵn sàng 3 loại dịch vụ cố định và thông tin kho/liên hệ (Priority: P2)

Là quản trị hệ thống (`ADM`), tôi muốn kiểm tra ba loại dịch vụ cố định (Vận tải, Thuê xe, Kho) luôn ở trạng thái sẵn sàng hoạt động (không cho phép vô hiệu hóa) và duy trì thông tin kho trung chuyển / đầu mối liên hệ dùng chung để toàn bộ quy trình vận hành và UAT luôn thông suốt.

**Why this priority**: Theo `ADM-03`, ba loại dịch vụ là cấu trúc cố định không được tắt để né yêu cầu nghiệp vụ; thông tin kho/liên hệ hỗ trợ các phân hệ dùng chung một nguồn chuẩn mà không lấn sân quản lý CMS (`PUB-05`) hay quản lý từng xe/tài xế (`TRN-01`).

**Independent Test**: Kiểm tra danh sách 3 loại dịch vụ luôn có sẵn và không thể bị vô hiệu hóa; cập nhật thông tin kho/liên hệ dùng chung và xác nhận ghi nhận audit `BR-17`.

**Acceptance Scenarios**:

1. **Given** hệ thống khởi tạo hoặc đang ở trang quản lý danh mục dùng chung, **When** xem nhóm Loại dịch vụ, **Then** cả 3 loại dịch vụ cố định (`FREIGHT` - Vận tải, `RENTAL` - Thuê xe, `WAREHOUSE` - Kho bãi) đều được cấu hình ở trạng thái `ACTIVE`, và mọi nỗ lực vô hiệu hóa/xóa một trong ba loại dịch vụ đều bị hệ thống từ chối.
2. **Given** `ADM` cập nhật thông tin kho trung chuyển hoặc thông tin liên hệ dùng chung (tên kho, địa chỉ, số điện thoại liên hệ hợp lệ, ghi chú vận hành), **When** lưu thay đổi hợp lệ, **Then** hệ thống lưu thông tin mới và ghi nhận bản ghi kiểm toán (`BR-17`) gồm người thực hiện, thời điểm, giá trị trước/sau.

---

### Edge Cases

- Mã danh mục chứa khoảng trắng đầu/cuối hoặc chữ thường/hoa lẫn lộn phải được chuẩn hóa nhất quán (trim + uppercase) trước khi kiểm tra trùng lặp.
- Không cho phép sửa mã (`code`) của bất kỳ mục danh mục nào sau khi đã tạo (`BR-01`).
- Hồ sơ từng xe cụ thể và từng tài xế cụ thể vẫn thuộc quyền quản lý của `DSP` tại `TRN-01`, không bị quản lý hoặc ghi đè tại `ADM-03`.
- Nội dung trang web công khai (giới thiệu, FAQ, bài viết) vẫn thuộc `PUB-05`, không gộp vào `ADM-03`.
- Khi hai quản trị viên cùng sửa một mục danh mục đồng thời, hệ thống phải kiểm tra xung đột cập nhật và không âm thầm ghi đè.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cung cấp giao diện và API quản lý danh mục dùng chung dành riêng cho vai trò `ADM`, hỗ trợ xem và lọc theo nhóm danh mục (`VEHICLE_TYPE`, `CARGO_UNIT`, `SERVICE_TYPE`, `WAREHOUSE_CONTACT`) và trạng thái (`ACTIVE`, `INACTIVE`).
- **FR-002**: Hệ thống PHẢI cho phép `ADM` thêm mới, cập nhật và chuyển trạng thái (`ACTIVE` ↔ `INACTIVE`) đối với danh mục Loại xe (`VEHICLE_TYPE`) và Đơn vị đếm hàng (`CARGO_UNIT`).
- **FR-003**: Mã danh mục (`code`) PHẢI là duy nhất trong phạm vi loại danh mục (1–30 ký tự, không khoảng trắng), tên hiển thị (`name`) không được rỗng (1–200 ký tự), và không được phép sửa `code` sau khi đã tạo.
- **FR-004**: Danh mục có trạng thái `INACTIVE` KHÔNG được phép xuất hiện/chọn khi tạo mới dữ liệu ở các phân hệ liên quan, nhưng các hồ sơ lịch sử vẫn phải giữ và hiển thị đúng tên/snapshot đã lưu (`BR-16`).
- **FR-005**: Hệ thống PHẢI chặn việc đổi tên hoặc ý nghĩa của Đơn vị đếm hàng (`CARGO_UNIT`) nếu đơn vị đó đã phát sinh giao dịch trong hệ thống; nếu cần ý nghĩa mới, quản trị viên phải tạo một mã đơn vị mới.
- **FR-006**: Hệ thống PHẢI cấu hình sẵn 3 loại dịch vụ cố định (`FREIGHT`, `RENTAL`, `WAREHOUSE`) ở trạng thái `ACTIVE` và TUYỆT ĐỐI KHÔNG cho phép vô hiệu hóa hoặc xóa bất kỳ loại dịch vụ nào trong 3 loại này.
- **FR-007**: Hệ thống PHẢI cho phép `ADM` xem và cập nhật thông tin Kho trung chuyển / Đầu mối liên hệ dùng chung (tên đơn vị/kho, địa chỉ, điện thoại liên hệ chuẩn hóa, email tùy chọn).
- **FR-008**: Hệ thống TUYỆT ĐỐI KHÔNG cho phép xóa cứng (hard delete) mục danh mục đã có lịch sử sử dụng (`BR-16`), và không bao gồm quản lý từng xe/tài xế (`TRN-01`) hay nội dung website (`PUB-05`).
- **FR-009**: Mọi thao tác thêm, sửa, ngừng dùng/kích hoạt lại danh mục và thông tin kho/liên hệ PHẢI được ghi vào nhật ký kiểm toán (`BR-17`) gồm người thực hiện, thời gian (`Asia/Ho_Chi_Minh`), đối tượng, hành động, giá trị trước/sau và lý do (khi ngừng dùng).
- **FR-010**: Toàn bộ các thao tác thay đổi danh mục dùng chung PHẢI kiểm tra quyền `ADM` tại tầng xử lý máy chủ (`NFR-01`); mọi vai trò khác (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`) chỉ có quyền đọc danh mục phục vụ chọn lựa nghiệp vụ khi được cấp hoặc bị chặn thao tác ghi với mã `403`.

### Key Entities *(include if feature involves data)*

- **Mục danh mục dùng chung (`SharedCatalogItem`)**: Đại diện cho từng phần tử trong các nhóm `SERVICE_TYPE`, `VEHICLE_TYPE`, `CARGO_UNIT`, gồm nhóm danh mục, mã duy nhất (`code`), tên hiển thị (`name`), mô tả tùy chọn, trạng thái (`ACTIVE`/`INACTIVE`), cờ khóa cứng hệ thống (`is_system_locked` cho 3 loại dịch vụ), và dấu thời gian tạo/cập nhật.
- **Thông tin kho & liên hệ dùng chung (`SharedFacilityConfig`)**: Lưu cấu hình thông tin một kho trung chuyển và đầu mối liên hệ chung của công ty (mã kho, tên kho, địa chỉ, số điện thoại, email, ghi chú).
- **Nhật ký kiểm toán danh mục (`CatalogAuditLog`)**: Lưu vết bất biến mọi lần tạo, cập nhật, đổi trạng thái danh mục hoặc cấu hình kho/liên hệ (`BR-17`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Quản trị viên `ADM` có thể thêm mới hoặc cập nhật một mục danh mục dùng chung hợp lệ trong dưới 30 giây.
- **SC-002**: 100% thao tác cố tình vô hiệu hóa một trong 3 loại dịch vụ cố định hoặc sửa đổi ý nghĩa đơn vị đếm hàng đã phát sinh giao dịch đều bị hệ thống ngăn chặn chính xác.
- **SC-003**: 100% mục danh mục ở trạng thái `INACTIVE` bị loại khỏi danh sách chọn mới, trong khi 100% hồ sơ lịch sử vẫn hiển thị đúng tên đã ghi nhận.
- **SC-004**: 100% yêu cầu ghi danh mục từ tài khoản không có quyền `ADM` bị từ chối ở backend (`403`) và 100% thay đổi thành công đều có bản ghi audit `BR-17`.

## Assumptions

- Hệ thống chỉ có một công ty và một kho trung chuyển theo giả định nghiệp vụ của `00_Overall_SRS.pdf`.
- Các danh mục mặc định ban đầu (3 loại dịch vụ, các loại xe phổ biến và đơn vị đếm hàng cơ bản) được seed tự động khi khởi tạo để sẵn sàng cho UAT.
- Tài khoản `ADM` truy cập quản lý danh mục qua thanh điều hướng nội bộ khi đã đăng nhập thành công theo `ADM-01`.
