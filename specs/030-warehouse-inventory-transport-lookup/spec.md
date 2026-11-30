# Feature Specification: WHS-04 Tra cứu tồn và liên kết vận tải (Warehouse Inventory & Transport Linkage Lookup)

**Feature Branch**: `030-warehouse-inventory-transport-lookup`
**Created**: 2026-11-29
**Status**: Draft
**Input**: User description: "/speckit-specify tạo module cho WHS-04"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Tra cứu đa tiêu chí tồn kho theo lô, tổng nhập/xuất/tồn từng dòng và nhật ký chứng từ (Priority: P1)

Là nhân viên kho (`WHS`) hoặc điều phối viên (`DSP`), tôi muốn tra cứu hồ sơ hàng hóa trong kho theo mã lô, khách hàng, khoảng thời gian nhập, trạng thái lô và mã đơn vận tải liên kết, xem tách bạch tổng nhập, tổng xuất và tồn kho hiện tại trên từng dòng hàng cùng nhật ký chứng từ đầy đủ, để nắm chính xác hàng đang lưu và đối chiếu sổ sách nhanh chóng.

**Why this priority**: Đây là bảng điều khiển tra cứu trung tâm (`WHS-04`) hợp nhất số liệu từ chuẩn bị lô (`WHS-01`), nhập nhiều đợt (`WHS-02`) và xuất từng phần (`WHS-03`), giúp `WHS` và `DSP` làm việc trên cùng một nguồn dữ liệu tồn kho và chứng từ chính xác.

**Independent Test**: Có thể kiểm thử độc lập bằng cách có sẵn tối thiểu 2 lô thuộc các khách hàng/trạng thái/ngày nhập khác nhau kèm phiếu nhập (`WHS-02`) và phiếu xuất (`WHS-03` có gắn đơn vận tải); đăng nhập lần lượt `WHS` và `DSP`, mở màn hình tra cứu tồn & đối chiếu, lọc theo từng tiêu chí (mã lô, khách hàng, khoảng ngày nhập đầu, trạng thái, mã đơn vận tải liên kết), kiểm tra kết quả phân trang đúng, bảng dòng hàng hiển thị riêng tổng nhập/xuất/tồn không gộp khác đơn vị đếm (`Kiện` vs `Pallet`), và kiểm tra bảng nhật ký chứng từ hiển thị đủ mọi phiếu nhập/xuất kèm người/thời điểm xác nhận.

**Acceptance Scenarios**:

1. **Given** hệ thống đã có nhiều lô hàng thuộc các khách hàng, khoảng thời gian nhập, trạng thái (`WAITING_RECEIPT`, `IN_STORAGE`, `COMPLETED`, `CANCELLED`) và đơn vận tải liên kết khác nhau, **When** người dùng được cấp quyền (`WHS`, `DSP`, `SAL`, `MGR`) nhập bất kỳ tổ hợp bộ lọc nào (mã lô, khách hàng, khoảng thời gian nhập đầu, trạng thái lô, mã đơn vận tải liên kết), **Then** hệ thống lọc chính xác các lô thỏa mãn tất cả điều kiện và hiển thị danh sách phân trang rõ ràng kèm trạng thái trống thân thiện nếu không có bản ghi phù hợp (`NFR-06`).
2. **Given** người dùng mở hồ sơ đối chiếu tồn của một lô hàng cụ thể, **When** xem bảng chi tiết dòng hàng và tổng hợp theo đơn vị, **Then** từng dòng hàng hiển thị tách bạch `số lượng dự kiến`, `tổng đã nhập (POSTED)`, `tổng đã xuất (POSTED)` và `tồn kho hiện tại`; tổng hợp theo lô được nhóm riêng cho từng đơn vị đếm (tuyệt đối không cộng gộp `Kiện` với `Pallet` theo `FAQ-WHS-001`).
3. **Given** một lô hàng đã phát sinh phiếu nhập (`WHS-02`) và phiếu xuất (`WHS-03`) ở các trạng thái `DRAFT`, `POSTED` hoặc `CANCELLED`, **When** người dùng xem nhật ký chứng từ của lô, **Then** hệ thống hiển thị toàn bộ danh sách chứng từ nhập/xuất sắp xếp theo thời gian kèm mã phiếu, loại phiếu, trạng thái, thời điểm giao nhận, đơn vận tải liên kết (nếu có) và lịch sử kiểm toán thao tác (`BR-17`).

---

### User Story 2 - Tuổi lưu kho của lô có tồn và đối chiếu giao nhận độc lập với vận tải (Priority: P2)

Là nhân viên kho (`WHS`) hoặc điều phối viên (`DSP`), tôi muốn xem ngày nhập đầu tiên và số ngày lịch đã lưu kho tính tới hiện tại cho các lô đang còn tồn, đồng thời đối chiếu các phiếu xuất kho gắn với đơn vận tải liên kết để phối hợp nhận/giao hàng mà vẫn bảo đảm hai bộ phận kiểm tra độc lập và không tự ý thay đổi trạng thái chuyến.

**Why this priority**: Phục vụ trực tiếp chuỗi phối hợp nghiệp vụ `E2E-03` ("Kho nhập nhiều lần xuất từng phần và nối vận tải"), ngăn hiểu nhầm tuổi lô là tuổi từng kiện hàng hoặc cách tính phí FIFO (`POL-WHS-001`, `FAQ-WHS-001`), và giữ ranh giới chặt chẽ giữa xác nhận xuất kho (`WHS`) với xác nhận nhận hàng vận tải (`DSP`).

**Independent Test**: Có thể kiểm thử độc lập bằng cách: (a) kiểm tra một lô đang có tồn (`stock > 0`) có ngày nhập đầu tiên cách hiện tại `N` ngày lịch xác minh hiển thị đúng `ngày nhập đầu` và `N ngày lịch` kèm dòng giải thích rõ *"Đây là tuổi lưu kho của lô, không phải tuổi từng kiện và không phải cơ sở tự tính phí FIFO"*, còn lô chưa nhập hoặc tồn đã về `0` không tính tuổi lưu đang tồn; (b) kiểm tra một đơn vận tải (`FREIGHT`) hợp lệ được liên kết bởi `2` phiếu xuất khác nhau của cùng 1 lô; xác nhận khi `WHS` xác nhận xuất kho `POSTED` thì trạng thái chuyến vận tải (`UNASSIGNED`/`ASSIGNED`/`IN_TRANSIT`) vẫn giữ nguyên cho tới khi `DSP` thực hiện xác nhận nhận hàng độc lập (`TRN-03`), và liên kết vận tải trên phiếu xuất `POSTED` không thể sửa đổi.

**Acceptance Scenarios**:

1. **Given** một lô hàng đang có tồn kho thực tế (`tổng tồn > 0`) và đã có thời điểm nhập đầu tiên (`POSTED`), **When** xem kết quả tra cứu hoặc chi tiết đối chiếu lô, **Then** hệ thống hiển thị ngày nhập đầu tiên và số ngày lịch đã lưu kho tính tới hiện tại, kèm nhãn chú thích bắt buộc nêu rõ đây là **tuổi lô (lot age)**, không phải tuổi từng kiện hàng và không phải cơ sở tự tính phí FIFO; **When** lô chưa từng nhập hoặc toàn bộ dòng đã có tồn bằng `0`, **Then** hệ thống hiển thị trạng thái chưa lưu hoặc hết tồn mà không báo tuổi đang lưu kho.
2. **Given** một đơn vận tải (`FREIGHT`) cùng khách hàng, chưa `CANCELLED` và lấy hàng tại kho đã được tham chiếu từ một hoặc nhiều phiếu xuất của cùng một lô, **When** `WHS` và `DSP` đối chiếu liên kết vận tải trên màn hình tra cứu, **Then** hệ thống hiển thị đầy đủ mối quan hệ `1 phiếu xuất -> tối đa 1 đơn vận tải` và `1 đơn vận tải <- nhiều phiếu xuất cùng lô`, đồng thời cho thấy bước xác nhận xuất kho của `WHS` và bước xác nhận nhận hàng vận tải của `DSP` diễn ra hoàn toàn độc lập; thao tác tra cứu hoặc xác nhận xuất kho tuyệt đối không tự tạo đơn vận tải, không tự phân xe và không làm thay đổi trạng thái chuyến (`POL-WHS-001`).
3. **Given** một phiếu xuất đã ở trạng thái `POSTED` có gắn đơn vận tải liên kết, **When** kiểm tra lại màn hình đối chiếu hoặc thử chỉnh sửa liên kết sau chốt, **Then** liên kết vận tải đã gắn được khóa bất biến (chỉ giữ lịch sử qua quy trình điều chỉnh/kiểm toán `WHS-05` & `BR-17`).

---

### User Story 3 - Giới hạn phạm vi dữ liệu khách hàng cho `WHS`, phân quyền vai trò (`NFR-01`) và cô lập công khai (`BR-18`) (Priority: P3)

Là người quản trị và thành viên liên phòng ban (`WHS`, `DSP`, `SAL`, `MGR`), tôi muốn thông tin đơn vận tải hiển thị trong tra cứu kho chỉ cung cấp dữ liệu cần thiết phục vụ giao nhận (không mở quyền xem toàn bộ khách hàng cho `WHS`), áp dụng đúng phân quyền truy cập màn hình tra cứu (`NFR-01`) và bảo đảm không rò rỉ dữ liệu tồn kho/tuổi lô/liên kết vận tải ra trang tra cứu công khai (`BR-18`).

**Why this priority**: Đáp ứng nguyên tắc tối thiểu đặc quyền (`Least Privilege`) trong `WHS-04` ("không mở quyền xem toàn bộ khách hàng cho `WHS`") và bảo mật thông tin vận hành nội bộ (`BR-18`).

**Independent Test**: Kiểm thử độc lập bằng cách: (a) đăng nhập `WHS`, kiểm tra chi tiết vận tải hiển thị trên màn hình `WHS-04` chỉ có thông tin điều phối giao nhận (mã đơn/chuyến, điểm lấy/giao, trạng thái chuyến, dự kiến giờ) mà không lộ dữ liệu giá/tài chính hay danh sách toàn bộ khách hàng hệ thống, đồng thời thử truy cập danh mục khách hàng quản trị của `SAL` bằng tài khoản `WHS` phải bị từ chối; (b) kiểm tra phân quyền các vai trò `WHS`, `DSP`, `SAL`, `MGR`, `FIN`, `ADM` và ẩn danh trên các màn hình/điểm tra cứu `WHS-04`; (c) đối chiếu `PUB-04` để bảo đảm không lộ tuổi lô, tổng nhập/xuất/tồn hay nhật ký chứng từ.

**Acceptance Scenarios**:

1. **Given** tài khoản `WHS` đang xem chi tiết liên kết vận tải trong phân hệ `WHS-04`, **When** hệ thống hiển thị thông tin vận tải liên quan, **Then** chỉ cung cấp thông tin cần cho điều phối giao nhận (mã đơn vận tải, mã chuyến liên kết, điểm lấy hàng tại kho, điểm giao, trạng thái vận hành hiện tại, thời gian dự kiến) và tuyệt đối không hiển thị thông tin doanh thu/giá trị đơn hay mở quyền xem toàn bộ danh bạ khách hàng của hệ thống.
2. **Given** các vai trò `WHS`, `DSP`, `SAL`, `MGR` truy cập chức năng tra cứu tồn & đối chiếu vận tải, **When** gửi yêu cầu tra cứu hoặc xem chi tiết lô trong phạm vi được cấp, **Then** hệ thống cho phép truy cập ở chế độ tra cứu; **When** tài khoản `FIN`, `ADM` hoặc người dùng chưa đăng nhập truy cập, **Then** hệ thống từ chối truy cập (hoặc chuyển hướng về trang đăng nhập đối với khách chưa đăng nhập theo `NFR-01`).
3. **Given** lô hàng đang lưu kho có dữ liệu tuổi lưu kho, nhật ký chứng từ và liên kết vận tải, **When** khách hàng tra cứu trên kênh công khai (`PUB-04`), **Then** kênh công khai không để lộ số ngày tuổi lô, tổng nhập/xuất/tồn, mã phiếu nhập/xuất hay thông tin chuyến vận tải nội bộ (`BR-18`).

---

### Edge Cases

- **Bộ lọc khoảng thời gian không hợp lệ hoặc chuẩn hóa chuỗi tìm kiếm**: Nếu ngày nhập bắt đầu (`từ ngày`) lớn hơn ngày kết thúc (`đến ngày`) hoặc định dạng ngày không hợp lệ -> hệ thống từ chối bằng thông báo lỗi rõ ràng mà vẫn giữ nguyên các giá trị lọc người dùng đã chọn. Chuỗi tìm kiếm (mã lô, tên/mã khách hàng, mã đơn vận tải) được cắt khoảng trắng dư hai đầu và làm sạch ký tự nguy hiểm chống XSS (`NFR-12`).
- **Lô chưa có ngày nhập đầu (`WAITING_RECEIPT`, tồn bằng `0`) hoặc đã hết tồn (`stock == 0`)**: Ngày nhập đầu hiển thị `-` (hoặc ngày nhập đầu lịch sử nếu từng nhập trước khi xuất hết về `0`), và cột tuổi lưu kho đang tồn hiển thị *"Chưa có tồn"* / *"Hết tồn (0)"* kèm giải thích không tính tuổi đang tồn.
- **Lô có ngày nhập đầu ngay trong ngày hiện tại (`0 ngày lịch`)**: Tính đúng hiệu số ngày dương lịch theo múi giờ vận hành (`Asia/Ho_Chi_Minh`) là `0 ngày lịch` (hiển thị rõ `0 ngày (nhập trong ngày)`), không làm tròn sai thành số âm hoặc nhảy `1 ngày` do lệch múi giờ UTC.
- **Một đơn vận tải liên kết nhiều phiếu xuất của cùng lô**: Khi lọc theo mã đơn vận tải liên kết đó, lô tương ứng xuất hiện duy nhất một lần trong danh sách lô (không bị nhân bản trùng dòng lô), và chi tiết đối chiếu hiển thị đầy đủ tất cả các phiếu xuất của lô đang gắn tới đơn vận tải đó.
- **Phân trang và hiệu năng (`NFR-06`)**: Danh sách tra cứu hỗ trợ phân trang ổn định, không cộng gộp số kiện và pallet trên dòng tổng hợp báo cáo (`FAQ-WHS-001`), và thời gian phản hồi nhanh ngay cả khi một lô có hàng chục chứng từ nhập/xuất/kiểm toán.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001 (Tra cứu đa tiêu chí & phân trang - `WHS-04` / `NFR-06`)**: Hệ thống MUST cung cấp màn hình và giao diện tra cứu tồn kho trung chuyển cho phép lọc kết hợp theo: mã lô, từ khóa khách hàng (mã hoặc tên khách hàng thuộc các lô kho hiện hữu), khoảng thời gian nhập đầu tiên (`từ ngày` – `đến ngày`), trạng thái lô (`WAITING_RECEIPT`, `IN_STORAGE`, `COMPLETED`, `CANCELLED`), và mã đơn vận tải liên kết (`FREIGHT`), kèm phân trang rõ ràng không trùng lặp bản ghi lô khi một lô có nhiều phiếu xuất gắn cùng đơn vận tải.
- **FR-002 (Đối chiếu nhập/xuất/tồn theo từng dòng & không gộp khác đơn vị - `FAQ-WHS-001`)**: Trên chế độ xem đối chiếu của từng lô, hệ thống MUST hiển thị tách bạch trên mỗi dòng hàng: `số lượng dự kiến`, `tổng đã nhập (chỉ tính POSTED)`, `tổng đã xuất (chỉ tính POSTED)` và `tồn kho hiện tại`; đồng thời nhóm tổng cộng riêng theo từng đơn vị đếm (`Kiện`, `Pallet`, `Thùng`, ...), tuyệt đối không gộp các đơn vị đếm khác nhau thành một con số chung.
- **FR-003 (Nhật ký chứng từ & kiểm toán hợp nhất - `BR-17`)**: Hệ thống MUST cung cấp bảng nhật ký chứng từ theo dòng thời gian trên hồ sơ đối chiếu lô bao gồm toàn bộ phiếu nhập kho (`WHS-02`), phiếu xuất kho (`WHS-03`) với mã phiếu, trạng thái (`DRAFT`, `POSTED`, `CANCELLED`), thời điểm thực hiện, người xác nhận, đơn vận tải liên kết (nếu có), và liên kết xem nhật ký thay đổi kiểm toán (`BR-17`).
- **FR-004 (Tính và chú thích tuổi lưu kho của lô có tồn - `POL-WHS-001` / `FAQ-WHS-001`)**: Đối với mọi lô đang có tồn kho khả dụng (`tồn kho > 0`) và đã có ngày nhập đầu tiên (`POSTED`), hệ thống MUST tính theo múi giờ vận hành Việt Nam và hiển thị: ngày nhập đầu tiên và số ngày lịch đã lưu tính tới ngày hiện tại (`>= 0`). Giao diện và kết quả tra cứu MUST hiển thị rõ chú thích bắt buộc rằng con số này là **tuổi lô (lot age)**, không phải tuổi từng kiện hàng riêng lẻ và không phải cơ sở tự động tính phí lưu kho theo quy tắc `FIFO`. Với lô chưa nhập hoặc tồn về `0`, không tính là đang lưu có tuổi tồn.
- **FR-005 (Đối chiếu liên kết vận tải nhiều-phiếu-một-đơn & độc lập xác nhận - `WHS-04` / `POL-WHS-001`)**: Hệ thống MUST hiển thị rõ danh sách các phiếu xuất có gắn đơn vận tải liên kết, bảo đảm quan hệ `1 phiếu xuất -> tối đa 1 đơn vận tải` và hỗ trợ `1 đơn vận tải <- nhiều phiếu xuất thuộc cùng một lô`. Giao diện đối chiếu MUST thể hiện độc lập trạng thái xác nhận xuất kho (`WHS` — `DRAFT`/`POSTED`/`CANCELLED` của phiếu xuất) và trạng thái thực hiện vận tải (`DSP` — trạng thái đơn/chuyến `UNASSIGNED`/`ASSIGNED`/`PICKED_UP`/`IN_TRANSIT`/`DELIVERED`/`COMPLETED`), và tuyệt đối KHÔNG tự động tạo đơn vận tải, phân xe/tài xế hoặc thay đổi trạng thái chuyến.
- **FR-006 (Bất biến liên kết vận tải sau `POSTED` & giới hạn thông tin giao nhận - `NFR-01`)**: Liên kết đơn vận tải trên phiếu xuất `POSTED` MUST hiển thị ở trạng thái khóa bất biến (mọi điều chỉnh giữ lịch sử theo `WHS-05`/`BR-17`). Phần thông tin đơn vận tải hiển thị trong `WHS-04` cho `WHS` CHỈ được phép bao gồm dữ liệu điều phối giao nhận (mã đơn vận tải, mã chuyến, điểm lấy hàng tại kho, điểm giao hàng, trạng thái chuyến/đơn, lịch trình dự kiến, ghi chú giao nhận công việc nếu có), tuyệt đối KHÔNG mở quyền cho `WHS` truy cập danh mục toàn bộ khách hàng hay dữ liệu giá/tài chính không liên quan.
- **FR-007 (Phân quyền truy cập - `NFR-01`)**: Hệ thống MUST cho phép `WHS`, `DSP`, `SAL`, `MGR` truy cập chức năng tra cứu tồn & đối chiếu liên kết vận tải trong phạm vi được cấp (chế độ chỉ đọc khi tra cứu/đối chiếu trên `WHS-04`), và MUST từ chối `FIN`, `ADM` (lỗi từ chối quyền) cũng như người dùng chưa đăng nhập (chuyển hướng đăng nhập hoặc lỗi chưa xác thực).
- **FR-008 (An toàn đầu vào & cô lập công khai - `NFR-12`, `BR-18`)**: Hệ thống MUST cắt khoảng trắng thừa và ngăn chặn `XSS` đối với toàn bộ tham số lọc/tìm kiếm văn bản (`NFR-12`), đồng thời bảo đảm toàn bộ số liệu tồn kho chi tiết, tuổi lô, nhật ký chứng từ và liên kết vận tải trong `WHS-04` hoàn toàn cô lập khỏi kênh tra cứu công khai `PUB-04` (`BR-18`).

### Key Entities *(include if feature involves data)*

- **Hồ sơ Tồn & Đối chiếu Lô (Warehouse Lot Inventory View)**: Tập hợp tổng hợp thời gian thực từ hồ sơ lô (`WHS-01`), dòng hàng (`planned`, tổng nhập `WHS-02`, tổng xuất `WHS-03`, tồn hiện tại theo từng đơn vị), ngày nhập đầu tiên, tuổi lưu kho theo ngày lịch (`>= 0` khi còn tồn), và danh sách chứng từ/vận tải liên kết.
- **Mục Nhật Ký Chứng Từ Kho (Unified Warehouse Document Ledger Entry)**: Phần tử hợp nhất các phiếu nhập (`GRN-...`) và phiếu xuất (`GIN-...`) của một lô theo trình tự thời gian, phục vụ tra cứu và kiểm tra lịch sử chứng từ.
- **Tóm Tắt Phối Hợp Vận Tải – Kho (Transport–Warehouse Coordination Summary)**: Góc nhìn đối chiếu an toàn giữa một đơn vận tải (`FREIGHT`) với một hoặc nhiều phiếu xuất của cùng một lô, hiển thị độc lập trạng thái xuất kho (`WHS`) và trạng thái giao nhận chuyến (`DSP`) trong giới hạn dữ liệu giao nhận (`NFR-01`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% truy vấn tra cứu với bất kỳ tổ hợp bộ lọc nào (mã lô, khách hàng, khoảng ngày nhập đầu, trạng thái lô, mã đơn vận tải liên kết) trả về đúng tập lô phù hợp, không trùng dòng và có phân trang đầy đủ trong thời gian dưới `2 giây`.
- **SC-002**: 100% dòng hàng trên màn hình đối chiếu hiển thị chính xác bộ tứ `dự kiến / tổng nhập / tổng xuất / tồn hiện tại` và 0% trường hợp cộng gộp khác đơn vị đếm (`Kiện` + `Pallet`).
- **SC-003**: 100% lô đang có tồn (`stock > 0`) hiển thị chính xác `ngày nhập đầu` và `số ngày lịch đã lưu` kèm thông báo giải thích tuổi lô không phải tuổi kiện hay FIFO; 0% trường hợp lệch múi giờ làm sai số ngày lịch ban đầu (`0 ngày` khi nhập trong ngày).
- **SC-004**: 100% liên kết vận tải sau khi `POSTED` được khóa bất biến; 0% thao tác tra cứu hoặc xác nhận xuất kho tự tạo đơn vận tải, phân xe hay làm biến đổi trạng thái chuyến; 0% tài khoản `WHS` xem được danh mục toàn bộ khách hàng hay thông tin giá/doanh thu qua góc nhìn vận tải (`NFR-01`).
- **SC-005**: 100% truy cập trái vai trò (`FIN`, `ADM`, ẩn danh) bị chặn; 0% dữ liệu tồn kho, tuổi lô, nhật ký chứng từ hay liên kết vận tải nội bộ bị lộ trên kênh công khai `PUB-04` (`BR-18`).

## Assumptions

- `WHS-04` là phân hệ **tra cứu, tổng hợp và đối chiếu** dựa trên dữ liệu thực tế đã ghi nhận từ `WHS-01` (hồ sơ lô & dòng hàng), `WHS-02` (phiếu nhập `GRN-`), `WHS-03` (phiếu xuất `GIN-` và đơn vận tải liên kết), và các chuyến vận tải (`FREIGHT`) do điều phối vận hành.
- Vì `WHS-05` (điều chỉnh chứng từ `POSTED`) là bước kế tiếp sau `WHS-04`, nhật ký chứng từ và đối chiếu tồn trong `WHS-04` trình bày cấu trúc dữ liệu sẵn sàng để bổ sung chứng từ điều chỉnh vào cùng dòng thời gian ở giai đoạn sau.
- "Tuổi lưu kho của lô" (`lot age`) tính bằng hiệu số ngày dương lịch theo múi giờ vận hành Việt Nam: ngày hiện tại trừ ngày của thời điểm nhập đầu tiên đối với lô còn tồn kho dương (`> 0`). Vừa nhập trong cùng ngày dương lịch -> `0 ngày`. Khi lô xuất hết toàn bộ về `0` hoặc chưa từng nhập -> không tính tuổi lưu đang tồn.
- Màn hình tra cứu `WHS-04` tích hợp tự nhiên vào bảng điều khiển quản lý lô kho nội bộ và trang chi tiết đối chiếu chuyên biệt, tách biệt hoàn toàn khỏi trang giới thiệu dịch vụ công khai `PUB-01`.
- Chỉ áp dụng quy trình hiệu lực `SOP-WHS-001 v1.1`, chính sách `POL-WHS-001`, và tài liệu `FAQ-WHS-001`.
