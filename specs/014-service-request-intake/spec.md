# Feature Specification: Sales Service Request Intake & Clarification (SAL-02)

**Feature Branch**: `[014-service-request-intake]`  
**Created**: 2026-11-28  
**Status**: Draft  
**Input**: User description: "tạo module SAL-02 trong @docs/02_Sales_and_Service_Orders.pdf" (`SAL-02`, `SOP-SAL-001`, `TPL-SAL-002`; `docs/00_Overall_SRS.pdf` - `Mục 4.1`, `BR-01`, `BR-02`, `BR-05`, `BR-10`, `BR-16`, `BR-17`, `BR-18`, `NFR-01`, `NFR-03`, `NFR-06`, `NFR-08`, `NFR-12`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Hộp yêu cầu tập trung & Tiếp nhận yêu cầu nội bộ (`INTERNAL`) đồng nhất với website (`WEBSITE`) (Priority: P1)

Là nhân viên kinh doanh (`SAL`), tôi muốn xem tập trung toàn bộ yêu cầu từ website (`WEBSITE`) và tạo mới yêu cầu nhập thủ công (`INTERNAL`) khi khách liên hệ qua điện thoại/email/trực tiếp để có một đầu mối xử lý chung, lọc/tìm kiếm/phân trang thuận tiện.

**Why this priority**: Giúp bộ phận kinh doanh không bỏ sót yêu cầu từ bất kỳ kênh nào (`WEBSITE` lẫn tiếp nhận trực tiếp) và bảo đảm dữ liệu đầu vào đồng chuẩn theo 3 nhóm dịch vụ ngay từ lúc tiếp nhận.

**Independent Test**: Đăng nhập bằng vai trò `SAL`, kiểm tra danh sách hiển thị đầy đủ mã yêu cầu, nguồn (`WEBSITE`/`INTERNAL`), loại dịch vụ, thông tin liên hệ, thời điểm (`Asia/Ho_Chi_Minh`), trạng thái và người phụ trách kèm lọc/tìm kiếm/phân trang; đồng thời tạo mới một yêu cầu `INTERNAL` (hỗ trợ cả 3 dịch vụ `Vận tải`, `Thuê xe`, `Kho`) và xác nhận thiếu trường bắt buộc sẽ báo lỗi bảo toàn dữ liệu nhập.

**Acceptance Scenarios**:

1. **Given** hệ thống đã tiếp nhận các yêu cầu từ `WEBSITE` và `INTERNAL`, **When** nhân viên `SAL` mở hộp yêu cầu dịch vụ (`1366×768`), **Then** danh sách hiển thị rõ mã yêu cầu, nguồn, loại dịch vụ, tên khách/người liên hệ/SĐT, thời điểm tiếp nhận (`Asia/Ho_Chi_Minh`), trạng thái hiện tại và người phụ trách (hoặc trạng thái chưa phân công), đồng thời cho phép lọc, tìm kiếm theo từ khóa và phân trang (`NFR-06`).
2. **Given** nhân viên `SAL` tạo mới yêu cầu nguồn `INTERNAL` cho một trong ba loại dịch vụ (`Vận tải`, `Thuê xe`, hoặc `Kho`), **When** điền đầy đủ các trường bắt buộc tương ứng theo quy tắc `PUB-02` (`BR-02`, `BR-10`, thời điểm dự kiến ở hiện tại/tương lai, SĐT hợp lệ) và gửi lưu, **Then** hệ thống cấp mã yêu cầu duy nhất (`BR-01`) với nguồn `INTERNAL`, trạng thái khởi tạo `NEW` và ghi nhận lịch sử tạo mới (`BR-17`).
3. **Given** nhân viên `SAL` nhập thiếu trường bắt buộc theo loại dịch vụ, sai khoảng thời gian dự kiến, số lượng kho không hợp lệ hoặc chứa ký tự kịch bản nguy hiểm (`NFR-12`), **When** gửi lưu yêu cầu `INTERNAL`, **Then** hệ thống từ chối tạo mới, chỉ rõ trường lỗi và giữ nguyên toàn bộ dữ liệu hợp lệ đã nhập.

---

### User Story 2 - Bảo toàn dữ liệu khách gửi ban đầu & Lưu thông tin làm rõ bổ sung trước khi báo giá (Priority: P1)

Là nhân viên kinh doanh (`SAL`), tôi muốn đối chiếu gắn hồ sơ khách hàng `ACTIVE`, bổ sung/làm rõ các chi tiết còn thiếu cho yêu cầu (`TPL-SAL-002`) dưới dạng bản ghi bổ sung có dấu vết người và thời điểm mà tuyệt đối không ghi đè mất thông tin khách hàng đã gửi ban đầu từ website.

**Why this priority**: Tuân thủ quy tắc bất biến chứng từ/nguồn gốc (`BR-17`) và tiêu chí bắt buộc của `SAL-02` nhằm giữ bằng chứng đối chiếu giữa nhu cầu gốc do khách gửi và nội dung đã trao đổi làm rõ trước khi chuyển sang lập báo giá.

**Independent Test**: Mở một yêu cầu nguồn `WEBSITE` có ghi nhận nhu cầu gốc; thử chuyển thẳng trạng thái từ `CLARIFYING` sang `QUOTING` khi chưa gắn khách hàng `ACTIVE` hoặc còn thiếu thông tin bắt buộc -> bị từ chối. Gắn một khách hàng `ACTIVE`, ghi bản làm rõ bổ sung theo `TPL-SAL-002` (ví dụ cập nhật thể tích/địa chỉ/giờ dự kiến chi tiết) -> kiểm tra thông tin gốc khách gửi ban đầu vẫn giữ nguyên vẹn, bản làm rõ hiển thị cùng người ghi/thời điểm, và sau đó đủ điều kiện chuyển sang `QUOTING`.

**Acceptance Scenarios**:

1. **Given** một yêu cầu nguồn `WEBSITE` có thông tin liên hệ và chi tiết dịch vụ ban đầu, **When** nhân viên `SAL` ghi nhận bản làm rõ bổ sung (thông tin dịch vụ cập nhật, kênh liên hệ, nội dung làm rõ), **Then** thông tin làm rõ được lưu thành bản ghi bổ sung kèm người tạo và thời điểm (`Asia/Ho_Chi_Minh`), trong khi toàn bộ dữ liệu gốc khách gửi ban đầu vẫn được giữ nguyên để đối chiếu.
2. **Given** một yêu cầu chưa được đối chiếu gắn với bất kỳ hồ sơ khách hàng nào (hoặc hồ sơ khách hàng được chọn đang ở trạng thái `INACTIVE` từ `SAL-01`), **When** `SAL` thực hiện gắn khách hàng hoặc tìm cách chuyển yêu cầu sang bước báo giá (`QUOTING`), **Then** hệ thống từ chối gắn khách `INACTIVE` và chặn chuyển sang `QUOTING` với thông báo yêu cầu phải gắn một khách hàng `ACTIVE` và đủ thông tin dịch vụ bắt buộc.
3. **Given** yêu cầu đã gắn hồ sơ khách hàng `ACTIVE` và hoàn thiện đầy đủ thông tin dịch vụ bắt buộc, **When** `SAL` lưu xác nhận hoàn tất làm rõ, **Then** yêu cầu sẵn sàng chuyển sang trạng thái chờ báo giá (`QUOTING`).

---

### User Story 3 - Kiểm soát vòng đời trạng thái yêu cầu (`Mục 4.1 SRS`) & Đóng hồ sơ có lý do (Priority: P1)

Là nhân viên kinh doanh (`SAL`), tôi muốn chuyển đổi trạng thái yêu cầu đúng trình tự quy định (`NEW` ➔ `CLARIFYING` ➔ `QUOTING` ➔ `CONFIRMED` hoặc đóng `CLOSED_LOST` kèm lý do) và được hệ thống ngăn chặn mọi thao tác chuyển trạng thái nhảy cóc hay đóng hồ sơ không lý do.

**Why this priority**: Ngăn ngừa việc lập báo giá khi yêu cầu chưa được làm rõ, bảo toàn dữ liệu yêu cầu đã đóng (`BR-16`), và ngăn việc hạ cấp sai quy trình các yêu cầu đã chốt đơn (`CONFIRMED`).

**Independent Test**: Trên một yêu cầu `NEW`, thử nhảy thẳng sang `QUOTING` hoặc `CONFIRMED` -> bị chặn. Chuyển `NEW` ➔ `CLARIFYING` -> hợp lệ. Trên `QUOTING`, thử quay về `CLARIFYING` -> hợp lệ; thử chuyển sang `CLOSED_LOST` khi không nhập lý do -> bị chặn; nhập lý do rõ ràng -> chuyển `CLOSED_LOST` thành công mà hồ sơ vẫn tra cứu được. Trên yêu cầu `CONFIRMED`, thử hạ về `CLARIFYING` hoặc `CLOSED_LOST` -> bị chặn hoàn toàn.

**Acceptance Scenarios**:

1. **Given** một yêu cầu ở trạng thái `NEW`, **When** `SAL` chuyển sang `CLARIFYING`, **Then** trạng thái chuyển thành công và ghi nhận lịch sử chuyển đổi (`BR-17`); ngược lại nếu cố gắng nhảy thẳng từ `NEW` sang `QUOTING` hoặc `CONFIRMED`, hệ thống từ chối ngay ở backend.
2. **Given** một yêu cầu ở trạng thái `NEW`, `CLARIFYING` hoặc `QUOTING` (chưa có báo giá được chấp thuận), **When** `SAL` chuyển sang `CLOSED_LOST` kèm lý do rõ ràng, **Then** yêu cầu chuyển sang `CLOSED_LOST`, lưu lại lý do và người/thời gian đóng (`BR-17`), đồng thời hồ sơ vẫn tồn tại để tra cứu (`BR-16`); nếu thiếu lý do, hệ thống từ chối chuyển trạng thái.
3. **Given** một yêu cầu ở trạng thái `QUOTING`, **When** `SAL` cần bổ sung thêm thông tin nhu cầu, **Then** hệ thống cho phép chuyển ngược về `CLARIFYING` kèm ghi chú lý do theo Mục 4.1 `SRS tổng thể`.
4. **Given** một yêu cầu đã đạt trạng thái `CONFIRMED` (đã phát sinh đơn dịch vụ), **When** có thao tác cố tình hạ về `NEW`, `CLARIFYING`, `QUOTING` hoặc đóng `CLOSED_LOST`, **Then** hệ thống từ chối tuyệt đối theo Mục 4.1 `SRS tổng thể`.

---

### User Story 4 - Xác minh thủ công cấp lại token khi khách mất (`NFR-03`) & Phân quyền / Bảo mật (`NFR-01`, `BR-18`) (Priority: P2)

Là nhân viên kinh doanh (`SAL`), khi khách hàng liên hệ báo mất hoặc nghi lộ token tra cứu, tôi muốn ghi nhận cụ thể phương thức xác minh danh tính thủ công và lý do để thu hồi token cũ ngay lập tức và cấp token mới hiển thị đúng một lần; đồng thời bảo đảm Quản lý (`MGR`) chỉ xem, các vai trò khác bị chặn và dữ liệu nội bộ không rò rỉ ra tra cứu công khai (`PUB-04`).

**Why this priority**: Hoàn chỉnh quy trình phục vụ khách mất token ngay trong màn hình xử lý yêu cầu `SAL-02` theo đúng chuẩn `NFR-03` & `NFR-08`, giữ chặt ranh giới quyền hạn giữa `SAL`, `MGR`, `DSP`, `ADM` và `GST`.

**Independent Test**: Từ màn hình chi tiết yêu cầu của `SAL-02`, chọn thao tác thu hồi/cấp lại token: bỏ trống phương thức xác minh thủ công -> bị chặn; nhập cả phương thức xác minh (ví dụ: `"Đã gọi đối chiếu SĐT đăng ký & điểm nhận hàng"`) và lý do -> thu hồi token cũ ngay lập tức, cấp token mới >= 128 bit hiển thị một lần (không lưu plaintext vào log hay lịch sử `BR-17`). Kiểm tra tài khoản `MGR` chỉ xem được danh sách/chi tiết ở chế độ đọc (`403` khi ghi), `DSP`/`ADM` bị chặn toàn bộ, và khách `PUB-04` không bao giờ thấy ghi chú làm rõ nội bộ hay lý do đóng/xác minh token.

**Acceptance Scenarios**:

1. **Given** khách hàng báo mất token tra cứu của một yêu cầu (`WEBSITE` hoặc `INTERNAL`), **When** `SAL` thực hiện thao tác cấp lại token từ chi tiết yêu cầu nhưng chưa chọn/nhập phương thức xác minh thủ công người liên hệ hoặc thiếu lý do, **Then** hệ thống từ chối cấp lại để bảo đảm an toàn theo `NFR-03`.
2. **Given** `SAL` đã nhập đầy đủ **phương thức xác minh thủ công** (ví dụ đối chiếu SĐT & tóm tắt hàng hóa) và **lý do**, **When** xác nhận thu hồi và cấp lại token, **Then** token cũ bị vô hiệu hóa ngay lập tức (không tra cứu được ở `PUB-04`), token mới được hiển thị một lần cho `SAL`, và nhật ký kiểm toán lưu người thực hiện, phương thức xác minh, lý do và thời điểm mà tuyệt đối không ghi token bản rõ vào log/audit (`NFR-03`, `NFR-08`).
3. **Given** người dùng có vai trò `MGR` truy cập phân hệ xử lý yêu cầu `SAL-02`, **When** xem danh sách, chi tiết, lịch sử làm rõ và lịch sử chuyển trạng thái, **Then** được phép đọc đầy đủ ở chế độ chỉ đọc; mọi hành động tạo yêu cầu nội bộ, gắn khách hàng, ghi làm rõ, đổi trạng thái hoặc thu hồi token đều bị chặn ở backend (`NFR-01`), và `DSP`/`ADM`/`GST` bị chặn cả xem lẫn sửa.
4. **Given** yêu cầu đã có bản ghi làm rõ bổ sung nội bộ, phương thức xác minh token và lý do đóng/hồ sơ khách hàng liên kết, **When** khách truy cập tra cứu công khai qua `PUB-04`, **Then** toàn bộ các thông tin trao đổi/làm rõ nội bộ, tên nhân viên kinh doanh và chi tiết xác minh tuyệt đối không xuất hiện trong phản hồi công khai (`BR-18`).

---

### Edge Cases

- **Xung đột chỉnh sửa hoặc chuyển trạng thái đồng thời (`Mục 5 SRS`):** Nếu hai nhân viên `SAL` cùng mở một yêu cầu `CLARIFYING` và một người vừa đóng `CLOSED_LOST` hoặc đổi trạng thái trước, thao tác lưu/đổi trạng thái tiếp theo trên phiên bản cũ phải bị từ chối và yêu cầu tải lại trạng thái mới nhất thay vì ghi đè âm thầm.
- **Yêu cầu `INTERNAL` cần tra cứu tiến độ công khai sau này:** Khi tạo yêu cầu nguồn `INTERNAL`, nếu `SAL` có nhu cầu cấp token tra cứu ban đầu cho khách qua kênh liên hệ trực tiếp hoặc cấp sau bằng thao tác xác minh thủ công, hệ thống phải hỗ trợ liền mạch theo `NFR-03` mà không lộ token qua URL/log.
- **Thay đổi loại dịch vụ sau khi phát hành báo giá (`BR-02`):** Trong giai đoạn `NEW`/`CLARIFYING` (chưa phát hành báo giá) có thể bổ sung chi tiết; nhưng nếu đã qua bước phát hành báo giá (`QUOTING` có báo giá), không cho tự ý đổi loại dịch vụ trên cùng hồ sơ mà phải đóng yêu cầu cũ với lý do và tạo yêu cầu mới có liên kết tham chiếu tới yêu cầu gốc.
- **Định dạng và ràng buộc dữ liệu làm rõ bổ sung:** Nếu thông tin làm rõ có thay đổi khối lượng ước tính (`kg`) hoặc khoảng thời gian dự kiến, khối lượng vẫn phải dương, thời gian kết thúc phải lớn hơn bắt đầu (`BR-07`), và đơn vị đếm kho tuân thủ `BR-10` (không cộng/quy đổi giữa các đơn vị khác nhau).
- **Bảo toàn yêu cầu `CLOSED_LOST`:** Không cho phép mở lại hoặc xóa cứng hồ sơ đã đóng; lịch sử đối chiếu khách gửi ban đầu, các bản làm rõ và lý do đóng vẫn truy xuất được cho mục đích thống kê/audit (`BR-16`, `BR-17`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cung cấp hộp yêu cầu tập trung hiển thị thống nhất cả hai nguồn `WEBSITE` và `INTERNAL`, với các cột thông tin: mã yêu cầu (`REQ-...`), nguồn, loại dịch vụ, thông tin liên hệ (tên khách/người liên hệ/SĐT), thời điểm tiếp nhận (`Asia/Ho_Chi_Minh`), trạng thái (`NEW`, `CLARIFYING`, `QUOTING`, `CONFIRMED`, `CLOSED_LOST`), hồ sơ khách hàng đã đối chiếu (nếu có), và người phụ trách; hỗ trợ lọc đa điều kiện, tìm kiếm theo mã/tên/SĐT và phân trang (`NFR-06`).
- **FR-002**: Hệ thống PHẢI cho phép nhân viên `SAL` tạo mới yêu cầu nguồn `INTERNAL` với đầy đủ các trường bắt buộc tương ứng theo 3 nhóm dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`) như `PUB-02` (`BR-02`, `BR-10`), cấp mã yêu cầu duy nhất bất biến (`BR-01`) ở trạng thái khởi tạo `NEW`, kiểm tra dữ liệu & chặn XSS (`NFR-12`), và bảo toàn dữ liệu nhập khi có lỗi.
- **FR-003**: Đối với yêu cầu nguồn `WEBSITE`, hệ thống PHẢI bảo toàn nguyên vẹn toàn bộ thông tin khách đã gửi ban đầu (tên khách hàng, người liên hệ, SĐT, email, ghi chú, chi tiết dịch vụ gốc và bằng chứng đồng ý dữ liệu); nghiêm cấm ghi đè làm mất dữ liệu nguồn gốc khách gửi.
- **FR-004**: Hệ thống PHẢI cho phép `SAL` ghi nhận các **bản ghi làm rõ bổ sung** (`RequestClarification` theo `TPL-SAL-002`) lưu tách biệt gắn với yêu cầu, gồm: người ghi, thời điểm (`Asia/Ho_Chi_Minh`), kênh tiếp xúc, nội dung trao đổi/làm rõ và thông tin dịch vụ bổ sung chuẩn hóa; bản ghi làm rõ đã lưu không bị xóa mất dấu (`BR-17`).
- **FR-005**: Hệ thống PHẢI cho phép `SAL` đối chiếu và gắn một hồ sơ khách hàng ở trạng thái `ACTIVE` (`SAL-01`) vào yêu cầu; TUYỆT ĐỐI từ chối gắn hồ sơ khách hàng ở trạng thái `INACTIVE`.
- **FR-006**: Hệ thống PHẢI kiểm tra điều kiện tiên quyết trước khi cho phép chuyển yêu cầu sang trạng thái chờ báo giá (`QUOTING`): yêu cầu BẮT BUỘC phải đã gắn một hồ sơ khách hàng `ACTIVE` và đầy đủ mọi thông tin dịch vụ bắt buộc theo loại dịch vụ tương ứng (`FREIGHT` / `RENTAL` / `WAREHOUSE`).
- **FR-007**: Hệ thống PHẢI thực thi nghiêm ngặt máy trạng thái yêu cầu theo Mục 4.1 `SRS tổng thể`: chỉ cho phép `NEW` ➔ `CLARIFYING` | `CLOSED_LOST`; `CLARIFYING` ➔ `QUOTING` | `CLOSED_LOST`; `QUOTING` ➔ `CLARIFYING` | `CLOSED_LOST` | `CONFIRMED` (khi đơn tạo thành công); mọi thao tác chuyển nhảy cóc hoặc hạ cấp `CONFIRMED` PHẢI bị từ chối ở backend.
- **FR-008**: Mọi thao tác đóng yêu cầu sang `CLOSED_LOST` PHẢI yêu cầu nhập lý do rõ ràng, không xóa cứng hồ sơ (`BR-16`), và không cho đóng khi đã có báo giá được chấp thuận hoặc đã xác nhận `CONFIRMED`; đồng thời hỗ trợ tham chiếu liên kết yêu cầu cũ khi cần tạo yêu cầu mới để đổi loại dịch vụ (`BR-02`).
- **FR-009**: Hệ thống PHẢI hỗ trợ thao tác thu hồi và cấp lại token tra cứu ngay trong quy trình xử lý `SAL-02` khi khách báo mất token: bắt buộc `SAL` nhập **phương thức xác minh thủ công người liên hệ** và **lý do**, thu hồi token cũ ngay lập tức, cấp token mới >= 128 bit hiển thị một lần, và ghi audit log có cách xác minh & lý do mà không lưu/log token bản rõ (`NFR-03`, `NFR-08`, `BR-17`).
- **FR-010**: Hệ thống PHẢI ghi nhận nhật ký chuyển đổi trạng thái/gắn khách hàng bất biến (`BR-17`) và áp dụng kiểm soát phiên bản (optimistic concurrency) khi cập nhật/đổi trạng thái yêu cầu để không ghi đè âm thầm thay đổi của người khác.
- **FR-011**: Phân quyền tại backend PHẢI được thực thi chặt chẽ theo `NFR-01`: `SAL` có quyền đọc và thao tác; `MGR` chỉ có quyền đọc danh sách, chi tiết, lịch sử làm rõ và audit; `DSP`, `ADM` và khách vãng lai (`GST`) bị từ chối toàn bộ truy cập hộp yêu cầu nội bộ.
- **FR-012**: Dữ liệu nội bộ của `SAL-02` (thông tin làm rõ nội bộ, tên nhân viên kinh doanh phụ trách/ghi nhận, cách xác minh thủ công cấp lại token, lý do đóng `CLOSED_LOST`) TUYỆT ĐỐI KHÔNG được trả về trên kênh tra cứu công khai `PUB-04` (`BR-18`).

### Key Entities *(include if feature involves data)*

- **Yêu cầu Dịch vụ (`ServiceRequest`)**: Mở rộng thực thể từ `PUB-02` với phiên bản đồng thời, liên kết tham chiếu tới yêu cầu gốc (khi tạo yêu cầu mới để đổi loại dịch vụ theo `BR-02`), thông tin người phụ trách, lý do đóng (`CLOSED_LOST`), và tách biệt hoàn toàn lớp dữ liệu gốc khách gửi so với lớp làm rõ bổ sung.
- **Bản ghi Làm rõ Yêu cầu (`ServiceRequestClarification`)**: Lưu bổ sung thông tin làm rõ nhu cầu dịch vụ theo `TPL-SAL-002` (người thực hiện, thời điểm, kênh liên hệ, nội dung trao đổi, thông số bổ sung đã chuẩn hóa) mà không ghi đè mất dữ liệu gốc ban đầu.
- **Nhật ký Xử lý Yêu cầu (`ServiceRequestAuditLog`)**: Ghi nhận bất biến mọi lần tạo mới nội bộ, đối chiếu gắn khách hàng, chuyển đổi trạng thái và đóng yêu cầu (`BR-17`), gồm trạng thái trước/sau, người thực hiện, lý do và thời điểm `Asia/Ho_Chi_Minh`.
- **Token Tra cứu & Nhật ký Xác minh (`RequestLookupToken` / `LookupTokenAuditLog`)**: Kết nối từ `PUB-03`, bổ sung trường ghi nhận phương thức xác minh danh tính thủ công khi `SAL` thu hồi/cấp lại token theo `NFR-03`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% yêu cầu nguồn `WEBSITE` và `INTERNAL` hiển thị thống nhất trong hộp yêu cầu `SAL` kèm lọc, tìm kiếm theo mã/tên/SĐT và phân trang ở `1366×768` với thời gian phản hồi dưới 2 giây (`NFR-04`, `NFR-06`).
- **SC-002**: 100% dữ liệu gốc của yêu cầu `WEBSITE` (tên, liên hệ, SĐT, chi tiết dịch vụ ban đầu) giữ nguyên 0% bị ghi đè sau khi `SAL` thêm bản ghi làm rõ bổ sung hoặc đối chiếu khách hàng.
- **SC-003**: 100% thao tác chuyển sang `QUOTING` khi chưa gắn khách hàng `ACTIVE` hoặc thiếu thông tin bắt buộc bị chặn ở backend; 100% thao tác chuyển trạng thái sai quy tắc Mục 4.1 SRS hoặc đóng `CLOSED_LOST` không lý do bị từ chối.
- **SC-004**: 100% thao tác cấp lại token khi khách mất đều bắt buộc nhập phương thức xác minh thủ công & lý do, vô hiệu hóa token cũ ngay lập tức và `0` token bản rõ xuất hiện trong nhật ký ứng dụng hay DB (`NFR-03`, `NFR-08`).
- **SC-005**: 100% truy cập trái quyền (`MGR` thực hiện thao tác ghi, `DSP`/`ADM`/`GST` đọc hoặc ghi) bị từ chối tại backend (`NFR-01`), và `0` thông tin làm rõ nội bộ/xác minh/lý do đóng bị lộ qua tra cứu công khai `PUB-04` (`BR-18`).

## Assumptions

- **Tách riêng nhiệm vụ phân công phụ trách chi tiết & trao đổi chăm sóc sang `SAL-03`**: Trong `02_Sales_and_Service_Orders.pdf`, cột "người phụ trách" được hiển thị trong danh sách của `SAL-02` (cho phép nhận/gán `SAL` cơ bản hoặc hiển thị thông tin người phụ trách hiện tại), trong khi luồng chuyên sâu về thay đổi người phụ trách nhiều cấp, lọc chưa phân công nâng cao và nhật ký liên hệ có bản đính chính (`Phone`/`Email`/`Meeting` & Next-action follow-up) thuộc phạm vi `SAL-03` kế tiếp.
- **Khách hàng mục tiêu cho `Quoting`**: Khi `SAL-02` hoàn thành bước làm rõ (`CLARIFYING` ➔ `QUOTING`), hồ sơ đã gắn `Customer` (`ACTIVE`) và đủ chi tiết dịch vụ chuẩn, sẵn sàng làm đầu vào trực tiếp cho module Báo giá `SAL-04` ở bước tiếp theo.
- **Yêu cầu `INTERNAL` và Token tra cứu**: Khi tạo mới yêu cầu `INTERNAL`, hệ thống mặc định vẫn có thể cấp/quản lý token tra cứu theo chuẩn `NFR-03` (hiển thị một lần cho `SAL` sau tạo mới nếu cần cung cấp cho khách, hoặc cấp sau khi khách yêu cầu).
