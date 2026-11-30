# Feature Specification: Phân Công Phụ Trách và Nhật Ký Trao Đổi Yêu Cầu Dịch Vụ (SAL-03)

**Feature Branch**: `015-service-request-assignment`  
**Created**: 2026-11-28  
**Status**: Draft  
**Input**: User description: "/speckit-specify tạo module cho SAL-03" (tham chiếu `docs/02_Sales_and_Service_Orders.pdf` — Mục `SAL-03`, `SOP-SAL-001`, `TPL-SAL-002` và `docs/00_Overall_SRS.pdf` — `BR-16`, `BR-17`, `BR-18`, Mục 2, Mục 4.1, Mục 5, `NFR-01`, `NFR-06`, `NFR-08`, `NFR-12`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Phân công và điều chuyển người phụ trách yêu cầu (Priority: P1)

Là nhân viên kinh doanh (SAL) hoặc quản lý (MGR) theo dõi quy trình tiếp nhận, nhân viên kinh doanh cần gán hoặc điều chuyển đúng nhân sự kinh doanh đang hoạt động (`ACTIVE`) làm người phụ trách cho từng yêu cầu dịch vụ, đồng thời lọc được danh sách yêu cầu chưa có người phụ trách hoặc theo từng người phụ trách để không bỏ sót khách hàng mới.

**Why this priority**: Yêu cầu gửi từ website ban đầu chưa có người phụ trách (`UNASSIGNED`). Nếu không phân công rõ ràng và lọc được nhóm chưa phân công, các yêu cầu mới dễ bị bỏ sót hoặc nhiều nhân viên cùng liên hệ lặp lại với khách hàng.

**Independent Test**: Có thể kiểm thử độc lập bằng cách tạo một yêu cầu từ website chưa phân công, kiểm tra lọc "Chưa có người phụ trách" trên danh sách, gán cho nhân viên `SAL` đang `ACTIVE`, thử gán nhầm nhân sự thuộc vai trò khác hoặc đang `INACTIVE` để xác nhận bị từ chối, sau đó điều chuyển sang `SAL` khác với lý do và kiểm tra nhật ký thay đổi phân công.

**Acceptance Scenarios**:

1. **Given** danh sách yêu cầu có cả yêu cầu đã phân công và yêu cầu chưa phân công, **When** người dùng (`SAL` hoặc `MGR`) áp dụng bộ lọc "Chưa có người phụ trách" hoặc chọn lọc theo một nhân viên `SAL` cụ thể, **Then** danh sách chỉ hiển thị các yêu cầu khớp điều kiện phân công tương ứng và giữ nguyên các bộ lọc nguồn/dịch vụ/trạng thái khác.
2. **Given** một yêu cầu đang mở (`NEW`, `CLARIFYING` hoặc `QUOTING`), **When** nhân viên `SAL` chọn gán người phụ trách là tài khoản đang hoạt động (`ACTIVE`) và có vai trò `SAL`, **Then** hệ thống cập nhật người phụ trách mới cho yêu cầu và ghi nhận bản ghi kiểm toán theo `BR-17` (người thực hiện, thời điểm, người phụ trách trước/sau).
3. **Given** một yêu cầu đang có người phụ trách là nhân viên `SAL` A, **When** nhân viên `SAL` điều chuyển sang nhân viên `SAL` B (đang `ACTIVE`), **Then** hệ thống yêu cầu lý do điều chuyển (tối thiểu 3 ký tự), cập nhật người phụ trách thành `SAL` B và lưu đầy đủ lịch sử điều chuyển từ A sang B.
4. **Given** yêu cầu phân công nhắm vào tài khoản đang ngừng hoạt động (`INACTIVE`), không có vai trò `SAL`, hoặc yêu cầu đã ở trạng thái kết thúc (`CONFIRMED`, `CLOSED_LOST`), **When** thực hiện thao tác gán/đổi người phụ trách, **Then** hệ thống từ chối thao tác kèm thông báo lý do rõ ràng và giữ nguyên người phụ trách hiện tại.

---

### User Story 2 - Ghi nhận lịch sử trao đổi đa kênh kèm thời gian thực tế và việc cần tiếp theo (Priority: P1)

Là nhân viên kinh doanh, tôi muốn ghi nhận đầy đủ mỗi lần liên hệ với khách hàng (điện thoại, email, gặp trực tiếp), nội dung trao đổi, thời gian liên hệ thực tế và đầu việc cần theo dõi tiếp theo để mọi thành viên liên quan nắm được bối cảnh làm việc liền mạch.

**Why this priority**: Quá trình làm rõ nhu cầu và thương lượng báo giá có thể kéo dài qua nhiều cuộc gọi hoặc chuyển giao giữa các nhân viên; việc thiếu thời điểm thực tế và việc cần tiếp theo khiến chăm sóc khách hàng bị đứt gãy.

**Independent Test**: Có thể kiểm thử độc lập trên một yêu cầu hợp lệ bằng cách ghi nhận lần trao đổi qua `PHONE`/`EMAIL`/`MEETING` với thời gian thực tế trong quá khứ gần (ghi nhận muộn hợp lệ) và việc cần tiếp theo, thử nhập thời gian ở tương lai để xác nhận bị từ chối, và kiểm tra danh sách hiển thị đúng thứ tự thời gian kèm người tạo.

**Acceptance Scenarios**:

1. **Given** một yêu cầu chưa kết thúc (`NEW`, `CLARIFYING`, `QUOTING`), **When** nhân viên `SAL` ghi nhận một lần trao đổi hợp lệ với kênh liên hệ (`PHONE`, `EMAIL`, hoặc `MEETING`), nội dung trao đổi, thời gian liên hệ thực tế và việc cần tiếp theo (tùy chọn thời hạn nhắc), **Then** hệ thống lưu bản ghi với người tạo là nhân viên đăng nhập, thời gian thực tế và thời điểm ghi nhận lên hệ thống riêng biệt.
2. **Given** cuộc gọi với khách hàng diễn ra từ 2 giờ trước và bây giờ nhân viên mới nhập lại vào hệ thống, **When** nhân viên nhập thời gian liên hệ thực tế ở quá khứ gần đó, **Then** hệ thống cho phép lưu (hỗ trợ ghi nhận muộn theo quy ước SRS Mục 5) và vẫn lưu riêng dấu thời gian lúc nhấn lưu để phục vụ đối chiếu audit.
3. **Given** nhân viên nhập thời gian liên hệ thực tế nằm ở tương lai so với giờ hiện tại (`Asia/Ho_Chi_Minh`), **When** gửi yêu cầu lưu trao đổi, **Then** hệ thống từ chối thao tác theo quy tắc SRS Mục 5, giữ nguyên dữ liệu hợp lệ đã nhập và chỉ rõ trường cần sửa.
4. **Given** một yêu cầu đã có nhiều bản ghi trao đổi ở các thời điểm thực tế khác nhau, **When** `SAL` hoặc `MGR` xem chi tiết yêu cầu, **Then** nhật ký trao đổi hiển thị đầy đủ theo trình tự thời gian kèm tên người tạo, kênh liên hệ, thời gian thực tế, thời gian ghi nhận và việc cần tiếp theo.

---

### User Story 3 - Bảo toàn bất biến nhật ký trao đổi và bổ sung bản đính chính (Priority: P2)

Là nhân viên kinh doanh và quản lý kiểm soát chất lượng tư vấn, tôi cần đảm bảo các ghi nhận trao đổi đã lưu không bao giờ bị sửa hoặc xóa mất dấu vết, nhưng nhân viên vẫn có thể bổ sung bản đính chính gắn với bản ghi cũ khi phát hiện nhầm lẫn chi tiết.

**Why this priority**: Bảo đảm tính trung thực của chứng từ trao đổi nội bộ theo `BR-16`, `BR-17` và `TPL-SAL-002`, tránh trường hợp xóa hoặc sửa âm thầm gây sai lệch trách nhiệm khi khiếu nại.

**Independent Test**: Có thể kiểm thử độc lập bằng cách tạo một bản ghi trao đổi gốc, kiểm tra không có chức năng sửa/xóa bản ghi đó trên giao diện lẫn đầu vào xử lý, sau đó gửi một bản đính chính tham chiếu bản ghi gốc với nội dung cập nhật và lý do đính chính, rồi kiểm tra bản ghi gốc giữ nguyên nội dung cũ và bản đính chính hiển thị liên kết rõ ràng.

**Acceptance Scenarios**:

1. **Given** một bản ghi trao đổi đã được lưu thành công, **When** người dùng (kể cả người đã tạo bản ghi đó hay người dùng khác) tìm cách sửa trực tiếp hoặc xóa bản ghi đó, **Then** hệ thống từ chối mọi thao tác sửa/xóa và giữ nguyên toàn bộ nội dung ban đầu.
2. **Given** nhân viên `SAL` phát hiện sai sót trong bản ghi trao đổi đã lưu (ví dụ ghi nhầm địa điểm nhận hàng hoặc khung giờ khách hẹn), **When** nhân viên chọn tạo bản đính chính tham chiếu tới bản ghi gốc kèm lý do và nội dung đính chính, **Then** hệ thống lưu bản đính chính mới gắn liên kết tới bản ghi gốc, ghi nhận kiểm toán `BR-17` và hiển thị rõ ràng mối liên kết giữa bản gốc và bản đính chính mà không làm mất nội dung gốc.
3. **Given** một bản ghi đính chính lại tiếp tục cần bổ sung thêm thông tin, **When** nhân viên đính chính tham chiếu tới bản gốc (hoặc chuỗi đính chính), **Then** hệ thống chỉ cho phép đính chính trên các bản ghi thuộc cùng yêu cầu dịch vụ đó và không cho phép yêu cầu đã `CONFIRMED` hoặc `CLOSED_LOST` phát sinh thêm trao đổi/đính chính làm thay đổi dữ liệu đã đóng.

---

### User Story 4 - Bảo mật phân quyền nội bộ và cách ly khỏi tra cứu công khai PUB-04 (Priority: P1)

Là quản trị an toàn thông tin và quản lý kinh doanh, tôi cần đảm bảo mọi thông tin phân công người phụ trách và nhật ký trao đổi/đính chính chỉ hiển thị đúng vai trò được cấp quyền (`SAL` đọc và thao tác; `MGR` chỉ đọc giám sát) và hoàn toàn ẩn khỏi cổng tra cứu công khai của khách hàng (`PUB-04`).

**Why this priority**: Tuân thủ bắt buộc `BR-18` (không lộ ghi chú nội bộ ra cổng khách hàng) và `NFR-01` (mọi thao tác đọc/ghi nội bộ phải kiểm tra quyền tại tầng xử lý nghiệp vụ, ẩn nút UI không thay thế kiểm soát quyền).

**Independent Test**: Có thể kiểm thử độc lập bằng cách đăng nhập lần lượt bằng `MGR`, `DSP`, `WHS`, `FIN`, `ADM` và tra cứu công khai `PUB-04`: `MGR` đọc được phân công/trao đổi nhưng bị chặn mọi thao tác gán hoặc ghi trao đổi; các vai trò ngoài `SAL`/`MGR` bị từ chối truy cập; cổng `PUB-04` chỉ hiển thị trạng thái công khai của yêu cầu mà không chứa tên người phụ trách, ghi chú trao đổi, việc cần tiếp theo hay bản đính chính.

**Acceptance Scenarios**:

1. **Given** tài khoản có vai trò `MGR` (không đồng thời được gán vai trò `SAL`), **When** xem danh sách yêu cầu hoặc chi tiết nhật ký trao đổi và kiểm toán phân công, **Then** hệ thống cho phép xem đầy đủ ở chế độ chỉ đọc; nếu gửi yêu cầu gán người phụ trách, ghi trao đổi hoặc đính chính, hệ thống từ chối truy cập do thiếu quyền.
2. **Given** người dùng chưa đăng nhập hoặc có vai trò ngoài phạm vi Kinh doanh/Quản lý (`DSP`, `WHS`, `FIN`, `ADM`), **When** truy cập màn hình hoặc điểm cuối dữ liệu phân công và trao đổi của `SAL-03`, **Then** hệ thống từ chối truy cập và không trả về bất kỳ chi tiết trao đổi nội bộ nào.
3. **Given** một yêu cầu dịch vụ đã có người phụ trách `SAL`, nhiều ghi chú trao đổi, việc cần tiếp theo và bản đính chính, **When** khách hàng tra cứu yêu cầu đó tại cổng tra cứu công khai `PUB-04` bằng mã yêu cầu và token hợp lệ, **Then** kết quả trả về tuyệt đối không chứa tên/mã người phụ trách nội bộ, nội dung trao đổi, việc cần tiếp theo hay bản đính chính (`BR-18`).

---

### Edge Cases

- Hai nhân viên `SAL` đồng thời mở cùng một yêu cầu chưa phân công và cùng nhấn gán cho chính mình/người khác: hệ thống phát hiện xung đột phiên bản đồng thời (optimistic locking), chỉ một thao tác thành công, người thao tác sau nhận thông báo tải lại trạng thái phân công mới nhất thay vì ghi đè âm thầm (SRS Mục 5).
- Gán lại chính người hiện đang phụ trách yêu cầu (gán trùng người hiện tại): hệ thống thông báo không có thay đổi hoặc giữ nguyên trạng thái hợp lệ mà không sinh bản ghi kiểm toán giả/dư thừa.
- Nhập thời gian liên hệ thực tế rỗng khi ghi nhận trao đổi nhanh: hệ thống tự lấy thời điểm hiện tại (`Asia/Ho_Chi_Minh`) làm thời gian liên hệ thực tế để thao tác nhanh vẫn đáp ứng quy tắc không ở tương lai.
- Nội dung trao đổi hoặc việc cần tiếp theo có chứa thẻ HTML/script hoặc vượt quá giới hạn ký tự: hệ thống làm sạch ký tự nguy hiểm (`NFR-12`) và từ chối chuỗi quá ngắn hoặc vượt giới hạn, bảo toàn các giá trị hợp lệ người dùng đã nhập.
- Nhân viên `SAL` A trước đây phụ trách yêu cầu, sau đó bị chuyển trạng thái tài khoản sang `INACTIVE`: lịch sử các trao đổi cũ và lịch sử phân công trước đó vẫn giữ nguyên tên người thực hiện để tra cứu (`BR-16`), đồng thời hệ thống không cho gán nhân sự này cho các yêu cầu mới hoặc điều chuyển mới.
- Thao tác tạo bản đính chính trỏ sang mã bản ghi không tồn tại hoặc thuộc về một yêu cầu dịch vụ khác: hệ thống từ chối ngay để ngăn rò rỉ hoặc gắn nhầm dữ liệu chéo giữa hai khách hàng.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép nhân viên `SAL` gán người phụ trách cho yêu cầu dịch vụ ở trạng thái mở (`NEW`, `CLARIFYING`, `QUOTING`) và chỉ chấp nhận tài khoản đích đang hoạt động (`ACTIVE`) đồng thời có vai trò `SAL`.
- **FR-002**: Hệ thống PHẢI hỗ trợ điều chuyển người phụ trách từ nhân viên `SAL` hiện tại sang một nhân viên `SAL` hợp lệ khác, bắt buộc nhập lý do điều chuyển (3–500 ký tự) khi yêu cầu đã có người phụ trách trước đó, áp dụng kiểm soát xung đột cập nhật đồng thời và ghi nhận nhật ký kiểm toán `BR-17` (người thực hiện, thời điểm, giá trị trước/sau, lý do).
- **FR-003**: Hệ thống PHẢI cho phép từ chối gán hoặc điều chuyển người phụ trách khi yêu cầu đã đạt trạng thái kết thúc (`CONFIRMED` hoặc `CLOSED_LOST`), giữ nguyên lịch sử phân công đã chốt.
- **FR-004**: Hộp tiếp nhận yêu cầu PHẢI cung cấp bộ lọc theo trạng thái phân công gồm: lọc các yêu cầu "Chưa có người phụ trách" và lọc theo từng nhân viên `SAL` phụ trách cụ thể (có thể kết hợp với các bộ lọc nguồn, dịch vụ, trạng thái và tìm kiếm theo mã/SĐT/tên).
- **FR-005**: Hệ thống PHẢI cho phép nhân viên `SAL` ghi nhận bản ghi trao đổi trên các yêu cầu chưa kết thúc gồm: kênh liên hệ (`PHONE`, `EMAIL`, `MEETING` và hỗ trợ `OTHER` cho kênh phát sinh ngoài), nội dung trao đổi (3–2000 ký tự), thời gian liên hệ thực tế và việc cần tiếp theo (tùy chọn thời hạn nhắc lại).
- **FR-006**: Hệ thống PHẢI kiểm tra thời gian liên hệ thực tế không được nằm ở tương lai so với thời điểm hiện tại (`Asia/Ho_Chi_Minh`), cho phép ghi nhận muộn các liên hệ đã xảy ra trong quá khứ và lưu tách biệt hai mốc thời gian: thời gian liên hệ thực tế và thời gian ghi nhận lên hệ thống (SRS Mục 5).
- **FR-007**: Hệ thống PHẢI bảo đảm tính bất biến hoàn toàn đối với các bản ghi trao đổi đã lưu: không cho phép chỉnh sửa nội dung đã lưu hoặc xóa bản ghi trao đổi dưới bất kỳ hình thức nào (`BR-16`, `BR-17`).
- **FR-008**: Hệ thống PHẢI cho phép nhân viên `SAL` tạo **bản đính chính** gắn liên kết trực tiếp với một bản ghi trao đổi đã có thuộc cùng yêu cầu dịch vụ (bắt buộc nhập lý do/nội dung đính chính và cập nhật lại thông tin liên quan nếu cần) để hiệu đính mà vẫn giữ nguyên bản gốc hiển thị đối chiếu.
- **FR-009**: Giao diện chi tiết yêu cầu PHẢI hiển thị danh sách nhân sự `SAL` đang `ACTIVE` phục vụ chọn phân công và hiển thị dòng thời gian nhật ký trao đổi đầy đủ gồm: loại bản ghi (ghi nhận gốc hay đính chính tới bản nào), kênh liên hệ, người tạo, thời gian thực tế, thời gian lưu hệ thống, nội dung trao đổi và việc cần tiếp theo.
- **FR-010**: Hệ thống PHẢI kiểm tra quyền tại tầng xử lý nghiệp vụ (`NFR-01`): `SAL` được xem và thực hiện phân công/ghi trao đổi/đính chính; `MGR` được xem toàn bộ danh sách, bộ lọc phân công, nhật ký trao đổi và audit trail ở chế độ chỉ đọc (bị từ chối mọi thao tác ghi trừ khi tài khoản cũng mang vai trò `SAL`); các vai trò `DSP`, `WHS`, `FIN`, `ADM`, `GST` bị chặn toàn bộ truy cập.
- **FR-011**: Hệ thống PHẢI làm sạch dữ liệu văn bản người dùng nhập để ngăn thực thi script/HTML nguy hiểm (`NFR-12`) và bảo đảm không lộ bất kỳ dữ liệu phân công, ghi chú trao đổi, việc cần tiếp theo hay bản đính chính nào ra cổng tra cứu công khai `PUB-04` (`BR-18`).

### Key Entities *(include if feature involves data)*

- **ServiceRequest (Phân công phụ trách)**: Thực thể yêu cầu dịch vụ hiện có được quản lý phân công bởi mối liên kết người phụ trách đang hoạt động (`SAL`), kèm khóa phiên bản phục vụ kiểm soát ghi đè đồng thời và giữ nguyên lịch sử sau khi đóng/xác nhận.
- **Nhật Ký Trao Đổi & Đính Chính (`TPL-SAL-002`)**: Bản ghi bất biến lưu thông tin một lần trao đổi hoặc một bản đính chính thuộc một `ServiceRequest`, gồm: loại bản ghi (gốc hoặc đính chính), liên kết tới bản ghi gốc (nếu là bản đính chính), kênh liên hệ (`PHONE` / `EMAIL` / `MEETING` / `OTHER`), thời gian liên hệ thực tế, thời gian ghi nhận lên hệ thống, người tạo, nội dung trao đổi, việc cần tiếp theo, thời hạn dự kiến tiếp theo (tùy chọn) và thông tin bổ sung (nếu gắn đính chính làm rõ).
- **Assignment & Communication Audit Entry (`BR-17`)**: Bản ghi kiểm toán gắn với yêu cầu dịch vụ ghi nhận mỗi lần gán mới, điều chuyển người phụ trách (kèm người cũ → người mới và lý do), tạo bản ghi trao đổi hoặc tạo bản đính chính cùng tác nhân và thời điểm thực hiện.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% thao tác gán hoặc điều chuyển người phụ trách tới tài khoản không hợp lệ (`INACTIVE` hoặc không mang vai trò `SAL`) bị từ chối và không làm thay đổi người phụ trách hiện tại.
- **SC-002**: Nhân viên `SAL` lọc được danh sách các yêu cầu chưa có người phụ trách và hoàn thành thao tác phân công hoặc ghi nhận một lần trao đổi mới trong vòng dưới 1 phút trên màn hình danh sách/chi tiết yêu cầu (chuẩn `NFR-06` không tràn ngang tại độ phân giải 1366×768).
- **SC-003**: 100% thao tác ghi nhận liên hệ có thời gian thực tế ở tương lai bị từ chối, trong khi 100% bản ghi hợp lệ ghi nhận muộn đều bảo toàn cả thời gian thực tế lẫn thời gian lưu hệ thống.
- **SC-004**: 100% bản ghi trao đổi đã tạo giữ nguyên nguyên vẹn nội dung gốc qua mọi tình huống đính chính kế tiếp, đồng thời mọi truy cập trái quyền từ `MGR` (ghi), `DSP`/`ADM`/`GST` (đọc/ghi) và truy vấn công khai `PUB-04` (`BR-18`) đạt 0% rò rỉ dữ liệu nội bộ.

## Assumptions

- Việc tái sử dụng hoặc mở rộng mô hình nhật ký trao đổi gắn trực tiếp với thực thể tiếp nhận yêu cầu từ `SAL-02` giúp duy trì một dòng thời gian thống nhất trên cùng màn hình chi tiết yêu cầu (tránh phân mảnh thành nhiều bảng rời gây khó theo dõi cho nhân viên kinh doanh), đồng thời vẫn giữ nguyên toàn bộ các bản ghi làm rõ `TPL-SAL-002` đã có ở `SAL-02`.
- Mỗi yêu cầu dịch vụ tại một thời điểm có tối đa một người phụ trách chính (`SAL`); khi có người đồng xử lý hoặc bàn giao ca, nhân viên thực hiện điều chuyển phụ trách hoặc ghi rõ trao đổi kèm tên người thực hiện trong nhật ký.
- Quy định "một tài khoản có thể mang nhiều vai trò; `MGR` không thay thế `SAL` nếu chưa được gán vai trò `SAL`" trong SRS Mục 2 được áp dụng thống nhất: chỉ các tài khoản có quyền `SAL` mới thực hiện được thao tác ghi của `SAL-03`.
- Múi giờ chuẩn để kiểm tra "thời gian thực tế không ở tương lai" và hiển thị toàn bộ mốc thời gian cho người dùng là `Asia/Ho_Chi_Minh`.
