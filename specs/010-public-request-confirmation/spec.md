# Feature Specification: Website Công Khai - Nhận Mã, Token Tra Cứu và Hướng Dẫn Sau Khi Gửi (PUB-03)

**Feature Branch**: `010-public-request-confirmation`

**Created**: 2026-11-27

**Status**: Draft

**Input**: User description: "Tạo module cho PUB03 theo docs/01_Public_Website.pdf và docs/00_Overall_SRS.pdf - Nhận mã và hướng dẫn sau khi gửi"

## User Scenarios & Testing *(mandatory)*

<!--
  Phạm vi đặc tả này triển khai PUB-03 (Nhận mã và hướng dẫn sau khi gửi) trong 01_Public_Website.pdf,
  mở rộng trực tiếp luồng xác nhận sau khi gửi từ PUB-02 (009-public-service-request) và thực thi
  các yêu cầu bảo mật cốt lõi của NFR-03, NFR-08, BR-01, BR-17, BR-18.
-->

### User Story 1 - Nhận mã yêu cầu, tóm tắt xác nhận và hướng dẫn phân biệt trạng thái (Priority: P1)

Là khách hàng vừa gửi thành công yêu cầu dịch vụ (`GST`), tôi muốn nhìn thấy ngay mã yêu cầu duy nhất, thời điểm tiếp nhận, loại dịch vụ, tóm tắt nhu cầu đã gửi, thông tin liên hệ công ty và thông báo phân biệt rõ "đã tiếp nhận nhu cầu" với "đã xác nhận cung cấp dịch vụ" để nắm chắc hồ sơ đã vào hệ thống và biết bước tiếp theo.

**Why this priority**: Đảm bảo sự minh bạch tức thì cho khách hàng vừa hoàn tất biểu mẫu PUB-02, tránh hiểu nhầm rằng gửi form đồng nghĩa với đã giữ xe hoặc đã chốt giá.

**Independent Test**: Gửi thành công một yêu cầu dịch vụ bất kỳ (Vận tải, Thuê xe hoặc Kho); kiểm tra trang xác nhận hiển thị đủ mã yêu cầu, thời điểm (múi giờ hệ thống), loại dịch vụ, tóm tắt nhu cầu, thông tin liên hệ công ty và thông điệp khẳng định chưa giữ xe hay chốt giá.

**Acceptance Scenarios**:

1. **Given** khách hàng vừa gửi thành công yêu cầu dịch vụ, **When** màn hình xác nhận sau khi gửi được hiển thị, **Then** màn hình hiển thị đầy đủ mã yêu cầu duy nhất, thời điểm tiếp nhận (`Asia/Ho_Chi_Minh`), loại dịch vụ, tóm tắt nhu cầu đã gửi và thông tin liên hệ chính thức của công ty.
2. **Given** khách hàng đang đọc thông báo xác nhận sau khi gửi, **When** xem nội dung hướng dẫn, **Then** thông báo phân biệt rõ giữa **đã tiếp nhận yêu cầu tư vấn** với **đã xác nhận cung cấp dịch vụ**, đồng thời tuyệt đối không khẳng định đã giữ xe hoặc đã chốt báo giá.

---

### User Story 2 - Cấp và bảo vệ token tra cứu 128-bit ngay trên trang gửi thành công (Priority: P1)

Là khách hàng vừa gửi yêu cầu dịch vụ, tôi muốn được cấp ngay một token tra cứu ngẫu nhiên bảo mật ngay trên trang xác nhận (không cần chờ SMS hay email) cùng hướng dẫn cần lưu giữ riêng token để có thể tự tra cứu tiến độ hồ sơ về sau mà không bị lộ thông tin qua đường dẫn hay nhật ký hệ thống.

**Why this priority**: Đây là trọng tâm bảo mật của `PUB-03` và `NFR-03`: bảo vệ hồ sơ tra cứu công khai bằng khóa ngẫu nhiên tối thiểu 128 bit lưu dạng băm một chiều, ngăn chặn rò rỉ token qua URL, lịch sử trình duyệt hoặc nhật ký kỹ thuật (`NFR-08`).

**Independent Test**: Gửi thành công một yêu cầu mới; kiểm tra trang xác nhận hiển thị token tra cứu kèm giải thích cần lưu giữ riêng và nút sao chép thuận tiện; kiểm tra thanh địa chỉ URL hoàn toàn không chứa token; kiểm tra cơ sở dữ liệu chỉ lưu giá trị băm một chiều (không lưu token gốc) và nhật ký hệ thống không ghi token gốc.

**Acceptance Scenarios**:

1. **Given** yêu cầu được lưu thành công, **When** hiển thị trang xác nhận, **Then** hệ thống cấp và hiển thị một token tra cứu ngẫu nhiên có độ dài tối thiểu 128 bit ngay trên trang xác nhận (không bắt buộc gửi qua SMS/email), kèm giải thích khách cần lưu giữ riêng token để tra cứu về sau.
2. **Given** token tra cứu được sinh ra cho yêu cầu, **When** hệ thống lưu trữ và điều hướng sang trang xác nhận, **Then** hệ thống chỉ lưu bản băm mật mã của token (không lưu token bản rõ), tuyệt đối không gắn token vào địa chỉ URL và không ghi token vào bất kỳ nhật ký hệ thống nào (`NFR-03`, `NFR-08`).
3. **Given** quá trình lưu yêu cầu gặp thất bại, **When** hệ thống xử lý lỗi gửi biểu mẫu, **Then** hệ thống không được hiển thị mã yêu cầu giả hay token tra cứu giả, đồng thời cho phép khách thử gửi lại mà không tạo bản ghi đôi.

---

### User Story 3 - Thu hồi và cấp lại token tra cứu bởi nhân viên Kinh doanh sau xác minh thủ công (Priority: P2)

Là nhân viên Kinh doanh (`SAL`), khi khách hàng báo làm mất token hoặc nghi ngờ lộ token tra cứu và đã được tôi xác minh danh tính thủ công, tôi muốn thu hồi token cũ và cấp một token tra cứu mới cho yêu cầu đó (có lưu vết kiểm toán) để khách tiếp tục theo dõi tiến độ an toàn mà token cũ bị vô hiệu hóa ngay lập tức.

**Why this priority**: Hoàn thiện vòng đời bảo mật token theo đúng yêu cầu của `NFR-03` ("có thể thu hồi/cấp lại bởi SAL sau xác minh thủ công") và `BR-17` (lưu nhật ký thao tác), đảm bảo khách mất token vẫn có phương án khôi phục an toàn.

**Independent Test**: Đăng nhập bằng tài khoản `SAL`, thực hiện thao tác thu hồi/cấp lại token cho một yêu cầu kèm lý do xác minh; xác nhận token mới được trả về một lần cho `SAL` cung cấp cho khách, bản băm mới ghi đè và làm mất hiệu lực bản băm cũ, lịch sử thao tác ghi nhận người thực hiện/thời điểm/lý do (không chứa token gốc), và các vai trò khác không có quyền `SAL` bị từ chối.

**Acceptance Scenarios**:

1. **Given** nhân viên `SAL` đã xác minh thủ công thông tin khách hàng cho một mã yêu cầu hợp lệ, **When** thực hiện thao tác thu hồi và cấp lại token kèm lý do, **Then** hệ thống vô hiệu hóa ngay token cũ, sinh token ngẫu nhiên mới tối thiểu 128 bit, lưu bản băm mới, hiển thị token mới một lần để `SAL` chuyển cho khách và ghi nhận nhật ký thao tác (`BR-17`) không chứa giá trị token gốc (`NFR-08`).
2. **Given** người dùng chưa đăng nhập hoặc không thuộc vai trò `SAL` (ví dụ: `GST`, `DSP`, `WHS`, `FIN`), **When** gửi yêu cầu thu hồi hoặc cấp lại token tra cứu, **Then** hệ thống từ chối truy cập và không làm thay đổi dữ liệu token hiện tại.

---

### Edge Cases

- **Lưu yêu cầu thất bại do lỗi hệ thống hoặc lỗi xác thực:** Tuyệt đối không tạo hoặc hiển thị mã yêu cầu giả hay token tra cứu giả; giữ nguyên khả năng thử lại an toàn không sinh bản ghi trùng (`PUB-03` AC #4).
- **Khách tải lại trang xác nhận hoặc nhấn quay lại (Back) sau khi đã rời trang / đóng phiên:** Khi phiên xác nhận vừa gửi không còn hiệu lực hoặc khách đã bắt đầu gửi yêu cầu mới, token bản rõ không thể truy xuất lại từ dữ liệu đã băm; hướng dẫn khách liên hệ bộ phận Kinh doanh (`SAL`) để xác minh thủ công và cấp lại token nếu quên lưu (`NFR-03`).
- **Nhân viên `SAL` bấm thu hồi/cấp lại khi token cũ chưa từng tồn tại hoặc đã bị thu hồi trước đó:** Hệ thống vẫn có thể cấp token mới hợp lệ, đánh dấu thời điểm thu hồi/cấp lại mới nhất và ghi nhận lý do vào nhật ký.
- **Nhân viên `SAL` cấp lại token nhưng bỏ trống lý do xác minh thủ công:** Hệ thống từ chối thao tác và yêu cầu nhập rõ lý do xác minh thủ công (`BR-17`).
- **Hiển thị token dài trên màn hình nhỏ (`390 px`):** Token tra cứu phải tự ngắt dòng hợp lý hoặc nằm trong khung dễ đọc kèm nút sao chép, không làm tràn ngang toàn trang (`NFR-06`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Ngay khi yêu cầu dịch vụ được lưu thành công từ website công khai, hệ thống PHẢI sinh một token tra cứu ngẫu nhiên có độ entropy tối thiểu 128 bit gắn với mã yêu cầu đó (`NFR-03`).
- **FR-002**: Hệ thống PHẢI lưu trữ token tra cứu dưới dạng hàm băm mật mã một chiều (kèm trạng thái hiệu lực / thu hồi và dấu thời gian cấp); tuyệt đối không lưu token bản rõ vào cơ sở dữ liệu.
- **FR-003**: Trên màn hình xác nhận sau khi gửi thành công, hệ thống PHẢI hiển thị: mã yêu cầu duy nhất, thời điểm tiếp nhận (`Asia/Ho_Chi_Minh`), loại dịch vụ, tóm tắt nhu cầu đã gửi, thông tin liên hệ công ty và token tra cứu vừa cấp kèm hướng dẫn giải thích khách cần lưu giữ riêng (`PUB-03`, `NFR-03`).
- **FR-004**: Việc cấp token PHẢI thực hiện trực tiếp trên trang gửi thành công mà không bắt buộc phải gửi qua SMS hay email (`NFR-03`).
- **FR-005**: Hệ thống TUYỆT ĐỐI KHÔNG đưa token tra cứu vào đường dẫn URL (path hoặc query string) và TUYỆT ĐỐI KHÔNG ghi token tra cứu bản rõ vào nhật ký kỹ thuật hay nhật ký kiểm toán (`NFR-03`, `NFR-08`).
- **FR-006**: Màn hình xác nhận PHẢI hiển thị thông báo phân biệt rõ giữa trạng thái **đã tiếp nhận nhu cầu** với **đã xác nhận cung cấp dịch vụ**, không khẳng định đã giữ xe hay chốt báo giá.
- **FR-007**: Khi quá trình lưu yêu cầu thất bại, hệ thống PHẢI không hiển thị mã yêu cầu giả hoặc token tra cứu giả và cho phép khách thử lại an toàn mà không tạo bản ghi đôi.
- **FR-008**: Hệ thống PHẢI cung cấp chức năng cho vai trò `SAL` thực hiện thu hồi token hiện tại và/hoặc cấp lại token tra cứu mới (tối thiểu 128 bit, lưu bản băm mới, vô hiệu hóa tức thì bản băm cũ) sau khi nhập lý do xác minh thủ công (`NFR-03`, `BR-17`).
- **FR-009**: Hệ thống PHẢI kiểm soát quyền ở backend cho chức năng thu hồi/cấp lại token: chỉ vai trò `SAL` được phép thực hiện; mọi truy cập trái quyền từ vai trò khác hoặc chưa đăng nhập PHẢI bị từ chối.
- **FR-010**: Mọi thao tác thu hồi hoặc cấp lại token bởi `SAL` PHẢI ghi nhận nhật ký kiểm toán gồm người thực hiện, thời điểm, mã yêu cầu, loại hành động và lý do xác minh thủ công (`BR-17`), không bao gồm giá trị token bản rõ (`NFR-08`).
- **FR-011**: Màn hình xác nhận sau khi gửi cùng khung hiển thị token và nút sao chép PHẢI hiển thị rõ ràng, không che khuất thao tác hoặc tràn ngang toàn trang trên cả desktop (`1366×768`) và mobile (`390 px`) theo `NFR-06`.

### Key Entities *(include if feature involves data)*

- **Bản ghi Token Tra Cứu Yêu Cầu (Request Lookup Token Record)**: Gắn với một `ServiceRequest`, gồm giá trị băm mật mã của token, thời điểm cấp hiện hành, trạng thái hiệu lực/thu hồi (`ACTIVE` / `REVOKED`), thời điểm thu hồi (nếu có) và tham chiếu nhân viên thực hiện cấp lại gần nhất. Tuyệt đối không lưu token bản rõ.
- **Nhật ký Quản lý Token (Lookup Token Audit Log)**: Ghi nhận lịch sử cấp ban đầu, thu hồi và cấp lại token cho từng yêu cầu (ai thực hiện, khi nào, hành động gì, lý do xác minh thủ công) phục vụ đối soát `BR-17` mà không lưu token bản rõ.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% các yêu cầu dịch vụ gửi thành công qua website công khai được cấp token ngẫu nhiên đạt độ mạnh tối thiểu 128 bit ngay trên màn hình xác nhận mà không phụ thuộc SMS/email.
- **SC-002**: 100% token tra cứu chỉ được lưu dưới dạng băm một chiều; 0% xuất hiện token bản rõ trong đường dẫn URL, bản lưu trữ cơ sở dữ liệu hay tệp nhật ký hệ thống (`NFR-03`, `NFR-08`).
- **SC-003**: 100% các trường hợp lưu thất bại không sinh mã yêu cầu giả hoặc token tra cứu giả trên giao diện trả về.
- **SC-004**: 100% thao tác thu hồi/cấp lại token bởi vai trò `SAL` vô hiệu hóa hoàn toàn token cũ ngay lập tức và ghi nhận đủ dấu vết kiểm toán (`BR-17`); 100% truy cập từ vai trò không phải `SAL` bị chặn tại backend.
- **SC-005**: Màn hình xác nhận và token hiển thị sạch đẹp, không tràn ngang ở cả hai kích thước `1366×768` và `390 px` (`NFR-06`).

## Assumptions

- Đặc tả này kế thừa trực tiếp bảng `ServiceRequest` và luồng `/requests/new` → `/requests/confirmation` vừa được xây dựng trong `009-public-service-request` (`PUB-02`).
- Khi vừa gửi thành công trên trình duyệt, token bản rõ chỉ được truyền qua vùng lưu trữ phiên an toàn tạm thời để hiển thị một lần trên màn hình xác nhận (và xóa khỏi phiên khi khách rời sang phiên gửi mới hoặc kết thúc phiên); sau thời điểm đó hệ thống không thể khôi phục lại token bản rõ mà chỉ cho phép `SAL` thu hồi và cấp lại token mới.
- Trang tra cứu tiến độ công khai dùng cặp `(mã yêu cầu / mã đơn, token)` và cơ chế chặn 10 lần tra cứu thất bại/IP trong 15 phút thuộc phạm vi **PUB-04** sẽ sử dụng trực tiếp bản băm token do **PUB-03** tạo và quản lý.
- Trong giao diện quản trị nội bộ dành cho `SAL` trước khi module đầy đủ của `02_Sales_and_Service_Orders` hoàn thiện, cần có điểm vào tối giản (và API bảo vệ theo vai trò `SAL`) để `SAL` tìm theo mã yêu cầu và thực hiện thu hồi/cấp lại token phục vụ kiểm thử và vận hành `NFR-03`.
- Giao diện tuân thủ hệ thống thiết kế trực quan thống nhất của dự án theo Hiến pháp dự án (`.specify/memory/constitution.md`).
