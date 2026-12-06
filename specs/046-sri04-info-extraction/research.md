# Research & Architectural Decisions: SRI-04

## 1. Bộ trích xuất trường theo 3 loại dịch vụ (Deterministic Regex/Rule + Optional Gemini)
- **Decision**:
  - **FREIGHT**: `pickup_location`, `dropoff_location`, `expected_pickup_time`, `cargo_description`, `estimated_weight_kg`, `contact_name`, `phone`.
  - **RENTAL**: `desired_vehicle_type`, `capacity_kg`, `expected_start_time`, `expected_end_time`, `handover_location`, `contact_name`, `phone`.
  - **WAREHOUSE**: `cargo_description`, `quantity_and_unit`, `expected_inbound_time`, `expected_outbound_time`, `needs_transport_link`, `contact_name`, `phone`.
  - **Deterministic Extractor**: Dùng regex tiếng Việt chuẩn hóa bắt chính xác SĐT (`0xxxxxxxxx`), khối lượng (`kg`/`tấn` → quy đổi kg), số lượng + đơn vị (`pallet`/`kiện`/`thùng`), ngày/giờ (`HH:MM`, `dd/mm`), điểm lấy/giao (sau `"từ ... đến/tới/về ..."`), loại xe (`xe X tấn` / `tự lái` / `có tài`), và ghi lại chính xác `source_span` từ câu gốc.
  - **Optional Gemini Enhancement**: Khi `AI_ENABLED=true`, `SRI04_ENABLED=true` và có `GEMINI_API_KEY`, gọi `AIGateway.run_structured` để trích xuất bổ sung các trường tự do (mô tả hàng, địa chỉ phức tạp); kết quả luôn phải đi qua bộ kiểm tra Stage 1.

## 2. Kiểm tra bằng Rule Stage 1 & Ngưỡng Confidence
- **Decision**:
  - Ngưỡng tối thiểu `CONFIDENCE_THRESHOLD = 0.65`: trường có `confidence < 0.65` được gắn `needs_manual_review = True` và `validation_warning = "Độ tin cậy dưới ngưỡng 0.65, không tự lưu"`.
  - Kiểm tra Stage 1:
    - `estimated_weight_kg <= 0` hoặc `quantity <= 0` → gắn cảnh báo xung đột số lượng/tải trọng.
    - Lẫn đơn vị hoặc khoảng ước lượng (`2-3 tấn`) → gắn cảnh báo xung đột đơn vị.
    - `expected_end_time <= expected_start_time` (hoặc `expected_outbound_time <= expected_inbound_time`) → gắn cảnh báo sai thứ tự thời gian.
    - SĐT không đúng 10–11 chữ số bắt đầu bằng `0` → gắn cảnh báo định dạng SĐT.
