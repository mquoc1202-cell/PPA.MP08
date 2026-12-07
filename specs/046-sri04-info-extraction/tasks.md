---

description: "Danh sách tác vụ triển khai cho SRI-04 Trích Xuất Thông Tin Nghiệp Vụ"
---

# Tasks: SRI-04 Trích Xuất Thông Tin Nghiệp Vụ

**Input**: Design documents from `specs/046-sri04-info-extraction/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/sri04_api.md`, `quickstart.md`

**Organization**: Các tác vụ được nhóm theo từng User Story (`US1`, `US2`, `US3`) để triển khai và kiểm thử độc lập.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc lẫn nhau)
- **[Story]**: Gắn với User Story (`US1`, `US2`, `US3`)

---

## Phase 1: Setup (Cấu hình cờ tính năng)

- [X] T001 Bổ sung cờ `SRI04_ENABLED: bool` (mặc định `true`) trong `src/core/config.py`, `.env.example`, và hỗ trợ kiểm tra cờ `SRI-04` trong `src/services/ai_gateway.py`

---

## Phase 2: Foundational (Mô hình dữ liệu & Repository mở rộng)

**⚠️ CRITICAL**: Phải hoàn thành Phase 2 trước khi bắt đầu US1, US2, US3.

- [X] T002 [P] Tạo SQLAlchemy model `RequestExtractionResult` (`request_extraction_results` — tham chiếu `data-model.md` §1: `service_type`, `fields_json`, `warnings_json`, `review_status`, `version`) trong `src/models/request_extraction.py`
- [X] T003 Export `RequestExtractionResult` trong `src/models/__init__.py`
- [X] T004 [P] Tạo Pydantic v2 schemas (`ExtractRequestInput`, `ExtractedFieldItem`, `ExtractionResultItem`, `FieldReviewUpdate`, `ExtractionReviewInput`, `ExtractionMetricsResponse`) trong `src/schemas/ai_sri04.py`
- [X] T005 Mở rộng `AIRepository` với `create_extraction_result`, `get_extraction_by_id`, `get_latest_extraction_for_request`, `update_extraction_review_with_lock`, và `get_sri04_metrics` trong `src/repositories/ai_repo.py` (depends on T002, T003)

**Checkpoint**: Nền tảng dữ liệu `SRI-04` sẵn sàng.

---

## Phase 3: User Story 1 - Trích xuất trường theo 3 dịch vụ kèm span nguồn & kiểm tra Stage 1 (Priority: P1) 🎯 MVP

**Goal**: Trích xuất trường cho `FREIGHT`, `RENTAL`, `WAREHOUSE` kèm `source_span`, `confidence`, `field_status="EXTRACTED"`, kiểm tra bằng rule Stage 1 và gắn cờ `needs_manual_review` khi `confidence < 0.65`.

- [X] T006 [US1] Implement `SRI04ExtractionService.extract_request` (ưu tiên text `SRI-01`, deterministic extractor cho 3 dịch vụ + `source_span`, Stage 1 validator kiểm tra SĐT/số lượng/ngày giờ/lẫn đơn vị, optional Gemini qua `AIGateway`, ghi `AIInteractionLog` `use_case_code="SRI-04"` + `RequestExtractionResult`) trong `src/services/sri04_extraction_service.py` (depends on T001, T004, T005)
- [X] T007 [US1] Implement endpoint `POST /api/v1/ai/sri-04/requests/{request_code}/extract` (chỉ `SAL`) trong `src/api/v1/ai_sri04.py` và đăng ký router vào `src/api/v1/api_router.py` (depends on T006)
- [X] T008 [US1] Tích hợp SSR `latest_extraction` và route `POST /sales/requests/{request_code}/ai-extract` trong `src/web/sales_requests_intake.py` (depends on T006)
- [X] T009 [US1] Bổ sung thẻ **Trích Xuất Thông Tin Nghiệp Vụ (AI SRI-04)** hiển thị bảng trường trích xuất (`source_span`, `confidence`, cảnh báo Stage 1) trong `src/templates/sales/requests/detail.html` (depends on T008)
- [X] T010 [P] [US1] Viết unit test kiểm tra field-level `F1 >= 0.90` (SĐT/ngày giờ/khối lượng) & `>= 0.80` (địa chỉ), cảnh báo xung đột Stage 1, và không tự lưu trường `confidence < 0.65` trong `tests/unit/test_sri04_extraction.py`

---

## Phase 4: User Story 2 - SAL xác nhận / chỉnh sửa từng trường & Lưu Feedback (Priority: P1)

**Goal**: Cho phép `SAL` xác nhận (`CONFIRMED`) hoặc sửa giá trị (`CORRECTED`) cho từng trường (hoặc từ chối `REJECTED`) với optimistic lock `version` và đồng bộ feedback về `AIInteractionLog`.

- [X] T011 [US2] Implement `SRI04ExtractionService.review_extraction` (cập nhật trạng thái từng trường `CONFIRMED`/`CORRECTED`, khóa `version`, đồng bộ `feedback_status` về `AIInteractionLog`) trong `src/services/sri04_extraction_service.py` (depends on T006)
- [X] T012 [US2] Implement endpoint `POST /api/v1/ai/sri-04/extractions/{extraction_id}/review` (chỉ `SAL`) trong `src/api/v1/ai_sri04.py` và handler SSR `POST /sales/requests/{request_code}/ai-extract/{extraction_id}/review` trong `src/web/sales_requests_intake.py` (depends on T011)
- [X] T013 [US2] Bổ sung input chỉnh sửa giá trị từng trường và nút **Lưu xác nhận trường** / **Từ chối** vào thẻ `SRI-04` trong `src/templates/sales/requests/detail.html` (depends on T009, T012)
- [X] T014 [P] [US2] Viết integration test SSR cho luồng trích xuất → sửa/xác nhận trường → đồng bộ feedback trong `tests/integration/test_sri04_workflow.py`

---

## Phase 5: User Story 3 - Kill Switch, Fallback & Thống kê chất lượng trường (Priority: P2)

**Goal**: Hỗ trợ `SRI04_ENABLED` kill switch, fallback sạch, và API `GET /api/v1/ai/sri-04/metrics` cho `MGR`/`ADM` xem tỷ lệ `CONFIRMED` / `CORRECTED`.

- [X] T015 [US3] Implement `SRI04ExtractionService.get_metrics` và endpoint `GET /api/v1/ai/sri-04/metrics` (chỉ `MGR`/`ADM`) trong `src/services/sri04_extraction_service.py` và `src/api/v1/ai_sri04.py` (depends on T005, T007)
- [X] T016 [P] [US3] Viết contract & RBAC test cho toàn bộ `/api/v1/ai/sri-04/*` trong `tests/contract/test_ai_sri04_api.py`

---

## Phase 6: Polish & Verification

- [X] T017 Chạy toàn bộ test suite `SRI-01`, `SRI-02`, `SRI-03`, `SRI-04` và `sales_intake`
- [X] T018 Cập nhật đồ thị tri thức bằng `graphify update .`
