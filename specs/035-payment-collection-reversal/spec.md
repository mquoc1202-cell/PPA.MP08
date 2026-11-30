# Feature Specification: PAY-03 — Đảo khoản thu nhập sai (Payment Collection Reversal)

**Feature Branch**: `035-payment-collection-reversal`  
**Created**: 2026-11-29  
**Status**: Draft  
**Input**: User description: "/speckit-specify tạo module PAY-03" (`docs/06_Payment_Tracking.pdf` — `PAY-03`, `POL-PAY-001`, `SOP-PAY-001`, `TPL-PAY-001`, `FAQ-PAY-001`; `docs/00_Overall_SRS.pdf` — `BR-03`, `BR-06`, `BR-13`, `BR-14`, `BR-15`, `BR-16`, `BR-17`, `BR-18`; `docs/08_Acceptance_and_Traceability.pdf` — `NEG-18`, `NEG-19`, `NEG-21`, `NEG-24`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Đảo toàn bộ khoản thu nhập sai và khôi phục số dư đơn (Priority: P1)

Là nhân viên Tài chính (`FIN`), tôi muốn chọn một khoản thu đã ghi nhận hợp lệ (`POSTED`) nhưng bị nhập sai (sai số tiền, nhầm đơn hoặc nhầm chứng từ), nhập lý do đính chính và xác nhận đảo toàn bộ khoản thu đó để số đã thu và số còn phải thu của đơn được khôi phục chính xác mà toàn bộ dấu vết lịch sử vẫn được giữ nguyên vẹn.

**Why this priority**: Đây là năng lực lõi bắt buộc (Priority Must) của PAY-03: vì bản ghi thu tiền đã ghi sổ là bất biến (không được sửa/xóa theo `BR-14`), Tài chính bắt buộc phải có cơ chế đảo toàn phần để sửa sai số dư đúng chuẩn kiểm toán nội bộ mà không mở lại trạng thái vận hành (`BR-06`).

**Independent Test**: Áp dụng trực tiếp ví dụ đối chiếu bắt buộc trên một đơn dịch vụ có tổng phải thu `2.200.000 VND` (giá chốt `2.000.000 VND` + phụ phí `APPROVED` `200.000 VND`) đã ghi thu `1.000.000 VND` (còn `1.200.000 VND`, trạng thái thanh toán `PARTIALLY_PAID`). `FIN` đảo khoản thu `1.000.000 VND` với lý do hợp lệ → bản gốc được giữ nguyên và đánh dấu đã đảo, sinh một bản ghi đảo `1.000.000 VND` liên kết với bản gốc, số đã thu về `0 VND`, số còn phải thu về `2.200.000 VND`, trạng thái thanh toán về `UNPAID`, và nếu đơn đang `COMPLETED` thì trạng thái vận hành vẫn giữ `COMPLETED`.

**Acceptance Scenarios**:

1. **Given** đơn dịch vụ ở trạng thái `CONFIRMED`, `IN_PROGRESS` hoặc `COMPLETED` có tổng phải thu `2.200.000 VND`, đã thu `1.000.000 VND` (bản ghi thu `G1` trạng thái `POSTED`), còn phải thu `1.200.000 VND` (`PARTIALLY_PAID`), **When** nhân viên Tài chính (`FIN`) chọn đảo giao dịch `G1`, nhập lý do đính chính hợp lệ (ví dụ: `"Nhập nhầm số tiền thu từ đơn khác khi đối chiếu sổ phụ"`) và xác nhận, **Then** hệ thống giữ nguyên `G1` không xóa/sửa nội dung gốc, tạo bản ghi đảo toàn phần gắn liên kết hai chiều với `G1`, giảm số đã thu về `0 VND`, khôi phục số còn phải thu lên `2.200.000 VND` và chuyển trạng thái thanh toán sang `UNPAID`.
2. **Given** một đơn dịch vụ đang có hai khoản thu hiệu lực (`600.000 VND` và `400.000 VND` trên tổng phải thu `2.200.000 VND`, trạng thái `PARTIALLY_PAID`), **When** `FIN` đảo một khoản `400.000 VND`, **Then** số đã thu còn `600.000 VND`, số còn phải thu là `1.600.000 VND` và trạng thái thanh toán là `PARTIALLY_PAID`.
3. **Given** một đơn dịch vụ đã kết thúc vận hành (`COMPLETED`) và đã thu đủ (`PAID`), **When** `FIN` đảo một khoản thu nhập sai trên đơn này, **Then** trạng thái thanh toán chuyển về `UNPAID` hoặc `PARTIALLY_PAID` tùy số thu còn lại, nhưng trạng thái đơn và trạng thái vận hành thực tế (`COMPLETED`) vẫn được giữ nguyên (`BR-06`, `NEG-18`).
4. **Given** thao tác đảo thành công, **When** xem chi tiết chuỗi thu/đảo và nhật ký kiểm toán đơn, **Then** hiển thị rõ ràng thông báo nghiệp vụ rằng đây là thao tác sửa sai bản ghi nội bộ, không phát sinh lệnh hoàn tiền tại ngân hàng, cùng đầy đủ người thực hiện, thời điểm đảo, số tiền, lý do đính chính và mã giao dịch gốc liên kết (`BR-17`).

---

### User Story 2 - Đảo toàn phần duy nhất một lần, chống đảo lặp, đảo khoản đảo và đồng thời (Priority: P2)

Là nhân viên Tài chính (`FIN`), tôi cần hệ thống thực thi nguyên tắc mỗi khoản thu gốc chỉ được đảo toàn bộ đúng một lần duy nhất, chặn mọi nỗ lực đảo một phần, đảo bản ghi đảo, đảo lặp nhiều lần hoặc xung đột khi hai người cùng thao tác đảo đồng thời để số dư công nợ không bao giờ bị trừ sai hoặc âm.

**Why this priority**: Ngăn ngừa sai lệch kép trên sổ dư (`NEG-18`) và đảm bảo tính toàn vẹn dữ liệu khi có sự cố mạng hoặc hai phiên Tài chính xử lý cùng một chứng từ.

**Independent Test**: Thực hiện đảo lần hai đối với một khoản thu đã đảo (kể cả qua hai yêu cầu tuần tự hoặc hai luồng song song trên cùng bản ghi gốc) → chỉ một bản ghi đảo hiệu lực được tạo, lần thứ hai bị từ chối rõ ràng và số dư không bị trừ hai lần; thử đảo một bản ghi đảo (`REVERSAL`) → bị từ chối.

**Acceptance Scenarios**:

1. **Given** giao dịch thu gốc `G1` đã được đảo thành công (đã liên kết với bản ghi đảo `D1`), **When** `FIN` hoặc phiên khác gửi yêu cầu đảo `G1` thêm một lần nữa (với thao tác mới), **Then** hệ thống từ chối và nêu rõ giao dịch `G1` đã được đảo bởi `D1` (`NEG-18`).
2. **Given** giao dịch `G1` chưa bị đảo và hai phiên Tài chính cùng nhấn xác nhận đảo `G1` tại cùng thời điểm, **When** hệ thống xử lý đồng thời, **Then** chỉ duy nhất một giao dịch đảo được chấp nhận; thao tác còn lại bị từ chối và số đã thu chỉ giảm đúng một lần bằng giá trị của `G1`.
3. **Given** người dùng nhấn gửi lại đúng cùng một thao tác đảo bị trễ mạng (trùng khóa chống lặp thao tác của lần xác nhận đó), **When** hệ thống tiếp nhận lại yêu cầu, **Then** trả về đúng bản ghi đảo đã tạo trước đó mà không tạo bản ghi thứ hai và không trừ lại số đã thu.
4. **Given** một bản ghi đảo `D1` vừa được tạo, **When** ai đó yêu cầu đảo tiếp chính bản ghi `D1` hoặc yêu cầu chỉ đảo một phần số tiền của một khoản thu gốc, **Then** hệ thống từ chối thực hiện vì chỉ cho phép đảo toàn phần khoản thu gốc chưa từng bị đảo.
5. **Given** một khoản thu đã bị đảo toàn bộ (khiến số đã thu hiệu lực của đơn trở về `0 VND`), **When** Tài chính cần ghi nhận lại khoản thu đúng qua chức năng ghi nhận thu tiền hoặc Quản lý kiểm tra điều kiện hủy đơn trước khi thực hiện vận hành (`BR-15`), **Then** hệ thống cho phép ghi nhận lại số tiền đúng theo số còn phải thu hiện hành và không coi khoản thu đã đảo là khoản thu còn hiệu lực.

---

### User Story 3 - Phân quyền nghiêm ngặt, bất biến lịch sử và cô lập tra cứu công khai (Priority: P3)

Là người quản trị quy trình kiểm soát nội bộ, tôi cần chỉ Tài chính (`FIN`) được quyền đảo khoản thu, `SAL` và `MGR` chỉ được xem lịch sử thu/đảo, các vai trò khác không được truy cập hoặc đọc được thông tin đơn qua thông báo lỗi, bản gốc và bản đảo bất biến mãi mãi, và tra cứu tiến độ công khai (`PUB-04`) tuyệt đối không lộ thông tin thu/đảo.

**Why this priority**: Đáp ứng chuẩn bảo mật vai trò (`NFR-01`, `NEG-21`), bất biến chứng từ (`BR-14`) và tách biệt dữ liệu tài chính khỏi cổng tra cứu công khai (`BR-18`).

**Independent Test**: Thử nghiệm với đầy đủ các vai trò (`FIN`, `SAL`, `MGR`, `DSP`, `WHS`, `ADM`, ẩn danh) và tra cứu công khai `PUB-04`: chỉ `FIN` thực hiện được thao tác đảo; `SAL`/`MGR` chỉ xem; `DSP`/`WHS`/`ADM`/ẩn danh bị chặn trước khi lộ dữ liệu đơn; `PUB-04` không hiển thị giao dịch đảo hoặc lý do đính chính.

**Acceptance Scenarios**:

1. **Given** người dùng có vai trò `SAL`, `MGR`, `DSP`, `WHS`, `ADM` hoặc chưa đăng nhập, **When** người đó gửi yêu cầu đảo một khoản thu (trên giao diện hoặc điểm truy cập trực tiếp), **Then** hệ thống từ chối truy cập (`FIN` only) và thông báo lỗi không để lộ mã đơn, số tiền hay chi tiết giao dịch ngoài quyền (`NFR-01`).
2. **Given** người dùng có vai trò `FIN`, `SAL` hoặc `MGR` mở chi tiết đơn đã phát sinh thu và đảo, **When** xem lịch sử giao dịch, **Then** nhìn thấy đầy đủ cả bản ghi gốc (được đánh dấu đã đảo) và bản ghi đảo đối ứng cùng người đảo, thời gian, số tiền, lý do và liên kết bản ghi nguồn; nút thao tác đảo chỉ hiển thị cho `FIN` trên các bản ghi `POSTED` chưa đảo.
3. **Given** bản ghi thu gốc đã đảo và bản ghi đảo đã được xác nhận, **When** bất kỳ vai trò nào tìm cách sửa nội dung, đổi số tiền hoặc xóa bản ghi gốc hay bản ghi đảo, **Then** hệ thống từ chối hoàn toàn (`BR-14`).
4. **Given** khách hàng tra cứu tiến độ đơn qua `PUB-04` bằng mã và token hợp lệ sau khi đơn đã phát sinh thu và đảo khoản thu, **When** kết quả tra cứu được trả về, **Then** kết quả không hiển thị bất kỳ số tiền thu, bản ghi đảo hay lý do đính chính nội bộ nào (`BR-18`).

---

### Edge Cases

- Khi đơn có duy nhất một khoản thu và khoản thu đó bị đảo thành công, tổng đã thu hợp lệ quay về `0 VND`, nhưng các bằng chứng chứng từ từng đính kèm trên bản ghi gốc vẫn phải được giữ nguyên để phục vụ đối chiếu kiểm toán.
- Khi lý do đảo bỏ trống, chỉ chứa khoảng trắng, ngắn hơn 3 ký tự, dài hơn 500 ký tự hoặc chứa thẻ HTML/kịch bản (`NFR-12`), hệ thống từ chối yêu cầu đảo ngay từ đầu và giữ nguyên giá trị người dùng đã nhập trên biểu mẫu để sửa lại.
- Khi bản ghi thu gốc không tồn tại hoặc mã giao dịch không khớp với đơn đang thao tác (nhưng người gọi là `FIN`), hệ thống từ chối rõ ràng và không làm thay đổi số dư bất kỳ đơn nào.
- Khi đơn đang là `CONFIRMED`, đã giữ xe nhưng chưa thực hiện và khoản thu sai trước đó đã được đảo hết (tổng thu hiệu lực còn lại = `0 VND`), điều kiện kiểm tra "không còn khoản thu hiệu lực" khi hủy đơn (`BR-15`) vẫn phản ánh chính xác trạng thái chưa thu thực tế.
- Trên các báo cáo tổng hợp và danh sách công nợ, bản ghi đảo chỉ đóng vai trò triệt tiêu khoản thu sai chứ không được cộng gộp như một giao dịch thu dương mới (`PAY-04`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép nhân viên Tài chính (`FIN`) đảo một giao dịch thu tiền gốc đang ở trạng thái hiệu lực (`POSTED`) và chưa từng bị đảo, kèm lý do đính chính bắt buộc (từ 3 đến 500 ký tự, được kiểm tra an toàn đầu vào theo `NFR-12`).
- **FR-002**: Mỗi thao tác đảo thành công PHẢI giữ nguyên toàn bộ dữ liệu gốc của giao dịch bị đảo (số tiền, phương thức, tham chiếu, chứng từ, người thu, thời gian thu ban đầu), đồng thời đánh dấu bản gốc đã chuyển sang trạng thái đã bị đảo (`REVERSED`) và ghi nhận thông tin liên kết tới bản ghi đảo.
- **FR-003**: Hệ thống PHẢI tạo một bản ghi giao dịch đảo toàn phần (bất biến) với giá trị bằng đúng toàn bộ số tiền nguyên dương VND của giao dịch gốc, liên kết trực tiếp hai chiều với mã giao dịch thu gốc, và ghi chú rõ bản chất nghiệp vụ: đây là thao tác đính chính sổ sách nội bộ, không phát sinh lệnh hoàn tiền ngân hàng.
- **FR-004**: Hệ thống PHẢI cấm hoàn toàn việc đảo một phần số tiền của giao dịch gốc và cấm việc đảo tiếp một bản ghi đảo (`REVERSAL`).
- **FR-005**: Hệ thống PHẢI đảm bảo mỗi giao dịch thu gốc chỉ có tối đa một bản ghi đảo hiệu lực; mọi nỗ lực đảo lần thứ hai (tuần tự hoặc đồng thời bởi nhiều phiên Tài chính) PHẢI bị chặn và chỉ duy nhất một lần trừ số dư được ghi nhận (`NEG-18`, `NFR-05`).
- **FR-006**: Hệ thống PHẢI hỗ trợ khóa chống gửi lặp thao tác cho yêu cầu đảo để khi gửi lại đúng cùng yêu cầu mạng đó thì trả về bản ghi đảo đã tạo trước đó mà không trừ số dư thêm một lần nữa.
- **FR-007**: Ngay khi đảo thành công, hệ thống PHẢI cập nhật nguyên tử số tiền đã thu hợp lệ giảm đúng bằng số tiền của giao dịch gốc, tính lại số còn phải thu và cập nhật trạng thái thanh toán của đơn về `UNPAID` (nếu đã thu về `0`) hoặc `PARTIALLY_PAID` (nếu vẫn còn giao dịch thu hiệu lực khác). Tổng số đã thu hợp lệ của đơn không bao giờ được âm.
- **FR-008**: Việc đảo khoản thu tuyệt đối KHÔNG được thay đổi hoặc mở lại trạng thái đơn dịch vụ hay trạng thái vận hành thực tế (`CONFIRMED`, `IN_PROGRESS`, `COMPLETED`) theo đúng nguyên tắc độc lập tài chính – vận hành `BR-06`.
- **FR-009**: Hệ thống PHẢI ghi nhận nhật ký kiểm toán (`BR-17`) cho mỗi lần đảo khoản thu gồm tối thiểu: người thực hiện (`FIN`), thời điểm đảo, số tiền, lý do đính chính và mã giao dịch gốc liên kết.
- **FR-010**: Trên giao diện chi tiết khoản phải thu và danh sách lịch sử giao dịch của đơn, `FIN`, `SAL` và `MGR` PHẢI xem được đầy đủ chuỗi giao dịch thu và bản ghi đảo liên kết (trạng thái bản gốc đã đảo, liên kết mã giao dịch nguồn ↔ mã giao dịch đảo, người thực hiện, thời gian, số tiền, lý do), nhưng nút thực hiện đảo CHỈ hiển thị cho `FIN` tại các giao dịch thu gốc chưa đảo.
- **FR-011**: Hệ thống PHẢI thực thi kiểm soát quyền nghiêm ngặt ở phía máy chủ (`NFR-01`): chỉ `FIN` được đảo; `SAL`/`MGR` chỉ đọc; `DSP`/`WHS`/`ADM`/người chưa đăng nhập bị từ chối ở mọi thao tác đọc/đảo giao dịch và mọi thông báo lỗi từ chối quyền không được làm lộ mã đơn, số dư hay dữ liệu giao dịch ngoài phạm vi được phép.
- **FR-012**: Cả giao dịch gốc đã đánh dấu đảo và bản ghi đảo mới tạo PHẢI bất biến hoàn toàn (không thể chỉnh sửa hay xóa theo `BR-14`), và dữ liệu thu/đảo tuyệt đối KHÔNG được xuất hiện trong kết quả tra cứu tiến độ công khai `PUB-04` (`BR-18`).

### Key Entities *(include if feature involves data)*

- **Giao dịch thu tiền & đảo thu (Sổ cái thu & đính chính thanh toán)**: Lưu vết bất biến mọi giao dịch phát sinh gồm giao dịch thu gốc (`COLLECTION` với trạng thái `POSTED` khi hiệu lực hoặc `REVERSED` khi đã bị đảo) và giao dịch đảo toàn phần (`REVERSAL`, luôn ghi nhận hiệu lực bất biến để triệt tiêu giá trị thu của một giao dịch gốc duy nhất), lưu mã giao dịch, liên kết đơn dịch vụ, liên kết tới giao dịch thu gốc (định danh bản gốc và mã giao dịch nguồn), số tiền nguyên dương VND, lý do đảo, khóa chống lặp thao tác đảo, thông tin người và thời điểm thực hiện.
- **Đơn dịch vụ & Tổng hợp phải thu (Hồ sơ công nợ đơn hàng)**: Lưu tổng số tiền đã thu hợp lệ ròng (chỉ tính các khoản thu còn hiệu lực và không bao giờ nhỏ hơn 0), phiên bản kiểm soát đồng thời để đảm bảo cộng/trừ thu và đảo diễn ra nguyên tử, cùng trạng thái thanh toán (`UNPAID` / `PARTIALLY_PAID` / `PAID`) độc lập với trạng thái vận hành (`BR-06`).
- **Nhật ký kiểm toán đơn dịch vụ (Hồ sơ kiểm toán đơn hàng)**: Lưu vết không thể sửa/xóa cho sự kiện đảo khoản thu, liên kết chặt với đơn dịch vụ, mã giao dịch đảo, mã giao dịch gốc, số tiền, lý do đính chính và người thao tác (`BR-17`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `100%` giao dịch đảo khoản thu hợp lệ trên ví dụ đối chiếu (`2.200.000 VND` đã thu `1.000.000 VND`) đưa số đã thu về chính xác `0 VND`, số còn phải thu về `2.200.000 VND` và trạng thái thanh toán về `UNPAID` ngay sau khi xác nhận mà vẫn bảo toàn nguyên vẹn bản ghi thu gốc và bằng chứng đính kèm.
- **SC-002**: `0%` sai lệch khi hai phiên Tài chính đồng thời đảo cùng một giao dịch thu hoặc gửi lặp yêu cầu: mỗi khoản thu gốc có tối đa 1 bản ghi đảo hiệu lực, không bao giờ xảy ra trừ số dư hai lần hoặc tổng đã thu âm.
- **SC-003**: `100%` đơn đang `COMPLETED` khi bị đảo khoản thu vẫn giữ nguyên trạng thái đơn và trạng thái vận hành `COMPLETED` (`BR-06`), đồng thời `100%` bản ghi gốc và bản ghi đảo không thể chỉnh sửa hoặc xóa (`BR-14`).
- **SC-004**: `100%` yêu cầu đảo trái quyền (từ `SAL`, `MGR`, `DSP`, `WHS`, `ADM` hoặc ẩn danh) bị từ chối mà không để lộ dữ liệu đơn hàng; `100%` truy vấn `PUB-04` không chứa thông tin về khoản thu hay bản ghi đảo (`BR-18`).
- **SC-005**: Nhân viên Tài chính hoàn tất tra cứu khoản thu sai, nhập lý do và xác nhận đảo trên một giao dịch trong dưới 30 giây ngay từ màn hình chi tiết khoản phải thu của đơn.

## Assumptions

- PAY-03 mở rộng trực tiếp trên sổ cái giao dịch thu tiền và màn hình chi tiết khoản phải thu của đơn dịch vụ đã xây dựng ở PAY-01 và PAY-02.
- Theo `docs/06_Payment_Tracking.pdf` (`POL-PAY-001` và `TPL-PAY-001`), PAY-03 chỉ là thao tác đính chính sổ sách nội bộ; việc hoàn tiền thực tế qua ngân hàng (nếu có) diễn ra ngoài hệ thống.
- Số tiền đảo bằng đúng 100% số tiền của giao dịch thu gốc bị đảo; nếu khách trả một phần đúng và nhập dư, Tài chính thực hiện đảo toàn phần giao dịch nhập sai rồi dùng PAY-02 ghi nhận lại giao dịch với số tiền đúng.
- Mã giao dịch đảo sử dụng tiền tố phân biệt rõ ràng với giao dịch thu gốc (hoặc định dạng mã kế thừa nhất quán giúp nhân viên nhận diện ngay trong chuỗi thu/đảo) và lưu liên kết hai chiều rõ ràng để chống mọi trường hợp đảo hai lần.
- Sau khi một khoản thu chuyển sang `REVERSED` và một bản ghi đảo tương ứng được ghi nhận, nếu số tiền đã thu hiệu lực của đơn bằng `0 VND` và đơn chưa có thực hiện vận hành, đơn sẽ đáp ứng lại điều kiện "không còn khoản thu hiệu lực" theo `BR-15` (SAL-09).
