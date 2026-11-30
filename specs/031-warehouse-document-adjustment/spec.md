# Feature Specification: Điều chỉnh chứng từ kho đã xác nhận (WHS-05)

**Feature Branch**: `031-warehouse-document-adjustment`  
**Created**: 2026-11-29  
**Status**: Draft  
**Input**: User description: "tạo module cho WHS-05"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - WHS đề nghị chứng từ điều chỉnh giảm nhập thừa hoặc hoàn nhập xuất thừa (Priority: P1)

Nhân viên kho (`WHS`) phát hiện sai lệch số lượng trên một chứng từ nhập kho (`GRN-`) hoặc xuất kho (`GIN-`) đã xác nhận của đơn hàng kho đang thực hiện (`IN_PROGRESS` / lô đang lưu `IN_STORAGE`), nên lập chứng từ đề nghị điều chỉnh (`PENDING`) gắn chặt vào chứng từ nguồn và dòng hàng nguồn kèm lý do và bằng chứng hỗ trợ (nếu có), mà không tự làm thay đổi tồn kho trước khi có phê duyệt.

**Why this priority**: Thiết lập quy trình sửa sai có kiểm soát thay vì sửa hoặc xóa trực tiếp chứng từ đã chốt; ngăn việc tự ý điều chỉnh tồn kho hoặc dùng chứng từ điều chỉnh sai mục đích (chuyển hàng giữa lô/khách, đổi đơn vị, mở lại đơn đã hoàn tất, hoặc ghi thay cho nhập/xuất thực tế mới).

**Independent Test**: Có thể kiểm thử độc lập bằng cách đăng nhập vai trò `WHS`, chọn một lô `IN_STORAGE` thuộc đơn `IN_PROGRESS` đã có phiếu nhập/xuất đã xác nhận, lập đề nghị điều chỉnh giảm nhập hoặc hoàn nhập xuất với lý do hợp lệ và bằng chứng đính kèm, xác nhận chứng từ điều chỉnh được tạo ở trạng thái chờ duyệt (`PENDING`), chứng từ nguồn giữ nguyên bất biến và tồn kho chưa thay đổi cho tới khi được phê duyệt.

**Acceptance Scenarios**:

1. **Given** đơn kho đang `IN_PROGRESS`, lô đang `IN_STORAGE` có phiếu nhập đã xác nhận `100 Kiện` (chưa xuất hoặc còn đủ tồn), **When** `WHS` đề nghị điều chỉnh giảm nhập `20 Kiện` trên dòng nguồn kèm lý do rõ ràng, **Then** hệ thống sinh chứng từ điều chỉnh mã riêng ở trạng thái `PENDING`, liên kết tới phiếu nhập nguồn và dòng nguồn; tồn hiện tại và phiếu nhập gốc không thay đổi.
2. **Given** lô đang `IN_STORAGE` có phiếu xuất đã xác nhận `80 Kiện`, **When** `WHS` đề nghị điều chỉnh hoàn nhập từ xuất thừa `5 Kiện` kèm lý do và tệp bằng chứng hợp lệ (`PDF`/`JPG`/`PNG`, tối đa `5 MB`), **Then** hệ thống lưu chứng từ điều chỉnh `PENDING` cùng thông tin người lập, thời điểm lập và tệp bằng chứng, không thay đổi tồn kho trước khi quản lý quyết định.
3. **Given** `WHS` nhập số lượng điều chỉnh vượt phần còn có thể điều chỉnh của dòng nguồn, hoặc chọn đề nghị giảm nhập vượt số tồn hiện tại (ví dụ: nhập `100`, đã xuất `80`, tồn còn `20`, đề nghị giảm nhập `30`), **When** gửi đề nghị, **Then** hệ thống từ chối ngay tại bước lập, nêu rõ lỗi vi phạm quy tắc `BR-12` và giữ nguyên giá trị người dùng đã nhập mà không tạo bản ghi `PENDING`.
4. **Given** chứng từ nguồn đang ở trạng thái nháp hoặc đã hủy, hoặc đơn/lô đã `COMPLETED` / `CANCELLED`, hoặc yêu cầu chuyển hàng sang lô/khách khác, đổi đơn vị đếm (`Kiện` ↔ `Pallet`), hay ghi nhận nhập thiếu / xuất bổ sung thực tế, **When** `WHS` thao tác hoặc gửi yêu cầu điều chỉnh, **Then** hệ thống chặn thao tác, hướng dẫn lập phiếu nhập/xuất mới (nếu đơn còn mở) hoặc mở đơn mới (nếu đơn đã đóng).

---

### User Story 2 - MGR phê duyệt hoặc từ chối đề nghị điều chỉnh và kiểm soát tác động tồn kho (Priority: P2)

Quản lý (`MGR`) rà soát hàng đợi các chứng từ điều chỉnh đang chờ duyệt (`PENDING`), đối chiếu chứng từ nguồn, dòng hàng, số lượng còn được phép điều chỉnh, lý do và bằng chứng đính kèm, sau đó quyết định **Chấp nhận (`POSTED`)** để cập nhật tồn kho một lần duy nhất hoặc **Từ chối (`REJECTED`)** để đóng đề nghị mà không ảnh hưởng tồn.

**Why this priority**: Hiện thực hóa nguyên tắc kiểm soát hai cấp theo `BR-12` và `POL-WHS-002`: mọi thay đổi tồn từ sửa sai chứng từ đã chốt chỉ có hiệu lực sau khi `MGR` kiểm tra lại điều kiện thực tế tại thời điểm phê duyệt và chốt một lần an toàn trước cạnh tranh dữ liệu.

**Independent Test**: Có thể kiểm thử độc lập bằng cách tạo sẵn đề nghị `PENDING` từ `WHS`, đăng nhập vai trò `MGR` vào hàng đợi phê duyệt, thực hiện kịch bản `NEG-13` (nhập `100`, xuất `80`, đề nghị hoàn nhập xuất `5` được duyệt làm tồn từ `20` lên `25`; đề nghị giảm nhập vượt tồn hoặc duyệt lặp lần hai đều bị chặn) và kiểm tra từ chối `PENDING` giữ nguyên tồn kho.

**Acceptance Scenarios**:

1. **Given** một đề nghị điều chỉnh giảm nhập `PENDING` cho dòng nguồn còn đủ tồn và tổng điều chỉnh không vượt lượng nguồn, **When** `MGR` chấp nhận kèm ghi chú quyết định, **Then** chứng từ điều chỉnh chuyển sang trạng thái đã ghi sổ (`POSTED`), tồn kho giảm đúng bằng số lượng điều chỉnh, ghi nhận người duyệt/thời điểm duyệt và lưu nhật ký kiểm toán (`BR-17`).
2. **Given** lô nhập `100`, đã xuất `80` (tồn còn `20`) và có đề nghị hoàn nhập xuất `5` đang `PENDING`, **When** `MGR` chấp nhận đề nghị hoàn nhập xuất `5`, **Then** tồn kho tăng từ `20` lên `25`, lượng đã điều chỉnh hoàn nhập trên dòng xuất nguồn tăng lên `5` (chỉ còn tối đa `75` có thể điều chỉnh tiếp ở các lần sau), và phiếu xuất gốc giữ nguyên bất biến.
3. **Given** tại thời điểm `WHS` đề nghị thì còn đủ tồn, nhưng trước khi `MGR` phê duyệt đã có phiếu xuất mới khiến tồn hiện tại hoặc phần còn lại của nguồn không còn đủ (hoặc hai `MGR` duyệt đồng thời / duyệt lại cùng đề nghị đã quyết định), **When** `MGR` nhấn chấp nhận, **Then** hệ thống kiểm tra lại nguyên tử: giao dịch không còn đủ điều kiện bị từ chối rõ ràng và không chuyển `POSTED`; duyệt lặp cùng đề nghị không tạo tác động tồn thứ hai (`NFR-05`).
4. **Given** một đề nghị `PENDING`, **When** `MGR` từ chối kèm lý do bắt buộc, **Then** chứng từ chuyển trạng thái `REJECTED`, tồn kho không đổi, lượng còn được phép điều chỉnh của dòng nguồn không bị tiêu hao và nhật ký kiểm toán ghi nhận đầy đủ lý do từ chối.

---

### User Story 3 - Minh bạch nhật ký tồn, đối chiếu lịch sử điều chỉnh và phân quyền chặt chẽ (Priority: P3)

Nhân viên nội bộ có thẩm quyền (`WHS`, `MGR`, `SAL`, `DSP`) tra cứu được hàng đợi điều chỉnh, chi tiết chứng từ điều chỉnh gắn nguồn và đối chiếu lại đầy đủ số tồn trên sổ chứng từ hợp nhất (`WHS-04`) thông qua cả phiếu nhập/xuất gốc lẫn các chứng từ điều chỉnh đã phê duyệt, đồng thời bảo vệ nghiêm ngặt phân quyền theo vai trò (`NFR-01`) và tách biệt dữ liệu tra cứu công khai (`BR-18`).

**Why this priority**: Đảm bảo khả năng kiểm toán hoàn chỉnh (`BR-17`), tái tính được chính xác số tồn từ chuỗi chứng từ gốc + điều chỉnh (`WHS-04`), không cho phép phân quyền trái phép (ví dụ `WHS` tự duyệt điều chỉnh hoặc `MGR` đơn vai trò tự tạo đề nghị thay `WHS`), và chuẩn bị điều kiện đóng lô cho `WHS-06` (còn đề nghị `PENDING` thì chưa thể kết thúc lô).

**Independent Test**: Có thể kiểm thử độc lập bằng ma trận kiểm tra quyền trên tất cả vai trò (`WHS`, `MGR`, `SAL`, `DSP`, `FIN`, `ADM`, chưa đăng nhập), đối chiếu phép tính tái dựng tồn trên nhật ký hợp nhất sau khi có điều chỉnh `POSTED`, kiểm tra tải tệp bằng chứng chỉ cho phép người có quyền, và xác minh tra cứu công khai `PUB-04` không rò rỉ dữ liệu điều chỉnh nội bộ.

**Acceptance Scenarios**:

1. **Given** một lô có phiếu nhập gốc `100`, xuất gốc `80` và điều chỉnh hoàn nhập xuất `5` đã `POSTED`, **When** `WHS`, `MGR`, `SAL` hoặc `DSP` mở chi tiết đối chiếu tồn và sổ chứng từ của lô, **Then** sổ chứng từ hiển thị đầy đủ phiếu nhập gốc, phiếu xuất gốc và chứng từ điều chỉnh cùng liên kết nguồn, loại điều chỉnh, người đề nghị, quyết định của `MGR` và cho phép tái tính khớp đúng tồn `25`.
2. **Given** người dùng chỉ có vai trò `WHS`, **When** thử tự phê duyệt hoặc từ chối một đề nghị điều chỉnh, **Then** hệ thống từ chối truy cập với thông báo không đủ thẩm quyền.
3. **Given** người dùng chỉ có vai trò `MGR` (không được gán vai trò `WHS`), **When** thử tạo mới đề nghị điều chỉnh thay `WHS`, **Then** hệ thống từ chối thao tác đề nghị (`NFR-01`), đảm bảo phân tách trách nhiệm lập và duyệt.
4. **Given** người dùng thuộc nhóm `SAL`, `DSP`, `FIN`, `ADM` hoặc khách chưa đăng nhập, **When** thử tạo hoặc phê duyệt điều chỉnh, hoặc tải bằng chứng khi không có quyền đọc kho, hoặc tra cứu công khai đơn kho qua mã và token (`PUB-04`), **Then** thao tác ghi bị chặn hoàn toàn và tra cứu công khai không làm lộ mã chứng từ điều chỉnh, lý do hay số lượng điều chỉnh nội bộ (`BR-18`).

---

### Edge Cases

- **Điều chỉnh giảm nhập khi đã có lượng xuất trước đó**: Tổng nhập gốc `100`, đã xuất `80` (tồn hiện tại `20`). Đề nghị giảm nhập `20` được phép vì tồn sau điều chỉnh vẫn `>= 0` (`0`), nhưng đề nghị giảm nhập `21` hoặc `30` (`NEG-13`) phải bị chặn cả lúc đề nghị và lúc phê duyệt để đảm bảo không hạ lượng nhập ròng xuống dưới tổng lượng đã xuất.
- **Điều chỉnh cộng dồn nhiều lần trên cùng dòng chứng từ nguồn**: Phiếu nhập gốc `100` đã được duyệt giảm `30` (lần 1) và `20` (lần 2) -> phần còn có thể điều chỉnh của nguồn chỉ còn `50`. Nếu còn tồn đủ `60` (do nhập từ phiếu `GRN` thứ hai), đề nghị giảm thêm `60` gắn vào `GRN` thứ nhất vẫn phải bị chặn vì vượt phần còn lại (`50`) của chứng từ nguồn thứ nhất.
- **Điều chỉnh ngược sau khi đã hoàn nhập xuất**: Nếu phiếu nhập `100`, xuất `80`, hoàn nhập xuất `5` (`POSTED` -> tồn lên `25`), việc giảm nhập trên phiếu nhập tối đa vẫn bị giới hạn bởi `min(tồn hiện tại = 25, phần còn lại trên phiếu nhập)` — tức tối đa `25`, không thể giảm làm tồn âm.
- **Xung đột đồng thời khi hai đề nghị cùng nhắm vào một nguồn**: Hai đề nghị `PENDING` độc lập cùng giảm một dòng nguồn `50` với mức `30` và `30`. Cả hai có thể đang hợp lệ lúc lập riêng lẻ nếu chưa giữ khóa nguồn, nhưng khi `MGR` duyệt thành công đề nghị thứ nhất (`30` -> còn `20`), lần duyệt đề nghị thứ hai (`30`) PHẢI kiểm tra lại và bị từ chối rõ ràng thay vì để tổng điều chỉnh vượt `50`.
- **Phiếu xuất `GIN` đã gắn đơn vận tải (`WHS-04`) khi thực hiện điều chỉnh hoàn nhập xuất**: Hoàn nhập một phần hoặc toàn bộ lượng xuất ghi thừa trên `GIN` không tự động xóa liên kết đơn vận tải hay tự động đổi trạng thái chuyến `DSP`, mà giữ nguyên liên kết lịch sử và ghi nhận rõ trạng thái chứng từ điều chỉnh độc lập.
- **Tệp bằng chứng điều chỉnh không hợp lệ (`NFR-07`)**: Tải lên tệp sai định dạng (không phải `PDF`, `JPG`, `PNG`), sai nội dung thực tế so với phần mở rộng, hoặc vượt quá `5 MB` phải bị từ chối rõ ràng và giữ nguyên các dữ liệu hợp lệ đã nhập.
- **Đóng lô `WHS-06` khi còn đề nghị `PENDING`**: Hệ thống phơi bày rõ số lượng và danh sách đề nghị điều chỉnh đang chờ duyệt (`PENDING`) để luồng kết thúc dịch vụ kho (`WHS-06`) kiểm soát chặt và không cho đóng lô khi còn đề nghị chưa xử lý xong (`NEG-15`).
- **Dữ liệu nhập chứa mã độc (`NFR-12`)**: Lý do điều chỉnh, ghi chú phê duyệt/từ chối chứa thẻ `<script>` hoặc HTML nguy hiểm phải bị từ chối hoặc làm sạch an toàn, không được thực thi khi hiển thị.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép nhân viên kho (`WHS`) lập chứng từ đề nghị điều chỉnh (`PENDING`) cho một dòng hàng cụ thể thuộc một chứng từ nhập kho (`GRN-`) hoặc xuất kho (`GIN-`) đã xác nhận (`POSTED`) của lô đang `IN_STORAGE` thuộc đơn kho còn trạng thái `IN_PROGRESS`.
- **FR-002**: Hệ thống PHẢI phân loại rõ hai loại điều chỉnh được phép theo `POL-WHS-002` và `BR-12`: (a) **Điều chỉnh giảm nhập** (`INBOUND_DECREASE`) đối với lượng nhập ghi thừa trên phiếu nhập nguồn, và (b) **Điều chỉnh hoàn nhập xuất** (`OUTBOUND_RETURN`) đối với lượng xuất ghi thừa trên phiếu xuất nguồn.
- **FR-003**: Hệ thống TUYỆT ĐỐI KHÔNG cho phép lập điều chỉnh đối với chứng từ nguồn ở trạng thái nháp hoặc đã hủy, đơn đã `COMPLETED` hoặc `CANCELLED`, lô chưa `IN_STORAGE`, chuyển hàng sang lô/khách khác, thay đổi mã hàng hoặc đơn vị đếm (`BR-10`), hoặc dùng thay cho nghiệp vụ nhập bổ sung/xuất bổ sung thực tế mới.
- **FR-004**: Chứng từ đề nghị điều chỉnh PHẢI thu thập đầy đủ các trường bắt buộc theo `TPL-WHS-001`: lô hàng, chứng từ nguồn (`GRN-`/`GIN-`), dòng hàng nguồn, loại điều chỉnh, số lượng điều chỉnh là số nguyên dương đúng đơn vị đếm của dòng nguồn, lý do điều chỉnh rõ ràng, thời điểm đề nghị (theo `Asia/Ho_Chi_Minh`) và tệp bằng chứng tùy chọn (`PDF`/`JPG`/`PNG`, tối đa `5 MB` được kiểm tra định dạng và dung lượng ở phía máy chủ theo `NFR-07`).
- **FR-005**: Hệ thống PHẢI gán mã chứng từ điều chỉnh duy nhất do hệ thống tự cấp (định dạng `ADJ-YYYYMMDD-XXXXXX`), không cho sửa mã sau khi tạo (`BR-01`), đồng thời giữ nguyên 100% tính bất biến của chứng từ nhập/xuất nguồn (`BR-11`).
- **FR-006**: Tại thời điểm `WHS` lập đề nghị VÀ tại thời điểm `MGR` phê duyệt (`BR-12`), hệ thống PHẢI kiểm tra cả hai điều kiện:
  - Tổng số lượng đã điều chỉnh được duyệt (`POSTED`) cộng số lượng đề nghị hiện tại KHÔNG vượt quá số lượng gốc của dòng hàng trên chứng từ nguồn;
  - Riêng với **Điều chỉnh giảm nhập**, số lượng tồn hiện tại của dòng hàng trên lô PHẢI lớn hơn hoặc bằng số lượng điều chỉnh (cấm làm tồn âm hoặc giảm nhập ròng xuống dưới tổng lượng đã xuất).
- **FR-007**: Chứng từ điều chỉnh ở trạng thái `PENDING` KHÔNG được làm thay đổi số lượng tồn hiện tại của lô hoặc số lượng ròng trên dòng hàng trước khi được `MGR` phê duyệt.
- **FR-008**: Hệ thống PHẢI cung cấp hàng đợi và màn hình phê duyệt cho `MGR` thực hiện một trong hai quyết định: **Chấp nhận (`POSTED`)** hoặc **Từ chối (`REJECTED`)** kèm ghi chú/lý do quyết định, lưu rõ người duyệt và thời điểm quyết định.
- **FR-009**: Khi `MGR` **Chấp nhận** đề nghị điều chỉnh, hệ thống PHẢI thực hiện kiểm tra lại và cập nhật tồn kho nguyên tử (`NFR-05`): **Điều chỉnh giảm nhập** trừ đúng số lượng điều chỉnh vào tồn hiện tại (và cập nhật số liệu đối chiếu dòng hàng); **Điều chỉnh hoàn nhập xuất** cộng đúng số lượng điều chỉnh vào tồn hiện tại. Nếu kiểm tra lại không còn đủ điều kiện tại thời điểm duyệt, giao dịch bị từ chối hoàn toàn và chứng từ không chuyển `POSTED`.
- **FR-010**: Thao tác phê duyệt/từ chối phải hỗ trợ kiểm soát đồng thời và chống xử lý lặp (`NFR-05`): duyệt hoặc từ chối lại một chứng từ đã rời `PENDING` không sinh tác động tồn thứ hai và thông báo trạng thái hiện tại; hai yêu cầu duyệt đồng thời cạnh tranh cùng nguồn chỉ cho phép phần hợp lệ thành công.
- **FR-011**: Khi `MGR` **Từ chối** đề nghị điều chỉnh, hệ thống bắt buộc lý do từ chối, chuyển chứng từ sang `REJECTED`, không thay đổi tồn kho và không làm tiêu hao phần còn được phép điều chỉnh của chứng từ nguồn.
- **FR-012**: Mọi hành động lập đề nghị, phê duyệt, từ chối và tải tệp bằng chứng PHẢI ghi nhận nhật ký kiểm toán đầy đủ trên hồ sơ lô (`BR-17`: người thực hiện, vai trò, thời gian, hành động, trạng thái trước/sau, tóm tắt số lượng trước/sau và lý do).
- **FR-013**: Màn hình và dữ liệu tra cứu tồn (`WHS-04`) PHẢI tích hợp đầy đủ các chứng từ điều chỉnh vào sổ chứng từ hợp nhất và số liệu đối chiếu dòng hàng để bất kỳ người xem hợp lệ nào đều tái tính được số tồn hiện tại từ các phiếu nhập, phiếu xuất và điều chỉnh `POSTED`.
- **FR-014**: Hệ thống PHẢI kiểm soát phân quyền nghiêm ngặt trên máy chủ (`NFR-01`): chỉ `WHS` được lập đề nghị; chỉ `MGR` được phê duyệt/từ chối; `WHS`, `MGR`, `SAL`, `DSP` có quyền xem danh sách/chi tiết điều chỉnh và tải bằng chứng phục vụ đối chiếu vận hành; `FIN`, `ADM` và người dùng chưa đăng nhập bị từ chối truy cập các chức năng nghiệp vụ kho này; tra cứu công khai (`PUB-04`) tuyệt đối không làm rò rỉ thông tin điều chỉnh nội bộ (`BR-18`).
- **FR-015**: Dữ liệu đầu vào dạng văn bản (lý do đề nghị, ghi chú phê duyệt/từ chối, bộ lọc tìm kiếm) PHẢI được lọc/khử mã độc (`NFR-12`), giới hạn độ dài hợp lệ và giữ nguyên nội dung người dùng đã nhập khi phát sinh lỗi xác thực dữ liệu.

### Key Entities

- **Chứng từ điều chỉnh kho**: Đại diện cho một yêu cầu sửa sai số lượng gắn với đúng một lô hàng đang lưu, một đơn kho đang thực hiện, một dòng hàng nguồn và một chứng từ nhập hoặc xuất đã xác nhận. Thuộc tính chính gồm: mã chứng từ duy nhất, loại điều chỉnh (`giảm nhập` hoặc `hoàn nhập xuất`), liên kết chứng từ nguồn và dòng hàng nguồn, số lượng điều chỉnh nguyên dương, trạng thái (`Chờ duyệt` / `Đã ghi sổ` / `Từ chối`), lý do, thông tin tệp bằng chứng tùy chọn, người/thời gian đề nghị và người/thời gian/ghi chú quyết định của Quản lý.
- **Chứng từ nguồn (Phiếu nhập / Phiếu xuất đã xác nhận)**: Bản ghi gốc giữ nguyên bất biến; mỗi dòng nguồn cung cấp thông tin "đã ghi nhận gốc", "tổng đã điều chỉnh được duyệt" và "phần còn có thể điều chỉnh" để kiểm tra giới hạn `BR-12`.
- **Sổ chứng từ hợp nhất**: Nhật ký đối chiếu tồn kho hiển thị chứng từ điều chỉnh song song với phiếu nhập và phiếu xuất gốc, kèm tham chiếu mã phiếu nguồn và tác động cộng/trừ tồn ròng.
- **Nhật ký kiểm toán lô kho**: Lưu trữ lịch sử các sự kiện lập đề nghị, phê duyệt và từ chối điều chỉnh theo chuẩn `BR-17`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `100%` các kịch bản kiểm soát số lượng theo `BR-12` và `NEG-13` (chặn giảm nhập vượt tồn/dưới lượng đã xuất, chặn điều chỉnh cộng dồn vượt lượng chứng từ nguồn, chặn mở rộng trên đơn `COMPLETED`/`CANCELLED`) đều bị từ chối chính xác ở cả bước lập đề nghị và bước phê duyệt với thông báo lỗi rõ ràng, giữ `0` trường hợp tồn kho âm.
- **SC-002**: `100%` chứng từ điều chỉnh chỉ thay đổi tồn kho đúng một lần tại thời điểm `MGR` phê duyệt (`POSTED`); gửi lặp cùng thao tác phê duyệt hoặc duyệt đồng thời gây xung đột nguồn đều giữ nguyên tính toàn vẹn dữ liệu, không tạo tác động tồn kép (`NFR-05`).
- **SC-003**: Toàn bộ chứng từ nhập gốc, xuất gốc và điều chỉnh được liên kết và đối chiếu trên sổ chứng từ hợp nhất (`WHS-04`), cho phép tái tính khớp `100%` số tồn hiện tại của mọi dòng hàng thuộc lô mà không sửa đổi hay xóa chứng từ nguồn.
- **SC-004**: `100%` kiểm tra phân quyền vai trò (`WHS` chỉ lập, `MGR` chỉ duyệt/từ chối, `SAL`/`DSP` chỉ xem, `FIN`/`ADM`/ẩn danh bị chặn) và kiểm tra rò rỉ dữ liệu công khai (`PUB-04` / `BR-18`) đạt tiêu chuẩn bảo mật.
- **SC-005**: Nhân viên kho hoàn tất lập đề nghị điều chỉnh có lý do/bằng chứng và Quản lý hoàn tất xử lý trong hàng đợi phê duyệt trên một màn hình thao tác rõ ràng, thời gian phản hồi các thao tác tra cứu/phê duyệt thông thường dưới `2` giây theo mục tiêu hiệu năng nội bộ (`NFR-04`).

## Assumptions

- Vòng đời trạng thái của một chứng từ điều chỉnh tuân theo đúng quy định `05_Transshipment_Warehouse.pdf` và `00_Overall_SRS.pdf`: `PENDING` (chờ `MGR` quyết định) chuyển thành `POSTED` (đã chấp nhận và đã cập nhật tồn) hoặc `REJECTED` (bị từ chối); chưa mở thêm bước sửa lại hay rút lại chứng từ sau khi đã từ chối (nếu cần đề nghị mức khác hợp lệ, `WHS` lập chứng từ đề nghị điều chỉnh mới kèm mã riêng để bảo toàn dấu vết kiểm toán).
- Một chứng từ điều chỉnh nhắm vào **một dòng hàng trên một chứng từ nguồn** tại mỗi đề nghị nhằm bảo đảm phép đối chiếu tỷ lệ 1-1 rõ ràng giữa nguồn – số lượng còn lại – bằng chứng – quyết định `MGR`; trường hợp một phiếu có nhiều dòng sai lệch sẽ lập từng chứng từ điều chỉnh riêng theo từng dòng cần sửa.
- Chức năng chặn đóng lô khi còn điều chỉnh `PENDING` được bảo đảm bằng việc cung cấp sẵn truy vấn đếm/liệt kê chứng từ điều chỉnh `PENDING` theo lô để module kết thúc dịch vụ kho (`WHS-06`) sử dụng trực tiếp theo đúng `NEG-15`.
- Toàn bộ giao diện mới kế thừa bố cục chung hiện hành của hệ thống với thiết kế đồng bộ, tuân thủ múi giờ hiển thị `Asia/Ho_Chi_Minh` và sử dụng cơ chế xác thực người dùng sẵn có.
