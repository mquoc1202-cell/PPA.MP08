# Research: SRI-05 Sinh Câu Hỏi Làm Rõ Và Bản Tóm Tắt Bàn Giao

**Feature**: `047-sri05-clarification-handover` | **Date**: 2026-12-02

## 1. Tổng hợp dữ liệu đầu vào từ `ServiceRequest` và `SRI-01..04`

- **Decision**: `SRI05ClarificationService` thu thập ngữ cảnh theo thứ tự ưu tiên:
  1. Dữ liệu gốc trên `ServiceRequest` (`request_code`, `service_type`, `contact_phone`, `contact_name`, `expected_date`, `notes`, `service_details_json`).
  2. Kết quả `SRI-03` (`RequestClassificationResult` mới nhất nếu có `final_service_type` hoặc `proposed_service_type` khi `ServiceRequest.service_type` chưa rõ).
  3. Kết quả `SRI-04` (`RequestExtractionResult` mới nhất): mọi trường có `field_status` là `CONFIRMED`, `CORRECTED`, hoặc `EXTRACTED` (với `confidence >= 0.65`) đều được đưa vào tập **đã biết**, đồng thời mọi `warnings_json` từ Stage 1 validator được đưa vào tập **mâu thuẫn / cần làm rõ**.
  4. Nếu có `ServiceRequestClarification` (ghi nhận bổ sung SAL-02 trước đó), bổ sung vào ngữ cảnh đã biết để không hỏi lặp lại.
- **Rationale**: Tuân thủ đúng `01_AI_Requirements.pdf` ("So sánh dữ liệu đã có với trường bắt buộc theo loại dịch vụ và chỉ hỏi phần còn thiếu/mâu thuẫn; không hỏi lại dữ liệu đã xác nhận") và đảm bảo SRI-05 chạy được độc lập ngay cả khi chưa chạy SRI-04.
- **Alternatives considered**: Chỉ đọc từ `SRI-04` — bị loại vì nếu `SAL` chạy `SRI-05` trực tiếp trên một yêu cầu đã nhập tay đầy đủ trên form Stage 1 thì vẫn cần nhận diện đúng trường đã có.

## 2. Bộ trường bắt buộc theo dịch vụ (`FREIGHT` / `RENTAL` / `WAREHOUSE`)

- **Decision**: Định nghĩa bảng `REQUIRED_FIELDS_BY_SERVICE` xác định rõ các trường bắt buộc và câu hỏi mẫu chuẩn tiếng Việt cho từng dịch vụ:
  - `FREIGHT`: `pickup_location`, `dropoff_location`, `expected_pickup_time`, `cargo_description`, `estimated_weight_kg`, `phone` (hoặc `contact_name`).
  - `RENTAL`: `desired_vehicle_type`, `expected_start_time`, `handover_location`, `phone`.
  - `WAREHOUSE`: `cargo_description`, `quantity_and_unit`, `expected_inbound_time`, `phone`.
  - Nếu `service_type` chưa xác định hoặc là `UNKNOWN` / `INSUFFICIENT_INFO`: hỏi xác định loại dịch vụ (`Vận tải`, `Thuê xe`, hay `Kho bãi`) và `phone`.
- **Rationale**: Đồng bộ 100% với tên trường của `SRI-04` (`ExtractedFieldItem.field_name`) và `service_details_json` của Stage 1.

## 3. Guardrail chống cam kết giá, lịch xe và khả năng phục vụ

- **Decision**: Áp dụng bộ lọc hậu kiểm (`_NO_COMMITMENT_PATTERNS`) cho cả đầu ra từ Gemini API và đầu ra fallback:
  - Phát hiện và chặn/lọc bỏ các cụm từ cam kết vô căn cứ như hứa giá cước cụ thể, hứa chắc chắn có xe/tài xế, cam kết lịch giao/nhận cố định, hoặc khẳng định chắc chắn phục vụ.
  - Nếu câu hỏi hoặc câu tóm tắt vi phạm, loại bỏ hoặc thay bằng mẫu trung tính (ví dụ: *"Vui lòng cung cấp thêm thông tin để nhân viên kinh doanh kiểm tra và báo giá phù hợp"*).
- **Rationale**: Đáp ứng yêu cầu nghiệm thu 100% câu hỏi và tóm tắt không chứa cam kết không có căn cứ (`SC-003`).

## 4. Tách biệt bảng `request_clarification_drafts` khỏi `service_request_clarifications`

- **Decision**: Tạo model mới `RequestClarificationDraft` (`request_clarification_drafts`) tách biệt với `ServiceRequestClarification` (`service_request_clarifications` của SAL-02 Stage 1).
- **Rationale**: Bảo toàn bất biến lịch sử làm rõ Stage 1 (`SAL-02`), đồng thời hỗ trợ lưu đề xuất AI gốc (`questions_json`, `handover_summary_json`) tách biệt khỏi bản chỉnh sửa của `SAL` (`final_questions_json`, `final_handover_summary`), điểm hữu ích (`usefulness_rating` 1–5), và khóa lạc quan `version`.

## 5. Gemini Structured Output + Deterministic Fallback

- **Decision**: Tận dụng `AIGateway.generate_json(...)` với `use_case_code="SRI-05"` và `sri05_enabled` kill switch. Khi không có `GEMINI_API_KEY` hoặc provider lỗi/timeout, fallback mượt sang bộ sinh câu hỏi & tóm tắt xác định (`deterministic_generate`) và ghi `AIInteractionLog` đầy đủ.
- **Rationale**: Đảm bảo CI/test chạy không cần mạng/API key thật và vận hành ổn định khi Gemini API gián đoạn.
