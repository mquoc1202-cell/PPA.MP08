# Feature Specification: WHS-01 — Tạo lô hàng từ đơn kho (Warehouse Lot Creation & Preparation)

**Feature Branch**: `[027-warehouse-lot-creation]`  
**Created**: 2026-11-29  
**Status**: Draft  
**Input**: User description: "tạo module WHS-01 của docs/05_Transshipment_Warehouse.pdf" — đối chiếu `docs/05_Transshipment_Warehouse.pdf` (`WHS-01`, `POL-WHS-001`, `SOP-WHS-001 v1.1`, `FAQ-WHS-001`), `docs/00_Overall_SRS.pdf` (`BR-10`, `BR-11`, `BR-16`, `BR-17`, `BR-18`, `NFR-01`, `NFR-05`, `NFR-06`, `NFR-12`), `docs/08_Acceptance_and_Traceability.pdf` (`E2E-03`) và Hiến pháp dự án `.specify/memory/constitution.md`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Khởi tạo hoặc tiếp nhận hồ sơ lô hàng 1-1 từ đơn kho đã xác nhận (Priority: P1)

Là nhân viên kho (`WHS`), tôi muốn xem danh sách đơn kho đã xác nhận đang chờ tiếp nhận và tạo/chuẩn bị hồ sơ lô hàng gắn đúng một đơn kho và khách hàng tương ứng với tồn kho ban đầu bằng 0 để sẵn sàng nhập hàng vào kho mà không bao giờ phát sinh lô trùng lặp hay sai khách hàng.

**Why this priority**: Đây là điểm khởi đầu bắt buộc của toàn bộ phân hệ kho bãi trung chuyển (`WHS-01` đến `WHS-06`) và kịch bản liên phân hệ `E2E-03`. Nếu mỗi đơn kho `CONFIRMED` không ánh xạ chính xác duy nhất một hồ sơ lô với đúng khách hàng của đơn, danh sách dòng hàng dự kiến và tồn ban đầu bằng `0`, mọi phiếu nhập (`WHS-02`), phiếu xuất từng phần (`WHS-03`) và tra cứu tồn (`WHS-04`) phía sau đều sai lệch nguồn dữ liệu.

**Independent Test**: Có thể kiểm thử độc lập từ một đơn dịch vụ loại kho (`WAREHOUSE`) ở trạng thái `CONFIRMED` (kể cả trường hợp chưa có lô hoặc đã được liên kết sẵn khi xác nhận báo giá). Khi `WHS` thực hiện tạo/chuẩn bị lô từ đơn kho hợp lệ với thời điểm nhập/xuất dự kiến và ít nhất một dòng hàng (mã hàng, tên hàng, đơn vị đếm, số lượng dự kiến > 0), hệ thống trả về đúng **một** hồ sơ lô ở trạng thái chờ nhận (`WAITING_RECEIPT`), gắn đúng khách hàng của đơn kho (từ chối mọi cố gắng gắn khách hàng khác), đặt tồn thực tế của mọi dòng hàng bằng `0` (số lượng dự kiến không tự tăng tồn), và khi gửi yêu cầu tạo lặp trên cùng đơn kho thì trả về chính hồ sơ lô hiện hữu mà **không tạo lô thứ hai**.

**Acceptance Scenarios**:

1. **Given** một đơn dịch vụ loại kho (`WAREHOUSE`) ở trạng thái `CONFIRMED` chưa có hồ sơ lô hoặc đang chờ `WHS` chuẩn bị tiếp nhận, **When** nhân viên `WHS` xác nhận tạo lô hàng từ đơn kho với thời điểm nhập/xuất dự kiến hợp lệ và danh sách dòng hàng (mã hàng, tên hàng, đơn vị đếm, số lượng dự kiến nguyên dương), **Then** hệ thống tạo duy nhất một hồ sơ lô ở trạng thái chờ nhận (`WAITING_RECEIPT`) gắn chặt với đơn kho và khách hàng gốc của đơn, lưu đầy đủ từng dòng hàng với tồn thực tế ban đầu bằng `0` (số lượng dự kiến không tự làm tăng tồn kho), và ghi nhận nhật ký kiểm toán (`BR-17`).
2. **Given** một đơn kho `CONFIRMED` đã có sẵn một hồ sơ lô tương ứng, **When** nhân viên `WHS` (hoặc hai thao tác đồng thời `NFR-05`) gửi yêu cầu tạo lô lần thứ hai trên cùng mã đơn kho, **Then** hệ thống **không tạo lô thứ hai**, giữ nguyên duy nhất 1 lô gắn với đơn kho đó và phản hồi trạng thái chống tạo trùng một cách an toàn.
3. **Given** người dùng truyền thông tin khách hàng khác với khách hàng của đơn kho gốc hoặc chọn một đơn không phải dịch vụ kho (`FREIGHT` / `RENTAL`) hoặc đơn đang ở trạng thái `CANCELLED` / `COMPLETED`, **When** thực hiện tạo lô hàng, **Then** hệ thống từ chối ngay yêu cầu, nêu rõ lý do vi phạm ràng buộc nghiệp vụ (`BR-10`), không tạo dữ liệu mồ côi.
4. **Given** lô hàng mới tạo chưa có bất kỳ phiếu nhập kho đã xác nhận nào, **When** `WHS` mở màn hình chi tiết lô hàng, **Then** tồn kho thực tế của tất cả các dòng hàng đều hiển thị bằng `0`, tách biệt rạch ròi với số lượng dự kiến, và hiển thị rõ yêu cầu bảo quản / ghi chú đặc biệt trước khi nhận hàng.

---

### User Story 2 - Quản lý dòng hàng dự kiến, yêu cầu bảo quản và khóa mã/đơn vị sau khi phát sinh giao dịch (Priority: P2)

Là nhân viên kho (`WHS`), tôi muốn cập nhật yêu cầu bảo quản/ghi chú tiếp nhận và bổ sung hoặc điều chỉnh các dòng hàng dự kiến trước khi nhận hàng lần đầu, đồng thời được hệ thống bảo vệ không cho sửa đổi mã hàng hay đơn vị đếm của các dòng đã phát sinh giao dịch kho để đảm bảo tính nhất quán lâu dài của số liệu kiểm kê.

**Why this priority**: Trong thực tế vận hành `SOP-WHS-001 v1.1`, thông tin chi tiết mã hàng (`SKU`/mã dòng), đơn vị đếm và hướng dẫn bảo quản thường được kho rà soát hoặc chia tách rõ trước chuyến hàng đầu tiên cập bến; nhưng một khi dòng hàng đã xuất hiện trên chứng từ kho, việc tự ý đổi mã hàng hoặc đơn vị đếm sẽ phá vỡ lịch sử nhập/xuất (`POL-WHS-002`).

**Independent Test**: Trên một hồ sơ lô chưa có phiếu nhập nào (`WAITING_RECEIPT`, 0 giao dịch), `WHS` thêm dòng hàng mới, sửa mã hàng, tên hàng, đơn vị đếm, số lượng dự kiến và yêu cầu bảo quản -> cập nhật thành công và tồn các dòng vẫn là `0`. Sau khi đánh dấu hoặc phát sinh giao dịch kho trên dòng hàng A (ví dụ dòng A đã được dùng trong phiếu nhập/xuất), thử đổi mã hàng hoặc đơn vị đếm của dòng A bị chặn; trong khi việc **thêm một dòng hàng B mới** (mặt hàng hoặc đơn vị khác) vẫn được phép và dòng B mới tạo có tồn ban đầu bằng `0`.

**Acceptance Scenarios**:

1. **Given** hồ sơ lô đang ở trạng thái chờ nhận (`WAITING_RECEIPT`) và chưa phát sinh bất kỳ chứng từ giao dịch kho nào trên các dòng hàng, **When** `WHS` bổ sung dòng hàng mới, chỉnh sửa mã hàng/tên hàng/đơn vị đếm/số lượng dự kiến (> 0) hoặc cập nhật yêu cầu bảo quản, ghi chú đặc biệt và mốc thời gian nhập/xuất dự kiến hợp lệ, **Then** hệ thống cập nhật hồ sơ lô thành công, giữ nguyên khách hàng gốc theo đơn, giữ tồn kho thực tế bằng `0` cho mọi dòng và lưu vết thay đổi kiểm toán (`BR-17`).
2. **Given** hồ sơ lô có dòng hàng X đã được sử dụng trong ít nhất một chứng từ giao dịch kho (phiếu nhập/xuất), **When** `WHS` cố gắng sửa **mã hàng** hoặc **đơn vị đếm** của dòng hàng X, **Then** hệ thống từ chối thay đổi và yêu cầu giữ nguyên mã hàng, đơn vị đếm của dòng đã có giao dịch; nếu cần tiếp nhận loại hàng hoặc đơn vị khác, `WHS` phải thêm một dòng hàng mới.
3. **Given** hồ sơ lô đã phát sinh giao dịch trên một số dòng hàng nhưng chưa kết thúc (`COMPLETED`/`CANCELLED`), **When** `WHS` thêm một dòng hàng mới có mã hàng/quy cách khác chưa trùng dòng cũ, **Then** hệ thống thêm thành công dòng hàng mới vào lô với số lượng dự kiến nguyên dương và tồn kho ban đầu bằng `0`.
4. **Given** dòng hàng có số lượng dự kiến không hợp lệ (`<= 0`), thiếu mã hàng/tên hàng/đơn vị đếm, trùng mã hàng với dòng khác trong cùng lô, hoặc thời điểm xuất dự kiến không lớn hơn thời điểm nhập dự kiến, **When** `WHS` lưu thông tin lô/dòng hàng, **Then** hệ thống từ chối và chỉ rõ trường dữ liệu không hợp lệ (`NFR-12`).

---

### User Story 3 - Danh sách đơn kho chờ nhận, xem ghi chú bảo quản trước khi nhận, phân quyền và cách ly công khai (Priority: P3)

Là nhân viên kho (`WHS`), kinh doanh (`SAL`), điều phối (`DSP`) hoặc quản lý (`MGR`), tôi muốn tra cứu danh sách đơn kho & hồ sơ lô (lọc theo trạng thái/tìm theo mã), xem rõ yêu cầu bảo quản/ghi chú trước khi nhận hàng theo đúng phạm vi quyền được cấp, đồng thời bảo đảm dữ liệu nội bộ của lô không rò rỉ ra cổng tra cứu công khai.

**Why this priority**: Hoàn thiện vòng điều hướng tác nghiệp cho đội kho (`WHS` thao tác, `SAL`/`MGR`/`DSP` xem dữ liệu được cấp để phối hợp trước khi hàng về kho), cưỡng chế phân quyền chặt chẽ (`NFR-01`) và duy trì cô lập thông tin nội bộ `BR-18`.

**Independent Test**: Đăng nhập lần lượt bằng `WHS`, `SAL`, `MGR`, `DSP`, `FIN`, `ADM` và tài khoản ẩn danh: `WHS` truy cập danh sách đơn kho & chi tiết lô thấy form tạo/sửa dòng hàng & ghi chú bảo quản trước khi nhận; `SAL`/`MGR`/`DSP` xem được chi tiết lô và ghi chú bảo quản ở chế độ **chỉ đọc** (bị chặn `403` nếu gửi thao tác sửa/thêm dòng hàng); `FIN`/`ADM`/ẩn danh bị từ chối ghi (`401`/`403`). Tra cứu mã đơn kho trên cổng công khai `PUB-04` không để lộ mã hàng nội bộ, ghi chú bảo quản hay số lượng tồn nội bộ (`BR-18`).

**Acceptance Scenarios**:

1. **Given** hệ thống có nhiều đơn kho và hồ sơ lô ở các trạng thái (`WAITING_RECEIPT`, `IN_STORAGE`, `COMPLETED`), **When** người dùng nội bộ hợp lệ (`WHS`, `SAL`, `MGR`, `DSP`) mở danh sách hồ sơ lô hoặc lọc theo trạng thái / từ khóa mã lô, mã đơn, tên khách hàng (hỗ trợ phân trang `NFR-06`), **Then** hệ thống hiển thị chính xác danh sách lô kèm trạng thái lô, trạng thái đơn kho, tổng số dòng, thời gian nhập/xuất dự kiến và cho phép mở chi tiết để xem yêu cầu bảo quản/ghi chú trước khi nhận.
2. **Given** người dùng `SAL`, `MGR` hoặc `DSP` mở chi tiết hồ sơ lô kho, **When** xem giao diện hoặc gửi yêu cầu chỉnh sửa lô/dòng hàng, **Then** giao diện chỉ hiển thị thông tin ở chế độ **chỉ đọc** (không hiển thị biểu mẫu tạo/sửa dòng hàng) và mọi yêu cầu ghi trực tiếp vào lô đều bị từ chối (`403`).
3. **Given** người dùng chưa đăng nhập hoặc giữ vai trò không có quyền trên hồ sơ lô (`FIN`, `ADM`), **When** thực hiện tạo lô hoặc chỉnh sửa dòng hàng/ghi chú bảo quản, **Then** hệ thống yêu cầu đăng nhập (`401`) hoặc từ chối quyền truy cập (`403`).
4. **Given** khách hàng tra cứu mã đơn kho qua cổng công khai `PUB-04`, **When** hệ thống trả về thông tin tiến độ đơn hàng, **Then** các dữ liệu chi tiết nội bộ như mã hàng chi tiết, yêu cầu bảo quản nội bộ, danh sách dòng tồn hay tên nhân viên thao tác kho **tuyệt đối không** bị lộ (`BR-18`).

---

### Edge Cases

- **Đơn kho `CONFIRMED` đã tự động khởi tạo bản ghi lô khung từ bước xác nhận báo giá nhưng chưa qua bước rà soát/chuẩn bị của `WHS`**: Khi `WHS` mở lại hoặc gọi thao tác chuẩn bị/tạo lô cho đơn kho đó với danh sách dòng hàng/mã hàng và yêu cầu bảo quản chính thức, nếu chưa có giao dịch nhập/xuất phát sinh, hệ thống cho phép hoàn thiện thông tin lô một lần (đánh dấu đã chuẩn bị / không phát sinh lô thứ hai); nếu gửi lặp lại cùng yêu cầu tạo đã chốt, hệ thống xử lý idempotent (`NFR-05`).
- **Thao tác tạo lô đồng thời từ hai phiên `WHS` trên cùng một đơn kho**: Cơ chế khóa nguyên tử bảo đảm tối đa duy nhất một hồ sơ lô được tạo gắn với đơn kho đó; phiên còn lại trả về kết quả lô hiện hữu hoặc thông báo đã tồn tại mà không làm trùng bản ghi (`NFR-05`).
- **Khách hàng có một đơn kho gồm nhiều dòng hàng khác đơn vị đếm (ví dụ 20 Kiện và 5 Pallet)**: Hệ thống lưu riêng từng dòng theo đơn vị đếm tương ứng; tuyệt đối **không** cộng gộp số lượng khác đơn vị đếm (như kiện + pallet) thành một tổng số lượng chung trên bảng tổng hợp hay báo cáo (`docs/05_Transshipment_Warehouse.pdf`).
- **Nội dung văn bản nhập vào yêu cầu bảo quản, ghi chú, tên/mã hàng chứa thẻ script hoặc khoảng trắng thừa**: Hệ thống tự động loại bỏ khoảng trắng đầu/cuối, chặn nội dung nguy hiểm (`<script>`, event handler inline) theo `NFR-12`, đồng thời giữ nguyên giá trị người dùng đã nhập trên form khi báo lỗi xác thực.
- **Lô hàng gắn đơn kho đã `COMPLETED` hoặc `CANCELLED`**: Khóa mọi thao tác chỉnh sửa lô, thêm/sửa dòng hàng và cập nhật yêu cầu bảo quản.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép nhân viên kho (`WHS`) xem danh sách các đơn kho đã xác nhận (`CONFIRMED`) và các hồ sơ lô hiện có, có phân trang (`NFR-06`), tìm kiếm theo mã lô/mã đơn/khách hàng và lọc theo trạng thái lô (`WAITING_RECEIPT`, `IN_STORAGE`, `COMPLETED`, `CANCELLED`).
- **FR-002**: Hệ thống PHẢI bảo đảm mỗi đơn dịch vụ loại kho (`WAREHOUSE`) ở trạng thái hợp lệ (chưa `CANCELLED` và chưa `COMPLETED`) chỉ có **tối đa một (1-1)** hồ sơ lô; thao tác tạo lặp trên cùng một đơn kho (kể cả khi gửi trùng lặp hoặc đồng thời `NFR-05`) TUYỆT ĐỐI KHÔNG được phát sinh hồ sơ lô thứ hai.
- **FR-003**: Hệ thống PHẢI từ chối việc tạo lô hàng từ các đơn không phải loại dịch vụ kho (`FREIGHT`, `RENTAL`) hoặc từ đơn hàng đã `CANCELLED` / `COMPLETED`.
- **FR-004**: Khi tạo hoặc chuẩn bị hồ sơ lô từ đơn kho, hệ thống PHẢI tự động kế thừa và khóa cố định **khách hàng theo đơn kho gốc**; mọi nỗ lực gán hoặc thay đổi lô sang một khách hàng khác PHẢI bị từ chối.
- **FR-005**: Hồ sơ lô PHẢI bao gồm đầy đủ thông tin cốt lõi: mã lô duy nhất, liên kết đơn kho và khách hàng gốc, thời điểm nhập kho dự kiến, thời điểm xuất kho dự kiến (phải sau thời điểm nhập dự kiến), thông tin người liên hệ giao nhận, yêu cầu bảo quản, ghi chú đặc biệt trước khi nhận, và danh sách tối thiểu 1 dòng hàng.
- **FR-006**: Mỗi dòng hàng của lô PHẢI lưu rõ **mã hàng** (duy nhất trong phạm vi một lô), **tên/mô tả hàng**, **đơn vị đếm**, **số lượng dự kiến** (nguyên dương `> 0`), và **số lượng tồn kho thực tế**; mọi dòng hàng chưa phát sinh phiếu nhập đã xác nhận PHẢI có **tồn kho bằng `0`**, và số lượng dự kiến **tuyệt đối không tự động làm tăng tồn**.
- **FR-007**: Khi hiển thị tổng quan dòng hàng trên hồ sơ lô, hệ thống **TUYỆT ĐỐI KHÔNG** cộng gộp số lượng của các đơn vị đếm khác nhau (ví dụ Kiện và Pallet) thành một tổng số lượng chung.
- **FR-008**: Trước khi phát sinh bất kỳ giao dịch kho nào trên hồ sơ lô (chưa có phiếu nhập đầu tiên, trạng thái `WAITING_RECEIPT`), nhân viên `WHS` PHẢI có thể chỉnh sửa thời điểm nhập/xuất dự kiến hợp lệ, cập nhật yêu cầu bảo quản/ghi chú tiếp nhận, sửa đổi dòng hàng hiện có (bao gồm mã hàng, tên hàng, đơn vị đếm, số lượng dự kiến) và bổ sung dòng hàng mới.
- **FR-009**: Một khi dòng hàng đã được sử dụng trong bất kỳ chứng từ giao dịch kho nào (sau khi phát sinh giao dịch trên dòng đó), hệ thống PHẢI **khóa không cho sửa mã hàng và đơn vị đếm** của dòng đã được dùng; nếu có loại hàng hoặc đơn vị mới phát sinh khi lô chưa kết thúc (`COMPLETED`/`CANCELLED`), `WHS` PHẢI được phép **thêm dòng hàng mới** vào lô (mỗi dòng mới có tồn ban đầu bằng `0`).
- **FR-010**: Hệ thống PHẢI cho phép xem rõ yêu cầu bảo quản, ghi chú đặc biệt và thông tin từng dòng hàng dự kiến của lô ngay từ màn hình chi tiết lô trước khi nhận hàng (`WHS-02`), làm rõ ranh giới một kho trung chuyển hợp nhất (không quản lý sơ đồ vị trí ô/kệ).
- **FR-011**: Mọi thao tác ghi (tạo/chuẩn bị lô, cập nhật thông tin bảo quản/dự kiến, thêm/sửa dòng hàng) chỉ được phép thực hiện bởi vai trò `WHS`; các vai trò `SAL`, `MGR`, `DSP` chỉ được xem phần dữ liệu được cấp ở chế độ chỉ đọc; vai trò ngoài phạm vi (`FIN`, `ADM`, chưa đăng nhập) bị từ chối truy cập phù hợp (`NFR-01`); toàn bộ thao tác thay đổi cấu trúc lô được ghi nhật ký kiểm toán bất biến (`BR-17`) và dữ liệu chi tiết nội bộ không lộ ra `PUB-04` (`BR-18`).

### Key Entities *(include if feature involves data)*

- **Hồ sơ lô hàng**: Thực thể vận hành trung tâm gắn `1-1` với đơn dịch vụ loại kho đã xác nhận và cố định theo khách hàng gốc của đơn; quản lý trạng thái vòng đời (`WAITING_RECEIPT`, `IN_STORAGE`, `COMPLETED`, `CANCELLED`), thông tin hàng hóa tổng quát, mốc thời gian nhập/xuất dự kiến, người liên hệ, yêu cầu bảo quản & ghi chú tiếp nhận trước khi nhận hàng, trạng thái chuẩn bị hồ sơ lô và số phiên bản kiểm soát đồng thời.
- **Dòng hàng trong lô**: Dòng chi tiết gắn với một hồ sơ lô hàng, gồm mã hàng, tên/mô tả hàng, đơn vị đếm, số lượng dự kiến (> 0), số lượng tồn thực tế (>= 0, mặc định `0`), và trạng thái đánh dấu đã phát sinh giao dịch kho hay chưa để cưỡng chế khóa mã hàng/đơn vị đếm sau giao dịch đầu tiên.
- **Nhật ký kiểm toán lô hàng (`BR-17`)**: Bản ghi bất biến theo dõi lịch sử khởi tạo/chuẩn bị lô, thay đổi dòng hàng và cập nhật yêu cầu bảo quản kèm tác nhân, vai trò, thời điểm và tóm tắt thay đổi.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% đơn kho `CONFIRMED` được chuẩn bị thành công duy nhất một hồ sơ lô (`1-1` với đơn và đúng khách hàng gốc), với tốc độ tải danh sách và chi tiết lô dưới 2 giây trong điều kiện dữ liệu phân trang tiêu chuẩn (`NFR-04`/`NFR-06`).
- **SC-002**: 100% các trường hợp tạo lặp hoặc gọi tạo đồng thời trên cùng một đơn kho không tạo ra hồ sơ lô thứ hai; 100% thao tác cố gắn khách hàng khác hoặc dùng đơn sai loại dịch vụ/đã hủy bị chặn chính xác.
- **SC-003**: 100% dòng hàng mới hoặc chưa phát sinh phiếu nhập giữ tồn kho thực tế bằng `0` (sai số `0` giữa tồn thực tế và tổng nhập/xuất xác nhận), đồng thời không gộp chung số lượng khác đơn vị đếm.
- **SC-004**: 100% thao tác đổi mã hàng hoặc đơn vị đếm trên dòng hàng đã phát sinh giao dịch bị ngăn chặn; việc thêm dòng hàng mới khi phát sinh mặt hàng khác vẫn thành công với tồn ban đầu `0`.
- **SC-005**: 100% kiểm tra phân quyền (`NFR-01`) xác nhận chỉ `WHS` thực hiện được các thao tác ghi hồ sơ lô, `SAL`/`MGR`/`DSP` chỉ xem, `FIN`/`ADM`/ẩn danh bị từ chối ghi, và cổng công khai `PUB-04` không làm lộ bất kỳ thông tin nội bộ nào của lô (`BR-18`).

## Assumptions

- Việc xác nhận báo giá ở bước bán hàng (`SAL-06`) có thể đã khởi tạo sẵn một hồ sơ lô khung ở trạng thái `WAITING_RECEIPT` liên kết `1-1` với đơn dịch vụ kho; do đó `WHS-01` hỗ trợ cả hai kịch bản: tạo mới hồ sơ lô cho một đơn kho `CONFIRMED` chưa có lô và hoàn thiện/chuẩn bị (cập nhật mã hàng, dòng hàng, yêu cầu bảo quản/ghi chú) trên hồ sơ lô `WAITING_RECEIPT` gắn đơn mà không tạo thêm lô thứ hai.
- Kho bãi trung chuyển trong phạm vi hệ thống là một kho hợp nhất, không quản lý chi tiết vị trí ô/kệ/dãy (bin/rack location) theo đúng phạm vi `docs/05_Transshipment_Warehouse.pdf`.
- Việc ghi nhận nhập kho thực tế làm tăng tồn (`WAITING_RECEIPT -> IN_STORAGE`) thuộc module `WHS-02`; trong phạm vi `WHS-01`, tất cả các dòng hàng mới hoặc chưa nhận hàng luôn có tồn kho bằng `0`, và phần "trạng thái đã phát sinh giao dịch" của dòng hàng được thiết kế sẵn trên thực thể dòng hàng để phối hợp chặt với `WHS-02`/`WHS-03`/`WHS-05`.
- Giao dịch tài chính (tạo/duyệt phụ phí `SAL-08`, thu tiền `PAY-02`) và việc liên kết đơn vận tải khi xuất kho (`WHS-03`/`WHS-04`) nằm ngoài phạm vi chỉnh sửa của `WHS-01`.
