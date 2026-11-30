# Feature Specification: Hủy Đơn Trước Thực Hiện Có Kiểm Soát (SAL-09)

**Feature Branch**: `021-pre-execution-order-cancellation`  
**Created**: 2026-11-28  
**Status**: Draft  
**Input**: User description: "/speckit-specify tạo module SAL-09" (tham chiếu `docs/02_Sales_and_Service_Orders.pdf` — Mục `SAL-09`, `POL-SAL-002`, `SOP-SAL-001`, `TPL-SAL-002` và `docs/00_Overall_SRS.pdf` — `BR-05`, `BR-13`, `BR-15`, `BR-16`, `BR-17`, `BR-18`, Mục 4.1, Mục 4.2, Mục 4.3, Mục 5, `NFR-01`, `NFR-05`, `NFR-06`, `NFR-12`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Đề nghị hủy từ kinh doanh và Quản lý chốt hủy đơn đủ điều kiện BR-15 kèm giải phóng nguồn lực (Priority: P1)

Là nhân viên kinh doanh (`SAL`) hoặc quản lý (`MGR`), khi khách hàng không tiếp tục thực hiện một đơn dịch vụ trước khi bắt đầu vận hành, `SAL` có thể gửi đề nghị hủy kèm lý do (`TPL-SAL-002`) hoặc `MGR` trực tiếp mở thao tác hủy và xác nhận có lý do để đưa đồng thời đơn và bản ghi vận hành về `CANCELLED`, giải phóng toàn bộ lịch giữ phương tiện/tài xế liên quan một cách có kiểm soát.

**Why this priority**: Đơn hủy không được phép để kẹt xe và tài xế trên lịch điều phối gây lãng phí năng lực đội xe (`BR-15`), đồng thời phải qua cổng phê duyệt của Quản lý để tránh nhân viên kinh doanh tự ý hủy đơn tùy tiện.

**Independent Test**: Có thể kiểm thử độc lập cho cả 3 loại dịch vụ (`FREIGHT` khi chuyến đang `UNASSIGNED` hoặc đã phân công xe/tài xế `ASSIGNED`, `RENTAL` khi `UNASSIGNED`/`RESERVED`, và `WAREHOUSE` khi `WAITING_RECEIPT`), đơn chưa có khoản thu và không có phụ phí `PENDING`/`APPROVED`: `SAL` gửi đề nghị hủy -> `MGR` mở và xác nhận hủy kèm lý do -> đơn và bản ghi vận hành đồng thời chuyển sang `CANCELLED`, toàn bộ lịch giữ xe/tài xế (nếu có) được giải phóng ngay để gán cho chuyến khác, công nợ hiệu lực bằng `0` (`NOT_APPLICABLE`), trong khi lịch sử giá chốt, báo giá, yêu cầu và bằng chứng vẫn được giữ nguyên vẹn.

**Acceptance Scenarios**:

1. **Given** một đơn dịch vụ thuộc bất kỳ loại nào (`FREIGHT`, `RENTAL`, `WAREHOUSE`) đang ở trạng thái chung `CONFIRMED`, chưa bắt đầu thực hiện vận hành (`UNASSIGNED`/`ASSIGNED`, `UNASSIGNED`/`RESERVED`, hoặc `WAITING_RECEIPT` chưa có nhập kho), chưa có khoản thu hiệu lực và không có phụ phí `PENDING`/`APPROVED`, **When** nhân viên `SAL` gửi đề nghị hủy (`TPL-SAL-002`) kèm lý do (tùy chọn bước đề nghị trước) hoặc Quản lý `MGR` mở thao tác hủy, nhập lý do hủy bắt buộc và xác nhận, **Then** hệ thống thực hiện trong một giao dịch nhất quán (`NFR-05`): chuyển đơn sang `CANCELLED`, chuyển bản ghi vận hành tương ứng sang `CANCELLED`, giải phóng mọi lịch giữ xe/tài xế đang gắn với đơn đó (`BR-15`), cập nhật tổng phải thu hiệu lực về `0 VND` (`NOT_APPLICABLE`) và ghi nhật ký kiểm toán đầy đủ (`BR-17`).
2. **Given** đơn vận tải (`FREIGHT`) đã được điều phối viên gán xe và tài xế trước khi nhận hàng (`ASSIGNED`), **When** `MGR` hủy đơn thành công theo đúng quy trình `SAL-09`, **Then** chiếc xe và tài xế đó lập tức được giải phóng lịch giữ và có thể điều phối cho một chuyến hàng khác cùng khung giờ mà không bị báo trùng lịch cũ.
3. **Given** đơn dịch vụ đã hủy thành công, **When** nhân viên hoặc quản lý xem lại hồ sơ đơn, báo giá và yêu cầu cũ, **Then** toàn bộ giá báo giá chốt ban đầu, dòng phí, lịch sử yêu cầu, lịch sử phiên bản báo giá, lịch sử liên hệ và bằng chứng đính kèm trước đó vẫn được bảo toàn nguyên vẹn cho mục đích kiểm toán (`BR-13`, `BR-16`, `BR-17`).

---

### User Story 2 - Chặn hủy đơn vi phạm điều kiện BR-15 hoặc còn phụ phí PENDING/APPROVED và bảo toàn nguyên trạng khi sai điều kiện (Priority: P1)

Là quản lý kiểm soát vận hành và tài chính, tôi muốn hệ thống từ chối tuyệt đối mọi thao tác chốt hủy đơn nếu đơn đã bắt đầu thực hiện thực tế, đã có khoản thu hiệu lực, đang còn phụ phí `PENDING`/`APPROVED`, hoặc thiếu lý do hủy, đồng thời giữ nguyên 100% dữ liệu khi bị từ chối.

**Why this priority**: Ngăn chặn việc hủy nhầm những đơn hàng đã bốc hàng lên xe, đã giao xe thuê, đã nhập kho, đã thu tiền hoặc đã phát sinh phụ phí được duyệt (`BR-15`), tránh sai lệch tồn kho, công nợ và quy trình ngoại lệ.

**Independent Test**: Có thể kiểm thử độc lập từng trường hợp vi phạm: (a) đơn `FREIGHT` đã `PICKED_UP`/`IN_TRANSIT`/`DELIVERED`/`COMPLETED`, đơn `RENTAL` đã `HANDED_OVER`/`RETURNED`/`COMPLETED`, hoặc đơn `WAREHOUSE` đã `IN_STORAGE`/`COMPLETED`; (b) đơn có khoản đã thu dương (`> 0 VND`); (c) đơn có phụ phí ở trạng thái `PENDING` hoặc `APPROVED`; (d) đơn đã `CANCELLED` trước đó hoặc bỏ trống lý do hủy -> hệ thống từ chối kèm thông báo nguyên nhân rõ ràng và giữ nguyên toàn bộ trạng thái đơn, trạng thái vận hành và lịch giữ xe/tài xế.

**Acceptance Scenarios**:

1. **Given** một đơn dịch vụ mà vận hành thực tế đã bắt đầu (`PICKED_UP` trở đi ở Vận tải, `HANDED_OVER` trở đi ở Thuê xe, hoặc `IN_STORAGE` trở đi ở Kho bãi) hoặc đơn đã hoàn tất/đã hủy, **When** `MGR` (hoặc `SAL`) thực hiện thao tác hủy theo quy trình chuẩn `SAL-09`, **Then** hệ thống từ chối kèm lý do đơn đã thực hiện hoặc kết thúc không thể hủy theo quy trình chuẩn (`BR-15`) và giữ nguyên toàn bộ dữ liệu hiện tại.
2. **Given** một đơn chưa bắt đầu vận hành nhưng đã phát sinh khoản thu hiệu lực (`> 0 VND`) hoặc đang có phụ phí ở trạng thái `PENDING` hay `APPROVED`, **When** `MGR` mở hoặc xác nhận hủy đơn, **Then** hệ thống chặn thao tác hủy, giải thích cụ thể điều kiện đang vướng (đã có khoản thu hoặc còn phụ phí chờ duyệt/đã duyệt) và không thay đổi trạng thái đơn hay lịch giữ xe (`SAL-09`).
3. **Given** `MGR` bấm xác nhận hủy nhưng bỏ trống lý do hủy hoặc hai quản lý cùng bấm hủy một đơn tại một thời điểm, **When** hệ thống tiếp nhận yêu cầu, **Then** thao tác thiếu lý do bị từ chối kèm thông báo sửa tại trường lý do; với thao tác đồng thời hoặc hủy lại đơn đã `CANCELLED`, hệ thống chặn xung đột để không thực hiện hủy lặp.

---

### User Story 3 - Khóa yêu cầu gốc CONFIRMED chống sinh đơn mới, phân quyền MGR/SAL và tra cứu PUB-04 hiển thị đơn đã hủy (Priority: P1)

Là bộ phận kiểm soát quy trình và bảo mật, tôi muốn bảo đảm sau khi hủy đơn, yêu cầu dịch vụ nguồn vẫn giữ nguyên trạng thái `CONFIRMED` và không bao giờ dùng lại được để tạo đơn mới; chỉ `MGR` được chốt hủy (còn `SAL` chỉ được gửi đề nghị hủy), các vai trò khác bị chặn (`NFR-01`), và cổng tra cứu công khai `PUB-04` phản ánh đơn đã hủy mà không lộ lý do hủy nội bộ hay giá cả (`BR-18`).

**Why this priority**: Ngăn ngừa lỗ hổng sử dụng lại yêu cầu hoặc báo giá cũ đã bị hủy để sinh đơn trùng/sai giá (`BR-05`), giữ vững kỷ luật phân quyền `NFR-01` và minh bạch cho khách hàng trên `PUB-04` mà vẫn giữ bí mật nội bộ (`BR-18`).

**Independent Test**: Có thể kiểm thử độc lập bằng cách: (a) sau khi hủy đơn `ORD-...`, kiểm tra trạng thái yêu cầu gốc vẫn là `CONFIRMED`, thử mở lại báo giá `ACCEPTED` cũ hoặc dùng lại yêu cầu đó để tạo báo giá/đơn mới đều bị chặn; (b) đăng nhập `SAL`, `DSP`, `WHS`, `FIN`, `ADM` thử gọi thao tác chốt hủy của `MGR` đều bị từ chối (`NFR-01`); (c) tra cứu trên cổng công khai `PUB-04` bằng mã yêu cầu hoặc mã đơn đã hủy -> hiển thị trạng thái đơn đã hủy (`CANCELLED`) nhưng không lộ lý do hủy nội bộ, số tiền chốt hay bằng chứng (`BR-18`).

**Acceptance Scenarios**:

1. **Given** một đơn dịch vụ đã được `MGR` hủy thành công sang `CANCELLED`, **When** kiểm tra yêu cầu dịch vụ nguồn và báo giá đã chốt trước đó, **Then** yêu cầu gốc vẫn giữ nguyên trạng thái `CONFIRMED` và liên kết tới mã đơn đã hủy; mọi nỗ lực tạo báo giá mới, mở lại chỉnh sửa hoặc tạo đơn mới từ yêu cầu/báo giá cũ đó đều bị hệ thống chặn tuyệt đối (`SAL-09`, `BR-05`).
2. **Given** người dùng có vai trò `SAL`, `DSP`, `WHS`, `FIN`, `ADM` hoặc chưa đăng nhập, **When** gửi yêu cầu chốt hủy đơn trực tiếp lên hệ thống, **Then** hệ thống từ chối truy cập ngay tại tầng nghiệp vụ (`NFR-01`); riêng `SAL` chỉ có quyền gửi đề nghị hủy để chuyển lên `MGR` xem xét (và `MGR` có thể từ chối đề nghị hủy nếu chưa hợp lệ).
3. **Given** đơn dịch vụ vừa chuyển sang `CANCELLED`, **When** khách hàng thực hiện tra cứu công khai `PUB-04` với mã đơn `ORD-...` hoặc mã yêu cầu và mã token hợp lệ, **Then** hệ thống hiển thị trạng thái công khai là đơn đã hủy (`CANCELLED`) cùng mốc thời gian tương ứng, tuyệt đối không hiển thị lý do hủy nội bộ, giá chốt, phụ phí hay ghi chú nhân viên (`BR-18`).

---

### Edge Cases

- Đơn có một đề nghị phụ phí trước đó nhưng Quản lý đã **từ chối (`REJECTED`)**, ngoài ra chưa có phụ phí `PENDING` hoặc `APPROVED`, chưa thu tiền và chưa bắt đầu vận hành: quy tắc `SAL-09` chỉ chặn khi còn phụ phí `PENDING` hoặc `APPROVED`, do đó đơn chỉ có phụ phí `REJECTED` vẫn đủ điều kiện hủy tiêu chuẩn `BR-15` bình thường.
- Nhân viên `SAL` cố gửi đề nghị hủy trên một đơn đã vi phạm `BR-15` (ví dụ đã bắt đầu vận chuyển `PICKED_UP` hoặc đã thu tiền): hệ thống cảnh báo ngay khi gửi đề nghị hủy rằng đơn không thỏa mãn điều kiện hủy chuẩn `BR-15`, tránh tạo đề nghị hủy rác.
- Khi có hai quản lý đồng thời xác nhận hủy cùng một đơn (hoặc gửi lại thao tác hủy trên đơn vừa chuyển `CANCELLED`): chỉ giao dịch đầu tiên thành công; giao dịch còn lại nhận cảnh báo xung đột phiên bản/trạng thái và không ghi lặp kiểm toán hay giải phóng sai.
- Giải phóng nguồn lực (`BR-15`) thất bại ở bước vận hành hoặc xảy ra lỗi hệ thống giữa chừng: toàn bộ giao dịch hủy phải được hoàn nguyên hoàn toàn (`NFR-05`), tuyệt đối không để đơn thành `CANCELLED` trong khi lịch giữ xe vẫn còn hoặc bản ghi vận hành vẫn đang hoạt động.
- Nhân viên `SAL` hoặc khách hàng muốn đặt lại dịch vụ sau khi đơn cũ đã hủy: hệ thống giữ yêu cầu cũ ở trạng thái `CONFIRMED` (chỉ đọc lịch sử) và hướng dẫn khởi tạo yêu cầu mới có liên kết tham chiếu tới yêu cầu gốc (`POL-SAL-002`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI hỗ trợ quy trình đề nghị hủy đơn từ nhân viên kinh doanh (`SAL`) theo mẫu `TPL-SAL-002` (nhập lý do đề nghị hủy và đánh giá ảnh hưởng tùy chọn) để chuyển lên Quản lý (`MGR`) xem xét, đồng thời cho phép Quản lý (`MGR`) trực tiếp mở và thực hiện thao tác chốt hủy hoặc từ chối đề nghị hủy của `SAL` kèm ghi chú quyết định.
- **FR-002**: Tầng xử lý nghiệp vụ PHẢI kiểm tra đầy đủ tất cả điều kiện tiên quyết theo `BR-15` và `SAL-08`/`SAL-09` trước khi chốt hủy tiêu chuẩn bất kỳ đơn nào:
  - Đơn đang ở trạng thái chung `CONFIRMED` (chưa `IN_PROGRESS`, chưa `COMPLETED`, chưa `CANCELLED`).
  - Bản ghi vận hành liên kết chưa bắt đầu thực hiện thực tế: `FREIGHT` chỉ chấp nhận `UNASSIGNED` hoặc `ASSIGNED`; `RENTAL` chỉ chấp nhận `UNASSIGNED` hoặc `RESERVED`; `WAREHOUSE` chỉ chấp nhận `WAITING_RECEIPT` (chưa có nhập kho).
  - Tổng khoản thu hiệu lực trên đơn bằng `0 VND`.
  - Không tồn tại bất kỳ đề nghị phụ phí nào của đơn đang ở trạng thái `PENDING` hoặc `APPROVED`.
  - Bắt buộc có lý do hủy hợp lệ (`3–500` ký tự đã làm sạch theo `NFR-12`).
- **FR-003**: Nếu bất kỳ điều kiện nào ở `FR-002` không thỏa mãn, hệ thống PHẢI từ chối thao tác hủy ngay lập tức, trả về thông báo chỉ rõ nguyên nhân vi phạm và hoàn nguyên/giữ nguyên toàn bộ trạng thái đơn, trạng thái vận hành và lịch giữ nguồn lực (`BR-15`).
- **FR-004**: Khi mọi điều kiện ở `FR-002` đều thỏa mãn và `MGR` xác nhận hủy, toàn bộ các cập nhật sau PHẢI diễn ra trong **duy nhất một giao dịch nguyên tử** (`NFR-05`):
  - Chuyển trạng thái chung của đơn sang `CANCELLED` và trạng thái chi tiết vận hành sang `CANCELLED`, lưu thông tin người hủy, thời điểm hủy và lý do hủy.
  - Cập nhật đồng bộ bản ghi vận hành liên kết (chuyến vận tải / hồ sơ thuê xe / lô hàng kho) sang `CANCELLED`.
  - Giải phóng toàn bộ lịch giữ phương tiện và tài xế (nếu có) gắn với đơn/bản ghi vận hành đó để các xe và tài xế này khả dụng cho điều phối ngay lập tức (`BR-15`).
  - Cập nhật đề nghị hủy đang chờ của `SAL` (nếu có) sang trạng thái đã phê duyệt/hoàn tất hủy và ghi nhận nhật ký kiểm toán `BR-17` đầy đủ.
- **FR-005**: Sau khi hủy thành công, hệ thống PHẢI đặt tổng phải thu hiệu lực của đơn bằng `0 VND` và trạng thái thanh toán là `NOT_APPLICABLE` (không tính quá hạn) theo `BR-13` & SRS Mục 4.3, đồng thời bảo toàn nguyên vẹn giá trị báo giá gốc, dòng phí chốt, bản chụp khách hàng (`BR-16`), lịch sử phiên bản báo giá, lịch sử liên hệ và toàn bộ tệp bằng chứng đã lưu.
- **FR-006**: Hệ thống PHẢI giữ nguyên trạng thái `CONFIRMED` của yêu cầu dịch vụ gốc sau khi đơn bị hủy (SRS Mục 4.1, `SAL-09 AC4`), nghiêm cấm khôi phục yêu cầu về `CLARIFYING`/`QUOTING` hoặc dùng lại yêu cầu/báo giá cũ đó để lập báo giá hay sinh đơn mới (`BR-05`).
- **FR-007**: Hệ thống PHẢI áp dụng khóa lạc quan theo phiên bản cho thao tác chốt hủy đơn (SRS Mục 5) để hai thao tác hủy đồng thời hoặc gửi lặp lại không gây lỗi hay hủy hai lần, đồng thời bảo toàn dữ liệu người dùng nhập khi biểu mẫu có lỗi xác thực.
- **FR-008**: Hệ thống PHẢI kiểm soát chặt phân quyền tại backend (`NFR-01`): chỉ `MGR` được chốt hủy đơn hoặc từ chối đề nghị hủy; `SAL` chỉ được gửi đề nghị hủy và xem trạng thái hủy; mọi vai trò khác (`DSP`, `WHS`, `FIN`, `ADM` hoặc người chưa đăng nhập) bị chặn thực hiện thao tác hủy; đồng thời cổng tra cứu công khai `PUB-04` phải hiển thị trạng thái công khai đã hủy (`CANCELLED`) kèm mốc thời gian tương ứng mà tuyệt đối không lộ lý do hủy nội bộ, giá cả hay ghi chú nội bộ (`BR-18`).

### Key Entities *(include if feature involves data)*

- **Đơn Dịch Vụ (Service Order)**: Mở rộng trạng thái `CANCELLED`, lưu thông tin người hủy, thời điểm hủy, lý do hủy (nội bộ), và khóa phiên bản chống hủy đồng thời.
- **Đề Nghị Hủy Đơn (`TPL-SAL-002` — Cancellation Request)**: Thực thể ghi nhận đề nghị hủy từ `SAL` (hoặc quyết định hủy trực tiếp từ `MGR`), lưu mã đề nghị duy nhất, lý do đề nghị, ảnh hưởng trao đổi, trạng thái xử lý (`PENDING_REVIEW` | `APPROVED_CANCELLED` | `REJECTED`), người/thời điểm đề nghị và người/thời điểm/ghi chú xử lý của `MGR`.
- **Bản Ghi Vận Hành & Lịch Giữ Nguồn Lực Liên Kết**: Chuyến vận tải / hồ sơ thuê xe / lô hàng kho được chuyển đồng bộ sang `CANCELLED` và giải phóng toàn bộ lịch chiếm dụng nguồn lực xe/tài xế trong cùng giao dịch hủy (`BR-15`).
- **Nhật Ký Kiểm Toán Đơn (`BR-17`)**: Bổ sung các sự kiện kiểm toán cho đề nghị hủy đơn, từ chối đề nghị hủy và xác nhận hủy đơn kèm lý do bắt buộc.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% thao tác hủy hợp lệ dưới vai trò `MGR` trên các đơn đủ điều kiện thuộc cả 3 loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`) cập nhật đồng thời đơn và bản ghi vận hành sang `CANCELLED`, giải phóng toàn bộ lịch giữ xe/tài xế (nếu có) và đưa phải thu hiệu lực về `0` (`NOT_APPLICABLE`) trong một giao dịch hoàn toàn nguyên tử (`NFR-05`).
- **SC-002**: 100% trường hợp vi phạm `BR-15` hoặc `SAL-08`/`SAL-09` (đã bắt đầu vận hành, đã thu tiền `> 0`, còn phụ phí `PENDING`/`APPROVED`, thiếu lý do hủy) bị chặn dứt khoát và giữ nguyên 100% dữ liệu hiện trạng; 0% đơn đã hủy cho phép mở lại hoặc dùng lại yêu cầu nguồn để sinh đơn thứ hai (`BR-05`).
- **SC-003**: 100% truy cập chốt hủy trái quyền (`SAL`, `DSP`, `WHS`, `FIN`, `ADM`, chưa đăng nhập) bị chặn ngay ở backend (`NFR-01`), và 100% tình huống hai quản lý bấm hủy đồng thời chỉ xử lý thành công tối đa một lần.
- **SC-004**: 100% lượt tra cứu công khai `PUB-04` trên đơn đã hủy phản ánh chính xác trạng thái đã hủy (`CANCELLED`) và mốc thời gian tương ứng, với 0% rò rỉ lý do hủy nội bộ, số tiền báo giá hay ghi chú nội bộ (`BR-18`).

## Assumptions

- Việc hủy các đơn đã phát sinh giao dịch thực hiện thực tế (đã giao nhận hàng `PICKED_UP`+, đã giao xe `HANDED_OVER`+, hoặc đã nhập kho `IN_STORAGE`+) hoặc đã có khoản thu hiệu lực thuộc quy trình xử lý ngoại lệ riêng ngoài quy trình hủy tiêu chuẩn `SAL-09` (per `BR-15`); do đó `SAL-09` từ chối hoàn toàn quy trình hủy chuẩn đối với các đơn này.
- Cổng tra cứu công khai `PUB-04` hiện hữu đã có nhánh xử lý đơn hủy cho luồng vận tải (`FREIGHT`); trong quá trình triển khai `SAL-09`, sẽ rà soát mở rộng nhỏ (nếu cần) để khi đơn chuyển `CANCELLED` trên cả dịch vụ thuê xe (`RENTAL`) và kho bãi (`WAREHOUSE`), `PUB-04` cũng hiển thị nhất quán trạng thái `CANCELLED` ("Đã hủy đơn dịch vụ") mà vẫn bảo đảm tuyệt đối nguyên tắc `BR-18`.
- Lịch sử liên hệ (`TPL-SAL-002`), báo giá chốt, dòng phí và bằng chứng trên đơn hủy được bảo toàn 100% không xóa bỏ nhằm phục vụ truy vết và kiểm toán doanh nghiệp (`BR-16`, `BR-17`).
