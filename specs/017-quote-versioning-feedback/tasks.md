---

description: "Task list for SAL-05 Quote Versioning & Customer Feedback Management"
---

# Tasks: Quản Lý Phiên Bản và Phản Hồi Báo Giá (SAL-05)

**Input**: Design documents from `/specs/017-quote-versioning-feedback/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/017-quote-versioning-feedback/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/017-quote-versioning-feedback/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/017-quote-versioning-feedback/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/017-quote-versioning-feedback/data-model.md), [sales-quote-versioning-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/017-quote-versioning-feedback/contracts/sales-quote-versioning-contract.yaml), [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/017-quote-versioning-feedback/quickstart.md)

**Tests**: Bắt buộc theo Hiến pháp dự án (unit tests `BR-04`/`NFR-07`, contract API + upload tests, integration SSR + `BR-18` tests).

**Organization**: Tổ chức theo User Story (`US1`–`US3`) để triển khai và kiểm thử độc lập từng luồng giá trị.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác tệp, không phụ thuộc tác vụ đang dở dang)
- **[Story]**: User Story tương ứng (`[US1]`, `[US2]`, `[US3]`)
- Mọi tác vụ đều nêu rõ đường dẫn tệp chính xác và trích dẫn tường minh `data-model.md`.

## Phase 1: Setup (Kiểm Tra Baseline & Cấu Hình Thư Mục Bằng Chứng)

**Purpose**: Kiểm tra baseline `SAL-04` và cấu hình thư mục lưu tệp bằng chứng nội bộ ngoài `/static` (`NFR-07`).

- [X] T001 Chạy baseline test SAL-04 (`pytest tests/unit/test_quote_service.py tests/contract/test_sales_quotes_api.py tests/integration/test_sales_quotes_workflow.py -q`) và thêm thiết lập `QUOTE_FEEDBACK_UPLOAD_DIR` (mặc định `storage/quote_feedback`) trong `src/core/config.py`.

---

## Phase 2: Foundational (Model `QuoteFeedback`, DTOs & Repository Mở Rộng)

**Purpose**: Thiết lập cấu trúc dữ liệu `QuoteFeedback`, quan hệ `Quote` kế thừa và truy vấn repository trước khi triển khai các User Story.

**⚠️ CRITICAL**: Hoàn tất Phase 2 trước khi sang User Story Phases.

- [X] T002 [P] Tạo model `QuoteFeedback` trong `src/models/quote_feedback.py` theo [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/017-quote-versioning-feedback/data-model.md) cho `QuoteFeedback.quote_id`, `.outcome`, `.contact_channel`, `.actual_feedback_at`, `.feedback_content`, `.evidence_original_name`, `.evidence_stored_name`, `.evidence_content_type`, `.evidence_size_bytes`, `.recorded_by_user_id`, `.recorded_by_username`, `.created_at`.
- [X] T003 Cập nhật quan hệ `Quote.parent_quote` và `Quote.feedback` theo `data-model.md` trong `src/models/quote.py`, đồng thời export `QuoteFeedback` trong `src/models/__init__.py`.
- [X] T004 [P] Mở rộng DTOs trong `src/schemas/quote.py` (thêm `QuoteFeedbackItem`; bổ sung `QuoteSummaryItem.parent_quote_id`, `.parent_quote_code`; `QuoteDetail.can_revise`, `.can_record_feedback`, `.feedback`, `.version_history`) và bổ sung `SalesRequestDetail.quotes` trong `src/schemas/sales_request.py` theo `data-model.md`.
- [X] T005 Cập nhật `QuoteRepository` (`get_by_quote_code` eager-load `parent_quote` & `feedback`, `list_by_request_id`, `transition_sent_with_version_lock`, `add_feedback`) trong `src/repositories/quote_repo.py`.

**Checkpoint**: Foundation ready — sẵn sàng triển khai từng User Story.

---

## Phase 3: User Story 1 - Tạo Phiên Bản Nháp Kế Thừa & Lịch Sử Phiên Bản (Priority: P1) 🎯 MVP

**Goal**: Bảo toàn bất biến bản ngoài `DRAFT`, cho phép `SAL` nhân bản `SENT`/`REJECTED`/`EXPIRED` thành bản `DRAFT` mới mang `parent_quote_id`, chặn tạo/phát hành sau khi đã có `ACCEPTED`/đơn, và hiển thị lịch sử `v1..vn` trên cả chi tiết báo giá lẫn chi tiết yêu cầu.

**Independent Test**: Tạo bản nháp điều chỉnh từ `SENT` -> sinh bản `v2` (`DRAFT`, `parent_quote_code == v1_code`), sửa và phát hành -> `v1` chuyển `SUPERSEDED`; sau khi có bản `ACCEPTED` thử tạo thêm hoặc phát hành bản mới bị chặn `400`.

### Implementation for User Story 1

- [X] T006 [US1] Mở rộng `QuoteService` với phương thức `revise_quote` (khóa `ACCEPTED`/đơn chốt, sao chép dòng phí & header từ `SENT`/`REJECTED`/`EXPIRED`, gán `parent_quote_id`, tự nâng `valid_until` nếu bản nguồn hết hạn), map `parent_quote_code`, `can_revise`, `can_record_feedback`, `version_history` trong `_to_summary`/`_to_detail` của `src/services/quote_service.py`, và đính kèm danh sách phiên bản báo giá vào `SalesRequestDetail.quotes` trong `src/services/sales_intake_service.py`.
- [X] T007 [P] [US1] Bổ sung endpoint `POST /api/v1/sales/quotes/{quote_code}/revise` (`SAL` only) theo `sales-quote-versioning-contract.yaml` trong `src/api/v1/sales_quotes.py`.
- [X] T008 [P] [US1] Bổ sung route `POST /sales/quotes/{quote_code}/revise` (`SAL` only) trong `src/web/sales_quotes.py` và hiển thị bảng lịch sử các phiên bản báo giá trong `src/templates/sales/requests/detail.html`.

**Checkpoint**: User Story 1 hoạt động độc lập như MVP cho việc nhân bản phiên bản kế thừa và xem phả hệ phiên bản.

---

## Phase 4: User Story 2 & User Story 3 - Phản Hồi `ACCEPTED`/`REJECTED`, Chặn `BR-04`, Tệp Bằng Chứng `NFR-07`, RBAC & Cách Ly `BR-18` (Priority: P1)

**Goal**: Cho phép `SAL` ghi nhận `ACCEPTED`/`REJECTED` kèm nội dung hoặc tệp bằng chứng `PDF`/`JPG`/`PNG` (`<= 5 MB`, kiểm tra magic bytes, lưu tên UUID ngoài `/static`), chặn tuyệt đối bản `DRAFT`/`SUPERSEDED`/đã phản hồi/`EXPIRED`, áp dụng phân quyền tải file `SAL`+`MGR`, và giữ cách ly `PUB-04`.

**Independent Test**: Gửi phản hồi `ACCEPTED`/`REJECTED` lên `DRAFT`, `SUPERSEDED`, `EXPIRED` -> `400`; upload tệp giả `.exe`/`.html` hoặc > 5 MB -> `400`; ghi `REJECTED` rồi tạo `v3` phát hành rồi `ACCEPTED` với file PDF/PNG thật -> `200`; tải bằng chứng dưới `SAL`/`MGR` -> `200` `nosniff`, dưới `DSP`/`ADM` -> `403`, `PUB-04` -> 0 rò rỉ.

### Implementation for User Stories 2 & 3

- [X] T009 [US2] [US3] Bổ sung lớp kiểm tra tệp bằng chứng (`_validate_and_store_evidence_file`: kiểm tra đuôi `.pdf`/`.jpg`/`.jpeg`/`.png`, magic bytes thực tế, `1..5MB`, lưu tên UUID ngoài `/static` với rollback file khi lỗi DB), kiểm tra `actual_feedback_at` không ở tương lai (SRS Mục 5), `record_feedback` (kiểm tra chặt `BR-04` `SENT` + `valid_until >= today_hcm`, `Customer.status == 'ACTIVE'` khi `ACCEPTED`, khóa `version` `409`, lưu `QuoteFeedback` + `QuoteAuditLog`), và `get_feedback_evidence_file` trong `src/services/quote_service.py`.
- [X] T010 [P] [US2] [US3] Bổ sung endpoint `POST /api/v1/sales/quotes/{quote_code}/feedback` (multipart/form-data) và `GET /api/v1/sales/quotes/{quote_code}/feedback/evidence` (`SAL` + `MGR`, `X-Content-Type-Options: nosniff`) trong `src/api/v1/sales_quotes.py`.
- [X] T011 [P] [US2] [US3] Bổ sung route `POST /sales/quotes/{quote_code}/feedback` (multipart, giữ input khi `400`) và `GET /sales/quotes/{quote_code}/feedback/evidence` (`SAL` + `MGR`) trong `src/web/sales_quotes.py`.
- [X] T012 [US2] [US3] Cập nhật `src/templates/sales/quotes/detail.html`: nút **Tạo Phiên Bản Điều Chỉnh** (`SAL`), card **Ghi Nhận Phản Hồi Khách Hàng** (upload bằng chứng PDF/JPG/PNG + hiển thị kết quả & link tải bằng chứng cho `SAL`/`MGR`), bảng **Lịch Sử Các Phiên Bản Báo Giá**, và ẩn nút ghi với `MGR`.

**Checkpoint**: Hoàn chỉnh toàn bộ chu trình quản lý phiên bản, phản hồi và bảo mật tệp bằng chứng `SAL-05`.

---

## Phase 5: Kiểm Thử Tự Động Toàn Diện (Unit, Contract API & Integration SSR + `BR-18`)

**Purpose**: Bảo chứng đầy đủ toàn bộ quy tắc `SAL-05`, `BR-04`, `NFR-07`, `NFR-01` và `BR-18`.

- [X] T013 [P] [US1] [US2] [US3] Viết unit tests trong `tests/unit/test_quote_versioning_feedback.py` bao phủ: nhân bản kế thừa `SENT`/`REJECTED`/`EXPIRED`, tự gia hạn ngày hết hạn quá khứ, chặn revise/issue sau `ACCEPTED`, chặn phản hồi `BR-04` trên `DRAFT`/`SUPERSEDED`/`EXPIRED`, kiểm tra `actual_feedback_at` tương lai vs ghi muộn, magic bytes & > 5 MB `NFR-07`, và khách `INACTIVE` trước `ACCEPTED`.
- [X] T014 [P] [US1] [US2] [US3] Viết contract API tests trong `tests/contract/test_sales_quote_feedback_api.py` bao phủ: `POST /revise`, `POST /feedback` (JSON/multipart trực tiếp gọi API kiểm tra `BR-04`), upload tệp giả HTML/size lớn, `409` phản hồi đồng thời, tải `/feedback/evidence` kiểm tra header `nosniff`, và RBAC (`401`, `DSP`/`ADM` `403`, `MGR` `200` đọc/tải vs `403` ghi).
- [X] T015 [P] [US1] [US2] [US3] Viết integration SSR test trong `tests/integration/test_sales_quote_feedback_workflow.py` bao phủ: chuỗi `v1 (SENT) -> revise v2 -> issue v2 (v1 SUPERSEDED) -> REJECTED v2 -> revise v3 -> issue v3 -> ACCEPTED v3` kèm upload file PNG thật, tải lại file qua SSR, lịch sử phiên bản trên trang yêu cầu, giao diện chỉ đọc `MGR`, và kiểm tra `PUB-04` (`POST /lookup`) không lộ phiên bản, phản hồi hay tệp bằng chứng (`BR-18`).

---

## Phase 6: Polish & Verification Cross-Cutting Concerns

**Purpose**: Kiểm chứng hồi quy toàn dự án, làm sạch code và cập nhật đồ thị kiến thức.

- [X] T016 Chạy toàn bộ test `SAL-05` (`-v`) và full regression `pytest tests/ -q`, xác minh không có `print()` trong `src/`, và chạy smoke test `/openapi.json` cho 3 route mới của `SAL-05`.
- [X] T017 Kiểm tra đối chiếu [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/017-quote-versioning-feedback/quickstart.md) và đánh dấu `[X]` hoàn tất trong `specs/017-quote-versioning-feedback/tasks.md`.
- [X] T018 Chạy `graphify update .` để cập nhật đồ thị mã nguồn trong `graphify-out/`.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)** → **Foundational (Phase 2)** *(BLOCKS all User Stories)* → **US1 (Phase 3)** → **US2 & US3 (Phase 4)** → **Tests (Phase 5)** → **Polish (Phase 6)**.
- Trong Phase 2: `T002` và `T004` làm song song `[P]`, sau đó hoàn tất `T003` và `T005`.
- Trong Phase 5: 3 bộ test `T013`, `T014`, `T015` độc lập có thể chạy song song hoàn toàn `[P]`.

### Suggested MVP Scope

- **MVP (`Phase 1 + Phase 2 + Phase 3 — US1`)**: Tạo bản nháp phiên bản kế thừa (`revise`), tự động `SUPERSEDED` bản `SENT` cũ khi phát hành, khóa tạo/phát hành sau `ACCEPTED`, và xem đầy đủ lịch sử phiên bản trên chi tiết yêu cầu/báo giá.
- **Full Feature (`Phase 1–6`)**: Đầy đủ ghi nhận phản hồi `ACCEPTED`/`REJECTED`, chặn `BR-04`, upload/download tệp bằng chứng an toàn `NFR-07`, RBAC `NFR-01` và cách ly `BR-18`.
