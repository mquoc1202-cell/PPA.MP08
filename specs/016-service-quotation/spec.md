# Feature Specification: Lập và Kiểm Tra Báo Giá Dịch Vụ (SAL-04)

**Feature Branch**: `016-service-quotation`  
**Created**: 2026-11-28  
**Status**: Draft  
**Input**: User description: "/speckit-specify tạo module SAL-04" (tham chiếu `docs/02_Sales_and_Service_Orders.pdf` — Mục `SAL-04`, `POL-SAL-001`, `SOP-SAL-001`, `TPL-SAL-001` và `docs/00_Overall_SRS.pdf` — `BR-01`, `BR-02`, `BR-03`, `BR-04`, `BR-16`, `BR-17`, `BR-18`, Mục 4.1, Mục 5, `NFR-01`, `NFR-06`, `NFR-12`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Khởi tạo và chỉnh sửa bản nháp báo giá theo quy tắc tiền tệ BR-03 (Priority: P1)

Là nhân viên kinh doanh (SAL), tôi muốn lập bản nháp báo giá (`DRAFT`) từ một yêu cầu dịch vụ đã đủ thông tin nền tảng, nhập các dòng phí bằng VND và điều chỉnh số lượng hoặc đơn giá trước khi gửi khách hàng.

**Why this priority**: Đây là bước cốt lõi biến yêu cầu dịch vụ đã làm rõ thành phương án thương mại có cấu trúc chi tiết và tổng tiền chính xác đến từng đồng (`BR-03`), là tiền đề bắt buộc trước khi phát hành cho khách hàng hoặc chuyển thành đơn hàng.

**Independent Test**: Có thể kiểm thử độc lập bằng cách chọn một yêu cầu dịch vụ ở trạng thái `CLARIFYING` đã gắn khách hàng `ACTIVE`, tạo báo giá `DRAFT` với ngày hết hiệu lực hợp lệ, điều kiện thương mại và 2 dòng phí; thay đổi số lượng/đơn giá trên bản nháp để xác nhận thành tiền dòng và tổng cộng tự động làm tròn đến đồng, và kiểm tra các dòng phí có số lượng không dương hoặc đơn giá âm bị từ chối.

**Acceptance Scenarios**:

1. **Given** một yêu cầu dịch vụ đang ở trạng thái `CLARIFYING` hoặc `QUOTING` đã gắn hồ sơ khách hàng `ACTIVE` và chưa có đơn hàng xác nhận, **When** nhân viên `SAL` khởi tạo báo giá mới kèm thời gian thực hiện dự kiến, ngày hết hiệu lực, điều kiện áp dụng và danh sách dòng phí, **Then** hệ thống cấp mã báo giá duy nhất tự động (`BR-01`), gán số phiên bản tự động tăng (`v1` cho bản đầu tiên), khóa loại dịch vụ khớp với yêu cầu gốc (`BR-02`) và lưu ở trạng thái `DRAFT`.
2. **Given** một bản nháp báo giá ở trạng thái `DRAFT`, **When** nhân viên `SAL` thêm, sửa hoặc thay đổi số lượng và đơn giá các dòng phí, **Then** hệ thống làm tròn thành tiền từng dòng đến đồng, tính tổng tiền bằng đúng tổng các dòng đã làm tròn theo `BR-03` (dùng giá cuối cùng bằng VND, chưa tự động tính thuế), cập nhật tổng trên giao diện và cho phép lưu thay đổi khi tổng số tiền hợp lệ.
3. **Given** dữ liệu nhập vào bản nháp có số lượng bằng 0 hoặc âm, đơn giá âm, toàn bộ dòng phí có thành tiền bằng 0 (không có ít nhất một dòng giá trị dương), hoặc thiếu danh sách dòng phí, **When** gửi yêu cầu tạo hoặc cập nhật bản nháp, **Then** hệ thống từ chối lưu tại tầng xử lý nghiệp vụ theo `BR-03`, chỉ rõ lỗi cần sửa và giữ nguyên dữ liệu hợp lệ người dùng đã nhập.
4. **Given** yêu cầu nguồn chưa gắn khách hàng, đang gắn khách hàng ngừng hoạt động (`INACTIVE`), vẫn đang ở trạng thái mới tiếp nhận (`NEW`), hoặc đã kết thúc (`CONFIRMED` / `CLOSED_LOST`), **When** nhân viên gửi yêu cầu tạo báo giá nháp, **Then** hệ thống từ chối tạo bản nháp kèm thông báo điều kiện nghiệp vụ chưa đáp ứng.

---

### User Story 2 - Kiểm tra điều kiện đầy đủ và phát hành báo giá (DRAFT → SENT) (Priority: P1)

Là nhân viên kinh doanh, tôi muốn hệ thống kiểm tra tự động mọi điều kiện về khách hàng, phạm vi dịch vụ, hạn hiệu lực và giá trị trước khi phát hành báo giá chính thức để bảo đảm báo giá gửi khách hàng hoàn chỉnh, đúng hiệu lực và yêu cầu được chuyển sang trạng thái chờ báo giá (`QUOTING`).

**Why this priority**: Ngăn ngừa phát hành báo giá thiếu thông tin vận tải/thuê/kho, gán nhầm khách hàng `INACTIVE`, hoặc báo giá đã hết hạn ngay tại thời điểm phát hành, đồng thời bảo toàn tính duy nhất của bản `SENT` đang chờ phản hồi theo `BR-04` và SRS Mục 4.1.

**Independent Test**: Có thể kiểm thử độc lập bằng cách thử phát hành một bản `DRAFT` khi hạn hiệu lực nằm trong quá khứ hoặc thiếu thông tin dịch vụ bắt buộc để xác nhận bị chặn; sau đó chỉnh hạn hiệu lực hợp lệ và hoàn thiện thông tin rồi bấm phát hành, kiểm tra báo giá chuyển `SENT` và yêu cầu chuyển sang `QUOTING`.

**Acceptance Scenarios**:

1. **Given** một bản báo giá `DRAFT` có đầy đủ thông tin dịch vụ bắt buộc theo loại hình (`FREIGHT` / `RENTAL` / `WAREHOUSE`), khách hàng liên kết đang `ACTIVE`, dòng phí hợp lệ theo `BR-03`, và ngày hết hiệu lực chưa qua (tính đến `23:59:59` theo múi giờ `Asia/Ho_Chi_Minh`), **When** nhân viên `SAL` thực hiện phát hành báo giá, **Then** hệ thống chuyển trạng thái báo giá sang `SENT`, ghi nhận người phát hành và thời điểm phát hành, chuyển yêu cầu tương ứng sang trạng thái `QUOTING` (nếu đang ở `CLARIFYING`) và ghi nhận nhật ký kiểm toán `BR-17`.
2. **Given** yêu cầu đã tồn tại một phiên bản báo giá `SENT` trước đó chưa chốt, **When** nhân viên `SAL` phát hành một bản báo giá `DRAFT` mới hợp lệ cho cùng yêu cầu, **Then** bản `SENT` cũ tự động chuyển sang `SUPERSEDED` và bản mới trở thành bản `SENT` duy nhất đang chờ phản hồi theo `BR-04`.
3. **Given** bản nháp báo giá có ngày hết hiệu lực trước ngày hiện tại (`Asia/Ho_Chi_Minh`), thiếu trường dịch vụ bắt buộc của yêu cầu, khách hàng đã chuyển sang `INACTIVE`, hoặc bản báo giá không còn ở trạng thái `DRAFT`, **When** thực hiện thao tác phát hành, **Then** hệ thống từ chối phát hành, giữ nguyên trạng thái cũ của báo giá và yêu cầu.
4. **Given** một bản báo giá đã ở trạng thái `SENT` hoặc `SUPERSEDED`, **When** nhân viên tìm cách chỉnh sửa trực tiếp nội dung, dòng phí hay hạn hiệu lực của bản báo giá đó, **Then** hệ thống từ chối mọi thao tác sửa trực tiếp (SRS Mục 4.1 và `TPL-SAL-001`).

---

### User Story 3 - Xem, in và tải tài liệu PDF báo giá theo mẫu TPL-SAL-001 (Priority: P2)

Là nhân viên kinh doanh hoặc quản lý, tôi muốn xem bản trình bày chuẩn và tải về tệp PDF của báo giá gồm đầy đủ mã báo giá, phiên bản, phạm vi dịch vụ, chi tiết dòng phí, tổng tiền và ngày hết hiệu lực để gửi cho khách hàng qua kênh email/liên hệ đã được công ty phê duyệt.

**Why this priority**: Việc tích hợp gửi email trực tiếp nằm ngoài phạm vi phát hành tự động; do đó khả năng xuất và tải tệp PDF rõ ràng, chính xác là phương tiện bắt buộc để `SAL` gửi báo giá tới khách hàng theo quy định.

**Independent Test**: Có thể kiểm thử độc lập bằng cách mở màn hình xem/in và kích hoạt tải PDF trên một báo giá `DRAFT` hoặc `SENT`, kiểm tra tệp tải về đúng định dạng tài liệu chuẩn, nội dung phản ánh chính xác mã báo giá, phiên bản, thông tin khách hàng, các dòng phí bằng VND, tổng cộng và ngày hết hiệu lực.

**Acceptance Scenarios**:

1. **Given** một báo giá đã lưu trong hệ thống, **When** nhân viên `SAL` hoặc quản lý `MGR` mở giao diện xem chi tiết hoặc chế độ xem/in báo giá, **Then** trang hiển thị đầy đủ mã báo giá, số phiên bản, trạng thái hiện tại (hiển thị `EXPIRED` khi bản `SENT` đã qua `23:59:59` ngày hết hiệu lực theo `BR-04`), thông tin khách hàng, loại dịch vụ, thời gian thực hiện dự kiến, bảng dòng phí, tổng cộng VND, ghi chú thuế ngoài hệ thống, điều kiện thương mại và hạn hiệu lực.
2. **Given** người dùng có quyền xem báo giá (`SAL` hoặc `MGR`), **When** nhấn tải bản PDF báo giá, **Then** hệ thống xuất tệp PDF hợp lệ có tên tệp gắn mã báo giá và phiên bản, chứa đầy đủ các trường tối thiểu theo mẫu `TPL-SAL-001`.
3. **Given** một báo giá `SENT` có ngày hết hiệu lực đã qua so với thời điểm hiện tại (`Asia/Ho_Chi_Minh`), **When** người dùng xem danh sách hoặc chi tiết báo giá, **Then** trạng thái hiển thị thể hiện báo giá đã hết hạn (`EXPIRED`) theo đúng quy tắc tính trạng thái hết hạn khi đọc tại SRS Mục 4.1.

---

### User Story 4 - Quản lý danh sách báo giá, phân quyền truy cập và cách ly công khai BR-18 (Priority: P1)

Là quản lý hoặc quản trị hệ thống, tôi muốn bảo đảm mọi thao tác lập, sửa nháp, phát hành báo giá chỉ thuộc về nhân viên kinh doanh (`SAL`), quản lý (`MGR`) chỉ có quyền xem/tải bản báo giá, các bộ phận khác bị chặn truy cập và dữ liệu giá/điều kiện báo giá không bị lộ trên cổng tra cứu công khai `PUB-04`.

**Why this priority**: Bảo đảm tính toàn vẹn kiểm soát quyền theo `NFR-01` và giữ bí mật giá cả/thông tin thương mại nội bộ theo `BR-18`.

**Independent Test**: Có thể kiểm thử độc lập bằng cách đăng nhập tuần tự các vai trò `SAL`, `MGR`, `DSP`, `WHS`, `FIN`, `ADM` để kiểm tra thao tác đọc/ghi trên danh sách, chi tiết và tệp PDF báo giá, đồng thời kiểm tra kết quả tra cứu `PUB-04` trên yêu cầu đã có báo giá `SENT`.

**Acceptance Scenarios**:

1. **Given** người dùng có vai trò `SAL` hoặc `MGR`, **When** truy cập danh sách báo giá hoặc xem danh sách báo giá gắn trên chi tiết yêu cầu dịch vụ, **Then** hệ thống cho phép lọc/tìm kiếm theo mã báo giá, mã yêu cầu, loại dịch vụ, trạng thái và hiển thị danh sách có phân trang (`NFR-06`).
2. **Given** người dùng có vai trò `MGR` (không đồng thời mang vai trò `SAL`), **When** truy cập màn hình xem/in hoặc tải PDF báo giá, **Then** hệ thống cho phép đọc đầy đủ ở chế độ chỉ đọc; nếu gửi yêu cầu tạo nháp, sửa nháp hoặc phát hành báo giá, hệ thống từ chối truy cập (`NFR-01`).
3. **Given** người dùng chưa đăng nhập hoặc thuộc vai trò ngoài phạm vi Kinh doanh/Quản lý (`DSP`, `WHS`, `FIN`, `ADM`), **When** truy cập bất kỳ màn hình, dữ liệu hay liên kết tải PDF báo giá nào, **Then** hệ thống từ chối truy cập hoàn toàn (`NFR-01`).
4. **Given** một yêu cầu dịch vụ đã có báo giá `DRAFT` hoặc `SENT` với giá tiền và điều kiện thương mại, **When** khách hàng tra cứu yêu cầu đó qua cổng công khai `PUB-04`, **Then** trang tra cứu công khai tuyệt đối không hiển thị giá báo giá, từng dòng phí, điều kiện thương mại hay ghi chú nội bộ báo giá (`BR-18`).

---

### Edge Cases

- Hai nhân viên `SAL` cùng mở một bản nháp `DRAFT` báo giá rồi đồng thời lưu chỉnh sửa hoặc cùng bấm phát hành: hệ thống áp dụng kiểm soát xung đột phiên bản (optimistic locking), chỉ một thao tác thành công; thao tác sau nhận thông báo tải lại phiên bản mới nhất, không ghi đè âm thầm (SRS Mục 5).
- Số lượng dòng phí là số thập phân (ví dụ `1,5` tấn hoặc `2,75` giờ/chuyến) hoặc đơn giá có phần lẻ: thành tiền từng dòng (`số lượng × đơn giá`) phải được làm tròn chuẩn đến đơn vị đồng (số nguyên VND, dùng phép tính chính xác thập phân, không dùng số thực nhị phân gây sai lệch tổng) và tổng tiền báo giá bằng tổng các dòng đã làm tròn (`BR-03`, SRS Mục 5).
- Báo giá có dòng phụ trợ miễn phí với đơn giá `0` VND đi kèm dòng dịch vụ chính có thành tiền dương: hệ thống cho phép miễn là mọi dòng đều có số lượng dương, đơn giá không âm, và có ít nhất một dòng có thành tiền lớn hơn `0` (`BR-03`).
- Thao tác phát hành vào đúng ngày hết hiệu lực trước `23:59:59` theo múi giờ `Asia/Ho_Chi_Minh`: hệ thống vẫn coi là còn hiệu lực và cho phép phát hành theo quy định `BR-04`.
- Người dùng tải tệp PDF cho mã báo giá không tồn tại hoặc không có quyền: hệ thống trả về thông báo không tìm thấy hoặc từ chối quyền mà không rò rỉ dữ liệu hay sinh tệp lỗi.
- Khách hàng của yêu cầu đã bị chuyển sang trạng thái `INACTIVE` sau khi nhân viên lập bản nháp `DRAFT` nhưng trước lúc nhấn phát hành: hệ thống phát hiện lại trạng thái khách hàng ngay tại thời điểm phát hành và chặn chuyển `SENT`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép nhân viên `SAL` tạo bản nháp báo giá (`DRAFT`) từ một yêu cầu dịch vụ ở trạng thái `CLARIFYING` hoặc `QUOTING` đã gắn khách hàng `ACTIVE` (và chưa đạt `CONFIRMED`/`CLOSED_LOST`), tự động cấp mã báo giá duy nhất (`BR-01`), tự động tăng số phiên bản theo từng yêu cầu, kế thừa khách hàng và cố định loại dịch vụ theo yêu cầu nguồn (`BR-02`).
- **FR-002**: Mỗi báo giá PHẢI lưu đầy đủ các thông tin tối thiểu theo `SAL-04` và `TPL-SAL-001`: mã báo giá, liên kết yêu cầu và khách hàng, số phiên bản, loại dịch vụ, phạm vi công việc tóm tắt, thời gian thực hiện dự kiến, ngày hết hiệu lực, điều kiện áp dụng, ghi chú nội bộ tùy chọn, trạng thái và các dòng phí (`QuoteLine`).
- **FR-003**: Mỗi dòng phí PHẢI gồm mô tả hạng mục, đơn vị tính, số lượng dương (`> 0`), đơn giá không âm (`>= 0`, bằng VND); thành tiền dòng được tính chính xác bằng số thập phân làm tròn đến đồng (số nguyên VND), tổng báo giá bằng tổng các dòng đã làm tròn, và mỗi báo giá bắt buộc có ít nhất một dòng có thành tiền dương (`BR-03`, SRS Mục 5).
- **FR-004**: Hệ thống PHẢI chỉ cho phép chỉnh sửa thông tin, thêm/bớt/cập nhật dòng phí khi báo giá đang ở trạng thái `DRAFT`, kèm kiểm soát xung đột cập nhật đồng thời (optimistic locking); mọi thao tác sửa trực tiếp khi báo giá ở trạng thái `SENT`, `SUPERSEDED`, `ACCEPTED`, `REJECTED` hoặc đã hết hạn PHẢI bị từ chối ở tầng xử lý nghiệp vụ.
- **FR-005**: Hệ thống PHẢI kiểm tra toàn bộ điều kiện trước khi phát hành báo giá (`DRAFT` → `SENT`): hồ sơ khách hàng gắn trên yêu cầu vẫn đang `ACTIVE`, thông tin bắt buộc theo loại dịch vụ của yêu cầu đầy đủ (`BR-02`), báo giá đáp ứng `BR-03`, và ngày hết hiệu lực chưa qua (từ ngày hiện tại trở đi theo `Asia/Ho_Chi_Minh`, hiệu lực tính đến `23:59:59` theo `BR-04`).
- **FR-006**: Khi phát hành thành công, hệ thống PHẢI chuyển trạng thái báo giá sang `SENT`, chuyển các bản `SENT` đang chờ trước đó của cùng yêu cầu sang `SUPERSEDED` theo `BR-04`, đồng thời chuyển trạng thái yêu cầu từ `CLARIFYING` sang `QUOTING` (giữ nguyên `QUOTING` nếu yêu cầu đã ở `QUOTING`), ghi lại người phát hành, thời điểm phát hành và bản ghi kiểm toán `BR-17` trong cùng giao dịch nhất quán (`NFR-05`).
- **FR-007**: Khi đọc hiển thị báo giá có trạng thái lưu là `SENT` nhưng thời điểm hiện tại (`Asia/Ho_Chi_Minh`) đã vượt quá `23:59:59` của ngày hết hiệu lực, hệ thống PHẢI hiển thị trạng thái hiệu lực là `EXPIRED` theo quy định SRS Mục 4.1 và `BR-04`.
- **FR-008**: Hệ thống PHẢI cung cấp màn hình xem danh sách báo giá có lọc theo trạng thái, loại dịch vụ, từ khóa mã báo giá/mã yêu cầu/tên khách hàng và phân trang (`NFR-06`), cùng màn hình xem/in báo giá chi tiết theo mẫu `TPL-SAL-001`.
- **FR-009**: Hệ thống PHẢI cho phép người dùng có quyền (`SAL` và `MGR`) tải về tệp PDF bản báo giá hoàn chỉnh (gồm mã báo giá, phiên bản, thông tin khách hàng, phạm vi & thời gian dự kiến, bảng phí VND, tổng cộng, ghi chú thuế ngoài hệ thống theo `BR-03`, điều kiện và hạn hiệu lực) để nhân viên chủ động gửi qua kênh liên hệ đã được công ty phê duyệt; hệ thống KHÔNG tự động gửi email.
- **FR-010**: Hệ thống PHẢI thực thi phân quyền tại tầng nghiệp vụ (`NFR-01`): chỉ tài khoản `SAL` được tạo nháp, sửa nháp và phát hành báo giá; tài khoản `MGR` chỉ được xem danh sách, xem chi tiết/in và tải PDF ở chế độ chỉ đọc; mọi vai trò khác (`DSP`, `WHS`, `FIN`, `ADM`, `GST`) bị chặn truy cập toàn bộ chức năng và tệp PDF báo giá.
- **FR-011**: Hệ thống PHẢI làm sạch dữ liệu đầu vào chống script/HTML nguy hiểm (`NFR-12`) và bảo đảm không làm lộ giá báo giá, chi tiết dòng phí, điều kiện thương mại hay ghi chú nội bộ qua tra cứu công khai `PUB-04` (`BR-18`).

### Key Entities *(include if feature involves data)*

- **Quote (Báo giá dịch vụ)**: Đại diện một phiên bản phương án giá gắn với một `ServiceRequest` và một hồ sơ `Customer` `ACTIVE`; mang mã duy nhất (`BR-01`), số phiên bản theo từng yêu cầu, loại dịch vụ cố định theo yêu cầu, phạm vi công việc tóm tắt, thời gian thực hiện dự kiến, ngày hết hiệu lực, điều kiện áp dụng, tổng tiền VND đã làm tròn, trạng thái vòng đời (`DRAFT`, `SENT`, `SUPERSEDED`, `ACCEPTED`, `REJECTED`, và tính `EXPIRED` khi đọc), khóa cập nhật đồng thời, người/thời điểm phát hành và lịch sử thay đổi (`BR-17`).
- **QuoteLine (Dòng phí báo giá)**: Hạng mục chi tiết thuộc một `Quote`, gồm thứ tự hiển thị, mô tả hạng mục, đơn vị tính, số lượng dương, đơn giá VND không âm, thành tiền dòng làm tròn đến đồng và ghi chú dòng tùy chọn.
- **QuoteAuditLog (Nhật ký kiểm toán báo giá `BR-17`)**: Bản ghi bất biến theo dõi các sự kiện tạo nháp, cập nhật nháp, phát hành `SENT`, bị thay thế `SUPERSEDED` (gồm người thao tác, thời điểm, trạng thái trước/sau, tổng tiền tại thời điểm thao tác và tóm tắt thay đổi).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% báo giá được tạo hoặc chỉnh sửa bảo đảm phép tính thành tiền dòng và tổng tiền bằng VND khớp tuyệt đối phép làm tròn số nguyên đồng theo `BR-03` (0 sai lệch do số thực), và 100% đầu vào có số lượng `<= 0`, đơn giá `< 0` hoặc tổng bằng `0` bị từ chối.
- **SC-002**: 100% thao tác phát hành báo giá thiếu điều kiện khách hàng `ACTIVE`, thiếu dữ liệu dịch vụ bắt buộc, hoặc có ngày hết hiệu lực đã qua đều bị chặn; với báo giá hợp lệ, phát hành đồng thời cập nhật `SENT`, chuyển bản `SENT` cũ sang `SUPERSEDED` (nếu có) và đưa yêu cầu sang `QUOTING` trong 1 thao tác duy nhất.
- **SC-003**: Nhân viên `SAL` có thể lập bản nháp, phát hành báo giá và tải xuống tệp PDF đúng mẫu `TPL-SAL-001` hoàn chỉnh trên giao diện hiển thị sạch ở độ phân giải 1366×768 (`NFR-06`) trong dưới 2 phút.
- **SC-004**: 100% truy cập đọc/ghi/tải PDF trái quyền từ `DSP`/`WHS`/`FIN`/`ADM`/`GST`, thao tác ghi trái quyền từ `MGR`, thao tác sửa trực tiếp bản `SENT`/`SUPERSEDED` và kiểm tra rò rỉ dữ liệu báo giá trên `PUB-04` (`BR-18`) đạt tỷ lệ ngăn chặn 100%.

## Assumptions

- Phạm vi `SAL-04` dừng ở khâu **tạo nháp (`DRAFT`), kiểm tra hợp lệ, cập nhật nháp, phát hành (`SENT` + `SUPERSEDED` khi phát hành bản mới từ bản nháp khác), xem/in và tải PDF**. Các nghiệp vụ quản lý phiên bản tạo bản nháp kế thừa từ `REJECTED`/`EXPIRED`, ghi nhận phản hồi khách hàng `ACCEPTED`/`REJECTED` kèm bằng chứng (`SAL-05`), và chuyển báo giá `ACCEPTED` thành `ServiceOrder` (`SAL-06`) thuộc hai module tiếp theo (`SAL-05`, `SAL-06`).
- Tuy nhiên, mô hình dữ liệu `Quote` được thiết kế sẵn đầy đủ các trạng thái thuộc vòng đời SRS Mục 4.1 (`DRAFT`, `SENT`, `SUPERSEDED`, `ACCEPTED`, `REJECTED` + tính `EXPIRED` khi đọc) để `SAL-05` và `SAL-06` mở rộng liền mạch mà không phải phá vỡ cấu trúc bảng.
- Do tích hợp gửi email nằm ngoài phạm vi phát hành (`SAL-04`), thao tác "Phát hành" sẽ khóa bất biến nội dung báo giá ở trạng thái `SENT` và cho phép tải ngay bản PDF chuẩn `TPL-SAL-001` để nhân viên gửi qua email công ty.
- Hệ thống giao dịch 100% bằng đơn vị tiền tệ VND (chưa tự động tính thuế VAT theo `BR-03`) và lấy ngày/giờ hiện tại theo múi giờ `Asia/Ho_Chi_Minh` khi kiểm tra ngày hết hiệu lực.
