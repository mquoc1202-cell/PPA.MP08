# Đặc Tả Tính Năng: SRI-03 Phân Loại Dịch Vụ, Ý Định Và Mức Ưu Tiên

**Feature Branch**: `045-sri03-request-classification`  
**Created**: 2026-12-02  
**Status**: Draft  
**Input**: User description: "tạo module SRI-03"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Đề xuất phân loại dịch vụ, ý định và mức ưu tiên minh bạch (Priority: P1)

Là nhân viên Kinh doanh (`SAL`), khi tiếp nhận một yêu cầu dịch vụ mới hoặc đang trao đổi làm rõ, tôi muốn hệ thống gợi ý **loại dịch vụ** (`FREIGHT`, `RENTAL`, `WAREHOUSE` hoặc `INSUFFICIENT_INFO` nếu chưa đủ thông tin), **ý định** (`INQUIRY`, `QUOTE_REQUEST`, `CHANGE_REQUEST`, `COMPLAINT`) và **mức ưu tiên** (`LOW`, `NORMAL`, `HIGH`, `URGENT`) kèm điểm tin cậy và các dấu hiệu chính để phân luồng xử lý nhanh, đặc biệt không bỏ sót các ca khẩn cấp.

**Why this priority**: Giúp `SAL` định tuyến nhanh yêu cầu vào đúng hàng đợi xử lý và phát hiện sớm các yêu cầu giao gấp hoặc khiếu nại/sự cố.

**Independent Test**: Tạo các yêu cầu dịch vụ với nội dung rõ ràng (ví dụ: `"Cần thuê xe 3.5 tấn chở hàng gấp trong hôm nay, xin báo giá"`, `"Khiếu nại hàng giao trễ"`, hoặc `"Alo hỏi thăm"`), chạy phân loại `SRI-03` bằng `SAL` và xác minh nhãn đề xuất, điểm tin cậy, dấu hiệu giải thích và trạng thái `INSUFFICIENT_INFO` khi thiếu thông tin.

**Acceptance Scenarios**:

1. **Given** một yêu cầu có nội dung nêu rõ nhu cầu vận tải/thuê xe/kho và yêu cầu báo giá, **When** `SAL` kích hoạt phân loại `SRI-03`, **Then** hệ thống trả về nhãn dịch vụ, nhãn ý định, nhãn ưu tiên, điểm tin cậy (`0.0`–`1.0`) và danh sách các dấu hiệu chính dẫn tới gợi ý đó.
2. **Given** nội dung quá ngắn hoặc mơ hồ không đủ xác định loại dịch vụ, **When** chạy phân loại `SRI-03`, **Then** hệ thống trả về nhãn `INSUFFICIENT_INFO` (chưa đủ thông tin) thay vì đoán bừa một dịch vụ.
3. **Given** yêu cầu có dấu hiệu khẩn cấp (thời gian lấy hàng cận kề, từ khóa `"gấp"`, `"khẩn"`, sự cố/khiếu nại), **When** hệ thống gán mức ưu tiên, **Then** mức ưu tiên được tính theo bộ quy tắc minh bạch (không suy diễn giá trị khách hàng từ dữ liệu nhạy cảm) và nêu rõ lý do ưu tiên.

---

### User Story 2 - SAL xác nhận A1 trước khi áp dụng & Lưu Feedback (Priority: P1)

Là nhân viên Kinh doanh (`SAL`), sau khi xem kết quả phân loại đề xuất của `SRI-03`, tôi muốn tự mình chọn **Chấp nhận**, **Chỉnh sửa nhãn**, hoặc **Từ chối** (`A1`) trước khi hệ thống cập nhật loại dịch vụ/hàng đợi của yêu cầu, đồng thời lưu quyết định thành feedback đánh giá mô hình.

**Why this priority**: Đảm bảo AI không tự ý đổi loại dịch vụ hay ưu tiên trên yêu cầu khi chưa được `SAL` xác nhận, và cung cấp dữ liệu nhãn chuẩn để đo `Macro F1` và tỷ lệ cảnh báo giả (false alarm).

**Independent Test**: Sinh kết quả phân loại `PENDING_REVIEW`, thử `ACCEPTED` và `EDITED` với nhãn khác, kiểm tra trạng thái rà soát, đồng bộ feedback vào `AIInteractionLog`, và kiểm tra từ chối truy cập với người dùng không phải `SAL`.

**Acceptance Scenarios**:

1. **Given** một gợi ý phân loại đang chờ rà soát, **When** `SAL` chọn **Chấp nhận** hoặc **Sửa & Lưu** với nhãn xác nhận, **Then** hệ thống lưu nhãn cuối cùng, cập nhật feedback vào nhật ký AI Foundation, và cho phép `SAL` điều phối đúng hàng đợi.
2. **Given** một gợi ý phân loại đang chờ rà soát, **When** `SAL` chọn **Từ chối**, **Then** gợi ý được đánh dấu từ chối, yêu cầu giữ nguyên không thay đổi, và feedback được lưu lại.
3. **Given** người dùng không có quyền `SAL`, **When** kích hoạt phân loại hoặc gửi quyết định rà soát, **Then** hệ thống từ chối truy cập.

---

### User Story 3 - Tái sử dụng AI Foundation: Kill Switch, Fallback & Báo cáo đánh giá (Priority: P2)

Là Quản lý (`MGR`) hoặc Quản trị viên (`ADM`), tôi muốn `SRI-03` đi qua `AIGateway` (hỗ trợ công tắc `SRI03_ENABLED`, fallback xác định khi không có Gemini/lỗi mạng, ghi `AIInteractionLog`) và cung cấp số liệu tổng hợp phân bố nhãn + tỷ lệ chấp nhận/báo động giả (`HIGH`/`URGENT` bị `SAL` hạ xuống).

**Why this priority**: Đáp ứng tiêu chí nghiệm thu của `SRI-03` (`Macro F1 >= 0.85`, theo dõi recall ca khẩn cấp và tỷ lệ false alarm) và yêu cầu quản trị của `00_Overall_Proposal.pdf`.

**Independent Test**: Tắt cờ `SRI03_ENABLED` để xác minh chế độ disabled an toàn; chạy phân loại ở chế độ offline rule fallback; đăng nhập `MGR`/`ADM` kiểm tra thống kê phân loại và nhật ký `use_case_code="SRI-03"`.

**Acceptance Scenarios**:

1. **Given** cờ `SRI03_ENABLED` hoặc `AI_ENABLED` đang tắt, **When** `SAL` chạy phân loại, **Then** hệ thống không lỗi 500 và thông báo tính năng AI tạm tắt để xử lý thủ công.
2. **Given** nhà cung cấp AI ngoài không khả dụng hoặc timeout, **When** `SAL` chạy phân loại, **Then** hệ thống tự fallback về bộ phân loại xác định (rule + từ khóa + thời hạn) và ghi nhận `used_fallback=true` trong `AIInteractionLog`.
3. **Given** đã có các lượt phân loại và rà soát của `SAL`, **When** `MGR` hoặc `ADM` xem thống kê `SRI-03`, **Then** hệ thống hiển thị phân bố nhãn, tỷ lệ chấp nhận/sửa/từ chối và tỷ lệ cảnh báo khẩn cấp sai (false alarm).

---

### Edge Cases

- Khi văn bản chứa đồng thời tín hiệu của nhiều dịch vụ (vd: vừa nhắc thuê xe vừa nhắc gửi kho): hệ thống hạ độ tin cậy hoặc chọn nhãn có tín hiệu trội kèm cảnh báo cần làm rõ, hoặc trả `INSUFFICIENT_INFO` nếu cân bằng.
- Khi yêu cầu không có thông tin thời gian giao/nhận: quy tắc ưu tiên chỉ dựa trên nội dung văn bản (từ khóa gấp/sự cố/khiếu nại), không tự suy đoán hạn chót.
- Khi hai `SAL` cùng gửi quyết định rà soát lên cùng một kết quả phân loại: optimistic lock (`version`) chặn ghi đè và báo xung đột rõ ràng.
- Khi nội dung chứa mẫu prompt injection: dữ liệu được tách biệt như dữ liệu thuần túy và bộ kiểm tra hậu kiểm đảm bảo nhãn trả về luôn nằm trong tập enum hợp lệ.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001 (Phân loại 3 chiều + Chưa đủ thông tin)**: `SRI-03` PHẢI đề xuất:
  - `predicted_service_type`: `FREIGHT`, `RENTAL`, `WAREHOUSE`, hoặc `INSUFFICIENT_INFO`
  - `predicted_intent`: `INQUIRY`, `QUOTE_REQUEST`, `CHANGE_REQUEST`, `COMPLAINT`, hoặc `INSUFFICIENT_INFO`
  - `predicted_priority`: `LOW`, `NORMAL`, `HIGH`, hoặc `URGENT`
  kèm `confidence_score` (`0.0`–`1.0`) và danh sách `signals` giải thích các dấu hiệu chính.
- **FR-002 (Quy tắc ưu tiên minh bạch, không thiên lệch)**: Mức ưu tiên PHẢI dựa trên quy tắc minh bạch (thời gian dự kiến tới hạn, từ khóa khẩn cấp/sự cố/khiếu nại); TUYỆT ĐỐI KHÔNG suy diễn giá trị khách hàng từ dữ liệu nhạy cảm.
- **FR-003 (Xác nhận `A1` trước khi áp dụng)**: Hệ thống KHÔNG tự động đổi `service_type` hay hàng đợi của `ServiceRequest` khi chưa có xác nhận `ACCEPTED` hoặc `EDITED` từ `SAL`; mọi quyết định được lưu kèm `version` lock và đồng bộ feedback vào `AIInteractionLog`.
- **FR-004 (Tích hợp AI Foundation Gateway & Fallback)**: `SRI-03` PHẢI chạy qua `AIGateway`, hỗ trợ `SRI03_ENABLED`, và có bộ phân loại xác định (deterministic rule/scoring) làm fallback khi thiếu API key hoặc provider lỗi/timeout.
- **FR-005 (Phân quyền & Thống kê chất lượng)**: Chỉ `SAL` được kích hoạt phân loại và gửi quyết định rà soát; `MGR`/`ADM` được xem thống kê phân bố nhãn, tỷ lệ chấp nhận và tỷ lệ false alarm khẩn cấp.

### Key Entities

- **RequestClassificationResult**: Kết quả phân loại `SRI-03` gắn với `ServiceRequest`, gồm `predicted_service_type`, `predicted_intent`, `predicted_priority`, `confidence_score`, `signals_json`, `review_status` (`PENDING_REVIEW`, `ACCEPTED`, `EDITED`, `REJECTED`), `final_service_type`, `final_intent`, `final_priority`, `review_note`, `reviewed_by_username`, `reviewed_at`, `version`, và `ai_interaction_id`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 (Chất lượng phân loại dịch vụ)**: Đạt `Macro F1 >= 0.85` cho `predicted_service_type` trên tập test độc lập (bao gồm báo cáo confusion matrix).
- **SC-002 (Phát hiện ca khẩn cấp & Kiểm soát false alarm)**: Ưu tiên recall cao cho các ca `HIGH`/`URGENT` (sự cố, khiếu nại, giao gấp <= 24h) và đo lường được tỷ lệ false alarm qua feedback của `SAL`.
- **SC-003 (Kiểm soát con người `A1`)**: 100% lượt phân loại không tự ý thay đổi dữ liệu gốc của `ServiceRequest` khi `SAL` chưa xác nhận.
- **SC-004 (Độ trễ & Fallback)**: Chế độ deterministic fallback phản hồi `< 1 giây`, và chế độ có LLM `<= 8 giây` p95; 100% lỗi ngoài không gây HTTP 500.

## Assumptions

- Tái sử dụng `AI Foundation` (`AIGateway`, `AIRepository`, `AIInteractionLog`) từ `043` và văn bản chuẩn hóa đã duyệt từ `SRI-01` (nếu có).
- Tập kiểm thử `Macro F1` và confusion matrix có thể chạy offline bằng bộ test tự động trên tập mẫu đại diện tách biệt khỏi rule/prompt phát triển.
