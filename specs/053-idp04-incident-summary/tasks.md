---

description: "Danh sách tác vụ triển khai cho IDP-04 Tóm Tắt Chứng Từ Và Sự Cố"
---

# Tasks: IDP-04 Tóm Tắt Chứng Từ Và Sự Cố

**Input**: Design documents from `specs/053-idp04-incident-summary/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/idp04_api.md`, `quickstart.md`

**Organization**: Các tác vụ được nhóm theo từng User Story (`US1`, `US2`, `US3`) để triển khai và kiểm thử độc lập.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc lẫn nhau)
- **[Story]**: Gắn với User Story (`US1`, `US2`, `US3`)

---

## Phase 1: Setup (Cấu hình cờ tính năng)

- [X] T001 Bổ sung cờ `IDP04_ENABLED: bool` (mặc định `true`) trong `src/core/config.py`, `.env.example`, và hỗ trợ kiểm tra cờ `IDP-04` trong `src/services/ai_gateway.py`

---

## Phase 2: Foundational (Mô hình dữ liệu & Repository mở rộng)

- [X] T002 [P] Tạo SQLAlchemy model `IdpIncidentSummary` (`idp_incident_summaries` — tham chiếu `data-model.md` §1: `IdpIncidentSummary.status`, `IdpIncidentSummary.version`) trong `src/models/idp_document.py` và export trong `src/models/__init__.py`
- [X] T003 [P] Tạo Pydantic v2 schemas (`IdpSummarizeInput`, `IdpSummaryMetricItem`, `IdpSummaryResponse`, `IdpSaveNoteInput`, `Idp04MetricsResponse`) trong `src/schemas/ai_idp04.py`
- [X] T004 Mở rộng `AIRepository` với `create_idp_summary`, `get_idp_summary_by_id`, `get_latest_idp_summary_for_job`, `save_idp_summary_note_with_lock`, và `get_idp04_metrics` trong `src/repositories/ai_repo.py` (depends on T002)

---

## Phase 3: User Story 1, 2 & 3 - Tóm tắt 5 phần neo nguồn, Guardrail pháp lý & Lưu ghi chú nội bộ (Priority: P1) 🎯 MVP

- [X] T005 [US1] [US2] [US3] Implement `IDP04SummaryService` (`summarize`, `save_internal_note`, `get_metrics`: tổng hợp 5 phần từ `IdpDocumentJob`/`IdpValidationResult`/`TripIssue`, neo số liệu về `source_span`, chặn 100% suy luận trách nhiệm pháp lý/bồi thường/phê duyệt phụ phí, optimistic lock `version`, ghi `AIInteractionLog` `use_case_code="IDP-04"`) trong `src/services/idp04_summary_service.py` (depends on T001, T003, T004)
- [X] T006 [US1] [US3] Implement `POST /api/v1/ai/idp-04/summarize`, `POST /api/v1/ai/idp-04/summaries/{summary_id}/save-note`, và `GET /api/v1/ai/idp-04/metrics` (`MGR`/`ADM`) trong `src/api/v1/ai_idp04.py` và đăng ký router vào `src/api/v1/api_router.py` (depends on T005)
- [X] T007 [US3] Tích hợp `latest_summary`, `POST /idp/jobs/{job_id}/summarize`, và `POST /idp/summaries/{summary_id}/save-note` trong `src/web/idp.py` và thẻ `IDP-04` trên `src/templates/idp/index.html` (depends on T005)
- [X] T008 [P] [US1] [US2] Viết unit test kiểm tra >= 50 tình huống tóm tắt (`>= 90%` không bỏ sót dữ kiện, `100%` số liệu khớp nguồn, `0%` kết luận trách nhiệm/bồi thường/duyệt phụ phí, optimistic lock `version`, kill switch) trong `tests/unit/test_idp04_summary.py`

---

## Phase 4: Verification & Polish

- [X] T009 [P] [US3] Viết contract & RBAC test cho `/api/v1/ai/idp-04/*` trong `tests/contract/test_ai_idp04_api.py`
- [X] T010 [P] [US3] Viết integration test SSR cho luồng `/idp` → tóm tắt `IDP-04` → sửa và lưu ghi chú nội bộ trong `tests/integration/test_idp04_workflow.py`
- [X] T011 Chạy toàn bộ test suite `IDP-01`, `IDP-02`, `IDP-04` (và `OKA-01..04`) xác nhận 100% pass
- [X] T012 Cập nhật đồ thị tri thức bằng `graphify update .`
