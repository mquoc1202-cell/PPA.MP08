---

description: "Task list for SAL-06 Service Order Creation from Confirmed Quotes"
---

# Tasks: Xác Nhận Báo Giá và Tạo Đơn Dịch Vụ (SAL-06)

**Input**: Design documents from `/specs/018-service-order-creation/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/018-service-order-creation/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/018-service-order-creation/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/018-service-order-creation/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/018-service-order-creation/data-model.md), [sales-orders-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/018-service-order-creation/contracts/sales-orders-contract.yaml), [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/018-service-order-creation/quickstart.md)

**Tests**: Bắt buộc theo Hiến pháp dự án (TDD — viết unit, contract API và integration SSR tests fail trước khi hoàn thiện từng User Story).

**Organization**: Tổ chức theo User Story (`US1`–`US3`) từ `spec.md` để có thể triển khai và kiểm thử độc lập từng phần.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác tệp, không phụ thuộc tác vụ chưa hoàn tất)
- **[Story]**: Nhãn User Story tương ứng (`[US1]`, `[US2]`, `[US3]`; không gắn ở Setup, Foundational, Polish)
- Mọi tác vụ đều ghi rõ đường dẫn tệp và trích dẫn tường minh `[data-model.md](file:///d:/PPA.MP08_GROUP3/specs/018-service-order-creation/data-model.md)` với từng `Entity.field` có ràng buộc.

## Phase 1: Setup (Kiểm Tra Baseline & Điểm Tích Hợp Hiện Hữu)

**Purpose**: Kiểm chứng baseline `SAL-05` và cấu trúc tích hợp `Trip`, `OrderCustomerSnapshot`, `QuoteService` trước khi mở rộng schema mới.

- [X] T001 Chạy baseline test SAL-05 (`pytest tests/unit/test_quote_versioning_feedback.py tests/contract/test_sales_quote_feedback_api.py tests/integration/test_sales_quote_feedback_workflow.py -q`) và xác minh cấu hình upload/lưu trữ hiện hữu trong `src/core/config.py` cùng các model tích hợp `src/models/trip.py` và `src/models/order_snapshot.py`.

---

## Phase 2: Foundational (Models Vận Hành/Đơn Hàng, Schemas & Repository Nền Tảng)

**Purpose**: Khởi tạo toàn bộ bảng SQLAlchemy, DTO Pydantic và tầng Repository nền tảng trước khi triển khai các User Story.

**⚠️ CRITICAL**: Hoàn tất Phase 2 trước khi bắt đầu User Story Phases.

- [X] T002 [P] Tạo model `RentalRecord` trong `src/models/rental_record.py` theo [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/018-service-order-creation/data-model.md) cho `RentalRecord.rental_code`, `RentalRecord.customer_id`, `RentalRecord.status`, `RentalRecord.desired_vehicle_type`, `RentalRecord.expected_start_time`, `RentalRecord.expected_end_time`, `RentalRecord.rental_purpose`, `RentalRecord.recipient_name`, `RentalRecord.recipient_phone`, `RentalRecord.assigned_truck_id`, `RentalRecord.created_at`, `RentalRecord.updated_at`.
- [X] T003 [P] Tạo models `WarehouseLot` và `WarehouseLotLine` trong `src/models/warehouse_lot.py` theo [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/018-service-order-creation/data-model.md) cho `WarehouseLot.lot_code`, `WarehouseLot.customer_id`, `WarehouseLot.status`, `WarehouseLot.cargo_description`, `WarehouseLot.expected_inbound_time`, `WarehouseLot.expected_outbound_time`, `WarehouseLot.contact_name`, `WarehouseLot.contact_phone`, `WarehouseLot.created_at`, `WarehouseLot.updated_at`, `WarehouseLotLine.warehouse_lot_id`, `WarehouseLotLine.item_description`, `WarehouseLotLine.counting_unit`, `WarehouseLotLine.planned_quantity`, `WarehouseLotLine.current_stock_quantity`.
- [X] T004 [P] Tạo models `ServiceOrder`, `ServiceOrderLine` và `ServiceOrderAuditLog` trong `src/models/service_order.py` theo [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/018-service-order-creation/data-model.md) cho `ServiceOrder.order_code`, `ServiceOrder.service_request_id`, `ServiceOrder.quote_id`, `ServiceOrder.customer_id`, `ServiceOrder.customer_snapshot_id`, `ServiceOrder.service_type`, `ServiceOrder.status`, `ServiceOrder.operational_status`, `ServiceOrder.locked_quote_code`, `ServiceOrder.locked_quote_version`, `ServiceOrder.locked_amount_vnd`, `ServiceOrder.scope_summary`, `ServiceOrder.committed_schedule_summary`, `ServiceOrder.conditions`, `ServiceOrder.service_snapshot_json`, `ServiceOrder.payment_due_date`, `ServiceOrder.linked_trip_id`, `ServiceOrder.linked_rental_id`, `ServiceOrder.linked_warehouse_lot_id`, `ServiceOrder.confirmed_by_user_id`, `ServiceOrder.confirmed_by_username`, `ServiceOrder.confirmed_at`, `ServiceOrder.version`, `ServiceOrderLine.service_order_id`, `ServiceOrderLine.line_order`, `ServiceOrderLine.description`, `ServiceOrderLine.unit`, `ServiceOrderLine.quantity`, `ServiceOrderLine.unit_price_vnd`, `ServiceOrderLine.line_amount_vnd`, `ServiceOrderLine.notes`, `ServiceOrderAuditLog.service_order_id`, `ServiceOrderAuditLog.action`, `ServiceOrderAuditLog.previous_status`, `ServiceOrderAuditLog.new_status`, `ServiceOrderAuditLog.actor_user_id`, `ServiceOrderAuditLog.actor_username`, `ServiceOrderAuditLog.reason`, `ServiceOrderAuditLog.change_summary`, `ServiceOrderAuditLog.created_at`.
- [X] T005 Export `ServiceOrder`, `ServiceOrderStatus`, `ServiceOrderLine`, `ServiceOrderAuditLog`, `RentalRecord`, `WarehouseLot` và `WarehouseLotLine` trong `src/models/__init__.py` (phụ thuộc T002, T003, T004).
- [X] T006 [P] Tạo schemas `ConfirmQuoteOrderRequest`, `ServiceOrderLineItem`, `ServiceOrderSummaryItem`, `ServiceOrderDetail` trong `src/schemas/service_order.py` theo [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/018-service-order-creation/data-model.md) cho `ConfirmQuoteOrderRequest.payment_due_date`, `ConfirmQuoteOrderRequest.committed_schedule_summary`, `ConfirmQuoteOrderRequest.contact_channel`, `ConfirmQuoteOrderRequest.actual_feedback_at`, `ConfirmQuoteOrderRequest.feedback_content`, `ConfirmQuoteOrderRequest.quote_version`, `ConfirmQuoteOrderRequest.shipper_name`, `ConfirmQuoteOrderRequest.shipper_phone`, `ConfirmQuoteOrderRequest.consignee_name`, `ConfirmQuoteOrderRequest.consignee_phone`, đồng thời bổ sung `QuoteDetail.can_confirm_order` và `QuoteDetail.order_code` trong `src/schemas/quote.py`.
- [X] T007 Tạo `ServiceOrderRepository` trong `src/repositories/service_order_repo.py` cung cấp sinh mã duy nhất `ORD-`/`RNT-`/`LOT-`, truy vấn `get_by_order_code`, `get_by_request_id`, `list_paginated`, thêm đối tượng trong cùng session (`add_order`, `add_snapshot`, `add_rental_record`, `add_warehouse_lot`, `add_trip`, `add_audit_log`) và khóa phiên bản (`Quote` / `ServiceRequest`) không tự `commit()` trung gian (phụ thuộc T005).

**Checkpoint**: Foundation ready — mô hình dữ liệu, DTO và tầng truy cập DB sẵn sàng cho các User Story.

---

## Phase 3: User Story 1 - Xác nhận báo giá và tạo đơn dịch vụ CONFIRMED nhất quán cho cả 3 loại dịch vụ (Priority: P1) 🎯 MVP

**Goal**: Cho phép `SAL` xác nhận báo giá `SENT` còn hiệu lực (kèm bằng chứng `NFR-07`) hoặc báo giá đã `ACCEPTED` từ `SAL-05` để trong 1 giao dịch nguyên tử (`NFR-05`) tạo duy nhất 1 `ServiceOrder` `CONFIRMED`, khóa bản chụp khách hàng (`SAL-01` / `BR-16`) và dòng phí, chuyển `ServiceRequest` sang `CONFIRMED`, đồng thời khởi tạo đúng bản ghi vận hành (`Trip` `UNASSIGNED`, `RentalRecord` `UNASSIGNED`, hoặc `WarehouseLot` `WAITING_RECEIPT` kèm `WarehouseLotLine`).

**Independent Test**: Tạo 3 yêu cầu (`FREIGHT`, `RENTAL`, `WAREHOUSE`) có khách `ACTIVE` và báo giá `SENT` còn hạn (hoặc `ACCEPTED` chưa tạo đơn), thực hiện xác nhận qua API và SSR -> `Quote` ở trạng thái `ACCEPTED`, `ServiceRequest` sang `CONFIRMED`, tạo 1 `ServiceOrder` `CONFIRMED` kèm đúng bản ghi vận hành ban đầu tương ứng, và sửa hồ sơ khách hàng sau đó không làm biến đổi bản chụp trên đơn (`BR-16`).

### Tests for User Story 1 ⚠️

> **NOTE: Viết các test fail cho US1 trước khi hoàn tất phần cài đặt nghiệp vụ US1.**

- [X] T008 [P] [US1] Viết unit test khởi tạo luồng US1 trong `tests/unit/test_service_order_service.py` kiểm chứng xác nhận từ `SENT` kèm bằng chứng và từ `ACCEPTED` cho cả 3 dịch vụ (`FREIGHT` -> `Trip UNASSIGNED`, `RENTAL` -> `RentalRecord UNASSIGNED`, `WAREHOUSE` -> `WarehouseLot WAITING_RECEIPT` + `WarehouseLotLine` `BR-10`), `ServiceRequest` sang `CONFIRMED`, ghi `ServiceOrderAuditLog` (`BR-17`) và bất biến bản chụp khách hàng (`BR-16`).
- [X] T009 [P] [US1] Viết contract test luồng US1 trong `tests/contract/test_sales_orders_api.py` cho endpoint `POST /api/v1/sales/quotes/{quote_code}/confirm-order` (`multipart/form-data`) theo `specs/018-service-order-creation/contracts/sales-orders-contract.yaml`.
- [X] T010 [P] [US1] Viết integration test SSR luồng US1 trong `tests/integration/test_sales_orders_workflow.py` cho luồng mở từ chi tiết báo giá -> màn hình xác nhận `/sales/quotes/{quote_code}/confirm-order` -> tạo đơn `FREIGHT`/`RENTAL`/`WAREHOUSE` và kiểm tra bất biến bản chụp sau khi sửa khách hàng.

### Implementation for User Story 1

- [X] T011 [US1] Triển khai `ServiceOrderService.confirm_quote_and_create_order` và `_to_detail` trong `src/services/service_order_service.py` (hỗ trợ cả hai lộ trình `SENT` kèm bằng chứng `NFR-07` và `ACCEPTED` từ `SAL-05`, tạo inline `OrderCustomerSnapshot`, khóa `ServiceOrderLine` & `service_snapshot_json`, khởi tạo `Trip` `UNASSIGNED` / `RentalRecord` `UNASSIGNED` / `WarehouseLot` & `WarehouseLotLine` `WAITING_RECEIPT`, chuyển `ServiceRequest -> CONFIRMED` gắn `order_code` & `linked_trip_id`, ghi `ServiceOrderAuditLog`, chỉ `commit()` một lần ở cuối).
- [X] T012 [P] [US1] Cập nhật `QuoteService._to_detail` trong `src/services/quote_service.py` để điền chính xác `QuoteDetail.can_confirm_order` và `QuoteDetail.order_code` từ `ServiceRequest`/`ServiceOrder` theo [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/018-service-order-creation/data-model.md).
- [X] T013 [US1] Tạo API router `src/api/v1/sales_orders.py` triển khai `POST /api/v1/sales/quotes/{quote_code}/confirm-order` (`201 Created` / `ApiResponse[ServiceOrderDetail]`) theo `specs/018-service-order-creation/contracts/sales-orders-contract.yaml` và gắn vào `src/api/v1/api_router.py`.
- [X] T014 [US1] Tạo SSR router `src/web/sales_orders.py` cho `GET`/`POST /sales/quotes/{quote_code}/confirm-order`, gắn router vào `src/main.py` và `tests/conftest.py`, tạo biểu mẫu xác nhận `src/templates/sales/orders/confirm.html`, và bổ sung nút **Xác Nhận & Tạo Đơn Dịch Vụ** / liên kết đơn đã tạo trong `src/templates/sales/quotes/detail.html`.

**Checkpoint**: User Story 1 (MVP) hoạt động độc lập cho cả 3 loại dịch vụ trên cả API lẫn SSR.

---

## Phase 4: User Story 2 - Chống trùng đơn khi gửi lại hoặc đồng thời xác nhận (`BR-05`) và kiểm soát điều kiện bắt buộc (Priority: P1)

**Goal**: Đảm bảo 100% tính nguyên tử (`NFR-05`) khi thiếu điều kiện hoặc lỗi khởi tạo (hoàn nguyên sạch toàn bộ thay đổi và tệp bằng chứng), đồng thời thực thi chặt `BR-05` mỗi yêu cầu tối đa 1 đơn khi gửi lại hoặc hai `SAL` xác nhận đồng thời.

**Independent Test**: Thử xác nhận khi khách `INACTIVE`, báo giá `DRAFT`/`SUPERSEDED`/`EXPIRED`, `payment_due_date` quá khứ, thiếu shipper/consignee (`FREIGHT`) hoặc thiếu dòng kho `BR-10` -> bị từ chối `400`, báo giá vẫn giữ nguyên `SENT`; gửi lại cùng yêu cầu -> trả về đơn cũ không tạo đơn thứ 2; chạy xác nhận cạnh tranh -> chỉ tạo đúng 1 đơn trong DB.

### Tests for User Story 2 ⚠️

> **NOTE: Mở rộng test fail cho US2 trước khi siết chặt logic xử lý cạnh tranh và rollback.**

- [X] T015 [P] [US2] Bổ sung unit test trong `tests/unit/test_service_order_service.py` cho các trường hợp rollback toàn phần `NFR-05` (khách `INACTIVE`, `payment_due_date` quá khứ, báo giá `EXPIRED`/`DRAFT`/`SUPERSEDED`/`REJECTED`, thiếu thông tin giao nhận/thuê/kho `BR-10`, mô phỏng lỗi ở bước tạo bản ghi vận hành và kiểm tra tệp bằng chứng được dọn sạch), gửi lại idempotent replay và xác nhận đồng thời `BR-05`.
- [X] T016 [P] [US2] Bổ sung contract test trong `tests/contract/test_sales_orders_api.py` kiểm chứng `400` validation/rollback toàn phần, `200` với `idempotent_replay=True` khi gửi lặp trên cùng yêu cầu/báo giá, và `409 Conflict` khi xung đột phiên bản/cạnh tranh.
- [X] T017 [P] [US2] Bổ sung integration test SSR trong `tests/integration/test_sales_orders_workflow.py` kiểm chứng giữ nguyên dữ liệu đã nhập khi `confirm.html` trả về `400` và hai lần submit liên tiếp không tạo 2 đơn.

### Implementation for User Story 2

- [X] T018 [US2] Hoàn thiện lớp kiểm tra điều kiện tiên quyết, làm sạch văn bản `NFR-12`, hoàn nguyên tệp bằng chứng khi transaction thất bại (`NFR-05`), và cơ chế idempotency + bắt `IntegrityError`/`version` lock (`BR-05`) trong `src/services/service_order_service.py`.
- [X] T019 [US2] Hoàn thiện ánh xạ HTTP `200` (idempotent replay) / `400` / `409` trong `src/api/v1/sales_orders.py` và xử lý trả lại biểu mẫu HTTP `400` / `409` giữ nguyên toàn bộ giá trị đã nhập + cảnh báo lỗi rõ trường trong `src/web/sales_orders.py` và `src/templates/sales/orders/confirm.html`.

**Checkpoint**: User Story 2 bảo đảm không thể tạo đơn đôi (`BR-05`) và không bao giờ chốt dở dang (`NFR-05`).

---

## Phase 5: User Story 3 - Danh sách đơn dịch vụ, phân quyền (`NFR-01`) và tra cứu tiến độ công khai `PUB-04` (`BR-18`) (Priority: P1)

**Goal**: Cung cấp danh sách tìm kiếm/lọc/phân trang và chi tiết đơn dịch vụ (`status` tách biệt khỏi `operational_status` per SRS 4.2), siết chặt RBAC tại backend (`SAL` tạo/xem, `MGR` chỉ đọc, chặn vai trò khác per `NFR-01`), và đảm bảo tra cứu công khai `PUB-04` theo `ORD-...` không rò rỉ giá chốt hay ngày đến hạn (`BR-18`).

**Independent Test**: `SAL` và `MGR` xem danh sách `/sales/orders` lọc theo loại dịch vụ/trạng thái/từ khóa và chi tiết `/sales/orders/{order_code}`; `MGR`, `DSP`, `WHS`, `FIN`, `ADM` và người chưa đăng nhập bị từ chối khi xác nhận tạo đơn (`NFR-01`); tra cứu `POST /lookup` bằng `order_code` (`ORD-...`) và token công khai hiển thị `CONFIRMED` nhưng không có `locked_amount_vnd`, dòng phí, `payment_due_date` hay bằng chứng (`BR-18`).

### Tests for User Story 3 ⚠️

> **NOTE: Mở rộng test fail cho US3 trước khi hoàn thiện endpoint danh sách/chi tiết & RBAC.**

- [X] T020 [P] [US3] Bổ sung contract test trong `tests/contract/test_sales_orders_api.py` cho `GET /api/v1/sales/orders`, `GET /api/v1/sales/orders/{order_code}` (`404`, lọc/phân trang `NFR-06`) và ma trận RBAC (`401` chưa đăng nhập, `MGR` `200` đọc vs `403` tạo đơn, `DSP`/`ADM`/`WHS`/`FIN` `403`).
- [X] T021 [P] [US3] Bổ sung integration test trong `tests/integration/test_sales_orders_workflow.py` cho SSR `/sales/orders` và `/sales/orders/{order_code}`, giao diện chỉ đọc `MGR` (ẩn nút xác nhận), từ chối vai trò trái quyền (`403`) và tra cứu `PUB-04` (`POST /lookup`) bằng mã `ORD-...` xác minh 0 rò rỉ dữ liệu thương mại/hạn thu (`BR-18`).

### Implementation for User Story 3

- [X] T022 [US3] Bổ sung `list_orders` (lọc `service_type`, `status`, `search`, phân trang `NFR-06`) và `get_order_detail` kèm kiểm tra phân quyền nghiêm ngặt ở tầng service (`NFR-01`) trong `src/services/service_order_service.py`, đồng thời xác minh `src/services/progress_lookup_service.py` tương thích `ORD-...` và không lộ thông tin tài chính (`BR-18`).
- [X] T023 [P] [US3] Bổ sung endpoints `GET /api/v1/sales/orders` và `GET /api/v1/sales/orders/{order_code}` theo `specs/018-service-order-creation/contracts/sales-orders-contract.yaml` trong `src/api/v1/sales_orders.py`.
- [X] T024 [US3] Bổ sung SSR routes `GET /sales/orders` và `GET /sales/orders/{order_code}` trong `src/web/sales_orders.py`, tạo templates `src/templates/sales/orders/list.html` và `src/templates/sales/orders/detail.html` (BMW 0px Design DNA, `thead.table-light`, hiển thị tách biệt `status` và `operational_status`, bản chụp khách/dòng phí bất biến và liên kết bản ghi vận hành), và gắn mục menu **Đơn Dịch Vụ** cho `SAL` & `MGR` trong `src/templates/base.html`.

**Checkpoint**: Toàn bộ 3 User Stories (`US1`, `US2`, `US3`) hoạt động hoàn chỉnh, đạt chuẩn `BR-05`, `BR-16`, `BR-17`, `BR-18`, `NFR-01`, `NFR-05`, `NFR-06`, `NFR-07`, `NFR-12`.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Kiểm chứng hồi quy toàn hệ thống, làm sạch mã nguồn, xác minh giao diện/API và cập nhật đồ thị kiến thức.

- [X] T025 Chạy kiểm thử chuyên biệt `pytest tests/unit/test_service_order_service.py tests/contract/test_sales_orders_api.py tests/integration/test_sales_orders_workflow.py -v` và toàn bộ hồi quy `pytest tests/ -q`, kiểm tra không còn `print()` trong `src/`, và chạy smoke test `/openapi.json` cho các route `SAL-06`.
- [X] T026 Kiểm tra đối chiếu toàn bộ kịch bản trong [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/018-service-order-creation/quickstart.md) và đánh dấu `[X]` hoàn tất trong `specs/018-service-order-creation/tasks.md`.
- [X] T027 Chạy `graphify update .` để cập nhật đồ thị kiến thức trong `graphify-out/`.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Bắt đầu ngay — xác minh baseline `SAL-05`.
- **Phase 2 (Foundational)**: Phụ thuộc Phase 1 — **CHẶN** toàn bộ User Stories cho đến khi xong `T002`–`T007`.
- **Phase 3 (US1 - MVP)**: Phụ thuộc Phase 2 (`T005`, `T006`, `T007`).
- **Phase 4 (US2)**: Phụ thuộc lõi `ServiceOrderService` và endpoints ở US1 (`T011`, `T013`, `T014`) để siết chặt rollback, concurrency và idempotency.
- **Phase 5 (US3)**: Có thể triển khai service/repository song song sau Phase 2 và gắn vào `sales_orders.py` cùng `base.html` sau khi router cơ bản đã dựng ở US1.
- **Phase 6 (Polish)**: Chạy sau khi hoàn tất cả 3 User Stories.

### Within Each User Story

- Viết test fail trước (`T008`–`T010`, `T015`–`T017`, `T020`–`T021`).
- Service/Repository trước API & SSR Router.
- Router & Template đồng bộ bảo toàn dữ liệu khi lỗi (`400`/`409`) và ẩn nút ghi với vai trò `MGR`.

### Parallel Opportunities

- Phase 2: `T002`, `T003`, `T004`, `T006` chạy song song hoàn toàn (khác tệp models & schemas).
- Phase 3: Tests `T008`, `T009`, `T010` chạy song song; `T012` (`quote_service.py`) song song với phần chuẩn bị router.
- Phase 4: Tests `T015`, `T016`, `T017` chạy song song.
- Phase 5: Tests `T020`, `T021` chạy song song; `T023` (API read endpoints) có thể viết song song với phần chuẩn bị template.

---

## Parallel Example: Foundational & User Story 1

```bash
# Phase 2 parallel models & schemas:
Task: "T002 Create RentalRecord model in src/models/rental_record.py"
Task: "T003 Create WarehouseLot & WarehouseLotLine models in src/models/warehouse_lot.py"
Task: "T004 Create ServiceOrder, ServiceOrderLine & ServiceOrderAuditLog models in src/models/service_order.py"
Task: "T006 Create Pydantic schemas in src/schemas/service_order.py & src/schemas/quote.py"

# User Story 1 parallel tests:
Task: "T008 Unit tests in tests/unit/test_service_order_service.py"
Task: "T009 Contract tests in tests/contract/test_sales_orders_api.py"
Task: "T010 Integration tests in tests/integration/test_sales_orders_workflow.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Hoàn tất Phase 1 + Phase 2 (`T001`–`T007`).
2. Triển khai trọn vẹn Phase 3 (`US1`: `T008`–`T014`) và kiểm chứng pass test cho cả 3 dịch vụ `FREIGHT`, `RENTAL`, `WAREHOUSE`.
3. Tiếp tục Phase 4 (`US2`: chống trùng `BR-05`, rollback nguyên tử `NFR-05`) và Phase 5 (`US3`: danh sách, chi tiết, RBAC `NFR-01`, `PUB-04` `BR-18`).
4. Kết thúc bằng Phase 6 (`T025`–`T027`) để kiểm chứng hồi quy toàn hệ thống và cập nhật `graphify`.
