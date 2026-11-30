---

description: "Task list for SAL-07 Order Tracking, Financial & Operational Visibility, and Safe Contact Updates"
---

# Tasks: Theo Dõi và Cập Nhật Đơn Dịch Vụ (SAL-07)

**Input**: Design documents from `/specs/019-order-tracking-updates/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/019-order-tracking-updates/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/019-order-tracking-updates/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/019-order-tracking-updates/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/019-order-tracking-updates/data-model.md), [sales-order-tracking-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/019-order-tracking-updates/contracts/sales-order-tracking-contract.yaml), [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/019-order-tracking-updates/quickstart.md)

**Tests**: Bắt buộc theo Hiến pháp dự án (TDD — viết unit, contract API và integration SSR tests fail trước khi cài đặt từng User Story).

**Organization**: Tổ chức theo User Story (`US1`–`US3`) từ `spec.md` để triển khai và kiểm thử độc lập từng phần.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác tệp, không phụ thuộc tác vụ đang dở dang)
- **[Story]**: Nhãn User Story tương ứng (`[US1]`, `[US2]`, `[US3]`; không gắn ở Setup, Foundational, Polish)
- Mọi tác vụ đều nêu đường dẫn tệp cụ thể và trích dẫn tường minh `[data-model.md](file:///d:/PPA.MP08_GROUP3/specs/019-order-tracking-updates/data-model.md)` với từng `Entity.field` có ràng buộc.

## Phase 1: Setup (Kiểm Tra Baseline & Chuẩn Bị Auto-Migration)

**Purpose**: Xác minh baseline `SAL-06` hoạt động ổn định và bổ sung auto-migration an toàn các cột theo dõi liên hệ mới cho SQLite.

- [X] T001 Chạy baseline test SAL-06 (`pytest tests/unit/test_service_order_service.py tests/contract/test_sales_orders_api.py tests/integration/test_sales_orders_workflow.py -q`) và thêm auto-migration thêm các cột `contact_notes`, `contact_updated_by_username`, `contact_updated_at` trên bảng `service_orders` trong `src/main.py`.

---

## Phase 2: Foundational (Mở Rộng Model, Schemas & Repository Eager-Load)

**Purpose**: Cập nhật mô hình dữ liệu, DTO Pydantic (với `extra="forbid"`) và truy vấn repository trước khi triển khai các User Story.

**⚠️ CRITICAL**: Hoàn tất Phase 2 trước khi sang User Story Phases.

- [X] T002 [P] Mở rộng `ServiceOrder`, bổ sung `ServiceOrderAuditAction.CONTACT_NOTE_UPDATED` và tạo model `ServiceOrderContactNote` trong `src/models/service_order.py` theo [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/019-order-tracking-updates/data-model.md) cho `ServiceOrder.contact_notes`, `ServiceOrder.contact_updated_by_username`, `ServiceOrder.contact_updated_at`, `ServiceOrder.version`, `ServiceOrderContactNote.service_order_id`, `ServiceOrderContactNote.entry_type`, `ServiceOrderContactNote.contact_channel`, `ServiceOrderContactNote.content`, `ServiceOrderContactNote.reason`, `ServiceOrderContactNote.impact_summary`, `ServiceOrderContactNote.previous_note_snapshot`, `ServiceOrderContactNote.actual_contact_at`, `ServiceOrderContactNote.actor_user_id`, `ServiceOrderContactNote.actor_username`, `ServiceOrderContactNote.created_at`, và export `ServiceOrderContactNote` trong `src/models/__init__.py`.
- [X] T003 [P] Tạo và mở rộng schemas trong `src/schemas/service_order.py` theo [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/019-order-tracking-updates/data-model.md) cho `ServiceOrderContactNoteUpdateRequest` (`extra="forbid"` cho `.contact_notes`, `.contact_channel`, `.entry_type`, `.actual_contact_at`, `.reason`, `.impact_summary`, `.version`), `OrderAssignmentSummary`, `OrderMilestoneItem`, `OrderFinancialSummary`, `ServiceOrderContactNoteItem`, cùng các trường mở rộng trên `ServiceOrderSummaryItem` và `ServiceOrderDetail`.
- [X] T004 Nâng cấp `ServiceOrderRepository` trong `src/repositories/service_order_repo.py`: eager-load `Trip.truck`, `Trip.driver`, `Trip.events`, `Trip.issues`, `RentalRecord.assigned_truck`, `WarehouseLot.lines` và `ServiceOrder.contact_history` trong `_base_detail_query()` / `list_paginated()`, thêm `update_contact_with_version_lock` và `add_contact_note` (phụ thuộc T002).

**Checkpoint**: Foundation ready — mô hình dữ liệu, DTO và tầng truy cập DB sẵn sàng cho các User Story.

---

## Phase 3: User Story 1 - Theo dõi toàn diện tình hình thực hiện, phân công, mốc thực tế và công nợ đơn dịch vụ (Priority: P1) 🎯 MVP

**Goal**: Hiển thị thống nhất trạng thái chung sống tách biệt trạng thái vận hành (SRS 4.2), thông tin phân công xe/tài xế hoặc lưu kho, dòng thời gian mốc thực tế/sự cố, bảng công nợ `BR-13` / SRS Mục 4.3 (`UNPAID`/`PARTIALLY_PAID`/`PAID`/`NOT_APPLICABLE` + cờ quá hạn) và bộ lọc danh sách mở rộng cho `SAL` & `MGR`.

**Independent Test**: Tạo đơn `FREIGHT` qua `SAL-06`, dùng `DSP` gán xe/tài xế (`TRN-02`), ghi mốc nhận hàng (`PICKUP_CONFIRMED` -> `IN_TRANSIT`) và sự cố (`TRN-05`) -> đọc `ServiceOrderDetail` & mở `/sales/orders/{order_code}` hiển thị `status=IN_PROGRESS`, biển số xe, tài xế, cờ sự cố, dòng mốc thực tế, công nợ `BR-13` và cờ quá hạn đúng quy tắc; đơn `CANCELLED` hiển thị tổng phải thu `0 VND` và `NOT_APPLICABLE`.

### Tests for User Story 1 ⚠️

> **NOTE: Viết các test fail cho US1 trước khi cài đặt nghiệp vụ US1.**

- [X] T005 [P] [US1] Viết unit test US1 trong `tests/unit/test_order_tracking_service.py` kiểm chứng tổng hợp trạng thái sống từ `Trip`/`RentalRecord`/`WarehouseLot`, thông tin phân công xe/tài xế & sự cố/trễ, dòng thời gian mốc thực tế, công thức công nợ `BR-13` + cờ quá hạn SRS Mục 4.3, đơn `CANCELLED` = `0 VND` / `NOT_APPLICABLE`, và bộ lọc danh sách `payment_status` / `OVERDUE`.
- [X] T006 [P] [US1] Viết contract test US1 trong `tests/contract/test_sales_order_tracking_api.py` cho `GET /api/v1/sales/orders` (lọc `status`, `payment_status`, `OVERDUE`) và `GET /api/v1/sales/orders/{order_code}` (trả `assignment`, `financial`, `milestones`) theo `specs/019-order-tracking-updates/contracts/sales-order-tracking-contract.yaml`.
- [X] T007 [P] [US1] Viết integration test SSR US1 trong `tests/integration/test_sales_order_tracking_workflow.py` xác minh đồng bộ `TRN-02`/`TRN-03`/`TRN-05` lên màn hình `/sales/orders` và `/sales/orders/{order_code}` (trạng thái chung vs vận hành, biển số xe, tài xế, sự cố, mốc thực tế, công nợ & quá hạn).

### Implementation for User Story 1

- [X] T008 [US1] Triển khai bộ tổng hợp đọc sống `_derive_live_tracking` (trạng thái chung SRS 4.2, `OrderAssignmentSummary`, `OrderMilestoneItem`), `_compute_financial_summary` (`BR-13` & SRS 4.3 `payment_status`/`is_payment_overdue`), cập nhật `_to_summary` / `_to_detail` và mở rộng lọc `payment_status`/`OVERDUE` trong `list_orders` của `src/services/service_order_service.py`.
- [X] T009 [P] [US1] Bổ sung tham số query `payment_status` vào `GET /api/v1/sales/orders` trong `src/api/v1/sales_orders.py` theo `specs/019-order-tracking-updates/contracts/sales-order-tracking-contract.yaml`.
- [X] T010 [US1] Bổ sung lọc `payment_status` vào `GET /sales/orders` trong `src/web/sales_orders.py`, thêm cột thanh toán/phân công & bộ lọc `OVERDUE`/`UNPAID` vào `src/templates/sales/orders/list.html`, và nâng cấp `src/templates/sales/orders/detail.html` hiển thị 4 khối rõ ràng (Trạng thái chung vs chi tiết & Phân công xe/tài xế/kho, Bảng công nợ `BR-13` + cảnh báo quá hạn, Dòng thời gian mốc thực tế/sự cố, và Nhật ký liên hệ/kiểm toán).

**Checkpoint**: User Story 1 (MVP) hoạt động độc lập, đồng bộ trực tiếp dữ liệu từ `TRN`/`RNT`/`WHS` và hiển thị đầy đủ công nợ `BR-13`.

---

## Phase 4: User Story 2 - Cập nhật ghi chú liên hệ chăm sóc khách hàng và kiểm soát xung đột đồng thời (Priority: P1)

**Goal**: Cho phép `SAL` cập nhật ghi chú liên hệ (`contact_notes`) và ghi nhận lịch sử trao đổi bất biến (`TPL-SAL-002` / `BR-17`) với khóa phiên bản lạc quan (`409 Conflict`, giữ nguyên dữ liệu form khi lỗi/xung đột).

**Independent Test**: `SAL` cập nhật ghi chú liên hệ -> lưu thành công, tăng `version`, thêm bản ghi `ServiceOrderContactNote` và `ServiceOrderAuditLog` (`CONTACT_NOTE_UPDATED`); gửi tiếp yêu cầu dùng `version` cũ -> nhận HTTP `409 Conflict`, dữ liệu mới nhất không bị ghi đè âm thầm và form SSR giữ nguyên nội dung vừa nhập.

### Tests for User Story 2 ⚠️

> **NOTE: Mở rộng test fail cho US2 trước khi triển khai cập nhật liên hệ & locking.**

- [X] T011 [P] [US2] Bổ sung unit test US2 trong `tests/unit/test_order_tracking_service.py` kiểm chứng `update_contact_notes` (tạo lịch sử `ServiceOrderContactNote` kèm `previous_note_snapshot` & `ServiceOrderAuditLog` `BR-17`, làm sạch `NFR-12`, chặn `actual_contact_at` ở tương lai SRS 5, tăng `version`, và ném `ConcurrencyConflictError` khi `version` cũ hoặc đồng thời cập nhật).
- [X] T012 [P] [US2] Bổ sung contract test US2 trong `tests/contract/test_sales_order_tracking_api.py` kiểm chứng `PUT /api/v1/sales/orders/{order_code}/contact-notes` trả `200`, `400` validation và `409 Conflict` khi dùng `version` cũ.
- [X] T013 [P] [US2] Bổ sung integration test SSR US2 trong `tests/integration/test_sales_order_tracking_workflow.py` cho luồng `POST /sales/orders/{order_code}/contact-notes` thành công -> kiểm tra lịch sử hiển thị, và trường hợp xung đột `409` vẫn giữ nguyên nội dung vừa nhập trên `detail.html`.

### Implementation for User Story 2

- [X] T014 [US2] Triển khai `ServiceOrderService.update_contact_notes` trong `src/services/service_order_service.py` (kiểm tra `SAL` RBAC, làm sạch `NFR-12`, kiểm tra `actual_contact_at <= now + 60s`, cập nhật `ServiceOrder` với `update_contact_with_version_lock`, lưu `ServiceOrderContactNote` & `ServiceOrderAuditLog(CONTACT_NOTE_UPDATED)` nguyên tử trong 1 transaction).
- [X] T015 [P] [US2] Triển khai endpoint `PUT /api/v1/sales/orders/{order_code}/contact-notes` trong `src/api/v1/sales_orders.py` theo `specs/019-order-tracking-updates/contracts/sales-order-tracking-contract.yaml`.
- [X] T016 [US2] Triển khai route SSR `POST /sales/orders/{order_code}/contact-notes` trong `src/web/sales_orders.py` (xử lý `303` redirect, trả `400`/`409` giữ nguyên dữ liệu form đã nhập) và bổ sung biểu mẫu + bảng **Nhật Ký Liên Hệ & Phối Hợp (TPL-SAL-002)** vào `src/templates/sales/orders/detail.html`.

**Checkpoint**: User Story 2 cho phép `SAL` phối hợp trao đổi minh bạch trên đơn và chống ghi đè âm thầm (`409`).

---

## Phase 5: User Story 3 - Chặn tự ý sửa giá chốt/trạng thái vận hành/khoản thu, hướng dẫn đổi lịch/phạm vi theo chính sách và bảo mật truy cập (Priority: P1)

**Goal**: Chặn tuyệt đối tại backend mọi hành vi `SAL` tự sửa trạng thái vận hành, phân công xe/tài xế, giá chốt hoặc khoản thu; hiển thị hướng dẫn chính sách `POL-SAL-002` + liên kết tạo yêu cầu mới; áp dụng RBAC `MGR` chỉ đọc (`NFR-01`) và bảo đảm `PUB-04` không rò rỉ ghi chú liên hệ hay dữ liệu nội bộ (`BR-18`).

**Independent Test**: Gửi trực tiếp request `PUT/POST contact-notes` kèm `locked_amount_vnd`, `status`, `operational_status` hoặc `collected_amount_vnd` -> trả `400` và không đổi dữ liệu; `MGR` không thấy form cập nhật trên UI và bị chặn `403` khi POST/PUT; `ADM`/`DSP`/chưa đăng nhập bị chặn (`NFR-01`); `PUB-04` không chứa `contact_notes` hay công nợ (`BR-18`).

### Tests for User Story 3 ⚠️

> **NOTE: Mở rộng test fail cho US3 trước khi khóa các bảo vệ chính sách & RBAC.**

- [X] T017 [P] [US3] Bổ sung unit test & contract test US3 trong `tests/unit/test_order_tracking_service.py` và `tests/contract/test_sales_order_tracking_api.py` kiểm chứng từ chối `400` khi gửi trường bị cấm (`status`, `operational_status`, `locked_amount_vnd`, `payment_due_date`, `scope_summary`, `assigned_truck_id`, `collected_amount_vnd`), từ chối `403` cho `MGR`/`DSP`/`ADM` và `401` khi chưa đăng nhập trên endpoint `PUT contact-notes`.
- [X] T018 [P] [US3] Bổ sung integration test SSR US3 trong `tests/integration/test_sales_order_tracking_workflow.py` xác minh UI chỉ đọc đối với `MGR` (ẩn biểu mẫu sửa ghi chú, POST trả `403`), vùng hướng dẫn `POL-SAL-002` + link tạo yêu cầu mới liên kết khi đổi phạm vi/giá, chặn sửa trường cấm khi POST form SSR (`400`), và kiểm tra `PUB-04` (`POST /api/v1/public/lookup`) hoàn toàn không lộ `contact_notes` hay công nợ (`BR-18`).

### Implementation for User Story 3

- [X] T019 [US3] Hoàn thiện cơ chế phát hiện và từ chối tường minh mọi tham số cấm (`status`, `operational_status`, `locked_amount_vnd`, `payment_due_date`, `scope_summary`, `conditions`, `assigned_truck_id`, `assigned_driver_id`, `collected_amount_vnd`, `approved_surcharges_vnd`, `service_type`, `lines`) tại `ServiceOrderService` (`src/services/service_order_service.py`), Pydantic/API (`src/api/v1/sales_orders.py`) và SSR form inspection (`src/web/sales_orders.py`), đồng thời kiểm tra lại `src/services/progress_lookup_service.py` bảo đảm `BR-18`.
- [X] T020 [US3] Hoàn thiện thẻ chính sách thay đổi `POL-SAL-002` trong `src/templates/sales/orders/detail.html` (hiển thị phân quyền đổi lịch/xe cho `DSP` trước vận hành, thông báo khóa sửa phạm vi/loại dịch vụ/giá chốt và liên kết `/sales/requests/create?linked_from_request_id=...` khi cần tạo yêu cầu mới liên kết, đồng thời ẩn mọi form ghi với `MGR`).

**Checkpoint**: Toàn bộ 3 User Stories (`US1`, `US2`, `US3`) hoạt động hoàn chỉnh, đạt chuẩn `SAL-07`, `POL-SAL-002`, `TPL-SAL-002`, `BR-13`, `BR-16`, `BR-17`, `BR-18`, `NFR-01`, `NFR-06`, `NFR-12`.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Kiểm chứng hồi quy toàn hệ thống, làm sạch mã nguồn, kiểm tra OpenAPI và cập nhật đồ thị kiến thức.

- [X] T021 Chạy kiểm thử chuyên biệt `pytest tests/unit/test_order_tracking_service.py tests/contract/test_sales_order_tracking_api.py tests/integration/test_sales_order_tracking_workflow.py -v` và toàn bộ hồi quy `pytest tests/ -q`, kiểm tra không còn `print()` trong `src/`, và chạy smoke test `/openapi.json` cho route mới `PUT /api/v1/sales/orders/{order_code}/contact-notes`.
- [X] T022 Kiểm tra đối chiếu toàn bộ kịch bản trong [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/019-order-tracking-updates/quickstart.md) và đánh dấu `[X]` hoàn tất trong `specs/019-order-tracking-updates/tasks.md`.
- [X] T023 Chạy `graphify update .` để cập nhật đồ thị kiến thức trong `graphify-out/`.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Bắt đầu ngay — xác minh baseline `SAL-06` và chuẩn bị migration SQLite.
- **Phase 2 (Foundational)**: Phụ thuộc Phase 1 — **CHẶN** toàn bộ User Stories cho đến khi xong `T002`–`T004`.
- **Phase 3 (US1 - MVP)**: Phụ thuộc Phase 2 (`T002`, `T003`, `T004`).
- **Phase 4 (US2)**: Mở rộng trên nền service/endpoints từ Phase 2 & Phase 3.
- **Phase 5 (US3)**: Có thể hoàn tất song song phần guard & template sau US2.
- **Phase 6 (Polish)**: Chạy sau khi hoàn tất cả 3 User Stories.

### Within Each User Story

- Viết test fail trước (`T005`–`T007`, `T011`–`T013`, `T017`–`T018`).
- Service/Repository trước API & SSR Router.
- Router & Template đồng bộ giữ lại dữ liệu khi `400`/`409` và ẩn nút ghi đối với `MGR`.

### Parallel Opportunities

- Phase 2: `T002` và `T003` chạy song song hoàn toàn (khác tệp models & schemas).
- Phase 3: Tests `T005`, `T006`, `T007` chạy song song; `T009` song song phần chuẩn bị template.
- Phase 4: Tests `T011`, `T012`, `T013` chạy song song; `T015` (API) song song chuẩn bị route SSR.
- Phase 5: Tests `T017`, `T018` chạy song song.

---

## Parallel Example: Foundational & User Story 1

```bash
# Phase 2 parallel tasks:
Task: "T002 Extend ServiceOrder & add ServiceOrderContactNote in src/models/service_order.py"
Task: "T003 Add tracking, financial & contact note schemas in src/schemas/service_order.py"

# User Story 1 parallel tests:
Task: "T005 Unit tests in tests/unit/test_order_tracking_service.py"
Task: "T006 Contract tests in tests/contract/test_sales_order_tracking_api.py"
Task: "T007 Integration tests in tests/integration/test_sales_order_tracking_workflow.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Hoàn tất Phase 1 + Phase 2 (`T001`–`T004`).
2. Triển khai trọn vẹn Phase 3 (`US1`: `T005`–`T010`) để theo dõi đầy đủ trạng thái sống, phân công xe/tài xế, mốc thực tế và công nợ `BR-13`.
3. Tiếp tục Phase 4 (`US2`: cập nhật ghi chú liên hệ bất biến + `409 Conflict` version lock) và Phase 5 (`US3`: chặn sửa trường cấm, chính sách `POL-SAL-002`, RBAC `NFR-01`, cách ly `BR-18`).
4. Kết thúc bằng Phase 6 (`T021`–`T023`) để kiểm chứng hồi quy toàn hệ thống và cập nhật `graphify`.
