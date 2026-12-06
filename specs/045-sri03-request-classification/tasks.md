---

description: "Danh sách tác vụ triển khai cho SRI-03 Phân Loại Dịch Vụ, Ý Định Và Mức Ưu Tiên"
---

# Tasks: SRI-03 Phân Loại Dịch Vụ, Ý Định Và Mức Ưu Tiên

**Input**: Design documents from `specs/045-sri03-request-classification/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/sri03_api.md`, `quickstart.md`

**Organization**: Các tác vụ được nhóm theo từng User Story (`US1`, `US2`, `US3`) để triển khai và kiểm thử độc lập.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc lẫn nhau)
- **[Story]**: Gắn với User Story (`US1`, `US2`, `US3`)

---

## Phase 1: Setup (Cấu hình cờ tính năng)

- [X] T001 Bổ sung cờ `SRI03_ENABLED: bool` (mặc định `true`) trong `src/core/config.py`, `.env.example`, và hỗ trợ kiểm tra cờ `SRI-03` trong `src/services/ai_gateway.py`

---

## Phase 2: Foundational (Mô hình dữ liệu & Repository mở rộng)

**⚠️ CRITICAL**: Phải hoàn thành Phase 2 trước khi bắt đầu US1, US2, US3.

- [X] T002 [P] Tạo SQLAlchemy model `RequestClassificationResult` (`request_classification_results` — tham chiếu `data-model.md` §1: `predicted_service_type`, `predicted_intent`, `predicted_priority`, `confidence_score`, `signals_json`, `review_status`, `final_*`, `version`) trong `src/models/request_classification.py`
- [X] T003 Export `RequestClassificationResult` trong `src/models/__init__.py`
- [X] T004 [P] Tạo Pydantic v2 schemas (`ClassifyRequestInput`, `ClassificationResultItem`, `ClassificationReviewInput`, `ClassificationMetricsResponse`) trong `src/schemas/ai_sri03.py`
- [X] T005 Mở rộng `AIRepository` với `create_classification_result`, `get_classification_by_id`, `get_latest_classification_for_request`, `update_classification_review_with_lock`, và `get_sri03_metrics` trong `src/repositories/ai_repo.py` (depends on T002, T003)

**Checkpoint**: Nền tảng dữ liệu `SRI-03` sẵn sàng.

---

## Phase 3: User Story 1 - Đề xuất phân loại dịch vụ, ý định và mức ưu tiên minh bạch (Priority: P1) 🎯 MVP

**Goal**: Phân loại `predicted_service_type` (`FREIGHT`/`RENTAL`/`WAREHOUSE`/`INSUFFICIENT_INFO`), `predicted_intent`, `predicted_priority` theo rule minh bạch + optional Gemini qua `AIGateway`, trả về điểm tin cậy và dấu hiệu giải thích.

- [X] T006 [US1] Implement `SRI03ClassificationService.classify_request` (ưu tiên text đã duyệt `SRI-01`, deterministic service & intent scoring, bộ rule ưu tiên minh bạch không thiên lệch, optional Gemini + hậu kiểm enum qua `AIGateway`, ghi `AIInteractionLog` `use_case_code="SRI-03"` + `RequestClassificationResult`) trong `src/services/sri03_classification_service.py` (depends on T001, T004, T005)
- [X] T007 [US1] Implement endpoint `POST /api/v1/ai/sri-03/requests/{request_code}/classify` (chỉ `SAL`) trong `src/api/v1/ai_sri03.py` và đăng ký router vào `src/api/v1/api_router.py` (depends on T006)
- [X] T008 [US1] Tích hợp SSR `latest_classification` và route `POST /sales/requests/{request_code}/ai-classify` trong `src/web/sales_requests_intake.py` (depends on T006)
- [X] T009 [US1] Bổ sung thẻ **Phân Loại Dịch Vụ, Ý Định & Ưu Tiên (AI SRI-03)** hiển thị badge nhãn, độ tin cậy, và dấu hiệu giải thích trong `src/templates/sales/requests/detail.html` (depends on T008)
- [X] T010 [P] [US1] Viết unit test kiểm tra bộ rule ưu tiên, `INSUFFICIENT_INFO`, hậu kiểm enum, và tập đánh giá `Macro F1 >= 0.85` kèm confusion matrix trong `tests/unit/test_sri03_classification.py`

---

## Phase 4: User Story 2 - SAL xác nhận A1 trước khi áp dụng & Lưu Feedback (Priority: P1)

**Goal**: Cho phép `SAL` chọn `ACCEPTED`, `EDITED` (sửa nhãn) hoặc `REJECTED`, kiểm tra optimistic lock `version`, và đồng bộ feedback về `AIInteractionLog`.

- [X] T011 [US2] Implement `SRI03ClassificationService.review_classification` (chuyển `PENDING_REVIEW` → `ACCEPTED` / `EDITED` / `REJECTED` với lock `version`, đồng bộ `feedback_status` về `AIInteractionLog`) trong `src/services/sri03_classification_service.py` (depends on T006)
- [X] T012 [US2] Implement endpoint `POST /api/v1/ai/sri-03/classifications/{classification_id}/review` (chỉ `SAL`) trong `src/api/v1/ai_sri03.py` và handler SSR `POST /sales/requests/{request_code}/ai-classify/{classification_id}/review` trong `src/web/sales_requests_intake.py` (depends on T011)
- [X] T013 [US2] Bổ sung form chỉnh nhãn và 3 nút **Chấp nhận**, **Sửa nhãn & Lưu**, **Từ chối** vào thẻ `SRI-03` trong `src/templates/sales/requests/detail.html` (depends on T009, T012)
- [X] T014 [P] [US2] Viết integration test SSR cho luồng phân loại → xác nhận/sửa nhãn → đồng bộ feedback trong `tests/integration/test_sri03_workflow.py`

---

## Phase 5: User Story 3 - Kill Switch, Fallback & Báo cáo đánh giá (Priority: P2)

**Goal**: Hỗ trợ `SRI03_ENABLED` kill switch, fallback sạch, và API `GET /api/v1/ai/sri-03/metrics` cho `MGR`/`ADM` xem phân bố nhãn & tỷ lệ false alarm khẩn cấp.

- [X] T015 [US3] Implement `SRI03ClassificationService.get_metrics` và endpoint `GET /api/v1/ai/sri-03/metrics` (chỉ `MGR`/`ADM`) trong `src/services/sri03_classification_service.py` và `src/api/v1/ai_sri03.py` (depends on T005, T007)
- [X] T016 [P] [US3] Viết contract & RBAC test cho toàn bộ `/api/v1/ai/sri-03/*` (bao gồm `SRI03_ENABLED=false` và `metrics` false alarm) trong `tests/contract/test_ai_sri03_api.py`

---

## Phase 6: Polish & Verification

- [X] T017 Chạy toàn bộ test suite `SRI-01`, `SRI-02`, `SRI-03` và `sales_intake`
- [X] T018 Cập nhật đồ thị tri thức bằng `graphify update .`
