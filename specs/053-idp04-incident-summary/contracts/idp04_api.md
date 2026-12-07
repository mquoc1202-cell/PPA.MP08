# API & SSR Contracts: IDP-04 Tóm Tắt Chứng Từ Và Sự Cố

**Feature**: `053-idp04-incident-summary` | **Date**: 2026-12-03

## 1. REST API (`/api/v1/ai/idp-04`)

### 1.1 Tạo bản tóm tắt chứng từ / sự cố 5 phần
- **Endpoint**: `POST /api/v1/ai/idp-04/summarize`
- **Role**: `SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`
- **Request Body**: `{"job_id": 1, "trip_issue_id": null, "extra_notes": null}`
- **Response `200 OK`**: `IdpSummaryResponse` (gồm 5 phần, `key_metrics` neo `source_span`/`source_ref`, không chứa kết luận trách nhiệm/bồi thường/duyệt phụ phí).

### 1.2 Sửa và lưu thành ghi chú nội bộ
- **Endpoint**: `POST /api/v1/ai/idp-04/summaries/{summary_id}/save-note`
- **Role**: `SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`
- **Request Body**: `{"final_summary_text": "...", "version": 1}`
- **Guard**: Kiểm tra `version` (409 nếu xung đột), chặn câu kết luận trách nhiệm/bồi thường/duyệt phụ phí.

### 1.3 Thống kê chất lượng IDP-04
- **Endpoint**: `GET /api/v1/ai/idp-04/metrics`
- **Role**: `MGR`, `ADM` (403 với vai trò khác)

## 2. SSR Routes (`src/web/idp.py`)
- `POST /idp/jobs/{job_id}/summarize`: Tạo bản tóm tắt 5 phần và redirect `303` về `/idp?job_id={job_id}`.
- `POST /idp/summaries/{summary_id}/save-note`: Lưu nội dung chỉnh sửa thành ghi chú nội bộ.
