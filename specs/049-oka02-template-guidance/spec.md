# Feature Specification: OKA-02 Tìm Biểu Mẫu Và Hướng Dẫn Theo Tình Huống

**Feature Branch**: `[049-oka02-template-guidance]`

**Created**: 2026-12-02

**Status**: Draft

**Input**: User description: "/speckit-specify tạo module OKA-02"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Đề xuất biểu mẫu & danh sách trường cần chuẩn bị theo tình huống (Priority: P1)

Khi nhân viên (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`) nhập mô tả một tình huống nghiệp vụ tiếng Việt (ví dụ: *"Khách yêu cầu hủy đơn trước khi giao hàng"*, *"Xe bị hỏng giữa đường cần lập biên bản sự cố"*, *"Kiểm kê kho bị lệch 3 kiện cần điều chỉnh phiếu kho"*), hệ thống truy xuất đúng **top-3 biểu mẫu (Template) và hướng dẫn SOP liên quan ở trạng thái `ACTIVE`** mà vai trò đó có quyền đọc, kèm danh sách các trường cần chuẩn bị để xử lý tình huống.

**Why this priority**: Giúp nhân viên tìm ngay đúng biểu mẫu và các thông tin phải chuẩn bị cho từng tình huống vận hành thực tế mà không phải nhớ mã biểu mẫu hay tìm thủ công trong kho tài liệu.

**Independent Test**: Có thể kiểm thử độc lập bằng cách gửi một mô tả tình huống (ví dụ: hủy đơn trước thực hiện hoặc sự cố vận tải) và kiểm tra kết quả top-3 chứa đúng mã biểu mẫu/SOP `ACTIVE` cùng danh sách trường cần chuẩn bị.

**Acceptance Scenarios**:

1. **Given** kho tri thức có các biểu mẫu và hướng dẫn `ACTIVE` cho 6 phân hệ, **When** người dùng nhập mô tả tình huống hợp lệ, **Then** hệ thống trả về tối đa 3 cặp Template/SOP `ACTIVE` phù hợp nhất (kèm mã tài liệu, phiên bản, phân hệ) và danh sách các trường cần chuẩn bị.
2. **Given** một người dùng thuộc vai trò không có quyền xem biểu mẫu nội bộ của phân hệ khác (ví dụ: `DSP` tìm tình huống tài chính chỉ dành cho `FIN`/`MGR`), **When** hệ thống truy xuất gợi ý, **Then** hệ thống chỉ trả về các biểu mẫu mà vai trò người dùng có quyền đọc.

---

### User Story 2 - Phân loại 3 nhóm trường & không điền giả dữ liệu còn thiếu (Priority: P1)

Với mỗi biểu mẫu được đề xuất, hệ thống phân tách rõ các trường cần chuẩn bị thành **3 nhóm bắt buộc**: (1) **Trường lấy từ hệ thống** (ví dụ: mã đơn, mã chuyến, số tồn hiện tại), (2) **Trường người dùng nhập** (ví dụ: lý do hủy, mô tả sự cố, số lượng thực tế), và (3) **Trường cần phê duyệt** (ví dụ: xác nhận của `MGR` khi hoàn tiền/điều chỉnh vượt ngưỡng). Hệ thống tuyệt đối **không tự điền giả dữ liệu còn thiếu** vào biểu mẫu.

**Why this priority**: Đảm bảo nhân viên biết rõ dữ liệu nào đã có sẵn trên hệ thống, dữ liệu nào phải tự thu thập, và bước nào cần trình duyệt, đồng thời loại bỏ hoàn toàn rủi ro AI tự bịa giá trị giả.

**Independent Test**: Có thể kiểm thử độc lập bằng cách kiểm tra cấu trúc trường trả về cho một biểu mẫu đề xuất luôn phân loại đủ/rõ 3 nhóm (`SYSTEM`, `USER_INPUT`, `APPROVAL_REQUIRED`) và không chứa giá trị điền giả.

**Acceptance Scenarios**:

1. **Given** một biểu mẫu được đề xuất từ tình huống, **When** hệ thống trả về chi tiết biểu mẫu và hướng dẫn, **Then** mỗi trường cần chuẩn bị được gắn nhãn rõ ràng thuộc nhóm `SYSTEM` (lấy từ hệ thống), `USER_INPUT` (người dùng nhập), hoặc `APPROVAL_REQUIRED` (cần phê duyệt).
2. **Given** người dùng chưa cung cấp mã đơn hoặc số liệu cụ thể trong mô tả tình huống, **When** hệ thống tạo hướng dẫn chuẩn bị biểu mẫu, **Then** hệ thống để trống/đánh dấu cần bổ sung cho các trường thiếu, tuyệt đối không điền giả số liệu hay mã hồ sơ.

---

### User Story 3 - Liên kết phiên bản ACTIVE & cảnh báo khi mở tài liệu SUPERSEDED (Priority: P2)

Hệ thống luôn liên kết trực tiếp tới đúng phiên bản `ACTIVE` của biểu mẫu/SOP và **không bao giờ đề xuất phiên bản `SUPERSEDED` làm tài liệu hiện hành**. Nếu người dùng mở xem trực tiếp một tài liệu/biểu mẫu đang ở trạng thái `SUPERSEDED` (ví dụ qua mã cũ hoặc đường dẫn cũ), hệ thống hiển thị **cảnh báo nổi bật phiên bản đã hết hiệu lực** và cung cấp liên kết chuyển sang phiên bản `ACTIVE` thay thế (nếu có).

**Why this priority**: Ngăn nhân viên sử dụng nhầm biểu mẫu lỗi thời đã bị thay thế, bảo đảm tuân thủ quy trình hiện hành.

**Independent Test**: Có thể kiểm thử độc lập bằng cách nạp một cặp biểu mẫu có cùng mã với bản cũ `SUPERSEDED` và bản mới `ACTIVE`, xác nhận tìm kiếm chỉ đề xuất bản `ACTIVE`, còn khi mở trực tiếp bản `SUPERSEDED` hệ thống trả về cảnh báo hết hiệu lực kèm link tới bản `ACTIVE`.

**Acceptance Scenarios**:

1. **Given** một biểu mẫu có cả phiên bản `1.0` (`SUPERSEDED`) và phiên bản `2.0` (`ACTIVE`), **When** người dùng tìm biểu mẫu theo tình huống, **Then** kết quả đề xuất chỉ trả về phiên bản `2.0` (`ACTIVE`), không đề xuất bản `1.0` làm tài liệu hiện hành.
2. **Given** người dùng mở chi tiết một biểu mẫu đang có trạng thái `SUPERSEDED`, **When** hệ thống tải thông tin biểu mẫu đó, **Then** giao diện/API hiển thị cảnh báo *"Tài liệu đã hết hiệu lực (SUPERSEDED)"* kèm liên kết tới phiên bản `ACTIVE` hiện hành nếu tồn tại.

---

### Edge Cases

- Khi **mô tả tình huống quá ngắn hoặc không khớp với bất kỳ biểu mẫu `ACTIVE` nào**: hệ thống trả về danh sách gợi ý rỗng kèm thông báo *"Chưa tìm thấy biểu mẫu phù hợp trong tài liệu ACTIVE"* và gợi ý mô tả rõ hơn phân hệ/nghiệp vụ.
- Khi **công tắc tính năng `OKA02` đang tắt**: hệ thống từ chối thực thi AI một cách an toàn và thông báo rõ trạng thái tính năng đang tạm tắt.
- Khi **một biểu mẫu chỉ có bản `SUPERSEDED` mà chưa có bản `ACTIVE` thay thế**: hệ thống không đề xuất bản `SUPERSEDED` trong top-3 kết quả hiện hành; nếu mở trực tiếp mã cũ vẫn cảnh báo hết hiệu lực và ghi chú chưa có bản `ACTIVE` thay thế.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép người dùng thuộc 6 vai trò (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`) nhập mô tả tình huống tiếng Việt để tìm kiếm biểu mẫu và hướng dẫn SOP phù hợp.
- **FR-002**: Hệ thống PHẢI trả về tối đa **top-3** biểu mẫu/SOP ở trạng thái `ACTIVE` mà vai trò người dùng có quyền đọc, kèm lý do phù hợp và đường dẫn tới phiên bản `ACTIVE` hiện hành.
- **FR-003**: Hệ thống TUYỆT ĐỐI KHÔNG đề xuất phiên bản `SUPERSEDED` làm biểu mẫu/tài liệu hiện hành trong kết quả gợi ý.
- **FR-004**: Với mỗi biểu mẫu đề xuất, hệ thống PHẢI liệt kê các trường cần chuẩn bị và phân loại rõ thành 3 nhóm: **Lấy từ hệ thống (`SYSTEM`)**, **Người dùng nhập (`USER_INPUT`)**, và **Cần phê duyệt (`APPROVAL_REQUIRED`)**.
- **FR-005**: Hệ thống TUYỆT ĐỐI KHÔNG điền giả dữ liệu còn thiếu (mã hồ sơ, số tiền, số lượng, ngày giờ giả) vào biểu mẫu hướng dẫn.
- **FR-006**: Khi người dùng mở trực tiếp một biểu mẫu hoặc tài liệu ở trạng thái `SUPERSEDED`, hệ thống PHẢI hiển thị cảnh báo hết hiệu lực và liên kết tới phiên bản `ACTIVE` thay thế (nếu có).
- **FR-007**: Hệ thống PHẢI hỗ trợ công tắc bật/tắt `OKA02`, cơ chế dự phòng xác định khi dịch vụ AI không khả dụng, và ghi nhận nhật ký tương tác AI (`AIInteractionLog`).

### Key Entities *(include if feature involves data)*

- **Template Guidance Profile (Hồ sơ hướng dẫn biểu mẫu)**: Gắn với một `KnowledgeDocument` (`TEMPLATE` / `SOP`), lưu mã biểu mẫu, mục đích sử dụng theo tình huống, danh sách các trường cần chuẩn bị được phân nhóm (`SYSTEM`, `USER_INPUT`, `APPROVAL_REQUIRED`), phiên bản và trạng thái (`ACTIVE` / `SUPERSEDED`).
- **Situation Lookup Log (Nhật ký tra cứu tình huống)**: Ghi nhận mô tả tình huống, vai trò người tra cứu, top-3 biểu mẫu `ACTIVE` được đề xuất và kết quả tương tác.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Trên bộ tình huống chuẩn bao phủ các phân hệ vận hành, **top-3 kết quả truy xuất chứa đúng biểu mẫu/SOP cần dùng trong tối thiểu 95% trường hợp**.
- **SC-002**: **0%** trường hợp đề xuất phiên bản `SUPERSEDED` làm tài liệu hiện hành; **100%** lượt mở trực tiếp tài liệu `SUPERSEDED` hiển thị cảnh báo hết hiệu lực rõ ràng.
- **SC-003**: **100%** biểu mẫu đề xuất phân biệt rõ 3 nhóm trường (`SYSTEM`, `USER_INPUT`, `APPROVAL_REQUIRED`) và **0%** trường hợp tự điền giả dữ liệu còn thiếu.

## Assumptions

- `OKA-02` tái sử dụng kho tri thức `KnowledgeDocument` / `KnowledgeChunk` đã xây dựng ở `OKA-01` và mở rộng thêm cấu trúc danh mục trường cần chuẩn bị cho từng biểu mẫu (`TemplateGuidanceProfile`).
- Mức tự động hóa là `A0` (tham khảo): `OKA-02` chỉ gợi ý biểu mẫu và hướng dẫn chuẩn bị, không tự động tạo hoặc submit chứng từ nghiệp vụ.
