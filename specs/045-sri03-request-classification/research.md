# Research & Architectural Decisions: SRI-03

## 1. Bộ phân loại dịch vụ & ý định Hybrid (Deterministic + Optional Gemini)
- **Decision**:
  - **Deterministic Service Classifier**: Chấm điểm từ khóa tiếng Việt theo 3 nhóm (`FREIGHT`: vận tải, giao hàng, chở hàng, lấy/giao, tải trọng, kg/tấn; `RENTAL`: thuê xe, tự lái, có tài, bàn giao xe, kilomet, ngày thuê; `WAREHOUSE`: lưu kho, nhập kho, xuất kho, tồn kho, pallet, kiện, lưu bãi). Nếu tổng điểm dưới ngưỡng hoặc khoảng cách giữa top 1 và top 2 quá nhỏ (nhập nhằng cân bằng) → trả `INSUFFICIENT_INFO` (`confidence < 0.45`).
  - **Deterministic Intent Classifier**: Phân biệt `COMPLAINT` (khiếu nại, trễ, hư hỏng, mất hàng, phản ánh), `CHANGE_REQUEST` (đổi lịch, thay đổi, hủy, dời ngày, bổ sung), `QUOTE_REQUEST` (báo giá, giá cước, chi phí, đặt dịch vụ, cần chuyển/thuê/gửi), `INQUIRY` (hỏi thông tin, tư vấn, thủ tục, cho hỏi).
  - **Optional Gemini Enhancement**: Khi `AI_ENABLED=true`, `SRI03_ENABLED=true` và có `GEMINI_API_KEY`, gọi `AIGateway.run_structured` để phân loại ngữ nghĩa; hậu kiểm đảm bảo mọi nhãn trả về thuộc enum hợp lệ, nếu không hợp lệ hoặc timeout/lỗi thì fallback tức thì về kết quả deterministic.

## 2. Quy tắc ưu tiên minh bạch (Priority Rules)
- **Decision**: Tính `predicted_priority` hoàn toàn bằng rule minh bạch (LLM không tự bịa mức ưu tiên):
  - `URGENT`: Có dấu hiệu `COMPLAINT`/sự cố nghiêm trọng, hoặc từ khóa khẩn (`gấp`, `khẩn`, `ngay hôm nay`, `hoả tốc`), hoặc thời gian dự kiến còn `<= 12 giờ`.
  - `HIGH`: Thời gian dự kiến còn `<= 24 giờ` hoặc là `CHANGE_REQUEST` ảnh hưởng lịch cận kề.
  - `NORMAL`: Yêu cầu `QUOTE_REQUEST` / `INQUIRY` thông thường với thời gian `> 24 giờ`.
  - `LOW`: Yêu cầu hỏi thông tin chung chưa có mốc thời gian cụ thể (`INQUIRY` không gấp).
- **Rationale**: Tuân thủ 100% yêu cầu `SRI-03` (*"Nhãn ưu tiên dựa trên rule minh bạch... không suy diễn giá trị khách hàng từ dữ liệu nhạy cảm"*).

## 3. Đánh giá `Macro F1 >= 0.85` & False Alarm
- **Decision**: Trong unit test viết tập đánh giá độc lập gồm các câu tiếng Việt đa dạng cho `FREIGHT`, `RENTAL`, `WAREHOUSE`, tính `Macro F1` và confusion matrix, đồng thời API `/api/v1/ai/sri-03/metrics` thống kê tỷ lệ `ACCEPTED`/`EDITED`/`REJECTED` và tỷ lệ cảnh báo khẩn cấp (`HIGH`/`URGENT`) bị `SAL` hạ xuống hoặc từ chối (`false_alarm_rate`).
