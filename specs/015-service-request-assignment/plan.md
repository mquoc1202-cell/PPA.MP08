# Implementation Plan: Phân Công Phụ Trách và Nhật Ký Trao Đổi Yêu Cầu Dịch Vụ (SAL-03)

**Branch**: `015-service-request-assignment` | **Date**: 2026-11-28 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/015-service-request-assignment/spec.md)  
**Input**: Feature specification from `/specs/015-service-request-assignment/spec.md`

## Summary

Mở rộng trực tiếp nền tảng `SAL-02` ([sales_intake_service.py](file:///d:/PPA.MP08_GROUP3/src/services/sales_intake_service.py), [sales_intake.py](file:///d:/PPA.MP08_GROUP3/src/api/v1/sales_intake.py), [sales_requests_intake.py](file:///d:/PPA.MP08_GROUP3/src/web/sales_requests_intake.py)) để bổ sung đầy đủ năng lực **SAL-03**:
1. Phân công / điều chuyển người phụ trách trên `ServiceRequest` với điều kiện bắt buộc tài khoản đích `is_active=True` và vai trò `SAL`, yêu cầu lý do khi điều chuyển, bảo vệ đồng thời bằng khóa lạc quan `version` (`409 Conflict`), và lưu nhật ký phân công bất biến `ServiceRequestAssignmentLog` (`BR-17`).
2. Bộ lọc danh sách `Chưa có người phụ trách` (`assigned_user_id IS NULL`) và theo nhân sự `SAL` cụ thể trên hộp yêu cầu.
3. Nhật ký trao đổi khách hàng bất biến `ServiceRequestCommunicationLog` (`PHONE`/`EMAIL`/`MEETING`/`OTHER`), kiểm tra thời gian liên hệ thực tế không nằm ở tương lai theo `Asia/Ho_Chi_Minh`, lưu tách biệt thời gian thực tế với thời điểm lưu hệ thống (hỗ trợ ghi nhận muộn), lưu việc cần tiếp theo và hỗ trợ **bản đính chính** (`entry_type='AMENDMENT'`, `parent_log_id`) mà không sửa/xóa bản ghi gốc (`TPL-SAL-002`, `BR-16`, `BR-17`).
4. Áp dụng kiểm tra quyền `NFR-01` ở backend (`SAL` đọc+ghi, `MGR` chỉ đọc, `DSP`/`WHS`/`FIN`/`ADM` bị chặn) và bảo toàn cách ly tuyệt đối khỏi cổng tra cứu công khai `PUB-04` (`BR-18`).

## Technical Context

**Language/Version**: Python 3.11+ (cài đặt hiện tại Python 3.13)  
**Primary Dependencies**: FastAPI, SQLAlchemy Core/ORM, Pydantic v2, Jinja2, Bootstrap 5 + Bootstrap Icons 1.11+  
**Storage**: SQLite (`freight_erp.db` / test in-memory & isolated SQLite trong `pytest`), khởi tạo qua `Base.metadata.create_all()` + auto-migration an toàn (không dùng `DROP TABLE`/`DELETE`)  
**Testing**: pytest + httpx / FastAPI `TestClient` (`tests/unit`, `tests/contract`, `tests/integration`)  
**Target Platform**: Windows / Linux web server (Uvicorn)  
**Project Type**: Monolithic Layered Web Application (`Router -> Service -> Repository -> DB`)  
**Performance Goals**: Đáp ứng tiêu chí `NFR-04` và `NFR-06` (phân trang, lọc, render mượt tại desktop `1366×768`)  
**Constraints**: Tuân thủ hiến pháp dự án v1.2.1 (0px border-radius BMW Design DNA, không `print()`, không SQL trong router/service, không sửa/xóa bản ghi trao đổi đã lưu, `Asia/Ho_Chi_Minh`, không lộ dữ liệu nội bộ qua `PUB-04`)  
**Scale/Scope**: Bổ sung 2 bảng DB bất biến mới, 1 service nghiệp vụ chuyên trách (`SalesAssignmentService`), mở rộng DTO & endpoints trên cụm `/api/v1/sales/intake/*` và SSR `/sales/requests*`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Nguyên tắc Hiến pháp | Trạng thái Pre-Design | Kiểm chứng Post-Design (Phase 1) |
|---|---|---|
| I. Layered Architecture & Separation of Concerns | PASS | Logic phân công, kiểm tra vai trò `SAL` `ACTIVE`, kiểm tra thời gian thực tế, và tạo đính chính đặt hoàn toàn tại `SalesAssignmentService`; truy vấn đặt tại `UserRepository`, `ServiceRequestRepository`, `ServiceRequestAssignmentRepository`. Router không chứa logic hay SQL. |
| II. State Machine Integrity & Immutable Audit Trail | PASS | Cấm gán/ghi trao đổi/đính chính khi `ServiceRequest.status` là `CONFIRMED` hoặc `CLOSED_LOST`; `ServiceRequestCommunicationLog` và `ServiceRequestAssignmentLog` chỉ `INSERT` (không sửa/xóa, chỉ đính chính bổ sung). |
| III. Strict Concurrency & ACID | PASS | Phân công/điều chuyển cập nhật `ServiceRequest.assigned_user_id` thông qua `update_with_version_lock(..., version)` nguyên tử kèm audit trong cùng transaction (`409 Conflict` nếu trùng phiên bản). |
| IV. Test-Driven Verification (TDD) | PASS | Lập kế hoạch đầy đủ unit tests (`test_sales_assignment_service.py`), contract API tests (`test_sales_assignment_api.py`), và integration SSR + `BR-18` tests (`test_sales_assignment_workflow.py`). |
| V. Security, Observability & Simplicity | PASS | Kiểm tra quyền `SAL` / `MGR` ở backend qua `require_role(...)`; dùng chuẩn `logging`; làm sạch đầu vào văn bản bằng `ServiceRequestService.sanitize_plain_text` (`NFR-12`). |
| VI. Unified Precision UI/UX (BMW Design DNA) | PASS | Giao diện mở rộng [inbox.html](file:///d:/PPA.MP08_GROUP3/src/templates/sales/requests/inbox.html) và [detail.html](file:///d:/PPA.MP08_GROUP3/src/templates/sales/requests/detail.html) kế thừa [base.html](file:///d:/PPA.MP08_GROUP3/src/templates/base.html), 0px border-radius, `thead.table-light`, Bootstrap Icons, modal đính chính rõ ràng và ẩn toàn bộ nút thao tác đối với `MGR`. |

## Project Structure

### Documentation (this feature)

```text
specs/015-service-request-assignment/
├── plan.md              # Kế hoạch triển khai này
├── research.md          # Phân tích quyết định kỹ thuật & tái sử dụng SAL-02
├── data-model.md        # Thiết kế ORM models, constraints và Pydantic DTOs
├── quickstart.md        # Kịch bản kiểm thử & chạy test
└── contracts/
    └── sales-assignment-contract.yaml   # Hợp đồng OpenAPI cho SAL-03
```

### Source Code (repository root)

```text
src/
├── models/
│   ├── __init__.py                         # Export ServiceRequestAssignmentLog, ServiceRequestCommunicationLog
│   ├── service_request.py                  # Thêm relationships assignment_logs & communication_logs
│   ├── service_request_assignment.py       # [NEW] Bảng lịch sử gán/điều chuyển phụ trách BR-17
│   └── service_request_communication.py    # [NEW] Bảng nhật ký trao đổi & đính chính bất biến TPL-SAL-002
├── repositories/
│   ├── user_repo.py                        # Bổ sung list_active_by_role, get_active_by_id_and_role
│   └── service_request_assignment_repo.py  # [NEW] CRUD append-only cho AssignmentLog & CommunicationLog
├── schemas/
│   ├── sales_assignment.py                 # [NEW] DTOs AssignRequestPayload, CommunicationLogCreate/Amendment/Item
│   └── sales_request.py                    # Mở rộng SalesRequestDetail với assigned_user_id, communication_logs, assignment_logs
├── services/
│   ├── sales_assignment_service.py         # [NEW] Nghiệp vụ SAL-03 (assign/reassign, add communication/amendment, validate actual_contact_at)
│   └── sales_intake_service.py             # Đính kèm communication_logs, assignment_logs & assigned_full_name trong _to_detail
├── api/v1/
│   └── sales_intake.py                     # Bổ sung /assignees, /{code}/assignee, /{code}/communications, /{code}/communications/{id}/amendments
├── web/
│   └── sales_requests_intake.py            # Bổ sung lọc assigned_user_id + POST /assign, /communications, /communications/{id}/amend
└── templates/sales/requests/
    ├── inbox.html                          # Sửa nhãn filter Chưa có người phụ trách + dropdown lọc nhân sự SAL
    └── detail.html                         # Card phân công phụ trách, lịch sử phân công BR-17, nhật ký trao đổi + modal đính chính

tests/
├── unit/
│   └── test_sales_assignment_service.py    # [NEW] Unit test nghiệp vụ SAL-03
├── contract/
│   └── test_sales_assignment_api.py        # [NEW] Contract API & RBAC test SAL-03
└── integration/
    └── test_sales_assignment_workflow.py   # [NEW] Integration SSR, lock 409, đính chính & cách ly PUB-04 BR-18
```

**Structure Decision**: Kế thừa và mở rộng kiến trúc phân tầng thống nhất trong `src/` + `tests/` của toàn bộ dự án (`SAL-01` & `SAL-02`), tách riêng `SalesAssignmentService` và `ServiceRequestAssignmentRepository` để giữ file nhỏ, đơn nhiệm và không làm phình `ServiceRequestIntakeService`.

## Complexity Tracking

Không có vi phạm nào đối với Hiến pháp dự án. Tất cả thiết kế sử dụng lại transaction, RBAC, session cookie và template system hiện hành.
