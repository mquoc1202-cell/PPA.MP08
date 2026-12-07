# Đặc Tả Tính Năng: SRI-02 Phát Hiện Yêu Cầu Trùng Hoặc Liên Quan

**Feature Branch**: `044-sri02-duplicate-detection`  
**Created**: 2026-12-02  
**Status**: Draft  
**Input**: User description: "tạo module SRI-02"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Gợi ý tối đa 5 yêu cầu trùng hoặc liên quan kèm lý do khớp (Priority: P1)

Là nhân viên Kinh doanh (`SAL`), khi tiếp nhận hoặc mở xem một yêu cầu dịch vụ mới, tôi muốn hệ thống tự động (hoặc theo thao tác kiểm tra) tìm kiếm các yêu cầu gần đây có liên hệ, loại dịch vụ, thời gian, địa điểm và nội dung tương tự, hiển thị **tối đa 5 ứng viên** kèm **lý do khớp** rõ ràng để tránh việc hai nhân viên xử lý hoặc báo giá lặp cho cùng một nhu cầu.

**Why this priority**: Ngăn ngừa báo giá trùng lặp và xử lý chồng chéo ngay ở khâu tiếp nhận (`SAL-02`) mà vẫn tuyệt đối giữ nguyên nguyên tắc không tự động gộp hồ sơ của Stage 1.

**Independent Test**: Tạo 2 yêu cầu dịch vụ cùng số điện thoại, cùng loại dịch vụ và địa điểm lấy/giao tương tự trong khoảng thời gian gần nhau; kích hoạt kiểm tra trùng `SRI-02` bằng `SAL` và xác minh hệ thống trả về ứng viên khớp (tối đa 5) kèm điểm tương đồng và lý do khớp, đồng thời không tự gộp hay thay đổi trạng thái hai yêu cầu.

**Acceptance Scenarios**:

1. **Given** một yêu cầu dịch vụ mới có thông tin liên hệ, loại dịch vụ, thời gian hoặc địa điểm trùng/tương đồng với các yêu cầu gần đây, **When** `SAL` chạy kiểm tra trùng `SRI-02`, **Then** hệ thống hiển thị danh sách tối đa 5 ứng viên xếp hạng theo mức độ tương đồng kèm lý do khớp cụ thể (ví dụ: trùng SĐT, cùng loại dịch vụ, trùng tuyến lấy/giao, gần khung thời gian).
2. **Given** một yêu cầu có hơn 5 hồ sơ ứng viên gần giống trong hệ thống, **When** `SAL` kiểm tra trùng, **Then** hệ thống chỉ trả về đúng 5 ứng viên có điểm cao nhất và không bao giờ tự động gộp yêu cầu hay tự gộp hồ sơ khách hàng.
3. **Given** một yêu cầu hoàn toàn mới không khớp ứng viên nào vượt ngưỡng, **When** chạy kiểm tra `SRI-02`, **Then** hệ thống trả về danh sách rỗng kèm thông báo rõ ràng rằng chưa phát hiện yêu cầu trùng hoặc liên quan.

---

### User Story 2 - Quyết định xử lý cảnh báo trùng & Lưu Feedback vào AI Foundation (Priority: P1)

Là nhân viên Kinh doanh (`SAL`), sau khi xem danh sách ứng viên nghi trùng, tôi muốn chọn rõ một trong ba hành động (**Xác nhận trùng**, **Liên kết là yêu cầu bổ sung**, hoặc **Đánh dấu không trùng**) cho ứng viên liên quan để lưu vết liên kết nghiệp vụ và ghi nhận quyết định đó làm dữ liệu feedback đánh giá chất lượng mô hình.

**Why this priority**: Quy định của `SRI-02` yêu cầu mọi quyết định của `SAL` đối với cảnh báo trùng phải trở thành feedback có cấu trúc, đồng thời giữ quyền kiểm soát `A1` hoàn toàn ở con người.

**Independent Test**: Từ kết quả gợi ý có ít nhất 1 ứng viên nghi trùng, thực hiện lần lượt các quyết định `CONFIRMED_DUPLICATE`, `LINKED_FOLLOWUP` và `NOT_DUPLICATE`; xác minh mối liên kết và trạng thái feedback được lưu bền vững gắn với phiên bản kết quả mà không tự gộp khách hàng.

**Acceptance Scenarios**:

1. **Given** một cảnh báo ứng viên nghi trùng đang chờ xử lý, **When** `SAL` chọn **Xác nhận trùng** hoặc **Liên kết là yêu cầu bổ sung**, **Then** hệ thống lưu quyết định, ghi nhận mã yêu cầu liên kết và cập nhật trạng thái feedback tương ứng trong nhật ký AI Foundation.
2. **Given** một cảnh báo ứng viên nghi trùng đang chờ xử lý, **When** `SAL` chọn **Đánh dấu không trùng**, **Then** hệ thống ghi nhận phản hồi `NOT_DUPLICATE` (kèm ghi chú tùy chọn) để phục vụ thống kê tỷ lệ cảnh báo sai và hai yêu cầu tiếp tục được xử lý độc lập.
3. **Given** người dùng không có quyền `SAL` (ví dụ `DSP`, `WHS`, `FIN`, `MGR`, `ADM` đơn vai trò), **When** cố gắng kích hoạt kiểm tra trùng hoặc gửi quyết định xử lý trùng, **Then** hệ thống từ chối truy cập.

---

### User Story 3 - Tái sử dụng AI Foundation: Kill Switch, Fallback & Theo dõi tỷ lệ bỏ qua (Priority: P2)

Là Quản lý (`MGR`) hoặc Quản trị viên (`ADM`), tôi muốn `SRI-02` tái sử dụng lớp nền AI Foundation (công tắc bật/tắt `SRI02_ENABLED`, fallback xác định khi không có AI ngoài, nhật ký `AIInteractionLog`) và cho phép theo dõi tỷ lệ cảnh báo bị bỏ qua / tỷ lệ xác nhận trùng sau triển khai.

**Why this priority**: Đảm bảo tính nhất quán kiến trúc Stage 2 (`AI-NFR-01` đến `AI-NFR-07`) và cho phép đo lường chất lượng vận hành (`precision@5`, `recall`, tỷ lệ cảnh báo bị bỏ qua) theo [01_AI_Requirements.pdf](file:///d:/PPA.MP08_GROUP3/docs/01_AI_Requirements.pdf).

**Independent Test**: Tắt cờ `SRI02_ENABLED` và kiểm tra thông báo tạm tắt không gây lỗi 500; bật lại và chạy kiểm tra ở chế độ offline fallback, sau đó đăng nhập `MGR` xem nhật ký `use_case_code="SRI-02"` và thống kê tỷ lệ cảnh báo bị bỏ qua.

**Acceptance Scenarios**:

1. **Given** công tắc `SRI02_ENABLED` hoặc `AI_ENABLED` đang tắt, **When** `SAL` mở trang yêu cầu hoặc bấm kiểm tra trùng, **Then** hệ thống thông báo tính năng tạm tắt và cho phép `SAL` tiếp tục quy trình thủ công bình thường.
2. **Given** chưa cấu hình API key bên ngoài hoặc nhà cung cấp AI lỗi/timeout, **When** chạy kiểm tra trùng `SRI-02`, **Then** hệ thống vẫn trả về top 5 ứng viên bằng bộ chấm điểm xác định (SĐT, loại dịch vụ, địa điểm, thời gian, độ trùng từ khóa) và ghi nhận trạng thái fallback trong nhật ký AI.
3. **Given** đã có các lượt kiểm tra và phản hồi từ `SAL`, **When** `MGR` hoặc `ADM` xem thống kê/nhật ký `SRI-02`, **Then** hệ thống hiển thị số lượt cảnh báo, số lượt đã xác nhận trùng/bổ sung/không trùng và số cảnh báo chưa xử lý (bị bỏ qua).

---

### Edge Cases

- Khi yêu cầu đang kiểm tra trùng là chính nó: hệ thống tuyệt đối loại trừ chính bản thân yêu cầu đó khỏi danh sách ứng viên.
- Khi yêu cầu nguồn hoặc ứng viên đã bị đóng (`CLOSED_LOST`) quá cửa sổ thời gian tìm kiếm mặc định (ví dụ 30 ngày): có thể giới hạn cửa sổ tìm kiếm hợp lý để tránh nhiễu từ dữ liệu quá cũ.
- Khi hai `SAL` cùng gửi quyết định lên một cặp cảnh báo đã chốt: hệ thống dùng khóa lạc quan (`version`) để ngăn ghi đè âm thầm và trả thông báo xung đột rõ ràng.
- Khi nội dung chứa dữ liệu nhạy cảm hoặc ký tự đặc biệt: tái sử dụng lớp giảm thiểu PII và làm sạch dữ liệu của AI Foundation, tuyệt đối không lộ thông tin trái quyền.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001 (Tìm ứng viên trùng tối đa 5 hồ sơ)**: `SRI-02` PHẢI tìm kiếm các yêu cầu dịch vụ gần đây dựa trên thông tin liên hệ (SĐT chuẩn hóa, email), loại dịch vụ, khung thời gian dự kiến, điểm lấy/giao và nội dung mô tả, trả về **tối đa 5 ứng viên** có điểm tương đồng cao nhất kèm danh sách lý do khớp cụ thể.
- **FR-002 (Không tự gộp hồ sơ)**: Hệ thống TUYỆT ĐỐI KHÔNG tự động gộp yêu cầu dịch vụ hoặc tự gộp hồ sơ khách hàng (`SAL-01`); mọi liên kết chỉ được ghi nhận sau khi `SAL` xác nhận rõ ràng.
- **FR-003 (Phân loại quyết định & Feedback)**: `SAL` PHẢI có thể chọn một trong các quyết định `CONFIRMED_DUPLICATE` (trùng hoàn toàn), `LINKED_FOLLOWUP` (yêu cầu bổ sung liên quan), hoặc `NOT_DUPLICATE` (không trùng) trên ứng viên nghi ngờ, và quyết định đó PHẢI được đồng bộ làm feedback vào nhật ký AI Foundation (`AIInteractionLog`).
- **FR-004 (Tích hợp AI Foundation Gateway & Fallback)**: `SRI-02` PHẢI đi qua `AIGateway`, hỗ trợ cờ `SRI02_ENABLED` / `AI_ENABLED`, và tự động dùng bộ chấm điểm xác định (deterministic matching) khi không có model ngoài hoặc gặp lỗi/timeout (`AI-NFR-02`, `AI-NFR-07`).
- **FR-005 (Nhật ký & Theo dõi cảnh báo bị bỏ qua)**: Hệ thống PHẢI ghi nhận nhật ký bất biến cho mỗi lượt kiểm tra `SRI-02` và cung cấp thống kê cho `MGR`/`ADM` gồm tổng cảnh báo, tỷ lệ `CONFIRMED_DUPLICATE` / `LINKED_FOLLOWUP` / `NOT_DUPLICATE` và số cảnh báo bị bỏ qua (`PENDING`).
- **FR-006 (Phân quyền & Khóa đồng thời)**: Chỉ `SAL` được kích hoạt kiểm tra `SRI-02` và gửi quyết định xử lý trùng; `MGR`/`ADM` được xem nhật ký và thống kê; thao tác ghi quyết định phải kiểm tra `version` chống ghi đè đồng thời.

### Key Entities

- **DuplicateCheckCandidate**: Kết quả ứng viên nghi trùng gắn với một lượt kiểm tra `SRI-02`, gồm `source_request_id`, `candidate_request_id`, `similarity_score`, `match_reasons_json`, `decision_status` (`PENDING`, `CONFIRMED_DUPLICATE`, `LINKED_FOLLOWUP`, `NOT_DUPLICATE`), `decision_note`, `decided_by_username`, `decided_at`, `version`, và `ai_interaction_id`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 (Độ chính xác xếp hạng)**: Trên tập cặp yêu cầu đã gắn nhãn kiểm thử, đạt `precision@5 >= 0.85` và `recall >= 0.80` đối với các cặp trùng SĐT/dịch vụ/tuyến/nội dung tương đồng.
- **SC-002 (An toàn dữ liệu)**: 100% lượt kiểm tra `SRI-02` không tự ý gộp hoặc làm thay đổi trạng thái yêu cầu gốc hay hồ sơ khách hàng Stage 1.
- **SC-003 (Tốc độ & Chịu lỗi)**: Phản hồi kiểm tra trùng hoàn thành dưới 2 giây ở chế độ deterministic fallback (và <= 8 giây p95 khi có tăng cường ngữ nghĩa); 100% lỗi model ngoài fallback sạch không lỗi 500.
- **SC-004 (Theo dõi sau triển khai)**: 100% cảnh báo phát sinh đều theo dõi được trạng thái xử lý (`PENDING` vs đã xử lý) để đo tỷ lệ cảnh báo bị bỏ qua.

## Assumptions

- Tái sử dụng trực tiếp lớp `AI Foundation` (`AIGateway`, `AIRepository`, `AIInteractionLog`) đã xây dựng ở `043-ai-foundation-sri01`.
- Nếu yêu cầu đã có bản chuẩn hóa được `SAL` chấp nhận từ `SRI-01`, `SRI-02` có thể tận dụng văn bản sạch đó để so sánh nội dung chính xác hơn, nhưng vẫn chạy được bình thường trên dữ liệu gốc nếu `SRI-01` chưa chạy.
