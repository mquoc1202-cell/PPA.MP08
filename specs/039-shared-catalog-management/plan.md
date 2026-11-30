# Implementation Plan: Quản lý danh mục dùng chung (ADM-03)

**Branch**: `039-shared-catalog-management` | **Date**: 2026-11-29 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/039-shared-catalog-management/spec.md)
**Input**: Feature specification from `/specs/039-shared-catalog-management/spec.md`

## Summary

Xây dựng phân hệ Quản lý danh mục dùng chung (`ADM-03`) cho vai trò `ADM`:
- Quản trị danh mục `VEHICLE_TYPE` (loại xe) và `CARGO_UNIT` (đơn vị đếm hàng): thêm mới, sửa tên/mô tả, chuyển `ACTIVE` ↔ `INACTIVE` (không sửa `code`, không hard delete `BR-16`).
- Bảo vệ 3 loại dịch vụ cố định (`FREIGHT`, `RENTAL`, `WAREHOUSE`) luôn `ACTIVE`, không cho phép vô hiệu hóa.
- Bảo vệ tính toàn vẹn đơn vị đã giao dịch: chặn đổi tên/ý nghĩa `CARGO_UNIT` đã phát sinh giao dịch trong kho hoặc yêu cầu.
- Duy trì thông tin kho trung chuyển & đầu mối liên hệ dùng chung (`SharedFacilityConfig`) và lưu nhật ký kiểm toán `CatalogAuditLog` (`BR-17`).

## Technical Context

**Language/Version**: Python 3.11+  
**Primary Dependencies**: FastAPI, SQLAlchemy ORM, Pydantic v2, Jinja2, Bootstrap 5.3 + Bootstrap Icons 1.11+  
**Storage**: SQLite (`freight.db` / in-memory SQLite cho pytest)  
**Testing**: pytest + httpx (`TestClient`)  
**Target Platform**: Web SSR (`/admin/catalogs`) + REST API (`/api/v1/admin/catalogs`)  
**Project Type**: Layered monolithic web application  
**Performance Goals**: Dưới 2s đọc / 3s ghi (`NFR-04`)  
**Constraints**: Tuân thủ `AGENTS.md` và `.specify/memory/constitution.md` (0px border-radius, BMW Design DNA, không `print()`, không SQL ngoài Repository)  
**Scale/Scope**: 1 công ty, 1 kho trung chuyển, 3 dịch vụ cố định

## Constitution Check

- **I. Layered Architecture**: PASS — Router -> `SharedCatalogService` -> `SharedCatalogRepository`.
- **II. State Machine & Audit Trail**: PASS — Không hard delete (`BR-16`), ghi `CatalogAuditLog` cho mọi thay đổi (`BR-17`).
- **III. Concurrency & ACID**: PASS — Kiểm tra `expected_updated_at` chống ghi đè đồng thời trong transaction.
- **IV. TDD**: PASS — Unit, contract và integration tests bao phủ đầy đủ ADM-03.
- **V. Security & Observability**: PASS — Chặn non-ADM với `403`, dùng `logging` chuẩn.
- **VI. UI/UX Design System**: PASS — Kế thừa `base.html`, `theme.css`, 0px border-radius, Bootstrap Icons 1.11+.

## Project Structure

```text
src/
├── models/
│   └── shared_catalog.py           # SharedCatalogItem, SharedFacilityConfig, CatalogAuditLog
├── schemas/
│   └── shared_catalog.py           # Pydantic schemas validation
├── repositories/
│   └── shared_catalog_repo.py      # Data access + check unit usage in transactions + audit
├── services/
│   └── shared_catalog_service.py   # Business rules ADM-03 + seed defaults
├── api/v1/
│   ├── admin_catalogs.py           # REST API /api/v1/admin/catalogs/*
│   └── api_router.py
├── web/
│   └── admin_catalogs.py           # SSR /admin/catalogs/*
├── templates/
│   ├── base.html                   # Menu Danh Mục Dùng Chung cho ADM
│   └── admin/catalogs/
│       └── index.html              # Quản trị danh mục, kho/liên hệ và audit log
└── main.py                         # Đăng ký web router + seed defaults
```

## Complexity Tracking

Không có vi phạm Hiến pháp cần ngoại lệ.
