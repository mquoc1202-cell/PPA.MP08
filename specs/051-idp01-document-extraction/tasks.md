---

description: "Danh sách tác vụ triển khai cho IDP-01 Phân Loại Và Trích Xuất Chứng Từ Thông Minh"
---

# Tasks: IDP-01 Phân Loại Và Trích Xuất Chứng Từ Thông Minh

**Input**: Design documents from `specs/051-idp01-document-extraction/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/idp01_api.md`, `quickstart.md`

**Organization**: Các tác vụ được nhóm theo từng User Story (`US1`, `US2`, `US3`) để triển khai và kiểm thử độc lập.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc lẫn nhau)
- **[Story]**: Gắn với User Story (`US1`, `US2`, `US3`)

---

## Phase 1: Setup (Cấu hình cờ tính năng & Multimodal Gateway)

- [X] T001 Bổ sung cờ `IDP01_ENABLED: bool`, `IDP_UPLOAD_DIR` trong `src/core/config.py`, `.env.example`, và hỗ trợ `IDP-01` + `run_multimodal_json` trong `src/services/ai_gateway.py`

---

## Phase 2: Foundational (Mô hình dữ liệu & Repository mở rộng)

- [X] T002 [P] Tạo SQLAlchemy models `IdpDocumentJob` (`idp_document_jobs` — tham chiếu `data-model.md` §1: `IdpDocumentJob.file_size_bytes`, `IdpDocumentJob.status`, `IdpDocumentJob.retry_count`, `IdpDocumentJob.doc_type`, `IdpDocumentJob.version`) và `IdpFieldEditHistory` (`idp_field_edit_histories` — `data-model.md` §2) trong `src/models/idp_document.py`
- [X] T003 Export `IdpDocumentJob`, `IdpFieldEditHistory` trong `src/models/__init__.py`
- [X] T004 [P] Tạo Pydantic v2 schemas (`IdpExtractedFieldItem`, `IdpFieldEditHistoryItem`, `IdpJobResponse`, `IdpFieldReviewUpdate`, `IdpReviewInput`, `IdpMetricsResponse`) trong `src/schemas/ai_idp01.py`
- [X] T005 Mở rộng `AIRepository` với `create_idp_job`, `get_idp_job_by_id`, `list_recent_idp_jobs`, `update_idp_job_extraction`, `update_idp_review_with_lock`, `create_idp_edit_histories`, `list_idp_edit_histories`, và `get_idp01_metrics` trong `src/repositories/ai_repo.py` (depends on T002, T003)

---

## Phase 3: User Story 1 - Upload an toàn, phân loại 6 nhóm & trích xuất kèm nguồn (Priority: P1) 🎯 MVP

- [X] T006 [US1] Implement kiểm tra an toàn file (`PDF/JPG/PNG`, `<= 5 MB`, magic bytes, SHA-256, lưu nguyên tệp gốc), bộ phân loại 6 nhóm chứng từ, và trích xuất trường kèm `confidence` (`< 0.70` giữ `None` + `needs_manual_review=True`) trong `src/services/idp01_service.py` (depends on T001, T004, T005)
- [X] T007 [US1] Implement endpoints `POST /api/v1/ai/idp-01/extract` và `GET /api/v1/ai/idp-01/jobs/{job_id}/file` trong `src/api/v1/ai_idp01.py` và đăng ký vào `src/api/v1/api_router.py` (depends on T006)
- [X] T008 [US1] Tạo SSR router `GET /idp`, `POST /idp/upload` trong `src/web/idp.py`, đăng ký vào `src/main.py`, tạo giao diện xem file gốc song song trường trích xuất tại `src/templates/idp/index.html`, và gắn link trên `src/templates/base.html` (depends on T006)
- [X] T009 [P] [US1] Viết unit test kiểm tra phân loại 6 nhóm chứng từ (`F1 >= 0.95`, 30+ mẫu mỗi loại / 180+ mẫu), exact/normalized match `>= 0.95`, từ chối file giả mạo magic bytes, và không điền đoán ô `< 0.70` trong `tests/unit/test_idp01_extraction.py`

---

## Phase 4: User Story 2 - Rà soát, chỉnh sửa, lưu lịch sử riêng & không tạo POSTED (Priority: P1)

- [X] T010 [US2] Implement `IDP01Service.review_job` (giữ nguyên `extracted_fields_json`, lưu `reviewed_fields_json`, ghi `IdpFieldEditHistory`, optimistic lock `version`, đồng bộ `AIInteractionLog`, không tạo chứng từ `POSTED`) trong `src/services/idp01_service.py` (depends on T006)
- [X] T011 [US2] Implement `POST /api/v1/ai/idp-01/jobs/{job_id}/review` trong `src/api/v1/ai_idp01.py` và `POST /idp/jobs/{job_id}/review` trong `src/web/idp.py` + form sửa/xác nhận trên `src/templates/idp/index.html` (depends on T008, T010)

---

## Phase 5: User Story 3 - Bảo toàn file lỗi + Retry giới hạn, Kill Switch & Metrics (Priority: P2)

- [X] T012 [US3] Implement `IDP01Service.retry_job` (tối đa `MAX_RETRIES = 3`, bảo toàn tệp gốc khi lỗi) và `IDP01Service.get_metrics` trong `src/services/idp01_service.py` (depends on T006)
- [X] T013 [US3] Implement `POST /api/v1/ai/idp-01/jobs/{job_id}/retry`, `GET /api/v1/ai/idp-01/metrics` (`MGR`/`ADM`) trong `src/api/v1/ai_idp01.py`, và `POST /idp/jobs/{job_id}/retry` trong `src/web/idp.py` (depends on T012)
- [X] T014 [P] [US2] [US3] Viết contract & RBAC test cho `/api/v1/ai/idp-01/*` (upload, file preview, review + `409`, retry limit, `403` metrics, `IDP01_ENABLED=false`) trong `tests/contract/test_ai_idp01_api.py`
- [X] T015 [P] [US1] [US2] Viết integration test SSR cho `/idp` (upload → xem song song → sửa/xác nhận → lịch sử sửa) trong `tests/integration/test_idp01_workflow.py`

---

## Phase 6: Polish & Verification

- [X] T016 Chạy toàn bộ test suite `IDP-01` (và `OKA-01..04`) xác nhận 100% pass, sau đó chạy `graphify update .`
