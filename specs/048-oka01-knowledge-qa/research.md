# Research: OKA-01 Trợ Lý Tri Thức Nghiệp Vụ — Hỏi Đáp Theo Vai Trò Có Trích Dẫn

**Feature**: `048-oka01-knowledge-qa` | **Date**: 2026-12-02

## 1. Lưu trữ & Lập chỉ mục tri thức (`KnowledgeDocument` + `KnowledgeChunk`)

- **Decision**: Lưu kho tài liệu và các đoạn chunk đã phân tách trong SQLite (`knowledge_documents`, `knowledge_chunks`), hỗ trợ nạp qua service/API (`ADM`/`MGR`) và đi kèm bộ tài liệu Policy/SOP/Template chuẩn cho 6 phân hệ (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`) để sử dụng ngay.
- **Rationale**: Thư mục `Business_Documents` chưa tồn tại trong repo; lưu trong DB với schema chuẩn giúp giữ nguyên `doc_code`, `version`, `status` (`ACTIVE` / `SUPERSEDED`), `effective_date`, `classification`, `allowed_roles`, `srs_refs`, `section_path` và đảm bảo không trộn nội dung giữa hai phiên bản/tài liệu.
- **Alternatives considered**: Đọc trực tiếp PDF lúc runtime — bị loại vì chậm, khó định vị mục/đoạn citation chính xác và không hỗ trợ versioning/role-filtering ổn định.

## 2. Truy xuất có kiểm soát quyền đọc (Pre-filtered Hybrid Retrieval)

- **Decision**: Áp dụng lọc quyền đọc (`allowed_roles`) **trước** khi tính điểm xếp hạng (pre-filtering), kết hợp:
  1. Chuẩn hóa tiếng Việt không dấu + tách từ ghép nghiệp vụ + TF-IDF/BM25 nhẹ trên Python thuần (không phụ thuộc vector DB ngoài).
  2. Ưu tiên tài liệu `ACTIVE`; nếu có tài liệu `SUPERSEDED` liên quan cùng chủ đề và khác nội dung, đánh dấu `conflict_notice` để Process Owner xử lý chứ không dùng `SUPERSEDED` làm quy định hiện hành.
  3. Ngưỡng căn cứ tối thiểu (`MIN_RETRIEVAL_SCORE`): nếu không có đoạn `ACTIVE` đạt ngưỡng, trả về `insufficient_evidence = True` (*"Chưa đủ căn cứ"*) ngay lập tức, không gọi LLM suy diễn.
- **Rationale**: Đáp ứng tuyệt đối `0%` rò rỉ tài liệu trái quyền (`SC-003`), `Recall@5 >= 0.90` trên tập 80 câu hỏi (`SC-001`), và tuân thủ nguyên tắc Simplicity của Hiến pháp.

## 3. Sinh câu trả lời có cấu trúc & Citation bắt buộc

- **Decision**: Dùng `AIGateway.run_structured(use_case_code="OKA-01", ...)` với `response_schema` ép trả về đúng 3 phần (**Policy/Rule trước → SOP thực hiện sau → Template cần dùng**) và danh sách `citations` tham chiếu `chunk_id` hợp lệ từ tập đoạn đã truy xuất. Nếu không có `GEMINI_API_KEY` hoặc provider lỗi/timeout, fallback sang trình tổng hợp trích xuất xác định từ top-k đoạn `ACTIVE`.
- **Rationale**: Đảm bảo 100% kết luận nghiệp vụ gắn citation định vị được về đoạn nguồn và không phụ thuộc vào kết nối mạng khi chạy test.

## 4. Nhật ký tương tác & Bảo mật dữ liệu nhạy cảm

- **Decision**: Ghi `AIInteractionLog` (`use_case_code="OKA-01"`) chỉ lưu tóm tắt câu hỏi đã tối thiểu hóa PII và danh sách mã tài liệu/citation, không lưu toàn bộ nội dung tài liệu nội bộ vào bảng log. Phản hồi **Đúng / Sai / Thiếu** (`CORRECT` / `INCORRECT` / `INCOMPLETE`) được lưu trên `KnowledgeQaTurn` và đồng bộ `ACCEPTED` / `REJECTED` / `EDITED` về `AIInteractionLog`.
- **Rationale**: Tuân thủ đúng yêu cầu `01_AI_Requirements.pdf` trang 4 ("log không lưu toàn bộ tài liệu nội bộ nếu không cần") và chuẩn `AIInteractionLog.feedback_status`.
