---

description: "Danh sách tác vụ triển khai cho OKA-04 Trợ Lý Theo Ngữ Cảnh Hồ Sơ"
---

# Tasks: OKA-04 Trợ Lý Theo Ngữ Cảnh Hồ Sơ

**Input**: Design documents from `specs/050-oka04-context-assistant/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/oka04_api.md`, `quickstart.md`

**Organization**: Các tác vụ được nhóm theo từng User Story (`US1`, `US2`, `US3`) để triển khai và kiểm thử độc lập.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc lẫn nhau)
- **[Story]**: Gắn với User Story (`US1`, `US2`, `US3`)

---

## Phase 1: Setup (Cấu hình cờ tính năng)

- [X] T001 Bổ sung cờ `OKA04_ENABLED: bool` (mặc định `true`) trong `src/core/config.py`, `.env.example`, và hỗ trợ kiểm tra cờ `OKA-04` trong `src/services/ai_gateway.py`

---

## Phase 2: Foundational (Schemas hợp đồng dữ liệu)

- [X] T002 Tạo Pydantic v2 schemas (`ContextNextStepRequest`, `ChecklistStepItem`, `ContextNextStepResponse`) trong `src/schemas/ai_oka04.py`

---

## Phase 3: User Story 1 & 2 - Trạng thái thực tế, Rule cứng SRS vs SOP & Checklist theo quyền (Priority: P1) 🎯 MVP

- [X] T003 [US1] [US2] Implement `OKA04ContextService.get_next_steps` (đọc trạng thái thực tế của `ORDER`, `TRIP`, `WAREHOUSE_LOT`, `RECEIVABLE`; kết hợp tài liệu `ACTIVE`; tách rõ `hard_rules` và `operational_guidance`; lọc `action_url` theo `user_role`; không thay đổi dữ liệu gốc; ghi `AIInteractionLog` `use_case_code="OKA-04"`) trong `src/services/oka04_context_service.py` (depends on T001, T002)
- [X] T004 [US1] Implement endpoint `POST /api/v1/ai/oka-04/next-step` trong `src/api/v1/ai_oka04.py` và đăng ký router vào `src/api/v1/api_router.py` (depends on T003)
- [X] T005 [US1] Bổ sung SSR `GET /knowledge/context` và `POST /knowledge/context` trong `src/web/knowledge.py`, tạo giao diện `src/templates/knowledge/context.html` và gắn link từ `src/templates/knowledge/index.html` (depends on T003)

---

## Phase 4: User Story 3 - Phát hiện ngữ cảnh cũ (Stale Context) & Kiểm thử toàn diện (Priority: P2)

- [X] T006 [US3] Hoàn thiện kiểm tra `expected_status` / `expected_version` trả về `stale_context=True` + `reload_message` trong `src/services/oka04_context_service.py` (depends on T003)
- [X] T007 [P] [US1] [US2] [US3] Viết unit test bao phủ trạng thái chính & ngoại lệ (`ORDER`, `TRIP` thiếu POD, `WAREHOUSE_LOT`, `RECEIVABLE`), `stale_context`, lọc quyền `action_url`, và kill switch trong `tests/unit/test_oka04_context.py`
- [X] T008 [P] [US1] [US2] [US3] Viết contract & RBAC test cho `POST /api/v1/ai/oka-04/next-step` trong `tests/contract/test_ai_oka04_api.py`
- [X] T009 [P] [US1] Viết integration test SSR cho `/knowledge/context` trong `tests/integration/test_oka04_workflow.py`

---

## Phase 5: Polish & Verification

- [X] T010 Chạy toàn bộ test suite `OKA-01`, `OKA-02`, `OKA-04` xác nhận 100% pass
- [X] T011 Cập nhật đồ thị tri thức bằng `graphify update .`
