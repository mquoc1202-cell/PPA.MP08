# Research & Architectural Decisions: SRI-02

## 1. Thuật toán chấm điểm ứng viên trùng (Deterministic Scoring Engine)
- **Decision**: Dùng mô hình chấm điểm có trọng số (0.0 – 1.0) trên tập yêu cầu gần đây (30 ngày, loại trừ chính `source_request_id`) với các tín hiệu rõ ràng:
  1. **Liên hệ (tối đa +0.40)**: Trùng `phone_normalized` (+0.35) hoặc trùng `email` viết thường (+0.15, cộng dồn tối đa 0.40).
  2. **Loại dịch vụ (+0.15)**: Trùng `service_type` (`FREIGHT` / `RENTAL` / `WAREHOUSE`).
  3. **Thời gian (+0.15)**: Khoảng cách `created_at` trong vòng 48 giờ (+0.15) hoặc 7 ngày (+0.08).
  4. **Địa điểm & Nội dung (tối đa +0.30)**: So khớp độ trùng từ khóa (Jaccard token overlap trên tiếng Việt đã tách từ đơn giản) giữa địa điểm lấy/giao + mô tả hàng hóa (ưu tiên lấy bản chuẩn hóa đã duyệt của `SRI-01` nếu có).
- **Ngưỡng lọc & Top-K**: Chỉ giữ ứng viên có `similarity_score >= 0.35`, sắp xếp giảm dần theo điểm và cắt tối đa **5 ứng viên**.
- **Rationale**: Minh bạch, giải thích được 100% lý do khớp (`["Trùng số điện thoại liên hệ", "Cùng loại dịch vụ FREIGHT", ...]`), không tốn quota LLM ở bước lọc ứng viên, chạy cực nhanh dưới 20ms.

## 2. Tăng cường qua `AIGateway` (Optional Gemini Semantic Reason)
- **Decision**: Sau khi chọn được top 5 ứng viên deterministic, nếu `AI_ENABLED=true`, `SRI02_ENABLED=true` và có `GEMINI_API_KEY`, có thể gọi `AIGateway.run_structured(...)` để bổ sung nhận xét ngữ nghĩa ngắn gọn cho các cặp nghi ngờ; nếu tắt cờ hoặc lỗi/timeout thì fallback ngay về danh sách lý do deterministic.
- **Rationale**: Đáp ứng `AI-NFR-02` (không gián đoạn khi AI ngoài lỗi) và `AI-NFR-07` (tắt mở độc lập qua `SRI02_ENABLED`).

## 3. Không tự gộp & Theo dõi tỷ lệ bỏ qua
- **Decision**: Mọi quyết định (`CONFIRMED_DUPLICATE`, `LINKED_FOLLOWUP`, `NOT_DUPLICATE`) chỉ lưu ở `DuplicateCheckCandidate` và đồng bộ `feedback_status` vào `AIInteractionLog`, tuyệt đối không sửa/gộp `ServiceRequest` hay `Customer`. Bổ sung endpoint `GET /api/v1/ai/sri-02/metrics` cho `MGR`/`ADM` xem số cảnh báo `PENDING` (chưa xử lý / bị bỏ qua) so với tổng cảnh báo.
