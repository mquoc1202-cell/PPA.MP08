# Feature Specification: Xác Nhận Báo Giá và Tạo Đơn Dịch Vụ (SAL-06)

**Feature Branch**: `018-service-order-creation`  
**Created**: 2026-11-28  
**Status**: Draft  
**Input**: User description: "/speckit-specify cho module SAL-06" (tham chiếu `docs/02_Sales_and_Service_Orders.pdf` — Mục `SAL-06`, `POL-SAL-001`, `SOP-SAL-001`, `TPL-SAL-001` và `docs/00_Overall_SRS.pdf` — `BR-01`, `BR-02`, `BR-04`, `BR-05`, `BR-10`, `BR-13`, `BR-16`, `BR-17`, `BR-18`, Mục 4.1, Mục 4.2, Mục 4.3, Mục 5, `NFR-01`, `NFR-05`, `NFR-06`, `NFR-07`, `NFR-12`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Xác nhận báo giá và tạo đơn dịch vụ CONFIRMED nhất quán cho cả 3 loại dịch vụ (Priority: P1)

Là nhân viên kinh doanh (SAL), khi khách hàng đã chấp thuận một báo giá hợp lệ còn hiệu lực (hoặc trên báo giá vừa ghi nhận `ACCEPTED` có đủ bằng chứng chấp thuận), tôi muốn xác nhận tạo đúng một đơn dịch vụ (`CONFIRMED`) kèm ngày đến hạn thanh toán, đóng băng bản chụp thông tin khách hàng/giá/phạm vi và đồng thời khởi tạo bản ghi vận hành ban đầu đúng theo loại dịch vụ để chuyển giao cho bộ phận thực hiện.

**Why this priority**: Đây là điểm chuyển giao cốt lõi từ quy trình Kinh doanh sang Vận hành và Tài chính (`SOP-SAL-001`). Nếu thiếu tính nhất quán nguyên tử giữa việc chốt báo giá `ACCEPTED`, tạo đơn `CONFIRMED` và khởi tạo bản ghi vận hành, hệ thống có nguy cơ phát sinh đơn không có giá chốt hoặc chấp thuận mà không có việc cho đội vận hành thực hiện.

**Independent Test**: Có thể kiểm thử độc lập cho từng loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`): từ một báo giá `SENT` còn hiệu lực có đính kèm bằng chứng chấp thuận (hoặc báo giá đã `ACCEPTED` từ bước trước chưa sinh đơn), nhập ngày đến hạn thanh toán hợp lệ và bấm xác nhận -> báo giá ở trạng thái `ACCEPTED`, yêu cầu chuyển `CONFIRMED` kèm mã đơn duy nhất, tạo đúng 1 đơn `CONFIRMED` lưu bản chụp khách hàng/giá/phạm vi, và tạo đúng bản ghi vận hành khởi tạo tương ứng (`chuyến UNASSIGNED`, `hồ sơ thuê UNASSIGNED`, hoặc `lô kho WAITING_RECEIPT`) mà chưa tự gán xe hay xác nhận nhập kho.

**Acceptance Scenarios**:

1. **Given** một báo giá `SENT` chưa bị thay thế, chưa quá `23:59:59` ngày hết hiệu lực (`Asia/Ho_Chi_Minh`) kèm bằng chứng/nội dung chấp thuận hợp lệ (hoặc báo giá đã lưu `ACCEPTED` hợp lệ chưa sinh đơn) thuộc yêu cầu dịch vụ có hồ sơ khách hàng `ACTIVE`, đầy đủ thông tin dịch vụ và chưa có đơn nào, **When** nhân viên `SAL` nhập ngày đến hạn thanh toán và thực hiện xác nhận tạo đơn, **Then** hệ thống lưu trạng thái báo giá `ACCEPTED`, tạo đúng một đơn dịch vụ `CONFIRMED` với mã đơn tự sinh duy nhất (`BR-01`), cập nhật yêu cầu sang `CONFIRMED` gắn liên kết tới đơn vừa tạo và ghi nhận kiểm toán `BR-17`.
2. **Given** loại dịch vụ của báo giá/yêu cầu là Vận tải (`FREIGHT`), Cho thuê xe (`RENTAL`), hoặc Kho lưu (`WAREHOUSE`), **When** đơn hàng `CONFIRMED` được tạo thành công, **Then** hệ thống đồng thời khởi tạo đúng bản ghi vận hành ban đầu tương ứng (`FREIGHT` → chuyến vận tải `UNASSIGNED` chưa gán xe/tài xế; `RENTAL` → hồ sơ thuê xe `UNASSIGNED` chưa giữ/bàn giao xe; `WAREHOUSE` → lô hàng kho `WAITING_RECEIPT` kèm các dòng hàng theo đơn vị đếm cố định `BR-10` nhưng chưa xác nhận nhập hàng).
3. **Given** đơn dịch vụ đã được tạo thành công với bản chụp thông tin khách hàng `ACTIVE`, mã báo giá/phiên bản, tổng tiền chốt VND và phạm vi công việc tại thời điểm xác nhận, **When** nhân viên cập nhật lại tên, số điện thoại hoặc ngừng hoạt động hồ sơ khách hàng về sau, **Then** thông tin khách hàng và giá trị chốt trên đơn đã tạo vẫn giữ nguyên không bị biến đổi âm thầm (`BR-16`, `SAL-01`).

---

### User Story 2 - Chống trùng đơn khi gửi lại hoặc đồng thời xác nhận (BR-05) và kiểm soát điều kiện bắt buộc (Priority: P1)

Là nhân viên kinh doanh hoặc quản lý kiểm soát chất lượng, tôi muốn hệ thống bảo đảm mỗi yêu cầu chỉ sinh tối đa một đơn dịch vụ dù nhân viên nhấn xác nhận lặp lại hay hai người thao tác đồng thời, đồng thời ngăn tạo đơn nếu thiếu thông tin bắt buộc hoặc có lỗi khiến thao tác không thể hoàn tất trọn vẹn.

**Why this priority**: Ngăn ngừa triệt để lỗi tạo đơn đôi gây trùng lặp chuyến xe, trùng doanh thu/công nợ và xử lý triệt để rủi ro giao dịch thành công nửa vời (`BR-05`, `NFR-05`).

**Independent Test**: Có thể kiểm thử độc lập bằng cách: (a) thử xác nhận khi thiếu thông tin giao nhận/thuê/kho, thiếu ngày đến hạn thanh toán, thiếu bằng chứng chấp thuận hoặc khách hàng đã chuyển sang `INACTIVE` để xác nhận toàn bộ thao tác bị từ chối sạch (không để báo giá `ACCEPTED` dở dang); (b) gửi lại cùng thao tác xác nhận hoặc chạy hai yêu cầu đồng thời trên cùng một yêu cầu/báo giá để xác nhận chỉ tồn tại đúng 1 đơn trong hệ thống.

**Acceptance Scenarios**:

1. **Given** một yêu cầu/báo giá đã được xác nhận và tạo thành công một đơn dịch vụ `CONFIRMED`, **When** nhân viên nhấn gửi lại cùng thao tác xác nhận cho yêu cầu/báo giá đó, **Then** hệ thống không tạo thêm đơn thứ hai mà trả về đúng đơn đã tồn tại (`BR-05`).
2. **Given** hai nhân viên `SAL` đồng thời gửi thao tác xác nhận tạo đơn trên cùng một báo giá/yêu cầu cùng lúc, **When** hệ thống xử lý hai yêu cầu cạnh tranh, **Then** chỉ có duy nhất một đơn dịch vụ được khởi tạo thành công; yêu cầu còn lại không sinh đơn thứ hai và nhận xử lý nhất quán không sai lệch dữ liệu (`NFR-05`, `BR-05`).
3. **Given** thiếu bất kỳ thông tin bắt buộc nào của đơn (khách hàng không ở trạng thái `ACTIVE`, thiếu nội dung dịch vụ, thiếu thời gian cam kết, thiếu địa chỉ/người giao nhận hoặc thông tin thuê/kho tương ứng, thiếu ngày đến hạn thanh toán, thiếu bằng chứng chấp thuận hợp lệ, tổng tiền không dương), hoặc xảy ra sự cố không thể khởi tạo bản ghi vận hành, **When** gửi xác nhận tạo đơn, **Then** hệ thống từ chối toàn bộ thao tác, hoàn nguyên mọi thay đổi dở dang và không đánh dấu báo giá `ACCEPTED` hay yêu cầu `CONFIRMED` một phần.

---

### User Story 3 - Danh sách đơn dịch vụ, phân quyền (NFR-01) và tra cứu tiến độ công khai PUB-04 (BR-18) (Priority: P1)

Là nhân viên kinh doanh, quản lý hoặc bộ phận liên quan theo phân quyền, tôi muốn xem danh sách và chi tiết các đơn dịch vụ đã xác nhận với đầy đủ bản chụp giá/phạm vi/lịch cam kết và trạng thái vận hành ban đầu, bảo đảm chỉ vai trò được phép mới thực hiện tạo đơn và khách hàng có thể tra cứu tiến độ đơn qua `PUB-04` mà không lộ giá chốt hay công nợ.

**Why this priority**: Hoàn tất mắt xích bàn giao sang vận hành/theo dõi đơn và đáp ứng kiểm soát truy cập `NFR-01`, `NFR-06` và bảo mật `BR-18`.

**Independent Test**: Có thể kiểm thử độc lập bằng cách đăng nhập tuần tự `SAL`, `MGR`, `DSP`, `ADM`: `SAL` xác nhận tạo đơn và xem chi tiết đơn; `MGR` xem danh sách & chi tiết ở chế độ chỉ đọc (bị từ chối khi cố xác nhận tạo đơn); `DSP`/`ADM` bị chặn thao tác xác nhận tạo đơn; tra cứu mã đơn hoặc mã yêu cầu tại cổng công khai `PUB-04` hiển thị trạng thái đã xác nhận/mốc vận hành mà tuyệt đối không lộ số tiền chốt, ngày đến hạn thanh toán hay ghi chú nội bộ.

**Acceptance Scenarios**:

1. **Given** người dùng có vai trò `SAL` hoặc `MGR`, **When** truy cập danh sách đơn dịch vụ hoặc chi tiết một đơn cụ thể, **Then** hệ thống hiển thị đầy đủ mã đơn, mã yêu cầu/báo giá nguồn, khách hàng theo bản chụp, loại dịch vụ, trạng thái chung (`CONFIRMED`), trạng thái chi tiết vận hành (`UNASSIGNED` / `WAITING_RECEIPT`), ngày đến hạn thanh toán, tổng tiền chốt VND (theo quy tắc `BR-13`) và danh sách có lọc/tìm/phân trang (`NFR-06`).
2. **Given** người dùng có vai trò `MGR` (không đồng thời mang vai trò `SAL`), `DSP`, `WHS`, `FIN`, `ADM` hoặc người dùng chưa đăng nhập, **When** gửi thao tác xác nhận báo giá tạo đơn dịch vụ, **Then** hệ thống từ chối truy cập ngay tại tầng xử lý nghiệp vụ (`NFR-01`).
3. **Given** một đơn dịch vụ vừa được tạo từ báo giá `ACCEPTED`, **When** khách hàng tra cứu trên cổng công khai `PUB-04` bằng mã yêu cầu hoặc mã đơn vừa cấp kèm token hợp lệ, **Then** hệ thống hiển thị trạng thái công khai của đơn (`CONFIRMED`) và mốc dịch vụ tương ứng nhưng tuyệt đối không hiển thị giá chốt, dòng phí, ngày đến hạn thanh toán, công nợ hay bằng chứng nội bộ (`BR-18`).

---

### Edge Cases

- Báo giá `SENT` đã quá `23:59:59` ngày hết hiệu lực (`EXPIRED`), bản `DRAFT`, bản `SUPERSEDED`, hoặc bản `REJECTED` bị gọi trực tiếp thao tác xác nhận tạo đơn: hệ thống từ chối theo quy tắc `BR-04` và giữ nguyên trạng thái cũ.
- Yêu cầu dịch vụ nguồn đã chuyển sang `CLOSED_LOST` hoặc đã có đơn trước đó: bị chặn hoàn toàn việc tạo đơn mới (`BR-05`).
- Ngày đến hạn thanh toán do `SAL` nhập bị bỏ trống, sai định dạng hoặc nhỏ hơn ngày xác nhận đơn hiện tại (`Asia/Ho_Chi_Minh`): hệ thống từ chối kèm thông báo lỗi rõ trường cần sửa và giữ nguyên các dữ liệu hợp lệ người dùng đã nhập trong biểu mẫu.
- Đơn kho (`WAREHOUSE`) có dòng hàng nhưng một dòng bị thiếu đơn vị đếm hoặc số lượng không phải số nguyên dương: hệ thống kiểm tra lại theo `BR-10` trước khi tạo lô kho `WAITING_RECEIPT` và chặn nếu vi phạm.
- Báo giá đã ở trạng thái `ACCEPTED` từ quy trình `SAL-05` nhưng yêu cầu chưa có đơn: `SAL` có thể mở trực tiếp từ báo giá `ACCEPTED` (hoặc yêu cầu) để bổ sung thông tin người giao/nhận và ngày đến hạn thanh toán rồi hoàn tất tạo đơn `CONFIRMED` mà không cần phải tạo lại báo giá khác.
- Sau khi xác nhận tạo đơn, nhân viên cố hạ trạng thái yêu cầu `CONFIRMED` về `QUOTING`/`CLARIFYING` hoặc mở sửa lại báo giá chốt: bị chặn theo SRS Mục 4.1 và `SAL-05`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép nhân viên `SAL` xác nhận tạo đơn dịch vụ (`CONFIRMED`) từ một báo giá hợp lệ thuộc hai trường hợp: (a) báo giá `SENT` còn hiệu lực (`<= 23:59:59` ngày hết hiệu lực theo `Asia/Ho_Chi_Minh`, chưa bị `SUPERSEDED`) kèm nội dung hoặc tệp bằng chứng chấp thuận hợp lệ theo `NFR-07`, hoặc (b) báo giá đã được ghi nhận `ACCEPTED` ở `SAL-05` nhưng yêu cầu chưa sinh đơn.
- **FR-002**: Trước khi tạo đơn, tầng xử lý nghiệp vụ PHẢI kiểm tra đầy đủ mọi điều kiện bắt buộc: hồ sơ khách hàng gắn trên yêu cầu đang `ACTIVE`; báo giá có tổng tiền hợp lệ (`> 0 VND`); ngày đến hạn thanh toán do `SAL` nhập hợp lệ (từ ngày hiện tại `Asia/Ho_Chi_Minh` trở đi); thời gian cam kết thực hiện và đầy đủ thông tin đặc thù theo từng loại dịch vụ (`FREIGHT`: điểm lấy, điểm giao, tên/khối lượng hàng dương, thông tin người giao và người nhận; `RENTAL`: loại xe, mục đích thuê, thời gian bắt đầu < kết thúc; `WAREHOUSE`: mô tả hàng, thời gian nhập < xuất dự kiến, tối thiểu 1 dòng hàng hợp lệ theo `BR-10`).
- **FR-003**: Toàn bộ thao tác xác nhận tạo đơn PHẢI chạy trong một giao dịch nhất quán hoàn toàn (`NFR-05`): nếu báo giá đang là `SENT` thì lưu phản hồi chấp thuận `ACCEPTED` và kiểm toán báo giá; sinh đúng một đơn dịch vụ mới ở trạng thái chung `CONFIRMED` với mã đơn duy nhất (`BR-01`), gắn chặt khóa loại dịch vụ (`BR-02`), lưu bản chụp khách hàng tại thời điểm chốt (`SAL-01`), bản chụp giá trị/dòng phí/phạm vi/điều kiện từ báo giá và ngày đến hạn thanh toán; đồng thời chuyển trạng thái yêu cầu sang `CONFIRMED` kèm mã đơn liên kết. Nếu bất kỳ bước nào thất bại, toàn bộ thay đổi phải được hoàn nguyên hoàn toàn, không để báo giá thành công một phần.
- **FR-004**: Cùng trong giao dịch tạo đơn đó, hệ thống PHẢI tự động khởi tạo đúng bản ghi vận hành ban đầu ở trạng thái chờ xử lý (chưa phân xe/tài xế hoặc xác nhận nhập kho): với `FREIGHT` tạo chuyến vận tải ở trạng thái `UNASSIGNED`; với `RENTAL` tạo bản ghi thuê xe ở trạng thái `UNASSIGNED`; với `WAREHOUSE` tạo lô lưu kho ở trạng thái `WAITING_RECEIPT` kèm các dòng hàng dự kiến theo `BR-10`.
- **FR-005**: Hệ thống PHẢI đảm bảo mỗi yêu cầu chỉ sinh tối đa một đơn dịch vụ (`BR-05`): gửi lại cùng thao tác hoặc hai thao tác xác nhận đồng thời chỉ được phép sinh tối đa một đơn; thao tác trùng trên yêu cầu đã có đơn trả về thông tin đơn đã tồn tại hoặc thông báo an toàn mà không bao giờ tạo đơn thứ hai.
- **FR-006**: Sau khi đơn `CONFIRMED` được tạo, hệ thống PHẢI khóa bất biến bản chụp khách hàng, báo giá chốt và trạng thái `CONFIRMED` của yêu cầu (cấm hạ về trạng thái trước đó hoặc sửa giá chốt trên đơn; thay đổi thông tin ở hồ sơ khách hàng về sau không được tự động sửa bản chụp trên đơn đã chốt).
- **FR-007**: Hệ thống PHẢI cung cấp danh sách đơn dịch vụ có tìm kiếm/lọc (theo mã đơn, mã yêu cầu, mã báo giá, loại dịch vụ, trạng thái chung/chi tiết, khách hàng) và phân trang (`NFR-06`), cùng màn hình chi tiết đơn hiển thị trạng thái chung tách biệt hoàn toàn với trạng thái chi tiết vận hành (SRS Mục 4.2), bản chụp giá/dòng phí, phạm vi, thông tin giao dịch và liên kết tới bản ghi vận hành ban đầu.
- **FR-008**: Hệ thống PHẢI kiểm tra quyền tại tầng xử lý nghiệp vụ (`NFR-01`): chỉ `SAL` có quyền xác nhận báo giá và tạo đơn dịch vụ; `MGR` được xem danh sách và chi tiết đơn ở chế độ chỉ đọc; mọi vai trò khác không có quyền xác nhận tạo đơn hoặc xem dữ liệu thương mại nội bộ của đơn.
- **FR-009**: Hệ thống PHẢI làm sạch dữ liệu văn bản người dùng nhập (`NFR-12`), ghi nhận đầy đủ nhật ký kiểm toán `BR-17` cho thao tác xác nhận tạo đơn, và bảo đảm cổng tra cứu công khai `PUB-04` khi tra cứu bằng mã yêu cầu hoặc mã đơn vừa tạo chỉ hiển thị trạng thái/mốc vận hành công khai mà tuyệt đối không lộ giá chốt, dòng phí, ngày đến hạn thanh toán hay bằng chứng chấp thuận (`BR-18`).

### Key Entities *(include if feature involves data)*

- **ServiceOrder (Đơn dịch vụ)**: Thực thể đơn hàng trung tâm gắn 1-1 với `ServiceRequest` (`BR-05`), tham chiếu `Quote` đã `ACCEPTED` và `Customer` `ACTIVE`, lưu mã đơn duy nhất (`BR-01`), loại dịch vụ (`FREIGHT`/`RENTAL`/`WAREHOUSE`), trạng thái chung (`CONFIRMED`), trạng thái chi tiết vận hành ban đầu tham chiếu tới bản ghi thực hiện, bản chụp giá trị chốt/dòng phí/phạm vi/điều kiện/lịch cam kết, thông tin giao nhận/thuê/kho tương ứng, ngày đến hạn thanh toán và thông tin người/thời điểm xác nhận.
- **Bản Chụp Khách Hàng Trên Đơn (`SAL-01`)**: Đã có từ phân hệ hồ sơ khách hàng, lưu bản chụp tên, người liên hệ, điện thoại, email, địa chỉ của hồ sơ khách hàng `ACTIVE` tại thời điểm chốt đơn để bất biến theo `BR-16`.
- **ServiceOrderLine (Bản chụp dòng phí chốt của đơn)**: Sao chép nguyên vẹn các dòng phí đã làm tròn đồng từ báo giá `ACCEPTED` để bảo toàn lịch sử giá chốt ngay cả khi báo giá hoặc danh mục sau này thay đổi.
- **Operational Records (Bản ghi vận hành khởi tạo đúng loại)**:
  - **TransportTrip (Vận tải)**: Chuyến ở trạng thái `UNASSIGNED` liên kết đơn vận tải và yêu cầu nguồn (`FREIGHT`).
  - **RentalRecord (Thuê xe)**: Bản ghi kỳ thuê khởi tạo ở trạng thái `UNASSIGNED` chưa gán/giữ xe (`RENTAL`).
  - **WarehouseLot & WarehouseLotLine (Kho bãi)**: Lô lưu kho khởi tạo ở trạng thái `WAITING_RECEIPT` kèm các dòng hàng theo đơn vị đếm cố định `BR-10` chưa có phiếu nhập xác nhận (`WAREHOUSE`).
- **ServiceOrderAuditLog (`BR-17`)**: Nhật ký kiểm toán ghi nhận thời điểm xác nhận, người thực hiện, trạng thái, mã báo giá chốt và tổng giá trị đơn.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% thao tác xác nhận từ báo giá hợp lệ (`SENT` còn hạn kèm bằng chứng hoặc `ACCEPTED` chưa sinh đơn) cho cả 3 loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`) đồng thời tạo đúng 1 đơn `CONFIRMED`, chuyển yêu cầu sang `CONFIRMED`, khóa bản chụp khách hàng/giá và khởi tạo đúng loại bản ghi vận hành ở trạng thái ban đầu (`UNASSIGNED` hoặc `WAITING_RECEIPT`).
- **SC-002**: 100% kịch bản gửi lặp lại hoặc 2 thao tác xác nhận đồng thời trên cùng một yêu cầu chỉ tạo tối đa 1 đơn dịch vụ (`BR-05`), và 100% lỗi thiếu dữ liệu/khách `INACTIVE`/hết hạn hoàn nguyên sạch không tạo dữ liệu chấp thuận hay đơn một phần (`NFR-05`).
- **SC-003**: Nhân viên `SAL` hoàn tất kiểm tra thông tin xác nhận, nhập ngày đến hạn thanh toán và tạo đơn từ báo giá trong dưới 1 phút trên giao diện đạt chuẩn hiển thị `NFR-06` (`1366×768` không tràn ngang).
- **SC-004**: 100% truy cập xác nhận tạo đơn trái quyền (`MGR`/`DSP`/`WHS`/`FIN`/`ADM`/chưa đăng nhập) bị chặn (`NFR-01`) và 0% thông tin giá chốt hay ngày đến hạn thanh toán rò rỉ ra cổng tra cứu công khai `PUB-04` (`BR-18`).

## Assumptions

- Thực thể chuyến vận tải (`TransportTrip` với trạng thái `UNASSIGNED`) và bản chụp thông tin khách hàng từ `SAL-01` đã có sẵn từ các module trước; `SAL-06` tích hợp liên kết đơn dịch vụ tới chuyến vận tải cho luồng `FREIGHT` và bổ sung các thực thể khởi tạo tương ứng cho `RENTAL` (`RentalRecord` trạng thái `UNASSIGNED`) và `WAREHOUSE` (`WarehouseLot` + dòng hàng trạng thái `WAITING_RECEIPT`) đúng theo Mục 4.2 & Mục 5 của `SRS tổng thể`.
- Toàn bộ giao dịch thương mại của `SAL-06` dùng đơn vị tiền tệ VND (không tự tính thuế GTGT theo `BR-03`); ngày đến hạn thanh toán được kiểm tra theo ngày hiện tại tại múi giờ `Asia/Ho_Chi_Minh`.
- Việc phân xe/tài xế cho chuyến `UNASSIGNED` hoặc giữ xe cho `RENTAL`, nhập kho cho `WAITING_RECEIPT`, theo dõi cập nhật đơn (`SAL-07`), ghi nhận phụ phí (`SAL-08`), hủy đơn (`SAL-09`) và thu tiền (`FIN`) thuộc các module vận hành/tài chính tương ứng sau khi đơn `CONFIRMED` được tạo từ `SAL-06`.
