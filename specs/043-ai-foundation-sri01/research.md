# Research & Architectural Decisions: AI Foundation & SRI-01

## 1. Cách tích hợp Gemini API vào FastAPI
- **Decision**: Sử dụng `httpx` (đã có trong môi trường Python của dự án) gọi trực tiếp Gemini REST API (`generateContent` với `responseMimeType: "application/json"` và `responseSchema`) được bọc trong `GeminiProvider` thuộc `src/services/ai_gateway.py`.
- **Rationale**:
  - Tránh xung đột dependency hoặc làm nặng môi trường cài đặt (`google-generativeai` đã deprecated dần sang `google-genai`, trong khi `httpx` đã được cài sẵn và kiểm thử ổn định).
  - Kiểm soát trực tiếp `timeout=settings.AI_TIMEOUT_SECONDS` (mặc định 8s theo `AI-NFR-03`), retry giới hạn (1 lần cho lỗi mạng tạm thời), và dễ dàng mock trong `pytest` mà không cần gọi mạng.
- **Alternatives considered**: Cài thêm SDK `google-genai` — bị loại để giữ nhẹ dependency theo Constitution Principle V (Simplicity).

## 2. Kiến trúc Hybrid cho SRI-01 (Rule-based + LLM + Hậu kiểm)
- **Decision**: Thực thi theo pipeline 4 bước trong `SRI01NormalizationService`:
  1. **Sanitize & PII Guard**: Làm sạch HTML/control chars, giới hạn độ dài (<= 4000 ký tự), gắn cờ cảnh báo nếu phát hiện mẫu prompt injection.
  2. **Deterministic Rule Engine**: Chuẩn hóa khoảng trắng, số điện thoại Việt Nam (`+84`/`0xxx xxx xxx` → `0xxxxxxxxx`), đơn vị (`1.5tan`/`1,5 tấn` → `1500 kg`), định dạng ngày/giờ rõ ràng (`05/12`, `8h30`), đồng thời phát hiện các cụm từ mơ hồ (`"khoảng"`, `"tầm"`, `"sáng mai"` không rõ giờ, `"2-3 tấn"`) để tạo `warnings` và giữ nguyên đoạn gốc.
  3. **Optional Gemini Enhancement**: Nếu `AI_ENABLED=true`, `SRI01_ENABLED=true`, và `GEMINI_API_KEY` có giá trị, gửi văn bản tới `AIGateway` để phục hồi dấu tiếng Việt/viết tắt cho phần mô tả tự do dưới dạng JSON có schema. Nếu timeout/lỗi/tắt cờ → fallback ngay về kết quả bước 2 (`used_fallback=True`).
  4. **Post-Normalization Integrity Validator**: Trích xuất tất cả số điện thoại, số tiền, mã chứng từ (`REQ-`, `ORD-`, `QUO-`, `LOT-`), biển số xe (`\d{2}[A-Z]-...`) từ `original_text` và đối chiếu với `normalized_text`. Nếu phát hiện LLM tự ý thay đổi định danh quan trọng → hoàn nguyên đoạn định danh gốc và gắn cảnh báo toàn vẹn.
- **Rationale**: Đảm bảo 100% không làm sai định danh quan trọng (`SC-001`), hoạt động ổn định cả khi offline hoặc không có API key (`SC-004`).

## 3. Diff Highlighting & Review `A1`
- **Decision**: Dùng `difflib.SequenceMatcher` trên từng từ/cụm từ để sinh danh sách `changes` (`[{"before": ..., "after": ..., "reason": ...}]`) phục vụ hiển thị song song trước/sau trên UI.
- **Rationale**: Minh bạch, giải thích được từng chỗ thay đổi (`AI-NFR-10`), không phụ thuộc thư viện ngoài.
