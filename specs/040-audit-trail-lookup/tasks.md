---

description: "Task list for implementing ADM-04 Audit Trail Lookup"
---

# Tasks: Tra cứu lịch sử thao tác (ADM-04)

**Input**: Design documents from `/specs/040-audit-trail-lookup/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/audit-lookup-api.yaml`, `quickstart.md`

**Tests**: Bắt buộc theo Nguyên tắc IV trong `.specify/memory/constitution.md`.

## Phase 1: Foundational & Aggregation Layer

- [x] T001 Tạo Pydantic schemas (`UnifiedAuditEntry`, `AuditLookupResponse`, `VALID_AUDIT_ENTITY_TYPES`) trong `src/schemas/audit_lookup.py`
- [x] T002 Tạo `AuditLookupRepository` tổng hợp chuẩn hóa từ 11 bảng audit nghiệp vụ (`ServiceRequestAuditLog`, `QuoteAuditLog`, `ServiceOrderAuditLog`, `TripEvent`, `RentalAuditLog`, `WarehouseLotAuditLog`, `PaymentTransaction`, `PaymentDueDateAuditLog`, `AccountAuditLog`, `CatalogAuditLog`, `PublicContentAuditLog`) trong `src/repositories/audit_lookup_repo.py`
- [x] T003 Tạo `AuditLookupService` xử lý lọc (`entity_type`, `entity_code`, `actor`, `action`, `from_date`..`to_date` theo `Asia/Ho_Chi_Minh`), phân trang, sanitize chống XSS/lộ secret/token, và gắn `source_url` theo quyền xem trong `src/services/audit_lookup_service.py`
- [x] T004 Thêm mục menu `Lịch Sử Thao Tác` (`/audit-logs`) cho vai trò `MGR` và `ADM` trong `src/templates/base.html`

---

## Phase 2: User Stories 1 & 2 - API v1, Web SSR, Templates & Tests

### Tests (TDD)

- [x] T005 [P] [US1/US2] Viết unit test cho `AuditLookupService` (tổng hợp đa phân hệ, lọc theo ngày `Asia/Ho_Chi_Minh`, sanitize `<script>`/secret, validation `from_date > to_date`, `source_url` theo vai trò) trong `tests/unit/test_audit_lookup_service.py`
- [x] T006 [P] [US1/US2] Viết contract test `GET /api/v1/audit-logs`, kiểm tra không có PUT/PATCH/DELETE, chặn non-MGR/ADM (`403`/`401`) trong `tests/contract/test_audit_lookup_api.py`
- [x] T007 [P] [US1/US2] Viết integration test SSR `/audit-logs` (MGR lọc và mở đối tượng nguồn, chặn SAL/DSP/WHS/FIN `403`, chống XSS) trong `tests/integration/test_audit_lookup_workflow.py`

### Implementation

- [x] T008 [US1/US2] Triển khai REST API `GET /api/v1/audit-logs` (chỉ `MGR`, `ADM`, read-only) trong `src/api/v1/audit_logs.py` và đăng ký vào `src/api/v1/api_router.py`
- [x] T009 [US1/US2] Triển khai SSR router `GET /audit-logs` (chỉ `MGR`, `ADM`) trong `src/web/audit_logs.py` và đăng ký vào `src/main.py` & `tests/conftest.py`
- [x] T010 [P] [US1/US2] Tạo template `src/templates/audit/list.html` (bộ lọc đầy đủ, badge `BUSINESS_AUDIT`, cột trước/sau/lý do, link đối tượng nguồn, phân trang, Empty State chuẩn)

---

## Phase 3: Polish & Verification

- [x] T011 Chạy toàn bộ test ADM-04 và full regression `pytest -q`, cập nhật `graphify update .`
