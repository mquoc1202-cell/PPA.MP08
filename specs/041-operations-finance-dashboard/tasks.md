---

description: "Task list for implementing ADM-05 Operations & Finance Dashboard"
---

# Tasks: Xem dashboard vận hành và tài chính cơ bản (ADM-05)

**Input**: Design documents from `/specs/041-operations-finance-dashboard/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/dashboard-api.yaml`, `quickstart.md`

**Tests**: Bắt buộc theo Nguyên tắc IV trong `.specify/memory/constitution.md`.

## Phase 1: Foundational Layer

- [x] T001 Tạo Pydantic schemas (`DashboardRequestsMetrics`, `DashboardOrdersMetrics`, `DashboardTransportMetrics`, `DashboardRentalsMetrics`, `DashboardFleetMetrics`, `DashboardWarehouseMetrics`, `DashboardFinanceMetrics`, `DashboardSummaryPayload`, `DashboardDrilldownResponse`) trong `src/schemas/dashboard.py`
- [x] T002 Tạo `DashboardRepository` tính snapshot hiện tại và chỉ số phát sinh theo khoảng ngày (`DISTINCT` đơn/lô, không cộng dồn khác đơn vị tính, loại trừ đơn `CANCELLED` khỏi phải thu) trong `src/repositories/dashboard_repo.py`
- [x] T003 Tạo `DashboardService` xử lý role-scoped projection (cô lập `finance` khỏi `DSP`/`WHS`/`ADM`), múi giờ `Asia/Ho_Chi_Minh`, validation `from_date > to_date`, và drill-down khớp điều kiện trong `src/services/dashboard_service.py`

---

## Phase 2: User Stories 1, 2 & 3 - API v1, Web SSR, UI & Tests

### Tests (TDD)

- [x] T004 [P] [US1/US2/US3] Viết unit test cho `DashboardService` (snapshot không bị cắt theo ngày, lọc ngày `Asia/Ho_Chi_Minh`, đếm `DISTINCT`, không rò rỉ `finance` cho `DSP`/`WHS`/`ADM`, drill-down khớp số đếm) trong `tests/unit/test_dashboard_service.py`
- [x] T005 [P] [US1/US2/US3] Viết contract test `GET /api/v1/dashboard/summary` và `GET /api/v1/dashboard/drilldown/{metric_key}` (chặn `401`/`403` đúng ma trận vai trò) trong `tests/contract/test_dashboard_api.py`
- [x] T006 [P] [US1/US2/US3] Viết integration test SSR `/dashboard` cho `MGR`, `DSP`, `WHS`, `FIN`, `SAL`, `ADM` (kiểm tra hiển thị đúng phạm vi, không lộ tổng tài chính cho `DSP`/`WHS`/`ADM`) trong `tests/integration/test_dashboard_workflow.py`

### Implementation

- [x] T007 [US1/US2/US3] Triển khai REST API `GET /api/v1/dashboard/summary` và `GET /api/v1/dashboard/drilldown/{metric_key}` trong `src/api/v1/dashboard.py` và đăng ký vào `src/api/v1/api_router.py`
- [x] T008 [US1/US2/US3] Nâng cấp `GET /dashboard` trong `src/web/dashboard.py` gọi `DashboardService` (kèm tham số `from_date`, `to_date`) và giữ tương thích biến ngữ cảnh `fleet`
- [x] T009 [P] [US1/US2/US3] Cập nhật `src/templates/dashboard/index.html` hiển thị khối chỉ số ADM-05 theo quyền từng vai trò, bộ lọc khoảng ngày phát sinh, dấu thời gian cập nhật `Asia/Ho_Chi_Minh`, nhãn "Tổng giá trị đơn đã hoàn tất" và liên kết drill-down

---

## Phase 3: Polish & Verification

- [x] T010 Chạy toàn bộ test ADM-05 và full regression `pytest -q`, cập nhật `graphify update .`
