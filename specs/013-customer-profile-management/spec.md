# Feature Specification: Customer Profile Management (SAL-01)

**Feature Branch**: `[013-customer-profile-management]`  
**Created**: 2026-11-28  
**Status**: Draft  
**Input**: User description: "tạo module SAL-01 trong @docs/02_Sales_and_Service_Orders.pdf" (`SAL-01`, `SOP-SAL-001`; `docs/00_Overall_SRS.pdf` - `BR-01`, `BR-16`, `BR-17`, `BR-18`, `NFR-01`, `NFR-06`, `NFR-08`, `NFR-12`, Mục 5 Customer Schema)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Nhân viên Kinh doanh (`SAL`) tạo, tìm kiếm và cập nhật hồ sơ khách hàng nhất quán (Priority: P1)

Là nhân viên kinh doanh (`SAL`), tôi muốn tạo mới, tìm kiếm, lọc và chỉnh sửa hồ sơ khách hàng (`Cá nhân` hoặc `Doanh nghiệp`) với mã khách hàng duy nhất do hệ thống cấp để các dịch vụ vận tải, thuê xe và kho sử dụng thống nhất thông tin liên hệ chính xác.

**Why this priority**: Hồ sơ khách hàng là dữ liệu gốc bắt buộc để đối chiếu yêu cầu dịch vụ (`SAL-02`), phát hành báo giá (`SAL-04`) và tạo đơn dịch vụ (`SAL-06`).

**Independent Test**: Đăng nhập với vai trò `SAL`, tạo mới một hồ sơ khách hàng doanh nghiệp với đầy đủ tên, người liên hệ, số điện thoại hợp lệ, email và địa chỉ; tìm kiếm/lọc khách hàng trên danh sách theo mã, tên hoặc số điện thoại và cập nhật thông tin liên hệ với kiểm tra bảo toàn dữ liệu nhập khi có lỗi trường bắt buộc.

**Acceptance Scenarios**:

1. **Given** nhân viên `SAL` truy cập chức năng tạo hồ sơ khách hàng mới, **When** nhập đầy đủ phân loại (`Cá nhân`/`Doanh nghiệp`), tên khách hàng (`1–200` ký tự), người liên hệ (`1–200` ký tự), số điện thoại hợp lệ (`8–15` chữ số sau chuẩn hóa), email/địa chỉ/ghi chú hợp lệ và gửi lưu, **Then** hệ thống cấp một **mã khách hàng duy nhất bất biến** (`BR-01`), lưu hồ sơ ở trạng thái `ACTIVE`, ghi nhận lịch sử tạo mới (`BR-17`) và hiển thị hồ sơ trong danh mục.
2. **Given** `SAL` gửi biểu mẫu tạo hoặc cập nhật bị thiếu tên khách hàng, thiếu người liên hệ, số điện thoại không hợp lệ, email sai định dạng hoặc chứa ký tự kịch bản nguy hiểm (`NFR-12`), **When** hệ thống kiểm tra dữ liệu, **Then** hệ thống từ chối lưu, chỉ rõ từng trường cần sửa và giữ nguyên toàn bộ dữ liệu hợp lệ nhân viên đã nhập.
3. **Given** hồ sơ khách hàng đã tồn tại ở trạng thái `ACTIVE` và `SAL` mở danh sách khách hàng trên màn hình công việc (`1366×768`), **When** tìm kiếm theo mã khách hàng, tên, người liên hệ, số điện thoại đã chuẩn hóa hoặc lọc theo trạng thái/phân loại, **Then** danh sách trả về đúng tập hồ sơ khớp cùng phân trang rõ ràng (`NFR-06`).
4. **Given** `SAL` đang chỉnh sửa thông tin liên hệ của một khách hàng trong khi một nhân viên khác vừa cập nhật và lưu hồ sơ đó trước, **When** `SAL` bấm lưu phiên bản cũ, **Then** hệ thống phát hiện xung đột phiên bản thay đổi và yêu cầu tải lại hồ sơ mới nhất chứ không âm thầm ghi đè dữ liệu của người lưu trước.

---

### User Story 2 - Cảnh báo trùng điện thoại/email và Chặn tự động gộp khách hàng (Priority: P1)

Là nhân viên kinh doanh (`SAL`) và tổ chức vận hành, tôi muốn hệ thống tự động phát hiện khi số điện thoại đã chuẩn hóa hoặc email của khách hàng đang tạo trùng với hồ sơ sẵn có để cảnh báo rõ ràng, cho phép nhân viên chọn dùng lại hồ sơ cũ hoặc xác nhận tạo hồ sơ riêng biệt kèm lý do bắt buộc, tuyệt đối không tự động gộp khách hàng.

**Why this priority**: Quy ước kiểm tra trong `SRS tổng thể` và `SAL-01` nghiêm cấm tự gộp khách hàng khi trùng số điện thoại/email (vì một người có thể đại diện nhiều pháp nhân/chi nhánh khác nhau hoặc nhập nhầm số), tránh trộn lẫn công nợ và lịch sử giao dịch giữa các chủ thể khác nhau.

**Independent Test**: Tạo trước khách hàng A với SĐT `0912345678` và email `contact@congtya.vn`. Sau đó thử tạo khách hàng B trùng SĐT (kể cả viết dưới dạng `+84 912-345-678`) hoặc trùng email (không phân biệt hoa/thường): xác nhận hệ thống không tự gộp và dừng lại hiển thị cảnh báo danh sách hồ sơ nghi trùng kèm tùy chọn "Chọn hồ sơ sẵn có" hoặc "Xác nhận tạo riêng với lý do"; chỉ khi nhập lý do hợp lệ mới lưu được hồ sơ B tách biệt và ghi nhận lý do vào nhật ký lịch sử.

**Acceptance Scenarios**:

1. **Given** trên hệ thống đã có một hoặc nhiều hồ sơ khách hàng có số điện thoại chuẩn hóa hoặc email khớp với dữ liệu đang tạo mới (kể cả hồ sơ đó đang `ACTIVE` hoặc `INACTIVE`), **When** nhân viên `SAL` bấm lưu tạo mới mà chưa xác nhận tạo riêng, **Then** hệ thống không tạo bản ghi mới ngay, hiển thị cảnh báo kèm thông tin tóm tắt các hồ sơ trùng khớp (mã, tên, phân loại, người liên hệ, SĐT, email, trạng thái) để nhân viên kiểm tra và lựa chọn chuyển sang dùng hồ sơ sẵn có.
2. **Given** nhân viên `SAL` nhận cảnh báo trùng lặp và quyết định vẫn phải tạo hồ sơ khách hàng độc lập (ví dụ công ty con dùng chung hotline tổng đài hoặc cá nhân đại diện hai đơn vị), **When** nhân viên chọn xác nhận tạo riêng nhưng bỏ trống hoặc nhập lý do quá ngắn, **Then** hệ thống từ chối tạo mới và yêu cầu ghi rõ lý do tạo riêng.
3. **Given** nhân viên `SAL` chọn xác nhận tạo riêng kèm lý do rõ ràng, **When** gửi lưu lại, **Then** hệ thống tạo hồ sơ mới với **mã khách hàng mới độc lập** (không tự gộp dữ liệu sang hồ sơ cũ) và lưu đầy đủ lý do xác nhận tạo riêng vào nhật ký kiểm toán (`BR-17`).
4. **Given** nhân viên `SAL` đang cập nhật thông tin liên hệ của một khách hàng sẵn có làm phát sinh trùng số điện thoại/email với một hồ sơ khác, **When** nhân viên lưu thay đổi mà chưa xác nhận giữ trùng kèm lý do, **Then** hệ thống cũng cảnh báo tương tự để tránh nhầm lẫn dữ liệu khách hàng.

---

### User Story 3 - Ngừng hoạt động hồ sơ không xóa lịch sử, Chặn tạo đơn mới và Bảo toàn Snapshot đơn đã chốt (Priority: P1)

Là nhân viên kinh doanh (`SAL`) và Quản lý (`MGR`), tôi muốn ngừng hoạt động (`INACTIVE`) những khách hàng không còn giao dịch mà vẫn tra cứu được toàn bộ yêu cầu/đơn lịch sử, đồng thời đảm bảo hồ sơ ngừng hoạt động không thể dùng để lập đơn mới và mọi chỉnh sửa thông tin khách hàng không âm thầm làm sai lệch snapshot giao dịch của các đơn đã chốt.

**Why this priority**: Đảm bảo tuân thủ tuyệt đối `BR-16` (không xóa cứng đối tượng đã tham chiếu giao dịch), ngăn chặn phát sinh giao dịch mới cho khách ngừng hợp tác, và giữ tính toàn vẹn chứng từ kế toán/đối soát trên đơn hàng đã xác nhận.

**Independent Test**: Gắn yêu cầu và thông tin đơn đã chốt (có snapshot khách hàng tại thời điểm chốt đơn) với khách hàng X; sửa tên/SĐT/địa chỉ của khách hàng X -> kiểm tra snapshot trên đơn đã chốt và thông tin ban đầu trên yêu cầu `WEBSITE` vẫn giữ nguyên như lúc chốt; chuyển khách hàng X sang `INACTIVE` với lý do -> kiểm tra mọi yêu cầu/đơn cũ vẫn tra cứu được và kiểm tra quy tắc chặn tạo đơn/gắn đơn mới cho khách hàng `INACTIVE`.

**Acceptance Scenarios**:

1. **Given** một khách hàng đang ở trạng thái `ACTIVE`, **When** nhân viên `SAL` thực hiện chuyển trạng thái sang `INACTIVE` kèm lý do bắt buộc, **Then** hồ sơ chuyển sang `INACTIVE`, ghi nhận nhật ký người thực hiện/thời điểm/trạng thái trước-sau/lý do (`BR-17`) và toàn bộ lịch sử yêu cầu dịch vụ/đơn liên quan vẫn được lưu giữ nguyên vẹn (`BR-16`).
2. **Given** nhân viên `SAL` cố gắng ngừng hoạt động một hồ sơ nhưng không nhập lý do hoặc cố tình xóa cứng hồ sơ khách hàng, **When** gửi thao tác, **Then** hệ thống từ chối xóa cứng và yêu cầu lý do hợp lệ để chuyển sang `INACTIVE`.
3. **Given** một khách hàng đang ở trạng thái `INACTIVE`, **When** có yêu cầu kiểm tra điều kiện lập đơn dịch vụ mới hoặc gắn khách hàng vào luồng lập đơn/báo giá mới, **Then** hệ thống chặn không cho phép tạo đơn mới với khách hàng ngừng hoạt động và trả thông báo rõ ràng.
4. **Given** khách hàng đã có đơn dịch vụ đã chốt lưu sẵn snapshot thông tin khách hàng (tên, người liên hệ, SĐT, địa chỉ tại thời điểm chốt) hoặc yêu cầu nguồn `WEBSITE`, **When** `SAL` cập nhật tên, người liên hệ, số điện thoại hay địa chỉ mới trên hồ sơ khách hàng, **Then** hồ sơ khách hàng được cập nhật cho các giao dịch tương lai nhưng **snapshot trên các đơn đã chốt và dữ liệu gốc yêu cầu `WEBSITE` không bị âm thầm thay đổi**.

---

### User Story 4 - Xem chi tiết liên kết Yêu cầu/Đơn, Nhật ký thay đổi (`BR-17`) và Kiểm soát quyền nghiêm ngặt (`NFR-01`, `BR-18`) (Priority: P2)

Là nhân viên kinh doanh (`SAL`) hoặc Quản lý (`MGR`), tôi muốn từ trang chi tiết khách hàng tra cứu được danh sách các yêu cầu dịch vụ và đơn dịch vụ liên quan cùng nhật ký kiểm toán thay đổi hồ sơ, đồng thời đảm bảo đúng ranh giới quyền theo vai trò (`SAL` thao tác, `MGR` chỉ xem, các vai trò khác và khách ngoài bị chặn hoàn toàn).

**Why this priority**: Giúp nhân viên kinh doanh nắm trọn bối cảnh giao dịch của từng khách hàng trên một màn hình thống nhất, phục vụ hậu kiểm `MGR`, và ngăn chặn rò rỉ dữ liệu khách hàng sang bộ phận không liên quan (`NFR-01`, `BR-18`).

**Independent Test**: Gắn 2 yêu cầu (`ServiceRequest`) và thông tin đơn liên kết cho một khách hàng; đăng nhập `SAL` xem đầy đủ danh sách yêu cầu/đơn liên quan và bảng nhật ký `BR-17`; đăng nhập `MGR` xác nhận xem được danh sách/chi tiết khách hàng ở chế độ chỉ đọc (bị chặn `403` khi cố tạo/sửa/ngừng hoạt động); thử truy cập bằng `DSP`, `ADM` hoặc chưa đăng nhập xác nhận bị từ chối ở cả giao diện web và API (`NFR-01`); xác nhận tra cứu công khai `PUB-04` không bao giờ làm lộ hồ sơ khách hàng này (`BR-18`).

**Acceptance Scenarios**:

1. **Given** nhân viên `SAL` mở trang chi tiết một hồ sơ khách hàng đã gắn các yêu cầu dịch vụ và/hoặc đơn dịch vụ, **When** xem hồ sơ, **Then** hệ thống hiển thị đầy đủ thông tin khách hàng, khu vực tra cứu danh sách yêu cầu (mã yêu cầu, nguồn, loại dịch vụ, trạng thái, ngày tạo) và đơn dịch vụ liên quan (mã đơn, loại dịch vụ, trạng thái), cùng bảng lịch sử thay đổi `BR-17` theo múi giờ `Asia/Ho_Chi_Minh`.
2. **Given** người dùng có vai trò `MGR`, **When** truy cập danh sách và chi tiết khách hàng, **Then** được phép xem thông tin khách hàng, các yêu cầu/đơn liên quan và nhật ký kiểm toán ở chế độ chỉ đọc; mọi thao tác tạo, sửa hoặc đổi trạng thái khách hàng từ tài khoản `MGR` đều bị chặn ở backend (`NFR-01`).
3. **Given** người dùng chưa đăng nhập hoặc chỉ có vai trò `DSP` hoặc `ADM`, **When** truy cập bất kỳ màn hình hoặc kênh trao đổi dữ liệu quản lý khách hàng nào, **Then** hệ thống từ chối truy cập ngay tại tầng kiểm soát quyền (`NFR-01`).
4. **Given** khách hàng vãng lai (`GST`) tra cứu tiến độ ở phân hệ công khai (`PUB-04`), **When** xem tiến độ một yêu cầu/đơn đã gắn hồ sơ khách hàng, **Then** dữ liệu hồ sơ khách hàng nội bộ (mã khách hàng, danh sách SĐT/email, địa chỉ, ghi chú nội bộ khách hàng, lý do tạo riêng) tuyệt đối không bị tiết lộ ra ngoài (`BR-18`).

---

### Edge Cases

- **Chuẩn hóa số điện thoại khi đối chiếu trùng lặp:** Các cách viết khác nhau của cùng một số điện thoại (ví dụ `0912 345 678`, `0912-345-678`, `+84 912 345 678`, `+840912345678`) phải được chuẩn hóa đồng nhất trước khi kiểm tra trùng lặp, tránh bỏ sót cảnh báo.
- **Email so sánh không phân biệt chữ hoa/thường và khoảng trắng:** `Contact@Company.VN ` và `contact@company.vn` được coi là trùng nhau khi phát hiện cảnh báo trùng lặp; email để trống (`null`) không được coi là trùng với các hồ sơ khác cũng bỏ trống email.
- **Trùng với chính bản ghi đang chỉnh sửa:** Khi `SAL` cập nhật ghi chú hoặc địa chỉ của chính khách hàng A mà giữ nguyên SĐT/email hiện có của A, hệ thống không được cảnh báo nhầm rằng A đang trùng với chính mình.
- **Kích hoạt lại hồ sơ (`INACTIVE` ➔ `ACTIVE`):** Khi khách hàng quay lại hợp tác, `SAL` có thể chuyển từ `INACTIVE` về `ACTIVE` kèm lý do và được ghi nhật ký `BR-17`, từ đó được phép sử dụng để tạo yêu cầu/đơn mới trở lại.
- **Ngừng hoạt động khách hàng đang có yêu cầu/đơn cũ đang xử lý:** Các yêu cầu hoặc đơn đã tạo từ trước vẫn tiếp tục được xem/tra cứu bình thường; quy tắc chỉ chặn không tạo **đơn mới** cho hồ sơ đã `INACTIVE`.
- **Mã khách hàng sau khi tạo (`BR-01`):** Mọi yêu cầu cố tình truyền mã khách hàng khác để sửa đè mã đã cấp đều phải bị bỏ qua hoặc từ chối.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI quản lý thực thể Hồ sơ Khách hàng (`Customer`) với đầy đủ các thuộc tính: mã khách hàng duy nhất tự động cấp (`CUS-...`, bất biến sau khi tạo theo `BR-01`), phân loại khách hàng (`INDIVIDUAL` cá nhân hoặc `BUSINESS` doanh nghiệp), tên khách hàng (`1–200` ký tự), người liên hệ (`1–200` ký tự), số điện thoại gốc và số điện thoại chuẩn hóa (`8–15` chữ số, cho phép dấu `+` đầu), email tùy chọn, địa chỉ tùy chọn, ghi chú nội bộ tối đa `2.000` ký tự, trạng thái (`ACTIVE` / `INACTIVE`) và số phiên bản phục vụ kiểm soát cập nhật đồng thời.
- **FR-002**: Hệ thống PHẢI kiểm tra bắt buộc các trường: phân loại, tên khách hàng, người liên hệ và số điện thoại hợp lệ; loại bỏ khoảng trắng thừa đầu/cuối; kiểm tra định dạng email nếu được cung cấp; làm sạch/chặn đầu vào chứa thẻ HTML hoặc mã kịch bản nguy hiểm (`NFR-12`); khi có lỗi phải chỉ rõ trường lỗi và giữ nguyên dữ liệu hợp lệ đã nhập.
- **FR-003**: Hệ thống PHẢI kiểm tra trùng lặp theo **số điện thoại chuẩn hóa** và **email không rỗng** trên toàn bộ hồ sơ hiện có (trừ chính bản ghi đang sửa); khi phát hiện trùng, hệ thống TUYỆT ĐỐI KHÔNG tự động gộp khách hàng mà PHẢI trả về cảnh báo kèm danh sách tóm tắt các hồ sơ trùng khớp để `SAL` lựa chọn sử dụng hồ sơ cũ hoặc xác nhận tạo riêng kèm **lý do tạo riêng** bắt buộc.
- **FR-004**: Khi `SAL` xác nhận tạo/lưu riêng bất chấp trùng SĐT/email với lý do hợp lệ, hệ thống PHẢI cấp mã khách hàng mới độc lập (hoặc giữ nguyên hồ sơ độc lập) và ghi nhận lý do tạo riêng vào nhật ký kiểm toán (`BR-17`).
- **FR-005**: Hệ thống PHẢI hỗ trợ chuyển đổi trạng thái hồ sơ giữa `ACTIVE` và `INACTIVE` kèm lý do bắt buộc (`BR-17`), nghiêm cấm xóa cứng (`BR-16`), bảo toàn toàn bộ lịch sử hồ sơ và giao dịch liên quan khi ở trạng thái `INACTIVE`.
- **FR-006**: Hệ thống PHẢI cung cấp quy tắc nghiệp vụ kiểm tra tính sẵn sàng của khách hàng khi tạo đơn mới (hoặc gắn vào quy trình lập đơn): hồ sơ ở trạng thái `INACTIVE` TUYỆT ĐỐI KHÔNG được phép dùng để tạo đơn dịch vụ mới.
- **FR-007**: Hệ thống PHẢI liên kết rõ ràng yêu cầu dịch vụ (`ServiceRequest`) và snapshot thông tin khách hàng trên đơn/giao dịch đã chốt để mọi thao tác chỉnh sửa hồ sơ khách hàng về sau **không làm thay đổi âm thầm** snapshot của các đơn đã chốt hoặc thông tin gốc do khách gửi từ website (`PUB-02`).
- **FR-008**: Hệ thống PHẢI cho phép tra cứu từ màn hình chi tiết khách hàng danh sách các yêu cầu dịch vụ (`ServiceRequest`) và đơn dịch vụ liên quan thuộc khách hàng đó trong phạm vi quyền của người xem.
- **FR-009**: Hệ thống PHẢI kiểm soát xung đột cập nhật đồng thời (phiên bản hồ sơ): nếu hai người cùng mở và một người đã lưu thay đổi trước, thao tác lưu sau trên phiên bản cũ PHẢI bị từ chối kèm thông báo yêu cầu tải lại hồ sơ, không được âm thầm ghi đè.
- **FR-010**: Mọi thao tác tạo mới, xác nhận tạo riêng khi trùng, chỉnh sửa thông tin và chuyển trạng thái `ACTIVE`/`INACTIVE` PHẢI được ghi nhận đồng thời vào nhật ký bất biến (`BR-17`) gồm: người thực hiện, thời điểm (`Asia/Ho_Chi_Minh`), hành động, tóm tắt thay đổi trước/sau và lý do (khi tạo riêng hoặc đổi trạng thái).
- **FR-011**: Hệ thống PHẢI cung cấp danh sách khách hàng có hỗ trợ lọc (theo trạng thái `ACTIVE`/`INACTIVE`, phân loại cá nhân/doanh nghiệp), tìm kiếm theo mã/tên/người liên hệ/điện thoại/email và phân trang (`NFR-06`).
- **FR-012**: Phân quyền tại backend PHẢI được kiểm soát nghiêm ngặt theo `NFR-01` và `00_Overall_SRS.pdf`: vai trò `SAL` có quyền xem và thao tác đầy đủ; vai trò `MGR` chỉ có quyền xem (read-only); các vai trò khác (`DSP`, `ADM`) và khách chưa đăng nhập (`GST`) bị từ chối hoàn toàn ở cả giao diện và API; đồng thời thông tin nội bộ khách hàng không được rò rỉ ra kênh tra cứu công khai `PUB-04` (`BR-18`).

### Key Entities *(include if feature involves data)*

- **Hồ sơ Khách hàng (`Customer`)**: Thực thể trung tâm lưu định danh bất biến (`customer_code`), phân loại (`INDIVIDUAL`/`BUSINESS`), tên, người liên hệ, điện thoại gốc & chuẩn hóa, email, địa chỉ, ghi chú, trạng thái (`ACTIVE`/`INACTIVE`) và phiên bản cập nhật đồng thời.
- **Nhật ký Thay đổi Hồ sơ Khách hàng (`CustomerAuditLog`)**: Ghi nhận bất biến mọi sự kiện tạo mới, tạo riêng bất chấp trùng, cập nhật thông tin và chuyển trạng thái (`BR-17`) gắn với người thực hiện và mốc thời gian `Asia/Ho_Chi_Minh`.
- **Liên kết Yêu cầu & Snapshot Đơn Dịch vụ (`ServiceRequest` / `OrderCustomerSnapshot`)**: Gắn tham chiếu tùy chọn từ yêu cầu dịch vụ về khách hàng đã đối chiếu và lưu giữ bất biến bản chụp thông tin khách hàng tại thời điểm chốt đơn (không bị thay đổi âm thầm khi hồ sơ `Customer` thay đổi).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% thao tác tạo mới và cập nhật hồ sơ hợp lệ bởi `SAL` đều sinh mã khách hàng duy nhất bất biến (`BR-01`), chuẩn hóa SĐT nhất quán và hiển thị ngay trong kết quả tìm kiếm/lọc theo mã, tên hoặc SĐT dưới 2 giây.
- **SC-002**: 100% trường hợp tạo mới (hoặc cập nhật gây trùng) có số điện thoại chuẩn hóa hoặc email khớp với khách hàng sẵn có đều nhận được cảnh báo trùng lặp và `0` trường hợp hệ thống tự động gộp hồ sơ (`0%` gộp ngầm).
- **SC-003**: 100% nỗ lực tạo đơn mới gắn khách hàng `INACTIVE` hoặc xóa cứng khách hàng đều bị chặn ở tầng xử lý nghiệp vụ; `100%` snapshot của đơn đã chốt và dữ liệu gốc của yêu cầu website giữ nguyên không đổi sau khi chỉnh sửa thông tin hồ sơ khách hàng.
- **SC-004**: 100% xung đột cập nhật đồng thời từ hai phiên làm việc song song bị phát hiện và ngăn ghi đè âm thầm nhờ kiểm soát phiên bản.
- **SC-005**: 100% thay đổi hồ sơ khách hàng tạo ra đầy đủ bản ghi nhật ký `BR-17`, và `100%` truy cập trái quyền (`MGR` ghi dữ liệu, `DSP`/`ADM`/`GST` đọc hoặc ghi) bị từ chối tại backend (`NFR-01`) với `0` rò rỉ thông tin khách hàng ra kênh công khai (`BR-18`).
- **SC-006**: Giao diện danh sách và chi tiết khách hàng hiển thị rõ ràng, lọc và phân trang hoạt động chuẩn xác ở kích thước màn hình công việc `1366×768` (`NFR-06`), bảo toàn dữ liệu đã nhập khi phát sinh lỗi kiểm tra.

## Assumptions

- **Quyền hạn `SAL` và `MGR` theo `SRS tổng thể`**: `SAL` là vai trò duy nhất mặc định được thao tác (tạo, sửa, ngừng hoạt động) trên hồ sơ khách hàng `SAL-01`; `MGR` có quyền xem toàn bộ danh sách, chi tiết, lịch sử yêu cầu/đơn và nhật ký audit `BR-17` ở chế độ chỉ đọc; nếu muốn nhân viên quản lý thực hiện thao tác `SAL` phải gán thêm vai trò hoặc dùng tài khoản `SAL`.
- **Liên kết tới Đơn dịch vụ trước khi triển khai `SAL-04`–`SAL-06`**: Tại thời điểm triển khai `SAL-01`, hệ thống đã có `ServiceRequest` (`PUB-02`/`04`) và trường `order_code` 1-1 trên yêu cầu; do đó `SAL-01` sẽ gắn tham chiếu `customer_id` lên `ServiceRequest` và thiết kế cơ chế/thực thể lưu giữ snapshot đơn dịch vụ chuẩn bị sẵn sàng cho `SAL-04`/`SAL-06` cũng như hỗ trợ tra cứu đầy đủ yêu cầu và đơn liên quan của khách hàng ngay trong `SAL-01`.
- **Không bắt buộc email và địa chỉ khi tạo khách hàng nhanh**: Theo `00_Overall_SRS.pdf` Mục 5, chỉ `tên`, `người liên hệ`, `điện thoại` (và `loại khách hàng`) là bắt buộc; `email`, `địa chỉ`, `ghi chú` là tùy chọn.
