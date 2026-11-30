# Implementation Plan: Lập và Kiểm Tra Báo Giá Dịch Vụ (SAL-04)

**Branch**: `016-service-quotation` | **Date**: 2026-11-28 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/016-service-quotation/spec.md)  
**Input**: Feature specification from `/specs/016-service-quotation/spec.md`

## Summary

Triển khai module **SAL-04: Lập và kiểm tra báo giá** theo kiến trúc phân tầng của dự án:
1. Xây dựng mô hình `Quote`, `QuoteLine` và `QuoteAuditLog` đáp ứng `BR-01` (mã `QUO-YYYYMMDD-XXXXXX`), `BR-02` (khóa loại dịch vụ khớp yêu cầu), `BR-03` (tính toán `Decimal` + làm tròn `ROUND_HALF_UP` đến đồng, không dùng `float`), `BR-04` (tính `EXPIRED` khi đọc qua `23:59:59 Asia/Ho_Chi_Minh`, duy nhất 1 bản `SENT` chờ phản hồi bằng cơ chế `SUPERSEDED` bản cũ khi phát hành bản mới), và `BR-17` audit trail.
2. Triển khai `QuoteService` kiểm soát toàn bộ điều kiện hợp lệ ở backend (tạo/sửa chỉ trên `DRAFT` kèm khóa lạc quan `version`, phát hành kiểm tra khách `ACTIVE`, đủ thông tin dịch vụ, còn hạn hiệu lực và chuyển đồng bộ `ServiceRequest` sang `QUOTING` trong 1 transaction nguyên tử `NFR-05`).
3. Triển khai xuất tài liệu PDF mẫu `TPL-SAL-001` bằng `pymupdf` (`insert_htmlbox` hỗ trợ đầy đủ Unicode tiếng Việt trong bộ nhớ RAM), cùng REST API `/api/v1/sales/quotes*`, giao diện SSR `/sales/quotes*`, nút liên kết từ `/sales/requests/{code}` và menu điều hướng `Báo Giá`.
4. Bảo đảm kiểm soát quyền `NFR-01` (`SAL` đọc+ghi, `MGR` chỉ đọc/tải PDF, các vai trò khác `403`) và cách ly hoàn toàn khỏi cổng tra cứu công khai `PUB-04` (`BR-18`).

## Technical Context

**Language/Version**: Python 3.11+ (cài đặt thực tế Python 3.13)  
**Primary Dependencies**: FastAPI, SQLAlchemy Core/ORM, Pydantic v2, Jinja2, Bootstrap 5 + Bootstrap Icons 1.11+, `PyMuPDF` (`import pymupdf`, đã cài sẵn trong môi trường để xuất PDF UTF-8)  
**Storage**: SQLite (`Base.metadata.create_all()` tạo các bảng mới `quotes`, `quote_lines`, `quote_audit_logs` an toàn, không sửa phá vỡ bảng hiện hữu)  
**Testing**: pytest + httpx / FastAPI `TestClient` + `pymupdf` (xác minh nội dung PDF sinh ra trong test)  
**Target Platform**: Windows / Linux web server (Uvicorn)  
**Project Type**: Monolithic Layered Web Application (`Router -> Service -> Repository -> DB`)  
**Performance Goals**: Tuân thủ `NFR-04` và `NFR-06` (phân trang, lọc, render 1366×768 không tràn ngang)  
**Constraints**: Tuân thủ hiến pháp dự án v1.2.1 (`0px` border-radius BMW Design DNA, cấm `float` tính tiền tệ, cấm `print()`, cấm SQL ngoài Repository, `Asia/Ho_Chi_Minh`, cấm lộ dữ liệu giá qua `PUB-04`)  
**Scale/Scope**: Bổ sung 3 bảng mới, 1 repository, 1 service nghiệp vụ + PDF renderer, API router, SSR router và 3 template Jinja2 (`list.html`, `form.html`, `detail.html`).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Nguyên tắc Hiến pháp | Trạng thái Pre-Design | Kiểm chứng Post-Design (Phase 1) |
|---|---|---|
| I. Layered Architecture & Separation of Concerns | PASS | Toàn bộ tính toán `Decimal` `BR-03`, kiểm tra `BR-02`/`BR-04`, chuyển trạng thái và sinh PDF đặt tại `QuoteService` / `QuoteRepository`; router chỉ parse input và gọi service. |
| II. State Machine Integrity & Immutable Audit Trail | PASS | Chỉ `DRAFT` được sửa; phát hành `DRAFT → SENT` chuyển bản `SENT` cũ sang `SUPERSEDED` và lưu `QuoteAuditLog`; cấm sửa trực tiếp bản `SENT`/`SUPERSEDED`. |
| III. Strict Concurrency & ACID | PASS | Dùng `update_with_version_lock` trên `Quote` (`409 Conflict` khi sửa/phát hành đồng thời) và gộp `SENT` + `SUPERSEDED` + `ServiceRequest -> QUOTING` + audit trong cùng transaction (`NFR-05`). |
| IV. Test-Driven Verification (TDD) | PASS | Đầy đủ unit (`test_quote_service.py`), contract API (`test_sales_quotes_api.py`), và integration SSR + PDF + `BR-18` (`test_sales_quotes_workflow.py`). |
| V. Security, Observability & Simplicity | PASS | Dùng `require_role` ở backend (`SAL` / `MGR`), chuẩn `logging`, `sanitize_plain_text` (`NFR-12`) và dùng thư viện `pymupdf` sẵn có để xuất PDF đơn giản, ổn định. |
| VI. Unified Precision UI/UX (BMW Design DNA) | PASS | Kế thừa `base.html`, `0px` border-radius, `thead.table-light`, Bootstrap Icons, empty state `bi-inbox`, giữ input form khi `400`, `@media print` sạch cho xem/in và ẩn nút sửa/phát hành với `MGR`. |

## Project Structure

### Documentation (this feature)

```text
specs/016-service-quotation/
├── plan.md              # Kế hoạch triển khai này
├── research.md          # Phân tích kỹ thuật (Decimal VND, PyMuPDF UTF-8, BR-04)
├── data-model.md        # Thiết kế bảng quotes, quote_lines, quote_audit_logs & DTOs
├── quickstart.md        # Hướng dẫn xác minh
└── contracts/
    └── sales-quotes-contract.yaml   # Hợp đồng OpenAPI cho SAL-04
```

### Source Code (repository root)

```text
src/
├── models/
│   ├── __init__.py              # Export Quote, QuoteStatus, QuoteLine, QuoteAuditLog, QuoteAuditAction
│   ├── quote.py                 # [NEW] Models Quote & QuoteLine
│   └── quote_audit.py           # [NEW] Model QuoteAuditLog (BR-17)
├── schemas/
│   └── quote.py                 # [NEW] Pydantic schemas cho Quotes, QuoteLines, Summary, Detail, Audit
├── repositories/
│   └── quote_repo.py            # [NEW] Truy vấn lọc phân trang, lock version, supersede SENT cũ
├── services/
│   ├── quote_service.py         # [NEW] Nghiệp vụ SAL-04 (Decimal BR-03, BR-04, phát hành, audit) + render PDF TPL-SAL-001
│   └── sales_intake_service.py  # Bổ sung hiển thị danh sách tóm tắt quotes trên detail yêu cầu (tùy chọn)
├── api/v1/
│   ├── api_router.py            # Mount sales_quotes_router (/api/v1/sales/quotes)
│   └── sales_quotes.py          # [NEW] REST API endpoints + PDF download endpoint
├── web/
│   └── sales_quotes.py          # [NEW] SSR /sales/quotes (list, create, detail/edit, issue, pdf)
├── main.py                      # Mount web_sales_quotes_router
└── templates/
    ├── base.html                # Bổ sung tab menu Báo Giá (/sales/quotes) cho SAL & MGR
    └── sales/
        ├── quotes/
        │   ├── list.html        # [NEW] Danh sách báo giá lọc/tìm/phân trang + empty state
        │   ├── form.html        # [NEW] Khởi tạo & chỉnh sửa bản nháp DRAFT với tính nhẩm & giữ input
        │   └── detail.html      # [NEW] Chi tiết báo giá xem/in, tải PDF, nút phát hành & audit BR-17
        └── requests/
            └── detail.html      # Nút "Lập Báo Giá Nháp" liên kết sang /sales/quotes/create?request_code=...

tests/
├── conftest.py                               # Mount web_sales_quotes_router trong test_app
├── unit/test_quote_service.py                # [NEW] Unit test BR-03 Decimal rounding, BR-04 expiration/supersede, lock, PDF bytes
├── contract/test_sales_quotes_api.py         # [NEW] Contract API, RBAC 401/403/MGR read-only, 409 conflict
└── integration/test_sales_quotes_workflow.py # [NEW] Integration SSR form/edit/issue/PDF, MGR read-only & PUB-04 BR-18
```

**Structure Decision**: Bám sát kiến trúc phân tầng nhất quán của các module `SAL-01`, `SAL-02`, `SAL-03`; tách biệt `QuoteService` + `QuoteRepository` để quản lý trọn vẹn chu trình báo giá (và làm nền trực tiếp cho `SAL-05`, `SAL-06`).

## Complexity Tracking

Không có vi phạm nào đối với Hiến pháp dự án. Việc sử dụng `pymupdf` tái sử dụng phụ thuộc đã có sẵn trên môi trường mà không cần công cụ build phức tạp.
