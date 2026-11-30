# Implementation Plan: Lập Biên Bản Bàn Giao Xe (RNT-03)

**Branch**: `024-rental-vehicle-handover` | **Date**: 2026-11-28 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/024-rental-vehicle-handover/spec.md)  
**Input**: Feature specification from `/specs/024-rental-vehicle-handover/spec.md`

## Summary

Triển khai module **RNT-03 — Lập biên bản bàn giao xe** trên kiến trúc phân tầng hiện hữu (`Router -> Service -> Repository -> SQLAlchemy`). Nghiệp vụ cho phép nhân viên `DSP` xác nhận bàn giao xe vật lý cho một hồ sơ thuê xe đang `RESERVED` gắn với đơn thuê `CONFIRMED`:
1. Kiểm tra lại toàn bộ điều kiện trước bàn giao: quyền `DSP` (`NFR-01`), trạng thái `RESERVED` & đơn `CONFIRMED`, xe `ACTIVE` (`BR-08`), sẵn sàng thực tế không còn công việc/đơn khác chưa giải phóng (`BR-09` & chống bàn giao trùng xe), thời điểm bàn giao thực tế không ở tương lai và nằm gọn trong khung lịch giữ xe `[reserved_start_time, reserved_end_time)` (bắt buộc điều chỉnh lịch qua `RNT-02` nếu ngoài khung, không âm thầm tạo chồng lịch).
2. Thu thập và xác thực chặt chẽ biên bản theo `TPL-RNT-001` & `NFR-07`: thời điểm giao thực tế, người nhận xe, ODO giao (`>= 0`), tình trạng thân xe, nhiên liệu, phụ kiện, và ít nhất 1 tệp ảnh/biên bản (`PDF`/`JPG`/`PNG`, tối đa `5 MB/tệp`, kiểm tra magic bytes ở backend, lưu tên an toàn không thực thi); không mặc định thu giữ/lưu bản sao giấy tờ định danh nếu hợp đồng/quy trình không yêu cầu (khi có yêu cầu hợp đồng thì áp dụng quyền hạn chế và thời hạn lưu trữ phê duyệt).
3. Cập nhật nguyên tử dưới khóa đồng thời (`_RESERVATION_LOCK` + optimistic locking `version`) kèm `idempotency_key` (`NFR-05`): chuyển `RentalRecord` `RESERVED -> HANDED_OVER`, `ServiceOrder` `CONFIRMED -> IN_PROGRESS`, `ResourceBooking` `CONFIRMED -> IN_PROGRESS`, ghi nhận người giao/người nhận, lưu bằng chứng `RentalEvidence`, ghi nhật ký kiểm toán `RentalAuditLog (HANDED_OVER)`.
4. Sau xác nhận, biên bản gốc là **bất biến** (`FR-010`), `DSP` có thể thêm **ghi chú bổ sung nối tiếp** (`RentalHandoverNote`, lưu tác giả và thời gian), `SAL`/`MGR` xem chỉ đọc và tải tệp đúng quyền, đồng thời cô lập hoàn toàn dữ liệu bàn giao nội bộ khỏi kênh tra cứu công khai `PUB-04` (`BR-18`).

## Technical Context

**Language/Version**: Python 3.11+ (Runtime hiện tại 3.13)  
**Primary Dependencies**: FastAPI, SQLAlchemy ORM, Pydantic v2, Jinja2 + Bootstrap 5 + Bootstrap Icons 1.11+ + GSAP 3.12 (`theme.css`, `0px` radius)  
**Storage**: SQLite (`DATABASE_URL`), tệp bằng chứng lưu an toàn dưới `src/static/uploads/rental_evidence/` với tên ngẫu nhiên UUID  
**Testing**: pytest + pytest-asyncio + httpx (`TestClient`), bao gồm unit, API contract (`multipart/form-data`), concurrency & SSR integration tests  
**Target Platform**: Linux / Windows web server (Uvicorn)  
**Project Type**: Monolithic layered FastAPI web application (JSON API `/api/v1/*` + SSR Jinja2 Web)  
**Performance Goals**: Độ trễ phản hồi `< 2s` cho màn hình xem chi tiết/danh sách và `< 3s` cho thao tác xác nhận bàn giao (ngoài thời gian upload tệp theo `NFR-04`)  
**Constraints**: Tuân thủ nghiêm ngặt `.specify/memory/constitution.md` v1.2.1 (`0px` UI radius, không `print()`, không SQL trong Router/Service, ACID & concurrency locking, `NFR-01`/`NFR-05`/`NFR-07`/`NFR-12`)  
**Scale/Scope**: Mở rộng trực tiếp phân hệ cho thuê xe (`src/models/rental_record.py`, `RentalEvidence`, `RentalHandoverNote`, `RentalReservationService`, `src/api/v1/rentals.py`, `src/web/rentals.py`, `src/templates/rentals/detail.html`) và xác minh cô lập trên `ProgressLookupService` (`PUB-04`)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Nguyên tắc Hiến pháp | Trạng thái tiền thiết kế | Kế hoạch tuân thủ |
|---|---|---|
| **I. Layered Architecture** | PASS | Router (`api/v1/rentals.py`, `web/rentals.py`) chỉ validate/extract UploadFile & gọi `RentalReservationService`; truy vấn DB nằm hoàn toàn trong `RentalRepository` & `ResourceBookingRepository`; Jinja2 chỉ hiển thị DTO. |
| **II. State Machine & Audit** | PASS | Cưỡng chế `RESERVED -> HANDED_OVER` & `ServiceOrder CONFIRMED -> IN_PROGRESS`; biên bản đã chốt bất biến; nhật ký `RentalAuditLog (HANDED_OVER)` + `RentalHandoverNote` append-only lưu tác giả & thời gian. |
| **III. ACID & Concurrency** | PASS | Toàn bộ bước bàn giao chạy trong 1 transaction dưới `_RESERVATION_LOCK` + `UPDATE ... WHERE status='RESERVED' AND version=:v`; hỗ trợ `idempotency_key` chống gửi lặp (`NFR-05`); kiểm tra `BR-09` trước khi chốt. |
| **IV. TDD Verification** | PASS | Viết trước unit/contract/integration tests cho US1 (happy path + `NFR-07`), US2 (`BR-09`, window check, idempotency, concurrency), US3 (immutability, addendum, RBAC `DSP`/`SAL`/`MGR`, `PUB-04` privacy). |
| **V. Security & Observability** | PASS | Không `print()`, dùng `get_logger(...)`; kiểm tra quyền ở cả dependency lẫn service; `FileResponse` tải tệp có phân quyền; kiểm tra magic bytes `PDF`/`JPG`/`PNG <= 5 MB`; thoát XSS qua Jinja2 autoescape + validation. |
| **VI. Precision UI (BMW DNA)** | PASS | Giao diện `src/templates/rentals/detail.html` dùng `border-radius: 0`, palette `#1c69d4` / `#1a2129`, Bootstrap Icons 1.11+, giữ nguyên input hợp lệ khi trả `400`/`409`, ẩn toàn bộ form ghi với `SAL`/`MGR`. |

**Re-check hậu thiết kế (sau Phase 1)**: Tất cả 6 cổng vẫn PASS. Không có ngoại lệ cần ghi vào Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/024-rental-vehicle-handover/
├── plan.md                                 # Kế hoạch kỹ thuật (tài liệu này)
├── research.md                             # Phân tích quyết định kỹ thuật & bảo mật (Phase 0)
├── data-model.md                           # Mở rộng RentalRecord, RentalEvidence, RentalHandoverNote & Schemas (Phase 1)
├── quickstart.md                           # Kịch bản kiểm chứng end-to-end RNT-03 (Phase 1)
└── contracts/
    └── rentals-handover-api.md             # Hợp đồng REST API (multipart/JSON) & SSR Routes (Phase 1)
```

### Source Code (repository root)

```text
src/
├── main.py                                 # Bổ sung SQLite auto-migration cột bàn giao trên rental_records
├── models/
│   ├── __init__.py                         # Đăng ký RentalEvidence, RentalHandoverNote
│   ├── rental_record.py                    # Mở rộng trường biên bản bàn giao + relationship evidence/handover_notes
│   ├── rental_evidence.py                  # [MỚI] Tệp đính kèm bàn giao/nhận lại (NFR-07 & retention metadata)
│   └── rental_handover_note.py             # [MỚI] Ghi chú bổ sung append-only sau xác nhận biên bản
├── schemas/
│   └── rental.py                           # Thêm RentalHandoverFormInput, RentalHandoverNoteCreateRequest, RentalEvidenceItem, RentalHandoverNoteItem & mở rộng RentalDetail
├── repositories/
│   ├── booking_repo.py                     # Thêm transition_bookings_status_inline() dùng trong transaction
│   └── rental_repo.py                      # Thêm confirm_handover_with_version_lock(), has_active_handover_for_truck(), add_evidence(), get_evidence_by_id(), add_handover_note(), sync_order_to_in_progress()
├── services/
│   ├── rental_reservation_service.py       # Thêm confirm_handover(), add_handover_note(), get_evidence_download_info() & helper xác thực tệp NFR-07
│   └── progress_lookup_service.py          # (Xác minh/giữ chặt BR-18 cô lập thông tin bàn giao trên PUB-04)
├── api/v1/
│   └── rentals.py                          # POST /{rental_code}/handover (multipart), POST /{rental_code}/handover-notes, GET /{rental_code}/evidence/{id}/download
├── web/
│   └── rentals.py                          # SSR POST /rentals/{rental_code}/handover, POST /handover-notes, GET /evidence/{id}/download + giữ input lỗi
└── templates/rentals/
    └── detail.html                         # Form lập biên bản bàn giao (RNT-03), panel xem biên bản bất biến + ảnh/PDF, form ghi chú bổ sung (DSP)

tests/
├── unit/
│   └── test_rental_handover_service.py     # [MỚI] US1, US2 (BR-09, ngoài khung, idempotency, race), US3 (immutability, addendum, RBAC, ID privacy)
├── contract/
│   └── test_rental_handover_api.py         # [MỚI] Contract multipart handover, download RBAC, 400/401/403/409, addendum API
└── integration/
    └── test_rental_handover_workflow.py    # [MỚI] E2E SSR RNT-01 -> RNT-02 -> RNT-03, giữ form khi lỗi, /schedule IN_PROGRESS, SAL/MGR read-only, PUB-04 isolation
```

**Structure Decision**: Kế thừa trực tiếp kiến trúc phân hệ thuê xe của `RNT-01`/`RNT-02` (mở rộng `RentalReservationService`, `RentalRepository`, `api/v1/rentals.py`, `web/rentals.py`, `templates/rentals/detail.html`) và tách model `RentalEvidence` + `RentalHandoverNote` để phục vụ sạch cả `RNT-03` và bước kế tiếp `RNT-04`/`RNT-05` mà không làm phình bảng `rental_records` hoặc xung đột CHECK constraint của `rental_audit_logs`.

## Complexity Tracking

Không có vi phạm Hiến pháp cần biện minh.
