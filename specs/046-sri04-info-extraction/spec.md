# Đặc Tả Tính Năng: SRI-04 Trích Xuất Thông Tin Nghiệp Vụ

**Feature Branch**: `046-sri04-info-extraction`  
**Created**: 2026-12-02  
**Status**: Draft  
**Input**: User description: "tạo module SRI-04"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Trích xuất trường nghiệp vụ theo 3 dịch vụ kèm span nguồn & độ tin cậy (Priority: P1)

Là nhân viên Kinh doanh (`SAL`), khi nhận nội dung yêu cầu tự do từ khách hàng, tôi muốn hệ thống tự động trích xuất các trường nghiệp vụ tương ứng với từng loại dịch vụ (**Vận tải**: điểm lấy/giao, thời gian, loại hàng, khối lượng, người liên hệ, SĐT; **Thuê xe**: loại xe, tải trọng, thời gian bắt đầu/kết thúc, nơi bàn giao; **Kho**: loại hàng, số lượng/đơn vị, thời gian dự kiến nhập/xuất, nhu cầu liên kết vận tải), mỗi giá trị giữ **đoạn văn bản nguồn (source span)**, **độ tin cậy** và **trạng thái trường**, kèm kiểm tra xung đột bằng quy tắc Stage 1.

**Why this priority**: Giúp `SAL` điền nhanh dữ liệu có cấu trúc vào hồ sơ tiếp nhận mà vẫn kiểm chứng được từng giá trị trích xuất từ đoạn gốc nào.

**Independent Test**: Tạo yêu cầu dịch vụ `FREIGHT`, `RENTAL`, `WAREHOUSE` với đoạn mô tả chứa đầy đủ thông tin, kích hoạt trích xuất `SRI-04` bằng `SAL`, và xác minh từng trường trích xuất đều có `value`, `source_span`, `confidence`, `field_status="EXTRACTED"`, đồng thời các giá trị xung đột (ví dụ ngày quá khứ, khối lượng âm) bị gắn cờ cảnh báo.

**Acceptance Scenarios**:

1. **Given** một yêu cầu dịch vụ có mô tả tự do (đã qua `SRI-01` hoặc bản gốc), **When** `SAL` kích hoạt trích xuất `SRI-04`, **Then** hệ thống trích xuất bộ trường tương ứng theo loại dịch vụ (`FREIGHT` / `RENTAL` / `WAREHOUSE`), mỗi trường kèm `source_span`, `confidence` (`0.0`–`1.0`) và trạng thái `EXTRACTED`.
2. **Given** văn bản có giá trị xung đột với rule Stage 1 (ví dụ: thời gian kết thúc trước thời gian bắt đầu, ngày trong quá khứ, khối lượng/số lượng `<= 0`, lẫn đơn vị), **When** trích xuất hoàn tất, **Then** hệ thống đánh dấu cảnh báo xung đột ngay trên trường tương ứng.
3. **Given** một trường có độ tin cậy dưới ngưỡng tối thiểu (`confidence < threshold`), **When** trả kết quả trích xuất, **Then** hệ thống đánh dấu trường đó cần kiểm tra thủ công và **không tự lưu** thành dữ liệu chính thức.

---

### User Story 2 - SAL xác nhận / chỉnh sửa từng trường & Lưu Feedback (Priority: P1)

Là nhân viên Kinh doanh (`SAL`), sau khi xem bảng các trường được trích xuất, tôi muốn xác nhận (`CONFIRMED`) hoặc chỉnh sửa giá trị (`CORRECTED`) cho từng trường (hoặc toàn bộ bản trích xuất) trước khi lưu vào hồ sơ làm việc, đồng thời ghi nhận phản hồi về AI Foundation.

**Why this priority**: Đảm bảo nguyên tắc `A1` (AI đề xuất, con người xác nhận), không tự lưu trường có confidence thấp và tạo dữ liệu nhãn `CONFIRMED`/`CORRECTED` để đánh giá `F1` từng trường.

**Independent Test**: Từ kết quả trích xuất có trạng thái `EXTRACTED`, `SAL` xác nhận một số trường (`CONFIRMED`) và sửa giá trị một trường (`CORRECTED`), kiểm tra trạng thái từng trường cập nhật chính xác và `AIInteractionLog` lưu feedback.

**Acceptance Scenarios**:

1. **Given** kết quả trích xuất `SRI-04` đang ở trạng thái chờ rà soát, **When** `SAL` bấm xác nhận hoặc sửa giá trị trường và lưu, **Then** các trường giữ nguyên được chuyển sang `CONFIRMED`, các trường có giá trị mới được chuyển sang `CORRECTED`, và feedback được đồng bộ vào nhật ký AI Foundation.
2. **Given** người dùng không có quyền `SAL`, **When** kích hoạt trích xuất hoặc gửi xác nhận trường, **Then** hệ thống từ chối truy cập.

---

### User Story 3 - Tái sử dụng AI Foundation: Kill Switch, Fallback & Đo lường chất lượng trường (Priority: P2)

Là Quản lý (`MGR`) hoặc Quản trị viên (`ADM`), tôi muốn `SRI-04` đi qua `AIGateway` (`SRI04_ENABLED` kill switch, fallback xác định bằng regex/rule tiếng Việt khi không có Gemini/lỗi mạng, ghi `AIInteractionLog`) và có API thống kê tỷ lệ trường được `CONFIRMED` so với `CORRECTED`.

**Why this priority**: Bảo đảm vận hành bền vững (`AI-NFR-01` – `AI-NFR-07`) và theo dõi chất lượng trích xuất theo từng trường.

**Independent Test**: Tắt cờ `SRI04_ENABLED` để xác minh thông báo tạm tắt an toàn; chạy trích xuất ở chế độ offline rule fallback; đăng nhập `MGR`/`ADM` kiểm tra thống kê `SRI-04`.

**Acceptance Scenarios**:

1. **Given** công tắc `SRI04_ENABLED` hoặc `AI_ENABLED` đang tắt, **When** `SAL` kích hoạt trích xuất, **Then** hệ thống không lỗi 500 và thông báo tính năng tạm tắt để nhập tay bình thường.
2. **Given** không có API key hoặc Gemini timeout/lỗi, **When** `SAL` kích hoạt trích xuất, **Then** hệ thống tự fallback về bộ trích xuất rule/regex tiếng Việt và ghi nhận `used_fallback=true` trong `AIInteractionLog`.
3. **Given** đã có các lượt trích xuất và xác nhận/chỉnh sửa của `SAL`, **When** `MGR`/`ADM` xem thống kê `SRI-04`, **Then** hệ thống hiển thị tổng số lượt trích xuất, số trường `CONFIRMED`, `CORRECTED` và tỷ lệ chấp nhận nguyên trạng.

---

### Edge Cases

- Khi văn bản không chứa trường nào trích xuất được: trả danh sách trường rỗng kèm thông báo để `SAL` nhập tay.
- Khi cùng một văn bản có hai số điện thoại hoặc hai mốc khối lượng: hệ thống chọn giá trị phù hợp nhất hoặc hạ `confidence` dưới ngưỡng và gắn cảnh báo xung đột.
- Khi hai `SAL` cùng gửi xác nhận trên cùng một bản trích xuất: optimistic lock (`version`) ngăn ghi đè âm thầm.
- Khi nội dung chứa prompt injection: xử lý văn bản hoàn toàn như dữ liệu và kiểm tra lại toàn bộ giá trị trích xuất bằng rule Stage 1.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001 (Trích xuất theo schema 3 dịch vụ)**: `SRI-04` PHẢI trích xuất đúng nhóm trường theo `FREIGHT`, `RENTAL`, `WAREHOUSE`, mỗi trường gồm `field_name`, `value`, `source_span`, `confidence` (`0.0`–`1.0`), `field_status` (`EXTRACTED`, `CONFIRMED`, `CORRECTED`), và `validation_warning` (nếu có).
- **FR-002 (Kiểm tra bằng rule Stage 1 & Ngưỡng confidence)**: Mọi giá trị trích xuất PHẢI được kiểm tra bằng rule Stage 1 (định dạng SĐT, khối lượng/số lượng `> 0`, ngày/giờ hợp lệ, thứ tự start < end); trường có `confidence < 0.65` PHẢI được gắn cờ cần kiểm tra và KHÔNG tự lưu vào dữ liệu chính thức.
- **FR-003 (Xác nhận & Chỉnh sửa từng trường `A1`)**: `SAL` PHẢI có thể xác nhận (`CONFIRMED`) hoặc chỉnh sửa (`CORRECTED`) từng trường với optimistic lock `version`, đồng bộ feedback về `AIInteractionLog`.
- **FR-004 (Tích hợp AI Foundation Gateway & Fallback)**: `SRI-04` PHẢI đi qua `AIGateway`, hỗ trợ `SRI04_ENABLED`, và có bộ trích xuất rule/regex tiếng Việt làm fallback.
- **FR-005 (Phân quyền & Thống kê)**: Chỉ `SAL` được chạy trích xuất và xác nhận trường; `MGR`/`ADM` được xem thống kê tỷ lệ `CONFIRMED`/`CORRECTED`.

### Key Entities

- **RequestExtractionResult**: Kết quả trích xuất `SRI-04` gắn với `ServiceRequest`, gồm `service_type`, `fields_json` (danh sách trường kèm `value`, `source_span`, `confidence`, `field_status`, `validation_warning`), `warnings_json`, `review_status` (`PENDING_REVIEW`, `CONFIRMED`, `CORRECTED`, `REJECTED`), `reviewed_by_username`, `reviewed_at`, `version`, và `ai_interaction_id`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 (Độ chính xác trích xuất theo trường)**: Đạt `F1 >= 0.90` cho điện thoại, ngày giờ, khối lượng/số lượng và `F1 >= 0.80` cho địa chỉ tự do trên tập đánh giá đại diện.
- **SC-002 (Không tự lưu trường confidence thấp)**: 100% trường có `confidence < 0.65` không tự động ghi vào dữ liệu chính thức của yêu cầu.
- **SC-003 (Phát hiện xung đột Stage 1)**: 100% giá trị vi phạm rule Stage 1 (số âm, ngày sai thứ tự/quá khứ) được gắn cảnh báo rõ ràng.
- **SC-004 (Độ trễ & Fallback)**: Chế độ deterministic fallback `< 1 giây`, LLM `<= 8 giây` p95; 100% lỗi ngoài fallback sạch không lỗi 500.

## Assumptions

- Tái sử dụng `AI Foundation` (`AIGateway`, `AIRepository`, `AIInteractionLog`) từ `043` và văn bản đã chuẩn hóa từ `SRI-01` (nếu có).
- Giá trị trích xuất sau khi `SAL` xác nhận (`CONFIRMED`/`CORRECTED`) được lưu trong `RequestExtractionResult` để `SAL` đối chiếu và dùng cho bước lập báo giá/tiếp nhận mà không ghi đè mất dấu vết gốc.
