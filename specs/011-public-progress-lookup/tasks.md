---

description: "Task list for Public Service & Order Progress Lookup (PUB-04)"
---

# Tasks: Public Service & Order Progress Lookup (PUB-04)

**Input**: Design documents from `specs/011-public-progress-lookup/`
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/011-public-progress-lookup/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/011-public-progress-lookup/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/011-public-progress-lookup/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/011-public-progress-lookup/data-model.md), [public-lookup-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/011-public-progress-lookup/contracts/public-lookup-contract.yaml), [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/011-public-progress-lookup/quickstart.md)

**Tests**: Automated unit, contract, and integration test tasks are explicitly included per Constitution Principle IV (`TDD`), `NFR-03`, `BR-18`, and `PUB-04` UAT deliverables.

**Organization**: Tasks are grouped by user story (`US1`–`US4`) in priority order so each slice can be built and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: User story mapping (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- Every task references exact repository file paths and cites canonical `data-model.md` `Entity.field` definitions where applicable.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Verify current baseline and configure `no-store` cache middleware for PUB-04 routes.

- [X] T001 Verify PUB-01/PUB-02/PUB-03 baseline tests pass (`pytest tests/unit/test_lookup_token_service.py tests/contract/test_sales_token_api.py tests/integration/test_public_confirmation_token.py -q`)
- [X] T002 [P] Update `setup_security_middleware` in `src/core/security.py` to enforce `apply_no_cache_headers` (`Cache-Control: no-store`) on `/lookup` SSR responses and `/api/v1/public/lookup` JSON responses (`NFR-03`)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Schema extensions, SQLite migration, `LookupAttemptLog` model, strict `BR-18` schemas, and repository queries required before any user story phase.

**⚠️ CRITICAL**: No user story implementation can begin until this phase is complete.

- [X] T003 Extend `ServiceRequest` in `src/models/service_request.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/011-public-progress-lookup/data-model.md) (`ServiceRequest.order_code`, `ServiceRequest.linked_trip_id`) and optional `trip` relationship (`BR-05` 1-to-1 invariant)
- [X] T004 [P] Extend `RequestLookupToken` in `src/models/lookup_token.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/011-public-progress-lookup/data-model.md) (`RequestLookupToken.expires_at`) for optional token expiration checks (`NFR-03`)
- [X] T005 [P] Create `LookupAttemptLog` SQLAlchemy model in `src/models/lookup_attempt.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/011-public-progress-lookup/data-model.md) (`LookupAttemptLog.id`, `LookupAttemptLog.client_ip`, `LookupAttemptLog.attempted_at`) and export `LookupAttemptLog` in `src/models/__init__.py`
- [X] T006 Add safe idempotent SQLite column auto-migration in `src/main.py` (`lifespan`) for `service_requests.order_code`, `service_requests.linked_trip_id`, and `request_lookup_tokens.expires_at` on existing local databases
- [X] T007 [P] Create Pydantic v2 schemas in `src/schemas/progress_lookup.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/011-public-progress-lookup/data-model.md) (`PublicLookupRequest.lookup_code`, `PublicLookupRequest.lookup_token`, `PublicMilestoneItem.title`, `PublicMilestoneItem.stage_code`, `PublicMilestoneItem.occurred_at_display`, `PublicMilestoneItem.detail`, `PublicSupportInfo`, `PublicProgressView`)
- [X] T008 [P] Create `LookupAttemptRepository` in `src/repositories/lookup_attempt_repo.py` (`count_recent_failures_by_ip`, `record_failure`) and extend `ServiceRequestRepository` in `src/repositories/service_request_repo.py` with `get_by_request_or_order_code` eagerly loading `trip`, `events`, and `issues`

**Checkpoint**: Foundation ready — PUB-04 data access, schema contracts, and models are ready for user story implementation.

---

## Phase 3: User Story 1 - Tra cứu tiến độ công khai bằng mã yêu cầu hoặc mã đơn và token hợp lệ (Priority: P1) 🎯 MVP

**Goal**: Enable unauthenticated guests (`GST`) to look up progress via either `REQ-...` or linked `ORD-...` using the same secret token (`BR-05`), displaying unified public status, order code if created, and chronological actual milestones (`Asia/Ho_Chi_Minh`) without fabricated GPS data.

**Independent Test**: Submit valid `request_code + token` and `order_code + token` (same token) for a linked `ServiceRequest` + `Trip`; verify both return HTTP `200` with identical order code, status, and chronological milestones, and newly appended `TripEvent` rows immediately appear on the next lookup.

### Implementation for User Story 1

- [X] T009 [US1] Create `ProgressLookupService` in `src/services/progress_lookup_service.py` implementing code normalization, lookup across `request_code`/`order_code` (`BR-05`), active non-expired token verification (`LookupTokenService.verify_token`, `RequestLookupToken.expires_at`), and chronological projection of `ServiceRequest` + live `Trip`/`TripEvent`/`TripIssue` milestones in `Asia/Ho_Chi_Minh` without fake GPS locations
- [X] T010 [P] [US1] Create `POST /api/v1/public/lookup` router in `src/api/v1/public_lookup.py` returning `ApiResponse[PublicProgressView]` per [public-lookup-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/011-public-progress-lookup/contracts/public-lookup-contract.yaml) and register `public_lookup_router` in `src/api/v1/api_router.py`
- [X] T011 [P] [US1] Create public lookup template `src/templates/public/lookup.html` inheriting `src/templates/public_base.html` (`0px` BMW Design DNA, Bootstrap Icons 1.11+, GSAP `.gsap-reveal`, request/order code form posting to `/lookup`, unified progress summary card, and chronological milestone timeline)
- [X] T012 [US1] Add `GET /lookup` and `POST /lookup` SSR routes in `src/web/public.py` forwarding POST form `lookup_code` and `lookup_token` to `ProgressLookupService` (never accepting token via URL query parameters)

### Tests for User Story 1

- [X] T013 [P] [US1] Add unit tests in `tests/unit/test_progress_lookup_service.py` covering no-order request lookup, `REQ-...` & `ORD-...` shared-token lookup (`BR-05`), `Asia/Ho_Chi_Minh` milestone ordering, and immediate visibility of newly recorded `TripEvent`/`TripIssue` updates
- [X] T014 [P] [US1] Add contract tests in `tests/contract/test_public_lookup_api.py` covering `POST /api/v1/public/lookup` `200` responses for both request code and order code plus `Cache-Control: no-store` headers

**Checkpoint**: User Story 1 delivers end-to-end public progress lookup via both SSR web form and JSON API.

---

## Phase 4: User Story 2 - Khoanh vùng dữ liệu công khai nghiêm ngặt và an toàn đầu vào (Priority: P1)

**Goal**: Strictly enforce `BR-18`, `POL-PUB-002`, and `NFR-12` at service/schema boundaries so zero internal notes, financial values, PII (`phone`, `email`, `customer_name`, `client_ip`), driver/truck details, internal evidence, or token hashes appear in JSON or HTML responses, and XSS/script inputs are neutralized.

**Independent Test**: Populate internal notes, `client_ip`, customer PII, driver license/phone, truck plate, and raw `TripIssue.description`/`handled_by` in DB; query `/api/v1/public/lookup` and `/lookup` and assert zero forbidden strings leak in raw response text; verify `<script>` input is safely rejected/escaped.

### Implementation for User Story 2

- [X] T015 [US2] Harden `BR-18` allowlist projection in `src/services/progress_lookup_service.py` and `src/schemas/progress_lookup.py` using vetted public stage/milestone dictionaries (excluding raw `TripIssue.description`, `TripIssue.handled_by`, `TripEvent.notes`, `Truck`, `Driver`, `TripEvidence`, PII, and `client_ip`)
- [X] T016 [P] [US2] Enforce `NFR-12` dangerous script/HTML pattern rejection and trimmed length checks on `PublicLookupRequest.lookup_code` and `PublicLookupRequest.lookup_token` in `src/schemas/progress_lookup.py` and SSR error handling in `src/web/public.py`

### Tests for User Story 2

- [X] T017 [P] [US2] Add `BR-18` response-isolation and `NFR-12` script-injection tests in `tests/unit/test_progress_lookup_service.py`, `tests/contract/test_public_lookup_api.py`, and `tests/integration/test_public_progress_lookup.py` asserting zero internal/PII/driver/truck/token-hash values leak in raw JSON or rendered HTML

**Checkpoint**: All lookup outputs strictly satisfy `BR-18`, `POL-PUB-002`, and `NFR-12`.

---

## Phase 5: User Story 3 - Chống dò mã bằng thông báo chung & Chặn tạm khi vượt ngưỡng thử sai (Priority: P1)

**Goal**: Return one identical generic `404` failure message for unknown code, wrong token, revoked token, and expired token (preventing enumeration oracles), and enforce temporary blocking (`429`) after 10 failed lookup attempts per IP within 15 minutes (`NFR-03`) without affecting access to public info pages.

**Independent Test**: Compare exact HTTP status and body across all 4 failure modes (`not found`, `wrong token`, `REVOKED`, `expired`); submit 10 failing lookups from one IP and confirm the 11th returns `429` while `GET /`, `/services`, `/faq`, `/contact` remain `200 OK`.

### Implementation for User Story 3

- [X] T018 [US3] Implement uniform anti-oracle `EntityNotFoundError` / `PublicLookupFailedError` (`404`) and `NFR-03` IP failure throttling (`count_recent_failures_by_ip >= 10` in 15 min -> `RateLimitExceededError` before token verification) in `src/services/progress_lookup_service.py`
- [X] T019 [US3] Wire uniform `404` and `429` error handling in `src/api/v1/public_lookup.py` and `src/web/public.py` (ensuring `LookupAttemptLog` only gates lookup routes and never blocks public website informational pages)

### Tests for User Story 3

- [X] T020 [P] [US3] Add anti-oracle equivalence and IP rate-limit unit/contract tests in `tests/unit/test_progress_lookup_service.py` and `tests/contract/test_public_lookup_api.py` covering all 4 failure states, 10-failure threshold -> 11th blocked (`429`), and 15-minute window recovery
- [X] T021 [P] [US3] Add integration test in `tests/integration/test_public_progress_lookup.py` verifying a rate-limited IP (`429` on `/lookup`) can still browse `/`, `/about`, `/services`, `/faq`, and `/contact` (`200 OK`)

**Checkpoint**: `NFR-03` brute-force protection and anti-oracle guarantee verified end-to-end.

---

## Phase 6: User Story 4 - Trải nghiệm tra cứu rõ ràng, nhất quán FAQ/Policy, Bộ dữ liệu UAT và Tương thích thiết bị (Priority: P2)

**Goal**: Make public lookup discoverable from website navigation and receipt confirmation, include clear `FAQ-PUB-001`/`POL-PUB-002` user guidance, keep tokens out of URLs and logs (`NFR-03`, `NFR-08`), ensure responsive desktop (`1366×768`) and mobile (`390 px`) layout (`NFR-06`), and seed reproducible UAT representative profiles.

**Independent Test**: Verify nav link in `public_base.html` and CTA on `/requests/confirmation` without URL tokens; test responsive layout structure; verify `caplog` contains zero plaintext/hash tokens; verify `seed_initial_data` populates active, no-order, revoked, and expired UAT lookup profiles.

### Implementation for User Story 4

- [X] T022 [P] [US4] Add **"Tra Cứu Tiến Độ"** nav link (`/lookup`) in `src/templates/public_base.html` and add `/lookup` CTA button (without token in URL) in `src/templates/public/request_receipt.html` respecting responsive `1366×768` and `390 px` bounds (`NFR-06`)
- [X] T023 [P] [US4] Add clear `FAQ-PUB-001` / `POL-PUB-002` guidance section in `src/templates/public/lookup.html` explaining request code vs order code (`BR-05`), secret token custody, and contacting `SAL` when lost or revoked
- [X] T024 [US4] Implement idempotent `seed_public_uat_lookup_samples` in `src/core/seed.py` (called from `seed_initial_data`) seeding representative UAT profiles: `REQ-UAT-ACTIVE-001` + `ORD-UAT-2026-001` (with `Trip` & milestones), `REQ-UAT-NEW-002` (no order), `REQ-UAT-REVOKED-003` (`REVOKED`), and `REQ-UAT-EXPIRED-004` (`expires_at` in past)

### Tests for User Story 4

- [X] T025 [P] [US4] Add integration tests in `tests/integration/test_public_progress_lookup.py` verifying zero token in URL/logs (`caplog` `NFR-08`), `Cache-Control: no-store`, nav & receipt CTA reachability, responsive structure (`NFR-06`), and UAT representative profile lookups (`seed_public_uat_lookup_samples`)

**Checkpoint**: All 4 user stories, UX guidance, security logging rules, and UAT data requirements are complete.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Final static checks, full regression verification, and knowledge graph synchronization.

- [X] T026 Check OpenAPI `/openapi.json` includes `/api/v1/public/lookup` schema and confirm zero `print()` statements across all PUB-04 `src/` files
- [X] T027 Run full test suite (`pytest tests/ -q`) and validate all scenarios in [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/011-public-progress-lookup/quickstart.md)
- [X] T028 Run `graphify update .` to update `graphify-out/` knowledge graph after completing PUB-04 changes

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)** → **Foundational (Phase 2)** (BLOCKING) → **User Stories (Phase 3–6)** → **Polish (Phase 7)**.
- User Stories priority execution order:
  - **US1 (P1 - MVP)** first (`T009`–`T014`) establishes the lookup core, endpoints, and template.
  - **US2 (P1)** (`T015`–`T017`) and **US3 (P1)** (`T018`–`T021`) harden `BR-18`/`NFR-12` isolation and `NFR-03` anti-oracle/rate limiting right on top of `ProgressLookupService`.
  - **US4 (P2)** (`T022`–`T025`) finishes navigation, `FAQ-PUB-001` UX, and UAT seeding.

### Parallel Opportunities

- Phase 2: `T004`, `T005`, `T007`, `T008` touch distinct files and can run in parallel after `T003` (`ServiceRequest` link fields).
- Phase 3 (`US1`): `T010`, `T011`, `T013`, `T014` can run in parallel cleanly around `T009`/`T012`.
- Phase 4 & 5 (`US2`/`US3`): Test tasks (`T017`, `T020`, `T021`) touch separate concerns and can execute alongside validation hardening (`T016`).
- Phase 6 (`US4`): `T022`, `T023`, `T024`, `T025` operate on separate template/seed/test files and can be batched cleanly.

---

## Implementation Strategy

### MVP First (User Story 1 Only)
1. Complete Phase 1 & Phase 2 (`T001`–`T008`).
2. Complete Phase 3 (`T009`–`T014`) and verify lookup by both `REQ-...` and `ORD-...` works end-to-end.
3. Layer `US2` (`BR-18`, `NFR-12`), `US3` (`NFR-03` anti-oracle & rate limit), and `US4` (navigation, guidance, UAT seed), followed by Phase 7 full regression + `graphify update .`.
