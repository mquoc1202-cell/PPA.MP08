---

description: "Danh sách tác vụ triển khai cho SRI-02 Phát Hiện Yêu Cầu Trùng Hoặc Liên Quan"
---

# Tasks: SRI-02 Phát Hiện Yêu Cầu Trùng Hoặc Liên Quan

**Input**: Design documents from `specs/044-sri02-duplicate-detection/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/sri02_api.md`, `quickstart.md`

**Organization**: Các tác vụ được nhóm theo từng User Story (`US1`, `US2`, `US3`) để triển khai và kiểm thử độc lập từng phần.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc lẫn nhau)
- **[Story]**: Gắn với User Story (`US1`, `US2`, `US3`)

---

## Phase 1: Setup (Cấu hình cờ tính năng)

- [X] T001 Bổ sung cờ `SRI02_ENABLED: bool` (mặc định `true`) trong `src/core/config.py`, `.env.example`, và xử lý kiểm tra cờ `SRI-02` trong `src/services/ai_gateway.py`

---

## Phase 2: Foundational (Mô hình dữ liệu & Repository mở rộng)

**⚠️ CRITICAL**: Phải hoàn thành Phase 2 trước khi bắt đầu US1, US2, US3.

- [X] T002 [P] Tạo SQLAlchemy model `DuplicateCheckCandidate` (`duplicate_check_candidates` — tham chiếu `data-model.md` §1: `source_request_id`, `candidate_request_id`, `ai_interaction_id`, `similarity_score`, `match_reasons_json`, `decision_status`, `version`) và enum `DuplicateDecisionStatus` trong `src/models/duplicate_check_candidate.py`
- [X] T003 Export `DuplicateCheckCandidate` và `DuplicateDecisionStatus` trong `src/models/__init__.py`
- [X] T004 [P] Tạo Pydantic v2 schemas (`DuplicateCandidateItem`, `DuplicateCheckResponse`, `DuplicateDecisionInput`, `DuplicateMetricsResponse`) trong `src/schemas/ai_sri02.py`
- [X] T005 Mở rộng `AIRepository` với các hàm `create_duplicate_candidates`, `list_latest_duplicates_for_request`, `get_duplicate_candidate_by_id`, `update_duplicate_decision_with_lock` và `get_sri02_metrics` trong `src/repositories/ai_repo.py` (depends on T002, T003)

**Checkpoint**: Nền tảng dữ liệu `SRI-02` sẵn sàng.

---

## Phase 3: User Story 1 - Gợi ý tối đa 5 ứng viên trùng kèm lý do khớp (Priority: P1) 🎯 MVP

**Goal**: Chấm điểm các yêu cầu gần đây (SĐT, email, loại dịch vụ, thời gian, địa điểm, nội dung; ưu tiên bản chuẩn hóa `SRI-01` nếu có), trả về tối đa 5 ứng viên kèm lý do khớp, không tự gộp hồ sơ.

**Independent Test**: Tạo 2 yêu cầu trùng SĐT/dịch vụ/địa điểm, chạy `POST /api/v1/ai/sri-02/requests/{request_code}/check` bằng `SAL`, xác minh tối đa 5 ứng viên và không gộp hồ sơ.

- [X] T006 [US1] Implement `SRI02DuplicateService.check_duplicates` (lọc cửa sổ 30 ngày, loại trừ chính nó, chấm điểm đa chiều, tùy chọn giải thích qua `AIGateway`, giới hạn top 5, ghi `AIInteractionLog` `use_case_code="SRI-02"` + `DuplicateCheckCandidate`) trong `src/services/sri02_duplicate_service.py` (depends on T001, T004, T005)
- [X] T007 [US1] Implement endpoint `POST /api/v1/ai/sri-02/requests/{request_code}/check` (chỉ `SAL`) trong `src/api/v1/ai_sri02.py` và đăng ký router vào `src/api/v1/api_router.py` (depends on T006)
- [X] T008 [US1] Tích hợp SSR `latest_duplicates` và route `POST /sales/requests/{request_code}/ai-duplicates` trong `src/web/sales_requests_intake.py` (depends on T006)
- [X] T009 [US1] Bổ sung thẻ **Phát hiện yêu cầu trùng / liên quan (AI SRI-02)** hiển thị danh sách tối đa 5 ứng viên, điểm tương đồng và lý do khớp trong `src/templates/sales/requests/detail.html` (depends on T008)
- [X] T010 [P] [US1] Viết unit test chấm điểm đa chiều, giới hạn top 5, `precision@5` trên tập mẫu và không tự gộp hồ sơ trong `tests/unit/test_sri02_duplicate.py`

---

## Phase 4: User Story 2 - Quyết định xử lý cảnh báo & Lưu Feedback (Priority: P1)

**Goal**: Cho phép `SAL` chọn `CONFIRMED_DUPLICATE`, `LINKED_FOLLOWUP`, hoặc `NOT_DUPLICATE`, khóa `version` chống ghi đè đồng thời và đồng bộ feedback về `AIInteractionLog`.

- [X] T011 [US2] Implement `SRI02DuplicateService.record_decision` (optimistic lock `version`, chặn chốt lại khi khác `PENDING`, đồng bộ `feedback_status` sang `AIInteractionLog`) trong `src/services/sri02_duplicate_service.py` (depends on T006)
- [X] T012 [US2] Implement endpoint `POST /api/v1/ai/sri-02/candidates/{candidate_id}/decision` (chỉ `SAL`) trong `src/api/v1/ai_sri02.py` và handler SSR `POST /sales/requests/{request_code}/ai-duplicates/{candidate_id}/decision` trong `src/web/sales_requests_intake.py` (depends on T011)
- [X] T013 [US2] Bổ sung 3 nút quyết định (**Xác nhận trùng**, **Liên kết bổ sung**, **Không trùng**) vào thẻ `SRI-02` trong `src/templates/sales/requests/detail.html` (depends on T009, T012)
- [X] T014 [P] [US2] Viết integration test SSR cho luồng check trùng → ra quyết định → đồng bộ feedback trong `tests/integration/test_sri02_workflow.py`

---

## Phase 5: User Story 3 - Kill Switch, Fallback & Theo dõi tỷ lệ cảnh báo bị bỏ qua (Priority: P2)

**Goal**: Hỗ trợ `SRI02_ENABLED` kill switch, fallback sạch, và API `GET /api/v1/ai/sri-02/metrics` cho `MGR`/`ADM` theo dõi tỷ lệ cảnh báo bị bỏ qua.

- [X] T015 [US3] Implement `SRI02DuplicateService.get_metrics` và endpoint `GET /api/v1/ai/sri-02/metrics` (chỉ `MGR`/`ADM`) trong `src/services/sri02_duplicate_service.py` và `src/api/v1/ai_sri02.py` (depends on T005, T007)
- [X] T016 [P] [US3] Viết contract & RBAC test cho toàn bộ `/api/v1/ai/sri-02/*` (bao gồm kiểm tra `SRI02_ENABLED=false` và `metrics` bị bỏ qua) trong `tests/contract/test_ai_sri02_api.py`

---

## Phase 6: Polish & Verification

- [X] T017 Chạy toàn bộ test suite `SRI-01` + `SRI-02` (`tests/unit/test_sri02_duplicate.py`, `tests/contract/test_ai_sri02_api.py`, `tests/integration/test_sri02_workflow.py`, và `tests/integration/test_sri01_workflow.py`)
- [X] T018 Cập nhật đồ thị tri thức bằng `graphify update .`
