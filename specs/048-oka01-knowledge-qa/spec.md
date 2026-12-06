# Feature Specification: OKA-01 Trợ Lý Tri Thức Nghiệp Vụ — Hỏi Đáp Theo Vai Trò Có Trích Dẫn

**Feature Branch**: `[048-oka01-knowledge-qa]`

**Created**: 2026-12-02

**Status**: Draft

**Input**: User description: "/speckit-specify tạo module OKA-01"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Hỏi đáp nghiệp vụ tiếng Việt có trích dẫn nguồn và cấu trúc chuẩn (Priority: P1)

Nhân viên thuộc sáu vai trò (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`) đặt câu hỏi tiếng Việt về quy định, quy trình vận hành hoặc biểu mẫu cần dùng. Hệ thống truy xuất các đoạn tài liệu phù hợp từ kho tri thức (`Business_Documents`), trả lời ngắn gọn theo thứ tự: **policy/rule áp dụng trước, SOP thực hiện sau, và biểu mẫu (template) cần dùng**. Mọi kết luận nghiệp vụ quan trọng đều phải gắn trích dẫn (`citation`) tới mã tài liệu, phiên bản và mục/đoạn cụ thể để người dùng bấm mở xem đúng đoạn nguồn.

**Why this priority**: Đây là giá trị cốt lõi giúp nhân viên tra cứu chính xác quy định hiện hành mà không phải mở thủ công hàng chục file tài liệu, đồng thời đảm bảo mức tự động hóa `A0` (tham khảo có căn cứ, con người chịu trách nhiệm quyết định).

**Independent Test**: Có thể kiểm thử độc lập bằng cách nạp kho tài liệu mẫu gồm Policy, SOP và Template, gửi câu hỏi tiếng Việt hợp lệ và kiểm tra câu trả lời có đủ cấu trúc (Policy → SOP → Template) kèm trích dẫn mã tài liệu, phiên bản và đoạn nguồn xem được.

**Acceptance Scenarios**:

1. **Given** kho tri thức đã nạp tài liệu Policy, SOP và Template ở trạng thái `ACTIVE`, **When** nhân viên đặt câu hỏi tiếng Việt (ví dụ: điều kiện hủy đơn, quy trình xử lý sự cố, điều chỉnh tồn kho), **Then** hệ thống trả về câu trả lời ngắn gọn chỉ rõ policy/rule trước, SOP thực hiện sau, template cần dùng, và 100% kết luận nghiệp vụ có citation hợp lệ (mã tài liệu, phiên bản, mục/đoạn).
2. **Given** một câu trả lời có gắn citation, **When** người dùng chọn xem nguồn của citation đó, **Then** hệ thống hiển thị đúng đoạn văn bản gốc từ tài liệu tương ứng mà không trộn nội dung từ phiên bản khác.

---

### User Story 2 - Kiểm soát quyền truy cập tài liệu theo vai trò & xử lý nguồn thiếu / mâu thuẫn (Priority: P1)

Hệ thống chỉ truy xuất những tài liệu mà vai trò của người hỏi được phép đọc; tuyệt đối không làm lộ nội dung hoặc trích dẫn từ tài liệu trái quyền. Khi các nguồn có mâu thuẫn, hệ thống ưu tiên tài liệu `ACTIVE` mới nhất theo quy tắc quản lý tài liệu và nêu rõ điểm mâu thuẫn để Process Owner xử lý. Khi không đủ nguồn căn cứ, hệ thống trả lời **"chưa đủ căn cứ"** kèm danh sách thông tin cần bổ sung, tuyệt đối không bịa hoặc tự tạo quy định mới.

**Why this priority**: Ngăn ngừa rò rỉ tài liệu nội bộ trái phân quyền và loại bỏ rủi ro AI "bịa quy định" (hallucination) gây sai sót vận hành.

**Independent Test**: Có thể kiểm thử độc lập bằng cách tạo tài liệu giới hạn quyền đọc (ví dụ: chỉ `FIN`/`MGR`), đăng nhập vai trò khác (`DSP` hoặc `SAL`) hỏi về nội dung đó và xác nhận không lộ nguồn trái quyền; đồng thời kiểm tra câu hỏi ngoài phạm vi tài liệu trả về *"chưa đủ căn cứ"*.

**Acceptance Scenarios**:

1. **Given** một tài liệu có phân quyền chỉ cho phép `FIN` và `MGR` đọc, **When** người dùng vai trò `DSP` đặt câu hỏi liên quan đến tài liệu đó, **Then** hệ thống không truy xuất và không tiết lộ bất kỳ nội dung hay mã trích dẫn nào từ tài liệu trái quyền.
2. **Given** hai tài liệu cùng đề cập một quy định nhưng có trạng thái `ACTIVE` và `SUPERSEDED` mâu thuẫn nhau, **When** người dùng đặt câu hỏi, **Then** hệ thống ưu tiên áp dụng tài liệu `ACTIVE` và ghi chú mâu thuẫn để Process Owner kiểm tra.
3. **Given** câu hỏi nằm ngoài kho tri thức hoặc thiếu dữ kiện để kết luận, **When** hệ thống xử lý truy vấn, **Then** hệ thống trả lời rõ *"chưa đủ căn cứ"*, liệt kê thông tin cần bổ sung và không tự suy diễn quy định mới.

---

### User Story 3 - Gửi phản hồi đúng/sai/thiếu & giám sát chất lượng tri thức (Priority: P2)

Sau mỗi câu trả lời, người dùng có thể gửi phản hồi đánh dấu câu trả lời là **Đúng**, **Sai** hoặc **Thiếu** kèm ghi chú tùy chọn. Đồng thời, `MGR` hoặc `ADM` có thể theo dõi thống kê tỷ lệ phản hồi, số câu trả lời *"chưa đủ căn cứ"* và mức độ phủ nguồn theo từng phân hệ.

**Why this priority**: Cung cấp vòng phản hồi thực tế để Process Owner cải thiện kho tài liệu, phát hiện khoảng trống tri thức và đo lường chất lượng vận hành.

**Independent Test**: Có thể kiểm thử độc lập bằng cách gửi phản hồi `CORRECT` / `INCORRECT` / `INCOMPLETE` cho một lượt hỏi đáp và kiểm tra `MGR` xem được số liệu thống kê tổng hợp.

**Acceptance Scenarios**:

1. **Given** người dùng đã nhận được một câu trả lời từ `OKA-01`, **When** người dùng gửi phản hồi **Đúng**, **Sai** hoặc **Thiếu** kèm ghi chú, **Then** hệ thống lưu trạng thái phản hồi gắn với lượt hỏi đáp đó.
2. **Given** hệ thống có dữ liệu hỏi đáp và phản hồi, **When** `MGR` hoặc `ADM` truy cập báo cáo chất lượng `OKA-01`, **Then** hệ thống trả về tổng lượt hỏi, tỷ lệ phản hồi đúng/sai/thiếu và tỷ lệ câu *"chưa đủ căn cứ"*; các vai trò khác không truy cập được báo cáo này.

---

### Edge Cases

- Khi **chỉ có tài liệu `SUPERSEDED` (đã hết hiệu lực)** cho một chủ đề và chưa có bản `ACTIVE` thay thế: hệ thống không dùng bản `SUPERSEDED` làm quy định hiện hành mà cảnh báo phiên bản đã hết hiệu lực và đánh dấu cần Process Owner xác nhận.
- Khi người dùng gửi câu hỏi **rỗng, quá ngắn hoặc chứa ký tự tấn công chỉ dẫn (prompt injection)**: hệ thống từ chối an toàn hoặc bỏ qua chỉ dẫn độc hại, không làm lộ prompt hệ thống hay tài liệu trái quyền.
- Khi **dịch vụ AI bên ngoài tắt hoặc lỗi/timeout**: hệ thống hỗ trợ cơ chế dự phòng tìm kiếm đoạn trích dẫn liên quan từ chỉ mục tài liệu nội bộ hoặc thông báo an toàn mà không sập trang.
- Khi kho tài liệu **chưa được nạp (index rỗng)**: hệ thống trả về *"chưa đủ căn cứ"* và hướng dẫn liên hệ quản trị viên/Process Owner nạp tài liệu.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép người dùng thuộc 6 vai trò (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`) đặt câu hỏi nghiệp vụ bằng tiếng Việt.
- **FR-002**: Hệ thống PHẢI áp dụng kiểm soát truy cập theo vai trò ở tầng truy xuất tài liệu, đảm bảo người dùng CHỈ nhận được đoạn trích từ các tài liệu mà vai trò của họ có quyền đọc.
- **FR-003**: Hệ thống PHẢI giữ nguyên cấu trúc nguồn khi lập chỉ mục (mã tài liệu, phiên bản, trạng thái hiệu lực `ACTIVE`/`SUPERSEDED`, ngày hiệu lực, phân loại quyền đọc, tiêu đề mục/đoạn) và KHÔNG trộn nội dung giữa hai phiên bản/tài liệu khác nhau.
- **FR-004**: Câu trả lời PHẢI ngắn gọn, trình bày rõ **policy/rule trước, SOP thực hiện sau, template cần dùng**, và mọi kết luận nghiệp vụ quan trọng PHẢI có trích dẫn (`citation`) định vị được tới mã tài liệu, phiên bản và mục/đoạn nguồn.
- **FR-005**: Khi phát hiện nguồn mâu thuẫn, hệ thống PHẢI ưu tiên tài liệu `ACTIVE` mới nhất và nêu rõ mâu thuẫn để Process Owner xử lý.
- **FR-006**: Khi không đủ nguồn hỗ trợ, hệ thống PHẢI trả lời **"chưa đủ căn cứ"**, liệt kê thông tin cần bổ sung và TUYỆT ĐỐI KHÔNG tự tạo quy định mới.
- **FR-007**: Hệ thống PHẢI cho phép người dùng mở xem đúng đoạn nguồn được trích dẫn và gửi phản hồi **Đúng / Sai / Thiếu** (`CORRECT` / `INCORRECT` / `INCOMPLETE`).
- **FR-008**: Hệ thống PHẢI cung cấp công tắc bật/tắt tính năng (`OKA01`) và ghi nhận nhật ký tương tác AI mà không lưu toàn bộ nội dung tài liệu nội bộ nhạy cảm vào log nếu không cần thiết.
- **FR-009**: Hệ thống PHẢI cung cấp thống kê chất lượng hỏi đáp (`OKA-01`) dành riêng cho vai trò `MGR` và `ADM`.

### Key Entities *(include if feature involves data)*

- **Knowledge Document (Tài liệu tri thức)**: Đại diện cho một văn bản Policy, SOP, Template, FAQ trong `Business_Documents`, gồm mã tài liệu, tiêu đề, loại tài liệu, phiên bản, trạng thái hiệu lực (`ACTIVE` / `SUPERSEDED`), ngày hiệu lực, phân hệ liên quan và danh sách vai trò được phép đọc.
- **Knowledge Chunk (Đoạn tri thức)**: Đơn vị đoạn văn/mục đã được tách từ một phiên bản tài liệu cụ thể (không trộn giữa hai phiên bản), giữ nguyên đường dẫn mục/heading và nội dung để truy xuất và hiển thị khi người dùng mở đoạn nguồn.
- **Knowledge QA Session / Turn (Lượt hỏi đáp tri thức)**: Ghi nhận câu hỏi của người dùng, vai trò người hỏi, danh sách citation được truy xuất, câu trả lời có cấu trúc (Policy / SOP / Template), cờ `insufficient_evidence` (*chưa đủ căn cứ*), cảnh báo mâu thuẫn, và phản hồi (`CORRECT` / `INCORRECT` / `INCOMPLETE`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Trên bộ kiểm thử ít nhất 80 câu hỏi bao phủ cả 6 phân hệ và các câu không trả lời được, độ phủ truy xuất `Recall@5` đạt tối thiểu `0.90` đối với các câu có nguồn chuẩn.
- **SC-002**: Tối thiểu `85%` câu trả lời đạt tiêu chuẩn đúng và được nguồn hỗ trợ; `100%` câu trả lời có kết luận nghiệp vụ đều gắn citation hợp lệ tới mã tài liệu, phiên bản và mục/đoạn.
- **SC-003**: `0%` trường hợp làm lộ nội dung hoặc trích dẫn từ tài liệu mà vai trò người hỏi không có quyền đọc.
- **SC-004**: `100%` câu hỏi thiếu nguồn căn cứ trả về thông báo *"chưa đủ căn cứ"* thay vì bịa quy định mới.

## Assumptions

- Kho tài liệu tri thức (`Business_Documents` — Policy, SOP, Template, FAQ) được lưu dưới dạng văn bản có cấu trúc (Markdown/Text/JSON) hoặc được nạp qua công cụ ingestion nội bộ trước khi hỏi đáp.
- Mức tự động hóa là `A0` (chỉ tham khảo): `OKA-01` không gọi thao tác thay đổi dữ liệu nghiệp vụ (đơn hàng, chuyến xe, tồn kho, công nợ).
- Phiên làm việc và phân quyền người dùng sử dụng hệ thống xác thực hiện hành của ứng dụng.
