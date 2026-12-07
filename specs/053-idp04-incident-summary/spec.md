# Feature Specification: IDP-04 Tóm Tắt Chứng Từ Và Sự Cố

**Feature Branch**: `[053-idp04-incident-summary]`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "/speckit-specify tạo module IDP-04"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Tạo bản tóm tắt cấu trúc từ chứng từ / sự cố kèm liên kết nguồn (Priority: P1)

Khi nhân viên (`SAL`, `DSP`, `WHS`, `FIN`) xử lý một chứng từ (`IDP-01`) hoặc một hồ sơ sự cố vận tải, hệ thống sinh bản tóm tắt có cấu trúc rõ ràng gồm 5 phần: **sự kiện chính**, **các bên liên quan**, **số liệu quan trọng**, **sai lệch phát hiện (nếu có)**, và **việc cần xử lý tiếp theo**. Mọi số liệu quan trọng trong bản tóm tắt phải khớp đúng với dữ liệu nguồn và gắn liên kết/trích dẫn tới vùng nguồn tương ứng.

**Why this priority**: Giúp nhân viên và quản lý nắm nhanh toàn bộ diễn biến, số liệu và việc cần xử lý từ chứng từ hoặc biên bản sự cố dài mà không bỏ sót dữ kiện bắt buộc.

**Independent Test**: Có thể kiểm thử độc lập bằng cách đưa vào một chứng từ hoặc mô tả sự cố có số liệu (số lượng, số tiền, kilomet, mã hồ sơ) và kiểm tra bản tóm tắt chứa đủ 5 phần, khớp 100% số liệu nguồn và có trích dẫn vùng nguồn.

**Acceptance Scenarios**:

1. **Given** một chứng từ `IDP-01` (như phiếu sự cố, biên bản giao nhận, phiếu kho, chứng từ thu) hoặc hồ sơ sự cố vận tải có dữ kiện và số liệu, **When** nhân viên kích hoạt `IDP-04`, **Then** hệ thống tạo bản tóm tắt gồm đủ: sự kiện, bên liên quan, số liệu, sai lệch và việc cần xử lý, với mọi số liệu gắn liên kết về nguồn.
2. **Given** kết quả tóm tắt chứa các con số (số lượng, số tiền, kilomet, ngày giờ), **When** đối chiếu với dữ liệu gốc của chứng từ/hồ sơ, **Then** 100% số liệu trong bản tóm tắt khớp chính xác với nguồn, không tự bịa hay suy diễn thêm số liệu mới.

---

### User Story 2 - Ngăn chặn suy luận trách nhiệm pháp lý, bồi thường hoặc phê duyệt phụ phí (Priority: P1)

Bản tóm tắt do hệ thống sinh ra hoặc được nhân viên lưu phải mang tính khách quan, trung tính: tuyệt đối **không tự suy luận trách nhiệm pháp lý** (ví dụ: *"tài xế chịu trách nhiệm hoàn toàn"* khi tài liệu không nêu), **không kết luận mức bồi thường**, và **không tự phê duyệt phụ phí** khi chưa có quyết định của người có thẩm quyền.

**Why this priority**: Tránh rủi ro pháp lý, tranh chấp bồi thường hoặc phê duyệt chi phí ngoài thẩm quyền do ngôn ngữ suy diễn của AI.

**Independent Test**: Có thể kiểm thử độc lập bằng cách giả lập đầu ra AI chứa câu kết luận lỗi/bồi thường/duyệt phụ phí và kiểm tra bộ lọc hậu kiểm của hệ thống chặn hoặc thay thế bằng diễn đạt trung tính.

**Acceptance Scenarios**:

1. **Given** một mô tả sự cố hoặc đầu ra thô từ mô hình AI có chứa câu quy kết trách nhiệm pháp lý, kết luận bồi thường hoặc phê duyệt phụ phí không có trong nguồn, **When** hệ thống kiểm tra an toàn nội dung `IDP-04`, **Then** hệ thống loại bỏ/chặn các kết luận suy diễn đó và giữ bản tóm tắt trung tính chỉ dựa trên dữ kiện nguồn.

---

### User Story 3 - Người dùng chỉnh sửa trước khi lưu thành ghi chú nội bộ & Kill Switch / Metrics (Priority: P2)

Trên giao diện, nhân viên được **xem và chỉnh sửa trực tiếp** nội dung bản tóm tắt trước khi bấm lưu thành **ghi chú nội bộ** (`INTERNAL_NOTE`), với cơ chế kiểm soát phiên bản chống ghi đè đồng thời (`version`). Hệ thống hỗ trợ công tắc bật/tắt `IDP04`, fallback xác định khi AI không khả dụng, và cung cấp API thống kê chất lượng cho `MGR`/`ADM`.

**Why this priority**: Bảo đảm mức tự động hóa `A1` (con người rà soát và chịu trách nhiệm nội dung cuối cùng trước khi lưu ghi chú nội bộ).

**Independent Test**: Có thể kiểm thử độc lập bằng cách chỉnh sửa bản tóm tắt nháp trên giao diện `/idp`, lưu thành ghi chú nội bộ và kiểm tra bản nháp gốc vẫn được lưu riêng, bản ghi chú nội bộ lưu nội dung đã sửa, và `MGR` xem được metrics.

**Acceptance Scenarios**:

1. **Given** một bản tóm tắt nháp `IDP-04`, **When** nhân viên chỉnh sửa nội dung và bấm lưu thành ghi chú nội bộ, **Then** hệ thống lưu trạng thái đã chỉnh sửa/lưu ghi chú nội bộ cùng nội dung cuối cùng, giữ nguyên bản đề xuất gốc và từ chối ghi đè nếu `version` đã cũ.
2. **Given** công tắc `IDP04` đang tắt, **When** nhân viên yêu cầu tạo tóm tắt `IDP-04`, **Then** hệ thống từ chối thực thi một cách an toàn và thông báo rõ trạng thái tính năng đang tạm tắt.

---

### Edge Cases

- Khi **chứng từ chưa có đủ dữ kiện** (ví dụ: không có sai lệch hoặc không nêu bên liên quan): hệ thống ghi rõ *"Không ghi nhận sai lệch"* / *"Chưa nêu rõ trong tài liệu"* thay vì tự bịa thông tin.
- Khi **nhân viên cố tình nhập câu kết luận bồi thường/phê duyệt phụ phí** khi lưu qua API hoặc form: hệ thống từ chối với thông báo rõ quy tắc không tự kết luận bồi thường/phê duyệt phụ phí trên ghi chú tóm tắt tự động.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép `SAL`, `DSP`, `WHS`, `FIN` (và `MGR`/`ADM`) tạo bản tóm tắt cấu trúc `IDP-04` từ một chứng từ `IDP-01` hoặc hồ sơ sự cố vận tải (`TripIssue`).
- **FR-002**: Bản tóm tắt PHẢI gồm 5 phần: sự kiện chính, bên liên quan, số liệu quan trọng (mỗi số liệu kèm liên kết/nguồn), sai lệch phát hiện (từ `IDP-02` nếu có), và danh sách việc cần xử lý.
- **FR-003**: Mọi số liệu trong bản tóm tắt PHẢI khớp 100% với nguồn dữ liệu gốc.
- **FR-004**: Hệ thống PHẢI phát hiện và ngăn chặn mọi nội dung suy luận trách nhiệm pháp lý, kết luận bồi thường hoặc phê duyệt phụ phí không có trong nguồn tài liệu.
- **FR-005**: Hệ thống PHẢI cho phép người dùng chỉnh sửa bản tóm tắt trước khi lưu thành ghi chú nội bộ (`DRAFT` → `SAVED_NOTE` / `EDITED`), có kiểm soát phiên bản `version`, hỗ trợ kill switch `IDP04`, ghi `AIInteractionLog`, và cung cấp metrics cho `MGR`/`ADM`.

### Key Entities *(include if feature involves data)*

- **IDP Incident Summary (Bản tóm tắt chứng từ & sự cố)**: Liên kết tới `IdpDocumentJob` hoặc `TripIssue`, lưu 5 phần tóm tắt gốc, danh sách số liệu gắn `source_span`, nội dung chỉnh sửa cuối của người dùng (`final_summary_text`), trạng thái (`DRAFT` / `SAVED_NOTE`), và `version`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Trên tối thiểu 50 tình huống tóm tắt đại diện, **>= 90%** bản tóm tắt không bỏ sót các dữ kiện bắt buộc (sự kiện, bên liên quan, số liệu, sai lệch, việc cần xử lý).
- **SC-002**: **100%** số liệu xuất hiện trong bản tóm tắt khớp chính xác với nguồn dữ liệu gốc.
- **SC-003**: **0%** bản tóm tắt chứa kết luận trách nhiệm pháp lý, bồi thường hoặc phê duyệt phụ phí không được nêu trong tài liệu.

## Assumptions

- `IDP-04` tái sử dụng trực tiếp dữ liệu từ `IdpDocumentJob` (`IDP-01`), `IdpValidationResult` (`IDP-02`) và/hoặc `TripIssue` (sự cố vận tải Stage 1).
- Khi không có `GEMINI_API_KEY`, hệ thống sử dụng bộ tổng hợp tóm tắt xác định dựa trên các trường đã trích xuất và sai lệch từ `IDP-01`/`IDP-02`.
