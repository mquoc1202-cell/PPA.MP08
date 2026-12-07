# Research: IDP-04 Tóm Tắt Chứng Từ Và Sự Cố

**Feature**: `053-idp04-incident-summary` | **Date**: 2026-12-03

## 1. Tổng hợp dữ kiện 5 phần & Neo số liệu về vùng nguồn

- **Decision**: `IDP04SummaryService` tổng hợp dữ kiện từ `IdpDocumentJob` (kết quả `IDP-01`), `IdpValidationResult` mới nhất (`IDP-02`), và tùy chọn `TripIssue` (sự cố vận tải). Mỗi số liệu trong `key_metrics` lưu kèm `source_span` và `source_ref` trỏ về `job_code` / trường gốc để đảm bảo 100% số liệu khớp nguồn.
- **Rationale**: Đáp ứng yêu cầu `01_AI_Requirements.pdf` ("mọi số liệu quan trọng liên kết về vùng nguồn; 100% số liệu trong tóm tắt khớp nguồn").

## 2. Bộ lọc hậu kiểm chống suy luận trách nhiệm, bồi thường & phụ phí

- **Decision**: Áp dụng `_FORBIDDEN_LIABILITY_PATTERNS` kiểm tra cả đầu ra từ Gemini (`AIGateway.run_structured(use_case_code="IDP-04", ...)`) và nội dung người dùng chỉnh sửa trước khi lưu:
  - Chặn/thay thế các cụm từ quy kết lỗi/trách nhiệm pháp lý (*"chịu trách nhiệm pháp lý"*, *"lỗi hoàn toàn thuộc về"*, *"phải bồi thường"*), kết luận mức bồi thường (*"bồi thường \d+"*), hoặc tự phê duyệt phụ phí (*"duyệt phụ phí"*, *"phê duyệt chi phí"*).
- **Rationale**: Đảm bảo 0% kết luận trách nhiệm không được nêu trong tài liệu.

## 3. Chỉnh sửa trước khi lưu thành ghi chú nội bộ (`DRAFT` -> `SAVED_NOTE`)

- **Decision**: Lưu tách `IdpIncidentSummary` (`idp_incident_summaries`) gồm bản đề xuất 5 phần gốc (`summary_json`), `final_summary_text` do người dùng chỉnh sửa, `status` (`DRAFT` | `SAVED_NOTE`), và `version` cho optimistic locking.
- **Rationale**: Bảo toàn bản AI đề xuất gốc và tuân thủ mức tự động hóa `A1`.
