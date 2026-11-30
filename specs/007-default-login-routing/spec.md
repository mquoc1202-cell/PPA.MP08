# Feature Specification: 007-default-login-routing

**Feature Branch**: `007-default-login-routing`

**Created**: 2026-11-26

**Status**: Superseded at `/` by `008-public-website-info` (PUB-01); `/login`, `/dashboard` & `no-store` protections remain active

> **Ghi chú cập nhật (2026-11-27)**: Theo đặc tả [008-public-website-info](../008-public-website-info/spec.md) (`PUB-01`), đường dẫn gốc `/` chuyển sang phục vụ Trang chủ Website Công Khai cho khách truy cập (`GST`) kèm liên kết **"Đăng nhập nội bộ"** tới `/login`. Toàn bộ quy tắc bảo vệ xác thực cho `/dashboard` và các phân hệ nội bộ, banner phiên đang hoạt động trên `/login` (US2) và cơ chế `Cache-Control: no-store` khi đăng xuất (US3) vẫn được giữ nguyên hiệu lực.

**Input**: User description: "http://127.0.0.1:8000/ sao mỗi lần chạy cái này nó lại ra trang điều phối luôn đúng ra phải vào trang login chứ"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Chuyển hướng bảo mật tại cổng vào hệ thống (Priority: P1 - MVP)

Là người dùng hoặc kiểm thử viên truy cập vào địa chỉ gốc của hệ thống, tôi muốn hệ thống yêu cầu xác thực danh tính tại trang đăng nhập trước khi cho phép truy cập vào bất kỳ phân hệ điều phối hay dữ liệu vận hành nào, nhằm đảm bảo an toàn thông tin và tính minh bạch phiên làm việc.

**Why this priority**: Đảm bảo toàn vẹn cổng an ninh hệ thống; người dùng mới hoặc chưa xác thực không bị bất ngờ khi truy cập địa chỉ trang chủ và luôn nhận diện được trạng thái phiên làm việc hiện tại.

**Independent Test**: Mở trình duyệt mới (chưa có phiên đăng nhập), truy cập vào đường dẫn gốc của hệ thống, xác nhận hệ thống tự động đưa người dùng về trang đăng nhập với thông tin rõ ràng thay vì trực tiếp mở màn hình điều phối vận hành.

**Acceptance Scenarios**:

1. **Given** người dùng chưa có phiên làm việc hợp lệ (chưa đăng nhập hoặc đã đăng xuất), **When** truy cập vào địa chỉ gốc của hệ thống (`/`), **Then** hệ thống ngay lập tức chuyển hướng người dùng đến trang đăng nhập (`/login`).
2. **Given** người dùng truy cập trang đăng nhập do chuyển hướng từ đường dẫn gốc, **When** hoàn tất nhập thông tin tài khoản hợp lệ, **Then** hệ thống xác thực thành công và đưa người dùng vào bảng điều khiển tổng quan phù hợp với vai trò của mình.

---

### User Story 2 - Minh bạch hóa trạng thái phiên làm việc và tùy chọn thoát (Priority: P2)

Là người dùng đã đăng nhập trước đó, tôi muốn hệ thống cung cấp tín hiệu rõ ràng về việc tôi đang sử dụng phiên đăng nhập nào, đồng thời cho phép tôi chủ động đăng xuất hoặc chuyển đổi tài khoản một cách dễ dàng ngay khi mở hệ thống.

**Why this priority**: Giúp người dùng phân biệt rõ giữa trường hợp "hệ thống tự động nhớ phiên đăng nhập trước" và trường hợp "hệ thống không yêu cầu đăng nhập", tránh sự cố nhầm lẫn danh tính khi dùng chung máy tính điều hành.

**Independent Test**: Đăng nhập với tài khoản điều phối, đóng trình duyệt rồi mở lại địa chỉ gốc; xác nhận hệ thống hiển thị bảng điều khiển kèm thông báo trạng thái tài khoản đang đăng nhập và nút đăng xuất nổi bật. Bấm đăng xuất để quay lại trang đăng nhập.

**Acceptance Scenarios**:

1. **Given** người dùng đã có phiên đăng nhập hợp lệ còn hiệu lực trong trình duyệt, **When** mở địa chỉ gốc của hệ thống, **Then** hệ thống nhận diện phiên đang hoạt động, điều hướng vào không gian làm việc tương ứng và hiển thị danh tính tài khoản cùng vai trò hiện thời trên thanh điều hướng.
2. **Given** người dùng nhận thấy mình đang trong một phiên đăng nhập trước đó và muốn đăng nhập bằng tài khoản khác, **When** chọn chức năng "Đăng xuất", **Then** phiên làm việc cũ bị hủy hoàn toàn và màn hình chuyển ngay về trang đăng nhập sẵn sàng cho tài khoản mới.

---

### User Story 3 - Kiểm soát thời hạn phiên làm việc và hành vi ghi nhớ (Priority: P3)

Là người quản trị an ninh thông tin, tôi muốn hệ thống có cơ chế kiểm soát thời hạn phiên làm việc hợp lý (ví dụ: phiên kết thúc khi đóng phiên làm việc hoặc sau khoảng thời gian không hoạt động) để ngăn ngừa việc duy trì phiên đăng nhập không mong muốn trên các máy trạm dùng chung.

**Why this priority**: Hạn chế rủi ro an toàn thông tin khi nhân sự đổi ca điều phối hoặc khi máy tính làm việc được sử dụng bởi nhiều người.

**Independent Test**: Để phiên làm việc vượt quá thời gian quy định hoặc đóng hoàn toàn phiên làm việc theo thiết lập phiên ngắn; khi mở lại địa chỉ gốc, hệ thống yêu cầu đăng nhập lại.

**Acceptance Scenarios**:

1. **Given** phiên làm việc đã hết hạn hoặc bị hủy, **When** người dùng mở lại hệ thống, **Then** hệ thống tự động yêu cầu đăng nhập lại tại trang đăng nhập.

---

### Edge Cases

- **Truy cập đường dẫn gốc khi vừa nhấn đăng xuất:** Người dùng vừa bấm "Đăng xuất" sau đó lập tức bấm quay lại (Back) hoặc truy cập lại `/`: hệ thống phải tuyệt đối không tải lại trang điều phối từ bộ nhớ đệm mà phải chuyển thẳng về trang đăng nhập kèm thông báo đã đăng xuất an toàn.
- **Dữ liệu phiên trong trình duyệt bị lỗi hoặc không khớp định dạng:** Hệ thống tự động xóa sạch phiên lỗi và chuyển hướng an toàn về trang đăng nhập thay vì báo lỗi hệ thống.
- **Mở nhiều tab trình duyệt song song:** Khi người dùng thực hiện đăng xuất trên một tab, các tab khác khi tải lại trang gốc phải chuyển hướng về trang đăng nhập.

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống BẮT BUỘC thiết lập trang đăng nhập (`/login`) là điểm đón tiếp mặc định cho mọi yêu cầu truy cập từ người dùng chưa được xác thực.
- **FR-002**: Khi người dùng chưa có phiên làm việc hợp lệ truy cập vào địa chỉ gốc (`/`), hệ thống BẮT BUỘC chuyển hướng ngay lập tức về trang đăng nhập (`/login`).
- **FR-003**: Hệ thống BẮT BUỘC duy trì tính toàn vẹn của cơ chế bảo vệ: không để lộ bất kỳ nội dung dữ liệu vận chuyển, đội xe hay điều phối nào khi chưa xác thực danh tính người dùng.
- **FR-004**: Khi người dùng đã có phiên đăng nhập hợp lệ từ trước truy cập vào địa chỉ gốc (`/`), hệ thống chuyển tiếp đến bảng điều khiển tương ứng với vai trò và BẮT BUỘC hiển thị rõ ràng thông tin danh tính người dùng (Tên người dùng, vai trò) kèm nút "Đăng xuất" trực quan để người dùng nhận biết phiên làm việc hiện tại.
- **FR-005**: Hệ thống BẮT BUỘC cung cấp cơ chế hủy phiên triệt để khi người dùng yêu cầu đăng xuất, đảm bảo lần truy cập tiếp theo vào địa chỉ gốc sẽ hiển thị trang đăng nhập.
- **FR-006**: Hệ thống BẮT BUỘC vô hiệu hóa việc lưu bộ nhớ đệm (Cache-Control: no-store) trên các trang được bảo vệ để ngăn việc nhấn nút "Back" trên trình duyệt hiển thị lại dữ liệu phiên cũ sau khi đã đăng xuất.

### Key Entities

- **Phiên làm việc người dùng (User Session)**: Đại diện cho trạng thái xác thực của người dùng đang tương tác với hệ thống, bao gồm định danh người dùng, vai trò được phân quyền, thời điểm khởi tạo và trạng thái hiệu lực.
- **Điểm truy cập gốc (Root Entry Point)**: Tuyến đường điều hướng ban đầu của hệ thống tiếp nhận mọi truy cập đầu tiên từ người dùng để phân luồng xác thực hoặc vào không gian làm việc.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% các yêu cầu truy cập địa chỉ gốc (`/`) khi chưa xác thực được chuyển hướng đến trang đăng nhập trong thời gian dưới 100 mili-giây.
- **SC-002**: 100% người dùng chưa đăng nhập không thể xem thấy nội dung trang điều phối khi truy cập đường dẫn gốc.
- **SC-003**: Sau khi bấm đăng xuất, 100% các lần truy cập tiếp theo vào đường dẫn gốc đưa người dùng về trang đăng nhập cho đến khi thực hiện đăng nhập mới thành công.
- **SC-004**: Người dùng có thể nhận biết rõ ràng tài khoản đang hoạt động và thực hiện đăng xuất chỉ với 1 thao tác bấm chuột trên giao diện.

---

## Assumptions

- Người dùng truy cập hệ thống thông qua các trình duyệt web hiện đại có hỗ trợ cơ chế lưu trữ phiên làm việc an toàn (Cookie/Session).
- Môi trường kiểm thử có thể sử dụng chế độ ẩn danh (Incognito / Private Window) để mô phỏng hoàn hảo trạng thái người dùng mới truy cập lần đầu chưa có phiên đăng nhập.
- Tài khoản điều phối viên và các tài khoản mẫu khác đã được khởi tạo sẵn trong dữ liệu mẫu để hỗ trợ người dùng trải nghiệm ngay sau khi mở trang đăng nhập.
