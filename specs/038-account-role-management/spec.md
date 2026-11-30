# Feature Specification: Quản lý tài khoản và phân quyền (ADM-02)

**Feature Branch**: `038-account-role-management`

**Created**: 2026-11-29

**Status**: Draft

**Input**: User description: "tạo module cho ADM-02@[d:\PPA.MP08_GROUP3\docs\07_Administration_and_Reporting.pdf]"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Tạo tài khoản nội bộ và bắt buộc đổi mật khẩu lần đầu (Priority: P1)

Là quản trị hệ thống (`ADM`), tôi muốn tạo tài khoản nhân viên mới với tên đăng nhập duy nhất, tên hiển thị, vai trò được giao, trạng thái ban đầu (`ACTIVE` hoặc `LOCKED`) và mật khẩu khởi tạo, đồng thời yêu cầu người dùng đổi mật khẩu trong lần đăng nhập đầu tiên để đảm bảo an toàn tài khoản.

**Why this priority**: Đây là điểm khởi đầu cốt lõi của quản trị tài khoản nội bộ; không có khả năng cấp tài khoản mới với vai trò rõ ràng và mật khẩu an toàn thì hệ thống không thể đưa nhân sự vào vận hành.

**Independent Test**: Quản trị viên `ADM` tạo một tài khoản mới (ví dụ vai trò `SAL`, trạng thái `ACTIVE`, mật khẩu ban đầu), sau đó đăng nhập bằng tài khoản đó để xác nhận hệ thống yêu cầu đổi mật khẩu trước khi truy cập các màn hình nghiệp vụ.

**Acceptance Scenarios**:

1. **Given** quản trị viên `ADM` đang ở màn hình quản lý tài khoản, **When** tạo tài khoản với tên đăng nhập duy nhất, tên hiển thị, ít nhất một vai trò hợp lệ (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`), trạng thái `ACTIVE` và mật khẩu ban đầu đáp ứng chuẩn an toàn, **Then** tài khoản được lưu thành công với cờ bắt buộc đổi mật khẩu ở lần đăng nhập đầu, mật khẩu được lưu dạng băm an toàn và ghi nhận lịch sử thao tác (`BR-17`).
2. **Given** tên đăng nhập đã tồn tại trong hệ thống (không phân biệt hoa/thường hoặc khoảng trắng thừa), **When** `ADM` gửi yêu cầu tạo tài khoản trùng tên đăng nhập, **Then** hệ thống từ chối, chỉ rõ lỗi trùng tên đăng nhập và giữ nguyên dữ liệu hợp lệ đã nhập.
3. **Given** tài khoản mới được tạo với yêu cầu đổi mật khẩu lần đầu, **When** nhân viên đăng nhập thành công bằng mật khẩu ban đầu, **Then** hệ thống chuyển hướng hoặc yêu cầu nhân viên thiết lập mật khẩu mới trước khi sử dụng các chức năng nghiệp vụ; sau khi đổi thành công, cờ bắt buộc đổi mật khẩu được gỡ bỏ.

---

### User Story 2 - Khóa/mở tài khoản, đặt lại mật khẩu và gán/thu hồi vai trò (Priority: P1)

Là quản trị hệ thống (`ADM`), tôi muốn khóa hoặc mở khóa tài khoản, đặt lại mật khẩu khi nhân viên quên mật khẩu, và gán hoặc thu hồi vai trò (hỗ trợ kiêm nhiệm nhiều vai trò) để người dùng chỉ thực hiện đúng nghiệp vụ được giao và mọi thay đổi có hiệu lực ngay lập tức.

**Why this priority**: Việc thu hồi quyền, khóa tài khoản nghỉ việc hoặc đặt lại mật khẩu khi sự cố xảy ra có tác động trực tiếp đến an ninh hệ thống và phải vô hiệu hóa phiên cũ ngay lập tức theo `POL-ADM-001`.

**Independent Test**: Thực hiện khóa tài khoản hoặc đặt lại mật khẩu hoặc thu hồi vai trò của một nhân viên đang có phiên đăng nhập hoạt động, sau đó kiểm tra yêu cầu tiếp theo từ phiên đó bị từ chối hoặc cập nhật quyền ngay lập tức.

**Acceptance Scenarios**:

1. **Given** một nhân viên đang có phiên đăng nhập hoạt động, **When** `ADM` khóa tài khoản (`LOCKED`) hoặc đặt lại mật khẩu cho tài khoản đó, **Then** toàn bộ các phiên đang tồn tại của tài khoản bị vô hiệu hóa ngay lập tức; phiên cũ không thể tiếp tục truy cập, và nếu là đặt lại mật khẩu thì nhân viên phải dùng mật khẩu mới và đổi mật khẩu ở lần đăng nhập tiếp theo.
2. **Given** một tài khoản nhân viên đang hoạt động, **When** `ADM` gán thêm vai trò hoặc thu hồi vai trò hiện có kèm lý do hợp lệ, **Then** quyền hiệu lực mới (tổng hợp các vai trò được gán) có hiệu lực ngay trên yêu cầu tiếp theo mà không cần chờ nhân viên đăng xuất, và thao tác thay đổi vai trò được ghi audit đầy đủ giá trị trước/sau (`BR-17`).
3. **Given** tài khoản `ADM` đang hoạt động và có các giao dịch/lịch sử liên quan, **When** `ADM` muốn ngừng sử dụng tài khoản đó, **Then** hệ thống chỉ cho phép chuyển sang trạng thái khóa/ngừng hoạt động (`LOCKED`/`INACTIVE`), tuyệt đối không cho phép xóa cứng (`BR-16`).

---

### User Story 3 - Bảo vệ tài khoản ADM cuối cùng và tách bạch quyền nghiệp vụ (Priority: P1)

Là quản trị hệ thống (`ADM`) và kiểm toán an toàn, tôi muốn hệ thống ngăn chặn việc tự khóa hoặc gỡ quyền `ADM` của quản trị viên hoạt động cuối cùng, đồng thời đảm bảo tài khoản chỉ có vai trò `ADM` không mặc nhiên có quyền thực hiện giao dịch kinh doanh/vận hành/tài chính nếu chưa được gán vai trò kiêm nhiệm rõ ràng.

**Why this priority**: Mất tài khoản `ADM` hoạt động cuối cùng sẽ khóa chết toàn bộ hệ thống quản trị, còn việc `ADM` mặc nhiên có quyền nghiệp vụ vi phạm nguyên tắc tối thiểu quyền (`Least Privilege`) và tách bạch nhiệm vụ (`NFR-01`).

**Independent Test**: Thử khóa hoặc thu hồi vai trò `ADM` khi chỉ còn 1 tài khoản `ADM` `ACTIVE` (phải bị từ chối), và kiểm tra tài khoản chỉ có `ADM` không thể thu tiền, xác nhận xuất kho hay sửa đơn; kiểm tra ma trận kiểm soát truy cập trực tiếp qua điểm truy cập dữ liệu cho `SAL`, `WHS`, `FIN`, và khách truy cập (`GST`).

**Acceptance Scenarios**:

1. **Given** hệ thống chỉ còn duy nhất một tài khoản có vai trò `ADM` ở trạng thái `ACTIVE`, **When** thực hiện khóa tài khoản đó hoặc thu hồi vai trò `ADM` khỏi tài khoản đó, **Then** hệ thống từ chối thao tác và thông báo rõ lý do bảo vệ quản trị viên hoạt động cuối cùng.
2. **Given** một tài khoản chỉ được gán duy nhất vai trò `ADM`, **When** tài khoản này truy cập hoặc thực hiện thao tác ghi nhận thu tiền, xác nhận phiếu xuất kho, phân công xe/tài xế, hoặc chỉnh sửa đơn dịch vụ, **Then** hệ thống từ chối quyền truy cập; tài khoản chỉ được phép thực hiện nghiệp vụ đó khi được `ADM` gán thêm vai trò nghiệp vụ tương ứng và có ghi nhận audit.
3. **Given** các tài khoản thuộc từng vai trò riêng lẻ (`SAL`, `WHS`, `FIN`) và người dùng chưa đăng nhập (`GST`), **When** kiểm tra truy cập trực tiếp vào các chức năng trái quyền, **Then** `SAL` không thể xác nhận (`POSTED`) phiếu kho, `WHS` không thể ghi nhận khoản thu, `FIN` không thể phân công xe, và `GST` không thể đọc dữ liệu nội bộ.

---

### User Story 4 - Tra cứu danh sách tài khoản, lọc theo trạng thái/vai trò và ghi nhận audit (Priority: P2)

Là quản trị hệ thống (`ADM`), tôi muốn xem danh sách tài khoản, tìm kiếm theo tên đăng nhập hoặc tên hiển thị, lọc theo vai trò và trạng thái để dễ dàng rà soát nhân sự đang hoạt động hoặc bị khóa.

**Why this priority**: Hỗ trợ vận hành quản trị hằng ngày nhanh chóng khi số lượng tài khoản tăng lên, bổ trợ trực tiếp cho các thao tác tạo/khóa/phân quyền ở mức P1.

**Independent Test**: Mở trang danh sách tài khoản dưới quyền `ADM`, tìm kiếm theo từ khóa và lọc theo vai trò/trạng thái, xác nhận kết quả hiển thị chính xác và không lộ dữ liệu nhạy cảm (mật khẩu băm, token).

**Acceptance Scenarios**:

1. **Given** quản trị viên `ADM` truy cập danh mục tài khoản, **When** tìm kiếm theo tên đăng nhập/tên hiển thị hoặc lọc theo vai trò và trạng thái (`ACTIVE`/`LOCKED`), **Then** hệ thống hiển thị danh sách khớp điều kiện kèm thông tin vai trò, trạng thái, thời điểm cập nhật gần nhất, và tuyệt đối không hiển thị mật khẩu hay chuỗi băm.
2. **Given** một người dùng nội bộ không có vai trò `ADM` (ví dụ `SAL`, `DSP`, `WHS`, `FIN`, `MGR`), **When** người dùng này truy cập trang hoặc dữ liệu quản lý tài khoản và phân quyền, **Then** hệ thống từ chối truy cập với thông báo không đủ quyền.

---

### Edge Cases

- Khi hai quản trị viên `ADM` cùng chỉnh sửa vai trò hoặc trạng thái của cùng một tài khoản đồng thời, hệ thống phải kiểm tra xung đột dữ liệu (hoặc khóa cập nhật an toàn) để không âm thầm ghi đè trạng thái của nhau.
- Khi tài khoản bị khóa tạm thời do đăng nhập sai 5 lần (từ `ADM-01`) hoặc bị `ADM` khóa chủ động (`LOCKED`), nếu `ADM` thực hiện mở khóa (`ACTIVE`), trạng thái khóa đăng nhập tạm thời cũng được xóa sạch để nhân viên đăng nhập lại bình thường.
- Khi mật khẩu mới do người dùng đổi trùng với mật khẩu vừa bị đặt lại hoặc không đạt độ phức tạp tối thiểu (theo `POL-ADM-001`), hệ thống phải từ chối và hướng dẫn rõ ràng.
- Khi `ADM` tạo hoặc cập nhật tài khoản có nhiều vai trò (kiêm nhiệm), quyền hiệu lực của người dùng là hợp (union) của tất cả vai trò đang được gán, và nếu bất kỳ vai trò nào bị thu hồi thì quyền tương ứng mất hiệu lực ngay ở yêu cầu tiếp theo.
- Tên đăng nhập chứa khoảng trắng đầu/cuối hoặc chữ hoa/thường khác nhau phải được chuẩn hóa nhất quán khi kiểm tra tính duy nhất.
- Không hiển thị nút hoặc liên kết quản lý tài khoản trên thanh điều hướng đối với các vai trò không có `ADM`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép vai trò `ADM` xem danh sách, tìm kiếm theo tên đăng nhập/tên hiển thị và lọc tài khoản theo vai trò và trạng thái (`ACTIVE`, `LOCKED`).
- **FR-002**: Hệ thống PHẢI cho phép `ADM` tạo tài khoản mới với tên đăng nhập duy nhất (1–100 ký tự, loại bỏ khoảng trắng đầu/cuối), tên hiển thị (1–200 ký tự), danh sách một hoặc nhiều vai trò hợp lệ (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`), trạng thái ban đầu (`ACTIVE` hoặc `LOCKED`), và mật khẩu khởi tạo đáp ứng quy định an toàn mật khẩu (`POL-ADM-001`).
- **FR-003**: Hệ thống PHẢI đánh dấu yêu cầu đổi mật khẩu ở lần đăng nhập đầu tiên cho tài khoản mới tạo và tài khoản vừa được đặt lại mật khẩu; người dùng chưa hoàn tất đổi mật khẩu bắt buộc KHÔNG được truy cập các chức năng nghiệp vụ nội bộ khác.
- **FR-004**: Hệ thống PHẢI cho phép `ADM` khóa (`LOCKED`) hoặc mở khóa (`ACTIVE`) tài khoản kèm lý do khi khóa; khi tài khoản chuyển sang `LOCKED`, toàn bộ phiên đăng nhập hiện có của tài khoản đó PHẢI bị vô hiệu hóa ngay lập tức và mọi yêu cầu tiếp theo bị từ chối.
- **FR-005**: Hệ thống PHẢI cho phép `ADM` đặt lại mật khẩu cho tài khoản kèm lý do; thao tác đặt lại mật khẩu PHẢI vô hiệu hóa toàn bộ các phiên đang tồn tại của tài khoản đó và bật lại cờ bắt buộc đổi mật khẩu ở lần đăng nhập tiếp theo.
- **FR-006**: Hệ thống PHẢI cho phép `ADM` gán hoặc thu hồi một hoặc nhiều vai trò trên tài khoản kèm lý do; sự thay đổi vai trò PHẢI có hiệu lực ngay trên yêu cầu hệ thống tiếp theo của người dùng mà không cần đăng xuất lại.
- **FR-007**: Hệ thống PHẢI hỗ trợ một tài khoản sở hữu nhiều vai trò đồng thời (kiêm nhiệm), trong đó quyền hiệu lực là tổng hợp các quyền của mọi vai trò đang được gán.
- **FR-008**: Hệ thống PHẢI chặn mọi thao tác khóa tài khoản hoặc thu hồi vai trò `ADM` nếu thao tác đó làm hệ thống không còn bất kỳ tài khoản `ADM` nào ở trạng thái `ACTIVE`.
- **FR-009**: Hệ thống TUYỆT ĐỐI KHÔNG cho phép xóa cứng (hard delete) tài khoản đã từng phát sinh lịch sử đăng nhập, thay đổi hoặc giao dịch nghiệp vụ (`BR-16`).
- **FR-010**: Hệ thống PHẢI tách bạch quyền `ADM` với các vai trò nghiệp vụ (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`): tài khoản chỉ mang vai trò `ADM` KHÔNG được phép thực hiện thao tác kinh doanh, điều phối, kho hoặc thu tiền.
- **FR-011**: Hệ thống PHẢI thực thi kiểm soát quyền nghiêm ngặt ở lớp xử lý phía máy chủ đối với mọi thao tác đọc/ghi nội bộ (`NFR-01`), đảm bảo: `SAL` không xác nhận (`POSTED`) phiếu kho, `WHS` không ghi nhận khoản thu, `FIN` không phân công xe/tài xế, và khách truy cập (`GST` / chưa đăng nhập) không đọc được dữ liệu nội bộ.
- **FR-012**: Mọi thao tác tạo tài khoản, khóa/mở khóa, đặt lại mật khẩu, đổi mật khẩu lần đầu và gán/thu hồi vai trò PHẢI được ghi nhận vào nhật ký kiểm toán (`BR-17`) gồm người thực hiện, thời gian (`Asia/Ho_Chi_Minh`), đối tượng, hành động, giá trị trước/sau (trừ giá trị mật khẩu/secret) và lý do.
- **FR-013**: Hệ thống TUYỆT ĐỐI KHÔNG lưu, hiển thị hoặc ghi nhật ký mật khẩu bản rõ, chuỗi băm mật khẩu hay thông tin phiên nhạy cảm trong giao diện người dùng hoặc phản hồi dữ liệu (`NFR-02`, `NFR-08`).

### Key Entities *(include if feature involves data)*

- **Tài khoản người dùng (`User`)**: Đại diện cho nhân sự nội bộ, gồm tên đăng nhập duy nhất, tên hiển thị, mật khẩu đã băm, trạng thái (`ACTIVE`/`LOCKED`), cờ bắt buộc đổi mật khẩu lần đầu, mốc phiên hiệu lực (`session_version` hoặc tương đương để vô hiệu hóa phiên cũ tức thì), và các mốc thời gian tạo/cập nhật.
- **Vai trò gán cho tài khoản (`UserRoleAssignment`)**: Liên kết giữa tài khoản người dùng và một hoặc nhiều mã vai trò hợp lệ (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`), cho phép gán/thu hồi độc lập và tính tổng quyền hiệu lực.
- **Nhật ký thay đổi tài khoản & phân quyền (`AccountAuditLog`)**: Lưu vết bất biến mọi sự kiện tạo tài khoản, khóa/mở, đặt lại mật khẩu, đổi mật khẩu, và thay đổi danh sách vai trò kèm người thực hiện, thời điểm, giá trị trước/sau và lý do.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Quản trị viên `ADM` hoàn thành việc tạo mới tài khoản kèm gán vai trò và mật khẩu ban đầu trong dưới 60 giây.
- **SC-002**: 100% thao tác khóa tài khoản, đặt lại mật khẩu hoặc thu hồi vai trò làm mất hiệu lực quyền/phiên cũ ngay ở yêu cầu tiếp theo (0 trường hợp phiên cũ tiếp tục thao tác được).
- **SC-003**: 100% thử nghiệm bảo mật trực tiếp theo ma trận `NFR-01` (`ADM`-only không thực hiện được nghiệp vụ, `SAL` không `POSTED` phiếu kho, `WHS` không ghi thu, `FIN` không phân xe, `GST` không đọc dữ liệu nội bộ) đều bị chặn chính xác.
- **SC-004**: 100% thao tác thử khóa hoặc gỡ quyền `ADM` của tài khoản quản trị hoạt động cuối cùng đều bị hệ thống ngăn chặn thành công.
- **SC-005**: 100% thay đổi về tài khoản và phân quyền đều có bản ghi audit đầy đủ người thực hiện, thời gian, giá trị trước/sau và lý do, không lộ mật khẩu hay secret.

## Assumptions

- Danh sách 6 vai trò nội bộ cố định gồm `SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM` theo tài liệu `00_Overall_SRS.pdf`; khách truy cập (`GST`) không có tài khoản nội bộ.
- Hệ thống kế thừa cơ chế xác thực phiên từ `ADM-01` (đã triển khai ở `037-login-and-session-management`), bao gồm chính sách khóa tạm sau 5 lần đăng nhập sai trong 15 phút, hết hạn phiên sau 30 phút không hoạt động và vô hiệu hóa phiên khi đăng xuất/khóa tài khoản.
- Một tài khoản có thể đồng thời giữ nhiều vai trò (ví dụ `MGR` + `FIN`, hoặc `ADM` + `MGR`) và giao diện/quyền truy cập hợp nhất theo tổng quyền của các vai trò đang giữ.
- Độ dài mật khẩu tối thiểu khi tạo mới, đặt lại hoặc tự đổi mật khẩu tuân theo quy chuẩn an toàn tối thiểu (ít nhất 8 ký tự, tránh mật khẩu rỗng hoặc chỉ chứa khoảng trắng) theo `POL-ADM-001`.
- Múi giờ hiển thị chuẩn là `Asia/Ho_Chi_Minh`.
