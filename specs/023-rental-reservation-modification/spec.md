# Feature Specification: Module RNT-02 — Đổi hoặc bỏ giữ xe

**Feature Branch**: `023-rental-reservation-modification`  
**Created**: 2026-11-28  
**Status**: Draft  
**Input**: User description: "/speckit-specify tạo module RNT-02"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Đổi xe hoặc khung thời gian giữ xe trước bàn giao (Priority: P1)

Là điều phối viên (`DSP`), tôi muốn từ một hồ sơ thuê xe đang ở trạng thái `RESERVED` (chưa bàn giao) thực hiện đổi sang một xe phù hợp khác và/hoặc điều chỉnh lại khung thời gian giữ xe `[bắt đầu, kết thúc)` kèm lý do và ghi chú trao đổi đã thống nhất với khách hàng, đồng thời bảo đảm toàn bộ thay đổi được kiểm tra lại điều kiện lịch/xe và đồng bộ hiển thị thống nhất trên bảng lịch dùng chung với phân hệ vận tải.

**Why this priority**: Trong thực tế vận hành cho thuê xe trước thời điểm giao xe, khách hàng thường thay đổi thời gian nhận/trả hoặc điều phối cần đổi phương tiện thay thế khi lịch đội xe biến động; khả năng đổi xe/khung giờ chuẩn xác quyết định trực tiếp tính liên tục trước bước bàn giao (`RNT-03`).

**Independent Test**: Từ một hồ sơ thuê `RESERVED` đã giữ xe A cho khung giờ cũ, điều phối viên nhập lý do và ghi chú trao đổi với khách hàng, đổi sang xe B (hoặc giữ nguyên xe A nhưng dời sang khung giờ mới hợp lệ không trùng lịch đơn khác); xác minh hồ sơ vẫn ở `RESERVED`, giữ chỗ cũ được thay thế bằng giữ chỗ mới trên nguồn lịch dùng chung, bảng lịch vận tải/thuê xe hiển thị khớp thông tin mới và nhật ký kiểm toán (`BR-17`) ghi nhận đầy đủ giá trị trước/sau.

**Acceptance Scenarios**:

1. **Given** hồ sơ thuê đang ở trạng thái `RESERVED` gắn với xe A và khung thời gian cũ thuộc một đơn dịch vụ thuê xe `CONFIRMED`, **When** điều phối viên nhập đầy đủ lý do và ghi chú trao đổi với khách hàng, rồi gửi yêu cầu đổi sang xe B (`ACTIVE`, đủ điều kiện `BR-08`) hoặc khung giờ `[bắt đầu mới, kết thúc mới)` không xung đột với bất kỳ giữ chỗ nào của các đơn khác (`BR-07`, `BR-09`), **Then** hệ thống cập nhật nhất quán giữ chỗ trên nguồn dữ liệu dùng chung (thay thế giữ chỗ cũ bằng giữ chỗ mới), gắn duy nhất xe mới và khung giờ mới vào hồ sơ thuê ở trạng thái `RESERVED`, đồng thời ghi nhật ký kiểm toán (`BR-17`) với xe/lịch cũ, xe/lịch mới, lý do và ghi chú trao đổi.
2. **Given** điều phối viên chỉ muốn dời khung thời gian giữ xe của chính xe A hiện tại (cùng xe, đổi khung giờ mới) và xe A không bị giữ bởi đơn nào khác trong phần thời gian mới mở rộng, **When** điều phối viên gửi yêu cầu đổi lịch trên cùng xe A kèm lý do và ghi chú trao đổi với khách, **Then** hệ thống loại trừ giữ chỗ hiện tại của chính hồ sơ thuê này khi đối chiếu trùng lịch (`BR-07`), xác nhận không có xung đột ngoại lai và cập nhật khung thời gian giữ mới thành công.
3. **Given** thao tác đổi xe hoặc đổi khung giờ vừa thành công, **When** điều phối viên hoặc người dùng xem màn hình lịch xe dùng chung của phân hệ vận tải và chi tiết hồ sơ thuê/đơn dịch vụ, **Then** giữ chỗ cũ không còn hiệu lực chiếm dụng xe cũ, giữ chỗ mới hiển thị đồng nhất trên xe và khung giờ mới, trong khi giá trị thương mại và phạm vi đã chốt của đơn không thay đổi.

---

### User Story 2 - Bảo toàn giữ chỗ cũ khi đổi thất bại và cho phép bỏ giữ xe về `UNASSIGNED` (Priority: P2)

Là điều phối viên (`DSP`), tôi muốn hệ thống bảo đảm giữ chỗ cũ tuyệt đối không bị mất nếu quá trình giữ xe/lịch mới thất bại do trùng lịch hoặc lỗi đồng thời, và cho phép tôi chủ động bỏ giữ xe khi cần để đưa hồ sơ thuê từ `RESERVED` về lại `UNASSIGNED` (nhưng chưa hủy đơn dịch vụ).

**Why this priority**: Nếu hủy giữ chỗ cũ trước khi giữ mới thành công mà giữ mới thất bại, đơn thuê sẽ mất xe đột ngột ("mất trắng giữ chỗ"); ngược lại, khi khách tạm hoãn chưa chốt được xe thay thế, điều phối viên phải giải phóng xe cho đội xe khác mà không làm hủy đơn thương mại sai quy trình.

**Independent Test**: Thử đổi một hồ sơ `RESERVED` sang xe đang bảo dưỡng, xe `IN_PROGRESS` chưa giải phóng, hoặc xe bị trùng lịch bởi đơn vận tải/thuê xe khác (`BR-07`/`BR-08`/`BR-09`), xác minh giao dịch thất bại và giữ chỗ cũ còn nguyên vẹn; sau đó thực hiện bỏ giữ xe với lý do và ghi chú trao đổi hợp lệ, xác minh xe cũ được giải phóng hoàn toàn trên lịch dùng chung, hồ sơ thuê quay về `UNASSIGNED` còn đơn dịch vụ vẫn giữ `CONFIRMED`.

**Acceptance Scenarios**:

1. **Given** hồ sơ thuê đang ở trạng thái `RESERVED` giữ xe A trong khung giờ T1, **When** điều phối viên yêu cầu đổi sang xe B đang bảo dưỡng/ngừng hoạt động (`BR-08`), xe B đang có giữ chỗ quá hạn chưa trả (`BR-09`), hoặc xe B bị trùng lịch bởi chuyến vận tải (`FREIGHT`) hay đơn thuê khác (`RENTAL`) tại khung giờ mới (`BR-07`), **Then** hệ thống từ chối toàn bộ thao tác đổi với thông báo rõ nguyên nhân/chi tiết lịch xung đột, đồng thời giữ nguyên giữ chỗ xe A trong khung giờ T1 không hề bị hủy hay sửa đổi.
2. **Given** hai điều phối viên thao tác đồng thời: một người cố đổi hồ sơ thuê sang xe B cùng lúc người kia giữ xe B cho đơn khác trong khung giờ chồng lấn (`NFR-05`), **When** hệ thống xử lý đồng thời, **Then** chỉ tối đa một bên giữ được xe B; yêu cầu còn lại thất bại với cảnh báo xung đột đồng thời và hồ sơ đổi thất bại vẫn giữ nguyên giữ chỗ xe A ban đầu.
3. **Given** hồ sơ thuê đang ở trạng thái `RESERVED` và điều phối viên cần bỏ giữ xe hoàn toàn trước bàn giao, **When** điều phối viên nhập lý do và ghi chú trao đổi với khách hàng rồi xác nhận bỏ giữ xe, **Then** hệ thống giải phóng hoàn toàn giữ chỗ tài nguyên liên kết trên nguồn lịch dùng chung, gỡ liên kết xe khỏi hồ sơ thuê, đưa trạng thái chi tiết của hồ sơ thuê về `UNASSIGNED`, ghi nhận nhật ký kiểm toán (`BR-17`) và **không hủy đơn dịch vụ** (đơn dịch vụ vẫn ở `CONFIRMED`; nếu cần hủy đơn hoàn toàn phải thực hiện theo quy trình hủy đơn có kiểm soát `SAL-09`).

---

### User Story 3 - Khóa trạng thái tiền bàn giao, bắt buộc lý do/trao đổi, bất biến giá chốt và phân quyền `DSP` (Priority: P3)

Là quản lý vận hành và nhân viên kinh doanh/điều phối, tôi muốn chỉ những hồ sơ thuê ở trạng thái `RESERVED` mới được đổi hoặc bỏ giữ kèm đầy đủ lý do và ghi chú trao đổi khách hàng, không cho phép chỉnh sửa giá hay phạm vi thương mại từ màn hình giữ lịch, và chỉ điều phối viên (`DSP`) mới có quyền thực hiện trong khi `SAL`/`MGR` chỉ xem (`NFR-01`).

**Why this priority**: Ngăn chặn việc sửa ngược hồ sơ sau khi xe đã bàn giao thực tế (`HANDED_OVER` trở đi), bảo vệ sự minh bạch tài chính theo `POL-RNT-001` (phát sinh chi phí phải qua `SAL-08` chứ không sửa ngầm giá chốt) và duy trì kỷ luật phân quyền.

**Independent Test**: Thử đổi/bỏ giữ trên hồ sơ đang `UNASSIGNED`, đã `HANDED_OVER`/`RETURNED`/`COMPLETED` hoặc thuộc đơn đã hủy `CANCELLED`; thử gửi thiếu lý do hoặc thiếu ghi chú trao đổi khách; thử gửi kèm thông tin sửa giá chốt/phạm vi đơn; và thử truy cập/thực hiện từ `SAL`, `MGR`, `WHS`, `FIN`, `ADM`, người chưa đăng nhập; xác minh hệ thống chặn tất cả trường hợp sai phạm và giữ nguyên dữ liệu thương mại.

**Acceptance Scenarios**:

1. **Given** hồ sơ thuê không ở trạng thái `RESERVED` (bao gồm `UNASSIGNED`, `HANDED_OVER`, `RETURNED`, `COMPLETED`, hoặc thuộc đơn đã `CANCELLED`), **When** người dùng gửi yêu cầu đổi xe/lịch hoặc bỏ giữ xe, **Then** hệ thống từ chối toàn bộ thao tác và không thay đổi giữ chỗ hay trạng thái hiện hành.
2. **Given** điều phối viên gửi yêu cầu đổi xe/lịch hoặc bỏ giữ xe nhưng bỏ trống hoặc nhập không đạt độ dài tối thiểu cho **lý do thay đổi** hoặc **ghi chú trao đổi với khách hàng** (`NFR-12`), **When** hệ thống kiểm tra đầu vào, **Then** hệ thống từ chối yêu cầu, chỉ rõ trường còn thiếu/không hợp lệ và giữ nguyên các giá trị hợp lệ người dùng đã nhập.
3. **Given** bất kỳ yêu cầu nào tìm cách thay đổi phạm vi dịch vụ, đơn giá, tổng tiền chốt hay ngày thanh toán của đơn dịch vụ thông qua thao tác đổi/bỏ giữ lịch, **When** hệ thống tiếp nhận, **Then** hệ thống từ chối sửa đổi các trường thương mại này (`POL-RNT-001`, `BR-13`) và hướng dẫn điều phối hoặc kinh doanh sử dụng quy trình đề nghị phụ phí (`SAL-08`) hoặc tạo đơn thay thế nếu thay đổi vượt phạm vi đã chốt.
4. **Given** người dùng đã đăng nhập với vai trò `SAL` hoặc `MGR`, **When** xem hồ sơ thuê xe đã giữ (`RESERVED`) hoặc lịch sử đổi/bỏ giữ, **Then** chỉ xem được ở chế độ chỉ đọc; mọi nỗ lực thực hiện đổi hoặc bỏ giữ xe từ các vai trò không có `DSP` (`SAL`, `MGR`, `WHS`, `FIN`, `ADM`) hoặc người chưa đăng nhập đều bị từ chối ở backend (`NFR-01`).

---

### Edge Cases

- **Gửi lặp thao tác đổi/bỏ giữ (Idempotency & Concurrency `NFR-05`)**: Nếu điều phối viên bấm gửi lặp thao tác bỏ giữ hoặc gửi lại đúng thông số đổi vừa thực hiện khi phiên bản hồ sơ đã chuyển dịch bởi thao tác khác trước đó -> hệ thống phát hiện xung đột phiên bản và thông báo tải lại hồ sơ thay vì ghi đè âm thầm hay giải phóng sai lịch mới.
- **Đổi xe cùng biển số và trùng khớp y hệt khung thời gian hiện tại**: Nếu không có thay đổi nào về xe lẫn khung giờ -> hệ thống từ chối yêu cầu đổi vô nghĩa hoặc thông báo dữ liệu xe và khung thời gian không thay đổi so với lịch giữ hiện tại.
- **Khoảng thời gian mới chạm biên (`end_A == start_B`)**: Theo `BR-07`, lịch mới chạm biên với lịch của một công việc khác không bị coi là trùng lịch và vẫn được phép đổi nếu xe đạt chuẩn `BR-08` và không đang `IN_PROGRESS` quá hạn (`BR-09`).
- **Thời điểm bắt đầu khung giờ mới nằm trong quá khứ**: Khi đổi sang khung giờ mới, thời điểm kết thúc phải lớn hơn thời điểm bắt đầu và thời điểm bắt đầu mới không được nằm trong quá khứ (`Mục 5`).
- **Thông tin trao đổi khách & lý do nội bộ trên `PUB-04`**: Khách hàng tra cứu tiến độ công khai qua `PUB-04` chỉ thấy trạng thái chung `CONFIRMED` / tiến độ công khai theo `BR-18`, tuyệt đối không lộ lý do đổi/bỏ giữ, ghi chú trao đổi nội bộ hay biển số xe.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép vai trò `DSP` từ màn hình chi tiết hồ sơ thuê đang ở trạng thái `RESERVED` (đơn dịch vụ `CONFIRMED`) thực hiện một trong hai thao tác: **Đổi xe / đổi khung thời gian giữ** hoặc **Bỏ giữ xe**.
- **FR-002**: Cả thao tác **đổi xe/khung giờ** và **bỏ giữ xe** ĐỀU PHẢI bắt buộc người dùng cung cấp: **lý do thay đổi** và **ghi chú trao đổi với khách hàng** (được làm sạch dữ liệu đầu vào an toàn theo `NFR-12`).
- **FR-003**: Trước khi thực hiện thao tác đổi xe/khung giờ, hệ thống PHẢI kiểm tra lại toàn bộ điều kiện theo `BR-07`, `BR-08`, `BR-09` và Mục 5:
  - Khung thời gian mới dạng nửa mở `[bắt đầu, kết thúc)` với `kết thúc > bắt đầu` và `bắt đầu` không ở quá khứ.
  - Xe mục tiêu phải tồn tại, ở trạng thái sẵn sàng hoạt động (`ACTIVE`) và đáp ứng tải trọng mong muốn nếu có lọc (`BR-08`).
  - Xe mục tiêu không có giữ chỗ đang mở (`IN_PROGRESS`) chưa giải phóng thực tế dù quá hạn (`BR-09`) và không bị trùng lịch trên nguồn dữ liệu giữ chỗ dùng chung của cả vận tải (`FREIGHT`) và thuê xe (`RENTAL`), có loại trừ giữ chỗ hiện tại của chính hồ sơ thuê đang đổi để cho phép đổi khung giờ trên cùng xe (`BR-07`).
- **FR-004**: Thao tác **đổi xe/khung giờ** PHẢI thực hiện nguyên tử trong một giao dịch có kiểm soát xung đột đồng thời (`NFR-05`):
  - Kiểm tra lại điều kiện lịch/xe và khóa phiên bản hồ sơ thuê trước khi sửa dữ liệu.
  - Nếu kiểm tra mới thất bại hoặc gặp xung đột đồng thời, toàn bộ giao dịch PHẢI rollback và **giữ nguyên hoàn toàn giữ chỗ cũ, xe cũ và khung giờ cũ**; đồng thời trả về thông báo xung đột chi tiết để điều phối viên chọn lại.
  - Nếu thành công: hủy/giải phóng giữ chỗ cũ của hồ sơ thuê này, tạo/cập nhật giữ chỗ mới (`RENTAL`, gắn đúng 1 xe mới, 0 tài xế), cập nhật xe và khung giờ giữ mới trên hồ sơ thuê (trạng thái vẫn là `RESERVED`), tăng phiên bản hồ sơ, và ghi nhật ký kiểm toán (`BR-17`) bao gồm thông tin xe/lịch trước và sau đổi, lý do và ghi chú trao đổi với khách.
- **FR-005**: Thao tác **bỏ giữ xe** PHẢI thực hiện nguyên tử (`NFR-05`): giải phóng toàn bộ giữ chỗ hiện hành của hồ sơ thuê trên nguồn lịch dùng chung, xóa liên kết xe và khung giờ giữ khỏi hồ sơ thuê, đưa trạng thái chi tiết hồ sơ thuê từ `RESERVED` về `UNASSIGNED`, đồng bộ trạng thái vận hành hiển thị trên đơn dịch vụ về `UNASSIGNED`, **giữ nguyên trạng thái chung của đơn dịch vụ là `CONFIRMED` (chưa hủy đơn — muốn hủy đơn phải thực hiện theo `SAL-09`)**, tăng phiên bản hồ sơ và ghi nhật ký kiểm toán (`BR-17`) kèm lý do và ghi chú trao đổi khách.
- **FR-006**: Hệ thống PHẢI đồng bộ kết quả đổi xe/khung giờ hoặc bỏ giữ ngay lập tức trên bảng lịch xe dùng chung của phân hệ vận tải để phân hệ vận tải (`FREIGHT`) phản ánh chính xác xe và khoảng thời gian vừa được giải phóng hoặc vừa được giữ mới.
- **FR-007**: Hệ thống PHẢI từ chối đổi/bỏ giữ nếu hồ sơ thuê không ở trạng thái `RESERVED` (chặn `UNASSIGNED`, `HANDED_OVER`, `RETURNED`, `COMPLETED`, `CANCELLED`), từ chối các thao tác cố ý sửa đổi phạm vi/giá chốt/ngày đến hạn thanh toán (`POL-RNT-001`, `BR-13`), và giữ nguyên toàn bộ snapshot thương mại đã chốt (`BR-16`).
- **FR-008**: Hệ thống PHẢI áp dụng phân quyền tại backend (`NFR-01`): chỉ người dùng có vai trò `DSP` được thực hiện đổi xe/khung giờ hoặc bỏ giữ xe; `SAL` và `MGR` chỉ xem trạng thái giữ xe và lịch sử kiểm toán ở chế độ chỉ đọc; mọi vai trò khác (`WHS`, `FIN`, `ADM`) hoặc người chưa đăng nhập bị từ chối truy cập.

### Key Entities *(include if feature involves data)*

- **Hồ sơ thuê xe**: Lưu trữ trạng thái chi tiết (`UNASSIGNED` / `RESERVED`), xe hiện đang giữ (1 xe duy nhất hoặc trống khi bỏ giữ), khung giờ giữ hiện tại, lý do/người thực hiện cập nhật gần nhất và bộ đếm phiên bản kiểm soát cập nhật đồng thời.
- **Giữ chỗ tài nguyên dùng chung**: Đại diện cho khoảng chiếm dụng xe loại thuê xe (`RENTAL`) chia sẻ cùng nguồn với vận tải (`FREIGHT`), được thay thế nhất quán khi đổi xe/khung giờ hoặc chuyển sang trạng thái đã giải phóng khi bỏ giữ.
- **Nhật ký kiểm toán hồ sơ thuê**: Lưu vết bất biến cho mỗi hành động đổi giữ xe hoặc bỏ giữ xe, ghi rõ xe/lịch trước và sau thay đổi, lý do, ghi chú trao đổi với khách hàng, người thực hiện và thời gian (`BR-17`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% thao tác đổi xe/khung giờ hợp lệ trên hồ sơ `RESERVED` cập nhật đồng bộ giữ chỗ trên nguồn lịch dùng chung, giữ nguyên 1 xe cho 1 đơn ở `RESERVED`, hiển thị thống nhất ngay lập tức trên lịch vận tải/thuê xe và lưu đầy đủ nhật ký kiểm toán `BR-17` (kèm lý do và ghi chú trao đổi khách).
- **SC-002**: 100% trường hợp đổi xe/lịch mới vi phạm `BR-07`, `BR-08`, `BR-09` hoặc thua trong tranh chấp đồng thời (`NFR-05`) bảo toàn 100% giữ chỗ cũ (0 trường hợp bị mất booking cũ khi giữ mới thất bại).
- **SC-003**: 100% thao tác bỏ giữ hợp lệ giải phóng hoàn toàn giữ chỗ tài nguyên cũ, đưa hồ sơ về `UNASSIGNED` sẵn sàng giữ lại qua `RNT-01` và giữ nguyên trạng thái `CONFIRMED` trên đơn dịch vụ (0 trường hợp tự động hủy đơn sai thẩm quyền `SAL-09`).
- **SC-004**: 100% yêu cầu đổi/bỏ giữ trên hồ sơ không ở `RESERVED`, thiếu lý do/ghi chú trao đổi, tìm cách sửa giá chốt thương mại, hoặc gửi từ vai trò không phải `DSP` bị chặn chính xác tại backend (`NFR-01`).

## Assumptions

- `RNT-02` áp dụng cho hồ sơ thuê đã được giữ xe thành công qua `RNT-01` (trạng thái `RESERVED`, trước khi bàn giao `RNT-03`).
- Khi thay đổi nhu cầu thuê dẫn đến thay đổi giá trị hợp đồng hoặc chi phí phát sinh, nhân viên kinh doanh/điều phối thực hiện ghi nhận đề nghị phụ phí qua quy trình `SAL-08` hoặc lập đơn mới theo `SAL-06`, độc lập với màn hình điều chỉnh lịch của `RNT-02`.
- Khi bỏ giữ xe mà khách hàng muốn chấm dứt hợp đồng hoàn toàn trước thực hiện, `SAL` / `MGR` thực hiện quy trình hủy đơn có kiểm soát `SAL-09`.
