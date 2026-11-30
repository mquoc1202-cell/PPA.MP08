# Feature Specification: Module RNT-01 — Tra cứu và giữ xe

**Feature Branch**: `022-rental-vehicle-reservation`  
**Created**: 2026-11-28  
**Status**: Draft  
**Input**: User description: "/speckit-specify tạo module RNT-01 của d:\PPA.MP08_GROUP3\docs\04_Vehicle_Rental.pdf"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Tra cứu xe khả dụng và giữ xe cho đơn thuê đã xác nhận (Priority: P1)

Là nhân viên điều phối (`DSP`), tôi muốn từ một đơn dịch vụ thuê xe không kèm tài xế đã được xác nhận (`CONFIRMED`) mở công cụ tra cứu xe khả dụng theo loại xe, tải trọng mong muốn và khoảng thời gian bắt đầu/kết thúc thuê dự kiến, sau đó chọn và giữ một xe phù hợp để chuyển hồ sơ thuê từ `UNASSIGNED` sang `RESERVED`, bảo đảm xe sẵn sàng cung cấp cho khách đúng lịch.

**Why this priority**: Đây là bước nghiệp vụ cốt lõi khởi đầu vòng đời điều phối thuê xe không kèm tài xế; nếu chưa giữ được một xe khả dụng trên lịch dùng chung thì không thể thực hiện bàn giao (`RNT-03`) hay vận hành đơn thuê.

**Independent Test**: Từ một đơn dịch vụ thuê xe có trạng thái `CONFIRMED` và hồ sơ thuê ở trạng thái `UNASSIGNED`, nhân viên điều phối tìm kiếm xe theo loại xe, tải trọng tối thiểu mong muốn và khung thời gian thuê, chọn một xe đạt chuẩn còn trống lịch và xác nhận giữ xe; hệ thống ghi nhận giữ chỗ trên lịch dùng chung, gắn duy nhất xe đó vào hồ sơ thuê và chuyển trạng thái chi tiết sang `RESERVED`.

**Acceptance Scenarios**:

1. **Given** đơn dịch vụ loại thuê xe ở trạng thái `CONFIRMED` có hồ sơ thuê `UNASSIGNED` và trong đội xe có nhiều xe với trạng thái hoạt động, loại xe và tải trọng khác nhau, **When** điều phối viên lọc danh sách theo loại xe, tải trọng mong muốn và khoảng thời gian `[bắt đầu, kết thúc)`, **Then** hệ thống chỉ trả về các xe đang hoạt động hợp lệ, đáp ứng tải trọng khai báo và hoàn toàn trống lịch trong khoảng thời gian đó.
2. **Given** một xe phù hợp xuất hiện trong danh sách khả dụng cho hồ sơ thuê `UNASSIGNED`, **When** điều phối viên chọn xe đó và xác nhận giữ xe cho khung thời gian thuê đã kiểm tra, **Then** hệ thống tạo một giữ chỗ loại thuê xe trên nguồn lịch dùng chung, gắn duy nhất xe này (không gắn tài xế) vào hồ sơ thuê, chuyển trạng thái hồ sơ thuê từ `UNASSIGNED` sang `RESERVED` và lưu đầy đủ nhật ký kiểm toán (`BR-17`).
3. **Given** một hồ sơ thuê vừa được giữ xe thành công sang `RESERVED`, **When** người dùng xem lại danh sách đơn thuê, chi tiết đơn thuê hoặc bảng lịch xe dùng chung, **Then** thông tin xe giữ chỗ, khoảng thời gian giữ và trạng thái `RESERVED` hiển thị đồng nhất trên toàn hệ thống, trong khi trạng thái chung của đơn vẫn là `CONFIRMED` (chỉ chuyển sang `IN_PROGRESS` khi bàn giao xe).

---

### User Story 2 - Ngăn chặn xe không đủ điều kiện, chống trùng lịch liên phân hệ và kiểm soát đồng thời (Priority: P2)

Là nhân viên điều phối (`DSP`), tôi muốn hệ thống tự động loại trừ xe không đạt chuẩn, đối chiếu trùng lịch trên cùng nguồn lịch dùng chung của cả vận tải lẫn thuê xe, và bảo đảm không phát sinh giữ chỗ kép khi bấm lặp hoặc có hai thao tác giữ xe xảy ra đồng thời, để tuyệt đối không xảy ra xung đột cấp cùng một xe cho hai công việc chồng thời gian.

**Why this priority**: Trùng lịch xe giữa đơn vận tải và đơn thuê hoặc giữ xe hỏng/bảo dưỡng gây vỡ kế hoạch giao nhận, tranh chấp tài nguyên nghiêm trọng và vi phạm nguyên tắc nhất quán dữ liệu (`BR-07`, `BR-08`, `BR-09`, `NFR-05`).

**Independent Test**: Tạo tình huống xe đang bảo dưỡng/ngừng hoạt động, xe không đủ tải trọng, xe đã được phân công cho một chuyến vận tải hoặc một đơn thuê khác chồng khoảng giờ, và tình huống hai điều phối viên cùng lúc bấm giữ cùng một xe cho hai đơn khác nhau; xác minh hệ thống chặn chính xác mọi xe không hợp lệ và chỉ cho phép tối đa một yêu cầu cạnh tranh thành công.

**Acceptance Scenarios**:

1. **Given** đội xe có xe đang ở trạng thái bảo dưỡng hoặc ngừng hoạt động, xe có tải trọng nhỏ hơn mức mong muốn, hoặc xe đã có giữ chỗ ở trạng thái đang giữ/đang thực hiện của một chuyến vận tải (`FREIGHT`) hoặc một đơn thuê khác (`RENTAL`) có thời gian chồng lấn theo quy tắc `bắt đầu A < kết thúc B` và `bắt đầu B < kết thúc A` (`BR-07`), **When** điều phối viên tra cứu hoặc gửi yêu cầu giữ xe cho các xe đó, **Then** các xe không đạt chuẩn hoặc trùng lịch bị loại khỏi lựa chọn hợp lệ và nếu cố giữ trực tiếp sẽ bị từ chối với thông báo rõ lý do không đủ điều kiện hoặc chi tiết lịch bị xung đột.
2. **Given** xe đang có một giữ chỗ thuộc đơn thuê hoặc chuyến vận tải đã quá giờ kết thúc dự kiến nhưng xe vẫn chưa được ghi nhận trả/giải phóng thực tế (`BR-09`), **When** điều phối viên tra cứu khả năng dùng xe đó cho đơn thuê mới, **Then** hệ thống đánh dấu xe chưa sẵn sàng giải phóng và không cho giữ xe cho tới khi công việc trước đó hoàn tất giải phóng xe.
3. **Given** điều phối viên bấm gửi lại liên tiếp thao tác giữ xe trên cùng một hồ sơ thuê với cùng xe và khung giờ vừa được giữ thành công, **When** hệ thống tiếp nhận yêu cầu lặp lại, **Then** hệ thống không tạo thêm giữ chỗ thứ hai mà giữ nguyên duy nhất một giữ chỗ gắn một xe cho hồ sơ đó.
4. **Given** hai điều phối viên mở màn hình tìm kiếm khi cùng một xe còn trống và cùng lúc xác nhận giữ xe đó cho hai đơn thuê khác nhau (hoặc một đơn thuê và một chuyến vận tải) có khung giờ chồng lấn, **When** hệ thống xử lý hai yêu cầu đồng thời, **Then** chỉ một yêu cầu giữ xe thành công; yêu cầu còn lại bị từ chối hoàn toàn với thông báo xe vừa được giữ bởi hồ sơ khác và gợi ý chọn lại xe phù hợp, không lưu dữ liệu nửa chừng.

---

### User Story 3 - Kiểm soát nguồn gốc đơn hợp lệ và phân quyền truy cập (Priority: P3)

Là quản trị vận hành và nhân viên kinh doanh/quản lý, tôi muốn thao tác giữ xe chỉ được thực hiện từ đơn dịch vụ thuê xe đã xác nhận (`CONFIRMED`) đúng thẩm quyền điều phối (`DSP`), trong khi `SAL` và `MGR` chỉ có quyền xem, nhằm bảo vệ tính toàn vẹn thương mại và an toàn phân quyền (`BR-05`, `NFR-01`).

**Why this priority**: Ngăn chặn việc giữ xe cho các nhu cầu chưa chốt hoặc báo giá chưa được khách hàng đồng ý gây lãng phí phương tiện, đồng thời bảo đảm kiểm soát truy cập đúng vai trò trên giao diện và lớp xử lý nghiệp vụ.

**Independent Test**: Thử gửi yêu cầu giữ xe xuất phát từ mã yêu cầu website chưa chốt đơn, từ báo giá chưa chấp thuận, từ đơn vận tải không phải dịch vụ thuê xe, từ đơn đã hủy hoặc đã `RESERVED`, và thử truy cập bằng các tài khoản `SAL`, `MGR`, `WHS`, `FIN`, `ADM`, người chưa đăng nhập; kiểm tra chỉ `DSP` mới giữ được xe trên đơn thuê `CONFIRMED` ở trạng thái `UNASSIGNED`, còn `SAL`/`MGR` chỉ xem được trạng thái.

**Acceptance Scenarios**:

1. **Given** một yêu cầu từ website công khai hoặc một báo giá đang chờ phản hồi/từ chối/hết hạn chưa trở thành đơn thuê xe `CONFIRMED`, **When** điều phối viên hoặc người dùng bất kỳ tìm cách tạo giữ xe trực tiếp từ các đối tượng này, **Then** hệ thống từ chối hoàn toàn và không tạo bất kỳ bản ghi giữ chỗ nào.
2. **Given** một đơn thuê đã chuyển sang trạng thái `RESERVED` trở đi (hoặc đơn đã bị hủy `CANCELLED` theo `SAL-09`, hoặc đơn thuộc loại dịch vụ vận tải/kho), **When** có yêu cầu thực hiện lại thao tác giữ xe `RNT-01` trên hồ sơ đó, **Then** hệ thống từ chối giữ đè xe mới (mọi thay đổi xe/lịch khi đang `RESERVED` phải đi qua quy trình đổi/bỏ giữ `RNT-02`).
3. **Given** người dùng đã đăng nhập với vai trò `SAL` hoặc `MGR`, **When** truy cập danh sách đơn thuê hoặc chi tiết hồ sơ thuê xe, **Then** người dùng chỉ xem được danh sách, trạng thái giữ xe và xe đã gắn ở chế độ chỉ đọc; mọi nỗ lực thực hiện thao tác giữ xe bằng tài khoản không có vai trò `DSP` (bao gồm `SAL`, `MGR`, `WHS`, `FIN`, `ADM` hoặc chưa đăng nhập) đều bị từ chối truy cập theo `NFR-01`.

---

### Edge Cases

- **Khung thời gian không hợp lệ**: Thời gian kết thúc nhỏ hơn hoặc bằng thời gian bắt đầu (`kết thúc <= bắt đầu`), hoặc thời gian bắt đầu tạo mới nằm trong quá khứ -> hệ thống từ chối và chỉ rõ trường thời gian cần chỉnh sửa (`BR-07`, Mục 5).
- **Hai khoảng thời gian chạm biên (`end_A == start_B`)**: Theo quy ước nửa mở `[bắt đầu, kết thúc)` của `BR-07`, hai lịch chỉ tiếp giáp biên không bị coi là chồng lịch và đều hợp lệ nếu xe đã được giải phóng/không còn giữ chỗ quá hạn `BR-09`.
- **Tải trọng mong muốn bằng 0 hoặc âm**: Bị từ chối kiểm tra đầu vào; nếu người dùng không nhập tải trọng tối thiểu cụ thể thì chỉ lọc theo điều kiện tải trọng hợp lệ của xe và loại xe phù hợp.
- **Đơn thuê có khung giờ cam kết ban đầu khác khung giờ giữ thực tế cần điều chỉnh nhẹ**: Khi lọc giữ xe lần đầu ở trạng thái `UNASSIGNED`, điều phối viên có thể tinh chỉnh tiêu chí lọc loại xe, tải trọng và khoảng thời gian dự kiến để tìm xe phù hợp, nhưng tuyệt đối không tự ý thay đổi giá chốt, phạm vi dịch vụ hay điều khoản thương mại trên đơn đã xác nhận (`POL-RNT-001`, `SAL-06`).
- **Tài khoản kiêm nhiều vai trò**: Nếu một tài khoản được gán nhiều vai trò trong đó có `DSP`, tài khoản đó có quyền thực hiện thao tác `RNT-01` theo nguyên tắc quyền hiệu lực là tổng các vai trò được cấp; `MGR` không mặc nhiên thay thế `DSP` nếu chưa được gán vai trò `DSP`.
- **Trạng thái cổng tra cứu công khai (`PUB-04`)**: Sau khi giữ xe (`UNASSIGNED` → `RESERVED`), thông tin công khai chỉ phản ánh trạng thái chung mà không làm lộ biển số xe nội bộ, ghi chú điều phối hay dữ liệu khách hàng khác (`BR-18`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cung cấp cho vai trò `DSP` danh sách các đơn dịch vụ thuê xe không kèm tài xế (`RENTAL`) đã xác nhận (`CONFIRMED`), hiển thị rõ mã đơn, mã hồ sơ thuê, loại xe mong muốn, lịch thuê dự kiến, trạng thái chung của đơn và trạng thái chi tiết của hồ sơ thuê (`UNASSIGNED`, `RESERVED`, `HANDED_OVER`, `RETURNED`, `COMPLETED`, `CANCELLED`).
- **FR-002**: Từ đơn thuê xe `CONFIRMED` đang ở trạng thái chi tiết `UNASSIGNED`, hệ thống PHẢI cho phép `DSP` tra cứu và lọc xe khả dụng theo: loại xe, tải trọng mong muốn và khoảng thời gian `[bắt đầu, kết thúc)` với điều kiện `kết thúc > bắt đầu` và thời điểm bắt đầu ở hiện tại hoặc tương lai (`BR-07`, Mục 5).
- **FR-003**: Kết quả tra cứu khả dụng PHẢI kiểm tra và chỉ cho phép chọn các xe thỏa mãn đồng thời: trạng thái xe đang hoạt động (`ACTIVE`), không bị chặn bảo dưỡng hay ngừng sử dụng, tải trọng khai báo đạt mức mong muốn (`BR-08`), và không trùng lịch trên **nguồn giữ chỗ dùng chung của cả vận tải (`FREIGHT`) lẫn thuê xe (`RENTAL`)** (`BR-07`).
- **FR-004**: Khi đánh giá trùng lịch theo `BR-07` và `BR-09`, hệ thống PHẢI loại trừ mọi xe đang có giữ chỗ có hiệu lực chồng lấn khoảng thời gian (`bắt đầu A < kết thúc B` và `bắt đầu B < kết thúc A`), cũng như bất kỳ xe nào đang gắn với một công việc vận tải hoặc thuê xe chưa thực sự trả/giải phóng dù đã qua thời gian kết thúc dự kiến.
- **FR-005**: Khi `DSP` xác nhận giữ một xe hợp lệ cho hồ sơ thuê `UNASSIGNED`, hệ thống PHẢI thực hiện trong một giao dịch nhất quán (`NFR-05`):
  - Tạo duy nhất một bản ghi giữ chỗ loại thuê xe gắn với mã hồ sơ thuê (chỉ giữ xe, không gắn tài xế).
  - Gắn xe đó làm xe duy nhất cho đơn thuê và chuyển trạng thái chi tiết của hồ sơ thuê từ `UNASSIGNED` sang `RESERVED`.
  - Giữ nguyên trạng thái chung của đơn là `CONFIRMED` và giữ nguyên toàn bộ giá chốt, dòng phí và điều khoản thương mại của đơn (`POL-RNT-001`, `SAL-06`).
  - Ghi nhận nhật ký kiểm toán đầy đủ gồm người thực hiện, thời gian, đối tượng, hành động và trạng thái trước/sau (`BR-17`).
- **FR-006**: Hệ thống PHẢI bảo đảm tính nhất quán khi gửi lặp hoặc thao tác đồng thời (`BR-08`, `NFR-05`):
  - Gửi lặp lại cùng yêu cầu giữ xe trên hồ sơ đã giữ cùng xe và khung giờ không tạo thêm giữ chỗ thứ hai.
  - Khi hai thao tác đồng thời cùng giữ một xe vào các khoảng thời gian chồng lấn (giữa hai đơn thuê hoặc giữa đơn thuê và chuyến vận tải), tối đa một yêu cầu thành công; yêu cầu còn lại PHẢI bị từ chối toàn bộ, không tạo giữ chỗ một phần và hiển thị thông báo rõ nguyên nhân để chọn xe khác.
- **FR-007**: Hệ thống PHẢI từ chối mọi yêu cầu giữ xe nếu hồ sơ nguồn không phải đơn dịch vụ thuê xe đã xác nhận (`CONFIRMED`), xuất phát từ yêu cầu website chưa chốt đơn, xuất phát từ báo giá chưa chấp thuận, thuộc đơn đã hủy (`CANCELLED`), hoặc hồ sơ thuê không còn ở trạng thái `UNASSIGNED` (không cho giữ đè xe khác lên hồ sơ đã `RESERVED` mà không qua quy trình `RNT-02`).
- **FR-008**: Hệ thống PHẢI áp dụng kiểm soát quyền truy cập ở tầng xử lý nghiệp vụ (`NFR-01`): chỉ người dùng có vai trò `DSP` được tra cứu khả dụng để giữ xe và thực hiện giữ xe; `SAL` và `MGR` chỉ được xem danh sách và chi tiết ở chế độ chỉ đọc; mọi vai trò khác hoặc người dùng chưa đăng nhập đều bị từ chối truy cập.
- **FR-009**: Hệ thống PHẢI hỗ trợ phân trang, lọc và tìm kiếm theo mã đơn/mã hồ sơ thuê trên danh sách đơn thuê, đồng thời giữ trải nghiệm sử dụng tốt ở độ phân giải màn hình làm việc tiêu chuẩn (`1366x768`) theo `NFR-06`.

### Key Entities *(include if feature involves data)*

- **Đơn dịch vụ thuê xe & Hồ sơ thuê**: Đại diện cho một đơn thuê xe không kèm tài xế đã chốt (`CONFIRMED`), lưu thông tin nhu cầu xe ban đầu (loại xe mong muốn, kỳ thuê dự kiến, người nhận dự kiến, mục đích thuê), trạng thái chung của đơn, trạng thái chi tiết của hồ sơ thuê (`UNASSIGNED` → `RESERVED` → ...), và liên kết tới một xe duy nhất khi được giữ.
- **Phương tiện**: Xe vận tải thuộc đội xe quản lý theo biển số duy nhất, loại xe, tải trọng khai báo (kg) và trạng thái sẵn sàng (`ACTIVE`, `MAINTENANCE`, `INACTIVE`).
- **Giữ chỗ tài nguyên dùng chung**: Bản ghi giữ chỗ trên nguồn lịch dùng chung giữa phân hệ vận tải (`FREIGHT`) và phân hệ thuê xe (`RENTAL`), gắn định danh xe, mã hồ sơ tham chiếu, loại nguồn (`RENTAL`), khung thời gian `[bắt đầu, kết thúc)` và trạng thái hiệu lực.
- **Nhật ký kiểm toán hồ sơ thuê (Rental Audit Log)**: Bản ghi bất biến ghi nhận lịch sử chuyển trạng thái và phân công/giữ xe (người thực hiện, thời điểm, hành động, xe được giữ, khung thời gian và trạng thái trước/sau).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% thao tác giữ xe hợp lệ từ đơn thuê `CONFIRMED` ở trạng thái `UNASSIGNED` hoàn tất chuyển sang `RESERVED`, tạo đúng 1 bản ghi giữ chỗ dùng chung loại thuê xe và gắn đúng 1 xe (không gắn tài xế).
- **SC-002**: 100% trường hợp xe không ở trạng thái sẵn sàng hoạt động, thiếu tải trọng, đang quá hạn chưa giải phóng (`BR-09`), hoặc trùng lịch với bất kỳ đơn thuê hay chuyến vận tải nào khác (`BR-07`) bị chặn chính xác trước khi ghi nhận giữ chỗ.
- **SC-003**: Trong kịch bản hai thao tác giữ cùng một xe đồng thời vào khung giờ chồng lấn hoặc gửi lặp thao tác nhiều lần liên tiếp, tỷ lệ phát sinh giữ chỗ trùng lặp hoặc giữ chỗ một phần là `0%`.
- **SC-004**: 100% nỗ lực giữ xe từ yêu cầu công khai chưa thành đơn, báo giá chưa chấp thuận, đơn đã hủy hoặc từ các vai trò không có quyền `DSP` bị từ chối ở tầng xử lý nghiệp vụ và không làm biến đổi trạng thái hồ sơ.
- **SC-005**: Điều phối viên hoàn thành tra cứu xe khả dụng và xác nhận giữ xe cho một đơn thuê `CONFIRMED` trong dưới 1 phút với toàn bộ danh sách đơn thuê có phân trang và tìm kiếm theo mã hoạt động đầy đủ trên màn hình tiêu chuẩn (`1366x768`).

## Assumptions

- Hồ sơ thuê xe ban đầu (`UNASSIGNED`) đã được khởi tạo tự động khi nhân viên kinh doanh xác nhận báo giá hợp lệ thành đơn dịch vụ `RENTAL` ở trạng thái `CONFIRMED` trong module `SAL-06`.
- Đặt cọc, đánh giá tín dụng khách hàng và điều khoản hợp đồng dài hạn thuộc quy trình thương mại/tài chính riêng ngoài hệ thống và không phải điều kiện chặn bổ sung trong thao tác giữ xe `RNT-01`.
- Việc đổi xe, đổi khung giờ hoặc bỏ giữ xe sau khi hồ sơ đã chuyển sang `RESERVED` thuộc phạm vi module kế tiếp (`RNT-02`); `RNT-01` chỉ phụ trách bước tra cứu và giữ xe ban đầu từ `UNASSIGNED` sang `RESERVED`.
- Hệ thống tái sử dụng cơ chế xác thực phiên làm việc hiện có của ứng dụng nội bộ và đồng bộ cùng nguồn dữ liệu phương tiện (`TRN-01`) và bảng lịch giữ chỗ dùng chung (`TRN-02` / `ResourceBooking`).
