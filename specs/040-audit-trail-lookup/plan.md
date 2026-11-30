# Implementation Plan: Tra cứu lịch sử thao tác (ADM-04)

**Branch**: `040-audit-trail-lookup` | **Date**: 2026-11-29 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/040-audit-trail-lookup/spec.md)

## Summary

Xây dựng trung tâm Tra cứu lịch sử thao tác (`ADM-04`) bất biến, read-only cho `MGR` và `ADM`:
- Tổng hợp dữ liệu audit nghiệp vụ từ 11 bảng audit bất biến hiện có (`AuditLookupRepository`).
- Hỗ trợ lọc theo `entity_type`, `entity_code`, `actor`, `action`, `from_date`..`to_date` (`Asia/Ho_Chi_Minh`), phân trang.
- Sanitize văn bản chống HTML/script, không chứa secret/token/mật khẩu, gán `audit_category="BUSINESS_AUDIT"`, và chỉ trả `source_url` khi vai trò người xem có quyền truy cập đối tượng nguồn.
- Không có bất kỳ endpoint/UI sửa hoặc xóa audit.

## Technical Context

**Language/Version**: Python 3.11+  
**Primary Dependencies**: FastAPI, SQLAlchemy ORM, Pydantic v2, Jinja2, Bootstrap 5.3 + Bootstrap Icons 1.11+  
**Storage**: SQLite (read-only queries trên các bảng audit hiện có)  
**Testing**: pytest + httpx (`TestClient`)  
**Target Platform**: Web SSR (`/audit-logs`) + REST API (`/api/v1/audit-logs`)  
**Constraints**: Tuân thủ `AGENTS.md` và `.specify/memory/constitution.md`

## Constitution Check

- **I. Layered Architecture**: PASS — Router -> `AuditLookupService` -> `AuditLookupRepository`.
- **II. Immutable Audit Trail**: PASS — Hoàn toàn read-only, không có endpoint PUT/PATCH/DELETE.
- **IV. TDD**: PASS — Unit, contract và integration tests bao phủ lọc, sanitize XSS, quyền truy cập và `source_url`.
- **V. Security & Observability**: PASS — Chặn `SAL`/`DSP`/`WHS`/`FIN`/`GST`, không lộ secret/token/mật khẩu.
- **VI. UI/UX Design System**: PASS — Kế thừa `base.html`, `theme.css`, 0px border-radius, Empty State chuẩn.

## Project Structure

```text
src/
├── schemas/
│   └── audit_lookup.py             # UnifiedAuditEntry, AuditLookupResponse
├── repositories/
│   └── audit_lookup_repo.py        # Tổng hợp từ 11 bảng audit nghiệp vụ hiện có
├── services/
│   └── audit_lookup_service.py     # Lọc, timezone Asia/Ho_Chi_Minh, sanitize, role-aware source_url
├── api/v1/
│   ├── audit_logs.py               # GET /api/v1/audit-logs (chỉ MGR, ADM)
│   └── api_router.py
├── web/
│   └── audit_logs.py               # GET /audit-logs (chỉ MGR, ADM)
├── templates/
│   ├── base.html                   # Menu Lịch Sử Thao Tác cho MGR và ADM
│   └── audit/
│       └── list.html               # Giao diện tra cứu & lọc audit nghiệp vụ
└── main.py                         # Đăng ký web router
```
