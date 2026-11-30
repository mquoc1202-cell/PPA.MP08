---

description: "Task list for SAL-08 Order Surcharges, MGR Approval, BR-13 Financial Sync & Completion Gate"
---

# Tasks: Ghi Nhận và Duyệt Phụ Phí Phát Sinh Trên Đơn (SAL-08)

**Input**: Design documents from `/specs/020-order-surcharges/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/020-order-surcharges/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/020-order-surcharges/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/020-order-surcharges/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/020-order-surcharges/data-model.md), [sales-surcharges-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/020-order-surcharges/contracts/sales-surcharges-contract.yaml), [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/020-order-surcharges/quickstart.md)

**Tests**: Bắt buộc theo Hiến pháp dự án (TDD — viết unit, contract API và integration SSR tests fail trước khi cài đặt từng User Story).

**Organization**: Tổ chức theo User Story (`US1`–`US3`) từ `spec.md` để triển khai và kiểm thử độc lập từng phần.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác tệp, không phụ thuộc tác vụ đang dở dang)
- **[Story]**: Nhãn User Story tương ứng (`[US1]`, `[US2]`, `[US3]`; không gắn ở Setup, Foundational, Polish)
- Mọi tác vụ đều nêu đường dẫn tệp cụ thể và trích dẫn tường minh `[data-model.md](file:///d:/PPA.MP08_GROUP3/specs/020-order-surcharges/data-model.md)` với từng `Entity.field` có ràng buộc.

## Phase 1: Setup (Baseline, Upload Storage & Migration)

**Purpose**: Xác minh baseline `SAL-07`, cấu hình thư mục lưu bằng chứng phụ phí `NFR-07` ngoài `/static` và chuẩn bị auto-migration SQLite.

- [X] T001 Chạy baseline test SAL-07 (`pytest tests/unit/test_order_tracking_service.py tests/contract/test_sales_order_tracking_api.py tests/integration/test_sales_order_tracking_workflow.py -q`), bổ sung thiết lập `SURCHARGE_EVIDENCE_UPLOAD_DIR` (mặc định `storage/surcharge_evidence`) trong `src/core/config.py`, và thêm auto-migration thêm cột `collected_amount_vnd` cho `service_orders` trong `src/main.py`.

---

## Phase 2: Foundational (Mở Rộng Vai Trò, Models, Schemas & Repository)

**Purpose**: Khởi tạo mô hình dữ liệu `ServiceOrderSurcharge`, mở rộng `UserRole` (`WHS`, `FIN`) và `ServiceOrder`, DTO Pydantic, và tầng truy vấn `SurchargeRepository`.

**⚠️ CRITICAL**: Hoàn tất Phase 2 trước khi bắt đầu User Story Phases.

- [X] T002 [P] Bổ sung `UserRole.WHS` & `UserRole.FIN` và mở rộng `ck_user_role_valid` cho `User.role` trong `src/models/user.py` theo [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/020-order-surcharges/data-model.md), đồng thời bổ sung tài khoản `whs_test` và `fin_test` trong `seed_test_users` của `tests/conftest.py`.
- [X] T003 [P] Tạo model `ServiceOrderSurcharge` và enum `SurchargeStatus` trong `src/models/order_surcharge.py` theo [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/020-order-surcharges/data-model.md) cho `ServiceOrderSurcharge.surcharge_code`, `.service_order_id`, `.service_type`, `.reason`, `.amount_vnd`, `.notes`, `.status`, `.evidence_original_name`, `.evidence_stored_name`, `.evidence_content_type`, `.evidence_size_bytes`, `.requested_by_user_id`, `.requested_by_username`, `.requested_by_role`, `.requested_at`, `.reviewed_by_user_id`, `.reviewed_by_username`, `.review_notes`, `.reviewed_at`, `.version`.
- [X] T004 Mở rộng `ServiceOrder` với `ServiceOrder.collected_amount_vnd` (và thêm `"collected_amount_vnd"` nếu chưa có vào `_FORBIDDEN_UPDATE_KEYS`), quan hệ `surcharges`, và các giá trị `ServiceOrderAuditAction.SURCHARGE_REQUESTED`, `.SURCHARGE_APPROVED`, `.SURCHARGE_REJECTED` trong `src/models/service_order.py`, đồng thời export `ServiceOrderSurcharge`, `SurchargeStatus` trong `src/models/__init__.py` (phụ thuộc T003).
- [X] T005 [P] Tạo schemas `SurchargeCreateRequest`, `SurchargeDecisionRequest`, `OrderSurchargeItem` trong `src/schemas/order_surcharge.py` theo [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/020-order-surcharges/data-model.md) cho `SurchargeCreateRequest.reason`, `.amount_vnd`, `.notes`, `SurchargeDecisionRequest.decision`, `.review_notes`, `.version`, `OrderSurchargeItem.*`, và bổ sung `ServiceOrderDetail.surcharges`, `.pending_surcharges_count`, `.can_request_surcharge` trong `src/schemas/service_order.py`.
- [X] T006 Tạo `SurchargeRepository` trong `src/repositories/order_surcharge_repo.py` (`get_by_code`, `list_paginated`, `sum_approved_for_order`, `count_pending_for_order`, `review_with_version_lock`) và cập nhật `ServiceOrderRepository._base_detail_query()` eager-load `ServiceOrder.surcharges` trong `src/repositories/service_order_repo.py` (phụ thuộc T004).

**Checkpoint**: Foundation ready — sẵn sàng triển khai từng User Story.

---

## Phase 3: User Story 1 - Đề nghị ghi nhận phụ phí phát sinh kèm bằng chứng theo đúng phạm vi vai trò (Priority: P1) 🎯 MVP

**Goal**: Cho phép `SAL` (mọi loại đơn), `DSP` (`FREIGHT`/`RENTAL`), `WHS` (`WAREHOUSE`) tạo đề nghị phụ phí `PENDING` kèm lý do, số tiền dương VND và bằng chứng `NFR-07`, chặn đơn `COMPLETED`/`CANCELLED` và chặn trái loại đơn.

**Independent Test**: `DSP` đề nghị trên `FREIGHT`/`RENTAL` -> `201 PENDING`, trên `WAREHOUSE` -> `403`; `WHS` đề nghị trên `WAREHOUSE` -> `201 PENDING`, trên `FREIGHT` -> `403`; `SAL` đề nghị cả 3 loại; `FIN`/`ADM`/`MGR` -> `403`; đơn `COMPLETED`/`CANCELLED` hoặc tệp giả `.html`/0 VND -> `400` rollback không để tệp mồ côi.

### Tests for User Story 1 ⚠️

> **NOTE: Viết các test fail cho US1 trước khi cài đặt nghiệp vụ US1.**

- [X] T007 [P] [US1] Viết unit test US1 trong `tests/unit/test_order_surcharge_service.py` kiểm chứng đề nghị `PENDING` cho `SAL`/`DSP`/`WHS` đúng phạm vi dịch vụ, chặn `DSP` trên `WAREHOUSE` & `WHS` trên `FREIGHT`/`RENTAL` (`PermissionDeniedError`), chặn `FIN`/`ADM`/`MGR`, chặn đơn `COMPLETED`/`CANCELLED`, kiểm tra số tiền `> 0`, và kiểm chứng `NFR-07` xóa tệp nếu lỗi DB.
- [X] T008 [P] [US1] Viết contract test US1 trong `tests/contract/test_sales_surcharges_api.py` cho `POST /api/v1/sales/orders/{order_code}/surcharges` (`201`, `400` invalid file/`<=0`/đơn đóng, `403` sai phạm vi/vai trò) và `GET /api/v1/sales/surcharges` theo `specs/020-order-surcharges/contracts/sales-surcharges-contract.yaml`.
- [X] T009 [P] [US1] Viết integration test SSR US1 trong `tests/integration/test_sales_surcharges_workflow.py` cho `DSP` và `WHS` đề nghị phụ phí từ màn hình `/sales/orders/{order_code}` kèm upload tệp PNG thật và giữ input khi form `400`.

### Implementation for User Story 1

- [X] T010 [US1] Triển khai `SurchargeService.create_surcharge`, `list_surcharges` (lọc theo phạm vi vai trò) và helper `_assert_propose_access` trong `src/services/surcharge_service.py` (tái sử dụng `QuoteService._validate_evidence_payload` & `ServiceRequestService.sanitize_plain_text`, lưu file bằng chứng ngoài `/static`, rollback file khi lỗi DB, ghi `ServiceOrderAuditLog(SURCHARGE_REQUESTED)`).
- [X] T011 [US1] Tạo API router `src/api/v1/sales_surcharges.py` triển khai `POST /api/v1/sales/orders/{order_code}/surcharges` & `GET /api/v1/sales/surcharges` và gắn `sales_surcharges_router` vào `src/api/v1/api_router.py`.
- [X] T012 [US1] Tạo SSR router `src/web/sales_surcharges.py` cho `GET /sales/surcharges` & `POST /sales/orders/{order_code}/surcharges` (giữ input khi `400`), gắn router vào `src/main.py` & `tests/conftest.py`, tạo `src/templates/sales/surcharges/list.html`, mở rộng `src/templates/sales/orders/detail.html` (khu vực phụ phí trên đơn) và thêm menu **Phụ Phí** trong `src/templates/base.html`.

**Checkpoint**: User Story 1 (MVP) hoạt động độc lập — ghi nhận đề nghị phụ phí `PENDING` theo đúng phạm vi vai trò & `NFR-07`.

---

## Phase 4: User Story 2 - Quản lý phê duyệt hoặc từ chối phụ phí, tự động cập nhật công nợ BR-13 và tính bất biến sau duyệt (Priority: P1)

**Goal**: Cho phép duy nhất `MGR` duyệt `APPROVED` hoặc từ chối `REJECTED`, cộng đúng phụ phí `APPROVED` vào tổng phải thu `BR-13` (đưa đơn đã thu đủ `PAID` quay lại `PARTIALLY_PAID`), giữ bất biến sau duyệt và chống cộng tiền hai lần (`409 Conflict`).

**Independent Test**: `MGR` duyệt `APPROVED` trên đơn đã `PAID` -> `total_receivable_vnd` tăng đúng số tiền duyệt và `payment_status` đổi `PAID -> PARTIALLY_PAID`; gửi lặp hoặc duyệt đồng thời -> bị chặn `409`/`400` không cộng tiền lần hai; từ chối `REJECTED` bắt buộc có lý do và giữ nguyên công nợ.

### Tests for User Story 2 ⚠️

> **NOTE: Mở rộng test fail cho US2 trước khi triển khai luồng duyệt MGR & cộng công nợ `BR-13`.**

- [X] T013 [P] [US2] Bổ sung unit test US2 trong `tests/unit/test_order_surcharge_service.py` kiểm chứng `MGR` duyệt `APPROVED` & `REJECTED` (bắt buộc lý do từ chối), `BR-13` cộng tổng `APPROVED` (bỏ qua `PENDING`/`REJECTED`), chuyển `PAID -> PARTIALLY_PAID` trên đơn đã thu đủ trước đó, chống duyệt lặp / cạnh tranh đồng thời (`ConcurrencyConflictError`), và kiểm chứng không có thao tác sửa/xóa sau duyệt.
- [X] T014 [P] [US2] Bổ sung contract test US2 trong `tests/contract/test_sales_surcharges_api.py` kiểm chứng `POST /api/v1/sales/surcharges/{surcharge_code}/decision` (`200`, `400` thiếu lý do từ chối hoặc đã xử lý, `409` stale version).
- [X] T015 [P] [US2] Bổ sung integration test SSR US2 trong `tests/integration/test_sales_surcharges_workflow.py` cho luồng `MGR` vào `/sales/surcharges` duyệt `APPROVED` & `REJECTED`, kiểm tra bảng công nợ `BR-13` trên `/sales/orders/{order_code}` cập nhật ngay và ẩn nút duyệt với `SAL`/`DSP`/`WHS`.

### Implementation for User Story 2

- [X] T016 [US2] Triển khai `SurchargeService.review_surcharge` (`MGR` only, khóa lạc quan `review_with_version_lock`, ghi `ServiceOrderAuditLog(SURCHARGE_APPROVED / SURCHARGE_REJECTED)` trong `src/services/surcharge_service.py`) và nâng cấp `ServiceOrderService._compute_financial_summary()` + `_to_detail()` trong `src/services/service_order_service.py` để cộng tổng `APPROVED`, phản ánh `collected_amount_vnd`, `PAID -> PARTIALLY_PAID` và gắn danh sách `surcharges`/`can_request_surcharge`.
- [X] T017 [P] [US2] Bổ sung `POST /api/v1/sales/surcharges/{surcharge_code}/decision` vào `src/api/v1/sales_surcharges.py`.
- [X] T018 [US2] Bổ sung `POST /sales/surcharges/{surcharge_code}/decision` vào `src/web/sales_surcharges.py` và hoàn thiện form duyệt/từ chối cho riêng `MGR` trên `src/templates/sales/surcharges/list.html` và `src/templates/sales/orders/detail.html`.

**Checkpoint**: User Story 2 đồng bộ công nợ `BR-13` theo thời gian thực và đảm bảo bất biến/chống cộng trùng.

---

## Phase 5: User Story 3 - Chặn hoàn tất đơn khi còn phụ phí chờ duyệt, kiểm soát phân quyền và cách ly PUB-04 (Priority: P1)

**Goal**: Chặn hoàn tất đơn (`COMPLETED` cả ở `DeliveryService.complete_trip` của `TRN-04` lẫn kiểm tra chung) nếu còn phụ phí `PENDING`, siết chặt RBAC duyệt (`MGR` only) & tải bằng chứng (`NFR-01`/`NFR-07` `nosniff`), và đảm bảo 0% phụ phí rò rỉ ra `PUB-04` (`BR-18`).

**Independent Test**: Đơn `FREIGHT` ở trạng thái `DELIVERED` có 1 phụ phí `PENDING` -> `DSP` gọi hoàn tất chuyến bị chặn `400`; sau khi `MGR` xử lý hết `PENDING`, hoàn tất chuyến thành công; `FIN`/`SAL`/`DSP`/`WHS`/`ADM` bị `403` khi gọi API/SSR duyệt; `WHS` bị `403` khi tải bằng chứng đơn `FREIGHT`; `PUB-04` tra cứu mã `ORD-...` không lộ phụ phí hay bằng chứng.

### Tests for User Story 3 ⚠️

> **NOTE: Mở rộng test fail cho US3 trước khi gắn guard hoàn tất & evidence RBAC.**

- [X] T019 [P] [US3] Bổ sung unit & contract test US3 trong `tests/unit/test_order_surcharge_service.py` và `tests/contract/test_sales_surcharges_api.py` kiểm chứng chặn `DeliveryService.complete_trip` khi còn `PENDING` & mở khóa sau khi duyệt/từ chối hết, RBAC chặn `SAL`/`DSP`/`WHS`/`FIN`/`ADM` duyệt (`403`), chặn tải bằng chứng trái phạm vi (`DSP` xem `WAREHOUSE`, `WHS` xem `FREIGHT`, `ADM`), và header `X-Content-Type-Options: nosniff`.
- [X] T020 [P] [US3] Bổ sung integration test SSR US3 trong `tests/integration/test_sales_surcharges_workflow.py` xác minh toàn chu trình `TRN-04` hoàn tất bị chặn bởi phụ phí `PENDING`, `MGR` xử lý xong rồi hoàn tất thành công, tải tệp bằng chứng PNG qua SSR cho `MGR`/`FIN`, và kiểm tra `PUB-04` (`POST /api/v1/public/lookup`) hoàn toàn không lộ phụ phí hay bằng chứng (`BR-18`).

### Implementation for User Story 3

- [X] T021 [US3] Triển khai `SurchargeService.get_evidence_file` (kiểm tra quyền tải theo phạm vi vai trò `NFR-01`/`NFR-07`) và `assert_no_pending_surcharges_for_trip` / `assert_no_pending_surcharges_for_order` trong `src/services/surcharge_service.py`, đồng thời tích hợp kiểm tra chặn vào `DeliveryService.complete_trip()` trong `src/services/delivery_service.py`.
- [X] T022 [P] [US3] Bổ sung endpoints tải bằng chứng an toàn `GET /api/v1/sales/surcharges/{surcharge_code}/evidence` (`X-Content-Type-Options: nosniff`) trong `src/api/v1/sales_surcharges.py` và `GET /sales/surcharges/{surcharge_code}/evidence` trong `src/web/sales_surcharges.py`, đồng thời xác minh `src/services/progress_lookup_service.py` không chạm dữ liệu phụ phí (`BR-18`).

**Checkpoint**: Toàn bộ 3 User Stories (`US1`, `US2`, `US3`) hoạt động hoàn chỉnh, đạt chuẩn `SAL-08`, `BR-13`, `BR-17`, `BR-18`, `NFR-01`, `NFR-06`, `NFR-07`, `NFR-12`.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Kiểm chứng hồi quy toàn hệ thống, làm sạch mã nguồn, xác minh OpenAPI và cập nhật đồ thị kiến thức.

- [X] T023 Chạy kiểm thử chuyên biệt `pytest tests/unit/test_order_surcharge_service.py tests/contract/test_sales_surcharges_api.py tests/integration/test_sales_surcharges_workflow.py -v` và toàn bộ hồi quy `pytest tests/ -q`, kiểm tra không còn `print()` trong `src/`, và chạy smoke test `/openapi.json` cho các route `SAL-08`.
- [X] T024 Kiểm tra đối chiếu toàn bộ kịch bản trong [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/020-order-surcharges/quickstart.md) và đánh dấu `[X]` hoàn tất trong `specs/020-order-surcharges/tasks.md`.
- [X] T025 Chạy `graphify update .` để cập nhật đồ thị kiến thức trong `graphify-out/`.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Bắt đầu ngay — chạy baseline `SAL-07`, cấu hình `SURCHARGE_EVIDENCE_UPLOAD_DIR` & migration `collected_amount_vnd`.
- **Phase 2 (Foundational)**: Phụ thuộc Phase 1 — **CHẶN** toàn bộ User Stories cho đến khi xong `T002`–`T006`.
- **Phase 3 (US1 - MVP)**: Phụ thuộc Phase 2 (`T002`–`T006`).
- **Phase 4 (US2)**: Mở rộng trên nền service/endpoints từ Phase 2 & US1.
- **Phase 5 (US3)**: Tích hợp khóa hoàn tất `TRN-04` và tải bằng chứng an toàn sau US1 & US2.
- **Phase 6 (Polish)**: Chạy sau khi hoàn tất cả 3 User Stories.

### Within Each User Story

- Viết test fail trước (`T007`–`T009`, `T013`–`T015`, `T019`–`T020`).
- Service/Repository trước API & SSR Router.
- Router & Template đồng bộ bảo toàn dữ liệu nhập khi lỗi và ẩn nút duyệt với mọi vai trò ngoài `MGR`.

### Parallel Opportunities

- Phase 2: `T002`, `T003`, `T005` chạy song song hoàn toàn (khác tệp user/order_surcharge/schemas).
- Phase 3–5: Bộ 3 file test (`test_order_surcharge_service.py`, `test_sales_surcharges_api.py`, `test_sales_surcharges_workflow.py`) trong từng story chạy song song; `T017` và `T022` song song chuẩn bị template.

---

## Parallel Example: Foundational & User Story 1

```bash
# Phase 2 parallel tasks:
Task: "T002 Extend UserRole with WHS & FIN in src/models/user.py & tests/conftest.py"
Task: "T003 Create ServiceOrderSurcharge model in src/models/order_surcharge.py"
Task: "T005 Create surcharge DTOs in src/schemas/order_surcharge.py & src/schemas/service_order.py"

# User Story 1 parallel tests:
Task: "T007 Unit tests in tests/unit/test_order_surcharge_service.py"
Task: "T008 Contract tests in tests/contract/test_sales_surcharges_api.py"
Task: "T009 Integration tests in tests/integration/test_sales_surcharges_workflow.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Hoàn tất Phase 1 + Phase 2 (`T001`–`T006`).
2. Triển khai trọn vẹn Phase 3 (`US1`: `T007`–`T012`) để tiếp nhận đề nghị phụ phí `PENDING` đúng phạm vi vai trò.
3. Tiếp tục Phase 4 (`US2`: duyệt `MGR`, cộng công nợ `BR-13` & `PAID -> PARTIALLY_PAID`, chống cộng trùng `409`) và Phase 5 (`US3`: chặn `TRN-04` khi còn `PENDING`, RBAC evidence `NFR-07`, cô lập `BR-18`).
4. Kết thúc bằng Phase 6 (`T023`–`T025`) kiểm chứng hồi quy toàn hệ thống và cập nhật `graphify`.
