# Implementation Plan: Ghi Nhận Trả Xe (RNT-04)

**Branch**: `025-rental-vehicle-return` | **Date**: 2026-11-28 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/025-rental-vehicle-return/spec.md)  
**Input**: Feature specification from `/specs/025-rental-vehicle-return/spec.md`

## Summary

Triển khai module **RNT-04 — Ghi nhận trả xe** trên kiến trúc phân tầng hiện hữu (`Router -> Service -> Repository -> SQLAlchemy`). Nghiệp vụ cho phép nhân viên nhận xe / điều phối (`DSP`) đối chiếu trực tiếp biên bản bàn giao lúc giao (`RNT-03`) với thực tế khi khách mang xe về bãi trên hồ sơ đang `HANDED_OVER`:
1. Kiểm tra chặt chẽ điều kiện tiên quyết & chỉ số `TPL-RNT-001` / `NFR-07`: chỉ `HANDED_OVER` mới ghi nhận trả (`DSP` only), `ODO trả >= ODO giao` (không âm), `thời điểm trả thực tế` không trước `actual_handover_at` và không ở tương lai (`Asia/Ho_Chi_Minh`), đầy đủ người trả, tình trạng thân xe, nhiên liệu, phụ kiện, và ít nhất 1 tệp bằng chứng `PDF`/`JPG`/`PNG <= 5 MB` (magic bytes).
2. Thực thi nguyên tử dưới khóa `_RESERVATION_LOCK` + optimistic locking (`version`) + `return_idempotency_key` (`NFR-05`): chuyển `RentalRecord HANDED_OVER -> RETURNED` (giữ nguyên vẹn dữ liệu bàn giao gốc, chỉ điền nhóm trường nhận lại và tái sử dụng `RentalEvidence(stage='RETURN')` + `RentalHandoverNote(stage='RETURN')`), giải phóng `ResourceBooking` sang `COMPLETED` với `end_time = actual_return_at`, giữ `ServiceOrder.status == IN_PROGRESS` và cập nhật `ServiceOrder.operational_status = RETURNED`, ghi `RentalAuditLog (RETURNED)`.
3. Hỗ trợ **cờ quá hạn (`is_overdue`, `overdue_minutes`)** khi đang `HANDED_OVER` đã qua `reserved_end_time` (hiển thị xung đột tương lai theo `BR-09` và chặn giao việc mới), tính **thời lượng trả muộn (`late_minutes`)** khi `actual_return_at > reserved_end_time` **không tự tính tiền phạt**, kết nối hiển thị & tạo đề nghị phụ phí `SAL-08`, xử lý an toàn tùy chọn đặt xe `MAINTENANCE` theo `TRN-01` sau khi kiểm tra lịch tương lai (không rollback trạng thái `RETURNED` nếu vướng lịch tương lai), và cô lập hoàn toàn dữ liệu đối chiếu khỏi `PUB-04` (`BR-18`).

## Technical Context

**Language/Version**: Python 3.11+ (Runtime hiện tại 3.13)  
**Primary Dependencies**: FastAPI, SQLAlchemy ORM, Pydantic v2, Jinja2 + Bootstrap 5 + Bootstrap Icons 1.11+ + GSAP 3.12 (`theme.css`, `0px` radius)  
**Storage**: SQLite (`DATABASE_URL`), tệp bằng chứng nhận lại lưu chung an toàn dưới `src/static/uploads/rental_evidence/{rental_code}/` (phân loại `stage='RETURN'`)  
**Testing**: pytest + pytest-asyncio + httpx (`TestClient`) (unit, API contract `multipart/form-data`, concurrency & SSR workflow integration)  
**Target Platform**: Linux / Windows web server (Uvicorn)  
**Project Type**: Monolithic layered FastAPI web application (JSON API `/api/v1/*` + SSR Jinja2 Web)  
**Performance Goals**: `< 2s` cho truy vấn chi tiết/danh sách và `< 3s` cho xác nhận trả xe (`NFR-04`)  
**Constraints**: Tuân thủ `.specify/memory/constitution.md` v1.2.1 (`0px` UI radius, 0 `print()`, 0 SQL ngoài Repository, ACID `_RESERVATION_LOCK`, `NFR-01`/`NFR-05`/`NFR-07`/`NFR-12`)  
**Scale/Scope**: Mở rộng trực tiếp phân hệ thuê xe (`rental_record.py`, `RentalRepository`, `ResourceBookingRepository`, `RentalReservationService`, `ProgressLookupService`, `api/v1/rentals.py`, `web/rentals.py`, `rentals/detail.html` & `rentals/list.html`), tái sử dụng trực tiếp `TruckService` (`TRN-01`) và `SurchargeService` (`SAL-08`).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Nguyên tắc Hiến pháp | Trạng thái tiền thiết kế | Kế hoạch tuân thủ |
|---|---|---|
| **I. Layered Architecture** | PASS | Router chỉ nhận `Form`/`UploadFile`/JSON -> gọi `RentalReservationService`; SQL & conditional updates nằm trong `RentalRepository`/`ResourceBookingRepository`; Jinja2 chỉ render DTO. |
| **II. State Machine & Audit** | PASS | Cưỡng chế `HANDED_OVER -> RETURNED`; phần bàn giao `RNT-03` và phần nhận lại `RNT-04` bất biến sau xác nhận; ghi chú bổ sung `stage='RETURN'` nối tiếp; `RentalAuditLog (RETURNED)` theo `BR-17`. |
| **III. ACID & Concurrency** | PASS | Toàn bộ `confirm_return` chạy trong transaction dưới `_RESERVATION_LOCK` + `UPDATE ... WHERE status='HANDED_OVER' AND version=:v`; hỗ trợ `return_idempotency_key`; tách bước `MAINTENANCE` `TRN-01` chạy ngay sau commit trả xe để vướng lịch tương lai không làm mất `RETURNED`. |
| **IV. TDD Verification** | PASS | Viết TDD tests cho US1 (`RETURNED`, đối chiếu ODO/thời gian, `NFR-07`, không ghi đè bàn giao), US2 (cờ quá hạn `BR-09`, trả muộn không tự phạt, `SAL-08`), US3 (`TRN-01` `MAINTENANCE` & vướng lịch tương lai, bất biến, idempotency, RBAC, `PUB-04`). |
| **V. Security & Observability** | PASS | `get_logger`, không `print()`, kiểm tra quyền backend `DSP`/`SAL`/`MGR`, `NFR-07` magic bytes `PDF`/`JPG`/`PNG <= 5 MB`, thoát XSS `NFR-12`. |
| **VI. Precision UI (BMW DNA)** | PASS | `0px` radius, bảng đối chiếu giao vs nhận rõ ràng, badge `QUÁ HẠN` / `TRẢ MUỘN`, giữ form input hợp lệ khi `400`/`409`, `SAL`/`MGR` chỉ đọc. |

**Re-check hậu thiết kế**: Tất cả 6 cổng vẫn PASS, không có ngoại lệ.

## Project Structure

### Documentation (this feature)

```text
specs/025-rental-vehicle-return/
├── plan.md                             # Kế hoạch kỹ thuật (tài liệu này)
├── research.md                         # Phân tích quyết định kỹ thuật & tích hợp TRN-01 / SAL-08
├── data-model.md                       # Mở rộng RentalRecord phần nhận lại, RentalDetail & Schemas
├── quickstart.md                       # Kịch bản kiểm chứng end-to-end RNT-04
└── contracts/
    └── rentals-return-api.md           # Hợp đồng REST API (multipart/JSON) & SSR Routes
```

### Source Code (repository root)

```text
src/
├── main.py                             # Bổ sung SQLite auto-migration cột trả xe trên rental_records
├── models/
│   └── rental_record.py                # Thêm các cột nhận lại (actual_return_at, return_odometer_km, late_minutes, v.v.)
├── schemas/
│   └── rental.py                       # Thêm RentalReturnRequest, RentalReturnNoteCreateRequest; mở rộng RentalSummaryItem & RentalDetail (overdue/late/return/surcharge/maintenance)
├── repositories/
│   ├── booking_repo.py                 # Thêm complete_rental_bookings_inline(reference_code, completed_time, now_utc)
│   └── rental_repo.py                  # Thêm confirm_return_with_version_lock(...), sync_order_operational_status (tái sử dụng), hỗ trợ query future/overdue conflicts
├── services/
│   ├── rental_reservation_service.py   # Thêm confirm_return(...), add_return_note(...), tính is_overdue / overdue_minutes / late_minutes, tích hợp TruckService (TRN-01) & SurchargeRepository (SAL-08)
│   └── progress_lookup_service.py      # Chiếu mốc công khai RENTAL_RETURNED (chỉ thời điểm trả + trạng thái công khai, BR-18)
├── api/v1/
│   └── rentals.py                      # POST /{rental_code}/return (multipart), POST /{rental_code}/return-notes
├── web/
│   └── rentals.py                      # SSR POST /rentals/{rental_code}/return, POST /return-notes + giữ form & context SAL-08/TRN-01
└── templates/rentals/
    ├── list.html                       # Hiển thị badge QUÁ HẠN nếu is_overdue == True khi đang HANDED_OVER
    └── detail.html                     # Cảnh báo quá hạn & xung đột BR-09, bảng đối chiếu Giao vs Trả, form Ghi Nhận Trả Xe (RNT-04), kết nối SAL-08 & ghi chú bổ sung RETURN

tests/
├── unit/
│   └── test_rental_return_service.py   # [MỚI] US1, US2 (overdue, late_minutes, SAL-08), US3 (TRN-01 MAINTENANCE, immutability, RBAC, concurrency)
├── contract/
│   └── test_rental_return_api.py       # [MỚI] Multipart return API, return-notes, 400/401/403/409, idempotent replay
└── integration/
    └── test_rental_return_workflow.py  # [MỚI] SSR HANDED_OVER -> RETURNED, badge quá hạn & /schedule giải phóng, SAL-08 surcharge, TRN-01 maintenance, PUB-04 isolation
```

**Structure Decision**: Kế thừa hoàn toàn cấu trúc phân hệ thuê xe (`RentalRecord`, `RentalEvidence(stage='RETURN')`, `RentalHandoverNote(stage='RETURN')`, `RentalReservationService`) để `RNT-01`..`RNT-05` dùng chung một luồng trạng thái và kiểm toán thống nhất, tránh phân mảnh bảng hay logic trùng lặp.

## Complexity Tracking

Không có vi phạm Hiến pháp cần biện minh.
