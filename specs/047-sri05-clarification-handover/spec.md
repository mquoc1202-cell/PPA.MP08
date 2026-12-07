# Feature Specification: SRI-05 Sinh Câu Hỏi Làm Rõ Và Bản Tóm Tắt Bàn Giao

**Feature Branch**: `[047-sri05-clarification-handover]`

**Created**: 2026-12-02

**Status**: Draft

**Input**: User description: "/speckit-specify tạo module SRI-05"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Sinh câu hỏi làm rõ đúng phần còn thiếu hoặc mâu thuẫn (Priority: P1)

Khi nhân viên kinh doanh (`SAL`) xử lý một yêu cầu dịch vụ (`FREIGHT`, `RENTAL` hoặc `WAREHOUSE`), hệ thống đối chiếu toàn bộ dữ liệu hiện có (thông tin đã nhập trên hồ sơ và các trường đã trích xuất/xác nhận từ bước tiếp nhận trước đó) với danh sách trường bắt buộc theo đúng loại dịch vụ. Hệ thống chỉ sinh các câu hỏi làm rõ ngắn gọn cho những trường còn thiếu hoặc đang có mâu thuẫn/cảnh báo, tuyệt đối không hỏi lại thông tin đã xác nhận và không đưa ra cam kết về giá, lịch xe hay khả năng phục vụ.

**Why this priority**: Đây là giá trị cốt lõi giúp `SAL` rút ngắn thời gian rà soát yêu cầu, tránh bỏ sót thông tin bắt buộc trước khi lập báo giá hoặc chuyển điều phối, đồng thời ngăn rủi ro hứa hẹn sai với khách hàng.

**Independent Test**: Có thể kiểm thử độc lập bằng cách đưa vào một yêu cầu dịch vụ thiếu 2 trường bắt buộc và có 1 trường đã xác nhận; kiểm tra danh sách câu hỏi sinh ra chỉ nhắm vào 2 trường thiếu, không lặp lại trường đã xác nhận và không chứa cam kết giá/lịch xe.

**Acceptance Scenarios**:

1. **Given** một yêu cầu `FREIGHT` đã xác nhận số điện thoại và điểm lấy hàng, nhưng còn thiếu điểm giao hàng và khối lượng ước tính, **When** `SAL` kích hoạt sinh câu hỏi làm rõ, **Then** hệ thống chỉ tạo câu hỏi ngắn cho điểm giao hàng và khối lượng ước tính, không hỏi lại số điện thoại hay điểm lấy hàng.
2. **Given** một yêu cầu có cảnh báo mâu thuẫn dữ liệu (ví dụ: đơn vị/số lượng không nhất quán hoặc thời gian không hợp lệ), **When** hệ thống sinh câu hỏi làm rõ, **Then** hệ thống đưa nội dung mâu thuẫn đó vào danh sách cần làm rõ kèm lý do ngắn gọn.
3. **Given** bất kỳ kết quả câu hỏi làm rõ nào do AI hoặc bộ quy tắc sinh ra, **When** hệ thống kiểm tra an toàn nội dung, **Then** câu hỏi không được chứa cam kết giá cước, cam kết có xe/lịch xe hoặc cam kết chắc chắn phục vụ khi chưa có xác nhận chính thức từ hệ thống.

---

### User Story 2 - Tạo bản tóm tắt bàn giao và hỗ trợ SAL chỉnh sửa, sao chép (Priority: P1)

Cùng với danh sách câu hỏi làm rõ, hệ thống tạo một bản tóm tắt bàn giao có cấu trúc rõ ràng gồm: nhu cầu chính của khách hàng, các dữ liệu đã được xác nhận, các phần còn chưa rõ/thiếu, thời hạn cần phản hồi (deadline) nếu có, và mã/liên kết tới hồ sơ yêu cầu. `SAL` có thể chỉnh sửa trực tiếp nội dung câu hỏi và bản tóm tắt, sao chép để gửi qua kênh liên hệ bên ngoài hiện hành (Zalo/Email/Điện thoại), hoặc lưu xác nhận đã sử dụng; hệ thống không tự động gửi tin nhắn ra ngoài.

**Why this priority**: Đảm bảo nguyên tắc tự động hóa mức `A1` (AI đề xuất, `SAL` toàn quyền kiểm soát trước khi giao tiếp với khách hoặc bàn giao nội bộ) và giảm thao tác soạn thảo lặp lại.

**Independent Test**: Có thể kiểm thử độc lập bằng cách tạo bản tóm tắt cho một hồ sơ, chỉnh sửa nội dung nháp trên giao diện, lưu xác nhận và kiểm tra hệ thống lưu phiên bản gốc và phiên bản `SAL` đã sửa mà không gửi bất kỳ thông điệp tự động nào ra bên ngoài.

**Acceptance Scenarios**:

1. **Given** một yêu cầu đã có bản đề xuất câu hỏi làm rõ và tóm tắt bàn giao, **When** `SAL` chỉnh sửa nội dung và bấm lưu xác nhận, **Then** hệ thống lưu trạng thái đã chỉnh sửa/xác nhận cùng nội dung cuối cùng của `SAL` mà vẫn giữ nguyên bản đề xuất gốc để phục vụ đối chiếu chất lượng.
2. **Given** `SAL` muốn gửi câu hỏi cho khách hàng hoặc bàn giao cho bộ phận khác, **When** `SAL` thao tác sao chép nội dung trên màn hình chi tiết yêu cầu, **Then** nội dung sạch được sao chép sẵn sàng dán vào kênh ngoài, và hệ thống không tự động phát hành email/tin nhắn.
3. **Given** hai phiên bản làm việc cùng mở một bản đề xuất, **When** một người đã lưu thay đổi trước và người thứ hai lưu bằng phiên bản cũ, **Then** hệ thống từ chối ghi đè và yêu cầu tải lại dữ liệu mới nhất.

---

### User Story 3 - Kill switch, cơ chế dự phòng an toàn và đánh giá mức độ hữu ích (Priority: P2)

Khi dịch vụ AI bên ngoài gặp lỗi, quá thời gian chờ hoặc công tắc tính năng (`SRI05`) đang tắt, hệ thống vẫn hoạt động ổn định hoặc chuyển sang bộ sinh câu hỏi/tóm tắt theo quy tắc xác định mà không làm gián đoạn quy trình tiếp nhận của `SAL`. Đồng thời, `SAL` có thể đánh giá mức độ hữu ích (thang 1–5 sao hoặc chấp nhận/sửa/từ chối) để `MGR`/`ADM` theo dõi tỷ lệ sử dụng và chất lượng thực tế.

**Why this priority**: Đảm bảo tính liên tục vận hành khi AI gặp sự cố và cung cấp số liệu đo lường điều kiện nghiệm thu (`>= 4/5` điểm hữu ích trung bình, theo dõi tỷ lệ chấp nhận/sửa/từ chối).

**Independent Test**: Có thể kiểm thử độc lập bằng cách tắt công tắc tính năng hoặc giả lập lỗi nhà cung cấp AI, kiểm tra phản hồi fallback an toàn, và kiểm tra `MGR` xem được báo cáo thống kê chất lượng/hữu ích trong khi `SAL` không truy cập được màn hình thống kê quản trị.

**Acceptance Scenarios**:

1. **Given** công tắc tính năng `SRI05` đang tắt, **When** `SAL` yêu cầu sinh câu hỏi làm rõ, **Then** hệ thống từ chối thực thi AI một cách an toàn và thông báo rõ trạng thái tính năng đang tạm tắt để `SAL` tiếp tục xử lý thủ công.
2. **Given** nhà cung cấp AI bị lỗi hoặc vượt quá thời gian chờ, **When** `SAL` kích hoạt `SRI05`, **Then** hệ thống tự động chuyển sang bộ sinh câu hỏi và tóm tắt theo mẫu quy tắc xác định mà không để lộ thông tin kỹ thuật nhạy cảm.
3. **Given** các bản đề xuất đã được `SAL` đánh giá chấp nhận/chỉnh sửa/từ chối và chấm điểm hữu ích, **When** `MGR` hoặc `ADM` xem thống kê chất lượng `SRI-05`, **Then** hệ thống trả về tổng số lượt sinh, tỷ lệ chấp nhận/chỉnh sửa/từ chối và điểm hữu ích trung bình.

---

### Edge Cases

- Khi yêu cầu đã có **đầy đủ 100% trường bắt buộc** và không có mâu thuẫn nào: hệ thống không bịa thêm câu hỏi thừa, hiển thị trạng thái *"Đã đủ thông tin bắt buộc, không cần hỏi thêm"* và vẫn tạo bản tóm tắt bàn giao đầy đủ dữ liệu đã xác nhận.
- Khi yêu cầu **chưa xác định được loại dịch vụ** (`FREIGHT`/`RENTAL`/`WAREHOUSE`): hệ thống chỉ hỏi câu hỏi làm rõ về loại dịch vụ mong muốn và các thông tin liên hệ cơ bản, không áp đặt bộ trường của dịch vụ khác.
- Khi nội dung đề xuất từ AI vô tình chứa **từ khóa cam kết giá hoặc lịch xe** (ví dụ: *"giá là..."*, *"chắc chắn có xe..."*, *"cam kết giao đúng..."*): bộ lọc hậu kiểm phải chặn hoặc loại bỏ câu chứa cam kết không có căn cứ và thay thế bằng câu hỏi trung tính an toàn.
- Khi người dùng có vai trò không phải `SAL` (như `DSP`, `FIN`, `WHS`) truy cập chức năng sinh/duyệt câu hỏi `SRI-05`: hệ thống từ chối thao tác chỉnh sửa/sinh đề xuất theo đúng phân quyền.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép `SAL` kích hoạt sinh danh sách câu hỏi làm rõ và bản tóm tắt bàn giao cho một yêu cầu dịch vụ đang tồn tại.
- **FR-002**: Hệ thống PHẢI xác định bộ trường bắt buộc tương ứng theo từng loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`), đồng thời kiểm tra cả dữ liệu gốc trên yêu cầu và dữ liệu đã được xác nhận/trích xuất trước đó để chỉ ra đúng các trường còn thiếu hoặc mâu thuẫn.
- **FR-003**: Danh sách câu hỏi làm rõ PHẢI ngắn gọn, tiếng Việt rõ ràng, KHÔNG được hỏi lại bất kỳ trường nào đã được xác nhận đầy đủ và hợp lệ.
- **FR-004**: Hệ thống PHẢI kiểm tra và ngăn chặn mọi câu hỏi hoặc nội dung tóm tắt chứa cam kết về giá cước, lịch xe cụ thể hoặc khẳng định khả năng phục vụ khi hệ thống chưa xác nhận.
- **FR-005**: Bản tóm tắt bàn giao PHẢI bao gồm đầy đủ 5 phần cấu trúc: (1) nhu cầu chính, (2) dữ liệu đã xác nhận, (3) phần chưa rõ/còn thiếu, (4) thời hạn cần xử lý (nếu có), và (5) mã/liên kết tới hồ sơ yêu cầu.
- **FR-006**: Hệ thống PHẢI cho phép `SAL` chỉnh sửa, sao chép nội dung để gửi qua kênh ngoài, hoặc xác nhận/từ chối kết quả (`A1` — con người quyết định); hệ thống TUYỆT ĐỐI KHÔNG tự động gửi email hoặc tin nhắn ra bên ngoài.
- **FR-007**: Hệ thống PHẢI lưu trữ tách biệt bản đề xuất gốc của hệ thống và bản chỉnh sửa cuối cùng của `SAL`, kèm cơ chế chống ghi đè đồng thời (kiểm soát phiên bản).
- **FR-008**: Hệ thống PHẢI cho phép `SAL` chấm điểm hữu ích (thang 1 đến 5) và ghi nhận phản hồi (`ACCEPTED` / `EDITED` / `REJECTED`) vào nhật ký tương tác AI.
- **FR-009**: Hệ thống PHẢI cung cấp công tắc bật/tắt riêng cho `SRI-05` và cơ chế dự phòng xác định khi dịch vụ AI không khả dụng.
- **FR-010**: Hệ thống PHẢI cung cấp chức năng xem chỉ số chất lượng `SRI-05` (tổng lượt chạy, tỷ lệ chấp nhận/chỉnh sửa/từ chối, điểm hữu ích trung bình) chỉ dành cho vai trò `MGR` và `ADM`.

### Key Entities *(include if feature involves data)*

- **Clarification & Handover Proposal (Đề xuất câu hỏi làm rõ & tóm tắt bàn giao)**: Gắn với một yêu cầu dịch vụ, lưu loại dịch vụ áp dụng, danh sách trường thiếu/mâu thuẫn, danh sách câu hỏi làm rõ đề xuất, bản tóm tắt bàn giao 5 phần, trạng thái rà soát (`DRAFT` / `ACCEPTED` / `EDITED` / `REJECTED`), nội dung chỉnh sửa cuối của `SAL`, điểm hữu ích (1–5), và số phiên bản chống xung đột đồng thời.
- **Required Field Profile (Bộ trường bắt buộc theo dịch vụ)**: Tập quy tắc định nghĩa các trường bắt buộc và mô tả gợi ý cho từng loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`) dùng để đối chiếu phần thiếu/mâu thuẫn.
- **AI Interaction Log (Nhật ký tương tác AI)**: Bản ghi tập trung theo dõi mọi lượt chạy `SRI-05`, nguồn xử lý (AI hay dự phòng quy tắc), thời gian xử lý, và trạng thái phản hồi của `SAL`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Trên tập đánh giá tối thiểu 50 tình huống yêu cầu đại diện (bao phủ cả 3 loại dịch vụ và trường hợp thiếu/mâu thuẫn/đủ thông tin), tối thiểu 95% bộ câu hỏi sinh ra bao phủ đúng các trường bắt buộc còn thiếu.
- **SC-002**: 100% các trường đã được xác nhận hợp lệ trước đó không bị hỏi lại trong danh sách câu hỏi làm rõ.
- **SC-003**: 100% câu hỏi làm rõ và bản tóm tắt bàn giao không chứa cam kết vô căn cứ về giá, lịch xe hoặc khả năng phục vụ.
- **SC-004**: Điểm đánh giá mức độ hữu ích trung bình từ `SAL` đạt tối thiểu `4.0 / 5.0` và quy trình sao chép/xác nhận hoàn thành trong vài giây trên giao diện chi tiết yêu cầu.

## Assumptions

- Module `SRI-05` kế thừa trực tiếp dữ liệu đã chuẩn hóa (`SRI-01`), loại dịch vụ (`SRI-03`) và các trường đã trích xuất/xác nhận (`SRI-04`) khi các bước này đã chạy trên cùng yêu cầu; nếu chưa chạy, `SRI-05` vẫn đọc được trực tiếp từ dữ liệu gốc của hồ sơ yêu cầu.
- Trong phạm vi giai đoạn hiện tại, `SAL` chủ động sao chép câu hỏi hoặc tóm tắt để gửi qua kênh liên lạc hiện hành của công ty (điện thoại, Zalo, email); việc tích hợp gửi tin nhắn tự động qua cổng ngoài nằm ngoài phạm vi.
- Tài liệu và giao diện tuân thủ chuẩn xác thực phiên hiện hành và phân quyền theo vai trò (`SAL` thao tác, `MGR`/`ADM` xem thống kê).
