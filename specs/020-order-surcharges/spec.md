# Feature Specification: Ghi Nhận và Duyệt Phụ Phí Phát Sinh Trên Đơn (SAL-08)

**Feature Branch**: `020-order-surcharges`  
**Created**: 2026-11-28  
**Status**: Draft  
**Input**: User description: "/speckit-specify tạo module SAL-08" (tham chiếu `docs/02_Sales_and_Service_Orders.pdf` — Mục `SAL-08`, `POL-SAL-002`, `SOP-SAL-001` và `docs/00_Overall_SRS.pdf` — `BR-03`, `BR-06`, `BR-13`, `BR-15`, `BR-17`, `BR-18`, Mục 4.2, Mục 4.3, Mục 5, `NFR-01`, `NFR-06`, `NFR-07`, `NFR-12`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Đề nghị ghi nhận phụ phí phát sinh kèm bằng chứng theo đúng phạm vi vai trò (Priority: P1)

Là nhân viên xử lý dịch vụ được phép (`SAL`, `DSP`, hoặc `WHS`), khi phát sinh chi phí thực tế hợp lệ ngoài báo giá ban đầu trên một đơn dịch vụ đang hoạt động, tôi muốn gửi đề nghị phụ phí kèm lý do, số tiền dương VND và tệp bằng chứng để chuyển lên quản lý xem xét phê duyệt.

**Why this priority**: Trong vận tải, thuê xe và lưu kho thường phát sinh chi phí thực tế (chờ bãi, bốc xếp thêm, phát sinh giờ thuê, kiểm đếm phụ trợ). Ghi nhận đầy đủ lý do và bằng chứng ngay tại thời điểm phát sinh giúp minh bạch hóa khoản thu bổ sung mà vẫn giữ nguyên giá trị báo giá gốc bất biến (`BR-13`, `NFR-07`).

**Independent Test**: Có thể kiểm thử độc lập bằng cách đăng nhập tuần tự `SAL`, `DSP`, `WHS` trên các đơn đang ở trạng thái `CONFIRMED` hoặc `IN_PROGRESS` thuộc 3 loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`): gửi đề nghị phụ phí với lý do rõ ràng, số tiền nguyên dương VND và tệp bằng chứng hợp lệ -> tạo thành công đề nghị phụ phí trạng thái `PENDING`, chưa làm thay đổi tổng phải thu trên đơn; `DSP` bị chặn đề nghị trên đơn `WAREHOUSE`; `WHS` bị chặn đề nghị trên đơn `FREIGHT`/`RENTAL`; đơn đã `COMPLETED` hoặc `CANCELLED` bị chặn tạo thêm phụ phí.

**Acceptance Scenarios**:

1. **Given** một đơn dịch vụ đang còn hiệu lực (`CONFIRMED` hoặc `IN_PROGRESS`), **When** nhân viên có thẩm quyền tương ứng với loại dịch vụ (`SAL` cho cả 3 loại; `DSP` cho `FREIGHT`/`RENTAL`; `WHS` cho `WAREHOUSE`) nhập lý do hợp lệ, số tiền dương VND và đính kèm tệp bằng chứng hợp lệ (`PDF`/`JPG`/`PNG`), **Then** hệ thống tạo đề nghị phụ phí ở trạng thái `PENDING` gắn với đơn, lưu nhận dạng người/thời điểm đề nghị, ghi nhật ký kiểm toán `BR-17` và giữ nguyên tổng phải thu hiện tại của đơn cho đến khi được quản lý duyệt.
2. **Given** một đơn dịch vụ đã chuyển sang trạng thái kết thúc (`COMPLETED` hoặc `CANCELLED`), **When** bất kỳ vai trò nào cố gửi đề nghị phụ phí mới lên đơn đó, **Then** hệ thống từ chối thao tác và không tạo bản ghi phụ phí mới.
3. **Given** nhân viên gửi đề nghị thiếu lý do, nhập số tiền bằng 0 hoặc âm, không đính kèm tệp bằng chứng hợp lệ, hoặc gửi tệp sai định dạng/vượt kích thước cho phép, **When** gửi đề nghị phụ phí, **Then** hệ thống từ chối kèm thông báo lỗi chỉ rõ trường cần sửa (`NFR-07`, `NFR-12`) và giữ nguyên các dữ liệu hợp lệ đã nhập.

---

### User Story 2 - Quản lý phê duyệt hoặc từ chối phụ phí, tự động cập nhật công nợ BR-13 và tính bất biến sau duyệt (Priority: P1)

Là quản lý (`MGR`), tôi muốn xem danh sách các đề nghị phụ phí đang chờ duyệt kèm bằng chứng đính kèm để chấp nhận (`APPROVED`) hoặc từ chối (`REJECTED`) có ghi chú lý do; qua đó tổng tiền phải thu của đơn được cập nhật chính xác mà không bao giờ bị cộng trùng hai lần hay tự ý sửa xóa sau khi duyệt.

**Why this priority**: Phê duyệt của quản lý là cổng kiểm soát tài chính duy nhất quyết định chi phí phát sinh có trở thành công nợ khách hàng phải thu hay không (`BR-13`, `SAL-08`).

**Independent Test**: Có thể kiểm thử độc lập bằng cách: (a) đăng nhập `MGR`, xem danh sách chờ duyệt và mở bằng chứng của đề nghị `PENDING` -> chấp nhận (`APPROVED`) kèm ghi chú -> trạng thái sang `APPROVED`, bất biến (không thể sửa/xóa), tổng phải thu trên đơn tăng thêm đúng số tiền đã duyệt theo `BR-13`; nếu đơn trước đó đã thu đủ giá gốc thì tự động chuyển từ `PAID` sang `PARTIALLY_PAID`; (b) gửi lặp hoặc duyệt đồng thời hai lần trên cùng một đề nghị -> chỉ duyệt thành công một lần, không cộng tiền lần hai; (c) từ chối (`REJECTED`) một đề nghị khác kèm lý do -> tổng phải thu không đổi.

**Acceptance Scenarios**:

1. **Given** một đề nghị phụ phí đang ở trạng thái `PENDING` thuộc đơn chưa kết thúc (`CONFIRMED` hoặc `IN_PROGRESS`), **When** quản lý `MGR` thực hiện chấp nhận (`APPROVED`) kèm ghi chú quyết định, **Then** hệ thống chuyển đề nghị sang `APPROVED`, khóa bất biến đề nghị này (cấm chỉnh sửa/xóa về sau), ghi nhật ký kiểm toán `BR-17`, và cộng đúng số tiền đã duyệt vào tổng phải thu của đơn theo `BR-13` (đưa đơn đã thu đủ trước đó từ `PAID` quay lại `PARTIALLY_PAID` nếu phát sinh thêm dư nợ mới).
2. **Given** một đề nghị phụ phí đang `PENDING`, **When** quản lý `MGR` từ chối (`REJECTED`) kèm lý do bắt buộc, **Then** hệ thống chuyển đề nghị sang `REJECTED`, giữ nguyên tổng phải thu và số dư công nợ của đơn như trước khi đề nghị, và lưu nhật ký kiểm toán `BR-17`.
3. **Given** một đề nghị phụ phí đã được xử lý (`APPROVED` hoặc `REJECTED`), **When** có thao tác gửi lại lệnh duyệt/từ chối, hai quản lý thao tác duyệt đồng thời, hoặc có nỗ lực sửa/xóa bản ghi đã duyệt, **Then** hệ thống từ chối xung đột/thao tác lặp tại tầng xử lý nghiệp vụ và bảo đảm số tiền phụ phí không bao giờ bị cộng hai lần.

---

### User Story 3 - Chặn hoàn tất đơn khi còn phụ phí chờ duyệt, kiểm soát phân quyền và cách ly PUB-04 (Priority: P1)

Là bộ phận quản lý và kiểm soát tài chính/bảo mật, tôi muốn bảo đảm mọi đề nghị phụ phí `PENDING` đều phải được xử lý trước khi đơn được hoàn tất (`COMPLETED`), tài chính (`FIN`) và các vai trò khác không tự ý sửa giá chốt hay tự duyệt phụ phí, đồng thời mọi thông tin phụ phí và bằng chứng được bảo mật đúng vai trò và không rò rỉ ra tra cứu công khai.

**Why this priority**: Ngăn ngừa tình trạng đơn đã đóng `COMPLETED` nhưng vẫn còn đề nghị phụ phí treo chưa xử lý gây thất thoát doanh thu hoặc tranh chấp công nợ, đồng thời thực thi chuẩn `NFR-01`, `NFR-07` và `BR-18`.

**Independent Test**: Có thể kiểm thử độc lập bằng cách: (a) tạo một phụ phí `PENDING` trên đơn đang thực hiện và thử thao tác hoàn tất đơn/chuyến liên kết -> hệ thống chặn và yêu cầu xử lý hết phụ phí `PENDING` trước; sau khi `MGR` duyệt hoặc từ chối hết thì cho phép hoàn tất bình thường; (b) kiểm tra `FIN`/`SAL`/`DSP`/`WHS`/`ADM` đều bị từ chối khi cố duyệt phụ phí của `MGR` (`NFR-01`); `FIN` bị chặn tạo phụ phí mới; (c) tra cứu công khai `PUB-04` trên đơn có phụ phí -> tuyệt đối không lộ lý do phụ phí, số tiền hay tệp bằng chứng (`BR-18`).

**Acceptance Scenarios**:

1. **Given** một đơn dịch vụ đang còn ít nhất một đề nghị phụ phí ở trạng thái `PENDING`, **When** bộ phận vận hành thực hiện bước đóng hoàn tất đơn hoặc bản ghi vận hành liên kết sang trạng thái `COMPLETED`, **Then** hệ thống từ chối thao tác hoàn tất và thông báo rõ vẫn còn đề nghị phụ phí đang chờ quản lý xử lý (`PENDING`).
2. **Given** người dùng mang vai trò không phải `MGR` (`SAL`, `DSP`, `WHS`, `FIN`, `ADM` hoặc chưa đăng nhập), **When** gửi thao tác phê duyệt hoặc từ chối phụ phí, **Then** hệ thống từ chối truy cập ngay tại tầng nghiệp vụ (`NFR-01`). Đồng thời vai trò `FIN` và `ADM` bị chặn tự tạo đề nghị phụ phí hoặc tự ý sửa giá trị chốt của đơn.
3. **Given** tệp bằng chứng phụ phí đã lưu trên hệ thống cho một đơn có hoặc chưa duyệt phụ phí, **When** người dùng đúng thẩm quyền (`MGR`, `SAL`, `FIN`, hoặc `DSP`/`WHS` theo đúng loại đơn được xử lý) mở tải bằng chứng thì hệ thống trả về tệp an toàn; khi người dùng trái quyền (`DSP` xem bằng chứng đơn kho, `WHS` xem bằng chứng đơn vận tải, `ADM`, hoặc chưa đăng nhập) truy cập thì bị chặn, và cổng tra cứu công khai `PUB-04` tuyệt đối không hiển thị phụ phí hay bằng chứng (`BR-18`).

---

### Edge Cases

- Đơn dịch vụ đã thanh toán đủ (`PAID`) theo giá gốc ban đầu nhưng đang trong quá trình thực hiện (`CONFIRMED` hoặc `IN_PROGRESS`): khi có phụ phí mới được `MGR` duyệt `APPROVED`, tổng phải thu tăng theo `BR-13` làm số còn phải thu lớn hơn 0 và trạng thái thanh toán của đơn tự động chuyển lại `PARTIALLY_PAID` (nếu còn quá hạn ngày đến hạn thanh toán gốc thì cờ quá hạn cũng phản ánh tương ứng).
- Điều phối viên (`DSP`) hoặc nhân viên kho (`WHS`) cố gửi đề nghị phụ phí cho một đơn không thuộc loại dịch vụ mình phụ trách (`DSP` gửi lên đơn `WAREHOUSE`, `WHS` gửi lên đơn `FREIGHT`/`RENTAL`): bị từ chối rõ ràng ngay tại tầng nghiệp vụ (`NFR-01`).
- Quản lý (`MGR`) bấm từ chối (`REJECTED`) nhưng bỏ trống lý do từ chối: hệ thống chặn và yêu cầu nhập lý do giải trình tối thiểu theo `BR-17` và `NFR-12`, giữ nguyên các dữ liệu khác.
- Hai nhân viên cùng mở và hai quản lý cùng bấm duyệt cùng một đề nghị `PENDING` tại một thời điểm: chỉ thao tác đầu tiên thành công; thao tác còn lại bị chặn do xung đột phiên bản/trạng thái (`SAL-08`), tuyệt đối không cộng tiền hai lần.
- Tệp bằng chứng có phần mở rộng hợp lệ (`.png`/`.pdf`/`.jpg`) nhưng nội dung bên trong là mã giả mạo hoặc dung lượng vượt quá `5 MB` hoặc rỗng `0 byte`: bị từ chối tại lớp kiểm tra tệp `NFR-07`, không tạo bản ghi phụ phí mồ côi trên hệ thống.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép đề nghị phụ phí mới ở trạng thái `PENDING` trên đơn đang ở trạng thái `CONFIRMED` hoặc `IN_PROGRESS` theo đúng phân quyền vai trò xử lý: `SAL` cho cả 3 loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`); `DSP` chỉ cho đơn `FREIGHT` và `RENTAL`; `WHS` chỉ cho đơn `WAREHOUSE`. Mọi nỗ lực đề nghị từ vai trò không được phép (`FIN`, `ADM`, `DSP` trên `WAREHOUSE`, `WHS` trên `FREIGHT`/`RENTAL`) hoặc trên đơn đã `COMPLETED`/`CANCELLED` PHẢI bị từ chối ở backend (`NFR-01`).
- **FR-002**: Mỗi đề nghị phụ phí PHẢI có đầy đủ thông tin bắt buộc: lý do phát sinh (`3–500` ký tự đã làm sạch theo `NFR-12`), số tiền nguyên dương bằng đồng Việt Nam (`> 0 VND`, không dùng số thực per SRS Mục 5), và tệp bằng chứng hợp lệ (`PDF`, `JPG`, `PNG`, dung lượng `1 byte .. 5 MB`, kiểm tra chữ ký định dạng thực tế và lưu tên ngẫu nhiên ngoài thư mục tĩnh công khai theo `NFR-07`), cùng ghi chú bổ sung tùy chọn (tối đa `1000` ký tự).
- **FR-003**: Hệ thống PHẢI bảo đảm chỉ vai trò Quản lý (`MGR`) có quyền phê duyệt (`APPROVED`) hoặc từ chối (`REJECTED`) đề nghị phụ phí đang ở trạng thái `PENDING`. Khi từ chối (`REJECTED`), `MGR` bắt buộc nhập lý do tối thiểu `3` ký tự; khi duyệt hoặc từ chối thành công PHẢI ghi nhận người duyệt, thời điểm duyệt, quyết định và lưu nhật ký kiểm toán bất biến trên cả đề nghị phụ phí lẫn đơn dịch vụ (`BR-17`).
- **FR-004**: Hệ thống PHẢI thực thi nguyên tắc bất biến và chống duyệt trùng (`SAL-08`): đề nghị phụ phí chỉ được chuyển một chiều `PENDING → APPROVED` hoặc `PENDING → REJECTED`; tuyệt đối không cho phép sửa số tiền, lý do hay xóa đề nghị sau khi đã `APPROVED` hoặc `REJECTED`; mọi thao tác duyệt lặp lại hoặc đồng thời lên cùng một đề nghị PHẢI bị chặn xung đột để không bao giờ cộng tiền hai lần.
- **FR-005**: Hệ thống PHẢI tích hợp trực tiếp tổng phụ phí đã `APPROVED` của từng đơn vào công thức công nợ động theo `BR-13` và SRS Mục 4.3: với đơn chưa hủy, `tổng phải thu = giá báo giá chốt + tổng phụ phí đã APPROVED`; `REJECTED` và `PENDING` không ảnh hưởng tổng phải thu; nếu đơn chưa kết thúc có số dư mới phát sinh từ phụ phí vừa duyệt thì trạng thái thanh toán tự động chuyển thành `PARTIALLY_PAID` (nếu đã thu một phần trước đó) hoặc `UNPAID` (nếu chưa thu đồng nào).
- **FR-006**: Hệ thống PHẢI chặn không cho hoàn tất đơn dịch vụ (hoặc chuyển bản ghi vận hành liên kết sang trạng thái hoàn tất `COMPLETED`) khi đơn đó vẫn còn ít nhất một đề nghị phụ phí đang ở trạng thái `PENDING`.
- **FR-007**: Hệ thống PHẢI cung cấp danh sách đề nghị phụ phí tập trung (có lọc theo trạng thái `PENDING`/`APPROVED`/`REJECTED`, loại dịch vụ, mã đơn, tìm kiếm và phân trang chuẩn `NFR-06`) để `MGR` và các vai trò được phép theo dõi, đồng thời hiển thị khu vực quản lý phụ phí trực tiếp trên màn hình chi tiết theo dõi đơn (`SAL-07`) kèm nút tải tệp bằng chứng an toàn.
- **FR-008**: Hệ thống PHẢI bảo vệ chặt quyền xem và tải tệp bằng chứng phụ phí theo vai trò (`NFR-01`, `NFR-07`): cho phép `MGR`, `SAL`, `FIN`, và `DSP` (`FREIGHT`/`RENTAL`) hoặc `WHS` (`WAREHOUSE`); từ chối mọi vai trò trái thẩm quyền hoặc chưa đăng nhập; và bảo đảm toàn bộ phụ phí, lý do, số tiền và tệp bằng chứng tuyệt đối không lộ ra cổng tra cứu công khai `PUB-04` (`BR-18`).

### Key Entities *(include if feature involves data)*

- **Đề Nghị Phụ Phí Trên Đơn (Order Surcharge)**: Thực thể phụ phí gắn với một đơn dịch vụ nguồn, lưu mã phụ phí tự sinh duy nhất (`BR-01`), lý do phát sinh, số tiền nguyên dương VND, ghi chú chi tiết, thông tin tệp bằng chứng (tên gốc đã làm sạch, tên lưu trữ ngẫu nhiên, loại nội dung, kích thước), trạng thái (`PENDING` | `APPROVED` | `REJECTED`), thông tin người/thời điểm đề nghị, thông tin người/thời điểm/ghi chú phê duyệt hoặc từ chối, và khóa phiên bản chống duyệt trùng.
- **Tổng Hợp Công Nợ Đơn (`BR-13`)**: Phép tính tổng hợp trên đơn dịch vụ cộng thêm tổng các đề nghị phụ phí `APPROVED` vào giá báo giá gốc, cập nhật tức thời tổng phải thu, số còn phải thu và trạng thái thanh toán (`UNPAID` / `PARTIALLY_PAID` / `PAID` / `NOT_APPLICABLE`).
- **Nhật Ký Kiểm Toán Đơn (`BR-17`)**: Bổ sung các sự kiện kiểm toán bất biến cho hành vi đề nghị phụ phí, chấp nhận phụ phí và từ chối phụ phí gắn với đơn dịch vụ tương ứng.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% đề nghị phụ phí hợp lệ từ vai trò được phép (`SAL`, `DSP` trên `FREIGHT`/`RENTAL`, `WHS` trên `WAREHOUSE`) tạo thành công bản ghi `PENDING` kèm tệp bằng chứng đạt chuẩn `NFR-07` trong dưới 1 phút, trong khi 100% thao tác trái thẩm quyền loại đơn hoặc trên đơn `COMPLETED`/`CANCELLED` bị chặn ở tầng nghiệp vụ (`NFR-01`).
- **SC-002**: 100% thao tác duyệt `APPROVED` của `MGR` cộng chính xác số tiền phụ phí vào tổng phải thu theo `BR-13` (đưa đơn đã thu đủ trước đó sang `PARTIALLY_PAID` nếu phát sinh dư nợ), 100% đề nghị đã duyệt/từ chối giữ bất biến và 0% trường hợp bị cộng tiền lần hai khi gửi lại hoặc duyệt đồng thời.
- **SC-003**: 100% nỗ lực hoàn tất đơn (`COMPLETED`) khi còn đề nghị phụ phí `PENDING` đều bị ngăn chặn cho tới khi mọi đề nghị `PENDING` đã được `MGR` xử lý xong (`APPROVED`/`REJECTED`).
- **SC-004**: 100% truy cập tải bằng chứng trái vai trò bị từ chối (`NFR-01`) và 0% thông tin phụ phí hay bằng chứng xuất hiện trên cổng tra cứu công khai `PUB-04` (`BR-18`).

## Assumptions

- Việc `FIN` ghi nhận khoản thanh toán thực tế của khách hàng (tiền thu vào) thuộc phạm vi phân hệ Tài chính (`FIN`) chưa xây dựng ở giai đoạn này; tuy nhiên hệ thống tính sẵn công thức `BR-13` (`tổng phải thu = giá chốt + tổng phụ phí APPROVED`, `số còn phải thu = tổng phải thu - tổng đã thu`) và tự động phản ánh chính xác khi tổng phải thu tăng sau duyệt phụ phí (kể cả kịch bản đơn có khoản đã thu một phần hoặc thu đủ trước đó).
- Bằng chứng phụ phí tuân theo cùng tiêu chuẩn bảo mật `NFR-07` đã áp dụng thành công ở các phân hệ trước (chỉ nhận `PDF`, `JPG`, `PNG` tối đa `5 MB`, kiểm tra chữ ký định dạng thực tế, lưu ngoài thư mục tĩnh công khai và cấp phát tải xuống qua endpoint có kiểm tra quyền `NFR-01` với header chống giả mạo kiểu MIME).
- Cũng giống quy định `SAL-09` (`BR-15`), nếu đơn đã từng phát sinh đề nghị phụ phí đang `PENDING` hoặc đã `APPROVED`, các thao tác hủy tiêu chuẩn về sau phải bị chặn theo quy định riêng; phạm vi `SAL-08` tập trung vào đề nghị, phê duyệt/từ chối phụ phí, tính công nợ `BR-13` và chặn hoàn tất khi còn `PENDING`.
