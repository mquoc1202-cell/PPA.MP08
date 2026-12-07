# Feature Specification: OKA-04 Trợ Lý Theo Ngữ Cảnh Hồ Sơ

**Feature Branch**: `[050-oka04-context-assistant]`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "/speckit-specify tạo module OKA-04"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Hỏi "bước tiếp theo hợp lệ là gì?" theo trạng thái thực tế của hồ sơ (Priority: P1)

Khi nhân viên (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`) đang mở màn hình chi tiết của một hồ sơ nghiệp vụ (**Đơn dịch vụ**, **Chuyến vận tải**, **Lô kho**, hoặc **Khoản phải thu / Thu tiền**), họ có thể kích hoạt trợ lý ngữ cảnh với mã hồ sơ và thông tin tối thiểu để hỏi *"bước tiếp theo hợp lệ là gì?"*. Hệ thống đối chiếu trạng thái thực tế hiện tại của hồ sơ với tài liệu quy định `ACTIVE`, phân biệt rõ **Rule cứng của hệ thống** (các điều kiện chuyển trạng thái bắt buộc theo SRS) và **Hướng dẫn vận hành** (SOP/biểu mẫu), đồng thời cung cấp checklist các bước hợp lệ.

**Why this priority**: Giúp nhân viên nắm ngay bước tiếp theo đúng quy trình trên từng hồ sơ cụ thể, tránh thao tác nhảy cóc trạng thái hoặc thiếu chứng từ bắt buộc.

**Independent Test**: Có thể kiểm thử độc lập bằng cách gọi trợ lý cho một hồ sơ chuyến vận tải ở trạng thái `IN_TRANSIT` (chưa có POD) và xác nhận kết quả nêu rõ rule cứng bắt buộc phải upload POD trước khi sang `DELIVERED`/`COMPLETED`, không đề xuất nhảy thẳng sang `COMPLETED`.

**Acceptance Scenarios**:

1. **Given** một hồ sơ thuộc một trong các đối tượng (`ORDER`, `TRIP`, `WAREHOUSE_LOT`, `RECEIVABLE`), **When** người dùng hỏi *"bước tiếp theo hợp lệ là gì?"*, **Then** hệ thống trả về danh sách bước tiếp theo hợp lệ đúng theo máy trạng thái SRS, phân tách rõ mục **Rule cứng hệ thống** và **Hướng dẫn vận hành** kèm trích dẫn tài liệu `ACTIVE`.
2. **Given** hồ sơ đang ở trạng thái cuối (ví dụ: `COMPLETED` hoặc đã tất toán `PAID`) hoặc trạng thái bị khóa/hủy (`CANCELLED`), **When** người dùng hỏi bước tiếp theo, **Then** hệ thống thông báo không còn bước chuyển trạng thái tiếp theo và chỉ hiển thị các thao tác tra cứu/lịch sử hợp lệ.

---

### User Story 2 - Chỉ hiển thị liên kết thao tác theo quyền & không tự ý thay đổi dữ liệu (Priority: P1)

Trợ lý `OKA-04` hoạt động ở mức tự động hóa **A0 (chỉ tham khảo)**: tuyệt đối không tự gọi thao tác làm thay đổi dữ liệu nghiệp vụ (không đổi trạng thái đơn/chuyến/lô, không ghi sổ tồn kho hay thu tiền). Mọi checklist và liên kết thao tác gợi ý đều phải lọc đúng theo vai trò của người đang hỏi; người dùng không có quyền thực hiện thao tác đó sẽ chỉ thấy thông tin tham khảo mà không thấy nút/liên kết thực thi trái quyền.

**Why this priority**: Bảo đảm an toàn dữ liệu vận hành và tuân thủ nghiêm ngặt phân quyền (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`).

**Independent Test**: Có thể kiểm thử độc lập bằng cách hỏi bước tiếp theo cho cùng một chuyến hàng `UNASSIGNED` dưới vai trò `DSP` (thấy liên kết điều phối/gán xe) và dưới vai trò `SAL` (chỉ thấy chế độ tham khảo, không có liên kết gán xe).

**Acceptance Scenarios**:

1. **Given** một chuyến hàng ở trạng thái `UNASSIGNED`, **When** `DSP` hỏi bước tiếp theo, **Then** checklist bao gồm liên kết thao tác điều phối/gán xe; **When** `SAL` hỏi cùng chuyến đó, **Then** hệ thống không hiển thị liên kết thao tác điều phối mà `SAL` không có quyền.
2. **Given** bất kỳ yêu cầu nào gửi tới `OKA-04`, **When** trợ lý xử lý xong, **Then** trạng thái, phiên bản và dữ liệu của hồ sơ gốc (`ORDER`, `TRIP`, `WAREHOUSE_LOT`, `RECEIVABLE`) vẫn giữ nguyên 100%.

---

### User Story 3 - Phát hiện ngữ cảnh cũ (Stale Context) & yêu cầu tải lại khi dữ liệu đã đổi (Priority: P2)

Khi màn hình của người dùng truyền lên thông tin ngữ cảnh lúc mở trang (trạng thái hoặc số phiên bản lúc mở màn hình) nhưng trong lúc đó dữ liệu thực tế trong hệ thống đã bị thay đổi bởi người khác hoặc tiến trình khác, trợ lý phát hiện sự sai lệch ngữ cảnh này và **yêu cầu người dùng tải lại trang** thay vì tư vấn dựa trên context cũ.

**Why this priority**: Ngăn ngừa nhân viên hành động dựa trên hướng dẫn lỗi thời khi hồ sơ đã chuyển sang trạng thái khác.

**Independent Test**: Có thể kiểm thử độc lập bằng cách gửi yêu cầu tới `OKA-04` với trạng thái/version cũ hơn trạng thái hiện tại trong cơ sở dữ liệu và kiểm tra hệ thống trả về cờ cảnh báo yêu cầu tải lại (`stale_context = true`).

**Acceptance Scenarios**:

1. **Given** người dùng mở màn hình khi hồ sơ đang ở trạng thái `UNASSIGNED` (hoặc `version = 1`), sau đó hồ sơ chuyển sang `ASSIGNED` (hoặc `version = 2`), **When** người dùng bấm hỏi `OKA-04` từ tab cũ, **Then** trợ lý phát hiện ngữ cảnh cũ, đánh dấu `stale_context = true`, và hiển thị thông báo yêu cầu tải lại màn hình thay vì trả checklist của trạng thái cũ.

---

### Edge Cases

- Khi **mã hồ sơ không tồn tại** hoặc người dùng **không có quyền xem loại hồ sơ đó**: hệ thống từ chối an toàn và không làm lộ thông tin hồ sơ.
- Khi **hồ sơ có ngoại lệ hoặc điều kiện chặn** (ví dụ: chuyến hàng có sự cố chưa đóng, hoặc đơn đã bắt đầu thực hiện nên không còn được hủy theo `BR-15`, hoặc khoản thu đã `POSTED`): checklist phải nêu rõ điều kiện chặn theo rule cứng SRS và tuyệt đối không gợi ý chuyển trạng thái trái quy định.
- Khi **công tắc tính năng `OKA04` đang tắt**: hệ thống từ chối thực thi một cách an toàn và thông báo tính năng đang tạm tắt.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI hỗ trợ hỏi *"bước tiếp theo hợp lệ là gì?"* cho tối thiểu 4 nhóm hồ sơ nghiệp vụ: **Đơn dịch vụ (`ORDER`)**, **Chuyến vận tải (`TRIP`)**, **Lô kho (`WAREHOUSE_LOT`)**, và **Khoản phải thu (`RECEIVABLE`)**.
- **FR-002**: Hệ thống PHẢI đọc trạng thái và điều kiện thực tế mới nhất của hồ sơ từ hệ thống (không tin cậy mù quáng dữ liệu phía client) và kết hợp với tài liệu quy định `ACTIVE`.
- **FR-003**: Kết quả trả về PHẢI phân biệt rõ **Rule cứng của hệ thống** (ràng buộc SRS/state machine) và **Hướng dẫn vận hành** (SOP/biểu mẫu liên quan), kèm checklist các bước hợp lệ.
- **FR-004**: Checklist TUYỆT ĐỐI KHÔNG được đề xuất chuyển trạng thái trái với máy trạng thái SRS (ví dụ: không nhảy cóc từ `UNASSIGNED` sang `DELIVERED`, không chuyển `COMPLETED` khi thiếu POD, không cho hủy đơn sau khi đã thực hiện).
- **FR-005**: Trợ lý TUYỆT ĐỐI KHÔNG tự gọi thao tác làm thay đổi dữ liệu; các liên kết thao tác gợi ý chỉ hiển thị khi vai trò của người dùng có quyền thực hiện.
- **FR-006**: Khi trạng thái hoặc phiên bản thực tế của hồ sơ đã thay đổi so với ngữ cảnh lúc mở màn hình (`expected_status` / `expected_version`), hệ thống PHẢI đánh dấu `stale_context = true` và yêu cầu tải lại thay vì dùng context cũ.
- **FR-007**: Hệ thống PHẢI hỗ trợ công tắc `OKA04`, truyền dữ liệu tối thiểu (data minimization), và ghi nhận nhật ký tương tác AI (`AIInteractionLog`).

### Key Entities *(include if feature involves data)*

- **Contextual Guidance Response (Phản hồi hướng dẫn theo ngữ cảnh)**: Gồm loại hồ sơ (`entity_type`), mã hồ sơ (`entity_code`), trạng thái thực tế (`current_status`), cờ ngữ cảnh cũ (`stale_context`), danh sách **Rule cứng hệ thống**, danh sách **Hướng dẫn vận hành**, **Checklist bước tiếp theo hợp lệ** (kèm liên kết thao tác theo quyền), và trích dẫn tài liệu `ACTIVE`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: **100%** các trạng thái chính và trạng thái ngoại lệ được kiểm thử không bao giờ đề xuất chuyển trạng thái trái SRS.
- **SC-002**: **100%** trường hợp ngữ cảnh màn hình bị cũ (`expected_status` hoặc `expected_version` lệch với dữ liệu hiện tại) đều được phát hiện và yêu cầu tải lại.
- **SC-003**: **0%** trường hợp `OKA-04` làm thay đổi dữ liệu nghiệp vụ hoặc hiển thị liên kết thao tác trái quyền của vai trò đang đăng nhập.

## Assumptions

- `OKA-04` sử dụng nguồn tài liệu `ACTIVE` từ `KnowledgeDocument` (`OKA-01` / `OKA-02`) kết hợp với bảng quy tắc trạng thái SRS chuẩn của hệ thống (`ORDER`, `TRIP`, `WAREHOUSE_LOT`, `RECEIVABLE`).
- Việc hiển thị trợ lý trên giao diện web có thể dùng trang/widget tra cứu ngữ cảnh chung (`/knowledge/context`) hoặc nút hỏi nhanh trên các màn hình hồ sơ tương ứng.
