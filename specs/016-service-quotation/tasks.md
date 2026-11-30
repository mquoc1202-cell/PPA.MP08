---

description: "Task list for SAL-04 Service Quotation & PDF Generation"
---

# Tasks: Lập và Kiểm Tra Báo Giá Dịch Vụ (SAL-04)

**Input**: Design documents from `/specs/016-service-quotation/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/016-service-quotation/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/016-service-quotation/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/016-service-quotation/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/016-service-quotation/data-model.md), [sales-quotes-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/016-service-quotation/contracts/sales-quotes-contract.yaml), [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/016-service-quotation/quickstart.md)

**Tests**: Bắt buộc theo Hiến pháp dự án (unit tests `BR-03`/`BR-04`/PDF, contract API & RBAC tests, integration SSR + `BR-18` tests).

**Organization**: Sắp xếp theo User Story (`US1`–`US4`) theo mức ưu tiên để triển khai và kiểm thử độc lập từng giai đoạn.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác tệp, không phụ thuộc tác vụ đang dở dang)
- **[Story]**: User Story tương ứng (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- Mọi tác vụ đều nêu rõ đường dẫn tệp chính xác và trích dẫn tường minh `data-model.md` cho các trường có ràng buộc.

## Phase 1: Setup (Kiểm Tra Baseline & Phụ Thuộc PDF)

**Purpose**: Xác minh môi trường `pymupdf` và nền tảng `SAL-01`/`SAL-02`/`SAL-03` ổn định trước khi thêm `SAL-04`.

- [X] T001 Chạy baseline test SAL-02/SAL-03 (`pytest tests/unit/test_sales_assignment_service.py tests/contract/test_sales_intake_api.py -q`) và xác minh `import pymupdf` khả dụng trong `tests/`.

---

## Phase 2: Foundational (Models, Schemas & Quote Repository)

**Purpose**: Xây dựng mô hình dữ liệu báo giá, dòng phí, audit trail và lớp truy vấn dữ liệu bắt buộc trước khi triển khai các User Story.

**⚠️ CRITICAL**: Hoàn tất Phase 2 trước khi bắt đầu User Story Phases.

- [X] T002 [P] Tạo models `Quote`, `QuoteStatus`, `QuoteLine` trong `src/models/quote.py` theo [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/016-service-quotation/data-model.md) cho `Quote.quote_code`, `.service_request_id`, `.customer_id`, `.version_number`, `.service_type`, `.status`, `.scope_summary`, `.expected_schedule_summary`, `.valid_until`, `.conditions`, `.internal_notes`, `.total_amount_vnd`, `.version`, `.created_by_user_id`, `.created_by_username`, `.issued_by_user_id`, `.issued_by_username`, `.issued_at`, `.parent_quote_id`, và `QuoteLine.quote_id`, `.line_order`, `.description`, `.unit`, `.quantity`, `.unit_price_vnd`, `.line_amount_vnd`, `.notes`.
- [X] T003 [P] Tạo model `QuoteAuditLog` và `QuoteAuditAction` trong `src/models/quote_audit.py` theo `data-model.md` cho `QuoteAuditLog.quote_id`, `.action`, `.previous_status`, `.new_status`, `.total_amount_vnd`, `.actor_user_id`, `.actor_username`, `.change_summary`, `.created_at`.
- [X] T004 Export `Quote`, `QuoteStatus`, `QuoteLine`, `QuoteAuditLog`, `QuoteAuditAction` trong `src/models/__init__.py`.
- [X] T005 [P] Tạo Pydantic DTOs (`QuoteLineInput`, `QuoteCreateRequest`, `QuoteDraftUpdateRequest`, `QuoteIssueRequest`, `QuoteLineOutput`, `QuoteAuditItem`, `QuoteSummaryItem`, `QuoteDetail`) theo `data-model.md` (`QuoteLineInput.description`, `.unit`, `.quantity`, `.unit_price_vnd`, `.notes`; `QuoteCreateRequest.request_code`, `.scope_summary`, `.expected_schedule_summary`, `.valid_until`, `.conditions`, `.internal_notes`, `.lines`; `QuoteDraftUpdateRequest.version`, `.lines`; `QuoteIssueRequest.version`) trong `src/schemas/quote.py`.
- [X] T006 Tạo `QuoteRepository` (sinh số phiên bản kế tiếp, tìm theo `quote_code`, lọc phân trang `NFR-06`, thay thế dòng nháp, `update_with_version_lock`, `supersede_active_sent_quotes`, thêm `QuoteAuditLog`) trong `src/repositories/quote_repo.py`.

**Checkpoint**: Foundation ready — sẵn sàng triển khai từng User Story.

---

## Phase 3: User Story 1 - Khởi tạo & Chỉnh sửa bản nháp `DRAFT` theo `BR-03` (Priority: P1) 🎯 MVP

**Goal**: Cho phép nhân viên `SAL` khởi tạo báo giá `DRAFT` từ yêu cầu `CLARIFYING`/`QUOTING` có khách hàng `ACTIVE`, chỉnh sửa nội dung và dòng phí trên `DRAFT` với phép tính `Decimal` làm tròn đồng, chặn dữ liệu âm/bằng 0 và khóa cập nhật đồng thời `version`.

**Independent Test**: Tạo bản nháp từ yêu cầu `CLARIFYING` có khách `ACTIVE` với số lượng `1.5` × đơn giá `1,250,001` VND -> thành tiền `1,875,002` VND; chỉnh sửa trên nháp thành công; gửi số lượng `0` hoặc bản không phải `DRAFT` bị từ chối `400`; `version` cũ trả `409`.

### Implementation for User Story 1

- [X] T007 [US1] Tạo `QuoteService` với hàm tính toán `Decimal` `ROUND_HALF_UP` chuẩn `BR-03`, xác thực yêu cầu nguồn + `Customer.status == 'ACTIVE'`, `create_draft_quote`, `update_draft_quote` (chặn sửa ngoài `DRAFT`, kiểm tra khóa lạc quan `409`, làm sạch chuỗi `NFR-12`) và `list_quotes` / `get_quote_detail` (tính động `EXPIRED` theo `23:59:59 Asia/Ho_Chi_Minh`) trong `src/services/quote_service.py`.
- [X] T008 [P] [US1] Tạo `src/api/v1/sales_quotes.py` với endpoints `GET /api/v1/sales/quotes`, `POST /api/v1/sales/quotes`, `GET /api/v1/sales/quotes/{quote_code}`, `PUT /api/v1/sales/quotes/{quote_code}` theo `sales-quotes-contract.yaml`, và mount `sales_quotes_router` vào `src/api/v1/api_router.py`.
- [X] T009 [P] [US1] Tạo `src/web/sales_quotes.py` với `GET /sales/quotes` (danh sách), `GET/POST /sales/quotes/create` (lập nháp mới giữ nguyên input khi `400`), `GET /sales/quotes/{quote_code}` và `POST /sales/quotes/{quote_code}/edit` (cập nhật nháp giữ nguyên input khi `400`), và mount vào `src/main.py` & `tests/conftest.py`.
- [X] T010 [P] [US1] Tạo template [list.html](file:///d:/PPA.MP08_GROUP3/src/templates/sales/quotes/list.html) và [form.html](file:///d:/PPA.MP08_GROUP3/src/templates/sales/quotes/form.html) (dùng chung cho tạo mới & sửa `DRAFT`, có bảng thêm/xóa dòng phí động, `thead.table-light`, empty state `bi-inbox`), và thêm nút `Lập Báo Giá Nháp` trong `src/templates/sales/requests/detail.html` cùng tab menu `Báo Giá` trong `src/templates/base.html`.

**Checkpoint**: User Story 1 là một MVP hoàn chỉnh để lập và chỉnh sửa báo giá nháp đúng `BR-03`.

---

## Phase 4: User Story 2 - Kiểm tra điều kiện đầy đủ & Phát hành `DRAFT` → `SENT` (Priority: P1)

**Goal**: Bảo đảm trước khi phát hành `SENT`, hệ thống kiểm tra đầy đủ thông tin dịch vụ `BR-02`, khách hàng `ACTIVE`, `valid_until` chưa quá hạn `Asia/Ho_Chi_Minh`, chuyển mọi bản `SENT` cũ sang `SUPERSEDED` (`BR-04`), chuyển yêu cầu `CLARIFYING → QUOTING` trong 1 transaction nguyên tử (`NFR-05`) và ghi audit `BR-17`.

**Independent Test**: Phát hành bản nháp khi `valid_until` ở quá khứ hoặc thiếu trường dịch vụ -> `400`; sửa hợp lệ rồi phát hành -> báo giá chuyển `SENT`, yêu cầu sang `QUOTING`, bản `SENT` cũ chuyển `SUPERSEDED`, và không cho sửa trực tiếp bản `SENT`.

### Implementation for User Story 2

- [X] T011 [US2] Bổ sung phương thức `issue_quote` trong `src/services/quote_service.py` (tái sử dụng `_compute_effective_details` và `_validate_effective_completeness` của `ServiceRequestIntakeService`, kiểm tra `Customer.status == 'ACTIVE'`, `valid_until >= today(Asia/Ho_Chi_Minh)`, khóa `version`, chuyển `SENT` cũ sang `SUPERSEDED`, cập nhật `Quote` sang `SENT`, chuyển `ServiceRequest` sang `QUOTING`, và ghi `QuoteAuditLog` `ISSUED`/`SUPERSEDED` + `ServiceRequestAuditLog`).
- [X] T012 [P] [US2] Bổ sung endpoint `POST /api/v1/sales/quotes/{quote_code}/issue` theo `sales-quotes-contract.yaml` trong `src/api/v1/sales_quotes.py`.
- [X] T013 [P] [US2] Bổ sung route `POST /sales/quotes/{quote_code}/issue` trong `src/web/sales_quotes.py`.

**Checkpoint**: User Story 2 bảo đảm tính toàn vẹn phát hành báo giá và đồng bộ trạng thái yêu cầu.

---

## Phase 5: User Story 3 - Xem/In & Tải PDF báo giá chuẩn `TPL-SAL-001` (Priority: P2)

**Goal**: Cho phép `SAL` và `MGR` xem/in giao diện báo giá hoàn chỉnh (bao gồm hiển thị nhãn `EXPIRED` khi quá hạn đọc) và tải xuống tệp PDF tiếng Việt UTF-8 chứa đầy đủ thông tin theo mẫu `TPL-SAL-001` để tự gửi qua kênh đã được phê duyệt.

**Independent Test**: Mở `/sales/quotes/{quote_code}` để xem/in và gọi `GET /sales/quotes/{quote_code}/pdf` -> tải về tệp `application/pdf` hợp lệ, dùng `pymupdf` đọc lại PDF thấy đầy đủ `quote_code`, `v{n}`, khách hàng, dòng phí, tổng VND, ghi chú thuế ngoài hệ thống và `valid_until`.

### Implementation for User Story 3

- [X] T014 [US3] Bổ sung hàm `render_quote_pdf_bytes` (dùng `pymupdf` `insert_htmlbox` render HTML UTF-8 theo mẫu `TPL-SAL-001` gồm mã báo giá, phiên bản, phạm vi, dòng phí VND, tổng làm tròn, ghi chú không tự tính thuế `BR-03`, điều kiện và hạn hiệu lực `23:59:59`) trong `src/services/quote_service.py`.
- [X] T015 [P] [US3] Bổ sung endpoint `GET /api/v1/sales/quotes/{quote_code}/pdf` (`SAL` + `MGR`, `application/pdf`, `apply_no_cache_headers`) trong `src/api/v1/sales_quotes.py`.
- [X] T016 [P] [US3] Bổ sung route `GET /sales/quotes/{quote_code}/pdf` (`SAL` + `MGR`, `application/pdf`) trong `src/web/sales_quotes.py`.
- [X] T017 [US3] Tạo template [detail.html](file:///d:/PPA.MP08_GROUP3/src/templates/sales/quotes/detail.html) hiển thị chi tiết xem/in `TPL-SAL-001`, badge trạng thái hiệu lực (`EXPIRED` khi quá hạn), bảng phí VND, audit log `BR-17`, nút `Tải PDF` (`SAL` + `MGR`), nút `Sửa Nháp` & modal xác nhận `Phát Hành Báo Giá` (chỉ hiển thị cho `SAL` khi `DRAFT`).

**Checkpoint**: Cả US1, US2, US3 hoàn chỉnh từ lập nháp tới phát hành và tải PDF `TPL-SAL-001`.

---

## Phase 6: User Story 4 - Kiểm thử Unit, Contract API & Integration SSR + `BR-18`

**Purpose**: Kiểm chứng đầy đủ toán học `Decimal` `BR-03`, quy tắc `BR-04` (`EXPIRED` & `SUPERSEDED`), khóa lạc quan `409`, sinh PDF UTF-8, phân quyền `NFR-01` (`SAL` vs `MGR` read-only vs `DSP`/`ADM`) và cách ly `PUB-04` (`BR-18`).

- [X] T018 [P] [US4] Viết unit tests cho `QuoteService`: làm tròn `Decimal` `BR-03`, từ chối số lượng `<= 0`/đơn giá âm/tổng `0`, khóa sửa sau `SENT`, kiểm tra `valid_until` quá khứ & `23:59:59 Asia/Ho_Chi_Minh` (`EXPIRED`), `SUPERSEDED` bản cũ khi phát hành bản mới, kiểm tra đầy đủ trường dịch vụ & khách `ACTIVE`, khóa phiên bản `409`, và xác minh nội dung trích xuất từ `render_quote_pdf_bytes` trong `tests/unit/test_quote_service.py`.
- [X] T019 [P] [US4] Viết contract API & RBAC tests cho `/api/v1/sales/quotes*` (`401`, `DSP`/`ADM` `403`, `MGR` `200` GET & PDF vs `403` POST/PUT/issue, `400` khi sửa bản `SENT`, `409` conflict) trong `tests/contract/test_sales_quotes_api.py`.
- [X] T020 [P] [US4] Viết integration tests SSR workflow: lập báo giá nháp từ yêu cầu, giữ input form khi `400`, sửa nháp, phát hành `SENT` (yêu cầu sang `QUOTING`), tải PDF hợp lệ, UI chỉ đọc `MGR`, và kiểm tra `POST /lookup` `PUB-04` không rò rỉ giá hay điều kiện (`BR-18`) trong `tests/integration/test_sales_quotes_workflow.py`.

---

## Phase 7: Polish & Verification Cross-Cutting Concerns

**Purpose**: Kiểm tra hồi quy toàn dự án, tiêu chuẩn code sạch và cập nhật đồ thị kiến thức.

- [X] T021 Chạy toàn bộ test `SAL-04` (`-v`) và full regression `pytest tests/ -q`, xác minh không còn `print()` trong `src/`, và chạy smoke test `/openapi.json` + SSR auth redirect cho `/sales/quotes`.
- [X] T022 Kiểm tra đối chiếu [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/016-service-quotation/quickstart.md) và đánh dấu `[X]` hoàn tất trong `specs/016-service-quotation/tasks.md`.
- [X] T023 Chạy `graphify update .` để cập nhật đồ thị mã nguồn trong `graphify-out/`.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)** → **Foundational (Phase 2)** *(BLOCKS all User Stories)* → **US1 (Phase 3)** → **US2 (Phase 4)** → **US3 (Phase 5)** → **US4 Tests (Phase 6)** → **Polish (Phase 7)**.
- Trong Phase 2: `T002`, `T003`, `T005` độc lập có thể làm song song `[P]`, sau đó `T004` export models và `T006` tạo repository.
- Các pha `US1` → `US2` → `US3` bổ sung tuần tự vào `src/services/quote_service.py`, `src/api/v1/sales_quotes.py` và `src/web/sales_quotes.py`.
- Trong Phase 6: 3 bộ test `T018`, `T019`, `T020` chạy song song hoàn toàn `[P]`.

### Suggested MVP Scope

- **MVP (`Phase 1 + Phase 2 + Phase 3 — US1`)**: Cho phép `SAL` khởi tạo và chỉnh sửa báo giá `DRAFT` với bảng dòng phí tính `Decimal` làm tròn đồng chuẩn `BR-03`.
- **Full Feature (`Phase 1–7`)**: Hoàn chỉnh phát hành `SENT` + `SUPERSEDED` + `QUOTING`, xem/in/tải PDF `TPL-SAL-001`, RBAC `NFR-01` và cách ly `BR-18`.

### Parallel Example: Foundational Phase (Phase 2)

```bash
# Tạo song song models & DTOs:
T002: src/models/quote.py
T003: src/models/quote_audit.py
T005: src/schemas/quote.py
```
