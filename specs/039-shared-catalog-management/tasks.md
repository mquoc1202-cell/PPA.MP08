---

description: "Task list for implementing ADM-03 Shared Catalog Management"
---

# Tasks: Quản lý danh mục dùng chung (ADM-03)

**Input**: Design documents from `/specs/039-shared-catalog-management/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/admin-catalog-api.yaml`, `quickstart.md`

**Tests**: Bắt buộc theo Nguyên tắc IV trong `.specify/memory/constitution.md`.

## Phase 1: Setup & Foundational Infrastructure

- [x] T001 Tạo models `SharedCatalogItem` (`SharedCatalogItem.category`, `SharedCatalogItem.code`, `SharedCatalogItem.name`, `SharedCatalogItem.status`, `SharedCatalogItem.is_system_locked`), `SharedFacilityConfig` (`SharedFacilityConfig.facility_code`, `SharedFacilityConfig.contact_phone`), và `CatalogAuditLog` (`CatalogAuditLog.action`, `CatalogAuditLog.target_type`, `CatalogAuditLog.target_code`) trong `src/models/shared_catalog.py` và đăng ký tại `src/models/__init__.py` (cite `data-model.md`)
- [x] T002 [P] Tạo Pydantic schemas (`CatalogItemCreateRequest`, `CatalogItemUpdateRequest`, `CatalogItemStatusRequest`, `FacilityConfigUpdateRequest`, responses) trong `src/schemas/shared_catalog.py` (cite `data-model.md`: `SharedCatalogItem.code`, `SharedCatalogItem.name`, `SharedFacilityConfig.contact_phone`)
- [x] T003 [P] Tạo `SharedCatalogRepository` (CRUD danh mục, kiểm tra trùng `(category, code)`, kiểm tra `CARGO_UNIT` đã dùng trong `warehouse_lot_lines` / `warehouse_inbound_receipt_lines` / `warehouse_outbound_receipt_lines` / `request_lot_lines`, quản lý `SharedFacilityConfig`, ghi & đọc `CatalogAuditLog`) trong `src/repositories/shared_catalog_repo.py`
- [x] T004 Tạo `SharedCatalogService` (seed 3 `SERVICE_TYPE` cố định, seed `VEHICLE_TYPE`/`CARGO_UNIT`/`SharedFacilityConfig` mặc định, nghiệp vụ thêm/sửa/ngừng dùng/kích hoạt lại, chặn vô hiệu hóa `SERVICE_TYPE`, chặn đổi tên `CARGO_UNIT` đã giao dịch, optimistic lock, audit `BR-17`) trong `src/services/shared_catalog_service.py`
- [x] T005 Đăng ký seed danh mục dùng chung khi khởi động app trong `src/main.py` và thêm link `Danh Mục Dùng Chung` (`/admin/catalogs`) cho vai trò `ADM` trong `src/templates/base.html`

---

## Phase 2: User Stories 1, 2 & 3 - API v1, Web SSR & Templates

### Tests (TDD)

- [x] T006 [P] [US1/US2/US3] Viết unit test cho `SharedCatalogService` (trùng mã, tên rỗng, chặn sửa tên `CARGO_UNIT` đã giao dịch, chặn vô hiệu hóa 3 `SERVICE_TYPE`, cập nhật `SharedFacilityConfig` và audit `BR-17`) trong `tests/unit/test_shared_catalog_service.py`
- [x] T007 [P] [US1/US2/US3] Viết contract test cho `/api/v1/admin/catalogs/*` và phân quyền `403` cho non-ADM trong `tests/contract/test_admin_catalogs_api.py`
- [x] T008 [P] [US1/US2/US3] Viết integration test SSR `/admin/catalogs` (thêm, sửa, ngừng dùng, chặn vô hiệu hóa dịch vụ, chặn non-ADM `403`, cập nhật kho/liên hệ) trong `tests/integration/test_admin_catalogs_workflow.py`

### Implementation

- [x] T009 [US1/US2/US3] Triển khai REST API `/api/v1/admin/catalogs`, `/api/v1/admin/catalogs/{item_id}`, `/api/v1/admin/catalogs/{item_id}/status`, `/api/v1/admin/catalogs/facility` (chỉ `ADM`) trong `src/api/v1/admin_catalogs.py` và đăng ký vào `src/api/v1/api_router.py`
- [x] T010 [US1/US2/US3] Triển khai SSR router `/admin/catalogs` (list/filter, create, update, toggle status, update facility) trong `src/web/admin_catalogs.py` và đăng ký vào `src/main.py` & `tests/conftest.py`
- [x] T011 [P] [US1/US2/US3] Tạo template `src/templates/admin/catalogs/index.html` (bộ lọc nhóm/trạng thái, form thêm mới, modal sửa/ngừng dùng, form thông tin kho & liên hệ, bảng audit `BR-17`, 0px border-radius)

---

## Phase 3: Polish & Verification

- [x] T012 Chạy toàn bộ test ADM-03 và full regression `pytest -q`, kiểm tra không có `print()`, cập nhật `graphify update .`
