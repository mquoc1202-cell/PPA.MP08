# Research: IDP-01 Phân Loại Và Trích Xuất Chứng Từ Thông Minh

**Feature**: `051-idp01-document-extraction` | **Date**: 2026-12-03

## 1. Kiểm tra an toàn tệp & Bảo toàn bản gốc

- **Decision**: Kiểm tra phần mở rộng (`.pdf`, `.jpg`, `.jpeg`, `.png`), giới hạn dung lượng (`<= 5 MB`), và chữ ký magic bytes (`%PDF-`, `\xff\xd8\xff`, `\x89PNG\r\n\x1a\n`) trước khi lưu vào `storage/idp_documents/` kèm mã băm SHA-256. Tệp gốc được lưu trước khi gọi AI; mọi lỗi AI chỉ đánh dấu `status='FAILED'` trên `IdpDocumentJob` và tăng `retry_count` khi chạy lại (tối đa `MAX_RETRIES = 3`), không bao giờ xóa tệp gốc.
- **Rationale**: Đáp ứng yêu cầu an toàn tệp và "File lỗi/OCR thất bại không làm mất bản gốc; job có trạng thái, retry giới hạn" (`01_AI_Requirements.pdf` trang 5–6).

## 2. Gemini Multimodal (`inlineData`) & Deterministic Fallback

- **Decision**: Mở rộng `GeminiProvider` trong `src/services/ai_gateway.py` hỗ trợ `inlineData` (base64 PDF/JPG/PNG + `responseSchema` JSON). Khi không có `GEMINI_API_KEY` hoặc provider lỗi/timeout, dùng bộ phân loại và trích xuất xác định trên text nhúng trong PDF/nội dung mô tả kèm kiểm tra từ khóa ảnh mờ/chữ viết tay.
- **Rationale**: Tận dụng tối đa năng lực đọc ảnh/PDF của Gemini 2.5 Flash ngoài thực tế trong khi test tự động chạy nhanh, ổn định 100% không cần mạng.

## 3. Ngưỡng tin cậy `< 0.70`, Không điền đoán & Lưu lịch sử sửa riêng

- **Decision**: Trường có `confidence < 0.70` hoặc bị đánh dấu mờ/không đọc được bắt buộc giữ `value = None` và `needs_manual_review = True`. Khi nhân viên sửa giá trị, bản trích xuất AI gốc (`extracted_fields_json`) được giữ bất biến; giá trị sau sửa lưu vào `reviewed_fields_json` và từng thay đổi được ghi thành dòng riêng trong `idp_field_edit_histories` kèm optimistic lock `version`.
- **Rationale**: Đảm bảo mức `A1` và tuyệt đối không tạo chứng từ `POSTED` tự động.
