# Tasks: WHS-06 — Kết thúc dịch vụ kho (Warehouse Lot Completion)

**Input**: Design documents from `specs/032-warehouse-lot-completion/`

**Prerequisites**: [plan.md](./plan.md) · [spec.md](./spec.md) · [research.md](./research.md) · [data-model.md](./data-model.md) · [contracts/warehouse-completion-api.md](./contracts/warehouse-completion-api.md)

**Tests**: TDD theo Constitution Principle IV — viết test → RED → implement → GREEN.

**Organization**: Tasks nhóm theo user story để enable independent implementation và testing.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (file khác nhau, không có dependency)
- **[Story]**: User story tương ứng (US1, US2, US3)
- Đường dẫn tuyệt đối dùng trong code, relative trong docs

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Schema changes và Pydantic schemas — blocking prerequisites cho mọi user story.

- [X] T001 Thêm 5 trường completion vào `WarehouseLot` trong `src/models/warehouse_lot.py`: `completed_at` (DateTime nullable), `completed_by_user_id` (Integer FK users.id ON DELETE SET NULL nullable), `completed_by_username` (String(50) nullable), `completion_note` (String(1000) nullable), `completion_idempotency_key` (String(80) nullable, indexed) — theo `data-model.md` §1.1

- [X] T002 Thêm `WAREHOUSE_LOT_COMPLETED = "WAREHOUSE_LOT_COMPLETED"` vào enum `ServiceOrderAuditAction` và cập nhật `CheckConstraint ck_service_order_audit_action_valid` trong `src/models/service_order.py` — theo `data-model.md` §1.2

- [X] T003 [P] Thêm class `WarehouseLotLineStockItem`, `PendingSurchargeBlocker`, `WarehouseLotCompletionReadiness` vào `src/schemas/warehouse.py` — theo `data-model.md` §2.1

- [X] T004 [P] Thêm class `WarehouseLotCompleteRequest` với validators `must_be_confirmed`, `sanitize_note`, `validate_idempotency_key` vào `src/schemas/warehouse.py` — theo `data-model.md` §2.2; field `completion_note` max 1000 ký tự, XSS-sanitized via `_clean_safe_text()`; `idempotency_key` max 80 ký tự

- [X] T005 Mở rộng `WarehouseLotDetail` trong `src/schemas/warehouse.py` thêm 5 trường: `can_close_lot: bool = False`, `completed_at_display: Optional[str] = None`, `completed_by_username: Optional[str] = None`, `completion_note: Optional[str] = None`, `pending_surcharge_count: int = 0` — theo `data-model.md` §2.3

**Checkpoint**: Schema + models xong → toàn bộ import, mypy pass, không phá vỡ existing tests.

---

## Phase 2: Foundational (Repository Layer)

**Purpose**: Data access methods — blocking prerequisites trước khi service layer và UI có thể build.

⚠️ **CRITICAL**: Không có user story nào có thể implement trước khi phase này hoàn tất.

- [X] T006 Thêm `count_draft_by_lot(lot_id: int) -> int` và `list_draft_codes_by_lot(lot_id: int) -> List[str]` vào `WarehouseInboundRepository` trong `src/repositories/warehouse_inbound_repo.py` — query `WarehouseInboundReceipt.status == DRAFT`

- [X] T007 [P] Thêm `count_draft_by_lot(lot_id: int) -> int` và `list_draft_codes_by_lot(lot_id: int) -> List[str]` vào `WarehouseOutboundRepository` trong `src/repositories/warehouse_outbound_repo.py` — query `WarehouseOutboundReceipt.status == DRAFT`

- [X] T008 [P] Thêm `list_pending_adjustment_codes(warehouse_lot_id: int) -> List[str]` vào `WarehouseAdjustmentRepository` trong `src/repositories/warehouse_adjustment_repo.py` — reuse pattern của `count_pending_adjustments`, trả về `WarehouseAdjustmentReceipt.receipt_code` với `status == PENDING`

- [X] T009 Thêm 4 methods vào `WarehouseRepository` trong `src/repositories/warehouse_repo.py`:
  - `get_lot_by_idempotency_key(completion_idempotency_key: str) -> Optional[WarehouseLot]` — lookup idempotent replay
  - `get_completion_readiness_data(lot_id: int) -> dict` — aggregate: lines với stock > 0, DRAFT inbound codes, DRAFT outbound codes, PENDING adj codes (gọi inbound/outbound/adj repos)
  - `confirm_completion_with_version_lock(lot_id, expected_version, completion_values: dict) -> bool` — CAS UPDATE `WHERE id=lot_id AND version=expected_version AND status='IN_STORAGE'` → set `status=COMPLETED, version+1, completed_at, completed_by_*, completion_note, completion_idempotency_key`
  - `sync_order_completed_warehouse(service_order_id: int) -> bool` — UPDATE `service_orders SET status='COMPLETED' WHERE id=service_order_id AND status='IN_PROGRESS'`

- [X] T010 Thêm `add_service_order_audit_log(service_order_id, action, previous_status, new_status, actor_*, change_summary, created_at) -> ServiceOrderAuditLog` vào `WarehouseRepository` trong `src/repositories/warehouse_repo.py` — tạo `ServiceOrderAuditLog`, add vào session (pattern tương tự `add_audit_log` cho `WarehouseLotAuditLog`)

**Checkpoint**: pytest trên unit tests repo layer pass. Chạy `python -m pytest tests/unit/ -v` không có failure.

---

## Phase 3: User Story 1 — Kiểm tra & xác nhận kết thúc lô kho (Priority: P1) 🎯 MVP

**Goal**: WHS mở readiness checklist, xác nhận không còn đợt nhận hàng, và thực hiện đóng lô thành công → cả lô lẫn đơn chuyển `COMPLETED` atomically với audit trail BR-17.

**Independent Test**: Tạo lô `IN_STORAGE` + tất cả lines `stock=0` + không có DRAFT/PENDING → đóng → kiểm tra `lot.status=COMPLETED`, `order.status=COMPLETED`, `completed_at` set, 2 audit records tồn tại.

### Tests cho User Story 1

> **TDD: Viết tests TRƯỚC, đảm bảo RED trước khi implement**

- [X] T011 [P] [US1] Thêm unit tests WHS-06 happy path vào `tests/unit/test_warehouse_lot_service.py`:
  - `test_complete_lot_success` — tất cả điều kiện đủ, kiểm tra lot+order COMPLETED, audit logs ghi đúng
  - `test_complete_lot_br06_payment_irrelevant` — đơn UNPAID vẫn được đóng (BR-06)
  - `test_complete_lot_idempotent_replay_same_key` — cùng `idempotency_key` trả về nhất quán, không ghi audit thêm
  - `test_complete_lot_version_conflict` — `version` sai → `VersionConflictError`
  - `test_complete_lot_requires_confirmation` — `no_more_inbound_confirmed=False` → reject

- [X] T012 [P] [US1] Thêm contract tests WHS-06 vào `tests/contract/test_warehouse_lot_api.py`:
  - `test_get_completion_readiness_all_clear` — `GET /completion-readiness`, `can_complete=true`
  - `test_post_complete_lot_success` — `POST /complete`, status 200, `idempotent_replay=false`
  - `test_post_complete_lot_idempotent_replay` — gửi lại cùng key → 200, `idempotent_replay=true`
  - `test_post_complete_lot_version_conflict` — 409 khi version sai
  - `test_post_complete_lot_forbidden_non_whs` — MGR/SAL → 403

### Implementation cho User Story 1

- [X] T013 [US1] Thêm `get_completion_readiness(lot_code: str, actor_role: Optional[str]) -> WarehouseLotCompletionReadiness` vào `WarehouseService` trong `src/services/warehouse_service.py`:
  - Gọi `_assert_read_access(actor_role)` (WHS/MGR/SAL/DSP)
  - Load lot + order từ repo
  - Gọi `repo.get_completion_readiness_data(lot.id)`, `SurchargeService.count_pending_for_order(order.id)`
  - Build và return `WarehouseLotCompletionReadiness` với `can_complete`, `blocker_summary`, và các danh sách

- [X] T014 [US1] Thêm `complete_lot(lot_code, payload: WarehouseLotCompleteRequest, actor_user_id, actor_username, actor_role) -> WarehouseLotDetail` vào `WarehouseService` trong `src/services/warehouse_service.py`:
  - Guard: `_assert_whs_write(actor_role)` (chỉ WHS)
  - Idempotency check: `repo.get_lot_by_idempotency_key(payload.idempotency_key)` → replay nếu trùng
  - Validate `lot.status == IN_STORAGE`
  - Gọi `get_completion_readiness()` và raise `BusinessRuleViolationError` nếu `can_complete == False`
  - Atomic transaction (theo `data-model.md` §Atomic Transaction Pattern):
    1. `repo.confirm_completion_with_version_lock(lot.id, payload.version, completion_values)` — raise 409 nếu `False`
    2. `repo.sync_order_completed_warehouse(order.id)` nếu order tồn tại
    3. `repo.add_audit_log(action=LOT_COMPLETED, ...)` — `change_summary` ghi rõ xác nhận không còn đợt nhập
    4. `repo.add_service_order_audit_log(action=WAREHOUSE_LOT_COMPLETED, ...)` nếu order tồn tại
  - Return `_to_detail(fresh_lot, fresh_order, actor_role=actor_role, idempotent_replay=False)`

- [X] T015 [US1] Cập nhật `_to_detail()` trong `WarehouseService` (`src/services/warehouse_service.py`) để populate các trường WHS-06 mới của `WarehouseLotDetail`: `can_close_lot` (is_whs AND lot.status==IN_STORAGE), `completed_at_display` (via `_format_hcm()`), `completed_by_username`, `completion_note`, `pending_surcharge_count` (gọi `SurchargeService` hoặc `order_surcharge_repo`)

- [X] T016 [US1] Thêm 2 API endpoints vào `src/api/v1/warehouse.py`:
  - `GET /lots/{lot_code}/completion-readiness` → gọi `warehouse_service.get_completion_readiness(lot_code, actor_role)` → 200 `ApiResponse(data=readiness)`; 404/403 theo contract
  - `POST /lots/{lot_code}/complete` → parse `WarehouseLotCompleteRequest`, gọi `warehouse_service.complete_lot(...)` → 200 `ApiResponse(data=detail, meta={"idempotent_replay": bool})`; 400/403/409/422 theo contract `contracts/warehouse-completion-api.md`

- [X] T017 [US1] Thêm 2 SSR routes vào `src/web/warehouse.py`:
  - `GET /warehouse-lots/{lot_code}/close` → check WHS role (403 nếu không phải WHS), load `get_lot_detail` + `get_completion_readiness`, render `templates/warehouse/lot_close.html`
  - `POST /warehouse-lots/{lot_code}/close` → parse form (`version`, `no_more_inbound_confirmed`, `completion_note`, `idempotency_key`), gọi `complete_lot()`, redirect 303 `/warehouse-lots/{lot_code}` với flash success; nếu lỗi → re-render `lot_close.html` với `error_message` và giữ form values

- [X] T018 [US1] Tạo template `src/templates/warehouse/lot_close.html` kế thừa `base.html`:
  - Header Navy `#1a2129` hiển thị lot_code và trạng thái lô
  - Bảng checklist điều kiện đóng: mỗi row hiển thị icon `bi-check-circle-fill` (xanh `#22c55e`) nếu đạt, `bi-x-circle-fill` (đỏ `#dc2626`) nếu chưa đạt
  - Nếu có blockers: danh sách mã DRAFT/PENDING dạng `<ul>` với link xử lý (nếu có)
  - Form: `hidden input version`, checkbox `no_more_inbound_confirmed`, `textarea completion_note` (max 1000, placeholder), `hidden input idempotency_key` (UUID gen từ `uuid4()` JS/Python)
  - Submit button `btn btn-primary` với text "Kết thúc dịch vụ kho", disabled khi `can_complete=False`; 0px border-radius trên tất cả components
  - GSAP stagger entrance cho checklist rows (0.05s delay mỗi row, `power2.out`)
  - Flash `error_message` trong `<div class="alert alert-danger rounded-0">`

- [X] T019 [US1] Cập nhật `src/templates/warehouse/detail.html`: thêm nút "Kết thúc dịch vụ kho" (`btn btn-warning btn-sm`) chỉ hiển thị khi `current_user.role == 'WHS'` và `lot.status == 'IN_STORAGE'`; link đến `/warehouse-lots/{lot.lot_code}/close`; thêm section hiển thị `completed_at_display`, `completed_by_username`, `completion_note` khi `lot.status == 'COMPLETED'` (read-only, Bootstrap card)

**Checkpoint**: Chạy `python -m pytest tests/unit/test_warehouse_lot_service.py tests/contract/test_warehouse_lot_api.py -v -k "complete"` → ALL GREEN. Kiểm tra thủ công theo `quickstart.md` Kịch bản 1 và 2.

---

## Phase 4: User Story 2 — Chặn kết thúc và hiển thị chi tiết tồn đọng (Priority: P2)

**Goal**: Khi lô chưa đủ điều kiện đóng, hệ thống chặn và hiển thị danh sách cụ thể từng nhóm việc tồn đọng (lines còn tồn, GRN/GIN DRAFT, adjustment PENDING, surcharge PENDING, lô WAITING_RECEIPT).

**Independent Test**: Tạo lô với từng loại blocker lần lượt → kiểm tra readiness endpoint trả `can_complete=false` và đúng mã tồn đọng trong response; `/complete` endpoint trả 400 với message rõ ràng.

### Tests cho User Story 2

> **TDD: Viết tests TRƯỚC, đảm bảo RED trước khi implement**

- [X] T020 [P] [US2] Thêm unit tests negative cases vào `tests/unit/test_warehouse_lot_service.py`:
  - `test_complete_lot_blocked_stock_remaining` — còn stock > 0 → 400, message liệt kê lines
  - `test_complete_lot_blocked_draft_inbound` — còn GRN DRAFT → 400, GRN code trong message
  - `test_complete_lot_blocked_draft_outbound` — còn GIN DRAFT → 400, GIN code trong message
  - `test_complete_lot_blocked_pending_adjustment` — còn ADJ PENDING → 400, ADJ code trong message
  - `test_complete_lot_blocked_pending_surcharge` — còn SUR PENDING → 400, SUR code trong message
  - `test_complete_lot_blocked_waiting_receipt` — lot.status=WAITING_RECEIPT → 400
  - `test_complete_lot_blocked_already_cancelled` — lot.status=CANCELLED → 400
  - `test_complete_lot_atomic_blocker_just_before_close` — adjustment PENDING tạo đồng thời → readiness check atomic phát hiện đúng

- [X] T021 [P] [US2] Thêm contract tests blocking cases vào `tests/contract/test_warehouse_lot_api.py`:
  - `test_readiness_blocked_stock` — readiness có `lines_with_stock` populated
  - `test_readiness_blocked_draft_inbound` — `open_draft_inbound_codes` populated
  - `test_readiness_blocked_draft_outbound` — `open_draft_outbound_codes` populated
  - `test_readiness_blocked_pending_adjustment` — `pending_adjustment_codes` populated
  - `test_readiness_blocked_pending_surcharge` — `pending_surcharge_codes` populated
  - `test_complete_blocked_waiting_receipt` — 400 khi lot=WAITING_RECEIPT

### Implementation cho User Story 2

- [X] T022 [US2] Mở rộng `get_completion_readiness()` trong `WarehouseService` (`src/services/warehouse_service.py`) để xử lý đầy đủ 6 loại blocker:
  - Lines với `current_stock_quantity > 0` → `lines_with_stock: List[WarehouseLotLineStockItem]`
  - GRN DRAFT → `open_draft_inbound_codes: List[str]` (via `WarehouseInboundRepository.list_draft_codes_by_lot`)
  - GIN DRAFT → `open_draft_outbound_codes: List[str]` (via `WarehouseOutboundRepository.list_draft_codes_by_lot`)
  - Adjustment PENDING → `pending_adjustment_codes: List[str]` (via `WarehouseAdjustmentRepository.list_pending_adjustment_codes`)
  - Surcharge PENDING → `pending_surcharge_codes: List[str]` (via `SurchargeRepository.list_pending_codes_for_order`)
  - `lot.status != IN_STORAGE` → `can_complete=False`, `blocker_summary` mô tả trạng thái lô

- [X] T023 [US2] Mở rộng `complete_lot()` trong `WarehouseService` (`src/services/warehouse_service.py`) để build `blocker_summary` message chi tiết từ `readiness` object khi `can_complete == False` — message phải liệt kê rõ từng nhóm tồn đọng (ví dụ: "Còn 2 dòng hàng có tồn kho > 0; Còn 1 phiếu nhập nháp GRN-...")

- [X] T024 [US2] Cập nhật template `src/templates/warehouse/lot_close.html` để hiển thị chi tiết tồn đọng khi `can_complete=False`:
  - Section "Việc cần xử lý trước" với `<ul class="list-group list-group-flush rounded-0">` cho từng nhóm
  - Mỗi blocker row: icon `bi-exclamation-triangle-fill text-warning` + text + mã chứng từ `<code>`
  - Nút submit bị disabled với tooltip "Vui lòng xử lý các việc tồn đọng trước" (Bootstrap tooltip)
  - Empty state khi tất cả điều kiện đạt: hiển thị `bi-check-all text-success fs-3` + "Lô kho đủ điều kiện kết thúc dịch vụ"

**Checkpoint**: Chạy `python -m pytest tests/unit/test_warehouse_lot_service.py tests/contract/test_warehouse_lot_api.py -v -k "blocked or negative or waiting"` → ALL GREEN. Kiểm tra thủ công theo `quickstart.md` Kịch bản 3–5.

---

## Phase 5: User Story 3 — Khóa bất biến, tra cứu lịch sử, phân quyền (Priority: P3)

**Goal**: Sau khi lô `COMPLETED`, tất cả thao tác ghi mới bị từ chối; lịch sử vẫn tra cứu được đầy đủ theo đúng phân quyền; PUB-04 không rò rỉ dữ liệu nội bộ.

**Independent Test**: Trên lô vừa đóng COMPLETED: thử GRN/GIN/adjustment/surcharge mới → đều 400; đăng nhập WHS/MGR/SAL/DSP → đều đọc được detail; đăng nhập FIN/ADM → không thấy trang đóng lô.

### Tests cho User Story 3

> **TDD: Viết tests TRƯỚC, đảm bảo RED trước khi implement**

- [X] T025 [P] [US3] Thêm immutability tests vào `tests/unit/test_warehouse_lot_service.py`:
  - `test_cannot_add_grn_after_completed` — tạo inbound receipt trên lot COMPLETED → `BusinessRuleViolationError`
  - `test_cannot_add_gin_after_completed` — tạo outbound receipt trên lot COMPLETED → `BusinessRuleViolationError`
  - `test_cannot_add_adjustment_after_completed` — tạo adjustment trên lot COMPLETED → `BusinessRuleViolationError`
  - `test_cannot_add_surcharge_after_completed` — tạo surcharge trên order COMPLETED → `BusinessRuleViolationError`
  - `test_cannot_re_complete_already_completed` — gọi `complete_lot()` lại trên lot đã COMPLETED (khác key) → 400

- [X] T026 [P] [US3] Thêm RBAC và history tests vào `tests/contract/test_warehouse_lot_api.py`:
  - `test_whs_can_read_completed_lot` — WHS GET detail lot COMPLETED → 200
  - `test_mgr_sal_dsp_can_read_completed_lot` — MGR/SAL/DSP đọc detail → 200
  - `test_mgr_cannot_complete_lot` — MGR POST /complete → 403
  - `test_sal_cannot_complete_lot` — SAL POST /complete → 403
  - `test_fin_cannot_access_close_page` — FIN GET /close → 403
  - `test_unauthenticated_cannot_complete` — no session → redirect /login

- [X] T027 [P] [US3] Thêm integration workflow test vào `tests/integration/test_warehouse_lot_workflow.py`:
  - `test_full_whs06_e2e_workflow` — GRN 100 → GIN 100 → readiness check → complete → verify COMPLETED + audit logs + immutability on new GRN attempt

### Implementation cho User Story 3

- [X] T028 [US3] Kiểm tra immutability đã được enforce bởi `_evaluate_edit_permissions()` và `_assert_lot_editable()` trong `WarehouseService`: verify rằng `lot.status == COMPLETED` → `can_edit=False`, `can_add_line=False`, edit_block_reason set — không cần code mới nếu guard hiện tại đã đủ; nếu thiếu, bổ sung check vào `src/services/warehouse_service.py`

- [X] T029 [US3] Verify immutability trong inbound/outbound/adjustment service layers: kiểm tra rằng các service WHS-02/WHS-03/WHS-04/WHS-05 đều có guard check `lot.status != COMPLETED` trước khi tạo chứng từ mới; nếu thiếu, bổ sung guard vào `src/services/warehouse_inbound_service.py`, `src/services/warehouse_outbound_service.py`, `src/services/warehouse_adjustment_service.py`

- [X] T030 [US3] Verify PUB-04 isolation (`BR-18`): kiểm tra public tracking endpoint (nếu có) không expose `completion_note`, `completed_by_username`, surcharge codes, GRN/GIN codes — nếu public endpoint tồn tại tại `src/web/public.py` hoặc tương tự, review response schema và đảm bảo chỉ trả về `status`, `completed_at_display` (public-safe)

- [X] T031 [US3] Cập nhật `src/templates/warehouse/detail.html` audit log section: hiển thị `WarehouseLotAuditLog` đầy đủ kể cả action `LOT_COMPLETED` trong dạng bảng read-only; thêm badge `COMPLETED` với màu `#22c55e` (`badge bg-success rounded-0`)

**Checkpoint**: Chạy `python -m pytest tests/ -v -k "complete or whs06 or immutab or rbac or history"` → ALL GREEN. Kiểm tra thủ công theo `quickstart.md` Kịch bản 7, 8.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Regression, concurrent safety, và finalization.

- [X] T032 [P] Thêm concurrent close test vào `tests/integration/test_warehouse_lot_workflow.py`: `test_concurrent_complete_lot` — 2 threads gửi `/complete` với cùng `version` → chính xác 1 thành công (200) và 1 conflict (409) — theo `quickstart.md` Kịch bản 9

- [X] T033 [P] Chạy full regression suite: `python -m pytest` — phải đạt 100% pass, không có test mới bị break; target: tổng tests ≥ 290 (hiện tại 260 + WHS-06 ~30+)

- [X] T034 [P] Kiểm tra logging: đảm bảo tất cả code WHS-06 mới dùng `logger = logging.getLogger(__name__)` và không có `print()` statement; không log dữ liệu nhạy cảm (completion_note, username raw)

- [X] T035 [P] Kiểm tra Constitution VI compliance trên `lot_close.html` và `detail.html` changes: 0px border-radius (`rounded-0` trên tất cả components), Bootstrap Icons (không emoji), màu tokens đúng (`#1c69d4`, `#22c55e`, `#dc2626`), GSAP animation gắn đúng

- [X] T036 Chạy `graphify update .` tại `d:\PPA.MP08_GROUP3` để cập nhật knowledge graph sau khi implementation hoàn tất

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Không có dependency — bắt đầu ngay
- **Phase 2 (Foundational)**: Phụ thuộc Phase 1 (cần schema + Pydantic trước khi viết repo) — **BLOCKS mọi US**
- **Phase 3 (US1 P1)**: Phụ thuộc Phase 2 completion — MVP deliverable
- **Phase 4 (US2 P2)**: Phụ thuộc Phase 2; tích hợp với Phase 3 (US2 mở rộng readiness và template từ US1)
- **Phase 5 (US3 P3)**: Phụ thuộc Phase 3+4; kiểm chứng toàn bộ hệ thống bất biến
- **Phase 6 (Polish)**: Phụ thuộc Phase 3+4+5

### User Story Dependencies

- **US1 (P1)**: Có thể bắt đầu ngay sau Phase 2 — độc lập hoàn toàn
- **US2 (P2)**: Phụ thuộc US1 — mở rộng `get_completion_readiness()` và template từ US1; không thể test độc lập hoàn toàn vì share cùng endpoint
- **US3 (P3)**: Phụ thuộc US1 + US2 — kiểm chứng guard và RBAC sau khi US1 completion flow đã hoạt động

### Within Each Story

- **TDD**: Tests phải được viết TRƯỚC và phải RED trước khi implement
- Repository methods → Service methods → API endpoints → SSR routes → Templates
- Checkpoint validation sau mỗi phase

### Parallel Opportunities

Trong Phase 1: T003 || T004 (cùng file `warehouse.py` nhưng class khác nhau — serialize để tránh conflict)  
Trong Phase 2: T006 || T007 || T008 (file khác nhau — parallel OK)  
Trong Phase 3: T011 || T012 (test files khác nhau — parallel); T013 → T014 → T015 → T016 || T017 → T018 || T019  
Trong Phase 4: T020 || T021 (test files); T022 → T023 → T024  
Trong Phase 5: T025 || T026 || T027 (test files); T028 || T029 || T030 → T031

---

## Parallel Example: User Story 1

```bash
# Step 1: Viết tests (parallel)
Task T011: "Unit tests US1 happy path trong tests/unit/test_warehouse_lot_service.py"
Task T012: "Contract tests US1 trong tests/contract/test_warehouse_lot_api.py"

# Step 2: Service layer (sequential, T013 → T014 → T015)
Task T013: "get_completion_readiness() trong src/services/warehouse_service.py"
Task T014: "complete_lot() trong src/services/warehouse_service.py"
Task T015: "Cập nhật _to_detail() trong src/services/warehouse_service.py"

# Step 3: API + SSR (parallel sau khi service xong)
Task T016: "API endpoints trong src/api/v1/warehouse.py"
Task T017: "SSR routes trong src/web/warehouse.py"

# Step 4: Templates (parallel)
Task T018: "lot_close.html template trong src/templates/warehouse/"
Task T019: "Cập nhật detail.html trong src/templates/warehouse/"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Hoàn tất **Phase 1** (T001–T005) — Schema ready
2. Hoàn tất **Phase 2** (T006–T010) — Repository ready
3. Hoàn tất **Phase 3** (T011–T019) — US1 feature complete
4. **STOP & VALIDATE**: Chạy `python -m pytest -k "complete"` + test thủ công Kịch bản 1–2 từ `quickstart.md`
5. Demo/Deploy MVP nếu sẵn sàng

### Incremental Delivery

1. **Foundation** (Phase 1+2) → Database + data access ready
2. **MVP** (Phase 3: US1) → WHS có thể đóng lô thành công → Test → Deploy
3. **US2** (Phase 4) → Blockers hiển thị chi tiết → Test → Deploy
4. **US3** (Phase 5) → Bất biến + RBAC đầy đủ → Test → Deploy
5. **Polish** (Phase 6) → Concurrent safety + regression + graphify

---

## Notes

- **[P]** = có thể chạy song song (file khác nhau, không có dependency chưa complete)
- **[US1/US2/US3]** = label theo user story cho traceability
- Mỗi phase là một increment độc lập, testable riêng
- TDD bắt buộc: tests viết TRƯỚC, verify RED, sau đó implement
- Commit sau mỗi task hoặc nhóm logic liên quan với Conventional Commits (`feat:`, `test:`, `fix:`)
- **KHÔNG** dùng `print()` — dùng `logging.getLogger(__name__)`
- Không SQL trong router/service — toàn bộ qua repository
- 0px border-radius trên tất cả UI components (`rounded-0`)
