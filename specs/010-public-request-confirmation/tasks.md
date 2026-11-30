---

description: "Task list for implementing 010-public-request-confirmation (PUB-03 Confirmation & 128-bit Lookup Token)"
---

# Tasks: 010-public-request-confirmation (PUB-03)

**Input**: Design documents from `/specs/010-public-request-confirmation/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/lookup-token-contract.yaml`, `quickstart.md`

**Tests**: Automated tests (`pytest`) are required by the project constitution (Principle IV) and explicitly mapped to each User Story below.

**Organization**: Tasks are grouped by user story (`US1`–`US3`) so each increment can be implemented and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story mapping (`[US1]`, `[US2]`, `[US3]`)
- Every task includes exact repository file paths and cites `data-model.md` for constrained fields

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Baseline verification and security middleware extension for `/sales`

- [X] T001 Verify baseline test suite passes (`pytest tests/ -q`) and inspect `src/services/service_request_service.py`, `src/web/public.py`, and `src/templates/base.html`
- [X] T002 [P] Update `setup_security_middleware` in `src/core/security.py` to enforce `apply_no_cache_headers` (`Cache-Control: no-store`) for `/sales` routes

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core `RequestLookupToken` and `LookupTokenAuditLog` ORM models, schemas, repository, and cryptographic token service required by all PUB-03 stories

**⚠️ CRITICAL**: No user story phase can begin until this phase is complete

- [X] T003 Create `RequestLookupToken` and `LookupTokenAuditLog` ORM models with `LookupTokenStatus` and `LookupTokenAction` enums in `src/models/lookup_token.py` citing `data-model.md` (`RequestLookupToken.id`, `RequestLookupToken.service_request_id`, `RequestLookupToken.token_hash`, `RequestLookupToken.status`, `RequestLookupToken.issued_at`, `RequestLookupToken.revoked_at`, `RequestLookupToken.issued_by_user_id`, `LookupTokenAuditLog.id`, `LookupTokenAuditLog.service_request_id`, `LookupTokenAuditLog.action`, `LookupTokenAuditLog.actor_user_id`, `LookupTokenAuditLog.actor_username`, `LookupTokenAuditLog.reason`, `LookupTokenAuditLog.created_at`)
- [X] T004 Export `RequestLookupToken`, `LookupTokenAuditLog`, `LookupTokenStatus`, and `LookupTokenAction` in `src/models/__init__.py`
- [X] T005 [P] Create `src/schemas/lookup_token.py` (`SalTokenActionRequest`, `SalTokenAuditItem`, `SalRequestTokenSummary`, `SalTokenReissueResponse`) citing `data-model.md` (`LookupTokenAuditLog.reason`, `LookupTokenAuditLog.action`, `LookupTokenAuditLog.actor_username`, `LookupTokenAuditLog.created_at`, `RequestLookupToken.status`, `RequestLookupToken.issued_at`, `RequestLookupToken.revoked_at`) and update `PublicServiceRequestReceipt` in `src/schemas/service_request.py` with `lookup_token` and `lookup_token_notice`
- [X] T006 Create `LookupTokenRepository` in `src/repositories/lookup_token_repo.py` implementing atomic `issue_token_atomic()`, `revoke_active_tokens_atomic()`, `get_active_by_request_id()`, and `list_audit_logs_by_request_id()`
- [X] T007 Implement `LookupTokenService` (`generate_raw_token()` 192-bit `>= 128 bit`, `hash_token()` SHA-256, constant-time `verify_token()`, `issue_initial_token()`, `reissue_token_by_sal()`, `revoke_token_by_sal()`, `get_sal_token_status()`) without logging raw tokens or hashes (`NFR-08`) in `src/services/lookup_token_service.py`

**Checkpoint**: Foundation ready — PUB-03 user stories can now proceed

---

## Phase 3: User Story 1 - Nhận mã yêu cầu, tóm tắt xác nhận và hướng dẫn phân biệt trạng thái (Priority: P1) 🎯 MVP

**Goal**: Xác nhận tiếp nhận hiển thị đầy đủ mã yêu cầu duy nhất, thời điểm (`Asia/Ho_Chi_Minh`), loại dịch vụ, tóm tắt nhu cầu, thông tin liên hệ công ty và thông báo phân biệt rõ "đã tiếp nhận" với "đã xác nhận dịch vụ / giữ xe / chốt giá".

**Independent Test**: Gửi thành công yêu cầu cho từng loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`) và kiểm tra `/requests/confirmation` hiển thị đủ mã `REQ-*`, thời điểm, loại dịch vụ, tóm tắt nhu cầu, thông tin liên hệ công ty và lời nhắc phân biệt trạng thái.

### Tests for User Story 1 ⚠️

> **NOTE: Write these tests FIRST and verify they FAIL before implementing US1 updates**

- [X] T008 [P] [US1] Write integration tests verifying confirmation view displays request code, `Asia/Ho_Chi_Minh` timestamp, service type, demand summary, company contact info, and distinction notice in `tests/integration/test_public_confirmation_token.py`

### Implementation for User Story 1

- [X] T009 [US1] Enhance `src/templates/public/request_receipt.html` to clearly highlight status distinction (`đã tiếp nhận` ≠ `đã xác nhận cung cấp dịch vụ / giữ xe / chốt giá`), request summary, and company contact channels
- [X] T010 [US1] Verify `public_service_request_confirmation_view()` in `src/web/public.py` passes full `PublicServiceRequestReceipt` and `contact_info` with `apply_no_cache_headers`

**Checkpoint**: Confirmation receipt clarity and contact guidance verified

---

## Phase 4: User Story 2 - Cấp và bảo vệ token tra cứu 128-bit ngay trên trang gửi thành công (Priority: P1)

**Goal**: Sinh token ngẫu nhiên >= 128 bit ngay khi lưu `ServiceRequest` thành công (không cần SMS/email), chỉ lưu bản băm SHA-256 trong DB, hiển thị một lần qua signed HTTP-Only session trên `/requests/confirmation` (không ghi vào URL hay log), và không sinh mã/token giả khi lưu thất bại.

**Independent Test**: Gửi form thành công → `/requests/confirmation` hiển thị token >= 128 bit kèm nút sao chép & hướng dẫn lưu giữ riêng; URL redirect không chứa token; `request_lookup_tokens` chỉ lưu `token_hash`; `caplog` không chứa token gốc; gửi form lỗi trả `400` không hiển thị mã hay token giả.

### Tests for User Story 2 ⚠️

- [X] T011 [P] [US2] Write unit tests for `LookupTokenService` (>= 128-bit entropy, SHA-256 hash only, `verify_token()`, and `caplog` zero plaintext leak per `NFR-08`) in `tests/unit/test_lookup_token_service.py`
- [X] T012 [P] [US2] Add integration tests verifying one-time token display on `/requests/confirmation`, absence of token in redirect URL & `caplog`, `hash` storage in `request_lookup_tokens`, clearing token on new `/requests/new`, and no fake code/token on failed submit in `tests/integration/test_public_confirmation_token.py`

### Implementation for User Story 2

- [X] T013 [US2] Integrate `LookupTokenService.issue_initial_token()` into `ServiceRequestService.submit_public_request()` in `src/services/service_request_service.py` so initial creation returns `lookup_token` once and idempotent replay/failure never leaks or fakes tokens
- [X] T014 [US2] Pass `last_submitted_lookup_token` via `request.session` (not URL) between `POST /requests/new` and `GET /requests/confirmation`, and clear stale receipt/token keys on `GET /requests/new` in `src/web/public.py`
- [X] T015 [US2] Render lookup token box with copy-to-clipboard button, keep-private explanation (`NFR-03`), and fallback guidance when token is no longer in session in `src/templates/public/request_receipt.html`

**Checkpoint**: 128-bit+ lookup token issuance, one-way hashing, and zero URL/log exposure verified

---

## Phase 5: User Story 3 - Thu hồi và cấp lại token tra cứu bởi nhân viên Kinh doanh sau xác minh thủ công (Priority: P2)

**Goal**: Cho phép vai trò `SAL` tra cứu mã yêu cầu, xem trạng thái token & lịch sử kiểm toán (`BR-17`), thu hồi hoặc cấp lại token mới (vô hiệu hóa ngay token cũ) sau khi nhập lý do xác minh thủ công; chặn mọi vai trò khác (`GST`, `DSP`, `WHS`, `FIN`) ở backend.

**Independent Test**: Gọi `POST /api/v1/sales/requests/{code}/token/reissue` và `/sales/requests/{code}/token/reissue` với tài khoản `SAL` + lý do hợp lệ → token cũ bị `REVOKED`, token mới được cấp và xác thực đúng qua `verify_token()`, audit log ghi `REISSUED`; gọi bằng `DSP` hoặc chưa login → `403` / `401` (hoặc `303 /login`).

### Tests for User Story 3 ⚠️

- [X] T016 [P] [US3] Write contract tests for `GET /api/v1/sales/requests/{code}/token`, `POST .../token/reissue`, and `POST .../token/revoke` (200 for `SAL`, 400 missing reason, 401 unauthenticated, 403 for `DSP`/`MGR`) in `tests/contract/test_sales_token_api.py`
- [X] T017 [P] [US3] Add integration tests for `/sales/requests/token` SSR workflow, manual reason validation, immediate invalidation of prior token, audit log creation (`BR-17`), and RBAC enforcement in `tests/integration/test_public_confirmation_token.py`

### Implementation for User Story 3

- [X] T018 [P] [US3] Implement `SAL`-restricted REST endpoints (`GET /token`, `POST /token/reissue`, `POST /token/revoke`) in `src/api/v1/sales_requests.py` and register in `src/api/v1/api_router.py`
- [X] T019 [P] [US3] Create `src/templates/sales/token_manage.html` extending `src/templates/base.html` (BMW Design DNA, search by `request_code`, one-time new token alert, revoke/reissue forms with required reason, and audit history table)
- [X] T020 [US3] Implement `SAL`-restricted SSR router in `src/web/sales_tokens.py` (`GET /sales/requests/token`, `POST /sales/requests/{code}/token/reissue`, `POST /sales/requests/{code}/token/revoke`) and register in `src/main.py` and `tests/conftest.py`
- [X] T021 [US3] Add `Quản Lý Token Yêu Cầu` navigation link visible only to `SAL` role in `src/templates/base.html`

**Checkpoint**: `SAL` revocation/re-issuance, RBAC guardrails, and `BR-17` audit trail verified

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Responsive verification (`NFR-06`), logging hygiene (`NFR-08`), full regression test run, quickstart verification, and Graphify sync

- [X] T022 [P] Audit responsive layout at `390 px` mobile and `1366×768` desktop (`NFR-06`, token word-wrap & copy button) in `src/templates/public/request_receipt.html` and `src/templates/sales/token_manage.html`
- [X] T023 [P] Verify zero `print()` statements and zero plaintext/hash token logging (`NFR-08`) across `src/services/lookup_token_service.py`, `src/web/sales_tokens.py`, `src/api/v1/sales_requests.py`, and `src/web/public.py`
- [X] T024 Run full test suite (`pytest tests/ -q`) and verify 100% pass rate across all existing and new tests
- [X] T025 Execute end-to-end validation scenarios in `specs/010-public-request-confirmation/quickstart.md`
- [X] T026 Run `graphify update .` after implementation to keep `graphify-out/` knowledge graph synchronized

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Starts immediately (`T001`, `T002`)
- **Foundational (Phase 2)**: Depends on Setup (`T003` → `T004` → `T006` → `T007`; `T005` parallel after `T003`) — BLOCKS all user stories
- **User Story 1 (Phase 3 - MVP)**: Depends on Foundational (`T008` → `T009`–`T010`)
- **User Story 2 (Phase 4)**: Depends on Foundational & US1 (`T011`–`T012` → `T013` → `T014` → `T015`)
- **User Story 3 (Phase 5)**: Depends on Foundational (`T016`–`T017` → `T018`–`T021`; can run in parallel with US2)
- **Polish (Phase 6)**: Depends on completion of US1–US3

### Parallel Opportunities

- **Foundational**: `T005` (`schemas/lookup_token.py` & `service_request.py`) can run alongside `T004`/`T006`
- **US2**: `T011` (unit tests) and `T012` (integration tests) can run in parallel
- **US3**: `T016` (contract tests), `T017` (integration tests), `T018` (REST API), and `T019` (`token_manage.html`) can run in parallel
- **Polish**: `T022` and `T023` can run in parallel before `T024`–`T026`

---

## Parallel Example: User Story 3

```bash
# Write US3 tests and implement API/template in parallel:
Task: "T016 [P] [US3] Contract tests in tests/contract/test_sales_token_api.py"
Task: "T017 [P] [US3] Integration tests in tests/integration/test_public_confirmation_token.py"
Task: "T018 [P] [US3] REST API in src/api/v1/sales_requests.py & api_router.py"
Task: "T019 [P] [US3] Template src/templates/sales/token_manage.html"
```

---

## Implementation Strategy

### MVP First (User Story 1 + User Story 2)

1. Complete Phase 1 (Setup) + Phase 2 (Foundational)
2. Complete Phase 3 (US1) + Phase 4 (US2)
3. **STOP and VALIDATE**: Submitting a public request generates a 192-bit token stored hashed in DB and displayed once on `/requests/confirmation` with zero URL/log leaks

### Incremental Delivery

1. Setup + Foundational → `RequestLookupToken` + `LookupTokenAuditLog` + SHA-256 token service ready
2. Add **US1** → Confirmation receipt clarity & status distinction
3. Add **US2** → 192-bit lookup token issuance, one-time session display & failure safety
4. Add **US3** → `SAL`-only token revocation, re-issuance & `BR-17` audit trail
5. Polish → Responsive check (`390 px` & `1366×768`), log leak audit, full `pytest`, `quickstart.md`, and `graphify update .`
