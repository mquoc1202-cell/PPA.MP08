# Feature Specification: PAY-04 — Tra cứu công nợ và lịch sử (Receivables & Payment History Lookup)

**Feature Branch**: `036-payment-debt-history-lookup`  
**Created**: 2026-11-29  
**Status**: Draft  
**Input**: User description: "PAY-04 — Tra cứu công nợ và lịch sử theo docs/06_Payment_Tracking.pdf (xác nhận từ yêu cầu tạo module PAY-05 -> chọn PAY-04)" (`docs/06_Payment_Tracking.pdf` — `PAY-04`, `POL-PAY-001`, `SOP-PAY-001`, `TPL-PAY-001`, `FAQ-PAY-001`; `docs/07_Administration_and_Reporting.pdf` — `POL-ADM-002`, `ADM-05`; `docs/00_Overall_SRS.pdf` — `BR-06`, `BR-13`, `BR-14`, `BR-16`, `BR-17`, `BR-18`, §4.3; `docs/08_Acceptance_and_Traceability.pdf` — `NEG-20`, `NEG-21`, `NEG-24`, `E2E-01..03`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Tra cứu công nợ đa chiều, cờ quá hạn chính xác và tổng hợp khớp bộ lọc (Priority: P1)

Là nhân viên Tài chính (`FIN`), Kinh doanh (`SAL`) hoặc Quản lý (`MGR`), tôi muốn tra cứu danh sách công nợ theo khách hàng, loại dịch vụ, trạng thái thanh toán, khoảng ngày đến hạn, cờ quá hạn và mã đơn cùng các con số tổng hợp khớp tuyệt đối trên đúng tập đơn lọc để kịp thời phát hiện các đơn còn tiền hoặc quá hạn cần phối hợp thu hồi.

**Why this priority**: Đây là giá trị cốt lõi (MVP, Priority Must) của PAY-04: giúp đội ngũ tài chính, kinh doanh và quản lý theo dõi đúng từng đơn còn phải thu, phân biệt chính xác quá hạn theo ngày hệ thống và đối chiếu tổng công nợ khớp từng bộ lọc mà không đếm đôi hay tính sai các giao dịch đảo.

**Independent Test**: Tạo nhiều đơn dịch vụ (gồm đơn nhiều dòng phí chốt và nhiều khoản thu/đảo, đơn đúng hạn hôm nay, đơn quá hạn hôm qua còn số dư dương, đơn đã thu đủ `PAID` quá ngày đến hạn, đơn `CANCELLED`) → lọc theo từng tổ hợp (khách hàng, loại dịch vụ, trạng thái thanh toán, khoảng ngày đến hạn, cờ quá hạn, mã đơn) → kiểm tra cờ quá hạn chỉ bật khi đơn chưa hủy, còn số phải thu dương và ngày hiện tại lớn hơn ngày đến hạn (`NEG-20`), đồng thời các tổng phải thu / đã thu / còn lại khớp từng đồng trên toàn tập kết quả lọc.

**Acceptance Scenarios**:

1. **Given** hệ thống có các đơn thuộc cả 3 loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`) thuộc nhiều khách hàng với trạng thái thanh toán và ngày đến hạn khác nhau, **When** `FIN`, `SAL` hoặc `MGR` lọc theo khách hàng, loại dịch vụ, trạng thái thanh toán, khoảng ngày đến hạn (từ ngày / đến ngày), cờ chỉ xem đơn quá hạn, hoặc tìm theo mã đơn, **Then** danh sách trả về đúng các đơn thỏa đồng thời tất cả điều kiện lọc hiện hành.
2. **Given** ngày hiện tại theo múi giờ hệ thống (`Asia/Ho_Chi_Minh`) bằng đúng ngày đến hạn của một đơn `UNPAID`, một đơn đã qua ngày đến hạn nhưng còn số dư dương `PARTIALLY_PAID`, một đơn đã qua ngày đến hạn nhưng đã thu đủ `PAID`, và một đơn đã hủy `CANCELLED`, **When** xem trạng thái quá hạn và lọc theo cờ quá hạn, **Then** CHỈ đơn chưa hủy còn số dư dương có ngày hiện tại lớn hơn ngày đến hạn được gắn cờ quá hạn; đơn đúng ngày đến hạn, đơn `PAID` và đơn `CANCELLED` đều không bị gắn cờ quá hạn (`NEG-20`).
3. **Given** tập đơn khớp bộ lọc chứa đơn có nhiều dòng báo giá chốt, có cả phụ phí `APPROVED` lẫn `PENDING`/`REJECTED`, có giao dịch thu và giao dịch đảo toàn phần (`REVERSAL`), và danh sách phân thành nhiều trang, **When** hệ thống tính khối tổng hợp công nợ (số đơn hiệu lực, số đơn quá hạn, tổng phải thu, tổng đã thu hợp lệ, tổng còn phải thu, tổng còn phải thu quá hạn), **Then** số liệu được tính trên toàn bộ tập đơn thỏa bộ lọc (không giới hạn ở trang đang mở), không đếm đôi một đơn có nhiều dòng phí hoặc giao dịch, không cộng bản ghi đảo như một khoản thu dương mới, và không tính đơn `CANCELLED` vào tổng phải thu / đã thu / còn lại (`POL-ADM-002`).
4. **Given** ví dụ đối chiếu bắt buộc (giá chốt `2.000.000 VND` + phụ phí `APPROVED` `200.000 VND` + phụ phí `PENDING` `100.000 VND`, đã thu `1.000.000 VND` và đảo `1.000.000 VND`), **When** tra cứu công nợ cho đơn này, **Then** hiển thị phải thu `2.200.000 VND`, đã thu `0 VND`, còn lại `2.200.000 VND` và khi từ chối phụ phí chờ tổng vẫn là `2.200.000 VND`.

---

### User Story 2 - Xem chi tiết chuỗi thu/đảo đầy đủ và cập nhật ngày đến hạn có lý do & lịch sử (Priority: P2)

Là nhân viên Kinh doanh (`SAL`) hoặc Tài chính (`FIN`), tôi muốn từ danh sách công nợ mở xem trọn vẹn báo giá chốt, phụ phí, chuỗi thu/đảo của đơn ở chế độ chỉ đọc dữ liệu gốc, đồng thời được phép cập nhật ngày đến hạn cho đơn chưa hủy kèm lý do bắt buộc để gia hạn theo thỏa thuận với khách hàng mà không làm sai lệch lịch vận hành hay che khuất dấu vết quá hạn trước đó.

**Why this priority**: Giúp việc đôn đốc công nợ gắn liền với ngữ cảnh hợp đồng và thực tế thu tiền: nhân viên không cần chuyển nhiều màn hình để kiểm chứng nguồn giá, và việc điều chỉnh hạn thanh toán được minh bạch hóa qua nhật ký kiểm toán thay vì sửa âm thầm.

**Independent Test**: Mở chi tiết từ danh sách công nợ → xác nhận thấy đầy đủ báo giá chốt, phụ phí, chuỗi thu/đảo mà không có bất kỳ thao tác sửa dữ liệu gốc nào từ báo cáo; sau đó dùng `SAL` và `FIN` cập nhật ngày đến hạn mới cho một đơn chưa hủy đang quá hạn kèm lý do hợp lệ → ngày đến hạn mới được áp dụng và tính lại cờ quá hạn theo hạn mới, lịch vận hành của chuyến/lô/hợp đồng thuê không thay đổi, và lịch sử vẫn lưu rõ ngày đến hạn cũ cùng dấu vết đơn đã từng quá hạn trước thời điểm gia hạn.

**Acceptance Scenarios**:

1. **Given** `FIN`, `SAL` hoặc `MGR` mở chi tiết một đơn từ danh sách tra cứu công nợ, **When** xem báo cáo chi tiết đơn, **Then** xem được báo giá chốt kèm từng dòng phí, danh sách phụ phí `APPROVED` và `PENDING`/`REJECTED`, chuỗi giao dịch thu/đảo liên kết hai chiều (`COLLECTION` / `REVERSAL`), và lịch sử thay đổi ngày đến hạn; không có nút hoặc thao tác sửa trực tiếp giá chốt, phụ phí hay số tiền đã ghi sổ trên màn hình báo cáo.
2. **Given** đơn dịch vụ đang ở trạng thái chưa hủy (`CONFIRMED`, `IN_PROGRESS` hoặc `COMPLETED`) và từng ở trạng thái quá hạn với ngày đến hạn cũ `D1`, **When** `SAL` hoặc `FIN` gửi yêu cầu cập nhật ngày đến hạn sang `D2` kèm lý do bắt buộc (từ 3 đến 500 ký tự, an toàn theo `NFR-12`), **Then** hệ thống cập nhật ngày đến hạn thành `D2`, tính lại cờ quá hạn mới tương ứng với `D2`, bảo toàn nguyên vẹn lịch vận hành hiện có của chuyến vận tải / hợp đồng thuê xe / lô kho, và lưu vết kiểm toán (`BR-17`) ghi rõ ngày cũ `D1`, ngày mới `D2`, trạng thái từng quá hạn tại thời điểm thay đổi, người sửa, thời điểm sửa và lý do.
3. **Given** đơn dịch vụ đã ở trạng thái `CANCELLED`, hoặc lý do cập nhật rỗng / quá ngắn / chứa mã kịch bản (`NFR-12`), hoặc người cập nhật dùng phiên dữ liệu cũ khi đơn vừa bị thay đổi đồng thời (`NFR-05`), **When** gửi yêu cầu cập nhật ngày đến hạn, **Then** hệ thống từ chối cập nhật, giữ nguyên ngày đến hạn cũ và giữ nguyên nội dung người dùng vừa nhập trên biểu mẫu để sửa lại.
4. **Given** đã có nhiều lần thay đổi ngày đến hạn trên một đơn, **When** tra cứu lịch sử kiểm toán công nợ của đơn đó, **Then** toàn bộ chuỗi các lần gia hạn/điều chỉnh và trạng thái quá hạn lịch sử tại từng mốc thay đổi vẫn hiển thị đầy đủ, không bị ghi đè hay che mất.

---

### User Story 3 - Phân quyền nghiêm ngặt trên tra cứu/cập nhật hạn và cô lập `PUB-04` (Priority: P3)

Là quản trị kiểm soát nội bộ, tôi cần phân quyền chặt chẽ giữa vai trò xem (`FIN`, `SAL`, `MGR`), vai trò cập nhật ngày đến hạn (`SAL`, `FIN` — không bao gồm `MGR` hay vận hành) và vai trò điều phối/kho (`DSP`, `WHS`, `ADM`, ẩn danh), đồng thời bảo đảm trang tra cứu công khai `PUB-04` tuyệt đối không lộ lịch sử thu/đảo hay lịch sử gia hạn công nợ.

**Why this priority**: Tuân thủ nghiêm ngặt quy tắc phân quyền `NFR-01` / `NEG-21` và quy tắc bảo mật dữ liệu công khai `BR-18` (đặc biệt tách biệt quyền đọc báo cáo của `MGR` với quyền tác nghiệp cập nhật ngày đến hạn của `SAL`/`FIN`).

**Independent Test**: Thử gọi tra cứu danh sách công nợ, lịch sử thay đổi ngày đến hạn và cập nhật ngày đến hạn bằng đủ 7 đối tượng (`FIN`, `SAL`, `MGR`, `DSP`, `WHS`, `ADM`, ẩn danh) và tra cứu công khai `PUB-04`: `FIN`/`SAL`/`MGR` tra cứu danh sách & chi tiết thành công; chỉ `SAL` và `FIN` cập nhật được ngày đến hạn (`MGR`, `DSP`, `WHS`, `ADM` bị từ chối không lộ thông tin đơn); `PUB-04` không hiển thị công nợ, giao dịch thu/đảo hay lý do dời hạn.

**Acceptance Scenarios**:

1. **Given** người dùng là `FIN` hoặc `SAL`, **When** truy cập chức năng tra cứu công nợ và mở cập nhật ngày đến hạn cho đơn chưa hủy, **Then** thực hiện được cả tra cứu và cập nhật ngày đến hạn.
2. **Given** người dùng có vai trò `MGR`, **When** truy cập danh sách công nợ, tổng hợp bộ lọc và chi tiết chuỗi thu/đảo/lịch sử hạn, **Then** xem đầy đủ ở chế độ chỉ đọc; nếu `MGR` cố gửi yêu cầu thay đổi ngày đến hạn thì bị từ chối và giao diện không hiển thị biểu mẫu đổi hạn cho `MGR`.
3. **Given** người dùng có vai trò `DSP`, `WHS`, `ADM` hoặc chưa đăng nhập, **When** truy cập chức năng tra cứu danh sách công nợ, lịch sử giao dịch hoặc cập nhật ngày đến hạn, **Then** bị từ chối truy cập và thông báo lỗi không để lộ mã đơn, tên khách hàng hay số dư công nợ (`NFR-01`, `NEG-21`).
4. **Given** khách hàng tra cứu tiến độ đơn qua `PUB-04` sau khi đơn đã nhiều lần thu/đảo hoặc thay đổi ngày đến hạn, **When** xem kết quả tra cứu công khai, **Then** không thấy bất kỳ thông tin công nợ, khoản thu, bản ghi đảo hay lý do thay đổi ngày đến hạn nào (`BR-18`).

---

### Edge Cases

- Khi lọc công nợ bằng tổ hợp ngày đến hạn bất hợp lệ (ngày bắt đầu lớn hơn ngày kết thúc), hệ thống thông báo lỗi rõ ràng mà không gây sập trang hoặc tính tổng sai lệch.
- Khi đơn đang ở trạng thái `PAID` nhưng có thêm một phụ phí `APPROVED` mới khiến số còn phải thu dương trở lại và ngày hiện tại lớn hơn ngày đến hạn, cờ quá hạn tự động bật lại ngay theo số dư mới.
- Khi ngày đến hạn được cập nhật lùi về quá khứ hoặc giữ nguyên bằng hôm nay: nếu đặt ngày đến hạn bằng đúng ngày hôm nay (`Asia/Ho_Chi_Minh`) và còn số dư dương thì cờ quá hạn là chưa quá hạn; nếu đặt nhỏ hơn ngày hôm nay và còn số dư dương thì cờ quá hạn bật, kèm nhật ký ghi nhận rõ sự thay đổi từ ngày cũ sang ngày mới.
- Khi danh sách phân trang có 25 đơn thỏa bộ lọc (ví dụ 15 đơn ở trang 1 và 10 đơn ở trang 2), tổng hợp công nợ ở phần đầu danh sách vẫn phản ánh tổng của đủ 25 đơn chứ không chỉ 15 đơn ở trang 1 (`ADM-05` / `POL-ADM-002`).
- Khi lọc theo khách hàng bằng chuỗi tìm kiếm hoặc chọn khách hàng cụ thể có snapshot tên khác tên khách hàng hiện tại, hệ thống vẫn đối chiếu chính xác với khách hàng thuộc đơn và bảo toàn snapshot tên tại thời điểm chốt đơn (`BR-05`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cung cấp chức năng tra cứu danh sách công nợ theo đơn cho `FIN`, `SAL` và `MGR` hỗ trợ lọc theo: khách hàng (chọn từ danh sách khách hàng hoặc từ khóa mã/tên), loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`), trạng thái thanh toán (`UNPAID`, `PARTIALLY_PAID`, `PAID`, `NOT_APPLICABLE`), trạng thái đơn (`CONFIRMED`, `IN_PROGRESS`, `COMPLETED`, `CANCELLED`), khoảng ngày đến hạn (`từ ngày` — `đến ngày`), cờ quá hạn (tất cả / chỉ quá hạn / trong hạn), và tìm kiếm theo mã đơn / mã báo giá chốt.
- **FR-002**: Hệ thống PHẢI tính cờ quá hạn thanh toán theo đúng quy tắc: chỉ coi là quá hạn khi đơn chưa ở trạng thái `CANCELLED`, số tiền còn phải thu lớn hơn `0`, và ngày hiện tại theo múi giờ hệ thống (`Asia/Ho_Chi_Minh`) lớn hơn nghiêm ngặt ngày đến hạn. Đúng ngày đến hạn hoặc đơn đã thu đủ (`PAID`) / đã hủy (`CANCELLED`) KHÔNG bị gắn cờ quá hạn (`NEG-20`).
- **FR-003**: Hệ thống PHẢI tính toán khối tổng hợp công nợ (số đơn hiệu lực, số đơn quá hạn, tổng phải thu, tổng đã thu hợp lệ, tổng còn phải thu, tổng còn phải thu quá hạn, đếm theo từng trạng thái thanh toán) trên **toàn bộ tập đơn thỏa điều kiện lọc hiện tại** (bất kể phân trang), ghi kèm thời điểm snapshot theo `Asia/Ho_Chi_Minh`, tuyệt đối không đếm đôi đơn nhiều dòng phí/giao dịch, không cộng bản ghi đảo (`REVERSAL`) như khoản thu dương mới, và không gộp đơn `CANCELLED` vào tổng công nợ hiệu lực.
- **FR-004**: Khi mở chi tiết công nợ một đơn từ danh sách tra cứu, `FIN`, `SAL` và `MGR` PHẢI xem được đầy đủ nguồn xác định phải thu (báo giá chốt, phụ phí `APPROVED` và phụ phí `PENDING`/`REJECTED`), toàn bộ chuỗi giao dịch thu và đảo liên kết hai chiều (`COLLECTION` / `REVERSAL`), cùng lịch sử thay đổi ngày đến hạn; không có chức năng chỉnh sửa trực tiếp giá chốt hay bản ghi đã `POSTED`/`REVERSED` từ báo cáo (`BR-13`, `BR-14`).
- **FR-005**: Hệ thống PHẢI cho phép CHỈ vai trò `SAL` hoặc `FIN` cập nhật ngày đến hạn thanh toán của đơn dịch vụ chưa ở trạng thái `CANCELLED`, với lý do thay đổi bắt buộc (từ 3 đến 500 ký tự, kiểm tra an toàn đầu vào theo `NFR-12`) và kiểm soát đồng thời phiên bản hồ sơ (`NFR-05`).
- **FR-006**: Mỗi lần cập nhật ngày đến hạn thành công PHẢI ghi nhận một bản ghi lịch sử / kiểm toán bất biến (`BR-17`) bao gồm: ngày đến hạn cũ, ngày đến hạn mới, trạng thái từng quá hạn trước khi sửa (ngày cũ nhỏ hơn ngày hiện tại và còn số dư > 0), lý do cập nhật, người thực hiện và thời điểm thực hiện; tuyệt đối KHÔNG sửa lịch vận hành thực tế hay lịch sử công việc vận tải/thuê xe/kho và KHÔNG che khuất hay xóa lịch sử quá hạn trước đó.
- **FR-007**: Hệ thống PHẢI từ chối cập nhật ngày đến hạn khi đơn ở trạng thái `CANCELLED`, khi ngày mới không hợp lệ hoặc trùng lỗi định dạng, khi thiếu hoặc vi phạm lý do (`NFR-12`), hoặc khi xung đột phiên bản đồng thời (`NFR-05`), đồng thời giữ nguyên dữ liệu người dùng đã nhập khi render lại biểu mẫu lỗi.
- **FR-008**: Hệ thống PHẢI kiểm tra phân quyền nghiêm ngặt ở phía máy chủ trước khi truy vấn dữ liệu (`NFR-01`): `FIN`, `SAL`, `MGR` được xem danh sách tổng hợp và lịch sử công nợ; CHỈ `SAL` và `FIN` được cập nhật ngày đến hạn (`MGR` chỉ đọc); `DSP`, `WHS`, `ADM` và người dùng ẩn danh bị từ chối với thông báo không rò rỉ dữ liệu đơn hàng hay công nợ ngoài quyền.
- **FR-009**: Dữ liệu tra cứu công nợ, tổng hợp bộ lọc, chuỗi giao dịch thu/đảo và lịch sử đổi ngày đến hạn tuyệt đối KHÔNG được hiển thị trong tra cứu tiến độ công khai `PUB-04` (`BR-18`).

### Key Entities *(include if feature involves data)*

- **Tổng hợp công nợ theo bộ lọc (Receivable Lookup Summary)**: Snapshot tính toán tại thời điểm xem (gắn mốc thời gian `Asia/Ho_Chi_Minh`) phản ánh chính xác tập đơn thỏa bộ lọc hiện tại gồm số đơn hiệu lực, số đơn quá hạn, tổng phải thu, tổng đã thu hợp lệ, tổng còn phải thu và tổng còn phải thu quá hạn.
- **Hồ sơ công nợ & Hạn thanh toán đơn dịch vụ (Order Receivable & Due Date Record)**: Gắn với đơn dịch vụ chưa hủy/đã hủy, nắm giữ ngày đến hạn hiện hành, cờ quá hạn xác định động theo ngày hiện tại (`Asia/Ho_Chi_Minh`), tổng phải thu, tổng đã thu ròng, số dư còn lại, phiên bản đồng thời và liên kết tới chuỗi thu/đảo.
- **Nhật ký thay đổi hạn thanh toán (Due Date Change Audit Trail)**: Bản ghi kiểm toán bất biến (`BR-17`) cho từng lần điều chỉnh ngày đến hạn trên đơn, lưu ngày đến hạn cũ, ngày đến hạn mới, ghi nhận trạng thái quá hạn tại thời điểm trước điều chỉnh (bảo toàn dấu vết quá hạn trước đó), lý do, người sửa và thời điểm thực hiện.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `100%` trường hợp kiểm thử cờ quá hạn cho kết quả chính xác: đơn đúng ngày đến hạn hiện tại không gắn cờ quá hạn, đơn qua ngày đến hạn còn số dư dương gắn cờ quá hạn ngay, và đơn `PAID` hoặc `CANCELLED` không bao giờ gắn cờ quá hạn (`NEG-20`).
- **SC-002**: `100%` phép lọc theo từng tiêu chí đơn lẻ và tổ hợp (khách hàng, loại dịch vụ, trạng thái thanh toán, khoảng ngày đến hạn, cờ quá hạn, mã đơn) cho kết quả khớp giữa danh sách toàn phần (mọi trang) và các con số tổng hợp trên đầu trang, với `0%` sai lệch do đếm đôi dòng phí/giao dịch hoặc cộng nhầm giao dịch đảo (`POL-ADM-002`).
- **SC-003**: `100%` thao tác cập nhật ngày đến hạn bởi `SAL` hoặc `FIN` trên đơn chưa hủy hoàn tất trong dưới 20 giây, bảo toàn `100%` lịch vận hành thực tế và giữ nguyên `100%` lịch sử ngày cũ lẫn dấu vết đã từng quá hạn trước khi cập nhật (`BR-17`).
- **SC-004**: `100%` yêu cầu cập nhật ngày đến hạn từ `MGR`, `DSP`, `WHS`, `ADM` hoặc ẩn danh, hoặc tra cứu danh sách công nợ từ `DSP`/`WHS`/`ADM`/ẩn danh đều bị chặn không rò rỉ dữ liệu đơn (`NFR-01`); `100%` truy vấn `PUB-04` hoàn toàn cô lập khỏi dữ liệu công nợ và lịch sử hạn thanh toán (`BR-18`).

## Assumptions

- PAY-04 mở rộng và thống nhất trực tiếp trên phân hệ danh sách và chi tiết khoản phải thu của đơn dịch vụ đã khởi tạo ở PAY-01, tích hợp với chuỗi giao dịch `COLLECTION`/`REVERSAL` của PAY-02 và PAY-03.
- Việc cập nhật ngày đến hạn không yêu cầu tách màn hình riêng biệt mà tích hợp ngay tại màn hình chi tiết công nợ đơn dịch vụ (hiển thị biểu mẫu cho `SAL` và `FIN` khi đơn chưa bị `CANCELLED`; `MGR` chỉ xem lịch sử).
- Trong danh sách tra cứu công nợ, bộ lọc khách hàng hỗ trợ chọn khách hàng đã đối chiếu và tìm theo từ khóa mã/tên khách hàng trên snapshot để vừa chính xác theo mã định danh vừa thuận tiện tra cứu nhanh.
- Phần xuất CSV báo cáo công nợ (nếu cần xuất tệp) thuộc phạm vi `ADM-06` (Should); PAY-04 tập trung vào tra cứu trực tuyến, bộ lọc, tổng hợp khớp bộ lọc, chi tiết lịch sử thu/đảo và cập nhật ngày đến hạn có audit.
