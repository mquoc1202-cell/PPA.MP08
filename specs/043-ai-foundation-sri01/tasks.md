---

description: "Danh sách tác vụ triển khai cho AI Foundation & SRI-01"
---

# Tasks: AI Foundation & SRI-01 Chuẩn Hóa Yêu Cầu Tiếng Việt

**Input**: Design documents from `specs/043-ai-foundation-sri01/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/ai_sri01_api.md`, `quickstart.md`

**Organization**: Các tác vụ được nhóm theo từng User Story (`US1`, `US2`, `US3`) để có thể triển khai và kiểm thử độc lập từng phần.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc lẫn nhau)
- **[Story]**: Gắn với User Story (`US1`, `US2`, `US3`)

---

## Phase 1: Setup (Cấu hình & Cờ tính năng)

**Purpose**: Hoàn thiện cấu hình môi trường cho AI Foundation & `SRI-01`

- [X] T001 Kiểm tra và bổ sung cờ `SRI01_ENABLED: bool` (mặc định `true`) trong `src/core/config.py` và `.env.example` (giữ nguyên `.env` không chỉnh sửa theo `AGENTS.md`)

---

## Phase 2: Foundational (AI Foundation Core — Chặn các Story)

**Purpose**: Dựng mô hình dữ liệu, schema, repository và cổng `AIGateway` dùng chung cho mọi tính năng AI Stage 2

**⚠️ CRITICAL**: Phải hoàn thành Phase 2 trước khi bắt đầu US1, US2, US3.

- [X] T002 [P] Tạo SQLAlchemy model `AIInteractionLog` (`ai_interaction_logs` — tham chiếu `data-model.md` §1: `interaction_code`, `use_case_code`, `model_name`, `pipeline_version`, `used_fallback`, `status`, `latency_ms`, `feedback_status`) trong `src/models/ai_interaction_log.py`
- [X] T003 [P] Tạo SQLAlchemy model `RequestNormalizationResult` (`request_normalization_results` — tham chiếu `data-model.md` §2: `service_request_id`, `ai_interaction_id`, `original_text`, `normalized_text`, `changes_json`, `warnings_json`, `review_status`, `final_text`, `version`) trong `src/models/request_normalization.py`
- [X] T004 Export `AIInteractionLog` và `RequestNormalizationResult` trong `src/models/__init__.py`
- [X] T005 [P] Tạo Pydantic v2 schemas (`NormalizeRequestInput`, `NormalizationChangeItem`, `NormalizationResultItem`, `NormalizationReviewInput`, `AIInteractionLogItem`, `AIInteractionLogListResponse`) trong `src/schemas/ai_sri01.py`
- [X] T006 Implement `AIRepository` (tạo mã `AI-YYYYMMDD-XXXXXX`, ghi `AIInteractionLog`, lưu/truy vấn `RequestNormalizationResult`, cập nhật review với optimistic lock `version`, tìm kiếm log phân trang) trong `src/repositories/ai_repo.py` (depends on T002, T003, T004)
- [X] T007 Implement `AIGateway` và `GeminiProvider` qua `httpx` (đọc `GEMINI_API_KEY`, kiểm tra `AI_ENABLED`, timeout `AI_TIMEOUT_SECONDS`, retry 1 lần, giảm thiểu PII, chống prompt injection bằng system/data separation, fallback an toàn khi lỗi/thiếu key) trong `src/services/ai_gateway.py` (depends on T001, T005)

**Checkpoint**: Lớp nền AI Foundation sẵn sàng — có thể bắt đầu triển khai US1, US2, US3.

---

## Phase 3: User Story 1 - Chuẩn hóa nội dung yêu cầu tiếng Việt song song trước/sau (Priority: P1) 🎯 MVP

**Goal**: Cho phép `SAL` chạy chuẩn hóa `SRI-01` trên yêu cầu dịch vụ, xem song song bản gốc & bản chuẩn hóa kèm đánh dấu thay đổi và cảnh báo mơ hồ, không ghi đè bản gốc.

**Independent Test**: Gửi nội dung tiếng Việt thô trên một `ServiceRequest`, gọi `POST /api/v1/ai/sri-01/requests/{request_code}/normalize` bằng `SAL`, xác minh `original_text` giữ nguyên, `normalized_text` chuẩn hóa đúng đơn vị/SĐT/ngày giờ, `changes` & `warnings` đầy đủ.

### Implementation for User Story 1

- [X] T008 [US1] Implement `SRI01NormalizationService.normalize_request` gồm 4 bước (Sanitize/length guard → Deterministic Vietnamese Rule Engine chuẩn hóa khoảng trắng, SĐT, `kg`/`tấn`, ngày/giờ + phát hiện mơ hồ → Optional Gemini qua `AIGateway` → Post-Normalization Integrity Validator kiểm tra mã/SĐT/số tiền/biển số + `difflib` changes) trong `src/services/sri01_normalization_service.py` (depends on T006, T007)
- [X] T009 [US1] Implement endpoint `POST /api/v1/ai/sri-01/requests/{request_code}/normalize` với kiểm tra RBAC chỉ `SAL` trong `src/api/v1/ai_sri01.py` và đăng ký router vào `src/api/v1/api_router.py` (depends on T008)
- [X] T010 [US1] Tích hợp action SSR kích hoạt chuẩn hóa và nạp `latest_normalization` vào context trang chi tiết yêu cầu `SAL` trong `src/web/sales_requests_intake.py` (depends on T008)
- [X] T011 [US1] Bổ sung khối UI **Chuẩn hóa nội dung tiếng Việt (AI SRI-01)** hiển thị 2 cột song song (`Nội dung gốc` vs `Bản chuẩn hóa đề xuất`), badge `Rule Fallback` / `Gemini`, danh sách thay đổi & cảnh báo mơ hồ (tuân thủ `0px` border-radius, Bootstrap Icons) trong `src/templates/sales/request_detail.html` (depends on T010)
- [X] T012 [P] [US1] Viết unit tests cho bộ rule tiếng Việt, giữ nguyên định danh quan trọng, phát hiện mơ hồ, hậu kiểm integrity và diff highlights trong `tests/unit/test_sri01_normalization.py`

**Checkpoint**: US1 chạy độc lập hoàn chỉnh — `SAL` xem được bản chuẩn hóa song song mà không làm thay đổi dữ liệu gốc.

---

## Phase 4: User Story 2 - Rà soát `A1` (`ACCEPTED` / `EDITED` / `REJECTED`) & Lưu Feedback (Priority: P1)

**Goal**: Cho phép `SAL` xác nhận Chấp nhận, Sửa & Lưu, hoặc Từ chối bản chuẩn hóa; khóa chuyển trạng thái hợp lệ và lưu feedback gắn với `AIInteractionLog`.

**Independent Test**: Tạo bản chuẩn hóa `PENDING_REVIEW`, thực hiện cả 3 nhánh `ACCEPTED`, `EDITED`, `REJECTED` (và kiểm tra `409 Conflict` khi sai `version` hoặc review lại lần 2).

### Implementation for User Story 2

- [X] T013 [US2] Implement `SRI01NormalizationService.review_normalization` (chuyển `PENDING_REVIEW` → `ACCEPTED` / `EDITED` / `REJECTED` với optimistic lock `version`, bắt buộc `final_text` khi `EDITED`, đồng bộ `feedback_status` & `reviewed_at` sang `AIInteractionLog`) trong `src/services/sri01_normalization_service.py` (depends on T008)
- [X] T014 [US2] Implement endpoint `POST /api/v1/ai/sri-01/normalizations/{normalization_id}/review` (chỉ `SAL`) trong `src/api/v1/ai_sri01.py` và handler SSR tương ứng trong `src/web/sales_requests_intake.py` (depends on T013)
- [X] T015 [US2] Bổ sung form/nút **Chấp nhận**, **Sửa & Lưu**, **Từ chối** và hiển thị trạng thái đã rà soát trên khối `SRI-01` trong `src/templates/sales/request_detail.html` (depends on T011, T014)
- [X] T016 [P] [US2] Viết integration & contract tests cho luồng `normalize -> ACCEPTED/EDITED/REJECTED`, kiểm tra RBAC và xung đột `version` trong `tests/integration/test_sri01_workflow.py`

**Checkpoint**: US1 + US2 hoàn chỉnh quy trình `A1` từ gợi ý tới xác nhận & lưu feedback.

---

## Phase 5: User Story 3 - Khả năng chịu lỗi, Nhật ký kiểm toán AI & Kill Switch (Priority: P2)

**Goal**: Bảo đảm tắt cờ (`AI_ENABLED=false` / `SRI01_ENABLED=false`), timeout/lỗi Gemini fallback sạch không 500, và cho phép `MGR`/`ADM` tra cứu `AIInteractionLog` an toàn không lộ secret.

**Independent Test**: Giả lập timeout/lỗi Gemini hoặc tắt kill switch, xác minh hệ thống fallback không lỗi 500; gọi `GET /api/v1/ai/logs` bằng `MGR`/`ADM` thành công và bị chặn `403` với vai trò khác.

### Implementation for User Story 3

- [X] T017 [US3] Implement `SRI01NormalizationService.list_ai_logs` (chỉ `MGR`/`ADM`, lọc theo `use_case_code`, `status`, `entity_code`, phân trang) trong `src/services/sri01_normalization_service.py` và endpoint `GET /api/v1/ai/logs` trong `src/api/v1/ai_sri01.py` (depends on T006, T009)
- [X] T018 [P] [US3] Viết unit tests cho `AIGateway` (timeout, retry, fallback, kill switch, không lộ `GEMINI_API_KEY` trong log/response, prompt injection guard) trong `tests/unit/test_ai_gateway.py`
- [X] T019 [P] [US3] Viết contract tests cho `/api/v1/ai/sri-01/*` và `/api/v1/ai/logs` (bao gồm kiểm tra RBAC chéo vai trò `SAL`/`DSP`/`WHS`/`FIN`/`MGR`/`ADM`) trong `tests/contract/test_ai_sri01_api.py`

**Checkpoint**: Toàn bộ 3 User Stories hoạt động độc lập, chịu lỗi tốt và có audit log đầy đủ.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Kiểm chứng toàn bộ bộ test, chạy kịch bản `quickstart.md` và cập nhật `graphify`

- [X] T020 Chạy toàn bộ test suite mới (`tests/unit/test_ai_gateway.py`, `tests/unit/test_sri01_normalization.py`, `tests/contract/test_ai_sri01_api.py`, `tests/integration/test_sri01_workflow.py`) và các test liên quan (`tests/integration/test_sales_intake_workflow.py`)
- [X] T021 Kiểm tra tuân thủ `AGENTS.md` (không có `print()`, không hardcode secret, `0px` border-radius UI) và chạy `graphify update .`

---

## Dependencies & Execution Order

- **Phase 1 (T001)** ➔ **Phase 2 (T002–T007)**: Chặn toàn bộ các story.
- **Phase 3 (US1: T008–T012)**: Bắt đầu ngay sau Phase 2 (đây là **MVP** tối thiểu có thể demo ngay).
- **Phase 4 (US2: T013–T016)**: Phụ thuộc `T008` của US1.
- **Phase 5 (US3: T017–T019)**: Có thể chạy song song với US2 sau khi xong Phase 2 và `T009`.
- **Phase 6 (T020–T021)**: Chạy sau khi hoàn tất tất cả các phase trên.

### Parallel Opportunities

- Trong Phase 2: `T002`, `T003`, `T005` có thể làm song song.
- Sau Phase 2: Các file test `T012`, `T016`, `T018`, `T019` có thể viết song song theo từng story.
