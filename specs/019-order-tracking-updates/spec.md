# Feature Specification: Theo Dõi và Cập Nhật Đơn Dịch Vụ (SAL-07)

**Feature Branch**: `019-order-tracking-updates`  
**Created**: 2026-11-28  
**Status**: Draft  
**Input**: User description: "/speckit-specify tạo module SAL-07" (tham chiếu `docs/02_Sales_and_Service_Orders.pdf` — Mục `SAL-07`, `POL-SAL-002`, `SOP-SAL-001`, `TPL-SAL-002` và `docs/00_Overall_SRS.pdf` — `BR-06`, `BR-13`, `BR-15`, `BR-16`, `BR-17`, `BR-18`, Mục 4.2, Mục 4.3, Mục 5, `NFR-01`, `NFR-06`, `NFR-12`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Theo dõi toàn diện tình hình thực hiện, phân công, mốc thực tế và công nợ đơn dịch vụ (Priority: P1)

Là nhân viên kinh doanh (SAL) hoặc quản lý (MGR), tôi muốn xem đầy đủ tình hình hiện tại của một đơn dịch vụ trên một màn hình theo dõi thống nhất gồm thông tin đã chốt, trạng thái chung và trạng thái chi tiết vận hành, thông tin phân công xe/tài xế hoặc lưu kho, các mốc thời gian thực tế, tổng hợp phải thu/đã thu/còn lại và lịch sử kiểm toán để chủ động phối hợp với khách hàng và bộ phận thực hiện.

**Why this priority**: Đây là công cụ vận hành hằng ngày giúp bộ phận kinh doanh nắm chính xác đơn hàng đang ở bước nào mà không cần hỏi thủ công đội điều phối, kho bãi hay kế toán.

**Independent Test**: Có thể kiểm thử độc lập cho từng loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`): mở chi tiết đơn dịch vụ sau khi đơn đã được điều phối phân công hoặc phát sinh các mốc vận hành/thanh toán -> màn hình hiển thị đúng thông tin chốt bất biến (`BR-16`), trạng thái chung tách biệt trạng thái chi tiết vận hành (SRS Mục 4.2), biển số xe/tài xế được phân công (nếu có), dòng thời gian các mốc thực tế/sự cố, bảng tổng hợp tài chính theo `BR-13` (giá chốt, phụ phí đã duyệt nếu có, tổng phải thu, đã thu, còn lại, trạng thái thanh toán và cờ quá hạn theo SRS Mục 4.3) cùng nhật ký lịch sử `BR-17`.

**Acceptance Scenarios**:

1. **Given** một đơn dịch vụ đã xác nhận (`FREIGHT`, `RENTAL`, hoặc `WAREHOUSE`) đang ở trạng thái ban đầu hoặc đã được điều phối phân công xe/tài xế và ghi nhận các mốc thực tế, **When** nhân viên `SAL` hoặc quản lý `MGR` mở hồ sơ chi tiết theo dõi đơn, **Then** hệ thống hiển thị đầy đủ bản chụp thông tin khách hàng (`BR-16`), phạm vi/lịch cam kết chốt, trạng thái chung của đơn tách biệt với trạng thái chi tiết vận hành hiện thời, thông tin phân công hiện hành (xe, tài xế nếu có) và dòng thời gian các mốc thực tế/sự cố theo thứ tự thời gian.
2. **Given** một đơn dịch vụ chưa hủy hoặc đã hủy hợp lệ, **When** người có quyền xem chi tiết đơn, **Then** hệ thống hiển thị rõ tổng giá trị chốt ban đầu, phần phụ phí đã được chấp nhận (nếu có), tổng phải thu hiệu lực (`= 0` nếu đơn đã hủy theo `BR-13`), tổng đã thu, số còn phải thu, trạng thái thanh toán (`UNPAID`, `PARTIALLY_PAID`, `PAID` hoặc `NOT_APPLICABLE` nếu đơn hủy), ngày đến hạn thanh toán kèm cảnh báo quá hạn nếu quá ngày đến hạn và vẫn còn số dư phải thu.
3. **Given** danh sách đơn dịch vụ có nhiều đơn ở các trạng thái và tình hình thanh toán khác nhau, **When** nhân viên `SAL` hoặc `MGR` lọc/tìm kiếm theo trạng thái đơn, trạng thái vận hành, trạng thái thanh toán hoặc quá hạn, **Then** hệ thống hiển thị đúng danh sách tương ứng kèm lịch sử kiểm toán đầy đủ trên từng đơn (`BR-17`, `NFR-06`).

---

### User Story 2 - Cập nhật ghi chú liên hệ chăm sóc khách hàng và kiểm soát xung đột đồng thời (Priority: P1)

Là nhân viên kinh doanh (SAL), tôi muốn cập nhật ghi chú liên hệ và bổ sung nhật ký trao đổi chăm sóc khách hàng trên đơn dịch vụ (như xác nhận lại thời gian liên hệ đầu mối, nhắc lịch giao nhận hoặc ghi nhận đề nghị trao đổi) với cơ chế bảo vệ chống ghi đè âm thầm khi có người khác đồng thời thao tác.

**Why this priority**: Trong quá trình đơn đang triển khai, nhân viên kinh doanh liên tục trao đổi với khách hàng và điều phối. Cơ chế cập nhật ghi chú có kiểm toán và chống ghi đè đồng thời bảo đảm thông tin phối hợp thông suốt mà không mất dữ liệu do lưu chồng chéo (SRS Mục 5).

**Independent Test**: Có thể kiểm thử độc lập bằng cách: (a) đăng nhập `SAL`, cập nhật ghi chú liên hệ mới trên một đơn đang hoạt động -> ghi chú mới được lưu, hiển thị người thực hiện, thời điểm cập nhật và ghi nhật ký kiểm toán `BR-17` (với lịch sử thay đổi trước/sau); (b) mở cùng một đơn ở hai phiên làm việc, phiên thứ nhất lưu cập nhật ghi chú thành công trước, phiên thứ hai cố lưu dựa trên phiên bản cũ -> hệ thống từ chối ghi đè âm thầm và yêu cầu tải lại dữ liệu mới nhất.

**Acceptance Scenarios**:

1. **Given** một đơn dịch vụ đang còn hiệu lực (`CONFIRMED` hoặc `IN_PROGRESS`), **When** nhân viên `SAL` nhập nội dung ghi chú liên hệ hợp lệ kèm thông tin thời gian/kênh trao đổi nếu cần và gửi lưu với phiên bản hồ sơ hiện tại, **Then** hệ thống cập nhật ghi chú liên hệ trên đơn, lưu nhận dạng người cập nhật/thời điểm cập nhật và bổ sung một mục bất biến vào lịch sử trao đổi/kiểm toán (`BR-17`).
2. **Given** nhân viên `SAL` A và nhân viên `SAL` B cùng mở trang chi tiết một đơn ở cùng phiên bản ban đầu, **When** `SAL` A lưu cập nhật ghi chú thành công trước và sau đó `SAL` B gửi yêu cầu lưu với phiên bản cũ, **Then** hệ thống từ chối thao tác của `SAL` B, không ghi đè âm thầm nội dung của `SAL` A, thông báo rõ hồ sơ vừa bị thay đổi và giữ nguyên dữ liệu vừa nhập để `SAL` B đối chiếu trước khi lưu lại (SRS Mục 5).
3. **Given** đơn dịch vụ đã hoàn tất (`COMPLETED`) hoặc đã hủy (`CANCELLED`), **When** nhân viên `SAL` thực hiện cập nhật thông tin liên hệ trên đơn, **Then** hệ thống vẫn giữ nguyên giá trị chốt và trạng thái kết thúc của đơn; nếu chính sách không cho phép sửa đổi vận hành/thương mại hoặc thiếu nội dung hợp lệ thì từ chối rõ ràng và không làm thay đổi trạng thái đơn.

---

### User Story 3 - Chặn tự ý sửa giá chốt/trạng thái vận hành/khoản thu, hướng dẫn đổi lịch/phạm vi theo chính sách và bảo mật truy cập (Priority: P1)

Là quản lý kiểm soát quy trình và bảo mật, tôi muốn bảo đảm nhân viên kinh doanh không thể tự ý sửa trạng thái giao nhận vận hành, khoản thu thanh toán hay giá đã chốt trên đơn; mọi nhu cầu đổi lịch/xe trước vận hành được dẫn hướng sang phân hệ điều phối, thay đổi phạm vi/loại dịch vụ/giá chốt phải tạo yêu cầu mới sau khi xử lý đơn cũ theo quy định (`POL-SAL-002`), đồng thời giữ phân quyền và cô lập dữ liệu công khai `PUB-04`.

**Why this priority**: Ngăn ngừa gian lận hoặc sai lệch chéo phòng ban (kinh doanh tự sửa trạng thái vận hành hay số tiền đã thu), bảo toàn chuẩn kiểm soát nội bộ `NFR-01`, `POL-SAL-002` và `BR-18`.

**Independent Test**: Có thể kiểm thử độc lập bằng cách: (a) thử gửi yêu cầu thay đổi trạng thái đơn, trạng thái vận hành, giá chốt hoặc số tiền đã thu qua giao diện hoặc gửi trực tiếp lên điểm tiếp nhận của hệ thống dưới vai trò `SAL` -> hệ thống từ chối mọi thay đổi đối với các trường bị cấm này; (b) kiểm tra phần hướng dẫn thay đổi lịch/xe/phạm vi trên chi tiết đơn (`POL-SAL-002`) và liên kết khởi tạo yêu cầu mới; (c) đăng nhập `MGR` xem ở chế độ chỉ đọc (không cập nhật được ghi chú liên hệ), `ADM` hoặc người chưa đăng nhập bị chặn (`NFR-01`), và tra cứu công khai `PUB-04` không lộ ghi chú liên hệ nội bộ hay thông tin tài chính (`BR-18`).

**Acceptance Scenarios**:

1. **Given** người dùng `SAL` đang thao tác cập nhật trên một đơn dịch vụ, **When** gửi kèm yêu cầu sửa đổi trạng thái chung của đơn, trạng thái chi tiết vận hành, thông tin phân công xe/tài xế, số tiền chốt hoặc khoản thu/số dư, **Then** hệ thống từ chối toàn bộ các thay đổi trái thẩm quyền đó ngay tại tầng xử lý nghiệp vụ (`SAL-07`, `NFR-01`) và không làm biến đổi giá trị chốt hay tiến độ vận hành/tài chính.
2. **Given** đơn dịch vụ đang chờ thực hiện (`CONFIRMED` trước lúc vận hành bắt đầu) hoặc khách hàng yêu cầu đổi phạm vi, loại dịch vụ hay giá chốt, **When** nhân viên `SAL` xem khu vực điều chỉnh đơn theo `POL-SAL-002` và `TPL-SAL-002`, **Then** hệ thống hiển thị rõ quy tắc: việc đổi lịch/xe do điều phối viên (`DSP`) thực hiện tại phân hệ vận hành (có kiểm tra xung đột lịch), còn mọi thay đổi về phạm vi, loại dịch vụ hoặc giá chốt bị chặn sửa trực tiếp trên đơn này và cho phép ghi nhận phiếu trao đổi/dẫn sang tạo yêu cầu dịch vụ mới liên kết sau khi xử lý đơn cũ hợp lệ.
3. **Given** người dùng mang vai trò `MGR`, `DSP`, `WHS`, `FIN`, `ADM` hoặc chưa đăng nhập, **When** truy cập màn hình/tác vụ cập nhật ghi chú liên hệ của `SAL-07`, **Then** `MGR` được xem toàn bộ chi tiết theo dõi đơn nhưng không có quyền chỉnh sửa ghi chú liên hệ của `SAL`; các vai trò không có thẩm quyền thương mại (`ADM`/chưa đăng nhập) bị từ chối truy cập (`NFR-01`), và mọi ghi chú liên hệ nội bộ hoàn toàn không xuất hiện tại cổng tra cứu công khai `PUB-04` (`BR-18`).

---

### Edge Cases

- Đơn dịch vụ có các mốc vận hành từ phân hệ vận tải (`ASSIGNED`, `PICKED_UP`, `IN_TRANSIT`, `DELIVERED`, `COMPLETED`) hoặc sự cố/trễ đang mở: màn hình theo dõi phải phản ánh đồng bộ trạng thái chung của đơn (ví dụ tự động phản ánh `IN_PROGRESS` khi chuyến đã `PICKED_UP`/`IN_TRANSIT`/`DELIVERED`, `COMPLETED` khi hoàn thành) và cờ cảnh báo sự cố/trễ tách biệt với trạng thái chung theo SRS Mục 4.2.
- Nhân viên `SAL` nhập ghi chú liên hệ rỗng, chỉ toàn khoảng trắng, vượt quá 2.000 ký tự, hoặc chứa thẻ kịch bản nguy hiểm: hệ thống làm sạch/kiểm tra theo `NFR-12`, báo lỗi chỉ rõ trường cần sửa và giữ nguyên dữ liệu hợp lệ đã nhập.
- Hai nhân viên `SAL` cùng lúc cập nhật ghi chú liên hệ trên cùng một đơn, hoặc một thao tác vận hành vừa thay đổi phiên bản của đơn ngay trước khi `SAL` bấm lưu ghi chú: phiên bản gửi lên không khớp phiên bản hiện hành -> trả cảnh báo xung đột để tải lại trước khi lưu, tuyệt đối không ghi đè âm thầm.
- Đơn đã thanh toán đủ (`PAID`) nhưng sau đó được ghi nhận phụ phí phát sinh (ở module phụ phí): cấu trúc tổng hợp tài chính của đơn phải luôn tính động theo quy tắc `BR-13` (giá chốt + tổng phụ phí được duyệt trừ đi tổng đã thu hợp lệ).
- Khách hàng yêu cầu thay đổi phạm vi/giá chốt khi đơn chưa hoàn thành: hệ thống chặn sửa trực tiếp dòng phí/giá chốt và cung cấp đường dẫn rõ ràng tới việc đóng/hủy đơn đủ điều kiện hoặc tạo yêu cầu mới có liên kết tham chiếu tới yêu cầu/đơn cũ (`POL-SAL-002`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cung cấp màn hình và dữ liệu theo dõi chi tiết đơn dịch vụ cho `SAL` và `MGR`, hiển thị đầy đủ trên một giao diện thống nhất: bản chụp thông tin khách hàng bất biến (`BR-16`), mã yêu cầu và báo giá/phiên bản nguồn, phạm vi công việc và điều kiện chốt, ngày đến hạn thanh toán, trạng thái chung của đơn tách biệt hoàn toàn với trạng thái chi tiết vận hành (SRS Mục 4.2), và chi tiết đặc thù dịch vụ (`FREIGHT` / `RENTAL` / `WAREHOUSE`).
- **FR-002**: Hệ thống PHẢI tổng hợp và hiển thị theo thời gian thực từ các bản ghi liên kết: thông tin phân công hiện hành (xe, biển số, tài xế hoặc người phụ trách thực hiện tương ứng với từng loại dịch vụ nếu đã phân công), cờ sự cố/trễ nếu đang phát sinh, và dòng thời gian các mốc vận hành thực tế đã ghi nhận theo thứ tự thời gian.
- **FR-003**: Hệ thống PHẢI tính toán và hiển thị bảng tổng hợp tài chính của đơn đúng theo quy tắc `BR-13` và SRS Mục 4.3: giá trị chốt ban đầu từ báo giá được chấp thuận, phụ phí đã được chấp nhận (mặc định `0 VND` nếu chưa phát sinh), tổng phải thu hiệu lực (`= 0` nếu đơn đã `CANCELLED`), tổng đã thu hợp lệ (`0 VND` nếu chưa có khoản thu), số tiền còn phải thu, trạng thái thanh toán suy ra động (`UNPAID` | `PARTIALLY_PAID` | `PAID` | `NOT_APPLICABLE`), và cờ cảnh báo quá hạn thanh toán riêng biệt (`ngày hiện tại > ngày đến hạn thanh toán` khi còn số dư > 0 và đơn chưa hủy).
- **FR-004**: Hệ thống PHẢI cho phép nhân viên `SAL` chỉnh sửa ghi chú liên hệ tổng quát trên đơn và bổ sung bản ghi nhật ký liên hệ phối hợp chăm sóc khách hàng (`TPL-SAL-002`: kênh liên hệ, nội dung trao đổi, lý do/ảnh hưởng nếu có, người thực hiện, thời điểm ghi nhận) với nhật ký kiểm toán bất biến không xóa dấu (`BR-17`).
- **FR-005**: Hệ thống PHẢI áp dụng kiểm soát xung đột cập nhật đồng thời (khóa phiên bản) cho mọi thao tác cập nhật ghi chú liên hệ trên đơn (SRS Mục 5): khi phiên bản hiện hành của đơn đã thay đổi bởi người hoặc tiến trình khác, thao tác lưu sau phải bị từ chối rõ ràng với thông báo tải lại dữ liệu mới nhất, tuyệt đối không ghi đè âm thầm, đồng thời giữ lại nội dung người dùng vừa nhập trên biểu mẫu.
- **FR-006**: Hệ thống PHẢI chặn triệt để tại tầng xử lý nghiệp vụ mọi nỗ lực của `SAL` (qua giao diện hoặc gửi trực tiếp) nhằm tự sửa trạng thái chung của đơn, trạng thái chi tiết vận hành, thông tin phân công xe/tài xế, ngày đến hạn thanh toán, giá đã chốt hoặc số tiền đã thu/còn lại.
- **FR-007**: Hệ thống PHẢI hỗ trợ quy trình hướng dẫn xử lý thay đổi theo `POL-SAL-002` và `TPL-SAL-002`: hiển thị rõ phân quyền đổi lịch/đổi xe trước vận hành thuộc về bộ phận điều phối (`DSP`), ngăn chặn sửa trực tiếp phạm vi/loại dịch vụ/giá chốt trên đơn đã tạo, và cung cấp thao tác dẫn hướng khởi tạo yêu cầu dịch vụ mới liên kết nguồn sau khi xử lý đơn cũ hợp lệ.
- **FR-008**: Hệ thống PHẢI mở rộng bộ lọc trên danh sách đơn dịch vụ để người dùng `SAL` và `MGR` lọc được theo trạng thái đơn, loại dịch vụ, trạng thái thanh toán (hoặc đơn quá hạn thanh toán) và từ khóa tìm kiếm, với phân trang chuẩn (`NFR-06`).
- **FR-009**: Hệ thống PHẢI kiểm soát chặt phân quyền tại backend (`NFR-01`): `SAL` được xem và cập nhật ghi chú liên hệ; `MGR` được xem toàn bộ chi tiết theo dõi đơn nhưng bị từ chối khi cập nhật ghi chú; các vai trò ngoài phạm vi thương mại (`ADM` hoặc người chưa đăng nhập) bị từ chối truy cập; mọi văn bản nhập vào phải được làm sạch chống mã độc (`NFR-12`) và toàn bộ ghi chú liên hệ, dữ liệu tài chính/phân công nội bộ tuyệt đối không rò rỉ ra cổng tra cứu công khai `PUB-04` (`BR-18`).

### Key Entities *(include if feature involves data)*

- **Đơn Dịch Vụ (Service Order)**: Thực thể đơn hàng trung tâm đã có từ `SAL-06`, lưu thông tin chốt bất biến (`BR-16`), ghi chú liên hệ chăm sóc khách hàng hiện hành, nhận dạng người/thời điểm cập nhật liên hệ gần nhất và phiên bản hồ sơ dùng cho kiểm soát xung đột đồng thời.
- **Nhật Ký Liên Hệ Trên Đơn (`TPL-SAL-002`)**: Chuỗi lịch sử bất biến ghi nhận từng lần liên hệ, điều chỉnh ghi chú chăm sóc khách hàng hoặc tiếp nhận đề nghị trao đổi từ khách (kênh liên hệ, nội dung trao đổi, lý do/ảnh hưởng tham chiếu nếu có, nội dung trước/sau, người thực hiện, thời điểm ghi nhận) hiển thị theo thời gian và không cho phép xóa sửa làm mất dấu (`BR-17`).
- **Tổng Hợp Vận Hành & Tài Chính Đơn (Đọc tổng hợp từ liên kết)**: Thông tin tổng hợp chỉ đọc lấy từ bản ghi vận hành liên kết (chuyến vận tải kèm phân công xe/tài xế, sự cố và các mốc thực tế; hồ sơ thuê xe; lô hàng kho kèm các dòng hàng/tồn) và các khoản thu/phụ phí đã ghi nhận (nếu có) để hiển thị chính xác tình hình thực hiện và công nợ `BR-13` trên một màn hình theo dõi duy nhất.
- **Nhật Ký Kiểm Toán Đơn (`BR-17`)**: Nhật ký kiểm toán các sự kiện trên đơn, bổ sung sự kiện cập nhật ghi chú liên hệ kèm tóm tắt thay đổi và người thực hiện.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% đơn dịch vụ thuộc cả 3 loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`) hiển thị đồng nhất và chính xác thông tin chốt bất biến, trạng thái chung tách biệt trạng thái vận hành, phân công xe/tài xế (khi có), dòng thời gian mốc thực tế và công nợ (`tổng phải thu`, `đã thu`, `còn lại`, `trạng thái thanh toán`, `cờ quá hạn`) đúng theo `BR-13` và SRS Mục 4.2–4.3.
- **SC-002**: 100% thao tác cập nhật ghi chú liên hệ hợp lệ của `SAL` được lưu kèm nhật ký kiểm toán `BR-17`, và 100% trường hợp hai người thao tác đồng thời với phiên bản cũ bị từ chối xung đột thay vì ghi đè âm thầm (SRS Mục 5).
- **SC-003**: 100% yêu cầu cố ý sửa trái phép trạng thái vận hành, phân công xe/tài xế, giá chốt, phạm vi chốt hoặc khoản thu từ `SAL` đều bị từ chối ở tầng nghiệp vụ, và 100% truy cập trái vai trò (`MGR` ghi, `ADM`/chưa đăng nhập truy cập) bị chặn theo `NFR-01`.
- **SC-004**: Nhân viên `SAL` hoặc quản lý `MGR` kiểm tra được đầy đủ tình hình vận hành và tài chính của một đơn trong dưới 30 giây trên giao diện chuẩn `NFR-06` (`1366×768` không tràn ngang), và 0% ghi chú liên hệ hay thông tin tài chính nội bộ rò rỉ qua `PUB-04` (`BR-18`).

## Assumptions

- Tại thời điểm triển khai `SAL-07`, phân hệ phụ phí (`SAL-08`), hủy đơn (`SAL-09`) và thu tiền kế toán (`FIN`) chưa được triển khai đầy đủ thành các giao dịch thu/chi riêng; do đó tổng hợp tài chính `SAL-07` tính `tổng phụ phí đã duyệt = 0 VND` và `tổng đã thu = 0 VND` theo công thức `BR-13` trên giá trị chốt từ báo giá (và tự động `= 0 VND` cho toàn bộ đơn `CANCELLED`), đồng thời thiết kế sẵn điểm tổng hợp mở rộng khi các giao dịch phụ phí/khoản thu được bổ sung ở các module sau.
- Tương tự, phần đọc thông tin phân công và mốc thực tế hỗ trợ đầy đủ liên kết trực tiếp tới chuyến vận tải (xe, tài xế, các mốc thực tế, sự cố) cho `FREIGHT`, hồ sơ thuê xe cho `RENTAL`, và lô hàng kho kèm dòng hàng/tồn cho `WAREHOUSE` theo dữ liệu hiện có trong hệ thống; khi các module vận hành thuê/kho mở rộng thêm sự kiện chi tiết về sau, giao diện theo dõi sẽ tự động hiển thị thêm các mốc mới.
- Việc thực hiện đổi xe, đổi tài xế hoặc dời lịch trình thực tế của đơn trước khi vận hành bắt đầu thuộc quyền thao tác của `DSP` ở phân hệ điều phối vận tải; `SAL-07` không nhân đôi chức năng điều phối lịch xe của `DSP` mà chỉ hiển thị kết quả phân công/mốc thực tế và cung cấp nơi ghi nhận trao đổi/đề nghị phối hợp (`TPL-SAL-002`) cùng liên kết tạo yêu cầu mới khi đổi phạm vi/loại dịch vụ/giá chốt (`POL-SAL-002`).
