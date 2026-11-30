# Feature Specification: Xác định khoản phải thu (PAY-01)

**Feature Branch**: `033-payment-receivable-determination`  
**Created**: 2026-11-29  
**Status**: Draft  
**Input**: User description: "tạo module cho PAY-01 của 06_Payment_Tracking.pdf"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Nhân viên Tài chính xem và xác định chuẩn khoản phải thu theo giá chốt và phụ phí đã duyệt (Priority: P1)

Nhân viên Tài chính (`FIN`) mở phân hệ theo dõi khoản phải thu để tra cứu danh sách đơn cần theo dõi công nợ và mở chi tiết một đơn dịch vụ đang hiệu lực (`CONFIRMED`, `IN_PROGRESS` hoặc `COMPLETED`), nhìn rõ giá báo giá đã chốt, từng khoản phụ phí đã được Quản lý (`MGR`) phê duyệt (`APPROVED`), tổng tiền phải thu tính đúng theo quy tắc nghiệp vụ, hạn thanh toán, số tiền đã thu, số tiền còn phải thu và trạng thái thanh toán hiện hành để làm căn cứ đối chiếu thu hồi công nợ với khách hàng.

**Why this priority**: Đây là nền tảng tính toán duy nhất đáng tin cậy cho toàn bộ phân hệ thanh toán (`PAY-01` làm gốc cho `PAY-02`, `PAY-03`, `PAY-04`), giúp Tài chính biết chính xác khách hàng cần thanh toán bao nhiêu mà không phụ thuộc thao tác cộng trừ thủ công hay trạng thái vận hành (`BR-06`, `BR-13`).

**Independent Test**: Có thể kiểm thử độc lập bằng cách tạo một đơn dịch vụ đã xác nhận với giá chốt `2.000.000 đồng`, gắn thêm một phụ phí đã duyệt `200.000 đồng` và một phụ phí đang chờ duyệt `100.000 đồng` (kèm báo giá nháp khác nếu có trên cùng yêu cầu), sau đó đăng nhập vai trò `FIN` mở hồ sơ khoản phải thu của đơn để kiểm chứng hệ thống hiển thị giá chốt `2.000.000`, phụ phí đã duyệt `200.000`, tổng phải thu `2.200.000` (không cộng phụ phí chờ duyệt hay báo giá nháp), ngày đến hạn, đã thu `0`, còn lại `2.200.000` và trạng thái `UNPAID`.

**Acceptance Scenarios**:

1. **Given** một đơn dịch vụ ở trạng thái `CONFIRMED` hoặc `IN_PROGRESS` được lập từ báo giá đã chấp thuận (`2.000.000 đồng`) và có một phụ phí `APPROVED` (`200.000 đồng`), **When** nhân viên Tài chính (`FIN`) xem hồ sơ xác định khoản phải thu của đơn, **Then** hệ thống hiển thị đầy đủ giá báo giá chốt (`2.000.000 đồng`), chi tiết phụ phí `APPROVED` (`200.000 đồng`), tổng phải thu (`2.200.000 đồng`), ngày đến hạn thanh toán, tổng đã thu, số còn lại (`2.200.000 đồng`) và trạng thái `UNPAID`.
2. **Given** một đơn dịch vụ có bản báo giá nháp (`DRAFT`), báo giá bị từ chối/hết hạn/bị thay thế trên yêu cầu gốc, cùng với phụ phí ở trạng thái chờ duyệt (`PENDING`) hoặc bị từ chối (`REJECTED`), **When** hệ thống xác định tổng khoản phải thu (`BR-13`), **Then** tổng phải thu CHỈ cộng giá trị của bản báo giá đã chốt thành đơn và các phụ phí đã được `MGR` phê duyệt (`APPROVED`); các bản báo giá nháp và phụ phí `PENDING`/`REJECTED` tuyệt đối không làm tăng tổng phải thu, và khi phụ phí `PENDING` bị `MGR` từ chối (`REJECTED`) thì tổng phải thu giữ nguyên.
3. **Given** một phụ phí `APPROVED` vừa được `MGR` phê duyệt một lần (hoặc có nỗ lực duyệt trùng), **When** hệ thống tính lại khoản phải thu của đơn, **Then** khoản phụ phí `APPROVED` chỉ được cộng đúng một lần vào tổng phải thu (`NEG-16`).
4. **Given** một đơn dịch vụ đã hoàn tất vận hành (`COMPLETED`) nhưng khách hàng chưa thanh toán đủ (chưa thu hoặc mới thu một phần), **When** nhân viên Tài chính mở hồ sơ khoản phải thu của đơn, **Then** việc hoàn tất dịch vụ (`BR-06`) không tự tạo giao dịch thu tiền và không tự chuyển trạng thái thanh toán sang `PAID`; khoản phải thu và số còn phải thu vẫn được giữ nguyên để Tài chính tiếp tục theo dõi thu hồi.

---

### User Story 2 - Bảo vệ tính bất biến nguồn gốc, xử lý đúng đơn đã hủy và phân biệt nghĩa vụ ngoại lệ (Priority: P2)

Hệ thống ngăn chặn mọi thao tác tự ý chỉnh sửa giá báo giá chốt hoặc phụ phí từ màn hình Tài chính để thay đổi tổng phải thu; đồng thời xử lý minh bạch các đơn đã hủy (`CANCELLED`) bằng cách đưa nghĩa vụ phải thu chuẩn về `0`, loại đơn đã hủy khỏi danh sách cần thu đang hoạt động, gán trạng thái thanh toán không áp dụng (`NOT_APPLICABLE`), nhưng vẫn bảo toàn giá báo giá gốc cho mục đích tra cứu kiểm toán và tách biệt rõ mọi nghĩa vụ tài chính ngoại lệ (nếu có) thành hồ sơ được Tài chính phê duyệt riêng.

**Why this priority**: Ngăn ngừa gian lận hoặc sai lệch số liệu công nợ từ việc sửa tay nguồn doanh thu và bảo đảm đơn đã hủy hợp lệ không bị tính nhầm là công nợ quá hạn hoặc đã thanh toán (`BR-13`, `BR-15`, `BR-16`, `BR-17`).

**Independent Test**: Có thể kiểm thử độc lập bằng cách: (a) đăng nhập `FIN` kiểm tra hồ sơ khoản phải thu của đơn `CONFIRMED` để xác nhận không thể sửa giá báo giá chốt hay phê duyệt/chỉnh sửa phụ phí từ Tài chính; (b) tạo một đơn đã hủy hợp lệ (`CANCELLED`) có giá báo giá chốt `3.000.000 đồng` và kiểm chứng đơn đó biến mất khỏi danh sách cần thu mặc định, có phải thu hiệu lực `0`, trạng thái `NOT_APPLICABLE`, vẫn tra cứu được giá báo giá gốc trong chi tiết lịch sử, và có thể đính kèm ghi nhận/tra cứu hồ sơ nghĩa vụ tài chính ngoại lệ tách biệt khi được Tài chính phê duyệt.

**Acceptance Scenarios**:

1. **Given** nhân viên Tài chính (`FIN`) đang xem chi tiết khoản phải thu của một đơn dịch vụ, **When** `FIN` tìm cách chỉnh sửa đơn giá báo giá đã chốt, sửa số tiền phụ phí hoặc tự phê duyệt phụ phí đang chờ để làm thay đổi tổng phải thu, **Then** hệ thống từ chối mọi thao tác thay đổi nguồn giá/phụ phí này; mọi thay đổi số tiền phải thu chỉ phát sinh qua quy trình báo giá đã chốt hoặc phụ phí (`MGR` duyệt) có quyết định và nhật ký kiểm toán tương ứng.
2. **Given** một đơn dịch vụ đã được hủy hợp lệ (`CANCELLED` theo `BR-15`) từ đơn có giá báo giá gốc `3.000.000 đồng`, **When** hệ thống xác định danh sách cần thu và hồ sơ khoản phải thu của đơn này, **Then** đơn không xuất hiện trong danh sách đơn cần thu đang hoạt động, tổng phải thu hiệu lực bằng `0`, số còn phải thu bằng `0` và trạng thái thanh toán hiển thị `NOT_APPLICABLE` (không hiển thị `PAID` hay quá hạn).
3. **Given** người dùng tra cứu lịch sử hoặc mở hồ sơ chi tiết của đơn `CANCELLED`, **When** xem thông tin khoản phải thu lịch sử, **Then** hệ thống vẫn bảo toàn nguyên vẹn giá trị báo giá gốc ban đầu, danh sách dòng phí gốc, lý do hủy và mốc hủy để phục vụ đối chiếu kiểm toán (`BR-16`, `BR-17`).
4. **Given** một đơn đã hủy phát sinh thỏa thuận tài chính ngoại lệ ngoài quy trình chuẩn (ví dụ: phí hủy muộn hoặc chi phí phát sinh thỏa thuận riêng sau hủy), **When** bộ phận Tài chính thiết lập và phê duyệt hồ sơ nghĩa vụ tài chính ngoại lệ gắn đơn đó, **Then** hệ thống lưu và hiển thị khoản ngoại lệ này tách biệt hoàn toàn với giá báo giá chuẩn và chuỗi thu tiền tự động, ghi rõ người phê duyệt, thời điểm phê duyệt, số tiền và lý do mà không tự động mở lại đơn đã hủy.

---

### User Story 3 - Kiểm soát chặt chẽ phạm vi hiển thị theo vai trò và cô lập dữ liệu công khai (Priority: P3)

Hệ thống thực thi phân quyền chặt chẽ ở cấp máy chủ cho dữ liệu khoản phải thu (`NFR-01`): `FIN` xem toàn bộ danh sách cần thu và hồ sơ phải thu; `SAL` và `MGR` được xem số dư phải thu ở chế độ chỉ đọc; `DSP` và `WHS` chỉ được xem phần thông tin phối hợp tối thiểu của những đơn thuộc loại dịch vụ mình được cấp phép mà không thấy thông tin ngoài phạm vi hoặc thao tác tài chính; `ADM`, người dùng chưa đăng nhập và kênh tra cứu công khai (`PUB-04`) bị chặn hoàn toàn việc tiếp cận số dư phải thu hay chi tiết giá/phụ phí nội bộ (`BR-18`).

**Why this priority**: Bảo mật thông tin doanh thu, công nợ, giá vốn và ranh giới quyền giữa các phòng ban theo đúng ma trận phân quyền hệ thống và quy tắc ẩn dữ liệu công khai (`NFR-01`, `BR-18`).

**Independent Test**: Có thể kiểm thử độc lập bằng cách truy cập danh sách và chi tiết khoản phải thu với lần lượt các tài khoản `FIN`, `MGR`, `SAL`, `DSP` (với đơn vận tải/thuê xe và đơn kho), `WHS` (với đơn kho và đơn vận tải), `ADM` và ẩn danh; kết hợp tra cứu qua kênh công khai (`PUB-04`) để kiểm chứng từng vai trò chỉ thấy đúng phần dữ liệu được phép và bị từ chối truy cập trái phạm vi.

**Acceptance Scenarios**:

1. **Given** người dùng đăng nhập với vai trò `FIN`, `MGR` hoặc `SAL`, **When** truy cập danh sách hoặc chi tiết khoản phải thu của một đơn bất kỳ, **Then** `FIN`, `MGR` và `SAL` đều xem được đầy đủ cấu phần khoản phải thu (giá báo giá chốt, phụ phí `APPROVED`, tổng phải thu, hạn thanh toán, đã thu, còn lại, trạng thái thanh toán) ở chế độ tra cứu nhất quán.
2. **Given** người dùng có vai trò `DSP` hoặc `WHS`, **When** xem thông tin phối hợp cho đơn thuộc loại dịch vụ được cấp (`DSP` với vận tải/thuê xe; `WHS` với kho) so với truy cập trực tiếp danh sách công nợ tài chính tổng hợp hoặc đơn thuộc loại dịch vụ khác, **Then** hệ thống CHỈ cho xem phần thông tin phối hợp cần thiết của đơn đúng phạm vi (như loại dịch vụ, mã đơn, trạng thái thu/hạn thanh toán mức phối hợp không lộ dữ liệu tài chính nhạy cảm hoặc đơn ngoài phạm vi) và từ chối truy cập phân hệ công nợ tài chính của `FIN` hoặc đơn thuộc loại dịch vụ ngoài quyền.
3. **Given** người dùng là Quản trị viên (`ADM`) hoặc người chưa đăng nhập, **When** truy cập vào màn hình hoặc dữ liệu xác định khoản phải thu, **Then** hệ thống từ chối truy cập (`NFR-01`).
4. **Given** khách hàng tra cứu tiến độ đơn dịch vụ qua kênh công khai (`PUB-04`), **When** xem kết quả tra cứu công khai, **Then** khách hàng tuyệt đối không nhìn thấy giá báo giá chốt, phụ phí, tổng phải thu, số đã thu, số còn phải thu, trạng thái nợ hay hạn thanh toán nội bộ (`BR-18`).

---

### Edge Cases

- **Đơn mới `CONFIRMED` chưa phát sinh bất kỳ phụ phí hay lần thu nào**: Giá báo giá chốt bằng tổng phải thu, phụ phí `APPROVED` bằng `0`, đã thu bằng `0`, còn lại bằng tổng phải thu, trạng thái là `UNPAID`.
- **Tổng báo giá chốt gồm nhiều dòng phí làm tròn nguyên VND (`BR-03`)**: Tổng phải thu phải luôn là số nguyên VND không âm, khớp tuyệt đối với tổng giá trị đã chốt trên đơn cộng với tổng các phụ phí `APPROVED` (không xuất hiện số thập phân lẻ hoặc sai lệch làm tròn).
- **Có đồng thời nhiều phụ phí ở đủ trạng thái (`APPROVED`, `PENDING`, `REJECTED`) trên cùng một đơn**: Bảng cấu phần phải liệt kê rõ trạng thái từng phụ phí, nhưng công thức tổng phải thu CHỈ cộng nhóm `APPROVED`; nhóm `PENDING` được cảnh báo trực quan là "đang chờ duyệt — chưa tính vào tổng phải thu" và nhắc nhở phải xử lý trước khi hoàn tất dịch vụ.
- **Đơn chuyển từ `IN_PROGRESS` sang `COMPLETED` khi vẫn còn `PENDING` thu hồi (ví dụ chưa trả đồng nào hoặc mới trả một phần)**: Trạng thái vận hành là `COMPLETED`, nhưng tổng phải thu, đã thu, còn lại và trạng thái `UNPAID`/`PARTIALLY_PAID` không hề bị thay đổi hay xóa bỏ (`BR-06`).
- **Đơn `CONFIRMED` được hủy hợp lệ sang `CANCELLED` theo `BR-15`**: Tổng phải thu hiệu lực ngay lập tức trở thành `0`, số còn phải thu bằng `0`, trạng thái thanh toán là `NOT_APPLICABLE`, và đơn biến mất khỏi bộ lọc danh sách "Cần thu / Đang theo dõi công nợ", nhưng giá báo giá gốc trước khi hủy vẫn hiển thị rõ trong phần "Giá báo giá gốc (Lưu lịch sử)" khi mở chi tiết đơn.
- **Phát sinh nghĩa vụ tài chính ngoại lệ trên đơn `CANCELLED`**: Hồ sơ ngoại lệ chỉ có hiệu lực hiển thị và ghi nhận khi có phê duyệt của `FIN` (kèm người duyệt, thời điểm, số tiền dương VND và lý do); từ chối giá trị âm, bằng `0` hoặc chứa ký tự kịch bản nguy hiểm (`NFR-12`).
- **Đơn có tổng phải thu bằng `0` nhưng hợp lệ theo `BR-03`?**: Theo `BR-03`, mọi báo giá hợp lệ luôn có ít nhất một dòng giá trị dương nên đơn hiệu lực luôn có giá chốt `> 0`; chỉ đơn `CANCELLED` mới có phải thu hiệu lực `= 0`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cung cấp cho vai trò `FIN` (và quyền xem phù hợp cho `MGR`, `SAL`) màn hình và chức năng xác định khoản phải thu theo từng đơn dịch vụ, hiển thị đầy đủ các cấu phần: giá báo giá đã chốt, danh sách và tổng phụ phí `APPROVED`, tổng phải thu hiệu lực, ngày đến hạn thanh toán, tổng đã thu hợp lệ, số tiền còn phải thu và trạng thái thanh toán.
- **FR-002**: Hệ thống PHẢI tính tổng phải thu của mọi đơn chưa hủy (`CONFIRMED`, `IN_PROGRESS`, `COMPLETED`) theo công thức nghiêm ngặt của `BR-13` và `BR-03`:
  - `Tổng phải thu (VND) = Giá báo giá đã chốt + Tổng phụ phí trạng thái APPROVED` (tính bằng số nguyên VND);
  - `Số còn phải thu (VND) = Tổng phải thu - Tổng đã thu hợp lệ`, không bao giờ âm;
  - Tuyệt đối không cộng giá trị của bất kỳ báo giá nào đang ở trạng thái `DRAFT`, `SENT`, `REJECTED`, `EXPIRED` hoặc `SUPERSEDED`, và không cộng phụ phí ở trạng thái `PENDING` hoặc `REJECTED`.
- **FR-003**: Hệ thống PHẢI bảo đảm tính đơn nhất khi tổng hợp phụ phí `APPROVED` (`NEG-16`): mỗi khoản phụ phí được `MGR` chấp nhận chỉ đóng góp một lần vào tổng phải thu; việc `MGR` từ chối phụ phí `PENDING` không làm thay đổi tổng phải thu hiện tại.
- **FR-004**: Hệ thống PHẢI hiển thị tách biệt trong chi tiết khoản phải thu các phụ phí đang chờ duyệt (`PENDING`) và bị từ chối (`REJECTED`) ở khu vực tham khảo kèm cảnh báo rõ chúng chưa được tính vào tổng phải thu, giúp `FIN` và `MGR` đối chiếu minh bạch mà không gây nhầm lẫn với số phải thu hiệu lực.
- **FR-005**: Hệ thống PHẢI chặn tuyệt đối việc vai trò `FIN` chỉnh sửa giá báo giá đã chốt, chỉnh sửa dòng phí báo giá gốc hoặc thêm/sửa/duyệt phụ phí trực tiếp từ phân hệ tài chính; mọi thay đổi cấu phần phải thu chỉ có thể phát sinh hợp lệ từ phân hệ báo giá chốt đơn (`SAL-06`) hoặc quy trình phê duyệt phụ phí (`SAL-08`).
- **FR-006**: Hệ thống PHẢI phân biệt hoàn toàn giữa tiến độ hoàn thành vận hành và trạng thái thanh toán (`BR-06`): việc đơn chuyển sang `COMPLETED` không tự tạo khoản thu và không tự động chuyển trạng thái thanh toán thành `PAID`; trạng thái thanh toán chỉ phản ánh tỷ lệ thu thực tế (`UNPAID` khi đã thu `= 0`, `PARTIALLY_PAID` khi `0 < đã thu < tổng phải thu`, `PAID` khi `đã thu = tổng phải thu`).
- **FR-007**: Đối với đơn ở trạng thái `CANCELLED`, hệ thống PHẢI:
  - Tính tổng phải thu hiệu lực bằng `0` và số còn phải thu bằng `0`;
  - Gán trạng thái thanh toán là `NOT_APPLICABLE` (không hiển thị là `PAID` và không đánh dấu quá hạn);
  - Tự động loại đơn `CANCELLED` khỏi danh sách cần thu đang hoạt động;
  - Bảo toàn giá trị báo giá gốc, chi tiết dòng phí gốc và thông tin hủy đơn để tra cứu lịch sử kiểm toán (`BR-16`).
- **FR-008**: Hệ thống PHẢI hỗ trợ ghi nhận và tra cứu hồ sơ **nghĩa vụ tài chính ngoại lệ sau hủy** cho đơn `CANCELLED` khi phát sinh chi phí/phạt thỏa thuận riêng ngoài quy trình chuẩn: bắt buộc do `FIN` tạo/phê duyệt, ghi rõ số tiền nguyên dương VND, lý do, bằng chứng/tham chiếu đối chiếu, người phê duyệt và thời điểm phê duyệt (`BR-17`, `NFR-12`), hiển thị tách biệt với doanh thu chuẩn và không làm đổi trạng thái `CANCELLED` của đơn.
- **FR-009**: Hệ thống PHẢI thực thi phân quyền nghiêm ngặt ở phía máy chủ (`NFR-01`):
  - `FIN`: xem đầy đủ danh sách cần thu, chi tiết cấu phần khoản phải thu và quản lý hồ sơ nghĩa vụ tài chính ngoại lệ;
  - `MGR` và `SAL`: xem danh sách và chi tiết cấu phần khoản phải thu ở chế độ chỉ đọc;
  - `DSP` và `WHS`: chỉ được xem thông tin mức phối hợp tối thiểu của các đơn thuộc đúng loại dịch vụ được cấp phép (`DSP`: `FREIGHT`/`RENTAL`; `WHS`: `WAREHOUSE`), bị chặn truy cập danh sách công nợ tài chính tổng hợp, bị chặn xem đơn ngoài loại dịch vụ và bị chặn thao tác ngoại lệ tài chính;
  - `ADM` và người dùng chưa đăng nhập: bị từ chối hoàn toàn việc truy cập phân hệ xác định khoản phải thu.
- **FR-010**: Kênh tra cứu công khai (`PUB-04`) tuyệt đối không được trả về giá báo giá chốt, danh sách phụ phí, tổng phải thu, số đã thu, số còn lại, trạng thái thanh toán hay ngày đến hạn nội bộ (`BR-18`).

### Key Entities

- **Hồ sơ khoản phải thu của đơn dịch vụ**: Kết quả tính toán xác định công nợ tức thời gắn 1-1 với một đơn dịch vụ, gồm: giá báo giá chốt gốc, tập hợp phụ phí `APPROVED`, tập hợp phụ phí `PENDING`/`REJECTED` (tham khảo), tổng phải thu hiệu lực, hạn thanh toán, tổng đã thu hợp lệ, số còn phải thu, trạng thái thanh toán (`UNPAID`, `PARTIALLY_PAID`, `PAID`, `NOT_APPLICABLE`) và cờ theo dõi quá hạn tham khảo.
- **Cấu phần giá báo giá chốt**: Ảnh chụp bất biến giá trị và chi tiết các dòng phí từ bản báo giá được khách hàng chấp thuận tại thời điểm tạo đơn, không thể sửa sau khi chốt.
- **Cấu phần phụ phí đã phê duyệt**: Các đề nghị phát sinh gắn đơn đã trải qua quy trình phê duyệt của Quản lý (`APPROVED`), cộng dồn trực tiếp vào tổng phải thu hiệu lực.
- **Hồ sơ nghĩa vụ tài chính ngoại lệ**: Khoản ghi nhận tài chính phát sinh ngoại lệ cho đơn đã `CANCELLED` (nếu có), tách biệt khỏi công nợ chuẩn, có số tiền dương VND, lý do, người phê duyệt Tài chính, thời điểm và dấu vết kiểm toán bất biến.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `100%` đơn dịch vụ chưa hủy có cấu phần tổng phải thu được tính chính xác tuyệt đối đến từng đồng VND theo công thức `giá chốt + phụ phí APPROVED` (ví dụ mẫu `2.000.000 + 200.000 = 2.200.000`, bỏ qua phụ phí `PENDING` `100.000` và báo giá nháp).
- **SC-002**: `100%` đơn hoàn tất vận hành (`COMPLETED`) nhưng chưa thu đủ tiền vẫn giữ nguyên số còn phải thu và trạng thái `UNPAID`/`PARTIALLY_PAID`; `0` trường hợp tự chuyển `PAID` hay tự tạo giao dịch thu khi hoàn tất dịch vụ.
- **SC-003**: `100%` đơn `CANCELLED` bị loại khỏi danh sách cần thu mặc định, hiển thị phải thu hiệu lực bằng `0` và trạng thái `NOT_APPLICABLE`, trong khi `100%` giá báo giá gốc vẫn truy xuất được khi xem lịch sử và mọi nghĩa vụ tài chính ngoại lệ (nếu có) được phê duyệt và hiển thị tách biệt.
- **SC-004**: `100%` ma trận phân quyền (`FIN` toàn quyền khoản phải thu & ngoại lệ; `SAL`/`MGR` chỉ đọc; `DSP`/`WHS` chỉ phối hợp đúng loại dịch vụ; `ADM` và ẩn danh bị chặn) và cô lập thông tin công khai `PUB-04` (`BR-18`) đạt kiểm thử bảo mật.

## Assumptions

- Việc đề nghị và phê duyệt phụ phí (`APPROVED` / `REJECTED`) tiếp tục do mô-đun Phụ phí đơn hàng (`SAL-08`) đảm nhiệm; `PAY-01` đọc nguồn phụ phí đã duyệt để tổng hợp khoản phải thu và kiểm chứng chặt hai chiều.
- Việc ghi nhận từng lần thu tiền (`PAY-02`), đảo khoản thu nhập sai (`PAY-03`) và bộ lọc/cảnh báo quá hạn nâng cao + cập nhật ngày đến hạn (`PAY-04`) sẽ được triển khai ở các mô-đun tiếp theo của `06_Payment_Tracking.pdf`; `PAY-01` tập trung chuẩn hóa xác định khoản phải thu, đọc trạng thái thanh toán hiện tại, danh sách cần thu, chi tiết cấu phần công nợ, bảo vệ bất biến nguồn giá, xử lý đơn `CANCELLED` + nghĩa vụ ngoại lệ, và ma trận phân quyền tài chính.
- Định dạng tiền tệ thống nhất bằng số nguyên Việt Nam Đồng (`VND`), hiển thị ngày giờ theo múi giờ hệ thống `Asia/Ho_Chi_Minh`, kiểm tra khử mã độc nội dung nhập (`NFR-12`) trên mọi ghi chú/lý do cho hồ sơ nghĩa vụ ngoại lệ và tuân thủ chuẩn giao diện đồng bộ của hệ thống hiện hành.
