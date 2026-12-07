---

description: "Danh sách tác vụ triển khai cho SRI-05 Sinh Câu Hỏi Làm Rõ Và Bản Tóm Tắt Bàn Giao"
---

# Tasks: SRI-05 Sinh Câu Hỏi Làm Rõ Và Bản Tóm Tắt Bàn Giao

**Input**: Design documents from `specs/047-sri05-clarification-handover/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/sri05_api.md`, `quickstart.md`

**Organization**: Các tác vụ được nhóm theo từng User Story (`US1`, `US2`, `US3`) để triển khai và kiểm thử độc lập.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc lẫn nhau)
- **[Story]**: Gắn với User Story (`US1`, `US2`, `US3`)

---

## Phase 1: Setup (Cấu hình cờ tính năng)

- [ ] T001 Bổ sung cờ `SRI05_ENABLED: bool` (mặc định `true`) trong `src/core/config.py`, `.env.example`, và hỗ trợ kiểm tra cờ `SRI-05` trong `src/services/ai_gateway.py`

---

## Phase 2: Foundational (Mô hình dữ liệu & Repository mở rộng)

**⚠️ CRITICAL**: Phải hoàn thành Phase 2 trước khi bắt đầu US1, US2, US3.

- [ ] T002 [P] Tạo SQLAlchemy model `RequestClarificationDraft` (`request_clarification_drafts` — tham chiếu `data-model.md` §1: `RequestClarificationDraft.service_type`, `RequestClarificationDraft.review_status`, `RequestClarificationDraft.usefulness_rating`, `RequestClarificationDraft.version`) trong `src/models/request_clarification_draft.py`
- [ ] T003 Export `RequestClarificationDraft` trong `src/models/__init__.py`
- [ ] T004 [P] Tạo Pydantic v2 schemas (`GenerateClarificationInput`, `ClarificationQuestionItem`, `HandoverSummaryItem`, `ClarificationDraftResponse`, `ClarificationReviewInput`, `ClarificationMetricsResponse`) trong `src/schemas/ai_sri05.py`
- [ ] T005 Mở rộng `AIRepository` với `create_clarification_draft`, `get_clarification_draft_by_id`, `get_latest_clarification_draft_for_request`, `update_clarification_review_with_lock`, và `get_sri05_metrics` trong `src/repositories/ai_repo.py` (depends on T002, T003)

**Checkpoint**: Nền tảng dữ liệu `SRI-05` sẵn sàng.

---

## Phase 3: User Story 1 - Sinh câu hỏi làm rõ đúng phần thiếu/mâu thuẫn & chặn cam kết (Priority: P1) 🎯 MVP

**Goal**: Tổng hợp dữ liệu từ `ServiceRequest`, `SRI-03`, `SRI-04`, `ServiceRequestClarification`; đối chiếu bộ trường bắt buộc theo dịch vụ (`FREIGHT`/`RENTAL`/`WAREHOUSE`); chỉ sinh câu hỏi cho phần thiếu/mâu thuẫn; chặn 100% cam kết giá/lịch xe vô căn cứ.

- [ ] T006 [US1] Implement `SRI05ClarificationService.generate_clarification` (thu thập dữ liệu đã biết/xác nhận, đối chiếu `REQUIRED_FIELDS_BY_SERVICE`, deterministic generator + optional Gemini qua `AIGateway`, bộ lọc hậu kiểm `_NO_COMMITMENT_PATTERNS`, ghi `AIInteractionLog` `use_case_code="SRI-05"` + `RequestClarificationDraft`) trong `src/services/sri05_clarification_service.py` (depends on T001, T004, T005)
- [ ] T007 [US1] Implement endpoint `POST /api/v1/ai/sri-05/requests/{request_code}/generate` (chỉ `SAL`) trong `src/api/v1/ai_sri05.py` và đăng ký router vào `src/api/v1/api_router.py` (depends on T006)
- [ ] T008 [US1] Tích hợp SSR `latest_clarification_draft` và route `POST /sales/requests/{request_code}/ai-clarify` trong `src/web/sales_requests_intake.py` (depends on T006)
- [ ] T009 [US1] Bổ sung thẻ **Câu Hỏi Làm Rõ & Tóm Tắt Bàn Giao (AI SRI-05)** hiển thị danh sách trường thiếu/mâu thuẫn và câu hỏi đề xuất trong `src/templates/sales/requests/detail.html` (depends on T008)
- [ ] T010 [P] [US1] Viết unit test kiểm tra >= 50 case đại diện (>= 95% phủ trường bắt buộc thiếu, 100% không hỏi lại trường đã xác nhận, 100% chặn cam kết giá/lịch xe) trong `tests/unit/test_sri05_clarification.py`

---

## Phase 4: User Story 2 - Bản tóm tắt bàn giao 5 phần & SAL chỉnh sửa, sao chép, lưu xác nhận (Priority: P1)

**Goal**: Tạo bản tóm tắt bàn giao 5 phần (`need_summary`, `confirmed_data`, `unclear_items`, `deadline`, `reference_code`); cho phép `SAL` sửa nội dung, sao chép sạch để gửi kênh ngoài, và lưu review (`ACCEPTED`/`EDITED`/`REJECTED`) với optimistic lock `version` (tuyệt đối không tự gửi ra ngoài).

- [ ] T011 [US2] Implement `SRI05ClarificationService.review_clarification` (kiểm tra hậu kiểm nội dung chỉnh sửa, khóa lạc quan `version`, lưu `final_questions_json` & `final_handover_summary`, đồng bộ `feedback_status` về `AIInteractionLog`) trong `src/services/sri05_clarification_service.py` (depends on T006)
- [ ] T012 [US2] Implement endpoint `POST /api/v1/ai/sri-05/drafts/{draft_id}/review` (chỉ `SAL`) trong `src/api/v1/ai_sri05.py` và handler SSR `POST /sales/requests/{request_code}/ai-clarify/{draft_id}/review` trong `src/web/sales_requests_intake.py` (depends on T011)
- [ ] T013 [US2] Bổ sung phần hiển thị bản tóm tắt 5 phần, nút sao chép nhanh (Clipboard), form chỉnh sửa câu hỏi/tóm tắt và nút lưu xác nhận/từ chối vào thẻ `SRI-05` trong `src/templates/sales/requests/detail.html` (depends on T009, T012)
- [ ] T014 [P] [US2] Viết integration test SSR cho luồng sinh câu hỏi & tóm tắt → chỉnh sửa/lưu xác nhận → đồng bộ feedback trong `tests/integration/test_sri05_workflow.py`

---

## Phase 5: User Story 3 - Kill Switch, Fallback & Đánh giá hữu ích / Thống kê chất lượng (Priority: P2)

**Goal**: Hỗ trợ `SRI05_ENABLED` kill switch, fallback xác định khi AI lỗi/timeout, cho phép `SAL` chấm điểm hữu ích (1–5), và cung cấp `GET /api/v1/ai/sri-05/metrics` cho `MGR`/`ADM`.

- [ ] T015 [US3] Implement `SRI05ClarificationService.get_metrics` và endpoint `GET /api/v1/ai/sri-05/metrics` (chỉ `MGR`/`ADM`) trong `src/services/sri05_clarification_service.py` và `src/api/v1/ai_sri05.py` (depends on T005, T007, T011)
- [ ] T016 [P] [US3] Viết contract & RBAC test cho toàn bộ `/api/v1/ai/sri-05/*` (bao gồm `409` version conflict, `403` RBAC, `SRI05_ENABLED=false`, và `usefulness_rating` metrics) trong `tests/contract/test_ai_sri05_api.py`

---

## Phase 6: Polish & Verification

- [ ] T017 Chạy toàn bộ test suite `SRI-01`..`SRI-05` và `sales_intake` xác nhận 100% pass
- [ ] T018 Cập nhật đồ thị tri thức bằng `graphify update .`

---

## Dependencies & Execution Order

- **Phase 1 (`T001`)** → **Phase 2 (`T002`–`T005`)** → **Phase 3 (`US1`)** → **Phase 4 (`US2`)** → **Phase 5 (`US3`)** → **Phase 6 (`T017`–`T018`)**.
- Trong Phase 2: `T002` và `T004` có thể chạy song song `[P]`.
- Trong mỗi User Story: các tác vụ viết test (`T010`, `T014`, `T016`) độc lập file nên có thể triển khai song song sau khi có interface/contract.

## Implementation Strategy

- **MVP (User Story 1)**: Hoàn thành `T001`–`T010` để `SAL` sinh được câu hỏi làm rõ đúng phần thiếu/mâu thuẫn và kiểm chứng bằng 50+ case test.
- **Incremental Delivery**: Nối tiếp `US2` (tóm tắt 5 phần + sửa/copy/lưu) và `US3` (rating 1–5 + metrics cho `MGR`/`ADM`).
