# Feature Specification: WHS-02 Lập và xác nhận phiếu nhập kho (Warehouse Inbound Receipt)

**Feature Branch**: `028-warehouse-inbound-receipt`
**Created**: 2026-11-29
**Status**: Draft
**Input**: User description: "/speckit-specify tạo module WHS-02"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Lập phiếu nhập nháp và xác nhận tăng tồn một lần (Priority: P1)

Là nhân viên kho (`WHS`), tôi muốn tạo phiếu nhập hàng ở trạng thái nháp (`DRAFT`) cho một lô hàng đang mở của đơn dịch vụ kho hợp lệ, kiểm tra thông tin thực nhận theo mẫu chứng từ chuẩn (`TPL-WHS-001`) rồi xác nhận sang `POSTED`, để số lượng tồn kho của từng dòng hàng tăng lên đúng một lần và lần nhập đầu tiên tự động ghi nhận lô đã vào lưu kho (`IN_STORAGE`) đồng thời kích hoạt đơn hàng sang `IN_PROGRESS`.

**Why this priority**: Đây là luồng cốt lõi tạo ra tồn kho thực tế cho toàn bộ phân hệ kho trung chuyển (`WHS-02`), làm đầu vào trực tiếp cho việc theo dõi lưu kho, xuất hàng từng phần (`E2E-03`) và khóa quyền hủy đơn trước khi thực hiện (`BR-15`).

**Independent Test**: Có thể kiểm thử độc lập bằng cách đăng nhập vai trò `WHS`, chọn một lô ở trạng thái `WAITING_RECEIPT` thuộc đơn `CONFIRMED`, tạo phiếu nhập `DRAFT` với một hoặc nhiều dòng hàng có số lượng thực nhận nguyên dương, xác minh tồn kho chưa đổi khi còn `DRAFT`, sau đó thực hiện xác nhận `POSTED` và kiểm tra tồn kho tăng đúng bằng số thực nhận, lô chuyển sang `IN_STORAGE`, đơn hàng chuyển sang `IN_PROGRESS`, và xác nhận lặp lại không làm tăng tồn lần hai.

**Acceptance Scenarios**:

1. **Given** đơn dịch vụ kho ở trạng thái hợp lệ (chưa `COMPLETED` và chưa `CANCELLED`) và lô hàng tương ứng đang mở (`WAITING_RECEIPT` hoặc `IN_STORAGE`), **When** nhân viên kho (`WHS`) lập phiếu nhập với ít nhất một dòng hàng thuộc lô đó, số lượng thực nhận là số nguyên dương theo đúng đơn vị đếm của dòng hàng, kèm thời điểm nhận, người giao và tình trạng hàng, **Then** hệ thống lưu phiếu ở trạng thái `DRAFT`, chưa làm thay đổi số lượng tồn kho hiện tại và chưa đổi trạng thái lô/đơn hàng.
2. **Given** một phiếu nhập đang ở trạng thái `DRAFT` thuộc lô đang ở `WAITING_RECEIPT` (lần nhập đầu tiên của lô), **When** nhân viên kho xác nhận phiếu (`POSTED`), **Then** phiếu chuyển sang `POSTED`, tồn kho hiện tại của từng dòng hàng được cộng dồn đúng một lần theo số thực nhận, lô chuyển sang `IN_STORAGE` kèm thời điểm nhập đầu tiên, và đơn hàng liên kết (nếu đang ở `CONFIRMED`) chuyển sang `IN_PROGRESS`.
3. **Given** một phiếu nhập đang ở trạng thái `DRAFT` được xác nhận thành công sang `POSTED`, **When** người dùng hoặc thao tác gửi trùng nhấn xác nhận lại cùng phiếu đó (kể cả hai yêu cầu gửi đồng thời), **Then** hệ thống giữ nguyên kết quả đã hạch toán ban đầu, không cộng tăng tồn kho lần thứ hai và phản hồi rõ ràng rằng phiếu đã được xác nhận.
4. **Given** dữ liệu xác nhận hoặc lập phiếu có ít nhất một lỗi hợp lệ (ví dụ: không có dòng hàng nào, số lượng bằng `0` hoặc số âm/số thập phân, dòng hàng không thuộc lô, đơn/lô đã `COMPLETED` hoặc `CANCELLED`), **When** nhân viên kho gửi yêu cầu lưu hoặc xác nhận, **Then** hệ thống từ chối toàn bộ thao tác và bảo toàn nguyên trạng dữ liệu, không xảy ra tình trạng tạo phiếu dở dang hay cập nhật tồn kho một phần (`NFR-05`).

---

### User Story 2 - Nhập nhiều đợt, xử lý chênh lệch và quản lý nháp trước khi chốt (Priority: P2)

Là nhân viên kho (`WHS`), tôi muốn tiếp tục lập thêm các phiếu nhập cho cùng một lô trong nhiều đợt nhận hàng, ghi nhận số lượng thực nhận khác với số lượng dự kiến ban đầu (thiếu hoặc vượt) kèm lý do chênh lệch và chứng từ minh chứng khi cần, cũng như chỉnh sửa hoặc hủy phiếu khi còn ở trạng thái `DRAFT`, để thực tế vận hành kho được phản ánh chính xác mà không làm sai lệch phạm vi và giá đã chốt với khách hàng.

**Why this priority**: Nghiệp vụ kho trung chuyển thực tế thường nhận hàng theo nhiều xe/nhiều đợt (`E2E-03`) và hay phát sinh sai khác giữa chứng từ đặt chỗ ban đầu với hàng giao thực tế; hệ thống cần ghi nhận trung thực sai khác mà vẫn bảo vệ nguyên tắc không tự sửa giá/phạm vi đơn (`BR-12`) và bất biến chứng từ sau khi `POSTED` (`POL-WHS-002`).

**Independent Test**: Có thể kiểm thử độc lập bằng cách lập phiếu nhập đợt 1 (nhận một phần số dự kiến) rồi lập tiếp phiếu nhập đợt 2 khiến tổng thực nhận bằng hoặc khác số lượng dự kiến; kiểm thử trường hợp thiếu lý do chênh lệch bị từ chối, có lý do kèm tệp bằng chứng (`PDF`/`JPG`/`PNG`) được chấp nhận, đối chiếu số dự kiến và giá chốt đơn vẫn giữ nguyên; kiểm thử sửa và hủy trên phiếu `DRAFT`, đồng thời xác minh phiếu `POSTED` bị khóa sửa/hủy trực tiếp (chỉ được điều chỉnh qua `WHS-05`).

**Acceptance Scenarios**:

1. **Given** một lô đã ở trạng thái `IN_STORAGE` sau đợt nhập đầu tiên, **When** nhân viên kho lập và xác nhận thêm phiếu nhập đợt tiếp theo cho cùng lô, **Then** hệ thống cộng dồn số thực nhận mới vào tổng thực nhận và tồn kho hiện tại của dòng hàng tương ứng mà giữ nguyên trạng thái `IN_STORAGE` của lô.
2. **Given** tổng số thực nhận tích lũy trên một dòng hàng khác với số lượng dự kiến ban đầu (nhận thiếu một phần ở trạng thái chốt hoặc tổng thực nhận vượt số dự kiến), **When** nhân viên kho lập hoặc xác nhận phiếu nhập mà không ghi lý do chênh lệch, **Then** hệ thống từ chối và yêu cầu bổ sung lý do chênh lệch (`BR-12`); **When** nhân viên kho cung cấp lý do chênh lệch (và tùy chọn đính kèm chứng từ minh chứng hợp lệ `PDF`/`JPG`/`PNG` dung lượng tối đa `5 MB` theo `NFR-07`), **Then** hệ thống cho phép xác nhận `POSTED`, lưu tách biệt số lượng dự kiến và tổng số lượng thực nhận, đồng thời không tự động thay đổi phạm vi đơn hàng hay số tiền đã chốt.
3. **Given** một phiếu nhập đang ở trạng thái `DRAFT`, **When** nhân viên kho chỉnh sửa danh sách dòng/số lượng/thông tin giao nhận hoặc thực hiện hủy phiếu (`CANCELLED`), **Then** hệ thống cập nhật thông tin hoặc đánh dấu phiếu là `CANCELLED`, lưu lại dấu vết trong nhật ký kiểm toán và không gây bất kỳ thay đổi nào tới tồn kho.
4. **Given** một phiếu nhập đã ở trạng thái `POSTED` hoặc `CANCELLED`, **When** bất kỳ người dùng nào yêu cầu chỉnh sửa nội dung hoặc hủy trực tiếp phiếu đó, **Then** hệ thống từ chối thao tác và hướng dẫn thực hiện điều chỉnh theo quy trình phiếu điều chỉnh kho (`WHS-05`) đối với phiếu `POSTED`.

---

### User Story 3 - Toàn vẹn dòng hàng, phân quyền vai trò và cách ly thông tin nội bộ (Priority: P3)

Là người quản trị và thành viên liên phòng ban (`WHS`, `SAL`, `MGR`, `DSP`), tôi muốn hệ thống khóa cố định danh tính và đơn vị đếm của dòng hàng sau khi đã phát sinh phiếu nhập xác nhận, ghi nhận đầy đủ lịch sử kiểm toán (`BR-17`), đồng thời áp dụng chặt chẽ quyền truy cập theo vai trò (`NFR-01`) và ẩn toàn bộ chi tiết phiếu nhập nội bộ khỏi màn hình tra cứu công khai (`BR-18`).

**Why this priority**: Đảm bảo tính nhất quán dữ liệu dài hạn (không trộn lẫn đơn vị như `Kiện` và `Pallet`), đáp ứng kiểm soát nội bộ theo `POL-WHS-001`, `SOP-WHS-001 v1.1` và bảo mật thông tin vận hành nhạy cảm khỏi khách truy cập công khai.

**Independent Test**: Kiểm thử độc lập bằng cách: (a) thử sửa mã hàng hoặc đơn vị đếm của dòng hàng sau khi lô đã có ít nhất một phiếu `POSTED` và xác minh bị chặn; (b) đăng nhập lần lượt các tài khoản `SAL`, `MGR`, `DSP`, `FIN`, `ADM` và người dùng chưa đăng nhập để kiểm tra quyền xem vs quyền ghi trên phiếu nhập; (c) tra cứu tiến độ đơn hàng trên kênh công khai (`PUB-04`) để xác nhận trạng thái tổng quát được cập nhật nhưng không rò rỉ số phiếu nhập, người giao, tình trạng hàng hay lý do chênh lệch nội bộ.

**Acceptance Scenarios**:

1. **Given** một dòng hàng của lô đã có ít nhất một phiếu nhập `POSTED`, **When** nhân viên kho cố gắng sửa mã hàng hoặc đơn vị đếm của dòng hàng đó ở thông tin lô (`WHS-01`), **Then** hệ thống chặn thay đổi để bảo toàn đơn vị tính của toàn bộ giao dịch tồn kho đã hạch toán; các đợt nhập mới chỉ được ghi nhận đúng đơn vị đếm đang có của dòng hàng mà không thực hiện quy đổi đơn vị (`FAQ-WHS-001`).
2. **Given** người dùng thuộc vai trò `SAL`, `MGR` hoặc `DSP` đang đăng nhập, **When** truy cập trang chi tiết lô hoặc phiếu nhập trong phạm vi được cấp quyền, **Then** hệ thống chỉ cho phép xem thông tin và ẩn/chặn toàn bộ thao tác lập nháp, sửa, hủy hoặc xác nhận phiếu nhập; **When** tài khoản `FIN`, `ADM` hoặc người dùng chưa đăng nhập thực hiện hành động ghi kho (`NFR-01`), **Then** hệ thống từ chối truy cập.
3. **Given** một phiếu nhập vừa được lập nháp, chỉnh sửa, hủy hoặc xác nhận `POSTED`, **When** kiểm tra lịch sử vận hành lô hàng và tra cứu công khai (`PUB-04`), **Then** nhật ký kiểm toán nội bộ ghi nhận đầy đủ người thao tác, thời điểm và nội dung thay đổi (`BR-17`), còn kênh tra cứu công khai chỉ hiển thị mốc trạng thái tổng quát của đơn/lô mà không tiết lộ mã phiếu nhập, người giao, tình trạng hàng, lý do chênh lệch hay tệp chứng từ nội bộ (`BR-18`).

---

### Edge Cases

- **Đơn hàng hoặc lô chưa đủ điều kiện mở phiếu**: Lô thuộc đơn dịch vụ không phải loại kho, đơn chưa ở trạng thái cho phép thực hiện (ví dụ mới `DRAFT`/`QUOTED`, hoặc đã `COMPLETED`/`CANCELLED`), hoặc chính lô đã `COMPLETED`/`CANCELLED` -> chặn ngay việc lập `DRAFT` mới và chặn xác nhận mọi `DRAFT` còn tồn tại.
- **Lô có sẵn phiếu `DRAFT` chưa xử lý khi đóng lô**: Lô có phiếu nhập ở trạng thái `DRAFT` chưa xác nhận hoặc chưa hủy sẽ hiển thị rõ ràng phiếu nháp đang mở để nhân viên kho hoàn tất trước khi chuyển sang bước đóng lô (`WHS-06`).
- **Tệp chứng từ chênh lệch không hợp lệ**: Tải lên tệp không thuộc định dạng `PDF`, `JPG`, `PNG`, tệp rỗng `0 byte`, tệp giả mạo phần mở rộng (header không khớp định dạng) hoặc vượt quá `5 MB` -> từ chối tệp, trả về thông báo lỗi cụ thể và giữ nguyên giá trị người dùng đã nhập trong biểu mẫu (không xóa trắng form).
- **Trùng hoặc sai dòng hàng trong cùng một phiếu**: Một phiếu nhập gửi lên có dòng hàng thuộc lô khác hoặc số lượng bằng `0`, âm, hoặc không phải số nguyên -> từ chối toàn bộ phiếu, không tạo phiếu hoặc cộng tồn một phần. Nếu người dùng chọn trùng cùng một dòng hàng nhiều lần trong cùng một biểu mẫu phiếu, hệ thống chặn với thông báo yêu cầu gộp thành một dòng duy nhất để tránh nhầm lẫn kiểm đếm.
- **Thời điểm nhận hàng và chuẩn hóa chuỗi nhập**: Chuỗi đầu vào (người giao, tình trạng hàng, ghi chú, lý do chênh lệch) được cắt khoảng trắng dư hai đầu và làm sạch trước khi lưu/hiển thị để phòng chống XSS (`NFR-12`). Thời điểm nhận không được để trống và không hợp lệ về định dạng ngày giờ; không chấp nhận thời điểm nhận ở tương lai vượt quá sai số đồng hồ cho phép (mặc định tối đa `15 phút` so với hiện tại nếu chưa có quy định khác).
- **Xác nhận đồng thời (Concurrent Confirmation)**: Hai phiên trình duyệt cùng nhấn xác nhận một phiếu `DRAFT`, hoặc cùng xác nhận hai phiếu khác nhau trên cùng dòng hàng -> giao dịch xử lý tuần tự an toàn (`NFR-05`); phiếu đã `POSTED` không bao giờ tăng tồn lần hai, còn hai phiếu hợp lệ khác nhau cộng tồn chính xác không bị mất cập nhật (lost update).
- **Ghi đè hoặc xóa tài liệu khi đang tham chiếu mẫu `SOP-WHS-001` / `TPL-WHS-001`**: Chỉ áp dụng quy trình đang `ACTIVE` (`SOP-WHS-001 v1.1`) và biểu mẫu `TPL-WHS-001`; các bản `SUPERSEDED` (như `v1.0`) không được sử dụng trong quy tắc kiểm tra.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001 (Phạm vi khởi tạo phiếu nhập `DRAFT`)**: Hệ thống MUST cho phép người dùng có vai trò `WHS` tạo mới phiếu nhập kho ở trạng thái `DRAFT` cho một lô hàng tồn tại khi cả lô và đơn dịch vụ kho liên kết đều chưa ở trạng thái `COMPLETED` hoặc `CANCELLED` (tối thiểu đơn đã `CONFIRMED` hoặc `IN_PROGRESS` và lô ở `WAITING_RECEIPT` hoặc `IN_STORAGE`).
- **FR-002 (Cấu trúc đầu vào và kiểm tra hợp lệ theo `TPL-WHS-001`)**: Một phiếu nhập kho MUST thu thập đầy đủ: lô hàng áp dụng, thời điểm nhận hàng, thông tin người giao hàng, tình trạng hàng tổng quát khi nhận, ghi chú/lý do chênh lệch và tệp bằng chứng (khi có), cùng ít nhất một dòng chi tiết hàng hóa thuộc đúng lô đó với số lượng thực nhận là số nguyên dương (`>= 1`) theo đúng đơn vị đếm đã khai báo của dòng hàng (không quy đổi đơn vị theo `FAQ-WHS-001`).
- **FR-003 (Chỉnh sửa và hủy phiếu `DRAFT`)**: Hệ thống MUST chỉ cho phép vai trò `WHS` chỉnh sửa thông tin (bao gồm thêm/bớt/cập nhật dòng chi tiết, lý do chênh lệch, chứng từ đính kèm) hoặc hủy sang trạng thái `CANCELLED` khi phiếu nhập đang ở trạng thái `DRAFT`. Mọi phiếu đang `DRAFT` MUST KHÔNG làm thay đổi tồn kho hiện tại, số thực nhận tích lũy hay trạng thái lô/đơn hàng.
- **FR-004 (Xác nhận `POSTED` nguyên tử và đồng bộ trạng thái lần nhập đầu tiên)**: Khi vai trò `WHS` thực hiện xác nhận một phiếu nhập `DRAFT`, hệ thống MUST kiểm tra lại toàn bộ điều kiện hợp lệ (trạng thái đơn/lô, dòng hàng thuộc lô, số lượng nguyên dương, quy tắc lý do chênh lệch) và thực thi trong một giao dịch nguyên tử duy nhất:
  - Chuyển trạng thái phiếu sang `POSTED`, ghi nhận người xác nhận và thời điểm xác nhận.
  - Cộng dồn số lượng thực nhận của từng dòng vào tồn kho hiện tại và tổng số lượng thực nhận tích lũy của dòng hàng đó trên lô đúng một lần.
  - Đánh dấu dòng hàng đã phát sinh giao dịch để khóa thay đổi mã hàng và đơn vị đếm ở màn hình quản lý lô (`WHS-01`).
  - Nếu đây là phiếu nhập `POSTED` đầu tiên của lô (lô đang ở `WAITING_RECEIPT`), chuyển lô sang `IN_STORAGE`, ghi nhận thời điểm nhập đầu tiên và chuyển đơn dịch vụ kho liên kết từ `CONFIRMED` sang `IN_PROGRESS`.
- **FR-005 (Chống xác nhận lặp, đồng thời và cập nhật một phần - `NFR-05`)**: Hệ thống MUST bảo đảm thao tác xác nhận là lũy đẳng về mặt hạch toán tồn kho: việc gửi lại yêu cầu xác nhận trên một phiếu đã `POSTED` (hoặc hai yêu cầu đồng thời trên cùng phiếu) MUST KHÔNG làm tăng tồn kho thêm lần nào nữa. Nếu bất kỳ dòng hoặc điều kiện nào không hợp lệ tại thời điểm lưu hoặc xác nhận, hệ thống MUST hủy bỏ toàn bộ thao tác và không ghi nhận bất kỳ cập nhật một phần nào.
- **FR-006 (Nhập nhiều đợt và kiểm soát chênh lệch - `BR-12`)**: Hệ thống MUST cho phép lập và xác nhận nhiều phiếu nhập nối tiếp nhau trên cùng một lô (không gộp cứng thành một lần duy nhất) để phục vụ nhận hàng nhiều đợt (`E2E-03`). Khi số lượng thực nhận trên một dòng làm tổng thực nhận tích lũy vượt số lượng dự kiến, hoặc khi đánh dấu nhận hàng có sai khác/thiếu hụt so với kế hoạch cần ghi nhận chênh lệch, hệ thống MUST yêu cầu nhập lý do chênh lệch rõ ràng; đồng thời luôn lưu tách biệt số lượng dự kiến ban đầu và tổng thực nhận, tuyệt đối KHÔNG tự động thay đổi phạm vi đơn hàng hoặc giá trị tiền đã chốt.
- **FR-007 (Bằng chứng chênh lệch/chứng từ giao nhận - `NFR-07`)**: Khi nhân viên kho đính kèm tệp bằng chứng chênh lệch hoặc biên bản giao nhận vào phiếu nhập, hệ thống MUST chỉ chấp nhận các định dạng `PDF`, `JPG`, `PNG` có kích thước tối đa `5 MB` và xác thực đúng nội dung định dạng thực tế của tệp; tệp lưu trữ MUST chỉ được truy cập bởi các vai trò nội bộ được cấp quyền xem phiếu nhập.
- **FR-008 (Bất biến sau khi `POSTED` - `POL-WHS-002` & `WHS-05`)**: Sau khi phiếu nhập đã chuyển sang `POSTED` hoặc `CANCELLED`, hệ thống MUST khóa toàn bộ chức năng chỉnh sửa nội dung và hủy trực tiếp trên phiếu đó. Mọi nhu cầu điều chỉnh số liệu tồn kho của phiếu đã `POSTED` MUST được chuyển sang nghiệp vụ lập phiếu điều chỉnh kho (`WHS-05`) chứ không sửa đè lên chứng từ gốc.
- **FR-009 (Mã định danh chứng từ chuẩn hóa)**: Mỗi phiếu nhập khi tạo MUST được cấp một mã phiếu duy nhất dễ nhận diện phục vụ đối soát và kiểm toán (ví dụ theo quy ước mã kho chuẩn thống nhất của hệ thống).
- **FR-010 (Phân quyền chặt chẽ theo vai trò - `NFR-01`)**: Hệ thống MUST thực thi phân quyền như sau:
  - `WHS`: Được tạo `DRAFT`, sửa/hủy `DRAFT`, xác nhận `POSTED`, tải lên/xem bằng chứng và xem danh sách/chi tiết phiếu nhập.
  - `SAL`, `MGR`, `DSP`: Được xem thông tin phiếu nhập gắn với lô/đơn ở chế độ chỉ đọc theo phạm vi dữ liệu được cấp; mọi hành động tạo/sửa/hủy/xác nhận hoặc tải lên chứng từ MUST bị từ chối.
  - `FIN`, `ADM` và người dùng chưa đăng nhập: Không có quyền thực hiện bất kỳ thao tác ghi kho nào; người dùng chưa đăng nhập bị điều hướng về trang đăng nhập, còn tài khoản thiếu quyền bị từ chối truy cập rõ ràng.
- **FR-011 (Nhật ký kiểm toán và an toàn đầu vào - `BR-17`, `NFR-12`)**: Hệ thống MUST ghi nhận nhật ký kiểm toán không thể sửa đổi cho mọi sự kiện quan trọng của phiếu nhập (tạo `DRAFT`, chỉnh sửa `DRAFT`, hủy `CANCELLED`, xác nhận `POSTED`, đồng bộ chuyển lô sang `IN_STORAGE`) kèm tác nhân và thời điểm. Mọi dữ liệu văn bản nhập vào MUST được cắt khoảng trắng dư thừa và hiển thị an toàn chống chèn mã độc (`XSS`).
- **FR-012 (Cách ly thông tin công khai - `BR-18`)**: Khi đơn hàng chuyển trạng thái sang `IN_PROGRESS` hoặc lô sang `IN_STORAGE` do phiếu nhập đầu tiên, các trang tra cứu công khai (`PUB-04`) CHỈ được hiển thị trạng thái tổng quát của đơn/lô; toàn bộ thông tin nội bộ gồm mã phiếu nhập, danh sách chi tiết dòng thực nhận, người giao, tình trạng hàng, lý do chênh lệch và tệp bằng chứng MUST được cô lập khỏi kênh công khai.

### Key Entities *(include if feature involves data)*

- **Phiếu nhập kho (Inbound Receipt Document)**: Chứng từ ghi nhận một đợt nhập hàng vào kho trung chuyển cho một lô hàng xác định; mang trạng thái `DRAFT`, `POSTED` hoặc `CANCELLED`, cùng các thông tin giao nhận (mã phiếu duy nhất, thời điểm nhận, người giao, tình trạng hàng, lý do chênh lệch, ghi chú chung, tài liệu bằng chứng đính kèm, người lập, người xác nhận và thời điểm xác nhận).
- **Dòng chi tiết phiếu nhập (Inbound Receipt Line)**: Hạng mục hàng hóa trong một phiếu nhập, liên kết trực tiếp với đúng một dòng hàng của lô (`WHS-01`), ghi nhận số lượng thực nhận nguyên dương theo đúng đơn vị đếm gốc của dòng hàng đó cùng ghi chú/tình trạng riêng nếu có.
- **Lô hàng kho (Warehouse Lot - liên kết `WHS-01`)**: Thực thể cha của phiếu nhập; cung cấp danh sách dòng hàng hợp lệ, đơn vị đếm chuẩn, số lượng dự kiến và nhận cập nhật chuyển trạng thái `WAITING_RECEIPT -> IN_STORAGE` ở đợt nhập `POSTED` đầu tiên.
- **Dòng hàng trên lô (Warehouse Lot Line - liên kết `WHS-01`)**: Lưu tách biệt số lượng dự kiến (`planned`) với tồn kho thực tế hiện có và tổng số thực nhận tích lũy; ghi dấu đã phát sinh giao dịch khi có phiếu nhập `POSTED` đầu tiên.
- **Nhật ký kiểm toán kho (Warehouse Audit Log)**: Bản ghi lịch sử bất biến lưu vết từng thao tác lập, sửa, hủy, xác nhận phiếu nhập và chuyển trạng thái lô theo quy định `BR-17`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% phiếu nhập ở trạng thái `DRAFT` sau khi khởi tạo hoặc chỉnh sửa giữ nguyên 0 thay đổi đối với tồn kho hiện tại của lô và trạng thái lô/đơn hàng cho đến khi được xác nhận sang `POSTED`.
- **SC-002**: 100% thao tác xác nhận `POSTED` hợp lệ lần đầu trên một lô đồng bộ thành công cả 3 kết quả trong một thao tác duy nhất: cộng chính xác số lượng tồn kho, chuyển lô sang `IN_STORAGE` và chuyển đơn kho `CONFIRMED` sang `IN_PROGRESS`; thời gian xử lý xác nhận một phiếu thông thường dưới `2 giây`.
- **SC-003**: 0% trường hợp xác nhận lặp (double-submit hoặc gửi lại yêu cầu) hoặc hai thao tác xác nhận đồng thời gây tăng tồn kho hai lần hoặc gây sai lệch/mất cập nhật số liệu tồn kho (`NFR-05`).
- **SC-004**: 100% trường hợp có sai lệch số lượng yêu cầu lý do chênh lệch được kiểm soát đầy đủ, luôn bảo toàn nguyên vẹn số lượng dự kiến và tổng tiền đã chốt trên đơn hàng gốc (`BR-12`), và 100% nỗ lực sửa hoặc hủy trực tiếp phiếu đã `POSTED` bị từ chối.
- **SC-005**: 100% truy cập trái vai trò (thao tác ghi từ `SAL`, `MGR`, `DSP`, `FIN`, `ADM` hoặc ẩn danh) bị từ chối; 0% chi tiết chứng từ phiếu nhập nội bộ bị rò rỉ trên kênh tra cứu công khai `PUB-04` (`BR-18`).

## Assumptions

- Mỗi phiếu nhập gắn với một lô hàng duy nhất (đã khởi tạo ở `WHS-01`) và các dòng trên phiếu chỉ chọn từ danh sách dòng hàng đã khai báo trên lô đó ở bước `WHS-01` (nếu có mặt hàng phát sinh mới chưa có trên lô, nhân viên kho hoặc quy trình chuẩn bị lô phải bổ sung dòng hàng vào lô khi lô chưa `COMPLETED`/`CANCELLED` trước khi nhập).
- Quy ước "nhận khác số dự kiến" trong phạm vi `WHS-02`: khi số thực nhận cộng dồn trên một dòng hàng lớn hơn số lượng dự kiến (`over-receipt`) thì bắt buộc có lý do chênh lệch ngay tại thời điểm lập/xác nhận phiếu đó; khi nhân viên kho đánh dấu đợt nhập có phát sinh thiếu hụt/hư hỏng hoặc đóng nhận thiếu so với dự kiến, biểu mẫu cũng yêu cầu lý do chênh lệch (nhằm vẫn cho phép nhận nhiều đợt bình thường mà không ép mọi đợt nhập từng phần hợp lệ đều phải nhập lý do chênh lệch, trừ khi thực tế thiếu/hỏng hoặc vượt dự kiến).
- Phiếu nhập nháp `DRAFT` không giữ chỗ tồn kho; nếu có nhiều phiếu `DRAFT` song song chưa xác nhận, việc kiểm tra cuối cùng về hợp lệ dòng hàng, trạng thái lô/đơn và cộng tồn chỉ chốt tại thời điểm xác nhận `POSTED`.
- Quy trình điều chỉnh giảm tồn hoặc sửa số liệu sai sau khi đã `POSTED` thuộc phạm vi module kế tiếp `WHS-05`; `WHS-02` chỉ chịu trách nhiệm khóa phiếu `POSTED` và liên kết thông tin hướng dẫn/trạng thái sẵn sàng cho `WHS-05`.
- Chỉ sử dụng duy nhất quy trình đang hiệu lực `SOP-WHS-001 v1.1` và bộ mẫu `TPL-WHS-001` theo chính sách kiểm soát tài liệu `POL-WHS-001`.
