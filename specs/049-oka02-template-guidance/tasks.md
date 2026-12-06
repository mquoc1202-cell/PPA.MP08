---

description: "Danh sách tác vụ triển khai cho OKA-02 Tìm Biểu Mẫu Và Hướng Dẫn Theo Tình Huống"
---

# Tasks: OKA-02 Tìm Biểu Mẫu Và Hướng Dẫn Theo Tình Huống

**Input**: Design documents from `specs/049-oka02-template-guidance/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/oka02_api.md`, `quickstart.md`

**Organization**: Các tác vụ được nhóm theo từng User Story (`US1`, `US2`, `US3`) để triển khai và kiểm thử độc lập.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc lẫn nhau)
- **[Story]**: Gắn với User Story (`US1`, `US2`, `US3`)

---

## Phase 1: Setup (Cấu hình cờ tính năng)

- [X] T001 Bổ sung cờ `OKA02_ENABLED: bool` (mặc định `true`) trong `src/core/config.py`, `.env.example`, và hỗ trợ kiểm tra cờ `OKA-02` trong `src/services/ai_gateway.py`

---

## Phase 2: Foundational (Mô hình dữ liệu & Repository mở rộng)

- [X] T002 [P] Tạo SQLAlchemy model `TemplateGuidanceProfile` (`template_guidance_profiles` — tham chiếu `data-model.md` §1: `TemplateGuidanceProfile.document_id`, `TemplateGuidanceProfile.template_code`, `TemplateGuidanceProfile.fields_json`) trong `src/models/template_guidance.py`
- [X] T003 Export `TemplateGuidanceProfile` trong `src/models/__init__.py`
- [X] T004 [P] Tạo Pydantic v2 schemas (`TemplateFieldItem`, `TemplateRecommendInput`, `TemplateRecommendationItem`, `TemplateRecommendResponse`, `TemplateDetailResponse`) trong `src/schemas/ai_oka02.py`
- [X] T005 Mở rộng `AIRepository` với `count_template_profiles`, `create_template_profile`, `list_active_template_profiles_for_role`, `get_template_profile_by_document_id`, và `find_active_replacement_document` trong `src/repositories/ai_repo.py` (depends on T002, T003)

---

## Phase 3: User Story 1 & 2 - Đề xuất Top-3 ACTIVE & Phân loại 3 nhóm trường không điền giả (Priority: P1) 🎯 MVP

- [X] T006 [US1] [US2] Implement `OKA02TemplateService.ensure_default_templates_seeded` và `recommend_templates` (lọc quyền đọc & `ACTIVE`, trả top-3, phân nhóm `SYSTEM` / `USER_INPUT` / `APPROVAL_REQUIRED`, không điền giả dữ liệu, ghi `AIInteractionLog` `use_case_code="OKA-02"`) trong `src/services/oka02_template_service.py` (depends on T001, T004, T005)
- [X] T007 [US1] Implement `POST /api/v1/ai/oka-02/recommend` trong `src/api/v1/ai_oka02.py` và đăng ký router vào `src/api/v1/api_router.py` (depends on T006)
- [X] T008 [US1] Bổ sung SSR `GET /knowledge/templates` và `POST /knowledge/templates` trong `src/web/knowledge.py`, tạo giao diện `src/templates/knowledge/templates.html` và gắn link từ `src/templates/knowledge/index.html` (depends on T006)
- [X] T009 [P] [US1] [US2] Viết unit test kiểm tra >= 20 tình huống chuẩn đạt `>= 95%` top-3, phân tách 3 nhóm trường (`SYSTEM`, `USER_INPUT`, `APPROVAL_REQUIRED`) và không điền giả dữ liệu trong `tests/unit/test_oka02_template.py`

---

## Phase 4: User Story 3 - Liên kết ACTIVE & cảnh báo khi mở tài liệu SUPERSEDED (Priority: P2)

- [X] T010 [US3] Implement `OKA02TemplateService.get_template_detail` (kiểm tra quyền đọc, trả cảnh báo `superseded_warning` + liên kết `active_replacement` khi `status == 'SUPERSEDED'`) trong `src/services/oka02_template_service.py` (depends on T006)
- [X] T011 [US3] Implement `GET /api/v1/ai/oka-02/templates/{doc_id}` trong `src/api/v1/ai_oka02.py` và SSR `GET /knowledge/templates/{doc_id}` trong `src/web/knowledge.py` + banner cảnh báo trên `src/templates/knowledge/templates.html` (depends on T008, T010)
- [X] T012 [P] [US3] Viết contract & RBAC test cho `/api/v1/ai/oka-02/*` (bao gồm `403` tài liệu trái quyền, không trả bản `SUPERSEDED` trong recommend, cảnh báo khi mở `SUPERSEDED`) trong `tests/contract/test_ai_oka02_api.py`
- [X] T013 [P] [US3] Viết integration test SSR cho luồng `/knowledge/templates` → tìm kiếm → mở chi tiết `ACTIVE` & `SUPERSEDED` trong `tests/integration/test_oka02_workflow.py`

---

## Phase 5: Polish & Verification

- [X] T014 Chạy toàn bộ test suite `OKA-01` và `OKA-02` xác nhận 100% pass
- [X] T015 Cập nhật đồ thị tri thức bằng `graphify update .`
