# Implementation Plan: Xuất danh sách báo cáo (ADM-06)

**Branch**: `042-report-csv-export` | **Date**: 2026-11-29 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/042-report-csv-export/spec.md)

## Summary

Xây dựng module Xuất danh sách báo cáo CSV (`ADM-06`):
- Hỗ trợ 4 loại báo cáo (`ORDERS`, `VEHICLE_SCHEDULE`, `INVENTORY`, `RECEIVABLES`) với kiểm tra quyền từng loại ở backend.
- Hỗ trợ bộ lọc trạng thái, từ khóa, khoảng ngày (`Asia/Ho_Chi_Minh`) và phạm vi `ALL` / `PAGE`.
- Xuất `UTF-8 BOM` kèm metadata (loại báo cáo, điều kiện lọc, thời điểm xuất), dòng tổng đối chiếu và làm an toàn chống CSV/Formula Injection (`=`, `+`, `-`, `@`, `\t`, `\r`).
- Lưu nhật ký `ReportExportAuditLog` (`BR-17`) và tích hợp tra cứu trong `ADM-04`.

## Project Structure

```text
src/
├── models/
│   ├── report_export_audit.py      # ReportExportAuditLog
│   └── __init__.py
├── schemas/
│   └── report_export.py            # ReportType, ExportScope, ReportExportAuditItem
├── repositories/
│   └── report_export_repo.py       # Truy vấn 4 loại báo cáo + ghi ReportExportAuditLog
├── services/
│   └── report_export_service.py    # RBAC theo loại báo cáo, CSV sanitizer, tổng đối chiếu
├── api/v1/
│   ├── reports.py                  # GET /api/v1/reports/export
│   └── api_router.py
├── web/
│   └── reports.py                  # GET /reports/export (trang xuất báo cáo + tải CSV)
├── templates/
│   ├── base.html                   # Menu Xuất Báo Cáo cho MGR, SAL, DSP, WHS, FIN
│   └── reports/
│       └── export.html
└── main.py
```
