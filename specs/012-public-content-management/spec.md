# Feature Specification: Public Website Content Management (PUB-05)

**Feature Branch**: `[012-public-content-management]`  
**Created**: 2026-11-27  
**Status**: Draft  
**Input**: User description: "Tạo module cho PUB-05" (`docs/01_Public_Website.pdf` - `PUB-05`, `GUIDE-PUB-001`, `FAQ-PUB-001`; `docs/00_Overall_SRS.pdf` - `ADM`, `BR-16`, `BR-17`, `BR-18`, `NFR-01`, `NFR-06`, `NFR-08`, `NFR-12`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Quản trị viên (`ADM`) tạo, chỉnh sửa và quản lý trạng thái xuất bản nội dung công khai (Priority: P1)

Là Quản trị nội dung (`ADM`), tôi muốn tạo mới, chỉnh sửa tiêu đề, tóm tắt, nội dung chi tiết, ghi chú giá tham khảo, thông tin cấu trúc dịch vụ/liên hệ và kiểm soát trạng thái (`DRAFT`, `PUBLISHED`, `HIDDEN`) cho từng trang công khai trên hệ thống quản trị nội bộ để website công khai luôn phản ánh đúng thông tin đã được công ty duyệt.

**Why this priority**: Đây là năng lực cốt lõi của PUB-05 giúp bộ phận quản trị chủ động cập nhật thông tin công ty, ba dịch vụ (`Vận tải`, `Thuê xe`, `Kho`), FAQ và thông tin liên hệ mà không cần can thiệp mã nguồn.

**Independent Test**: Đăng nhập bằng tài khoản có vai trò `ADM`, tạo mới một trang nội dung ở trạng thái `DRAFT`, sau đó cập nhật tiêu đề/nội dung và chuyển trạng thái sang `PUBLISHED`, rồi sang `HIDDEN`; kiểm tra trang công khai của khách (`GST`) chỉ hiển thị đúng phiên bản `PUBLISHED` và không hiển thị `DRAFT`/`HIDDEN`.

**Acceptance Scenarios**:

1. **Given** người dùng đã đăng nhập với vai trò `ADM`, **When** tạo mới một mục nội dung công khai với đường dẫn định danh, tiêu đề, loại trang, nội dung và trạng thái `DRAFT`, **Then** hệ thống lưu thành công hồ sơ nội dung ở trạng thái `DRAFT` và trang công khai bên ngoài vẫn chưa hiển thị nội dung đó cho khách truy cập (`GST`).
2. **Given** tài khoản `ADM` đang mở một mục nội dung đã tồn tại (ví dụ trang giới thiệu, dịch vụ, FAQ hoặc liên hệ), **When** chỉnh sửa tiêu đề, nội dung hoặc thông tin liên hệ và chuyển trạng thái sang `PUBLISHED`, **Then** thay đổi được lưu và phản ánh ngay trên trang công khai tương ứng của website.
3. **Given** tài khoản `ADM` chuyển một nội dung đang `PUBLISHED` sang trạng thái `HIDDEN` hoặc `DRAFT`, **When** hệ thống hoàn tất cập nhật, **Then** khách truy cập (`GST`) không thể xem nội dung đó trên website công khai nữa, nhưng toàn bộ các yêu cầu dịch vụ (`ServiceRequest`) và hồ sơ tra cứu đã phát sinh từ trước gắn với nhóm dịch vụ hoặc trang đó vẫn được bảo toàn nguyên vẹn.
4. **Given** người dùng truy cập màn hình danh sách quản lý nội dung nội bộ trên máy tính (`1366×768`), **When** lọc theo trạng thái (`DRAFT`/`PUBLISHED`/`HIDDEN`), lọc theo loại trang hoặc tìm kiếm theo tiêu đề/định danh, **Then** danh sách trả về đúng tập hồ sơ khớp điều kiện cùng phân trang rõ ràng theo `NFR-06`.

---

### User Story 2 - Bảo vệ tính liên tục phục vụ website & Ngăn ẩn toàn bộ dịch vụ hoặc xóa liên hệ cuối cùng (Priority: P1)

Là tổ chức vận hành, chúng tôi cần hệ thống tự động chặn mọi thao tác vô tình ẩn/gỡ bỏ tất cả các trang dịch vụ công khai hoặc xóa mất phương thức liên hệ cuối cùng trong lúc website đang phục vụ khách hàng, nhằm đảm bảo khách truy cập luôn nhìn thấy ít nhất một dịch vụ hoạt động và một kênh liên hệ hợp lệ.

**Why this priority**: Việc ẩn hết ba dịch vụ hoặc xóa sạch số hotline/email liên hệ cuối cùng khiến website công khai mất hoàn toàn khả năng tiếp nhận nhu cầu và hỗ trợ khách hàng (`PUB-01`–`PUB-04`).

**Independent Test**: Với trạng thái hiện tại chỉ còn duy nhất 1 trang dịch vụ `PUBLISHED` (2 trang dịch vụ kia đang `HIDDEN` hoặc `DRAFT`), hoặc chỉ còn duy nhất 1 phương thức liên hệ hoạt động trên trang Liên hệ `PUBLISHED`; thực hiện thao tác chuyển trang dịch vụ cuối cùng sang `HIDDEN`/`DRAFT` hoặc xóa sạch kênh liên hệ cuối cùng; xác nhận hệ thống từ chối kèm thông báo lý do rõ ràng và giữ nguyên trạng thái `PUBLISHED` trước đó.

**Acceptance Scenarios**:

1. **Given** trên hệ thống chỉ còn duy nhất **một** trang nhóm dịch vụ (`SERVICE`) đang ở trạng thái `PUBLISHED` (hoặc hai trang dịch vụ khác đã ở trạng thái `DRAFT`/`HIDDEN`), **When** `ADM` cố gắng chuyển trang dịch vụ `PUBLISHED` cuối cùng này sang `HIDDEN` hoặc `DRAFT` (hoặc đổi loại trang khiến số trang dịch vụ `PUBLISHED` về `0`), **Then** hệ thống từ chối thao tác với thông báo lỗi nghiệp vụ rõ ràng và bảo toàn trạng thái `PUBLISHED` hiện có.
2. **Given** trang thông tin liên hệ (`CONTACT`) đang ở trạng thái `PUBLISHED` và chỉ còn duy nhất một kênh liên hệ đang bật (chỉ còn hotline hoặc chỉ còn email liên hệ), **When** `ADM` cố gắng xóa trống toàn bộ các phương thức liên hệ còn lại hoặc ẩn trang liên hệ cuối cùng khi website đang phục vụ khách hàng, **Then** hệ thống từ chối lưu và yêu cầu phải duy trì ít nhất một phương thức liên hệ công khai hợp lệ.
3. **Given** hệ thống đang có từ 2 trang dịch vụ `PUBLISHED` trở lên, **When** `ADM` chuyển một trang trong số đó sang `HIDDEN`, **Then** thao tác thành công bình thường và website vẫn còn trang dịch vụ đang phục vụ khách hàng.

---

### User Story 3 - Làm sạch nội dung chống mã độc (`NFR-12`), Xem trước (Preview) & Kiểm soát quyền `ADM` (`NFR-01`) (Priority: P1)

Là Quản trị nội dung và đơn vị bảo mật, tôi muốn mọi nội dung soạn thảo đều được làm sạch khỏi thẻ/mã kịch bản nguy hiểm trước khi lưu và hiển thị, có chức năng xem trước (`Preview`) đúng bố cục công khai ngay cả khi nội dung đang ở trạng thái `DRAFT`/`HIDDEN`, và chỉ duy nhất tài khoản có vai trò `ADM` mới truy cập, xem trước nội bộ hay chỉnh sửa được qua cả giao diện web lẫn giao diện trao đổi dữ liệu (`NFR-01`).

**Why this priority**: Đảm bảo an toàn chống XSS (`NFR-12`) khi cho phép quản trị viên nhập nội dung HTML định dạng, đồng thời ngăn chặn rò rỉ quyền chỉnh sửa nội dung công khai cho các vai trò không phụ trách (`DSP`, `SAL`, `MGR`, khách vãng lai `GST`).

**Independent Test**: Nhập chuỗi chứa thẻ `<script>` và thuộc tính `onerror=` vào nội dung khi tài khoản `ADM` tạo/sửa và kiểm tra chế độ `Preview` lẫn dữ liệu đã lưu không chứa mã kịch bản nguy hiểm; thử gọi thao tác đọc CMS/preview/tạo/sửa/đổi trạng thái bằng tài khoản `DSP`, `SAL`, `MGR` hoặc chưa đăng nhập và xác nhận bị từ chối ở lớp xử lý hệ thống.

**Acceptance Scenarios**:

1. **Given** tài khoản `ADM` nhập nội dung chứa thẻ HTML định dạng hợp lệ kèm các đoạn mã nguy hiểm (`<script>`, `javascript:`, `onerror=`, `<iframe>` độc hại), **When** lưu hoặc mở chế độ xem trước (`Preview`), **Then** toàn bộ mã kịch bản nguy hiểm bị loại bỏ theo danh sách thẻ cho phép (`NFR-12`) trong khi nội dung văn bản/định dạng an toàn vẫn hiển thị đúng.
2. **Given** một nội dung đang ở trạng thái `DRAFT` hoặc `HIDDEN`, **When** tài khoản `ADM` mở chế độ xem trước (`Preview`), **Then** hệ thống hiển thị bản xem trước trực quan sát với giao diện website công khai kèm nhãn cảnh báo đây là bản xem trước nội bộ chưa xuất bản; khách `GST` bên ngoài vẫn bị từ chối khi truy cập trực tiếp đường dẫn công khai của nội dung này.
3. **Given** người dùng chưa đăng nhập hoặc đăng nhập bằng tài khoản không có vai trò `ADM` (chỉ có quyền `DSP`, `SAL` hoặc `MGR`), **When** truy cập màn hình CMS nội bộ, xem trước bản nháp, hoặc gửi yêu cầu tạo/sửa/chuyển trạng thái nội dung (cả trên giao diện web lẫn trực tiếp qua kênh API), **Then** hệ thống từ chối truy cập ngay tại backend (`NFR-01`) và không làm thay đổi bất kỳ dữ liệu nội dung nào.
4. **Given** tài khoản chỉ có vai trò `ADM`, **When** truy cập các chức năng nghiệp vụ kinh doanh/điều phối (như gán xe, xử lý chuyến hàng, cấp lại token `SAL`), **Then** hệ thống giữ đúng ranh giới quyền hạn (`ADM` không mặc nhiên có quyền sửa giao dịch kinh doanh theo `00_Overall_SRS.pdf`).

---

### User Story 4 - Lịch sử cập nhật không thể giả mạo (`BR-17`) & Khởi tạo nội dung chuẩn (`GUIDE-PUB-001`, `FAQ-PUB-001`) (Priority: P2)

Là Quản trị nội dung (`ADM`) hoặc Quản lý kiểm toán (`MGR`), tôi muốn mọi thao tác tạo, chỉnh sửa, đổi trạng thái (`DRAFT`/`PUBLISHED`/`HIDDEN`) trên từng trang nội dung đều tự động ghi lại lịch sử bất biến gồm người thực hiện, thời điểm cập nhật (`Asia/Ho_Chi_Minh`), hành động và trạng thái trước/sau, đồng thời hệ thống có đầy đủ dữ liệu khởi tạo theo `GUIDE-PUB-001` và `FAQ-PUB-001` để phục vụ vận hành và kiểm thử CMS.

**Why this priority**: Đáp ứng yêu cầu kiểm toán thay đổi bắt buộc theo `BR-17` và đảm bảo các trang dịch vụ/FAQ khởi tạo nhất quán với tài liệu nghiệp vụ `01_Public_Website.pdf` (không bị lộ lịch sử cập nhật nội bộ ra website công khai `BR-18`).

**Independent Test**: Thực hiện tạo mới 1 nội dung (`DRAFT`), cập nhật nội dung, rồi xuất bản (`PUBLISHED`); kiểm tra bảng lịch sử của nội dung đó ghi nhận đủ 3 bản ghi theo trình tự thời gian với tên người dùng `ADM`, hành động, thời gian và trạng thái trước/sau; kiểm tra giao diện công khai không bao giờ làm lộ tên người sửa hay nhật ký kiểm toán nội bộ này (`BR-18`).

**Acceptance Scenarios**:

1. **Given** `ADM` thực hiện tạo mới, cập nhật nội dung hoặc chuyển đổi trạng thái một trang công khai, **When** lưu thành công, **Then** hệ thống ghi nhận ngay bản ghi lịch sử chỉnh sửa (`BR-17`) gồm: người thực hiện, thời điểm (`Asia/Ho_Chi_Minh`), hành động (`Tạo mới` / `Cập nhật` / `Xuất bản` / `Ẩn` / `Chuyển nháp`), tóm tắt thay đổi và trạng thái trước/sau.
2. **Given** trang chi tiết nội dung trong CMS nội bộ, **When** `ADM` xem trang đó, **Then** hiển thị đầy đủ lịch sử các lần thay đổi gần nhất theo thứ tự thời gian giảm dần; đồng thời trên các trang công khai của website (`GST`), lịch sử và tài khoản nhân viên cập nhật tuyệt đối không bị tiết lộ (`BR-18`).
3. **Given** tài liệu `FAQ-PUB-001` hoặc nội dung `GUIDE-PUB-001` được cập nhật bởi `ADM`, **When** sửa nội dung FAQ, **Then** nội dung FAQ hiển thị đúng trên trang `/faq` nhưng không được phép tự ý thay đổi hay nới lỏng các điều kiện nghiệp vụ/policy (ví dụ: không thể dùng văn bản FAQ để vô hiệu hóa kiểm tra bắt buộc hay giới hạn chống spam).

---

### Edge Cases

- **Trùng định danh (slug) khi tạo hoặc đổi slug nội dung:** Nếu `ADM` tạo mới hoặc đổi slug trùng với một nội dung đã tồn tại (không phân biệt chữ hoa/thường và khoảng trắng), hệ thống từ chối và chỉ rõ lỗi trường slug thay vì ghi đè hay văng lỗi hệ thống.
- **Tạo/cập nhật nội dung dịch vụ có ghi chú giá tham khảo (`reference_price_note`):** Nếu `ADM` nhập giá tham khảo cho trang dịch vụ, hệ thống bảo toàn nguyên tắc của `PUB-01`/`GUIDE-PUB-001` rằng giá chỉ mang tính tham khảo và nhắc rõ trên giao diện quản trị không coi là báo giá cam kết.
- **Ẩn/chuyển nháp một trang dịch vụ khi đã có yêu cầu dịch vụ (`ServiceRequest`) phát sinh trước đó:** Các yêu cầu dịch vụ gắn `service_type` đó vẫn giữ nguyên toàn bộ trạng thái, token PUB-03 và khả năng tra cứu PUB-04, không bị mất hoặc lỗi liên kết.
- **Độ dài vượt giới hạn hoặc bỏ trống trường bắt buộc khi tạo/sửa CMS:** Giữ nguyên toàn bộ giá trị `ADM` đã nhập trên biểu mẫu khi có lỗi (tiêu đề trống, slug sai định dạng, nội dung trống, JSON thông tin liên hệ/dịch vụ sai cấu trúc), chỉ rõ trường lỗi theo chuẩn giao diện quản trị.
- **Lưu liên hệ có định dạng hotline/email không hợp lệ hoặc để trống cả hotline lẫn email ở trang `CONTACT`:** Hệ thống từ chối lưu nếu trang liên hệ `PUBLISHED` không còn ít nhất một kênh liên hệ hợp lệ (hotline hoặc email hoạt động).
- **Truy cập đồng thời hoặc thao tác đổi trạng thái sang trạng thái hiện tại:** Nếu nội dung đã bị người khác thay đổi hoặc gửi lại trạng thái trùng trạng thái hiện có, hệ thống xử lý nhất quán, không sinh bản ghi trùng thừa hoặc ghi đè âm thầm.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI hỗ trợ vai trò **Quản trị hệ thống / Quản trị nội dung (`ADM`)** trong mô hình tài khoản/phân quyền nội bộ; phạm vi quyền mặc định của `ADM` chỉ giới hạn ở quản trị nội dung công khai (và chức năng quản trị hệ thống được giao), KHÔNG mặc nhiên có quyền thực hiện nghiệp vụ điều phối, báo giá, duyệt đơn hay thu tiền.
- **FR-002**: Hệ thống PHẢI cho phép tài khoản `ADM` truy cập danh sách nội dung website công khai nội bộ có hỗ trợ phân trang, lọc theo loại trang, lọc theo trạng thái (`DRAFT`, `PUBLISHED`, `HIDDEN`) và tìm kiếm theo tiêu đề hoặc định danh (`NFR-06`).
- **FR-003**: Hệ thống PHẢI cho phép `ADM` tạo mới và chỉnh sửa từng trang nội dung công khai với các trường: định danh duy nhất (slug), tiêu đề, loại trang (`HOME`, `ABOUT`, `SERVICE`, `FLEET_REF`, `WAREHOUSE_REF`, `PROCESS`, `FAQ`, `CONTACT`, `CUSTOM`), mã nhóm dịch vụ liên kết tùy chọn (`FREIGHT`, `RENTAL`, `WAREHOUSE`), tóm tắt, nội dung chi tiết, ghi chú giá tham khảo tùy chọn, dữ liệu cấu trúc bổ trợ (kênh liên hệ, FAQ, thông số tham khảo), thứ tự hiển thị và trạng thái (`DRAFT`, `PUBLISHED`, `HIDDEN`).
- **FR-004**: Chỉ các nội dung ở trạng thái `PUBLISHED` mới được phép hiển thị trên website công khai (`GST`); mọi nội dung `DRAFT` hoặc `HIDDEN` TUYỆT ĐỐI KHÔNG xuất hiện trên trang công khai hay khi truy cập trực tiếp đường dẫn công khai.
- **FR-005**: Việc chuyển bất kỳ trang dịch vụ hoặc nội dung nào sang `HIDDEN` hoặc `DRAFT` TUYỆT ĐỐI KHÔNG được xóa cứng hoặc làm mất dữ liệu các yêu cầu dịch vụ (`ServiceRequest`), token tra cứu hay hồ sơ vận hành đã phát sinh trước đó (`BR-16`).
- **FR-006**: Hệ thống PHẢI ngăn chặn mọi thao tác (bao gồm chuyển sang `HIDDEN`, chuyển về `DRAFT`, hoặc đổi loại trang) nếu thao tác đó khiến số lượng trang dịch vụ (`SERVICE`) đang ở trạng thái `PUBLISHED` giảm xuống `0` khi website đang hoạt động phục vụ khách hàng.
- **FR-007**: Hệ thống PHẢI ngăn chặn mọi thao tác ẩn trang Liên hệ (`CONTACT`) đang `PUBLISHED` cuối cùng hoặc xóa/làm trống phương thức liên hệ cuối cùng (phải duy trì ít nhất một phương thức liên hệ hợp lệ như hotline hoặc email) trên trang liên hệ đang `PUBLISHED`.
- **FR-008**: Toàn bộ nội dung HTML soạn thảo và dữ liệu cấu trúc nhập qua CMS PHẢI được làm sạch khỏi thẻ/thuộc tính/đoạn mã kịch bản nguy hiểm (`<script>`, `javascript:`, event handlers...) trước khi hiển thị công khai và xem trước (`NFR-12`).
- **FR-009**: Hệ thống PHẢI cung cấp chức năng xem trước (`Preview`) chỉ dành cho `ADM`, cho phép xem bản hiển thị trực quan (kể cả trạng thái `DRAFT` và `HIDDEN`) theo đúng quy chuẩn giao diện website công khai trước khi xuất bản.
- **FR-010**: Mọi thao tác tạo mới, chỉnh sửa nội dung hoặc thay đổi trạng thái CMS bởi `ADM` PHẢI được ghi nhận vào nhật ký lịch sử bất biến (`BR-17`) bao gồm: người thực hiện, thời điểm thực hiện (`Asia/Ho_Chi_Minh`), hành động, trạng thái trước, trạng thái sau và tóm tắt thay đổi; nhật ký này và tên người cập nhật chỉ xem được trong CMS nội bộ và TUYỆT ĐỐI KHÔNG lộ ra website công khai (`BR-18`).
- **FR-011**: Tất cả các điểm truy cập tạo, sửa, chuyển trạng thái, xem danh sách và xem trước CMS (bao gồm cả giao diện web và API nội bộ) PHẢI được kiểm tra xác thực và phân quyền chặt chẽ ở backend cho vai trò `ADM` (`NFR-01`); mọi tài khoản không có quyền (`GST`, `DSP`, `SAL`, `MGR`) PHẢI bị từ chối trước khi xử lý dữ liệu.
- **FR-012**: Dữ liệu khởi tạo và kiểm thử CMS PHẢI bao gồm đầy đủ nội dung ba nhóm dịch vụ theo `GUIDE-PUB-001`, nội dung FAQ theo `FAQ-PUB-001`, nội dung liên hệ có phương thức liên hệ hoạt động, và ít nhất một nội dung `DRAFT`/`HIDDEN` phục vụ kiểm thử nghiệm thu (`01_Public_Website.pdf`).

### Key Entities *(include if feature involves data)*

- **Nội dung Website Công khai (`PublicContent`)**: Lưu giữ thông tin cấu hình và nội dung hiển thị cho các trang công khai với trạng thái vòng đời (`DRAFT` / `PUBLISHED` / `HIDDEN`), loại trang, mã dịch vụ liên kết tùy chọn, nội dung đã làm sạch, dữ liệu cấu trúc phụ trợ (như kênh liên hệ, FAQ, thông số tham khảo), thứ tự sắp xếp và người/thời điểm cập nhật gần nhất.
- **Nhật ký Thay đổi Nội dung (`PublicContentAuditLog`)**: Ghi nhận bất biến mọi sự kiện tạo mới, cập nhật nội dung hoặc chuyển đổi trạng thái trên một `PublicContent` (`BR-17`), lưu người thực hiện (`ADM`), thời điểm, hành động, trạng thái trước/sau và mô tả tóm tắt thay đổi.
- **Tài khoản & Vai trò Hệ thống (`User` / `ADM`)**: Bổ sung vai trò Quản trị nội dung/hệ thống `ADM` vào mô hình phân quyền, tách biệt với quyền nghiệp vụ vận hành/kinh doanh (`DSP`, `SAL`, `MGR`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% thao tác tạo mới, chỉnh sửa nội dung và chuyển trạng thái (`DRAFT` ↔ `PUBLISHED` ↔ `HIDDEN`) thực hiện qua tài khoản `ADM` được lưu chính xác và đồng bộ ngay tức thì trên website công khai đối với các bản `PUBLISHED` (hoặc ẩn ngay đối với `DRAFT`/`HIDDEN`), không ảnh hưởng tới bất kỳ yêu cầu dịch vụ nào đã tồn tại (`0` bản ghi yêu cầu bị mất).
- **SC-002**: 100% nỗ lực ẩn/chuyển nháp trang dịch vụ `PUBLISHED` cuối cùng hoặc xóa phương thức liên hệ cuối cùng trên trang Liên hệ `PUBLISHED` bị hệ thống từ chối ở tầng nghiệp vụ với thông báo giải thích rõ ràng (`0` trường hợp website rơi vào trạng thái không còn dịch vụ hoặc mất sạch liên hệ).
- **SC-003**: 100% nội dung chứa mã kịch bản/HTML nguy hiểm (`NFR-12`) bị loại bỏ thẻ độc hại trước khi kết xuất ở cả chế độ xem trước (`Preview`) lẫn trang công khai (`0` đoạn script thực thi được).
- **SC-004**: 100% yêu cầu truy cập hoặc chỉnh sửa CMS (web và API) từ người dùng chưa đăng nhập hoặc tài khoản không có vai trò `ADM` (`DSP`, `SAL`, `MGR`) bị từ chối ở backend (`NFR-01`); 100% người dùng `ADM` bị chặn truy cập các nghiệp vụ không được gán quyền như điều phối hay kinh doanh.
- **SC-005**: 100% thao tác tạo, sửa và đổi trạng thái nội dung tạo ra đầy đủ bản ghi lịch sử người/thời gian/trạng thái trước-sau (`BR-17`), và `0` thông tin người sửa hay nhật ký kiểm toán nội bộ bị lộ ra giao diện công khai (`BR-18`).
- **SC-006**: Giao diện CMS quản lý nội dung vận hành trọn vẹn ở độ phân giải desktop `1366×768` với lọc, tìm kiếm theo từ khóa và phân trang (`NFR-06`), bảo toàn dữ liệu nhập khi có lỗi biểu mẫu.

## Assumptions

- **Tái sử dụng bảng `PublicContent` từ PUB-01**: Mô hình `PublicContent` và bộ lọc HTML allowlist từ `PUB-01` đã có sẵn phần lớn trường cần thiết; `PUB-05` mở rộng thêm phần lịch sử thay đổi (`BR-17`), kiểm soát quy tắc bảo toàn dịch vụ/liên hệ cuối cùng, quyền `ADM`, và bộ giao diện/API quản trị CMS đầy đủ.
- **Tài khoản `ADM` khởi tạo phục vụ UAT & vận hành**: Sẽ bổ sung tài khoản demo/UAT cho vai trò `ADM` tách biệt với tài khoản `DSP`, `SAL`, `MGR` hiện có để đội kiểm thử nghiệm thu xác minh đầy đủ ma trận phân quyền `NFR-01` và giao dịch CMS.
- **Phạm vi chỉnh sửa nội dung liên hệ & FAQ**: Thông tin phương thức liên hệ chính (hotline, email, địa chỉ, giờ làm việc) và bộ câu hỏi FAQ được quản lý có cấu trúc ngay trong biểu mẫu CMS để tránh lỗi định dạng JSON cho quản trị viên không chuyên kỹ thuật, đồng thời vẫn hỗ trợ cập nhật dữ liệu chi tiết.
- **Không cho phép xóa cứng nội dung đã từng xuất bản hoặc đang dùng (`BR-16`)**: Quản trị viên dùng trạng thái `HIDDEN` để ngừng công khai nội dung thay cho xóa cứng, bảo đảm giữ toàn bộ lịch sử kiểm toán `BR-17`.
