---

description: "Task list for implementing ADM-06 Report CSV Export"
---

# Tasks: Xuất danh sách báo cáo (ADM-06)

**Input**: Design documents from `/specs/042-report-csv-export/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/reports-export-api.yaml`, `quickstart.md`

**Tests**: Bắt buộc theo Nguyên tắc IV trong `.specify/memory/constitution.md`.

## Phase 1: Foundational Layer

- [x] T001 Tạo model `ReportExportAuditLog` (`report_export_audit_logs`) trong `src/models/report_export_audit.py` và đăng ký trong `src/models/__init__.py` (cite `data-model.md`: `ReportExportAuditLog.report_type`, `ReportExportAuditLog.export_scope`)
- [x] T002 [P] Tạo Pydantic schemas (`ReportType`, `ExportScope`, `ReportExportAuditItem`) trong `src/schemas/report_export.py`
- [x] T003 [P] Tạo `ReportExportRepository` truy vấn 4 loại báo cáo (`ORDERS`, `VEHICLE_SCHEDULE`, `INVENTORY`, `RECEIVABLES`) + ghi `ReportExportAuditLog` trong `src/repositories/report_export_repo.py`
- [x] T004 Tạo `ReportExportService` (kiểm tra quyền từng loại báo cáo, lọc ngày `Asia/Ho_Chi_Minh`, phạm vi `ALL`/`PAGE`, UTF-8 BOM, metadata + dòng tổng đối chiếu, chống CSV Injection `=`, `+`, `-`, `@`, `\t`, `\r`, audit `BR-17`) trong `src/services/report_export_service.py`
- [x] T005 Tích hợp `ReportExportAuditLog` vào `AuditLookupRepository` (`ADM-04`) và thêm mục menu `Xuất Báo Cáo` (`/reports/export`) cho `MGR`, `SAL`, `DSP`, `WHS`, `FIN` trong `src/templates/base.html`

---

## Phase 2: API v1, Web SSR, UI & Tests

### Tests (TDD)

- [x] T006 [P] [US1/US2] Viết unit test cho `ReportExportService` (4 loại báo cáo, `ALL` vs `PAGE`, tổng đối chiếu khớp, chống CSV Injection `=CMD`/`+`/`-`/`@`, phân quyền `403`, audit `BR-17`) trong `tests/unit/test_report_export_service.py`
- [x] T007 [P] [US1/US2] Viết contract test `GET /api/v1/reports/export` (UTF-8 BOM, headers, ma trận quyền `401`/`403`) trong `tests/contract/test_report_export_api.py`
- [x] T008 [P] [US1/US2] Viết integration test SSR `/reports/export` và tải CSV cho `MGR`, `FIN`, `WHS`, `DSP`, `SAL` trong `tests/integration/test_report_export_workflow.py`

### Implementation

- [x] T009 [US1/US2] Triển khai REST API `GET /api/v1/reports/export` trong `src/api/v1/reports.py` và đăng ký vào `src/api/v1/api_router.py`
- [x] T010 [US1/US2] Triển khai SSR router `GET /reports/export` và `GET /reports/export/download` trong `src/web/reports.py` và đăng ký vào `src/main.py` & `tests/conftest.py`
- [x] T011 [P] [US1/US2] Tạo template `src/templates/reports/export.html` (chọn loại báo cáo theo quyền, bộ lọc, phạm vi `ALL`/`PAGE`, nút tải CSV và lịch sử xuất)

---

## Phase 3: Polish & Verification

- [x] T012 Chạy toàn bộ test ADM-06 và full regression `pytest -q`, cập nhật `graphify update .`
