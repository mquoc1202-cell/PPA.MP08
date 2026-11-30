# Feature Specification: WHS-03 Lập và xác nhận phiếu xuất từng phần (Warehouse Partial Outbound Release)

**Feature Branch**: `029-warehouse-outbound-release`
**Created**: 2026-11-29
**Status**: Draft
**Input**: User description: "/speckit-specify tạo module cho WHS-03"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Lập phiếu xuất nháp không giữ tồn và xác nhận xuất giảm tồn một lần (Priority: P1)

Là nhân viên kho (`WHS`), tôi muốn lập phiếu xuất hàng ở trạng thái nháp (`DRAFT`) cho một lô hàng đang mở theo mẫu chứng từ chuẩn (`TPL-WHS-001`) trong đó hiển thị rõ tồn kho hiện tại mà chưa trừ hay giữ trước số lượng, sau đó xác nhận sang `POSTED` để giao toàn bộ hoặc từng phần hàng và giảm tồn đúng một lần, đồng thời giữ lô/đơn tiếp tục mở ngay cả khi tồn về `0` cho tới khi chủ động đóng dịch vụ tại `WHS-06`.

**Why this priority**: Đây là luồng xuất kho cốt lõi (`WHS-03`) kết nối trực tiếp với tồn kho đã tạo từ `WHS-02`, cho phép giao từng phần linh hoạt (`E2E-03`) và tính chính xác số hàng còn lại đang lưu kho.

**Independent Test**: Có thể kiểm thử độc lập bằng cách đăng nhập vai trò `WHS`, chọn một lô đang ở `IN_STORAGE` có tồn khả dụng (ví dụ `30 Kiện`), mở màn hình lập phiếu xuất để xác nhận thấy rõ tồn hiện tại (`30`) cùng cảnh báo không giữ chỗ, lập phiếu nháp `DRAFT` xuất `12 Kiện` (xác minh tồn vẫn giữ nguyên `30`), rồi xác nhận `POSTED` (xác minh tồn giảm còn `18 Kiện`, xác nhận lại không trừ thêm lần hai), và tiếp tục xuất hết `18 Kiện` còn lại đưa tồn về `0` mà lô vẫn ở `IN_STORAGE` (sẵn sàng nhập đợt mới `WHS-02` hoặc đóng ở `WHS-06`).

**Acceptance Scenarios**:

1. **Given** lô hàng thuộc đơn kho chưa `COMPLETED`/`CANCELLED` và đang mở tiếp nhận/xuất kho, **When** nhân viên kho (`WHS`) mở màn hình lập hoặc xem phiếu xuất nháp (`DRAFT`), **Then** hệ thống hiển thị số lượng tồn kho hiện tại của từng dòng hàng, ghi chú rõ ràng rằng phiếu nháp `DRAFT` chưa trừ tồn và không giữ trước số lượng, và tồn thực tế sẽ được kiểm tra lại tại thời điểm xác nhận.
2. **Given** nhân viên kho nhập đầy đủ thông tin hợp lệ theo `TPL-WHS-001` (lô hàng, tối thiểu một dòng hàng thuộc lô với số lượng xuất nguyên dương đúng đơn vị đếm của dòng, thời điểm xuất, người nhận, điểm/đơn vị nhận và đơn vận tải liên kết tùy chọn), **When** lưu phiếu ở trạng thái `DRAFT`, **Then** hệ thống lưu phiếu xuất nháp, bảo toàn nguyên vẹn số tồn kho hiện tại trên tất cả các dòng hàng và chưa thay đổi trạng thái lô/đơn.
3. **Given** phiếu xuất `DRAFT` có tất cả các dòng đều nhỏ hơn hoặc bằng tồn kho hiện tại tại thời điểm xác nhận, **When** nhân viên kho xác nhận phiếu (`POSTED`), **Then** hệ thống chuyển phiếu sang `POSTED`, trừ đúng số lượng xuất khỏi tồn hiện tại một lần duy nhất (cập nhật tổng xuất lũy kế và số còn lại), khóa mọi thao tác xác nhận lặp lại (xác nhận lại không giảm tồn lần hai), và lưu đầy đủ dấu vết kiểm toán (`BR-17`).
4. **Given** thao tác xác nhận `POSTED` đưa tồn kho của một hoặc toàn bộ dòng hàng trong lô về `0`, **When** hoàn tất xác nhận xuất, **Then** lô hàng vẫn duy trì trạng thái lưu kho (`IN_STORAGE`), đơn kho liên kết vẫn ở `IN_PROGRESS` (tuyệt đối không tự đóng sang `COMPLETED`), và nhân viên kho vẫn có thể tiếp tục lập phiếu nhập đợt mới (`WHS-02`) cho lô đó cho tới khi chủ động hoàn tất tại `WHS-06`.

---

### User Story 2 - Xử lý xuất cạnh tranh không âm tồn, quản lý nháp và kiểm soát liên kết vận tải (Priority: P2)

Là nhân viên kho (`WHS`), tôi muốn hệ thống bảo vệ tồn kho tuyệt đối không bị âm khi nhiều phiếu xuất cùng xác nhận cạnh tranh trên cùng lượng hàng còn lại, cho phép chỉnh sửa hoặc hủy phiếu khi còn ở `DRAFT` (và giữ nguyên phiếu `DRAFT` kèm hiển thị tồn mới nếu bị từ chối do thiếu tồn), đồng thời kiểm tra điều kiện hợp lệ nếu tôi có gắn đơn vận tải liên kết tùy chọn.

**Why this priority**: Trong vận hành thực tế (`E2E-03`), nhiều xe/lệnh xuất có thể được chuẩn bị song song ở trạng thái `DRAFT` mà không giữ tồn; hệ thống bắt buộc ngăn chặn race-condition (`NFR-05`) làm âm tồn, đảm bảo liên kết vận tải tuân thủ `POL-WHS-001`/`WHS-04` và bảo vệ tính bất biến sau khi `POSTED` (`POL-WHS-002`).

**Independent Test**: Kiểm thử độc lập bằng cách: (a) tạo 2 phiếu xuất `DRAFT` trên cùng 1 dòng hàng đang có tồn `15 Kiện`, mỗi phiếu đề nghị xuất `10 Kiện`; xác nhận đồng thời hoặc tuần tự cả hai phiếu — chỉ 1 phiếu thành công sang `POSTED` (tồn còn `5`), phiếu còn lại bị từ chối an toàn, vẫn giữ nguyên trạng thái `DRAFT` và hiển thị rõ số tồn mới (`5 Kiện`) để chỉnh sửa xuống `<= 5` hoặc hủy; (b) kiểm thử sửa/hủy `DRAFT`, chặn sửa/hủy/sửa liên kết sau `POSTED` (hướng dẫn sang `WHS-05`); (c) kiểm thử gắn đơn vận tải sai khách, đã `CANCELLED`, hoặc không lấy tại kho bị chặn.

**Acceptance Scenarios**:

1. **Given** dòng hàng còn tồn khả dụng hữu hạn và có hai hoặc nhiều phiếu xuất `DRAFT` cùng yêu cầu xuất vượt quá tổng tồn khi gộp lại, **When** các giao dịch xác nhận diễn ra đồng thời hoặc kế tiếp nhau, **Then** hệ thống chỉ cho phép giao dịch còn đủ tồn thực tế được chuyển sang `POSTED` (`NFR-05`); mọi giao dịch thiếu tồn tại thời điểm ghi nhận đều bị từ chối toàn phần (không làm âm tồn và không trừ tồn một phần), giữ nguyên trạng thái `DRAFT` của phiếu bị từ chối và hiển thị số tồn kho mới nhất để nhân viên kho điều chỉnh hoặc hủy.
2. **Given** một phiếu xuất đang ở trạng thái `DRAFT`, **When** nhân viên kho chỉnh sửa thông tin giao nhận/dòng hàng/số lượng hoặc hủy phiếu sang `CANCELLED`, **Then** hệ thống cập nhật hoặc đánh dấu `CANCELLED` với không thay đổi nào lên tồn kho; **When** phiếu đã `POSTED` hoặc `CANCELLED`, **Then** hệ thống khóa toàn bộ thao tác sửa nội dung, thay đổi liên kết vận tải hay hủy trực tiếp, đồng thời hướng dẫn thực hiện điều chỉnh qua nghiệp vụ `WHS-05` đối với phiếu `POSTED`.
3. **Given** nhân viên kho chọn gắn một đơn vận tải liên kết tùy chọn khi lập hoặc cập nhật phiếu xuất `DRAFT`, **When** đơn vận tải đó không cùng khách hàng với lô kho, đã ở trạng thái `CANCELLED`, hoặc không có điểm lấy hàng tại kho (`POL-WHS-001`), **Then** hệ thống từ chối gán liên kết; **When** đơn vận tải hợp lệ, **Then** mỗi phiếu xuất lưu tối đa một đơn vận tải liên kết mà không tự động tạo mới đơn vận tải, tự phân xe hay thay đổi trạng thái chuyến hàng hiện có.

---

### User Story 3 - Toàn vẹn lô–dòng–đơn, phân quyền truy cập và cô lập công khai (Priority: P3)

Là người quản trị và thành viên liên phòng ban (`WHS`, `DSP`, `SAL`, `MGR`), tôi muốn hệ thống kiểm tra chặt chẽ quan hệ hợp lệ giữa lô – dòng hàng – đơn kho trên dữ liệu gửi lên để chống xuất nhầm hàng của khách hàng hoặc lô khác, áp dụng đúng phân quyền vai trò (`NFR-01`) và ẩn toàn bộ chi tiết phiếu xuất nội bộ khỏi kênh tra cứu công khai (`BR-18`).

**Why this priority**: Ngăn ngừa sai sót nghiêm trọng về sở hữu hàng hóa giữa các khách hàng khác nhau trong kho trung chuyển, đồng thời tuân thủ kiểm soát nội bộ `POL-WHS-001` và bảo mật khách hàng (`BR-18`).

**Independent Test**: Kiểm thử độc lập bằng cách: (a) gửi dữ liệu lập hoặc cập nhật phiếu xuất cho Lô A nhưng cố ý truyền mã định danh dòng hàng thuộc Lô B / Khách hàng B và xác minh hệ thống từ chối toàn phần; (b) kiểm thử quyền đọc/ghi với đủ các vai trò `WHS`, `DSP`, `SAL`, `MGR`, `FIN`, `ADM` và người dùng chưa đăng nhập; (c) tra cứu đơn hàng trên kênh công khai (`PUB-04`) sau khi xuất từng phần để chắc chắn không rò rỉ thông tin phiếu xuất, người nhận, điểm nhận hay số tồn nội bộ.

**Acceptance Scenarios**:

1. **Given** một phiếu xuất được gửi lên cho Lô A thuộc Khách hàng A nhưng chứa dòng hàng thuộc Lô B hoặc Khách hàng B, **When** hệ thống tiếp nhận lưu nháp hoặc xác nhận xuất, **Then** hệ thống phát hiện vi phạm quan hệ lô–dòng–đơn, từ chối toàn bộ thao tác và bảo toàn nguyên trạng dữ liệu (`NFR-05`).
2. **Given** tài khoản thuộc vai trò `DSP`, `SAL` hoặc `MGR` truy cập xem thông tin phiếu xuất hoặc liên kết vận tải, **When** xem trong phạm vi quyền được cấp, **Then** chỉ nhìn thấy dữ liệu giao nhận phục vụ đối chiếu (không mở quyền thao tác lập/sửa/hủy/xác nhận phiếu xuất và không mở rộng trái phép toàn bộ dữ liệu khách hàng cho `WHS` nếu ngoài phạm vi); **When** tài khoản `FIN`, `ADM` hoặc ẩn danh thao tác kho (`NFR-01`), **Then** hệ thống từ chối truy cập.
3. **Given** một phiếu xuất được lập, hủy hoặc xác nhận `POSTED`, **When** kiểm tra nhật ký kiểm toán nội bộ và màn hình tra cứu công khai (`PUB-04`), **Then** nhật ký nội bộ ghi đầy đủ tác nhân, thời điểm và thay đổi (`BR-17`), còn kênh tra cứu công khai không tiết lộ mã phiếu xuất, tên người nhận, điểm/đơn vị nhận, số lượng xuất hay ghi chú nội bộ (`BR-18`).

---

### Edge Cases

- **Dữ liệu không hợp lệ hoặc phiếu thiếu dòng hàng**: Phiếu xuất không có dòng hàng nào, có số lượng bằng `0`, số âm hoặc không phải số nguyên, chọn trùng cùng một dòng hàng nhiều lần trong một phiếu, thiếu người nhận/điểm nhận/thời điểm xuất, hoặc thời điểm xuất ở tương lai vượt quá sai số đồng hồ cho phép (mặc định `+15 phút`) -> từ chối toàn phần, giữ nguyên giá trị người dùng đã nhập khi thao tác trên biểu mẫu, không tạo phiếu lỗi hoặc trừ tồn một phần.
- **Lô chưa có hàng hoặc đã đóng/hủy**: Lô đang ở trạng thái `WAITING_RECEIPT` (tồn bằng `0`) hoặc đã `COMPLETED` / `CANCELLED` (hoặc đơn kho liên kết đã `COMPLETED` / `CANCELLED`) -> khi xác nhận `POSTED` trên lô có dòng tồn `0` bị từ chối thiếu tồn; với lô/đơn `COMPLETED` hoặc `CANCELLED` thì chặn ngay từ bước lập nháp `DRAFT` lẫn xác nhận `POSTED`.
- **Nhiều dòng hàng trong cùng một phiếu có 1 dòng không đủ tồn**: Nếu một phiếu xuất gồm 2 dòng (Dòng 1 đủ tồn, Dòng 2 thiếu tồn) -> toàn bộ thao tác xác nhận bị từ chối, không trừ tồn Dòng 1 (`NFR-05` — tính nguyên tử toàn phần), giữ nguyên phiếu ở trạng thái `DRAFT` và hiển thị tồn hiện tại mới nhất của cả hai dòng.
- **Dòng hàng có tồn thay đổi giữa thời điểm lập `DRAFT` và lúc nhấn `POSTED`**: Tồn trên màn hình `DRAFT` có thể đã giảm do một phiếu khác được xác nhận trước đó hoặc điều chỉnh giảm `WHS-05` -> khi người dùng nhấn xác nhận, nếu không còn đủ tồn, giao dịch bị từ chối, giữ `DRAFT` và hiển thị ngay tồn hiện tại mới để cập nhật lại.
- **Chuẩn hóa chuỗi và an toàn đầu vào (`NFR-12`)**: Các chuỗi văn bản (người nhận, điểm/đơn vị nhận, ghi chú, lý do hủy) được cắt khoảng trắng thừa ở hai đầu và loại bỏ/ngăn mã kịch bản độc hại trước khi lưu và hiển thị.
- **Kiểm soát tài liệu áp dụng (`POL-WHS-001`)**: Chỉ áp dụng quy trình đang hiệu lực `SOP-WHS-001 v1.1` và bộ mẫu `TPL-WHS-001`; các phiên bản đã hết hiệu lực không được sử dụng.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001 (Khởi tạo phiếu xuất `DRAFT` không trừ và không giữ tồn)**: Hệ thống MUST cho phép vai trò `WHS` tạo phiếu xuất ở trạng thái `DRAFT` cho một lô hàng đang mở (chưa `COMPLETED` và chưa `CANCELLED`, và đơn kho liên kết chưa `COMPLETED`/`CANCELLED`). Giao diện lập và xem `DRAFT` MUST hiển thị tồn kho hiện tại của từng dòng hàng, đồng thời thông báo rõ ràng rằng phiếu `DRAFT` chưa trừ tồn, không giữ trước số lượng và tồn kho sẽ được kiểm tra lại tại thời điểm xác nhận.
- **FR-002 (Đầu vào chuẩn theo `TPL-WHS-001` & đơn vị đếm `FAQ-WHS-001`)**: Phiếu xuất kho MUST thu thập đầy đủ: lô hàng áp dụng, thời điểm xuất kho, người nhận hàng, điểm/đơn vị nhận hàng, ghi chú tùy chọn, đơn vận tải liên kết tùy chọn, và ít nhất một dòng hàng thuộc đúng lô đó với số lượng xuất là số nguyên dương (`>= 1`) đúng đơn vị đếm gốc của dòng hàng (không quy đổi đơn vị, không chọn trùng một dòng hai lần trong cùng phiếu).
- **FR-003 (Chỉnh sửa & hủy phiếu `DRAFT`)**: Hệ thống MUST chỉ cho phép vai trò `WHS` chỉnh sửa nội dung (thông tin giao nhận, dòng/số lượng xuất, đơn vận tải liên kết) hoặc hủy sang trạng thái `CANCELLED` khi phiếu đang ở trạng thái `DRAFT`, và thao tác trên `DRAFT` tuyệt đối không làm thay đổi tồn kho hiện tại.
- **FR-004 (Kiểm tra quan hệ lô–dòng–đơn - `BR-10`)**: Tại cả thời điểm lập/cập nhật `DRAFT` và thời điểm xác nhận `POSTED`, hệ thống MUST kiểm tra độc lập toàn bộ quan hệ sở hữu lô – dòng hàng – đơn kho từ dữ liệu lưu trữ gốc, từ chối mọi yêu cầu mang dòng hàng thuộc lô hoặc khách hàng khác.
- **FR-005 (Xác nhận `POSTED` nguyên tử, kiểm tra đủ tồn & trừ tồn một lần - `NFR-05`)**: Khi vai trò `WHS` xác nhận một phiếu xuất `DRAFT`:
  - Hệ thống MUST kiểm tra lại đồng thời tại thời điểm ghi nhận rằng tất cả các dòng trên phiếu đều có `số lượng xuất <= tồn kho hiện tại` và lô/đơn chưa `COMPLETED`/`CANCELLED`.
  - Nếu toàn bộ hợp lệ: trong một giao dịch nguyên tử duy nhất, chuyển phiếu sang `POSTED` (ghi nhận người xác nhận, thời điểm xác nhận), trừ đúng `số lượng xuất` khỏi tồn hiện tại (đồng thời cộng vào tổng xuất lũy kế của dòng hàng và ghi dấu đã phát sinh giao dịch), và lưu khóa liên kết vận tải (nếu có).
  - Nếu có bất kỳ dòng nào không đủ tồn hoặc dữ liệu không hợp lệ: hủy bỏ toàn bộ thao tác (tuyệt đối không trừ tồn một phần và không làm tồn âm), giữ nguyên phiếu ở trạng thái `DRAFT`, và trả về thông báo kèm tồn kho mới nhất của các dòng bị ảnh hưởng.
- **FR-006 (Chống xác nhận lặp & xuất cạnh tranh an toàn - `NFR-05`)**: Thao tác xác nhận trên phiếu đã `POSTED` MUST có tính lũy đẳng (không trừ tồn thêm lần thứ hai). Khi nhiều phiếu xuất cùng xác nhận cạnh tranh trên lượng tồn còn lại, hệ thống MUST xử lý tuần tự an toàn để tổng lượng xuất `POSTED` không bao giờ vượt quá tồn khả dụng và không bao giờ tạo ra tồn âm.
- **FR-007 (Không tự kết thúc đơn/lô khi tồn về `0` - `WHS-06`)**: Sau khi xác nhận xuất `POSTED` đưa tồn kho của một dòng hoặc toàn bộ lô về `0`, hệ thống MUST giữ lô ở trạng thái `IN_STORAGE` và đơn kho liên kết ở `IN_PROGRESS`, cho phép tiếp tục lập phiếu nhập đợt tiếp theo (`WHS-02`) cho tới khi nhân viên kho chủ động hoàn tất dịch vụ theo quy trình `WHS-06`.
- **FR-008 (Kiểm soát đơn vận tải liên kết tùy chọn - `WHS-04` / `POL-WHS-001`)**: Khi phiếu xuất `DRAFT` gắn một đơn vận tải liên kết:
  - Đơn vận tải MUST thuộc đúng cùng khách hàng với lô kho, chưa ở trạng thái `CANCELLED`, và phải thuộc luồng vận tải có điểm lấy hàng tương ứng tại kho.
  - Mỗi phiếu xuất gắn tối đa `1` đơn vận tải liên kết; một đơn vận tải có thể được tham chiếu bởi nhiều phiếu xuất của cùng một lô.
  - Việc gắn hoặc xác nhận phiếu xuất trong `WHS-03` MUST KHÔNG tự động tạo đơn vận tải mới, KHÔNG tự phân xe/tài xế và KHÔNG tự làm thay đổi trạng thái chuyến vận tải.
- **FR-009 (Bất biến sau `POSTED` & điều chỉnh qua `WHS-05`)**: Sau khi phiếu xuất đã chuyển sang `POSTED` hoặc `CANCELLED`, hệ thống MUST khóa mọi chức năng chỉnh sửa nội dung, hủy trực tiếp hoặc thay đổi đơn vận tải liên kết trên phiếu đó; mọi điều chỉnh sai sót số lượng đã chốt MUST thực hiện qua quy trình phiếu điều chỉnh `WHS-05` (và `WHS-06` cũng sẽ chặn đóng lô nếu còn phiếu xuất `DRAFT` chưa xử lý).
- **FR-010 (Mã định danh phiếu xuất chuẩn hóa)**: Mỗi phiếu xuất khi tạo MUST được cấp một mã chứng từ duy nhất dễ nhận diện (phân biệt rõ với mã phiếu nhập của `WHS-02`).
- **FR-011 (Phân quyền chặt chẽ theo vai trò - `NFR-01`)**:
  - `WHS`: Được tạo `DRAFT`, sửa/hủy `DRAFT`, xác nhận `POSTED`, xem danh sách/chi tiết phiếu xuất của lô và chỉ nhận dữ liệu cần thiết về đơn vận tải liên kết để đối chiếu (không mở rộng quyền truy cập toàn bộ danh mục/hồ sơ khách hàng ngoài phạm vi lô kho).
  - `DSP`, `SAL`, `MGR`: Được xem phiếu xuất gắn với lô/đơn trong phạm vi dữ liệu được cấp ở chế độ chỉ đọc; mọi hành động lập/sửa/hủy/xác nhận phiếu xuất bị từ chối.
  - `FIN`, `ADM` và người dùng chưa đăng nhập: Bị từ chối mọi thao tác kho; người dùng chưa đăng nhập được điều hướng về trang đăng nhập, tài khoản thiếu quyền bị từ chối truy cập rõ ràng.
- **FR-012 (Nhật ký kiểm toán, an toàn đầu vào & cô lập công khai - `BR-17`, `NFR-12`, `BR-18`)**: Hệ thống MUST ghi nhận nhật ký kiểm toán bất biến cho các sự kiện tạo `DRAFT`, sửa `DRAFT`, hủy `CANCELLED`, xác nhận `POSTED` kèm tác nhân và thời điểm. Chuỗi nhập vào MUST được chuẩn hóa cắt khoảng trắng và phòng chống `XSS` (`NFR-12`). Các kênh tra cứu công khai (`PUB-04`) MUST KHÔNG tiết lộ mã phiếu xuất, người nhận, điểm/đơn vị nhận, số lượng xuất hay tồn kho chi tiết (`BR-18`).

### Key Entities *(include if feature involves data)*

- **Phiếu xuất kho (Outbound Release Document)**: Chứng từ ghi nhận một đợt giao/xuất hàng từng phần hoặc toàn phần từ kho trung chuyển cho một lô hàng xác định; gồm mã phiếu duy nhất, trạng thái (`DRAFT`, `POSTED`, `CANCELLED`), thời điểm xuất, người nhận, điểm/đơn vị nhận, đơn vận tải liên kết tùy chọn (tối đa 1 đơn), ghi chú, lý do hủy, tác nhân và mốc thời gian lập/xác nhận/hủy.
- **Dòng chi tiết phiếu xuất (Outbound Release Line)**: Hạng mục hàng hóa trên phiếu xuất, liên kết với đúng một dòng hàng trong lô (`WHS-01`), ghi nhận số lượng xuất nguyên dương đúng đơn vị đếm gốc của dòng hàng đó cùng ghi chú riêng nếu có.
- **Dòng hàng trên lô (Warehouse Lot Line - liên kết `WHS-01`/`WHS-02`)**: Cập nhật tách biệt tổng số lượng đã xuất lũy kế (`POSTED`) và số tồn kho hiện tại còn lại mà không làm thay đổi số lượng dự kiến hay giá trị đã chốt của đơn hàng (`BR-12`).
- **Đơn vận tải liên kết (Transport Order - tham chiếu tùy chọn)**: Đơn vận tải cùng khách hàng, chưa hủy và lấy hàng tại kho được tham chiếu từ phiếu xuất để đối chiếu giao nhận mà giữ vòng đời trạng thái vận tải độc lập (`WHS-04`).
- **Nhật ký kiểm toán kho (Warehouse Audit Log)**: Bản ghi lịch sử bất biến lưu vết toàn bộ thao tác lập, sửa, hủy và xác nhận xuất kho theo `BR-17`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% phiếu xuất ở trạng thái `DRAFT` không làm thay đổi số lượng tồn kho hiện tại (không giữ trước tồn) và hiển thị đầy đủ tồn hiện tại kèm thông báo kiểm tra lại tồn khi xác nhận.
- **SC-002**: 100% giao dịch xác nhận `POSTED` hợp lệ giảm chính xác tồn kho đúng một lần; 0% trường hợp xác nhận cạnh tranh hoặc xác nhận lặp gây tồn âm, trừ tồn một phần hoặc trừ tồn lần hai (`NFR-05`), và mọi giao dịch thiếu tồn giữ nguyên `DRAFT` kèm tồn kho mới nhất.
- **SC-003**: 100% trường hợp xuất hết tồn về `0` giữ nguyên lô ở `IN_STORAGE` và đơn ở `IN_PROGRESS` cho tới khi `WHS` chủ động hoàn tất tại `WHS-06`, hỗ trợ nhận tiếp đợt mới (`WHS-02`) không gián đoạn; thời gian xử lý xác nhận một phiếu xuất thông thường dưới `2 giây`.
- **SC-004**: 100% nỗ lực xuất dòng hàng thuộc lô/khách hàng khác hoặc liên kết đơn vận tải sai khách/`CANCELLED` bị từ chối; 100% phiếu đã `POSTED` khóa sửa nội dung/liên kết/hủy trực tiếp và hướng dẫn sang `WHS-05`.
- **SC-005**: 100% truy cập trái vai trò bị từ chối (`NFR-01`); 0% thông tin chi tiết phiếu xuất nội bộ bị rò rỉ trên kênh tra cứu công khai `PUB-04` (`BR-18`).

## Assumptions

- Nguồn "đơn vận tải liên kết tùy chọn" trong hệ thống hiện hữu tương ứng với đơn/chuyến vận tải (`FREIGHT`) thuộc cùng khách hàng đang ở trạng thái chưa hủy (`chưa CANCELLED`); tiêu chí "có điểm lấy là kho" được kiểm tra dựa trên thông tin đơn/chuyến lấy hàng từ kho trung chuyển hoặc địa chỉ kho lưu trên hồ sơ đơn vận tải liên kết (không cho phép gắn đơn dịch vụ thuê xe tự lái `RENTAL` hoặc đơn kho `WAREHOUSE` khác).
- Trường hợp lô hàng đã tạo nhưng chưa từng nhập kho (`WAITING_RECEIPT`, tồn bằng `0`): cho phép `WHS` chuẩn bị trước phiếu nháp `DRAFT` (vì `DRAFT` không giữ tồn và hiện tồn = `0`) hoặc chỉ xuất thực tế khi đã có tồn; tại bước xác nhận `POSTED`, mọi dòng đều phải có tồn khả dụng `>= số lượng xuất`, nên phiếu nháp trên lô chưa có tồn sẽ bị chặn khi xác nhận.
- Mỗi phiếu xuất gắn với một lô hàng duy nhất và tối đa một đơn vận tải liên kết; các nhu cầu điều chỉnh giảm/hoàn tồn do ghi nhầm số lượng trên phiếu `POSTED` được xử lý ở module kế tiếp `WHS-05`, còn báo cáo tổng hợp đối chiếu nhập–xuất–tồn và tuổi lưu kho thuộc `WHS-04`.
- Thời điểm xuất kho thực tế không vượt quá thời điểm hiện tại quá `15 phút` sai số đồng hồ (mặc định nhất quán với `WHS-02`).
- Chỉ áp dụng duy nhất quy trình đang hiệu lực `SOP-WHS-001 v1.1` và bộ mẫu `TPL-WHS-001` theo chính sách kiểm soát tài liệu `POL-WHS-001`.
