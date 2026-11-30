# Implementation Plan: Public Website Content Management (PUB-05)

**Branch**: `012-public-content-management` | **Date**: 2026-11-27 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/012-public-content-management/spec.md)  
**Input**: Feature specification from `specs/012-public-content-management/spec.md`

## Summary

Xây dựng phân hệ **PUB-05 — Quản lý nội dung công khai (`ADM`)** hoàn thiện vòng đời nội dung của website công khai (`PUB-01`..`PUB-05`):
1. Mở rộng `UserRole` thêm vai trò **`ADM`** trong `src/models/user.py` (kèm migration SQLite an toàn cho bảng `users` trong `src/main.py` và seed tài khoản `adm_user`/`adm` trong `src/core/seed.py`), giữ nguyên ranh giới `ADM` không có quyền thao tác vận hành/kinh doanh của `DSP`/`SAL`/`MGR` (`NFR-01`).
2. Thêm thực thể lịch sử bất biến `PublicContentAuditLog` (`BR-17`) trong `src/models/public_content_audit.py`, mở rộng `PublicContentRepository` (tìm kiếm/lọc/phân trang, đếm trang `SERVICE` & `CONTACT` đang `PUBLISHED`) và xây dựng `CmsContentService` xử lý tạo/sửa/đổi trạng thái, bảo toàn `ServiceRequest` (`BR-16`), chặn ẩn trang dịch vụ cuối cùng (`FR-006`) hoặc xóa kênh liên hệ cuối cùng (`FR-007`), làm sạch HTML allowlist (`NFR-12`), và chế độ `Preview` (`ADM`-only).
3. Cung cấp bộ giao diện CMS nội bộ `/admin/public-contents*` kế thừa `base.html` (`0px` BMW Design DNA, responsive desktop `1366×768` `NFR-06`), mẫu xem trước `src/templates/public/content_preview.html` kế thừa `public_base.html`, API nội bộ `/api/v1/admin/public-contents*`, và middleware `Cache-Control: no-store` cho mọi endpoint CMS (`src/core/security.py`).

## Technical Context

**Language/Version**: Python 3.11+ (tested on Python 3.13.15)  
**Primary Dependencies**: FastAPI, SQLAlchemy 2.x ORM, Pydantic v2, Jinja2 Templates, Bootstrap 5 + Bootstrap Icons 1.11+, GSAP 3.12  
**Storage**: SQLite (`SessionLocal`, parameterized ORM queries, atomic audit log writes, SQLite migration in `src/main.py`)  
**Testing**: pytest + FastAPI `TestClient` (`httpx`)  
**Target Platform**: Web application (Internal Admin Desktop `1366×768` + Public Preview compatibility, timezone `Asia/Ho_Chi_Minh`)  
**Project Type**: Layered monolithic web application (`src/` + `tests/`)  
**Performance Goals**: Danh sách lọc/phân trang CMS < 2 giây (`NFR-04`, `NFR-06`)  
**Constraints**: `NFR-01` (`ADM` RBAC web & API), `BR-16` (no hard delete, preserve `ServiceRequest`), `BR-17` (audit log), `BR-18` (zero audit leak to public views), `NFR-12` (HTML XSS sanitization)  
**Scale/Scope**: Quản lý toàn bộ nội dung `HOME`, `ABOUT`, `SERVICE` (3 dịch vụ `GUIDE-PUB-001`), `FLEET_REF`, `WAREHOUSE_REF`, `PROCESS`, `FAQ` (`FAQ-PUB-001`), `CONTACT`, `CUSTOM`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Compliance Strategy | Gate Status |
|-----------|---------------------|-------------|
| **I. Layered Architecture & Separation of Concerns** | Routers (`src/web/admin_public_contents.py`, `src/api/v1/admin_public_contents.py`) chỉ validate Pydantic/Form và gọi `CmsContentService`; mọi truy vấn DB nằm trong `PublicContentRepository` & `PublicContentAuditRepository`; zero SQL/nghiệp vụ trong router hay Jinja2. | **PASS** (Pre & Post Design) |
| **II. State Machine Integrity & Immutable Audit Trail** | Không xóa cứng (`BR-16`), dùng `DRAFT`/`PUBLISHED`/`HIDDEN` với kiểm soát dịch vụ & liên hệ cuối; mọi thay đổi ghi đồng thời `PublicContentAuditLog` bất biến (`BR-17`). | **PASS** (Pre & Post Design) |
| **III. Strict Concurrency & ACID Booking** | Tạo/cập nhật/đổi trạng thái `PublicContent` và chèn `PublicContentAuditLog` thực hiện trong cùng transaction DB với rollback nếu lỗi constraint hoặc nghiệp vụ. | **PASS** (Pre & Post Design) |
| **IV. Test-Driven Verification (TDD)** | Viết unit, contract và integration test cho: tạo/sửa/xuất bản/ẩn, bảo toàn `ServiceRequest`, chặn ẩn dịch vụ cuối, chặn xóa/ẩn liên hệ cuối, khử XSS `NFR-12`, Preview `DRAFT`/`HIDDEN` cho `ADM` vs `404` cho `GST`, RBAC `ADM`-only & `ADM` bị chặn ở vận hành/kinh doanh (`NFR-01`), và `BR-17` audit trail. | **PASS** (Pre & Post Design) |
| **V. Security, Observability & Simplicity** | Không `print()`, dùng `logging`; kiểm tra `require_role(["ADM"])` ở backend trên mọi route web & API; bật `Cache-Control: no-store` cho `/admin/` và `/api/v1/admin/`; tái sử dụng `PublicContent` và `_AllowlistHTMLSanitizer`. | **PASS** (Pre & Post Design) |
| **VI. Unified Precision UI/UX Design System** | Các trang CMS trong `src/templates/admin/public_contents/` kế thừa `base.html` (`0px` radius, `theme.css`, Bootstrap Icons 1.11+, `thead.table-light`, empty state chuẩn `bi-inbox`); `content_preview.html` kế thừa `public_base.html`. | **PASS** (Pre & Post Design) |

## Project Structure

### Documentation (this feature)

```text
specs/012-public-content-management/
├── spec.md                              # Feature specification (US1-US4, FR-001..FR-012, SC-001..SC-006)
├── checklists/requirements.md           # Quality checklist (16/16 pass)
├── plan.md                              # This file
├── research.md                          # Phase 0 architectural decisions
├── data-model.md                        # UserRole.ADM, PublicContentAuditLog & CMS DTOs
├── quickstart.md                        # E2E UAT validation scenarios
└── contracts/
    └── cms-public-content-contract.yaml # SSR + JSON API contract (ADM RBAC)
```

### Source Code (repository root)

```text
src/
├── core/
│   ├── security.py                      # Apply no-store headers to /api/v1/admin/* too
│   └── seed.py                          # Seed ADM demo accounts (adm_user, adm)
├── models/
│   ├── __init__.py                      # Export PublicContentAuditLog
│   ├── user.py                          # Add UserRole.ADM & update ck_user_role_valid CHECK
│   └── public_content_audit.py          # New model PublicContentAuditLog (BR-17)
├── schemas/
│   └── cms_content.py                   # Pydantic v2 CMS create/update/status/detail/preview DTOs
├── repositories/
│   ├── public_content_repo.py           # Add CMS list/filter/paginate, slug check, count published service/contact
│   └── public_content_audit_repo.py     # Data access for PublicContentAuditLog (append + list by content_id)
├── services/
│   ├── public_content_service.py        # Reuse sanitize_html & strengthen plain-text NFR-12 checks
│   └── cms_content_service.py           # CmsContentService: CRUD, publish/hide guards, preview, BR-17 audit
├── api/v1/
│   ├── api_router.py                    # Register admin_public_contents_router
│   └── admin_public_contents.py         # REST endpoints /api/v1/admin/public-contents* (ADM only)
├── web/
│   ├── auth.py                          # Default redirect after login: ADM -> /admin/public-contents
│   └── admin_public_contents.py         # SSR CMS routes /admin/public-contents* (ADM only)
├── main.py                              # Auto-migrate users CHECK for ADM + mount web_admin_cms_router
└── templates/
    ├── base.html                        # Add ADM-only "Nội Dung Website (CMS)" navbar link + ADM badge style
    ├── admin/
    │   └── public_contents/
    │       ├── list.html                # Paginated filterable CMS list + status quick actions + modal
    │       ├── form.html                # Create form preserving entered inputs on 400 error
    │       └── detail.html              # Edit form + structured contact/FAQ fields + BR-17 audit history
    └── public/
        └── content_preview.html         # Preview template inheriting public_base.html with ADM notice

tests/
├── conftest.py                          # Mount web_admin_cms_router & seed adm_test in seed_test_users
├── unit/
│   └── test_cms_content_service.py      # Unit tests: guards (last service/contact), XSS NFR-12, audit BR-17
├── contract/
│   └── test_admin_cms_api.py            # Contract tests: NFR-01 RBAC (ADM vs DSP/SAL/MGR/401), CRUD/status/preview
└── integration/
    └── test_admin_cms_workflow.py       # E2E tests: ADM UI workflow, preview DRAFT, ServiceRequest preserved BR-16
```

**Structure Decision**: Duy trì hoàn toàn kiến trúc phân tầng chuẩn của hệ thống (`models` -> `repositories` -> `services` -> `web`/`api`), tách riêng giao diện quản trị `/admin/public-contents` cho vai trò `ADM` khỏi các trang công khai và nghiệp vụ vận hành/kinh doanh.

## Complexity Tracking

*Không có ngoại lệ hay vi phạm Hiến pháp — toàn bộ Gate đạt PASS.*
