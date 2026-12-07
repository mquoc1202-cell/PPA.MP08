---

description: "Danh sách tác vụ triển khai cho OKA-01 Trợ Lý Tri Thức Nghiệp Vụ — Hỏi Đáp Theo Vai Trò Có Trích Dẫn"
---

# Tasks: OKA-01 Trợ Lý Tri Thức Nghiệp Vụ — Hỏi Đáp Theo Vai Trò Có Trích Dẫn

**Input**: Design documents from `specs/048-oka01-knowledge-qa/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/oka01_api.md`, `quickstart.md`

**Organization**: Các tác vụ được nhóm theo từng User Story (`US1`, `US2`, `US3`) để triển khai và kiểm thử độc lập.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc lẫn nhau)
- **[Story]**: Gắn với User Story (`US1`, `US2`, `US3`)

---

## Phase 1: Setup (Cấu hình cờ tính năng)

- [X] T001 Bổ sung cờ `OKA01_ENABLED: bool` (mặc định `true`) trong `src/core/config.py`, `.env.example`, và hỗ trợ kiểm tra cờ `OKA-01` trong `src/services/ai_gateway.py`

---

## Phase 2: Foundational (Mô hình dữ liệu & Repository mở rộng)

**⚠️ CRITICAL**: Phải hoàn thành Phase 2 trước khi bắt đầu US1, US2, US3.

- [X] T002 [P] Tạo SQLAlchemy models `KnowledgeDocument` (`knowledge_documents` — tham chiếu `data-model.md` §1: `KnowledgeDocument.doc_type`, `KnowledgeDocument.status`), `KnowledgeChunk` (`knowledge_chunks` — `data-model.md` §2), và `KnowledgeQaTurn` (`knowledge_qa_turns` — `data-model.md` §3: `KnowledgeQaTurn.feedback_status`) trong `src/models/knowledge_base.py`
- [X] T003 Export `KnowledgeDocument`, `KnowledgeChunk`, `KnowledgeQaTurn` trong `src/models/__init__.py`
- [X] T004 [P] Tạo Pydantic v2 schemas (`KnowledgeDocumentCreateInput`, `KnowledgeAskInput`, `KnowledgeCitationItem`, `KnowledgeChunkDetailResponse`, `KnowledgeAskResponse`, `KnowledgeFeedbackInput`, `KnowledgeMetricsResponse`) trong `src/schemas/ai_oka01.py`
- [X] T005 Mở rộng `AIRepository` với `create_knowledge_document_with_chunks`, `list_accessible_chunks_for_role`, `get_knowledge_chunk_by_id`, `create_knowledge_qa_turn`, `get_knowledge_qa_turn_by_id`, `list_recent_qa_turns_for_user`, `update_knowledge_qa_feedback`, và `get_oka01_metrics` trong `src/repositories/ai_repo.py` (depends on T002, T003)

**Checkpoint**: Nền tảng lưu trữ tri thức `OKA-01` sẵn sàng.

---

## Phase 3: User Story 1 - Hỏi đáp tiếng Việt có cấu trúc Policy → SOP → Template & Citation (Priority: P1) 🎯 MVP

**Goal**: Nạp kho tài liệu chuẩn cho 6 phân hệ (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`), truy xuất hybrid tiếng Việt theo đoạn chunk (không trộn phiên bản), trả lời có cấu trúc Policy → SOP → Template kèm citation và mở xem đúng đoạn nguồn.

- [X] T006 [US1] Implement parser/chunker Markdown giữ heading & metadata (`ingest_document`, `seed_default_knowledge_corpus`) và bộ truy xuất tiếng Việt + sinh câu trả lời cấu trúc (`ask_question`, `get_chunk_detail`) trong `src/services/oka01_knowledge_service.py` (depends on T001, T004, T005)
- [X] T007 [US1] Implement endpoints `POST /api/v1/ai/oka-01/ask`, `GET /api/v1/ai/oka-01/chunks/{chunk_id}`, và `POST /api/v1/ai/oka-01/documents` trong `src/api/v1/ai_oka01.py` và đăng ký router vào `src/api/v1/api_router.py` (depends on T006)
- [X] T008 [US1] Tạo SSR router `GET /knowledge` và `POST /knowledge/ask` trong `src/web/knowledge.py` và đăng ký vào `src/main.py` (depends on T006)
- [X] T009 [US1] Tạo giao diện hỏi đáp tri thức hiển thị câu trả lời Policy/SOP/Template, danh sách citation và modal/panel mở xem đoạn nguồn trong `src/templates/knowledge/index.html` (depends on T008)

---

## Phase 4: User Story 2 - Lọc quyền đọc theo vai trò, xử lý mâu thuẫn & "chưa đủ căn cứ" (Priority: P1)

**Goal**: Lọc quyền đọc `allowed_roles` trước khi xếp hạng (0% lộ tài liệu trái quyền), ưu tiên tài liệu `ACTIVE` khi mâu thuẫn với `SUPERSEDED` kèm cảnh báo Process Owner, và trả lời *"chưa đủ căn cứ"* khi thiếu nguồn.

- [X] T010 [US2] Hoàn thiện bộ lọc quyền đọc trước truy xuất (pre-filter `allowed_roles` tại repository & `get_chunk_detail`), phát hiện xung đột `ACTIVE` vs `SUPERSEDED`, và ngưỡng *"chưa đủ căn cứ"* (`MIN_RETRIEVAL_SCORE`) trong `src/services/oka01_knowledge_service.py` (depends on T006)
- [X] T011 [P] [US2] Viết unit test đánh giá >= 80 câu hỏi (`Recall@5 >= 0.90`, `100%` citation hợp lệ, `0%` rò rỉ tài liệu trái quyền, xử lý mâu thuẫn `ACTIVE` vs `SUPERSEDED`, và *"chưa đủ căn cứ"*) trong `tests/unit/test_oka01_knowledge.py`

---

## Phase 5: User Story 3 - Phản hồi Đúng/Sai/Thiếu & Thống kê chất lượng OKA-01 (Priority: P2)

**Goal**: Cho phép người dùng gửi phản hồi **Đúng / Sai / Thiếu** (`CORRECT` / `INCORRECT` / `INCOMPLETE`), đồng bộ về `AIInteractionLog`, và cung cấp `GET /api/v1/ai/oka-01/metrics` cho `MGR`/`ADM`.

- [X] T012 [US3] Implement `submit_feedback` và `get_metrics` trong `src/services/oka01_knowledge_service.py` (depends on T005, T006)
- [X] T013 [US3] Implement `POST /api/v1/ai/oka-01/turns/{turn_id}/feedback` và `GET /api/v1/ai/oka-01/metrics` trong `src/api/v1/ai_oka01.py`, cùng SSR `POST /knowledge/turns/{turn_id}/feedback` trong `src/web/knowledge.py` và nút phản hồi trên `src/templates/knowledge/index.html` (depends on T009, T012)
- [X] T014 [P] [US3] Viết contract & RBAC test cho toàn bộ `/api/v1/ai/oka-01/*` (6 vai trò hỏi đáp, `403` khi mở chunk trái quyền, `MGR`/`ADM` ingest & metrics) trong `tests/contract/test_ai_oka01_api.py`
- [X] T015 [P] [US3] Viết integration test SSR cho luồng đăng nhập → `/knowledge` → hỏi đáp có citation → gửi phản hồi `CORRECT` trong `tests/integration/test_oka01_workflow.py`

---

## Phase 6: Polish & Verification

- [X] T016 Bổ sung liên kết điều hướng tới `/knowledge` trên thanh điều hướng chung (nếu phù hợp) trong `src/templates/layout/base.html` và chạy kiểm thử toàn bộ `OKA-01`
- [X] T017 Cập nhật đồ thị tri thức bằng `graphify update .`

---

## Dependencies & Execution Order

- **Phase 1 (`T001`)** → **Phase 2 (`T002`–`T005`)** → **Phase 3 (`US1`)** → **Phase 4 (`US2`)** → **Phase 5 (`US3`)** → **Phase 6 (`T016`–`T017`)**.
- Trong Phase 2: `T002` và `T004` có thể chạy song song `[P]`.
- Các file test (`T011`, `T014`, `T015`) có thể viết song song sau khi có service/API.
