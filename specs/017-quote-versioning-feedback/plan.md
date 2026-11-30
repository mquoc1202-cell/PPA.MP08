# Implementation Plan: Quản Lý Phiên Bản và Phản Hồi Báo Giá (SAL-05)

**Branch**: `017-quote-versioning-feedback` | **Date**: 2026-11-28 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/017-quote-versioning-feedback/spec.md)  
**Input**: Feature specification from `/specs/017-quote-versioning-feedback/spec.md`

## Summary

Mở rộng trực tiếp nền tảng `SAL-04` (`Quote`, `QuoteLine`, `QuoteAuditLog`, `QuoteService`) để hoàn thiện chu trình quản lý phiên bản báo giá và ghi nhận phản hồi khách hàng cho **SAL-05**:
1. Bổ sung model `QuoteFeedback` lưu bất biến kết quả phản hồi (`ACCEPTED`/`REJECTED`), kênh liên hệ, thời điểm thực tế vs thời điểm ghi nhận hệ thống (SRS Mục 5), nội dung phản hồi và thông tin tệp bằng chứng (`NFR-07`).
2. Lưu trữ tệp bằng chứng (`PDF`/`JPG`/`PNG`, tối đa 5 MB) ngoài thư mục `/static` công khai với kiểm tra chữ ký magic bytes thực tế ở backend, tên UUID không thực thi và tải về có kiểm soát quyền (`SAL` + `MGR`).
3. Triển khai thao tác nhân bản phiên bản kế thừa (`revise_quote`: `SENT`/`REJECTED`/`EXPIRED` → bản `DRAFT` mới gắn `parent_quote_id`), bảng lịch sử các phiên bản `v1..vn` trên cả chi tiết báo giá lẫn chi tiết yêu cầu, kiểm tra chặt điều kiện `BR-04` khi ghi nhận `ACCEPTED`/`REJECTED` (chặn `DRAFT`, `SUPERSEDED`, `EXPIRED`, bản đã có phản hồi, khách `INACTIVE`), và khóa toàn bộ việc tạo/phát hành bản điều chỉnh giá sau khi đã có bản `ACCEPTED` hoặc đơn hàng chốt.
4. Áp dụng RBAC `NFR-01` (`SAL` đọc+ghi, `MGR` chỉ đọc + tải bằng chứng, các vai trò khác `403`) và bảo đảm cách ly `BR-18` trên `PUB-04`.

## Technical Context

**Language/Version**: Python 3.11+ (cài đặt thực tế Python 3.13)  
**Primary Dependencies**: FastAPI, SQLAlchemy Core/ORM, Pydantic v2, Jinja2, Bootstrap 5 + Bootstrap Icons 1.11+, `python-multipart` (`UploadFile`)  
**Storage**: SQLite (`Base.metadata.create_all()` tạo bảng mới `quote_feedbacks`, giữ nguyên schema `quotes`) + lưu tệp bằng chứng nội bộ trong thư mục riêng `storage/quote_feedback` (có thể ghi đè qua cấu hình để test cô lập `tmp_path`)  
**Testing**: pytest + httpx / FastAPI `TestClient`  
**Target Platform**: Windows / Linux web server (Uvicorn)  
**Project Type**: Monolithic Layered Web Application (`Router -> Service -> Repository -> DB`)  
**Performance Goals**: Tuân thủ `NFR-04` & `NFR-06` (hiển thị lịch sử phiên bản & form phản hồi gọn gàng tại `1366×768`)  
**Constraints**: Tuân thủ hiến pháp dự án v1.2.1 (`0px` border-radius, kiểm tra magic bytes & size <= 5 MB theo `NFR-07`, không đặt file bằng chứng nhạy cảm dưới `/static`, cấm `print()`, `Asia/Ho_Chi_Minh`, không lộ dữ liệu qua `PUB-04`)  
**Scale/Scope**: Bổ sung 1 ORM model (`QuoteFeedback`), mở rộng `QuoteRepository` & `QuoteService`, thêm 3 REST endpoints & 3 SSR routes + cập nhật UI `quotes/detail.html` & `requests/detail.html`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Nguyên tắc Hiến pháp | Trạng thái Pre-Design | Kiểm chứng Post-Design (Phase 1) |
|---|---|---|
| I. Layered Architecture & Separation of Concerns | PASS | Toàn bộ kiểm tra `BR-04`, nhân bản dòng phí `revise_quote`, xác thực file magic bytes `NFR-07`, và chuyển trạng thái `Quote` nằm tại `QuoteService`; lưu file an toàn tách khỏi tầng router. |
| II. State Machine Integrity & Immutable Audit Trail | PASS | Bản ngoài `DRAFT` bất biến tuyệt đối; ghi nhận `ACCEPTED`/`REJECTED` chỉ hợp lệ khi `Quote.status == 'SENT'` chưa quá `23:59:59` ngày hiệu lực; sau khi `ACCEPTED`, khóa tạo/phát hành thêm phiên bản mới; ghi đủ `QuoteAuditLog` (`BR-17`). |
| III. Strict Concurrency & ACID | PASS | Dùng `update_with_version_lock` ngay tại bước chuyển `SENT → ACCEPTED/REJECTED` (chặn gửi trùng hoặc phản hồi song song -> `409 Conflict`). |
| IV. Test-Driven Verification (TDD) | PASS | Lập kế hoạch đầy đủ unit tests (`test_quote_versioning_feedback.py`), contract API + upload security tests (`test_sales_quote_feedback_api.py`), và integration SSR + `BR-18` (`test_sales_quote_feedback_workflow.py`). |
| V. Security, Observability & Simplicity | PASS | Tệp bằng chứng lưu ngoài `/static`, tên UUID, tải qua endpoint có `require_role(['SAL', 'MGR'])`, header `nosniff`, kiểm tra cả extension lẫn magic bytes `NFR-07`, chuẩn `logging`. |
| VI. Unified Precision UI/UX (BMW Design DNA) | PASS | Mở rộng [quotes/detail.html](file:///d:/PPA.MP08_GROUP3/src/templates/sales/quotes/detail.html) & [requests/detail.html](file:///d:/PPA.MP08_GROUP3/src/templates/sales/requests/detail.html) theo `base.html`, `0px` border-radius, `thead.table-light`, Bootstrap Icons, form giữ input khi `400` và ẩn nút thao tác với `MGR`. |

## Project Structure

### Documentation (this feature)

```text
specs/017-quote-versioning-feedback/
├── plan.md                                      # Kế hoạch triển khai này
├── research.md                                  # Quyết định kỹ thuật (revise, BR-04, NFR-07 magic bytes/private storage)
├── data-model.md                                # Thiết kế QuoteFeedback & DTOs mở rộng
├── quickstart.md                                # Kịch bản xác minh end-to-end
└── contracts/
    └── sales-quote-versioning-contract.yaml     # Hợp đồng OpenAPI cho SAL-05
```

### Source Code (repository root)

```text
src/
├── core/
│   └── config.py                        # Thêm QUOTE_FEEDBACK_UPLOAD_DIR (ngoài src/static/)
├── models/
│   ├── __init__.py                      # Export QuoteFeedback
│   ├── quote.py                         # Bổ sung relationships parent_quote & feedback
│   └── quote_feedback.py                # [NEW] Model QuoteFeedback (NFR-07 + BR-04)
├── schemas/
│   ├── quote.py                         # Thêm QuoteFeedbackItem; mở rộng QuoteSummaryItem & QuoteDetail
│   └── sales_request.py                 # Thêm quotes: List[QuoteSummaryItem] trong SalesRequestDetail
├── repositories/
│   └── quote_repo.py                    # Thêm list_by_request_id, transition_sent_with_version_lock, eager-load parent_quote & feedback
├── services/
│   ├── quote_service.py                 # Thêm revise_quote, record_feedback (magic bytes <= 5MB, BR-04), get_feedback_evidence_file
│   └── sales_intake_service.py          # Đính kèm danh sách phiên bản quotes vào SalesRequestDetail
├── api/v1/
│   └── sales_quotes.py                  # Thêm POST /{code}/revise, POST /{code}/feedback, GET /{code}/feedback/evidence
├── web/
│   └── sales_quotes.py                  # Thêm POST /{code}/revise, POST /{code}/feedback, GET /{code}/feedback/evidence
└── templates/sales/
    ├── quotes/detail.html               # Lịch sử phiên bản, nút Tạo Phiên Bản Mới, form & kết quả phản hồi + tải bằng chứng
    └── requests/detail.html             # Bảng Lịch Sử Phiên Bản Báo Giá (v1..vn) trực tiếp trên chi tiết yêu cầu

tests/
├── unit/test_quote_versioning_feedback.py        # [NEW] Unit test revise, lock sau ACCEPTED, BR-04, magic bytes NFR-07
├── contract/test_sales_quote_feedback_api.py     # [NEW] Contract API, multipart upload, RBAC, BR-04 direct API block
└── integration/test_sales_quote_feedback_workflow.py  # [NEW] Integration SSR v1->SUPERSEDED->v2->REJECTED->v3->ACCEPTED + evidence download + BR-18
```

**Structure Decision**: Kế thừa trọn vẹn kiến trúc `SAL-04` (`QuoteService` + `QuoteRepository`), bổ sung bảng con `quote_feedbacks` và lưu trữ tệp bằng chứng tách biệt khỏi `/static` để tuân thủ nghiêm ngặt `NFR-07`.

## Complexity Tracking

Không có vi phạm nào đối với Hiến pháp dự án.
