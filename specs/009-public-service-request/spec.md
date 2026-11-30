# Feature Specification: Website Công Khai - Gửi Yêu Cầu Dịch Vụ (PUB-02)

**Feature Branch**: `009-public-service-request`

**Created**: 2026-11-27

**Status**: Draft

**Input**: User description: "Tạo module PUB-02 theo docs/01_Public_Website.pdf và docs/00_Overall_SRS.pdf - Gửi yêu cầu dịch vụ"

## User Scenarios & Testing *(mandatory)*

<!--
  Phạm vi đặc tả này tập trung vào PUB-02 (Gửi yêu cầu dịch vụ) trong tài liệu 01_Public_Website.pdf,
  kế thừa điểm vào tiếp nhận từ PUB-01 (008-public-website-info) và tuân thủ các quy tắc nghiệp vụ
  BR-01, BR-02, BR-07, BR-10, BR-18 cùng yêu cầu an toàn NFR-06, NFR-12.
-->

### User Story 1 - Gửi yêu cầu dịch vụ theo đúng nhóm dịch vụ (Priority: P1)

Là khách hàng (`GST`) chưa đăng nhập, tôi muốn điền thông tin liên hệ và mô tả chi tiết nhu cầu cho một trong ba dịch vụ (Vận tải nội địa, Thuê xe không kèm tài xế, hoặc Kho lưu ngắn hạn) trên biểu mẫu trực tuyến để công ty tiếp nhận yêu cầu ở trạng thái mới (`NEW`) và liên hệ tư vấn.

**Why this priority**: Đây là mục tiêu cốt lõi của PUB-02 (ưu tiên Must), biến nhu cầu tìm hiểu từ PUB-01 thành yêu cầu dịch vụ thực tế trong hệ thống để bộ phận Kinh doanh (`SAL`) tiếp nhận xử lý.

**Independent Test**: Mở biểu mẫu gửi yêu cầu (trực tiếp hoặc đi từ một trang dịch vụ của PUB-01 để loại dịch vụ được chọn sẵn), điền đủ thông tin chung và các trường bắt buộc tương ứng cho từng loại dịch vụ (Vận tải / Thuê xe / Kho), tích xác nhận thông tin sử dụng dữ liệu và gửi; xác nhận hệ thống tạo đúng một yêu cầu ở trạng thái `NEW` có nguồn `WEBSITE` mà chưa tạo khách hàng chính thức, báo giá, đơn hàng hoặc giữ xe.

**Acceptance Scenarios**:

1. **Given** khách truy cập biểu mẫu gửi yêu cầu hợp lệ (chưa đăng nhập, hoặc đi từ trang dịch vụ của PUB-01 với loại dịch vụ được chọn sẵn), **When** khách chọn dịch vụ **Vận tải** và nhập đủ thông tin chung cùng điểm lấy, điểm giao, mô tả hàng, khối lượng ước tính (kg > 0), thời gian lấy dự kiến (ở hiện tại hoặc tương lai), và xác nhận mục đích sử dụng dữ liệu, **Then** hệ thống lưu một yêu cầu mới ở trạng thái `NEW`, nguồn `WEBSITE`, cấp mã yêu cầu duy nhất (`BR-01`) và không tự động tạo khách hàng chính thức, báo giá, đơn dịch vụ hay giữ xe.
2. **Given** khách chọn dịch vụ **Thuê xe**, **When** nhập đủ thông tin chung cùng loại xe/tải trọng mong muốn, thời gian bắt đầu/kết thúc dự kiến (ở hiện tại/tương lai và kết thúc sau bắt đầu theo `BR-07`), mục đích sử dụng và xác nhận sử dụng dữ liệu, **Then** hệ thống lưu một yêu cầu `NEW` nguồn `WEBSITE` với đầy đủ thông tin thuê xe.
3. **Given** khách chọn dịch vụ **Kho**, **When** nhập đủ thông tin chung cùng tên/mô tả hàng, ít nhất một dòng hàng có số lượng nguyên dương và đơn vị đếm cố định (`BR-10`), thời gian nhập/xuất dự kiến hợp lệ và xác nhận sử dụng dữ liệu, **Then** hệ thống lưu một yêu cầu `NEW` nguồn `WEBSITE` và giữ nguyên từng dòng đơn vị mà không cộng gộp hoặc quy đổi chéo đơn vị.

---

### User Story 2 - Kiểm tra dữ liệu đầu vào và xác nhận sử dụng thông tin liên hệ (Priority: P1)

Là khách hàng đang điền biểu mẫu trực tuyến, tôi muốn được giải thích rõ mục đích thu thập thông tin liên hệ và nhận phản hồi chỉ rõ trường sai hoặc thiếu (mà không làm mất các thông tin hợp lệ đã nhập) khi nhập thiếu, sai định dạng hoặc chưa đồng ý xác nhận dữ liệu.

**Why this priority**: Đảm bảo dữ liệu nhu cầu đầu vào sạch ngay từ đầu theo quy ước kiểm tra của SRS tổng thể, tuân thủ chính sách sử dụng thông tin khách hàng (`POL-COM-001`, `POL-PUB-001`) và tránh tạo hồ sơ rác hoặc trải nghiệm phải nhập lại toàn bộ biểu mẫu.

**Independent Test**: Thử gửi biểu mẫu khi bỏ trống trường bắt buộc theo dịch vụ, nhập số điện thoại không hợp lệ, nhập khối lượng/số lượng không dương, nhập khoảng thời gian kết thúc trước bắt đầu, hoặc chưa tích xác nhận sử dụng dữ liệu; xác nhận hệ thống không tạo yêu cầu, chỉ rõ từng trường lỗi và giữ nguyên các giá trị hợp lệ đã nhập.

**Acceptance Scenarios**:

1. **Given** biểu mẫu thiếu trường bắt buộc theo loại dịch vụ đã chọn, sai định dạng số điện thoại/email, sai khoảng thời gian (quá khứ hoặc kết thúc <= bắt đầu) hoặc khối lượng/số lượng không hợp lệ, **When** khách bấm gửi, **Then** hệ thống không tạo yêu cầu, hiển thị thông báo lỗi chỉ rõ từng trường cần sửa và giữ nguyên toàn bộ dữ liệu hợp lệ khách đã nhập.
2. **Given** trang gửi yêu cầu hiển thị phần giải thích mục đích liên hệ tư vấn và bộ phận phụ trách hỗ trợ, **When** khách chưa tích chọn xác nhận đã đọc thông tin sử dụng dữ liệu liên hệ mà bấm gửi, **Then** hệ thống không hoàn tất việc gửi và yêu cầu khách xác nhận trước khi tiếp tục.

---

### User Story 3 - Chống gửi trùng khi mạng chậm và chống lạm dụng / mã độc (Priority: P1)

Là khách hàng gặp tình trạng mạng chậm và bấm gửi nhiều lần hoặc hệ thống đối mặt với gửi tự động/dữ liệu chứa mã script, tôi muốn hệ thống đảm bảo mỗi lần gửi chỉ sinh một hồ sơ duy nhất, làm sạch/vô hiệu hóa dữ liệu chứa script nguy hiểm và giới hạn tần suất gửi bất thường theo `NFR-12`.

**Why this priority**: Ngăn ngừa tạo hồ sơ trùng lặp khi khách bấm nút gửi liên tiếp lúc mạng lag, đồng thời bảo vệ an toàn hệ thống công khai trước tấn công XSS và spam.

**Independent Test**: Gửi liên tiếp hai lần cùng một khóa thao tác của biểu mẫu; xác nhận chỉ một yêu cầu được tạo và cả hai lần đều trả về cùng một kết quả. Thực hiện gửi vượt quá 5 lần/IP trong 10 phút và gửi đầu vào chứa thẻ script/chuỗi quá dài; xác nhận bị chặn tạm thời với thông báo thử lại và script không được thực thi.

**Acceptance Scenarios**:

1. **Given** mạng chậm khiến khách bấm gửi lại nhiều lần trong cùng một lần điền biểu mẫu (cùng khóa thao tác gửi), **When** hệ thống nhận các lần gửi lặp đó, **Then** hệ thống chỉ tạo duy nhất một hồ sơ yêu cầu và trả về cùng kết quả tiếp nhận; khi khách chủ động bắt đầu một lần gửi mới có chủ đích thì được cấp khóa thao tác mới.
2. **Given** cùng một địa chỉ IP gửi vượt quá 5 yêu cầu mới trong vòng 10 phút, **When** thực hiện lượt gửi tiếp theo, **Then** hệ thống từ chối tạo thêm yêu cầu và hiển thị thông báo yêu cầu thử lại sau (`NFR-12`), trong khi vẫn không làm gián đoạn việc xem các trang giới thiệu công khai.
3. **Given** người dùng nhập chuỗi chứa mã script/HTML nguy hiểm hoặc vượt quá giới hạn độ dài quy định vào các trường văn bản, **When** gửi và hiển thị lại biểu mẫu hoặc tóm tắt xác nhận, **Then** mã script không bị thực thi dưới dạng kịch bản nguy hiểm và dữ liệu vượt độ dài bị từ chối rõ ràng (`NFR-12`).

---

### User Story 4 - Hiển thị thông tin tiếp nhận ban đầu sau khi gửi thành công (Priority: P2)

Là khách hàng vừa gửi thành công yêu cầu dịch vụ, tôi muốn thấy ngay mã yêu cầu duy nhất cùng tóm tắt thông tin đã gửi và lời nhắc phân biệt rõ giữa "đã tiếp nhận nhu cầu" với "đã chốt giá hoặc giữ xe" để yên tâm chờ nhân viên Kinh doanh liên hệ.

**Why this priority**: Cung cấp phản hồi tức thì, minh bạch ngay sau thao tác gửi ở PUB-02 và tạo điểm nối tự nhiên cho tính năng cấp token tra cứu bảo mật của PUB-03.

**Independent Test**: Gửi thành công một yêu cầu hợp lệ; xác nhận màn hình kết quả hiển thị mã yêu cầu duy nhất, thời điểm tiếp nhận (múi giờ hệ thống), loại dịch vụ, tóm tắt nhu cầu và ghi chú khẳng định yêu cầu mới ở trạng thái tiếp nhận tư vấn, chưa giữ xe hoặc chốt giá.

**Acceptance Scenarios**:

1. **Given** yêu cầu được lưu thành công, **When** chuyển sang màn hình kết quả tiếp nhận, **Then** khách nhìn thấy mã yêu cầu duy nhất, thời điểm tiếp nhận, loại dịch vụ, tóm tắt nhu cầu đã gửi, kênh liên hệ hỗ trợ của công ty và thông báo phân biệt rõ đây mới là xác nhận đã tiếp nhận yêu cầu (chưa phải giữ xe hay chốt báo giá).

---

### Edge Cases

- **Thay đổi loại dịch vụ khi đang điền biểu mẫu:** Khi khách chuyển đổi qua lại giữa Vận tải, Thuê xe và Kho trên giao diện, các trường bắt buộc tương ứng phải cập nhật rõ ràng theo dịch vụ đang chọn và hệ thống chỉ kiểm tra/lưu trường thuộc dịch vụ cuối cùng được gửi (`BR-02`).
- **Số điện thoại trùng với yêu cầu hoặc khách hàng trước đó:** Hệ thống vẫn tiếp nhận bình thường mà **không tự động gộp khách hàng** hay suy ra thông tin khách hàng nội bộ từ số điện thoại trùng khớp (tuân thủ quy ước kiểm tra trong `00_Overall_SRS.pdf` và `BR-18`).
- **Lưu thất bại do sự cố tạm thời:** Nếu quá trình lưu yêu cầu gặp lỗi, hệ thống không được hiển thị mã yêu cầu giả và phải cho phép khách thử gửi lại với cùng dữ liệu mà không sinh bản ghi đôi.
- **Nhiều dòng hàng cho dịch vụ Kho:** Khi khách thêm nhiều dòng hàng (ví dụ: 10 kiện và 3 pallet) hoặc thử xóa hết dòng hàng đến 0 dòng, hệ thống phải đảm bảo còn tối thiểu 1 dòng hợp lệ có số lượng nguyên dương và đơn vị đếm cố định (`BR-10`), không tự động cộng dồn hai đơn vị khác nhau.
- **Hiển thị trên thiết bị di động (`390 px`) và máy tính (`1366×768`):** Biểu mẫu, danh sách dòng hàng kho, thông báo lỗi từng trường và ô xác nhận dữ liệu phải hiển thị đầy đủ, dễ thao tác, không tràn ngang toàn trang (`NFR-06`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép khách truy cập (`GST`) chưa đăng nhập mở biểu mẫu gửi yêu cầu dịch vụ (hỗ trợ chọn sẵn loại dịch vụ khi điều hướng từ trang dịch vụ/liên hệ của PUB-01).
- **FR-002**: Biểu mẫu gửi yêu cầu PHẢI thu thập đầy đủ nhóm thông tin chung gồm: loại dịch vụ (`Vận tải`, `Thuê xe`, `Kho`), tên khách hàng/tổ chức (1–200 ký tự), người liên hệ (1–200 ký tự), điện thoại liên hệ (bắt buộc, cho phép dấu `+` đầu và 8–15 chữ số sau chuẩn hóa), email tùy chọn (đúng định dạng nếu nhập), ghi chú tùy chọn (tối đa 2.000 ký tự) và xác nhận bắt buộc đã đọc thông tin sử dụng dữ liệu liên hệ.
- **FR-003**: Hệ thống PHẢI kiểm tra các trường bắt buộc bổ sung phụ thuộc loại dịch vụ đã chọn (`BR-02`):
  - **Vận tải**: Điểm lấy, điểm giao, tên/mô tả hàng, khối lượng ước tính (kg > 0), thời gian lấy dự kiến (hiện tại/tương lai); thể tích và yêu cầu bảo quản là tùy chọn.
  - **Thuê xe**: Loại xe/tải trọng mong muốn, thời gian bắt đầu và kết thúc dự kiến (hiện tại/tương lai, kết thúc > bắt đầu theo `BR-07`), mục đích sử dụng.
  - **Kho**: Tên/mô tả hàng, ít nhất một dòng hàng gồm số lượng nguyên dương và đơn vị đếm cố định (`BR-10`), thời gian nhập/xuất dự kiến (hiện tại/tương lai, thời gian xuất không trước thời gian nhập); khối lượng ước tính (kg > 0 nếu nhập) là tùy chọn.
- **FR-004**: Khi dữ liệu gửi lên hợp lệ, hệ thống PHẢI lưu một yêu cầu dịch vụ mới ở trạng thái `NEW`, nguồn `WEBSITE`, cấp mã yêu cầu duy nhất bất biến (`BR-01`) và lưu toàn bộ dữ liệu theo dịch vụ; tuyệt đối không tự động tạo khách hàng chính thức (`Customer`), báo giá (`Quote`), đơn dịch vụ (`ServiceOrder`) hoặc lịch giữ xe (`ResourceBooking`).
- **FR-005**: Khi có bất kỳ trường nào thiếu, sai định dạng, sai khoảng thời gian hoặc số lượng không hợp lệ, hệ thống PHẢI từ chối tạo yêu cầu, chỉ rõ từng trường cần sửa và giữ nguyên các dữ liệu hợp lệ người dùng đã nhập.
- **FR-006**: Hệ thống PHẢI hiển thị nội dung giải thích rõ ràng mục đích sử dụng thông tin liên hệ và bộ phận phụ trách hỗ trợ ngay trên trang gửi yêu cầu; không cho phép hoàn tất gửi nếu khách chưa tích chọn xác nhận đã đọc thông tin sử dụng dữ liệu.
- **FR-007**: Hệ thống PHẢI hỗ trợ cơ chế chống gửi trùng theo khóa thao tác cho mỗi lần gửi: khi khách bấm gửi lại cùng một lần điền biểu mẫu (ví dụ do mạng chậm), hệ thống chỉ tạo duy nhất một hồ sơ và trả về cùng kết quả tiếp nhận; khi khách bắt đầu một lượt gửi mới có chủ đích thì được cấp khóa thao tác mới.
- **FR-008**: Hệ thống PHẢI áp dụng giới hạn tần suất gửi yêu cầu mới tối đa **5 yêu cầu / IP trong 10 phút** (`NFR-12`) kèm thông báo thử lại rõ ràng khi vượt ngưỡng, mà không chặn người dùng xem các trang giới thiệu công khai của PUB-01.
- **FR-009**: Hệ thống PHẢI loại bỏ khoảng trắng đầu/cuối chuỗi đầu vào, kiểm soát độ dài tối đa và vô hiệu hóa/làm sạch mọi nội dung chứa script hoặc HTML nguy hiểm trước khi lưu hoặc hiển thị lại (`NFR-12`).
- **FR-010**: Hệ thống PHẢI không thực hiện tự động gộp hồ sơ khách hàng theo số điện thoại trùng khớp và không để lộ bất kỳ thông tin khách hàng, ghi chú nội bộ hay dữ liệu vận hành nào ra phản hồi công khai (`BR-18`).
- **FR-011**: Sau khi lưu yêu cầu thành công, hệ thống PHẢI hiển thị màn hình xác nhận đã tiếp nhận gồm mã yêu cầu duy nhất, thời điểm tiếp nhận (theo múi giờ `Asia/Ho_Chi_Minh`), loại dịch vụ, tóm tắt nhu cầu và lời nhắc phân biệt đã tiếp nhận với đã xác nhận dịch vụ / giữ xe / chốt giá; khi lưu thất bại không được hiển thị mã thành công giả.
- **FR-012**: Giao diện biểu mẫu và trang xác nhận tiếp nhận PHẢI hiển thị đầy đủ, không che khuất thao tác hay tràn ngang toàn trang ở cả kích thước máy tính (`1366×768`) lẫn điện thoại (`390 px`) theo `NFR-06`.

### Key Entities *(include if feature involves data)*

- **Yêu cầu dịch vụ (ServiceRequest)**: Đại diện cho nhu cầu do khách hàng gửi từ website công khai hoặc nội bộ, gồm mã yêu cầu duy nhất, loại dịch vụ (`Vận tải` / `Thuê xe` / `Kho`), nguồn (`WEBSITE`), thông tin liên hệ ban đầu (tên khách hàng/tổ chức, người liên hệ, điện thoại đã chuẩn hóa, email tùy chọn), ghi chú, cờ xác nhận sử dụng dữ liệu cùng thời điểm xác nhận, khóa chống gửi trùng theo lần gửi, chi tiết nhu cầu theo loại dịch vụ, trạng thái hiện tại (`NEW`) và lịch sử thời gian tạo.
- **Dòng hàng dự kiến kho (RequestLotLine)**: Chi tiết từng dòng hàng thuộc yêu cầu dịch vụ `Kho`, gồm mô tả/quy cách (nếu có), đơn vị đếm cố định (ví dụ: kiện, thùng, pallet) và số lượng nguyên dương theo `BR-10`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% biểu mẫu hợp lệ cho cả 3 loại dịch vụ (`Vận tải`, `Thuê xe`, `Kho`) tạo thành công đúng 1 yêu cầu ở trạng thái `NEW` nguồn `WEBSITE` và 0% tự động phát sinh khách hàng chính thức, báo giá, đơn hàng hoặc giữ xe.
- **SC-002**: 100% trường hợp gửi thiếu trường bắt buộc, sai định dạng điện thoại/email, sai khoảng thời gian, số lượng không hợp lệ hoặc chưa xác nhận sử dụng dữ liệu bị chặn tạo yêu cầu, chỉ rõ trường lỗi và bảo toàn 100% dữ liệu hợp lệ đã nhập trên biểu mẫu.
- **SC-003**: 100% các lần bấm gửi lặp lại với cùng khóa thao tác (mô phỏng mạng chậm / double-submit) chỉ tạo duy nhất 1 yêu cầu trong cơ sở dữ liệu và trả về kết quả đồng nhất.
- **SC-004**: 100% lượt gửi thứ 6 trở lên từ cùng một địa chỉ IP trong cửa sổ 10 phút bị từ chối bằng thông báo thử lại rõ ràng, và 100% đầu vào chứa script nguy hiểm không thể thực thi trên trình duyệt (`NFR-12`).
- **SC-005**: Khách truy cập có thể hoàn tất việc điền và gửi yêu cầu hợp lệ trên cả màn hình `1366×768` (desktop) và `390 px` (mobile) mà không gặp tình trạng tràn ngang hoặc che khuất nút gửi (`NFR-06`).

## Assumptions

- Đặc tả này triển khai trọn vẹn **PUB-02 (Gửi yêu cầu dịch vụ)** và thay thế màn hình giữ chỗ `/requests/new` đã tạo trước đó ở `008-public-website-info` (`PUB-01`).
- Màn hình xác nhận sau gửi trong PUB-02 hiển thị mã yêu cầu duy nhất cùng tóm tắt tiếp nhận cơ bản và phân biệt "đã tiếp nhận ≠ đã giữ xe/chốt giá"; cơ chế cấp và lưu băm **token tra cứu ngẫu nhiên tối thiểu 128 bit (`NFR-03`)** cùng trang tra cứu công khai sẽ được bổ sung liền kề ở **PUB-03** và **PUB-04** (hoặc dùng lại trực tiếp bảng yêu cầu `ServiceRequest` của PUB-02).
- Các tài liệu gốc `POL-PUB-001` (Chính sách tiếp nhận yêu cầu), `POL-COM-001` (Chính sách sử dụng thông tin khách hàng) và `FAQ-PUB-001` chưa có file riêng trong thư mục `docs/`, nên các quy tắc bắt buộc được trích xuất trực tiếp từ nội dung `00_Overall_SRS.pdf` và `01_Public_Website.pdf`.
- Thời gian hiển thị và đối chiếu hiện tại/tương lai sử dụng múi giờ hệ thống `Asia/Ho_Chi_Minh`.
- Giao diện tuân thủ hệ thống thiết kế trực quan thống nhất của dự án theo Hiến pháp dự án (`.specify/memory/constitution.md`).
