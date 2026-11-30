# Quickstart Validation Guide: Public Website Content Management (PUB-05)

**Feature**: `012-public-content-management` (`PUB-05`)

## Prerequisites

- Python 3.11+ environment with project dependencies installed.
- PUB-01 (`public_contents`) and PUB-02/03/04 (`service_requests`, `request_lookup_tokens`) completed.

## Validation Scenarios

1. **Scenario 1 — RBAC `ADM` Isolation (`US3`, `NFR-01`)**:
   - Unauthenticated request to `/admin/public-contents` -> redirects `303 /login`; `/api/v1/admin/public-contents` -> `401`.
   - Login as `dsp_test`, `sal_test`, or `mgr_test` -> access to `/admin/public-contents`, preview, and `/api/v1/admin/public-contents/*` returns `403 Forbidden`.
   - Login as `adm_test` -> granted access to CMS routes, while attempts to operate `DSP` truck/dispatch endpoints or `SAL` token reissue return `403`.
2. **Scenario 2 — Create / Edit / Publish / Hide Lifecycle & Preserved Requests (`US1`, `BR-16`)**:
   - Submit a `ServiceRequest` while `SERVICE` page (`FREIGHT`) is `PUBLISHED`.
   - As `ADM`, create a new `CUSTOM` `DRAFT` page -> `GET /pages/{slug}` by guest returns `404`.
   - Publish (`PUBLISHED`) -> `GET /pages/{slug}` returns `200`.
   - Set `RENTAL` service page to `HIDDEN` (while `FREIGHT` & `WAREHOUSE` stay `PUBLISHED`) -> guest `GET /services/{slug}` returns `404`, while existing `ServiceRequest` records remain completely intact.
3. **Scenario 3 — Last Service & Last Contact Channel Guardrails (`US2`, `FR-006`, `FR-007`)**:
   - Hide 2 of 3 `SERVICE` pages so only 1 `PUBLISHED` `SERVICE` remains. Attempt to hide or draft that final `PUBLISHED` `SERVICE` page -> blocked (`400`) with clear error message; status stays `PUBLISHED`.
   - Edit the only `PUBLISHED` `CONTACT` page and clear both `hotline` and `email` (or try hiding the last `PUBLISHED` `CONTACT` page) -> blocked (`400`); website retains active contact info.
4. **Scenario 4 — HTML XSS Sanitization (`NFR-12`) & Preview (`US3`) & Audit Log (`US4`, `BR-17`, `BR-18`)**:
   - Create/edit a `DRAFT` page with `<strong>Dịch vụ mới</strong><script>alert(1)</script><img src=x onerror="evil()">`.
   - Verify `Preview` as `ADM` renders `<strong>Dịch vụ mới</strong>` with `<script>` and `onerror=` stripped (`0` XSS execution); guest direct route remains `404`.
   - Verify `PublicContentAuditLog` records `CREATED`, `UPDATED`, `PUBLISHED` with `actor_username="adm_test"`, `Asia/Ho_Chi_Minh` timestamp, and `previous_status -> new_status`, while public pages expose zero `actor_username` / `updated_by` metadata (`BR-18`).

## Automated Verification Command

```powershell
pytest tests/unit/test_cms_content_service.py tests/contract/test_admin_cms_api.py tests/integration/test_admin_cms_workflow.py -v
pytest tests/ -q
```
