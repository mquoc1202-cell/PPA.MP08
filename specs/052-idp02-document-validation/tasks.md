---

description: "Danh sách tác vụ triển khai cho IDP-02 Kiểm Tra Tính Đầy Đủ Và Nhất Quán Chứng Từ"
---

# Tasks: IDP-02 Kiểm Tra Tính Đầy Đủ Và Nhất Quán Chứng Từ

**Input**: Design documents from `specs/052-idp02-document-validation/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/idp02_api.md`, `quickstart.md`

**Organization**: Các tác vụ được nhóm theo từng User Story (`US1`, `US2`, `US3`) để triển khai và kiểm thử độc lập.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc lẫn nhau)
- **[Story]**: Gắn với User Story (`US1`, `US2`, `US3`)

---

## Phase 1: Setup (Cấu hình cờ tính năng)

- [X] T001 Bổ sung cờ `IDP02_ENABLED: bool` (mặc định `true`) trong `src/core/config.py`, `.env.example`, và hỗ trợ kiểm tra cờ `IDP-02` trong `src/services/ai_gateway.py`

---

## Phase 2: Foundational (Mô hình dữ liệu & Repository mở rộng)

- [X] T002 [P] Tạo SQLAlchemy model `IdpValidationResult` (`idp_validation_results` — tham chiếu `data-model.md` §1: `IdpValidationResult.target_entity_type`, `IdpValidationResult.overall_status`) trong `src/models/idp_document.py` và export trong `src/models/__init__.py`
- [X] T003 [P] Tạo Pydantic v2 schemas (`IdpValidateInput`, `IdpValidationFindingItem`, `IdpValidationResponse`, `Idp02MetricsResponse`) trong `src/schemas/ai_idp02.py`
- [X] T004 Mở rộng `AIRepository` với `create_idp_validation_result`, `get_latest_idp_validation_for_job`, và `get_idp02_metrics` trong `src/repositories/ai_repo.py` (depends on T002)

---

## Phase 3: User Story 1 & 2 - Đối chiếu trường bắt buộc, so sánh 2 phía & Tolerance xác định (Priority: P1) 🎯 MVP

- [X] T005 [US1] [US2] Implement `IDP02ValidationService.validate_job` (kiểm tra trường bắt buộc theo loại chứng từ, so sánh mã đơn/khách/biển số/số lượng/tổng tiền với `ServiceOrder`/`Trip`/`WarehouseLot`, áp dụng tolerance xác định, phân loại `BLOCKING`/`WARNING`/`INFO` kèm `rule_code` và giá trị hai phía, ghi `AIInteractionLog` `use_case_code="IDP-02"`) trong `src/services/idp02_validation_service.py` (depends on T001, T003, T004)
- [X] T006 [US1] [US2] Implement `POST /api/v1/ai/idp-02/jobs/{job_id}/validate` và `GET /api/v1/ai/idp-02/metrics` (`MGR`/`ADM`) trong `src/api/v1/ai_idp02.py` và đăng ký router vào `src/api/v1/api_router.py` (depends on T005)
- [X] T007 [US3] Tích hợp `latest_validation` và `POST /idp/jobs/{job_id}/validate` trong `src/web/idp.py` và bảng đối chiếu hai phía trên `src/templates/idp/index.html` (depends on T005)
- [X] T008 [P] [US1] [US2] Viết unit test kiểm tra bộ case đủ thiếu trường, sai mã, sai số lượng, sai tiền vượt tolerance, file đúng (`Recall >= 0.95` cho lỗi chặn, `False-positive <= 0.10`, 100% có rule & giá trị hai phía) trong `tests/unit/test_idp02_validation.py`

---

## Phase 4: Verification & Polish

- [X] T009 [P] [US3] Viết contract & RBAC test cho `/api/v1/ai/idp-02/*` trong `tests/contract/test_ai_idp02_api.py`
- [X] T010 [P] [US3] Viết integration test SSR cho luồng `/idp` → đối chiếu `IDP-02` → hiển thị bảng hai phía trong `tests/integration/test_idp02_workflow.py`
- [X] T011 Chạy toàn bộ test suite `IDP-01` & `IDP-02` (và `OKA-01..04`) xác nhận 100% pass
- [X] T012 Cập nhật đồ thị tri thức bằng `graphify update .`
