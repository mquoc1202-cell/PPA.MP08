# Feature Specification: Ghi nhận thu tiền (PAY-02)

**Feature Branch**: `034-payment-collection-recording`  
**Created**: 2026-11-29  
**Status**: Draft  
**Input**: User description: "tạo module PAY-02"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Nhân viên Tài chính ghi nhận từng lần thu tiền mặt hoặc chuyển khoản theo đơn (Priority: P1)

Nhân viên Tài chính (`FIN`) mở hồ sơ khoản phải thu của một đơn dịch vụ đang còn số phải thu (`CONFIRMED`, `IN_PROGRESS` hoặc `COMPLETED`), nhập số tiền thu nguyên dương Việt Nam Đồng (`VND`), thời điểm thực tế nhận tiền, phương thức thanh toán (`CASH` hoặc `BANK_TRANSFER`), tham chiếu chứng từ (bắt buộc khi là chuyển khoản) cùng ghi chú hoặc tệp bằng chứng đính kèm tùy chọn; hệ thống ghi nhận giao dịch ở trạng thái xác nhận hiệu lực (`POSTED`), cập nhật tức thời tổng đã thu, số còn phải thu và trạng thái thanh toán của đơn (`UNPAID` → `PARTIALLY_PAID` → `PAID`) mà hoàn toàn không làm thay đổi trạng thái vận hành (`BR-06`, `BR-13`).

**Why this priority**: Hiện thực hóa nghiệp vụ cốt lõi thu hồi công nợ thủ công theo từng đợt thanh toán thực tế (`PAY-02`, `POL-PAY-001`, `SOP-PAY-001`), giúp Tài chính và Quản lý nắm bắt chính xác số tiền đã thu và số dư còn phải thu sau mỗi lần thu.

**Independent Test**: Có thể kiểm thử độc lập bằng cách chuẩn bị một đơn dịch vụ có tổng phải thu `2.200.000 đồng` (ví dụ: giá chốt `2.000.000` + phụ phí đã duyệt `200.000`), đăng nhập vai trò `FIN`, ghi nhận lần thu thứ nhất `1.000.000 đồng` bằng `CASH` (kiểm tra trạng thái chuyển `PARTIALLY_PAID`, còn `1.200.000 đồng`, đơn vận hành vẫn giữ nguyên trạng thái), sau đó ghi nhận lần thu thứ hai `1.200.000 đồng` bằng `BANK_TRANSFER` kèm tham chiếu chứng từ (kiểm tra trạng thái chuyển `PAID`, đã thu `2.200.000 đồng`, còn lại `0 đồng`, lưu rõ thông báo bản ghi nội bộ không phải xác nhận ngân hàng).

**Acceptance Scenarios**:

1. **Given** một đơn dịch vụ đang ở trạng thái `CONFIRMED`, `IN_PROGRESS` hoặc `COMPLETED` có tổng phải thu `2.200.000 đồng` và đã thu `0 đồng`, **When** nhân viên Tài chính (`FIN`) ghi nhận khoản thu `1.000.000 đồng` qua phương thức tiền mặt (`CASH`) với thời điểm thực tế hợp lệ, **Then** hệ thống tạo bản ghi giao dịch thu tiền trạng thái `POSTED` mang mã duy nhất, cập nhật tổng đã thu lên `1.000.000 đồng`, số còn phải thu về `1.200.000 đồng`, chuyển trạng thái thanh toán thành `PARTIALLY_PAID`, ghi nhật ký kiểm toán (`BR-17`) và giữ nguyên trạng thái vận hành hiện hành (`BR-06`).
2. **Given** đơn dịch vụ ở trên đang có số còn phải thu `1.200.000 đồng`, **When** `FIN` ghi nhận tiếp khoản thu `1.200.000 đồng` bằng phương thức chuyển khoản (`BANK_TRANSFER`) kèm mã tham chiếu chứng từ hợp lệ và tệp bằng chứng đính kèm tùy chọn, **Then** tổng đã thu đạt `2.200.000 đồng`, số còn phải thu bằng `0 đồng`, trạng thái thanh toán chuyển thành `PAID`, và bản ghi hiển thị rõ thông tin tham chiếu do nhân viên nhập (nội bộ, không thay thế xác nhận tiền qua ngân hàng).
3. **Given** một đơn đang ở trạng thái vận hành chưa hoàn tất (`CONFIRMED` hoặc `IN_PROGRESS`), **When** `FIN` ghi thu đủ toàn bộ số tiền (`PAID`), **Then** đơn chỉ chuyển trạng thái thanh toán sang `PAID`, tuyệt đối không tự động hoàn tất dịch vụ vận tải, thuê xe hay lưu kho (`BR-06`).
4. **Given** `FIN` chọn phương thức `BANK_TRANSFER` nhưng để trống mã tham chiếu chứng từ, hoặc nhập số tiền không phải số nguyên dương (`<= 0`), **When** gửi yêu cầu ghi nhận thu tiền, **Then** hệ thống từ chối giao dịch, yêu cầu bổ sung tham chiếu chứng từ bắt buộc cho chuyển khoản và giữ nguyên dữ liệu người dùng đã nhập trên biểu mẫu (`NFR-12`).

---

### User Story 2 - Chống thu vượt số dư, chống ghi trùng khi đồng thời hoặc gửi lặp và từ chối đơn không đủ điều kiện (Priority: P2)

Hệ thống bảo vệ toàn vẹn công nợ trước các thao tác sai lệch và xung đột đồng thời: từ chối mọi khoản thu vượt quá số còn phải thu tại thời điểm xác nhận; bảo đảm khi hai nhân viên Tài chính cùng ghi nhận thu đồng thời trên một đơn thì không thể tạo tổng đã thu vượt quá tổng phải thu (`NEG-17`, `NFR-05`); tự động trả về giao dịch cũ khi gửi lặp cùng khóa thao tác; chặn ghi mới nếu trùng mã tham chiếu chuyển khoản đã dùng trên cùng đơn và chỉ rõ giao dịch đã có để kiểm tra; đồng thời từ chối thu đối với đơn đã hủy (`CANCELLED`) hoặc đơn đã thu đủ (`PAID`).

**Why this priority**: Ngăn ngừa thu thừa/ghi trùng doanh thu và bảo đảm nguyên tắc không để số dư công nợ bị âm trong môi trường đa người dùng thao tác đồng thời (`BR-13`, `NEG-17`, `NFR-05`).

**Independent Test**: Có thể kiểm thử độc lập bằng cách: (a) thử thu `1.500.000 đồng` khi đơn chỉ còn phải thu `1.200.000 đồng` (bị chặn); (b) chạy hai yêu cầu đồng thời mỗi yêu cầu thu `800.000 đồng` trên đơn còn `1.200.000 đồng` (chỉ một yêu cầu thành công, yêu cầu còn lại bị từ chối vì vượt số còn phải thu); (c) gửi lặp cùng khóa thao tác (trả về đúng một giao dịch); (d) dùng lại cùng mã tham chiếu chuyển khoản trên cùng đơn (bị từ chối kèm mã giao dịch trước đó); (e) thử thu trên đơn `CANCELLED` và đơn đã `PAID` (đều bị từ chối).

**Acceptance Scenarios**:

1. **Given** một đơn còn số phải thu `1.200.000 đồng`, **When** `FIN` thử ghi nhận khoản thu `1.200.001 đồng` trở lên, **Then** hệ thống từ chối giao dịch (`NEG-17`), không tạo bản ghi thu và giữ nguyên tổng đã thu lẫn số dư hiện có.
2. **Given** một đơn còn số phải thu `1.200.000 đồng` và hai phiên `FIN` cùng lúc gửi yêu cầu thu `800.000 đồng` (hoặc hai thao tác đồng thời có tổng vượt `1.200.000 đồng`), **When** hệ thống xử lý đồng thời, **Then** chỉ duy nhất một giao dịch hợp lệ được xác nhận (`POSTED`), còn giao dịch thứ hai bị chặn an toàn với thông báo cập nhật số dư mới nhất để tổng đã thu không bao giờ vượt quá tổng phải thu (`NFR-05`).
3. **Given** nhân viên `FIN` nhấn gửi lặp lại cùng một thao tác thu tiền (cùng khóa chống lặp trên cùng đơn), **When** hệ thống nhận yêu cầu lặp lại, **Then** hệ thống trả về chính bản ghi giao dịch đã được xác nhận trước đó mà không tạo thêm giao dịch thứ hai và không cộng đôi số đã thu (`NFR-05`, `NEG-17`).
4. **Given** trên cùng một đơn đã tồn tại một giao dịch chuyển khoản (`BANK_TRANSFER`) với mã tham chiếu chứng từ `VCB-889900`, **When** `FIN` thử tạo một giao dịch chuyển khoản mới trên chính đơn đó (với khóa thao tác khác) sử dụng lại mã tham chiếu `VCB-889900` (kể cả khác chữ hoa/thường hay khoảng trắng dư), **Then** hệ thống từ chối tạo bản ghi mới và hiển thị rõ mã giao dịch thu tiền đã tồn tại sử dụng tham chiếu đó để nhân viên kiểm tra.
5. **Given** một đơn đang ở trạng thái `CANCELLED` hoặc đã thanh toán đủ (`PAID`, còn phải thu `= 0`), **When** `FIN` thử ghi nhận khoản thu mới, **Then** hệ thống từ chối rõ ràng và không cho phép phát sinh giao dịch thu tiền.

---

### User Story 3 - Bất biến giao dịch đã xác nhận, phân quyền chặt chẽ và bảo mật thông tin lỗi (Priority: P3)

Mỗi giao dịch thu tiền đã xác nhận (`POSTED`) là bất biến hoàn toàn — không ai có thể sửa số tiền, phương thức, tham chiếu hay xóa bỏ bản ghi đó (`BR-14`; mọi đính chính sai sót chỉ được phép thực hiện qua nghiệp vụ đảo khoản thu ở bước sau). Quyền ghi nhận thu tiền chỉ dành riêng cho `FIN`; `MGR` và `SAL` chỉ xem được lịch sử giao dịch thu tiền; `DSP`, `WHS`, `ADM` và người dùng chưa đăng nhập bị từ chối truy cập cũng như không bị rò rỉ dữ liệu đơn hay chi tiết tài chính thông qua nội dung thông báo lỗi (`NFR-01`); kênh tra cứu công khai (`PUB-04`) không bao giờ lộ lịch sử thu tiền (`BR-18`).

**Why this priority**: Bảo đảm tính trung thực của sổ ghi nhận thu tiền nội bộ phục vụ kiểm toán tài chính (`BR-14`, `BR-16`, `BR-17`) và phòng tránh rò rỉ dữ liệu đơn/khách hàng cho vai trò không có thẩm quyền (`NFR-01`, `NEG-21`).

**Independent Test**: Có thể kiểm thử độc lập bằng cách: (a) thử sửa hoặc xóa một giao dịch `POSTED` bằng mọi vai trò (đều bị từ chối); (b) thử ghi nhận thu tiền với vai trò `MGR`, `SAL`, `DSP`, `WHS`, `ADM` và ẩn danh (tất cả bị chặn `403`/`401`); (c) dùng `DSP`/`WHS` gửi yêu cầu ghi thu hoặc truy cập giao dịch kèm mã đơn ngoài quyền hay tham chiếu trùng và kiểm tra thông báo lỗi hoàn toàn không tiết lộ mã đơn, tên khách hàng hay số dư của đơn đó; (d) kiểm tra `MGR`/`SAL` đọc được lịch sử giao dịch thu tiền nhưng `PUB-04` không lộ thông tin thu.

**Acceptance Scenarios**:

1. **Given** một khoản thu tiền đã được ghi nhận ở trạng thái `POSTED`, **When** bất kỳ người dùng nào (`FIN`, `MGR`, `SAL`, `ADM`) tìm cách chỉnh sửa số tiền/ngày thu/tham chiếu hoặc xóa bỏ giao dịch đó, **Then** hệ thống từ chối hoàn toàn (`BR-14`, `BR-16`).
2. **Given** người dùng có vai trò `MGR`, `SAL`, `DSP`, `WHS`, `ADM` hoặc người dùng chưa đăng nhập, **When** gửi yêu cầu ghi nhận thu tiền hoặc truy cập màn hình nhập thu tiền, **Then** hệ thống từ chối truy cập ở tầng máy chủ (`NFR-01`), đồng thời `MGR` và `SAL` vẫn xem được danh sách lịch sử các khoản thu của đơn ở chế độ chỉ đọc.
3. **Given** một người dùng không có quyền tài chính (`DSP`, `WHS`, `ADM` hoặc chưa đăng nhập) cố gắng dò tìm bằng cách truyền mã đơn không thuộc quyền hoặc truyền mã giao dịch/tham chiếu để xem phản hồi lỗi, **When** hệ thống từ chối yêu cầu, **Then** thông báo lỗi trả về là thông báo từ chối quyền chung, tuyệt đối không làm rò rỉ sự tồn tại của đơn, mã giao dịch, số dư hay dữ liệu tài chính của đơn ngoài quyền.
4. **Given** một đơn đã có nhiều giao dịch thu tiền `POSTED` kèm tham chiếu chuyển khoản và bằng chứng đính kèm, **When** khách hàng tra cứu tiến độ đơn qua kênh công khai (`PUB-04`), **Then** kết quả tra cứu công khai không bao giờ hiển thị số tiền đã thu, số lần thu, phương thức thanh toán, mã tham chiếu chuyển khoản hay tệp bằng chứng thu tiền (`BR-18`).

---

### Edge Cases

- **Thời điểm thực tế thu tiền ở tương lai quá xa**: Thời điểm thực tế nhận tiền không được vượt quá thời điểm hiện tại cộng dung sai đồng hồ hệ thống hợp lý (tối đa +15 phút theo múi giờ `Asia/Ho_Chi_Minh`); đồng thời hiển thị và kiểm tra thống nhất theo múi giờ `Asia/Ho_Chi_Minh`.
- **Gửi tham chiếu chuyển khoản chỉ khác chữ hoa/thường hoặc khoảng trắng đầu/cuối trên cùng một đơn**: Hệ thống chuẩn hóa tham chiếu khi kiểm tra trùng trên cùng đơn để ngăn nhân viên lách kiểm tra trùng bằng khoảng trắng hoặc chữ thường (`vcb-001` vs `  VCB-001  `).
- **Hai đơn khác nhau tình cờ có tham chiếu tương tự (ví dụ chuỗi tham chiếu chung ngắn)**: Ràng buộc kiểm tra trùng tham chiếu chuyển khoản được kiểm tra **trên cùng một đơn** theo đúng quy định nghiệp vụ `PAY-02`, tránh chặn nhầm đơn khác nhưng bảo đảm chặt chẽ chống nhập trùng trên cùng một đơn.
- **Đính kèm tệp bằng chứng thu tiền không hợp lệ (`NFR-07`)**: Nếu người dùng đính kèm tệp bằng chứng cho phiếu thu (tùy chọn), chỉ chấp nhận định dạng `PDF`, `JPG`, `PNG` dung lượng tối đa `5 MB` kèm kiểm tra phần đầu tệp; tệp sai định dạng/quá dung lượng bị từ chối mà không tạo giao dịch thu tiền, và chỉ `FIN`, `SAL`, `MGR` được tải tệp bằng chứng này (`NFR-01`).
- **Ghi chú hoặc tham chiếu chứa thẻ `<script>` / HTML nguy hiểm hoặc vượt quá giới hạn ký tự (`NFR-12`)**: Hệ thống từ chối rõ ràng và giữ nguyên phần nhập của người dùng trên biểu mẫu khi trả về lỗi.
- **Đơn phát sinh thêm phụ phí `APPROVED` sau khi đã từng đạt `PAID` trước đó**: Nếu trước đây đơn đã thu đủ `2.000.000` (`PAID`), sau đó được `MGR` phê duyệt thêm phụ phí `200.000` (tổng phải thu tăng lên `2.200.000`, số còn phải thu thành `200.000` và trạng thái trở lại `PARTIALLY_PAID`), thì `FIN` PHẢI tiếp tục ghi nhận được khoản thu bổ sung `200.000 đồng` để hoàn tất lại `PAID`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép duy nhất nhân viên Tài chính (`FIN`) ghi nhận từng lần thu tiền cho một đơn dịch vụ đang ở trạng thái `CONFIRMED`, `IN_PROGRESS` hoặc `COMPLETED` còn số phải thu lớn hơn `0`.
- **FR-002**: Hệ thống PHẢI thu nhận và xác thực đầy đủ các thông tin đầu vào của mỗi giao dịch thu tiền (`TPL-PAY-001`):
  - Mã đơn dịch vụ liên kết;
  - Số tiền thu: số nguyên dương Việt Nam Đồng (`> 0`, `BR-03`);
  - Thời điểm thực tế nhận tiền (không vượt quá hiện tại quá +15 phút, hiển thị theo `Asia/Ho_Chi_Minh`);
  - Phương thức thanh toán: chỉ chấp nhận `CASH` (Tiền mặt) hoặc `BANK_TRANSFER` (Chuyển khoản);
  - Mã tham chiếu chứng từ: tùy chọn đối với `CASH`, **bắt buộc** đối với `BANK_TRANSFER` (khẳng định đây là thông tin tham chiếu nội bộ do nhân viên nhập, không phải xác nhận ngân hàng tự động);
  - Ghi chú tùy chọn và tệp bằng chứng chứng từ tùy chọn (nếu đính kèm phải hợp lệ `PDF`/`JPG`/`PNG` ≤ `5 MB` theo `NFR-07`);
  - Toàn bộ chuỗi văn bản đầu vào phải qua kiểm tra an toàn chống mã độc (`NFR-12`).
- **FR-003**: Hệ thống PHẢI từ chối ghi nhận thu tiền nếu đơn đang ở trạng thái `CANCELLED`, hoặc nếu tổng số tiền còn phải thu hiện tại bằng `0` (bao gồm đơn đã `PAID`), hoặc nếu số tiền nhập vào lớn hơn số còn phải thu tại thời điểm xác nhận (`NEG-17`, `BR-13`).
- **FR-004**: Thao tác xác nhận ghi thu tiền PHẢI được thực thi nguyên tử với cơ chế kiểm soát đồng thời (`NFR-05`):
  - Khóa xử lý ở tầng dữ liệu theo đơn để bảo đảm khi hai nhân viên `FIN` cùng ghi thu đồng thời, tổng tất cả giao dịch `POSTED` hợp lệ không bao giờ vượt quá tổng phải thu của đơn;
  - Hỗ trợ khóa chống gửi lặp thao tác: gửi lại cùng khóa thao tác trên cùng đơn trả về chính bản ghi giao dịch đã tạo mà không cộng đôi số đã thu.
- **FR-005**: Đối với phương thức `BANK_TRANSFER`, hệ thống PHẢI kiểm tra chống trùng mã tham chiếu chứng từ sau chuẩn hóa trên **cùng một đơn**: nếu đã tồn tại giao dịch chuyển khoản sử dụng tham chiếu đó trên cùng đơn, hệ thống PHẢI từ chối tạo bản ghi mới và hiển thị rõ mã giao dịch thu tiền đã có để nhân viên kiểm tra đối chiếu (`PAY-02`).
- **FR-006**: Khi ghi nhận thu tiền thành công, hệ thống PHẢI cập nhật đồng bộ và nguyên tử:
  - Tạo bản ghi thu tiền mang mã định danh duy nhất (vd: `PAY-YYYYMMDD-XXXXXX`) ở trạng thái `POSTED`, gắn thông tin người ghi, thời điểm ghi;
  - Cộng chính xác số tiền vừa thu vào tổng đã thu của đơn, tính lại số còn phải thu (`tổng phải thu - tổng đã thu >= 0`) và cập nhật trạng thái thanh toán (`PARTIALLY_PAID` hoặc `PAID`);
  - Ghi nhật ký kiểm toán bất biến trên đơn dịch vụ (`BR-17`) bao gồm người thực hiện, số tiền, phương thức, mã giao dịch và thay đổi số dư/trạng thái thanh toán;
  - Tuyệt đối không thay đổi trạng thái vận hành của đơn, chuyến hàng, hồ sơ thuê xe hay lô kho (`BR-06`).
- **FR-007**: Các giao dịch thu tiền đã xác nhận (`POSTED`) PHẢI bất biến hoàn toàn (`BR-14`, `BR-16`): không cung cấp chức năng sửa hoặc xóa giao dịch thu đã ghi nhận.
- **FR-008**: Hệ thống PHẢI hiển thị danh sách và lịch sử chi tiết các lần thu tiền ngay trong hồ sơ khoản phải thu của đơn (mã giao dịch, thời điểm thực tế thu, phương thức, tham chiếu chứng từ, ghi chú, trạng thái `POSTED`, người ghi nhận, tệp bằng chứng nếu có) kèm cảnh báo/lưu ý rõ rằng bản ghi nội bộ này không phải là xác nhận tiền qua ngân hàng hay hóa đơn kế toán.
- **FR-009**: Hệ thống PHẢI kiểm soát chặt chẽ phân quyền và rò rỉ thông tin lỗi ở cấp máy chủ (`NFR-01`):
  - Chỉ `FIN` được ghi nhận thu tiền;
  - `FIN`, `SAL` và `MGR` được xem danh sách giao dịch thu tiền và tải tệp bằng chứng thu tiền của đơn;
  - `DSP`, `WHS`, `ADM` và người dùng chưa đăng nhập bị chặn hoàn toàn truy cập danh sách giao dịch thu tiền, tệp bằng chứng và thao tác ghi thu; mọi thông báo lỗi khi từ chối quyền không được tiết lộ dữ liệu của đơn ngoài quyền.
- **FR-010**: Kênh tra cứu công khai (`PUB-04`) tuyệt đối không được trả về thông tin giao dịch thu tiền, số tiền đã thu, phương thức, tham chiếu chuyển khoản hay tệp bằng chứng (`BR-18`).

### Key Entities

- **Giao dịch thu tiền theo đơn**: Bản ghi bất biến ghi nhận một lần thu thực tế từ khách hàng cho một đơn dịch vụ, mang mã duy nhất, trạng thái `POSTED`, số tiền nguyên dương VND, thời điểm thực tế nhận tiền, phương thức (`CASH`/`BANK_TRANSFER`), mã tham chiếu chứng từ, ghi chú, tệp bằng chứng đính kèm tùy chọn, khóa chống lặp và thông tin nhân viên Tài chính xác nhận.
- **Hồ sơ khoản phải thu của đơn (tích hợp từ `PAY-01`)**: Cập nhật lũy kế tổng đã thu từ các giao dịch `POSTED`, số còn phải thu và trạng thái thanh toán (`UNPAID` / `PARTIALLY_PAID` / `PAID`) mà vẫn độc lập với tiến độ vận hành (`BR-06`).
- **Nhật ký kiểm toán thu tiền**: Dòng lịch sử bất biến gắn hồ sơ đơn lưu đầy đủ thay đổi trước/sau khi phát sinh giao dịch thu tiền (`BR-17`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `100%` giao dịch thu hợp lệ (`CASH` và `BANK_TRANSFER` có tham chiếu) cập nhật chính xác lũy kế đã thu, số còn phải thu và chuyển đúng trạng thái `UNPAID -> PARTIALLY_PAID -> PAID` trên ví dụ bắt buộc (`2.200.000` thu `1.000.000` còn `1.200.000`, thu tiếp `1.200.000` còn `0`), với `0` thay đổi trạng thái vận hành (`BR-06`).
- **SC-002**: `100%` kịch bản ngăn ngừa gian lận/sai sót (`NEG-17`: vượt số còn phải thu, ghi thu đồng thời khiến tổng vượt phải thu, gửi lặp khóa thao tác, trùng tham chiếu chuyển khoản trên cùng đơn, thiếu tham chiếu khi chuyển khoản, đơn `CANCELLED` hoặc đã `PAID`) đều bị chặn/xử lý đúng mà không làm âm hay lệch số dư.
- **SC-003**: `100%` giao dịch `POSTED` không thể bị sửa hay xóa từ bất kỳ vai trò nào (`BR-14`).
- **SC-004**: `100%` ma trận phân quyền (`FIN` ghi và đọc; `SAL`/`MGR` chỉ đọc; `DSP`/`WHS`/`ADM`/ẩn danh bị chặn không lộ thông tin đơn ngoài quyền) và cô lập dữ liệu công khai `PUB-04` (`BR-18`) đạt kiểm thử bảo mật.

## Assumptions

- Việc đảo toàn bộ một khoản thu nhập sai (`POSTED -> REVERSED`) là phạm vi của mô-đun **PAY-03** và các ràng buộc schema/trạng thái ở **PAY-02** sẽ được thiết kế sẵn sàng cho liên kết đảo toàn phần ở **PAY-03** (ví dụ: không sửa/xóa bản gốc `POSTED` và hỗ trợ trạng thái `POSTED` rõ ràng).
- Các khoản nghĩa vụ tài chính ngoại lệ trên đơn `CANCELLED` (`PAY-01`) là hồ sơ thỏa thuận tách biệt sau hủy; **PAY-02** tuân thủ nghiêm ngặt quy tắc không ghi thu tiền chuẩn cho đơn `CANCELLED`.
- Giao diện xác nhận thu tiền gắn trực tiếp trong luồng xem chi tiết khoản phải thu của `FIN` tại phân hệ Tài chính, tuân thủ múi giờ `Asia/Ho_Chi_Minh`, kiểm tra bằng chứng theo chuẩn `NFR-07`, khử mã độc `NFR-12` và bảo toàn dữ liệu nhập trên biểu mẫu khi gặp lỗi xác thực.
