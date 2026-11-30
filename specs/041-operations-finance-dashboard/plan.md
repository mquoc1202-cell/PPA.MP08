# Implementation Plan: Xem dashboard vận hành và tài chính cơ bản (ADM-05)

**Branch**: `041-operations-finance-dashboard` | **Date**: 2026-11-29 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/041-operations-finance-dashboard/spec.md)

## Summary

Nâng cấp `/dashboard` và bổ sung API `/api/v1/dashboard/summary` + `/api/v1/dashboard/drilldown/{metric_key}` theo `ADM-05` & `POL-ADM-002`:
- Tính toán đầy đủ chỉ số snapshot hiện tại và chỉ số phát sinh theo khoảng ngày (`Asia/Ho_Chi_Minh`) với phép đếm `DISTINCT`.
- Cô lập dữ liệu theo vai trò ngay từ tầng Service/API (không rò rỉ tổng tài chính cho `DSP`/`WHS`/`ADM`).
- Hỗ trợ drill-down mở danh sách chi tiết khớp 100% với số trên thẻ.

## Technical Context

**Language/Version**: Python 3.11+  
**Primary Dependencies**: FastAPI, SQLAlchemy ORM, Pydantic v2, Jinja2, Bootstrap 5.3 + Bootstrap Icons 1.11+  
**Storage**: SQLite  
**Testing**: pytest + httpx (`TestClient`)

## Constitution Check

- **I. Layered Architecture**: PASS — `DashboardRepository` -> `DashboardService` -> Router/Web.
- **IV. TDD**: PASS — Unit, contract, integration tests kiểm chứng phép đếm `DISTINCT`, lọc ngày `Asia/Ho_Chi_Minh` và role isolation.
- **V. Security**: PASS — Không lộ tổng tài chính qua API cho vai trò ngoài quyền.
- **VI. UI/UX Design System**: PASS — Kế thừa `base.html`, `theme.css`, 0px border-radius, BMW Design DNA.

## Project Structure

```text
src/
├── schemas/
│   └── dashboard.py                # Schemas chỉ số ADM-05 + drilldown
├── repositories/
│   └── dashboard_repo.py           # Truy vấn SQLAlchemy DISTINCT & snapshot/period metrics
├── services/
│   └── dashboard_service.py        # Role-scoped projection, timezone VN, drill-down
├── api/v1/
│   ├── dashboard.py                # GET /api/v1/dashboard/summary & /drilldown/{metric_key}
│   └── api_router.py
├── web/
│   └── dashboard.py                # Nâng cấp GET /dashboard dùng DashboardService
└── templates/dashboard/
    └── index.html                  # Giao diện KPI ADM-05 theo vai trò + bộ lọc ngày + drill-down
```
