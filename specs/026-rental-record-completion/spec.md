# Feature Specification: RNT-05 — Hoàn tất hồ sơ thuê xe (Rental Record Completion)

**Feature Branch**: `[026-rental-record-completion]`  
**Created**: 2026-11-28  
**Status**: Draft  
**Input**: User description: "tạo module RNT-05" — đối chiếu tài liệu nghiệp vụ `docs/04_Vehicle_Rental.pdf` (`RNT-05`, `POL-RNT-001`, `SOP-RNT-001`, `TPL-RNT-001`, `FAQ-RNT-001`), `docs/00_Overall_SRS.pdf`, `docs/06_Payment_Tracking.pdf` (`PAY-01`, `PAY-02`), `docs/08_Acceptance_and_Traceability.pdf` (`E2E-02`) và Hiến pháp dự án `.specify/memory/constitution.md`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Chốt hoàn tất hồ sơ thuê khi đủ hai biên bản và sạch phụ phí chờ duyệt (Priority: P1)

Là nhân viên điều phối (`DSP`), tôi muốn xác nhận kết thúc hồ sơ thuê xe sau khi xe đã được nhận lại (`RETURNED`), đã có đầy đủ hai biên bản giao/nhận và toàn bộ phụ phí phát sinh đã được xử lý xong để đồng bộ trạng thái hoàn tất (`COMPLETED`) cho đơn thuê, các bộ phận nội bộ và cổng theo dõi tiến độ của khách hàng mà vẫn giữ nguyên số dư thanh toán thực tế của đơn hàng.

**Why this priority**: Đây là bước kết thúc luồng vận hành cốt lõi `UNASSIGNED -> RESERVED -> HANDED_OVER -> RETURNED -> COMPLETED` của phân hệ cho thuê xe (`RNT-01` đến `RNT-05`) và kịch bản liên phân hệ `E2E-02`. Nếu không chốt được hồ sơ về `COMPLETED`, đơn hàng mãi treo ở trạng thái đang thực hiện dù xe và bằng chứng bàn giao/nhận lại đã đầy đủ; ngược lại nếu cho chốt khi thiếu biên bản hoặc còn phụ phí `PENDING`, số liệu công nợ phải thu sẽ bị sai lệch.

**Independent Test**: Có thể kiểm thử độc lập từ một hồ sơ thuê đang ở trạng thái `RETURNED` (đã có đủ biên bản giao từ `RNT-03` kèm bằng chứng bàn giao, biên bản nhận lại từ `RNT-04` kèm bằng chứng nhận lại, và không còn khoản phụ phí nào ở trạng thái `PENDING`). Khi `DSP` nhập ghi chú kết thúc tùy chọn và xác nhận hoàn tất hồ sơ thuê, hệ thống chuyển hồ sơ thuê sang `COMPLETED`, đồng bộ trạng thái chung của đơn thuê sang `COMPLETED`, ghi nhận người chốt và thời điểm chốt vào nhật ký kiểm toán (`BR-17`), đồng thời **giữ nguyên hoàn toàn số tiền đã thu và số dư còn phải thu thực tế** của đơn hàng dù đơn đang `UNPAID`, `PARTIALLY_PAID` hay `PAID`.

**Acceptance Scenarios**:

1. **Given** một hồ sơ thuê đang ở trạng thái `RETURNED`, có đủ dữ liệu & bằng chứng của cả biên bản bàn giao (`RNT-03`) và biên bản nhận lại (`RNT-04`), không còn phụ phí `PENDING`, và đơn thuê đang có trạng thái thanh toán `UNPAID` hoặc `PARTIALLY_PAID`, **When** nhân viên `DSP` xác nhận hoàn tất hồ sơ thuê, **Then** hồ sơ thuê chuyển sang `COMPLETED`, đơn dịch vụ tương ứng chuyển trạng thái chung sang `COMPLETED`, thời điểm và người chốt hoàn tất được lưu lại cùng nhật ký kiểm toán (`BR-17`), **và số tiền đã thu thực tế / số dư còn phải thu / trạng thái thanh toán vẫn được giữ nguyên** (không tự động ép sang `PAID`).
2. **Given** một hồ sơ thuê đang ở trạng thái chưa nhận xe (`UNASSIGNED`, `RESERVED`, `HANDED_OVER`, `CANCELLED`) hoặc đã `COMPLETED`, **When** người dùng cố gắng thực hiện hoàn tất hồ sơ, **Then** hệ thống từ chối chuyển trạng thái kèm thông báo lý do rõ ràng, giữ nguyên trạng thái hiện tại.
3. **Given** một hồ sơ thuê ở trạng thái `RETURNED` nhưng thiếu dữ liệu/bằng chứng ở biên bản bàn giao hoặc biên bản nhận lại, **When** `DSP` thực hiện hoàn tất hồ sơ, **Then** hệ thống từ chối chốt hoàn tất và nêu rõ biên bản còn thiếu theo `TPL-RNT-001`.
4. **Given** một hồ sơ thuê ở trạng thái `RETURNED` nhưng đơn thuê gắn kèm vẫn còn ít nhất một khoản phụ phí ở trạng thái `PENDING`, **When** `DSP` thực hiện hoàn tất hồ sơ, **Then** hệ thống chặn hoàn tất (`BR-16` / `SAL-08`), thông báo rõ số lượng phụ phí đang chờ Quản lý phê duyệt và giữ nguyên hồ sơ ở `RETURNED`.
5. **Given** `DSP` bấm gửi xác nhận hoàn tất nhiều lần liên tiếp với cùng mã chống lặp hoặc hai thao tác hoàn tất đồng thời diễn ra tại cùng thời điểm trên một hồ sơ, **When** hệ thống tiếp nhận các yêu cầu, **Then** chỉ có một lần chốt hoàn tất tạo thay đổi trạng thái và ghi nhận bản ghi kiểm toán; yêu cầu trùng lặp trả về kết quả đã chốt một cách an toàn mà không ghi đè hay nhân đôi lịch sử (`NFR-05`).

---

### User Story 2 - Đối soát quyết định phụ phí (`SAL-08`) và thông tin thanh toán chỉ đọc ngay trên hồ sơ thuê (Priority: P2)

Là nhân viên điều phối (`DSP`), nhân viên kinh doanh (`SAL`) hoặc quản lý (`MGR`), tôi muốn xem trực tiếp trên hồ sơ thuê toàn bộ các khoản phụ phí đã đề xuất cùng kết quả phê duyệt/từ chối và bảng tổng hợp phải thu/thanh toán ở chế độ chỉ đọc để đối chiếu chính xác tác động tài chính trước và sau khi hoàn tất hồ sơ.

**Why this priority**: Trong quy trình `E2E-02` (thuê xe và trả muộn có phát sinh), điều phối viên và quản lý cần thấy rõ phụ phí nào được chấp nhận (`APPROVED` làm tăng khoản phải thu), phụ phí nào bị từ chối (`REJECTED` không làm tăng khoản phải thu) cùng thông tin người/thời điểm/lý do quyết định ngay trong bối cảnh biên bản giao-nhận xe, đồng thời giữ ranh giới nghiệp vụ sạch sẽ rằng hồ sơ thuê chỉ hiển thị thanh toán **chỉ đọc** (thu tiền thuộc phân hệ thanh toán riêng).

**Independent Test**: Tạo một hồ sơ thuê gắn với đơn hàng có giá báo giá chốt ban đầu (ví dụ 5.000.000 VNĐ), 1 khoản phụ phí được `MGR` duyệt (`APPROVED`, 500.000 VNĐ), 1 khoản phụ phí bị `MGR` từ chối (`REJECTED`, 300.000 VNĐ) và một khoản đã thu 2.000.000 VNĐ (`PARTIALLY_PAID`). Mở chi tiết hồ sơ thuê (trước và sau khi chốt `COMPLETED`): màn hình hiển thị danh sách phụ phí kèm trạng thái & thông tin quyết định (`người duyệt`, `thời điểm`, `ghi chú`), tổng phải thu chính xác bằng `5.000.000 + 500.000 = 5.500.000` VNĐ (phụ phí `REJECTED` không cộng vào phải thu), đã thu `2.000.000` VNĐ, còn phải thu `3.500.000` VNĐ, và không có bất kỳ nút thu tiền, điều chỉnh công nợ hay tạo đặt cọc nào trên hồ sơ thuê.

**Acceptance Scenarios**:

1. **Given** đơn thuê có ít nhất một khoản phụ phí ở trạng thái `APPROVED` và một khoản `REJECTED`, **When** người dùng nội bộ hợp lệ (`DSP`, `SAL`, `MGR`) mở chi tiết hồ sơ thuê, **Then** hệ thống hiển thị đầy đủ danh sách phụ phí, trạng thái quyết định, lý do, người quyết định, thời điểm và ghi chú phê duyệt/từ chối từ `SAL-08`, trong đó chỉ các khoản `APPROVED` được cộng vào tổng phải thu và các khoản `REJECTED` không làm tăng khoản phải thu.
2. **Given** người dùng mở hồ sơ thuê bất kỳ trạng thái nào, **When** xem khối thông tin tài chính & thanh toán trên hồ sơ thuê, **Then** mọi số liệu (giá báo giá chốt, tổng phụ phí `APPROVED`, tổng phải thu, đã thu thực tế, còn phải thu, hạn thanh toán, trạng thái thanh toán) hiển thị ở chế độ **chỉ đọc** và không cung cấp thao tác thu tiền, đánh dấu đã thanh toán, quản lý đặt cọc, đánh giá tín dụng hay hợp đồng dài hạn.

---

### User Story 3 - Khóa bất biến sau hoàn tất, chứng từ bổ sung ngoại lệ cần phê duyệt Quản lý, phân quyền và cách ly cổng công khai `PUB-04` (Priority: P3)

Là điều phối viên (`DSP`), nhân viên kinh doanh (`SAL`) và quản lý vận hành (`MGR`), tôi muốn hồ sơ đã hoàn tất được khóa tuyệt đối không thể mở lại hay chỉnh sửa biên bản gốc, mọi sai sót phát hiện sau chốt phải đi qua chứng từ bổ sung chờ Quản lý phê duyệt ngoại lệ, đồng thời dữ liệu nội bộ tiếp tục được cách ly an toàn khỏi cổng tra cứu công khai `PUB-04`.

**Why this priority**: Ngăn chặn hành vi sửa đổi chứng từ lịch sử hoặc mở lại đơn đã kết sổ gây sai lệch kiểm toán (`BR-17`), thiết lập cơ chế xử lý ngoại lệ có kiểm soát khi có sai sót thực tế sau khi đóng hồ sơ, cưỡng chế phân quyền chặt chẽ (`NFR-01`) và bảo vệ thông tin riêng tư/tài chính nội bộ của doanh nghiệp trên cổng tra cứu công khai (`BR-18`).

**Independent Test**: Với hồ sơ đã `COMPLETED`, thử thao tác mở lại trạng thái hoặc sửa/xóa biên bản giao/nhận hoặc ghi chú bổ sung giai đoạn giao/nhận đều bị từ chối. Nhân viên `DSP` hoặc `SAL` lập một yêu cầu **chứng từ bổ sung xử lý ngoại lệ** (nêu rõ sai sót phát sinh, nội dung đề xuất xử lý, bằng chứng đính kèm hợp lệ nếu cần); yêu cầu tạo ở trạng thái `PENDING` chờ duyệt. `DSP` và `SAL` không thể tự duyệt yêu cầu của chính mình hoặc của người khác (`403`). Quản lý (`MGR`) xem và phê duyệt hoặc từ chối xử lý ngoại lệ kèm ghi chú quyết định -> trạng thái chứng từ cập nhật (`APPROVED`/`REJECTED`), hồ sơ thuê và biên bản giao/nhận gốc vẫn giữ nguyên bất biến (`COMPLETED`), nhật ký kiểm toán (`BR-17`) lưu đủ dấu vết. Tra cứu công khai `PUB-04` trên mã vận hành/đơn hàng cho thấy trạng thái đơn đã hoàn tất và mốc tiến độ an toàn nhưng **không lộ** thông tin biên bản, phụ phí, chứng từ bổ sung hay số dư thanh toán.

**Acceptance Scenarios**:

1. **Given** hồ sơ thuê đã chuyển sang `COMPLETED`, **When** bất kỳ người dùng nào cố gắng mở lại hồ sơ về `RETURNED` hoặc sửa đổi/xóa dữ liệu biên bản bàn giao (`RNT-03`), biên bản nhận lại (`RNT-04`) hoặc thêm ghi chú bổ sung thông thường vào biên bản gốc, **Then** hệ thống từ chối mọi thao tác thay đổi trên hồ sơ đã hoàn tất.
2. **Given** hồ sơ thuê đã chuyển sang `COMPLETED` và phát hiện sai sót hậu kiểm, **When** `DSP` hoặc `SAL` lập yêu cầu **chứng từ bổ sung ngoại lệ** (chọn phân loại sai sót, mô tả nội dung/cách xử lý đề xuất hợp lệ, tùy chọn giá trị tham chiếu và đính kèm tệp bằng chứng `PDF`/`JPG`/`PNG <= 5 MB`), **Then** hệ thống lưu chứng từ bổ sung ở trạng thái `PENDING` chờ `MGR` xử lý, **giữ nguyên trạng thái `COMPLETED` và không sửa đổi dữ liệu gốc**, đồng thời ghi nhật ký kiểm toán (`BR-17`).
3. **Given** một chứng từ bổ sung ngoại lệ đang ở trạng thái `PENDING`, **When** `MGR` thực hiện phê duyệt (`APPROVED`) hoặc từ chối (`REJECTED`) kèm ghi chú quyết định bắt buộc, **Then** hệ thống ghi nhận kết quả phê duyệt ngoại lệ, người duyệt và thời điểm duyệt vào nhật ký kiểm toán (`BR-17`), khóa không cho duyệt lại chứng từ đã xử lý; nếu `DSP`, `SAL`, `WHS`, `FIN` hoặc `ADM` cố duyệt/từ chối thì hệ thống từ chối quyền truy cập (`403`).
4. **Given** người dùng chưa đăng nhập hoặc giữ vai trò ngoài phạm vi nghiệp vụ (`WHS`, `FIN`, `ADM`), **When** truy cập thao tác chốt hoàn tất hồ sơ hoặc lập chứng từ bổ sung, **Then** hệ thống yêu cầu đăng nhập hoặc từ chối (`403`); đồng thời `SAL` và `MGR` chỉ có quyền xem chỉ đọc trên thông tin chốt hoàn tất hồ sơ thuê (ngoài quyền lập ngoại lệ của `SAL` và phê duyệt ngoại lệ của `MGR`).
5. **Given** khách hàng tra cứu mã đơn thuê đã `COMPLETED` qua cổng tra cứu công khai `PUB-04`, **When** hệ thống trả về thông tin tiến độ công khai, **Then** khách hàng thấy trạng thái tổng quát đã hoàn tất và mốc hoàn tất hồ sơ thuê an toàn, nhưng **tuyệt đối không** nhìn thấy chi tiết biên bản giao/nhận, phụ phí nội bộ, chứng từ bổ sung ngoại lệ hay số dư thanh toán chi tiết (`BR-18`).

---

### Edge Cases

- **Hồ sơ thuê vẫn có thể hoàn tất khi đơn hàng đang `UNPAID` hoặc `PARTIALLY_PAID` và có ngày đến hạn đã qua (quá hạn thanh toán)**: Việc chốt `RNT-05` phản ánh việc hoàn thành mặt vận hành & kiểm tra phát sinh chứ không tự động xóa nợ hay ép sang `PAID`; trạng thái thanh toán và cờ quá hạn thanh toán vẫn hoạt động độc lập theo `PAY-01`/`PAY-02`.
- **Trường hợp tất cả phụ phí đều bị `REJECTED` (không có phụ phí `APPROVED`, không còn `PENDING`)**: Hệ thống cho phép hoàn tất hồ sơ thuê về `COMPLETED` bình thường, và khoản phải thu vẫn giữ bằng đúng giá báo giá chốt ban đầu.
- **Trường hợp phát sinh phụ phí mới sau khi đã hoàn tất (`COMPLETED`)**: Theo `SAL-08`, khi đơn hàng đã `COMPLETED`, không thể đề xuất thêm phụ phí thường vào đơn; mọi điều chỉnh phát sinh sau khi đóng hồ sơ phải đi qua **chứng từ bổ sung xử lý ngoại lệ** để `MGR` phê duyệt cách xử lý mà không tự động thay đổi sổ biên bản gốc.
- **Phê duyệt chứng từ bổ sung ngoại lệ dưới tác động đồng thời hoặc lặp lại**: Nếu hai quản lý (`MGR`) cùng duyệt/từ chối một chứng từ bổ sung tại cùng thời điểm, chỉ yêu cầu đầu tiên thành công; yêu cầu còn lại bị từ chối xung đột dữ liệu phiên bản hoặc trả kết quả không ghi đè trạng thái đã chốt.
- **Tệp bằng chứng đính kèm cho chứng từ bổ sung không hợp lệ hoặc chứa nội dung độc hại trong văn bản nhập**: Tệp vượt `5 MB` hoặc sai định dạng `PDF`/`JPG`/`PNG` và nội dung nhập chứa thẻ script (`<script>`, sự kiện inline) bị từ chối xác thực (`NFR-07`, `NFR-12`).
- **Tài khoản `MGR` tạo và tự phê duyệt hoặc tự xử lý chứng từ bổ sung**: Chứng từ bổ sung chỉ do `DSP` hoặc `SAL` lập khi phát hiện sai sót vận hành/thương mại; chỉ `MGR` được phê duyệt hoặc từ chối cách xử lý ngoại lệ để bảo đảm tách biệt trách nhiệm (`segregation of duties`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép nhân viên điều phối (`DSP`) thực hiện thao tác **Hoàn tất hồ sơ thuê** (`RETURNED -> COMPLETED`) đối với một hồ sơ thuê đang tồn tại, và từ chối thao tác nếu người dùng không có vai trò `DSP` (`NFR-01`).
- **FR-002**: Trước khi cho phép chốt hoàn tất, hệ thống PHẢI kiểm tra đồng thời các điều kiện tiên quyết:
  1. Trạng thái hiện tại của hồ sơ thuê là `RETURNED`;
  2. Hồ sơ đã có đầy đủ hai biên bản hợp lệ theo `TPL-RNT-001`: dữ liệu & tối thiểu 1 bằng chứng bàn giao (`RNT-03`) và dữ liệu & tối thiểu 1 bằng chứng nhận lại (`RNT-04`);
  3. Không còn bất kỳ khoản phụ phí nào ở trạng thái `PENDING` thuộc đơn thuê gắn với hồ sơ (theo `SAL-08` & `BR-16`).
- **FR-003**: Khi đủ điều kiện hợp lệ, thao tác hoàn tất PHẢI thực hiện nguyên tử (`NFR-05`): chuyển hồ sơ thuê sang `COMPLETED`; ghi nhận người hoàn tất, thời điểm hoàn tất và ghi chú chốt hoàn tất (tùy chọn); đồng bộ trạng thái chung và trạng thái vận hành của đơn thuê sang `COMPLETED`; tăng phiên bản hồ sơ; và ghi nhận sự kiện hoàn tất vào nhật ký kiểm toán bất biến (`BR-17`).
- **FR-004**: Khi chốt hoàn tất hồ sơ thuê sang `COMPLETED`, hệ thống **TUYỆT ĐỐI KHÔNG** thay đổi số tiền đã thu thực tế, ngày đến hạn thanh toán, trạng thái thanh toán (`UNPAID`, `PARTIALLY_PAID`, `PAID`) hay tự động ép đơn thành `PAID`; các khoản phải thu còn lại vẫn giữ nguyên để phân hệ thanh toán (`PAY-02`) tiếp tục thu tiền trên đơn `COMPLETED`.
- **FR-005**: Hệ thống PHẢI cung cấp cơ chế chống gửi lặp / xử lý đồng thời khi hoàn tất hồ sơ thuê (`NFR-05`): gửi lặp với cùng mã khóa định danh idempotency trả về trạng thái `COMPLETED` hiện có mà không tạo thêm bản ghi kiểm toán dư thừa, và mọi xung đột ghi đồng thời phải được chặn an toàn bằng kiểm soát phiên bản.
- **FR-006**: Trên màn hình và dữ liệu chi tiết hồ sơ thuê, hệ thống PHẢI hiển thị đồng bộ toàn bộ các khoản phụ phí (`SAL-08`) thuộc đơn hàng kèm lý do, số tiền, trạng thái (`PENDING` / `APPROVED` / `REJECTED`), người đề nghị, người/thời điểm/ghi chú quyết định, đồng thời thể hiện rõ nguyên tắc: phụ phí `APPROVED` cộng vào tổng phải thu, phụ phí `REJECTED` không cộng vào phải thu.
- **FR-007**: Trên hồ sơ thuê, hệ thống PHẢI hiển thị khối tổng hợp thanh toán **chỉ đọc (read-only)** gồm giá báo giá chốt, tổng phụ phí đã duyệt, tổng phải thu, đã thu thực tế, còn phải thu, hạn thanh toán và trạng thái thanh toán; nghiêm cấm cung cấp chức năng thu tiền, hoàn tiền, đánh dấu `PAID`, quản lý đặt cọc, đánh giá tín dụng hay hợp đồng dài hạn ngay trên luồng hoàn tất hồ sơ thuê.
- **FR-008**: Một khi hồ sơ thuê đã ở trạng thái `COMPLETED`, hệ thống PHẢI khóa bất biến hoàn toàn:
  1. Không cho phép mở lại hồ sơ về bất kỳ trạng thái trước đó (`RETURNED`, `HANDED_OVER`, `RESERVED`, `UNASSIGNED`);
  2. Không cho phép chỉnh sửa hay xóa biên bản bàn giao (`RNT-03`), biên bản nhận lại (`RNT-04`), dữ liệu chốt hoàn tất, bằng chứng hoặc ghi chú bổ sung biên bản gốc.
- **FR-009**: Đối với hồ sơ thuê đã ở trạng thái `COMPLETED`, hệ thống PHẢI cho phép nhân viên `DSP` hoặc `SAL` lập **chứng từ bổ sung xử lý ngoại lệ** khi phát hiện sai sót sau khi chốt (bao gồm tiêu đề/loại sai sót, mô tả nội dung sai sót & hướng xử lý đề xuất bắt buộc, tệp bằng chứng tùy chọn đúng chuẩn `PDF`/`JPG`/`PNG <= 5 MB` theo `NFR-07`, chống XSS theo `NFR-12`). Chứng từ bổ sung mới luôn ở trạng thái `PENDING` chờ Quản lý phê duyệt và **không** làm thay đổi trạng thái `COMPLETED` hay dữ liệu biên bản gốc.
- **FR-010**: Hệ thống PHẢI cho phép chỉ riêng Quản lý vận hành (`MGR`) thực hiện **phê duyệt (`APPROVED`) hoặc từ chối (`REJECTED`)** đối với chứng từ bổ sung ngoại lệ đang ở trạng thái `PENDING`, bắt buộc kèm ghi chú quyết định hướng xử lý ngoại lệ. Quyết định của `MGR` được lưu bất biến (khóa xử lý lặp lại, kiểm soát đồng thời theo phiên bản), ghi đầy đủ vào nhật ký kiểm toán (`BR-17`) và cho phép xem/tải bằng chứng đính kèm đối với các vai trò nội bộ được cấp quyền xem hồ sơ thuê (`DSP`, `SAL`, `MGR`).
- **FR-011**: Khi hồ sơ thuê đạt `COMPLETED`, hệ thống PHẢI phản ánh an toàn lên cổng tra cứu công khai `PUB-04` (trạng thái hoàn tất và mốc tiến độ hoàn tất hồ sơ), đồng thời cô lập tuyệt đối các thông tin nội bộ gồm biên bản bàn giao/nhận lại, phụ phí, chứng từ bổ sung ngoại lệ, số dư thanh toán và ghi chú nội bộ theo `BR-18`.

### Key Entities *(include if feature involves data)*

- **Hồ sơ thuê xe (Rental Record — giai đoạn Hoàn tất)**: Mở rộng thông tin giai đoạn kết thúc trên một hồ sơ thuê `1-1` với đơn thuê: thời điểm hoàn tất, người hoàn tất (`DSP`), ghi chú kết thúc, khóa chống gửi lặp hoàn tất, chuyển trạng thái `RETURNED -> COMPLETED` và khóa bất biến mọi thông tin trước đó.
- **Chứng từ bổ sung ngoại lệ (Rental Completion Exception Amendment)**: Đại diện cho chứng từ phát sinh sau khi hồ sơ đã `COMPLETED` khi phát hiện sai sót; lưu mã chứng từ duy nhất, liên kết tới hồ sơ thuê đã hoàn tất, phân loại sai sót, mô tả sai sót & hướng xử lý đề xuất, thông tin tệp bằng chứng `NFR-07` tùy chọn, người lập (`DSP`/`SAL`), thời điểm lập, trạng thái phê duyệt (`PENDING` / `APPROVED` / `REJECTED`), người quyết định (`MGR`), thời điểm quyết định, ghi chú chỉ đạo xử lý ngoại lệ của `MGR` và số phiên bản kiểm soát đồng thời.
- **Khoản phụ phí đơn hàng (`SAL-08` — tham chiếu đọc)**: Dữ liệu phát sinh của đơn thuê cho phép hồ sơ thuê xác minh điều kiện không còn `PENDING` khi hoàn tất và hiển thị tác động lên tổng phải thu (`APPROVED` cộng tăng phải thu, `REJECTED` không tăng).
- **Nhật ký kiểm toán hồ sơ thuê (`BR-17`)**: Lưu bất biến các sự kiện `COMPLETED`, `COMPLETION_EXCEPTION_CREATED`, `COMPLETION_EXCEPTION_APPROVED`, `COMPLETION_EXCEPTION_REJECTED` kèm tác nhân, vai trò, thời điểm và tóm tắt thay đổi.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% hồ sơ thuê đáp ứng đủ điều kiện (`RETURNED`, có đủ 2 biên bản giao/nhận kèm bằng chứng, không còn phụ phí `PENDING`) được `DSP` hoàn tất sang `COMPLETED` trong 1 thao tác xác nhận duy nhất, đồng bộ ngay trạng thái `COMPLETED` sang danh sách đơn thuê và cổng tra cứu công khai trong vòng dưới 2 giây.
- **SC-002**: 100% trường hợp cố gắng hoàn tất khi thiếu biên bản bàn giao/nhận lại, sai trạng thái nguồn, hoặc còn phụ phí `PENDING` bị ngăn chặn ngay tại bước xác nhận với thông báo lỗi cụ thể, không xảy ra chuyển trạng thái một phần hay dữ liệu mồ côi.
- **SC-003**: 100% đơn thuê chốt `COMPLETED` khi đang `UNPAID` hoặc `PARTIALLY_PAID` giữ nguyên 100% số tiền đã thu và số dư còn phải thu thực tế (sai số `0` đồng), đảm bảo bộ phận theo dõi thanh toán vẫn thu được phần công nợ còn lại sau khi hồ sơ thuê đã hoàn tất.
- **SC-004**: 100% thao tác mở lại hồ sơ đã `COMPLETED` hoặc sửa/xóa biên bản gốc bị chặn; 100% chứng từ bổ sung ngoại lệ sau hoàn tất tuân thủ quy trình lập (`DSP`/`SAL`) và phê duyệt (`MGR`) cùng nhật ký kiểm toán `BR-17` đầy đủ.
- **SC-005**: 100% kiểm tra bảo mật trên cổng tra cứu công khai `PUB-04` xác nhận không lộ bất kỳ thông tin nội bộ nào về biên bản xe, phụ phí, chứng từ bổ sung ngoại lệ hay số dư thanh toán (`BR-18`).

## Assumptions

- Dữ liệu biên bản bàn giao (`RNT-03`) và biên bản nhận lại (`RNT-04`) cùng các tệp bằng chứng (`NFR-07`) đã được lưu trữ đầy đủ trên phân hệ thuê xe hiện có; RNT-05 sử dụng trực tiếp dữ liệu này để kiểm tra điều kiện đủ hai biên bản trước khi cho phép chốt `COMPLETED`.
- Cơ chế quản lý phụ phí (`SAL-08`) đã sẵn sàng trên đơn dịch vụ cho thuê (`ServiceOrderSurcharge`); việc tạo/duyệt phụ phí tiếp tục thực hiện qua quy trình `SAL-08` trước khi hoàn tất hồ sơ thuê, còn hồ sơ thuê đóng vai trò tổng hợp hiển thị đối soát và thực thi cổng chặn nếu còn khoản `PENDING`.
- Đặt cọc, đánh giá tín dụng khách hàng và hợp đồng thuê dài hạn thuộc hồ sơ thương mại riêng ngoài phạm vi giao diện vận hành RNT-05 theo đúng ranh giới quy định tại `docs/04_Vehicle_Rental.pdf`.
- Chứng từ bổ sung xử lý ngoại lệ sau `COMPLETED` nhằm mục đích ghi nhận minh bạch sai sót hậu kiểm và hướng xử lý được Quản lý vận hành phê duyệt phục vụ đối soát/kiểm toán; chứng từ này không tự động mở lại trạng thái `COMPLETED`, không ghi đè biên bản giao/nhận lịch sử và không thay thế phần mềm kế toán.
- Mọi thao tác đọc thông tin hồ sơ hoàn tất và tải bằng chứng chứng từ bổ sung tuân thủ ma trận quyền đã thống nhất: `DSP` (chốt hoàn tất + lập chứng từ bổ sung + xem), `SAL` (lập chứng từ bổ sung + xem), `MGR` (phê duyệt/từ chối chứng từ bổ sung + xem); các vai trò khác (`WHS`, `FIN`, `ADM`, chưa đăng nhập) không có quyền ghi vào luồng RNT-05.
