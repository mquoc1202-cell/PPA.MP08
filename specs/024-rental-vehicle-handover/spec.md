# Feature Specification: Lập Biên Bản Bàn Giao Xe (RNT-03)

**Feature Branch**: `024-rental-vehicle-handover`  
**Created**: 2026-11-28  
**Status**: Draft  
**Input**: User description: "/speckit-specify tạo module RNT-03" (`docs/04_Vehicle_Rental.pdf`, mục RNT-03 & tài liệu liên quan `POL-RNT-001`, `SOP-RNT-001`, `TPL-RNT-001`, `FAQ-RNT-001`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Lập và xác nhận biên bản bàn giao xe (Priority: P1)

Là nhân viên bàn giao / điều phối (`DSP`), khi hồ sơ thuê xe đã giữ chỗ thành công (`RESERVED`) và khách hàng (hoặc người đại diện nhận xe) đến nhận xe đúng khung thời gian đã giữ, tôi muốn ghi nhận đầy đủ tình trạng xe thực tế, người nhận và đính kèm bằng chứng bàn giao để có căn cứ đối chiếu khi nhận lại xe (`RNT-04`) và chính thức bắt đầu thực hiện đơn thuê.

**Why this priority**: Đây là bước chuyển từ giữ lịch trên kế hoạch sang giao xe vật lý ngoài thực địa (`RESERVED -> HANDED_OVER`, đơn `CONFIRMED -> IN_PROGRESS`). Nếu chưa có biên bản bàn giao hợp lệ kèm số kilomet giao, nhiên liệu, tình trạng thân xe, phụ kiện và ảnh/biên bản đính kèm, doanh nghiệp không có cơ sở pháp lý và vận hành để đối chiếu hư hỏng, chênh lệch ODO hoặc phát sinh khi kết thúc chuyến thuê.

**Independent Test**: Có thể kiểm thử độc lập từ một đơn thuê ở trạng thái `CONFIRMED` kèm hồ sơ thuê đang giữ xe (`RESERVED`) và xe đang sẵn sàng (`ACTIVE`, không vướng công việc khác). Nhân viên `DSP` nhập đủ thông tin bàn giao theo mẫu `TPL-RNT-001` (thời gian bàn giao thực tế nằm trong khung giữ chỗ và không ở tương lai, tên người nhận, số kilomet >= 0, tình trạng thân xe, nhiên liệu mô tả, danh sách phụ kiện) và đính kèm ít nhất 1 tệp ảnh/biên bản hợp lệ (`PDF`/`JPG`/`PNG`, tối đa 5 MB/tệp). Kết quả: hồ sơ chuyển `HANDED_OVER`, đơn thuê chuyển `IN_PROGRESS`, lịch xe chuyển sang trạng thái đang sử dụng thực tế, lưu đầy đủ người thực hiện bàn giao, người nhận, dữ liệu biên bản và lịch sử kiểm toán (`BR-17`).

**Acceptance Scenarios**:

1. **Given** một đơn thuê `CONFIRMED` có hồ sơ thuê `RESERVED` gắn với một xe `ACTIVE` trong khung thời gian giữ chỗ hợp lệ, **When** nhân viên `DSP` lập và xác nhận biên bản bàn giao với đầy đủ thời gian bàn giao thực tế (nằm trong khung đã giữ và không ở tương lai), tên người nhận xe, số kilomet giao không âm, mô tả tình trạng thân xe, nhiên liệu, phụ kiện và ít nhất 1 tệp ảnh/biên bản hợp lệ (`PDF`/`JPG`/`PNG` <= 5 MB), **Then** hệ thống xác nhận biên bản, chuyển hồ sơ thuê sang `HANDED_OVER`, cập nhật trạng thái chung của đơn thuê sang `IN_PROGRESS`, chuyển lịch giữ xe sang trạng thái đang sử dụng thực tế, đồng thời ghi nhận đầy đủ người thực hiện bàn giao, người nhận xe và thời điểm hệ thống ghi nhận.
2. **Given** nhân viên `DSP` không đính kèm tệp ảnh/biên bản nào, hoặc đính kèm tệp sai định dạng ngoài `PDF`/`JPG`/`PNG`, hoặc tệp vượt quá `5 MB`, hoặc thiếu một trong các trường bắt buộc (người nhận, số kilomet âm, thiếu tình trạng thân xe/nhiên liệu/phụ kiện), **When** nhân viên gửi xác nhận bàn giao, **Then** hệ thống từ chối thao tác, chỉ rõ trường lỗi cần sửa, giữ nguyên các dữ liệu hợp lệ đã nhập trên biểu mẫu và giữ nguyên hồ sơ ở trạng thái `RESERVED`.
3. **Given** hợp đồng thuê và quy trình xác minh không có yêu cầu lưu bản sao giấy tờ định danh cá nhân (CCCD/CMND/GPLX), **When** nhân viên lập biên bản bàn giao, **Then** biểu mẫu không bắt buộc và hệ thống không thu giữ/lưu trữ bản sao giấy tờ định danh cá nhân vào kho chứng từ mặc định; nếu một trường hợp xác minh đặc thù theo hợp đồng yêu cầu ghi nhận xác minh định danh, chỉ tài khoản đủ thẩm quyền mới được truy cập và tài liệu phải tuân thủ thời hạn lưu trữ đã phê duyệt.

---

### User Story 2 - Kiểm soát sẵn sàng xe thực tế, khung thời gian giữ chỗ và chống bàn giao trùng lặp (Priority: P2)

Là nhân viên bàn giao / điều phối (`DSP`), hệ thống phải chặn việc bàn giao khi xe chưa thực sự được trả/giải phóng từ công việc trước (`BR-09`), chặn bàn giao ngoài khung giờ đã giữ chỗ mà không âm thầm tạo chồng lịch, và bảo đảm thao tác gửi lại hoặc tranh chấp cùng một xe không bao giờ giao nhầm một xe cho hai hồ sơ đồng thời (`NFR-05`).

**Why this priority**: Trong thực tế vận hành, một xe có thể bị trả trễ từ chuyến vận tải hoặc đơn thuê trước dù giờ kết thúc dự kiến đã qua, hoặc khách đến nhận xe lệch khung giờ đã giữ làm tăng nguy cơ chồng chéo lịch với khách kế tiếp. Ngoài ra, sự cố mạng khiến nhân viên bấm xác nhận hai lần không được làm hỏng biên bản hoặc giao trùng xe.

**Independent Test**: Có thể kiểm thử độc lập bằng ba kịch bản chặn: (a) Xe gắn cho hồ sơ B vẫn đang gắn vào một công việc trước chưa kết thúc/chưa nhận lại -> từ chối bàn giao theo `BR-09`; (b) Thời điểm bàn giao thực tế nằm trước giờ bắt đầu hoặc sau giờ kết thúc của lịch đang giữ -> từ chối bàn giao và hướng dẫn điều chỉnh lịch giữ qua `RNT-02` trước, không âm thầm tạo/sửa lịch gây chồng chéo; (c) Gửi lại cùng yêu cầu bàn giao bằng khóa chống lặp hoặc gửi đồng thời cho hai hồ sơ dùng chung xe -> chỉ một thao tác thực thi, lần gửi lại nhận đúng biên bản đã ghi nhận, không thể bàn giao cùng xe lần hai khi chưa nhận lại (`RNT-04`).

**Acceptance Scenarios**:

1. **Given** hồ sơ thuê đang ở trạng thái `RESERVED` với xe X, nhưng xe X đang được sử dụng trong một công việc vận tải hoặc một đơn thuê khác chưa thực sự kết thúc/giải phóng (`BR-09`) dù thời điểm kết thúc dự kiến đã qua, hoặc xe X vừa chuyển sang trạng thái bảo dưỡng/ngừng hoạt động (`BR-08`), **When** nhân viên `DSP` xác nhận bàn giao cho hồ sơ này, **Then** hệ thống từ chối bàn giao, thông báo rõ lý do xe chưa sẵn sàng thực tế hoặc không đủ điều kiện hoạt động và giữ nguyên trạng thái `RESERVED`.
2. **Given** hồ sơ thuê đang giữ xe theo khung thời gian `[start_reserved, end_reserved)`, **When** nhân viên `DSP` nhập thời điểm bàn giao thực tế sớm hơn `start_reserved` hoặc sau `end_reserved` (hoặc ở tương lai so với thời điểm hiện tại), **Then** hệ thống từ chối xác nhận bàn giao, không âm thầm sửa lịch hay tạo lịch chồng chéo mới, và yêu cầu điều phối điều chỉnh khung lịch giữ chỗ hợp lệ trước (theo `RNT-02`) nếu nhận xe sớm/trễ ngoài khung đã giữ.
3. **Given** nhân viên `DSP` vừa xác nhận bàn giao thành công (hoặc mạng bị chậm khiến trình duyệt/máy khách gửi lại cùng mã chống lặp cho thao tác bàn giao đó), **When** yêu cầu lặp lại được gửi tới hệ thống, **Then** hệ thống không báo lỗi chồng trạng thái giả và không tạo bản sao biên bản hay nhân đôi bằng chứng, mà trả về chính xác kết quả biên bản bàn giao đã ghi nhận; đồng thời không cho phép bàn giao cùng xe đó cho bất kỳ hồ sơ thuê nào khác cho đến khi xe được ghi nhận nhận lại (`RETURNED`/`RELEASED`).
4. **Given** hai điều phối viên mở cùng màn hình hồ sơ thuê đang `RESERVED` tại một thời điểm và cùng bấm xác nhận bàn giao, **When** một thao tác hoàn tất trước và làm tăng phiên bản hồ sơ, **Then** thao tác đến sau không được phép ghi đè âm thầm mà nhận thông báo xung đột dữ liệu / tải lại biên bản đã xác nhận.

---

### User Story 3 - Bất biến biên bản đã xác nhận, ghi chú bổ sung, phân quyền vai trò và bảo mật công khai (Priority: P3)

Là nhân viên vận hành, kinh doanh (`SAL`) và quản lý (`MGR`), sau khi biên bản bàn giao đã xác nhận, chúng tôi cần xem lại đầy đủ nội dung biên bản gốc không thể bị sửa hay xóa, có thể bổ sung ghi chú đính chính gắn rõ tác giả và thời gian bởi `DSP`, bảo đảm phân quyền nghiêm ngặt và không lộ dữ liệu bàn giao nội bộ ra trang tra cứu công khai của khách (`BR-18`).

**Why this priority**: Biên bản bàn giao là chứng từ làm căn cứ thanh kiểm tra khi nhận lại xe (`RNT-04`) và chốt hồ sơ (`RNT-05`). Nếu người dùng sửa/xóa được nội dung biên bản gốc sau khi xác nhận, tính toàn vẹn kiểm toán bị phá vỡ; đồng thời dữ liệu nội bộ/hiện trạng xe không được lộ trên cổng tra cứu công khai.

**Independent Test**: Có thể kiểm thử độc lập bằng cách kiểm tra sau khi hồ sơ đạt `HANDED_OVER`: thử gọi thao tác sửa/xóa biên bản gốc hoặc lập biên bản mới đều bị từ chối; `DSP` thêm ghi chú bổ sung và hệ thống hiển thị danh sách ghi chú nối tiếp có tên tác giả + thời gian; thử đăng nhập `SAL`/`MGR` để xem trang chi tiết (chỉ đọc, không thấy biểu mẫu lập bàn giao hay thêm ghi chú bổ sung) và thử thao tác ghi trái quyền với `SAL`, `MGR`, `WHS`, `FIN`, `ADM`, người dùng chưa đăng nhập (`401`/`403`); cuối cùng tra cứu bằng mã hồ sơ công khai (`PUB-04`) xác nhận không lộ biên bản bàn giao, ODO, tình trạng thân xe, ảnh bàn giao hay ghi chú bổ sung.

**Acceptance Scenarios**:

1. **Given** biên bản bàn giao đã được xác nhận và hồ sơ thuê ở trạng thái `HANDED_OVER` (hoặc `RETURNED`/`COMPLETED`), **When** bất kỳ người dùng nào xem lại hồ sơ thuê (với quyền `DSP`, `SAL`, hoặc `MGR`), **Then** toàn bộ thông tin biên bản bàn giao gốc (thời gian giao thực tế, thời gian hệ thống ghi nhận, người giao, người nhận, số kilomet giao, thân xe, nhiên liệu, phụ kiện, danh sách ảnh/tệp đính kèm có thể tải về) được hiển thị đầy đủ ở chế độ chỉ đọc và không cho phép chỉnh sửa hay xóa dữ liệu gốc.
2. **Given** một biên bản bàn giao đã được xác nhận và nhân viên `DSP` cần ghi nhận thêm thông tin phát sinh tại thời điểm bàn giao, **When** `DSP` gửi nội dung ghi chú bổ sung hợp lệ, **Then** hệ thống lưu ghi chú bổ sung theo dạng nối tiếp (không sửa đè biên bản gốc), tự động gắn tác giả (`DSP` thực hiện) và dấu thời gian thực hiện, đồng thời hiển thị rõ lịch sử ghi chú bổ sung theo thứ tự thời gian.
3. **Given** hồ sơ thuê đang ở trạng thái `UNASSIGNED`, `RETURNED`, `COMPLETED`, hoặc thuộc đơn thuê đã `CANCELLED`, **When** bất kỳ ai cố gắng lập biên bản bàn giao hoặc sửa đổi kết quả bàn giao, **Then** hệ thống từ chối thao tác và giữ nguyên dữ liệu hiện có.
4. **Given** người dùng thuộc vai trò `SAL` hoặc `MGR` truy cập hồ sơ thuê, **When** xem giao diện hoặc tra cứu chi tiết, **Then** chỉ thấy thông tin ở chế độ chỉ đọc (xem biên bản và tải tệp bằng chứng theo quyền), không thấy thao tác lập bàn giao hay thêm ghi chú bổ sung; mọi thao tác ghi từ tài khoản không có vai trò `DSP` hoặc chưa đăng nhập đều bị từ chối ở tầng xử lý nghiệp vụ và API (`NFR-01`).
5. **Given** khách hàng tra cứu tiến độ đơn thuê bằng mã tra cứu và token hợp lệ qua kênh công khai (`PUB-04`), **When** hồ sơ đã chuyển sang `HANDED_OVER` (`IN_PROGRESS`), **Then** trang công khai chỉ hiển thị trạng thái vận hành công khai và mốc thời gian bàn giao công khai tương ứng, tuyệt đối không hiển thị biển số/thông tin xe nội bộ nếu không thuộc phạm vi công khai, tên người giao nội bộ, số kilomet, tình trạng thân xe, ảnh biên bản hay ghi chú bổ sung (`BR-18`).

---

### Edge Cases

- **Tệp đính kèm không hợp lệ hoặc không có tệp (`NFR-07`)**: Hồ sơ thiếu ảnh/biên bản bàn giao, tệp có phần mở rộng giả mạo, định dạng khác `PDF`/`JPG`/`PNG`, tệp rỗng (0 byte) hoặc dung lượng vượt `5 MB` đều bị hệ thống kiểm tra và từ chối; các trường văn bản hợp lệ đã nhập không bị xóa mất khi hiển thị lại lỗi.
- **Số kilomet giao biên trị**: Cho phép `0` (xe mới xuất xưởng), từ chối số âm (`< 0`) hoặc giá trị không phải số nguyên hợp lệ.
- **Ghi nhận muộn thời điểm bàn giao**: Cho phép nhân viên bàn giao nhập thời điểm bàn giao thực tế trong quá khứ gần (vẫn phải nằm trong khung `[start_reserved, end_reserved)` của booking và không sớm hơn mốc xác nhận giữ xe bất hợp lý hoặc ở tương lai); hệ thống lưu tách biệt `thời điểm bàn giao thực tế` (nhân viên nhập) và `thời điểm hệ thống ghi nhận` (`recorded_at`).
- **Khoảng thời gian giữ xe vừa kết thúc sát giờ khách nhận**: Nếu thời điểm bàn giao thực tế xảy ra sau `reserved_end_time` của booking hiện tại, hệ thống bắt buộc từ chối để điều phối viên điều chỉnh lại lịch giữ chỗ qua `RNT-02` (có kiểm tra xung đột với khách kế tiếp) rồi mới được bàn giao, không âm thầm mở rộng booking.
- **Lịch sử thay đổi xe trước bàn giao (`RNT-02` -> `RNT-03`)**: Nếu hồ sơ từng đổi xe/đổi giờ giữ qua `RNT-02`, biên bản bàn giao phải đối chiếu đúng xe và khung giờ giữ mới nhất đã xác nhận.
- **Kiểm soát nội dung nhập & an toàn hiển thị (`NFR-12`)**: Các chuỗi tên người nhận, tình trạng thân xe, nhiên liệu, phụ kiện và ghi chú bổ sung được cắt khoảng trắng thừa đầu/cuối, giới hạn độ dài hợp lý (`1–200` cho tên người nhận, `<= 2000` cho mô tả/ghi chú) và được làm sạch trước khi hiển thị để không thực thi mã/kịch bản độc hại.
- **Bảo mật giấy tờ định danh**: Hệ thống không tạo trường bắt buộc upload ảnh CCCD/CMND/GPLX trên màn hình bàn giao mặc định; nếu quy trình hợp đồng cụ thể yêu cầu ghi nhận đã đối chiếu giấy tờ, chỉ lưu thông tin xác nhận đối chiếu hoặc tài liệu có phân quyền riêng và thời hạn lưu trữ được phê duyệt.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống CHỈ cho phép lập và xác nhận biên bản bàn giao xe khi đơn dịch vụ loại thuê xe đang ở trạng thái `CONFIRMED` và hồ sơ thuê tương ứng đang ở trạng thái `RESERVED`; mọi trạng thái khác (`UNASSIGNED`, `HANDED_OVER`, `RETURNED`, `COMPLETED`, `CANCELLED`) phải bị từ chối.
- **FR-002**: Chỉ người dùng đã xác thực sở hữu vai trò `DSP` mới được phép lập biên bản bàn giao và thêm ghi chú bổ sung; các vai trò `SAL` và `MGR` chỉ được xem biên bản, ghi chú bổ sung và tải bằng chứng ở chế độ chỉ đọc; mọi vai trò khác (`WHS`, `FIN`, `ADM`) và khách chưa đăng nhập không được phép truy cập hay thực hiện thay đổi (`NFR-01`).
- **FR-003**: Trước khi xác nhận bàn giao, hệ thống PHẢI kiểm tra lại xe gắn với hồ sơ thuê đang ở trạng thái sẵn sàng (`ACTIVE`, không bảo dưỡng/ngừng sử dụng theo `BR-08`) và đang sẵn sàng thực tế theo `BR-09` (không tồn tại công việc vận tải hoặc đơn thuê khác chưa trả/chưa giải phóng thực tế cho cùng xe đó, kể cả khi giờ dự kiến đã qua).
- **FR-004**: Hệ thống PHẢI kiểm tra thời điểm bàn giao thực tế không nằm ở tương lai và nằm trong khung thời gian giữ xe đã xác nhận của hồ sơ (`[reserved_start_time, reserved_end_time]`); nếu bàn giao ngoài khung thời gian đã giữ, hệ thống PHẢI từ chối thao tác và yêu cầu điều chỉnh khung lịch giữ chỗ hợp lệ trước (`RNT-02`), tuyệt đối không âm thầm tạo mới hoặc ghi đè booking gây chồng lịch.
- **FR-005**: Biên bản bàn giao PHẢI thu thập và kiểm tra hợp lệ đầy đủ các trường theo `TPL-RNT-001`: thời điểm bàn giao thực tế, tên/người đại diện nhận xe (`1–200` ký tự), số kilomet giao (`>= 0`), mô tả tình trạng thân xe, mô tả mức nhiên liệu, danh sách phụ kiện kèm theo và ít nhất một tệp ảnh hoặc bản quét biên bản bàn giao.
- **FR-006**: Toàn bộ tệp đính kèm của biên bản bàn giao PHẢI tuân thủ `NFR-07`: chỉ chấp nhận định dạng `PDF`, `JPG`, `PNG`, dung lượng tối đa `5 MB` mỗi tệp, kiểm tra định dạng thực tế và kích thước ở tầng xử lý nghiệp vụ, lưu với tên tệp an toàn không thực thi, và chỉ cho phép tải xuống khi người dùng có quyền xem hồ sơ thuê.
- **FR-007**: Hệ thống KHÔNG tự động thu thập hay lưu trữ bản sao giấy tờ định danh cá nhân (CCCD/CMND/GPLX) trong quy trình bàn giao mặc định nếu hợp đồng và quy trình xác minh không yêu cầu; trường hợp hợp đồng có yêu cầu xác minh giấy tờ đặc thù, việc lưu trữ chỉ được thực hiện khi có đánh dấu yêu cầu từ hợp đồng và phải áp dụng kiểm soát quyền truy cập cùng thời hạn lưu trữ đã phê duyệt.
- **FR-008**: Khi dữ liệu và bằng chứng hợp lệ, hệ thống PHẢI thực hiện cập nhật nguyên tử (`NFR-05`): tạo biên bản bàn giao đã xác nhận, lưu người thực hiện bàn giao (`DSP`), người nhận xe, thời điểm giao thực tế và thời điểm hệ thống ghi nhận; chuyển hồ sơ thuê `RESERVED -> HANDED_OVER`; chuyển trạng thái đơn thuê chung `CONFIRMED -> IN_PROGRESS`; chuyển lịch sử dụng xe dùng chung sang trạng thái đang sử dụng thực tế; tăng số phiên bản hồ sơ; và ghi nhận nhật ký kiểm toán (`BR-17`).
- **FR-009**: Hệ thống PHẢI bảo đảm một xe không thể bị bàn giao lần thứ hai trong khi chưa được ghi nhận nhận lại (`RNT-04`), đồng thời hỗ trợ gửi lại thao tác an toàn khi lặp lại: nếu yêu cầu bàn giao lặp lại khớp với khóa chống lặp của biên bản vừa xác nhận, hệ thống trả về nguyên trạng biên bản đã ghi nhận mà không tạo trùng biên bản hay nhân đôi tệp đính kèm; nếu có hai yêu cầu đồng thời trên cùng hồ sơ chưa chốt, người đến sau nhận thông báo xung đột tải lại thay vì ghi đè âm thầm.
- **FR-010**: Biên bản bàn giao sau khi đã xác nhận là **bất biến**: hệ thống cho phép xem lại đầy đủ thông tin và tải tệp đính kèm nhưng tuyệt đối không cho phép chỉnh sửa hay xóa bất kỳ trường dữ liệu hoặc bằng chứng gốc nào của biên bản đã xác nhận.
- **FR-011**: Đối với biên bản bàn giao đã xác nhận (`HANDED_OVER` hoặc giai đoạn sau của vòng đời thuê), nhân viên `DSP` có thể thêm **ghi chú bổ sung** dạng nối tiếp (`append-only`); mỗi ghi chú bổ sung BẮT BUỘC lưu và hiển thị nội dung (sau kiểm tra độ dài và làm sạch `NFR-12`), tác giả thực hiện và dấu thời gian hệ thống tạo ghi chú.
- **FR-012**: Dữ liệu bàn giao nội bộ (biên bản chi tiết, thông tin người nhận/người giao nội bộ, số kilomet, tình trạng xe, ảnh/biên bản đính kèm và ghi chú bổ sung) PHẢI được cô lập hoàn toàn khỏi giao diện và phản hồi tra cứu công khai (`PUB-04` theo `BR-18`).

### Key Entities *(include if feature involves data)*

- **Hồ sơ thuê xe (Rental Record)**: Mở rộng theo dõi giai đoạn bàn giao từ `RESERVED -> HANDED_OVER`, lưu liên kết tới xe được giao, thời điểm bàn giao thực tế, tên người nhận xe, và các trường biên bản bàn giao cốt lõi phục vụ đối chiếu ở `RNT-04`/`RNT-05` và khóa chỉnh sửa `RNT-02` sau bàn giao.
- **Biên bản bàn giao / Bằng chứng bàn giao (Rental Handover Document & Evidence)**: Lưu thông tin chi tiết lần xác nhận bàn giao (thời điểm giao thực tế, thời điểm hệ thống ghi nhận, người giao `DSP`, người nhận xe, số kilomet giao, tình trạng thân xe, mức nhiên liệu, danh sách phụ kiện, cờ/tài liệu xác minh định danh nếu hợp đồng yêu cầu kèm thời hạn lưu trữ, mã chống gửi lặp) và danh sách tệp đính kèm (`PDF`/`JPG`/`PNG <= 5 MB`) thuộc tính bất biến sau xác nhận.
- **Ghi chú bổ sung biên bản (Rental Handover Addendum Note)**: Thực thể ghi chú nối tiếp (`append-only`) gắn với biên bản bàn giao đã xác nhận, lưu nội dung ghi chú, mã/tên tác giả (`DSP`) và dấu thời gian hệ thống tạo.
- **Lịch sử dụng nguồn lực dùng chung (Shared Resource Booking)**: Bản ghi đặt xe loại thuê xe (`RENTAL`) chuyển từ trạng thái giữ chỗ sang trạng thái đang sử dụng thực tế khi bàn giao thành công, tiếp tục chặn mọi điều phối vận tải (`TRN-02`/`BR-07`/`BR-09`) và thuê xe khác cho đến khi nhận lại xe (`RNT-04`).
- **Nhật ký kiểm toán hồ sơ thuê (Rental Audit Log)**: Ghi nhận sự kiện xác nhận bàn giao xe (trạng thái trước `RESERVED`, trạng thái sau `HANDED_OVER`, tác nhân, thời điểm, người nhận và số kilomet giao) và sự kiện thêm ghi chú bổ sung (`BR-17`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% trường hợp bàn giao hợp lệ (đủ trường `TPL-RNT-001`, tệp đính kèm hợp lệ `NFR-07`, trong khung lịch đã giữ, xe sẵn sàng `BR-08`/`BR-09`) chuyển đồng bộ hồ sơ thuê sang `HANDED_OVER`, đơn thuê sang `IN_PROGRESS` và lịch xe sang đang sử dụng thực tế trong một lần thực hiện duy nhất.
- **SC-002**: 100% thao tác bàn giao vi phạm điều kiện sẵn sàng xe (`BR-09`), ngoài khung thời gian giữ chỗ đã xác nhận, thiếu dữ liệu/bằng chứng hợp lệ (`NFR-07`), hoặc thực hiện sau khi xe đã bàn giao đều bị từ chối với thông báo rõ ràng mà không tạo lịch chồng chéo hay làm sai lệch giữ chỗ hiện tại.
- **SC-003**: Trong kịch bản gửi lại thao tác nhiều lần hoặc gửi đồng thời hai yêu cầu cho cùng hồ sơ/cùng xe, 0% trường hợp sinh hai biên bản bàn giao hoặc cho phép bàn giao cùng xe lần hai trước khi xe được trả (`RNT-04`); gửi lại cùng khóa thao tác trả về đúng biên bản đã xác nhận.
- **SC-004**: 100% biên bản bàn giao đã xác nhận không thể bị sửa hoặc xóa dữ liệu gốc; mọi bổ sung sau xác nhận đều được ghi nhận tách biệt kèm tác giả và thời gian, và 0% thông tin bàn giao nội bộ bị lộ trên kênh tra cứu công khai (`PUB-04`).
- **SC-005**: Nhân viên bàn giao hoàn thành việc lập biên bản và đính kèm ảnh/tài liệu trên giao diện một màn hình với thông báo rõ trường lỗi (khi nhập sai vẫn giữ dữ liệu hợp lệ đã nhập) dưới 2 phút cho mỗi lượt bàn giao tiêu chuẩn.

## Assumptions

- Việc kiểm soát điều kiện đặt cọc, đánh giá tín dụng hoặc điều khoản hợp đồng dài hạn thuộc hồ sơ thương mại riêng như đã xác định trong `04_Vehicle_Rental.pdf` ("Màn hình chính"), không chặn quy trình lập biên bản vận hành trừ khi có chỉ thị xác minh giấy tờ từ dữ liệu hợp đồng/đơn.
- Danh mục xe (`ACTIVE`/`MAINTENANCE`/`INACTIVE`), lịch sử dụng dùng chung (`FREIGHT` và `RENTAL`), quy trình giữ xe (`RNT-01`), đổi/bỏ giữ xe (`RNT-02`), hủy đơn (`SAL-09`) và tra cứu công khai (`PUB-04`) đã sẵn sàng trong hệ thống và được kế thừa trực tiếp.
- Múi giờ chuẩn hiển thị và đối chiếu nghiệp vụ là `Asia/Ho_Chi_Minh`, định dạng lưu trữ thời gian chuẩn hóa nhất quán trong hệ thống.
- Chức năng nhận lại xe (`RNT-04`) và hoàn tất hồ sơ (`RNT-05`) sẽ kế thừa dữ liệu biên bản bàn giao (`HANDED_OVER`) do `RNT-03` tạo ra mà không ghi đè dữ liệu phần bàn giao (`TPL-RNT-001`).
