# Implementation Plan: 010-public-request-confirmation (PUB-03)

**Branch**: `010-public-request-confirmation` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/010-public-request-confirmation/spec.md`

## Summary

Nâng cấp luồng xác nhận sau khi gửi yêu cầu của `PUB-02` thành phân hệ **PUB-03 (Nhận mã, Token tra cứu 128-bit và Hướng dẫn sau khi gửi)**: khi `ServiceRequest` được lưu thành công, hệ thống tự động sinh một token tra cứu ngẫu nhiên 192 bit (`>= 128 bit` theo `NFR-03`), chỉ lưu bản băm SHA-256 vào bảng `request_lookup_tokens`, truyền token bản rõ một lần qua signed HTTP-Only session (tuyệt đối không đưa vào URL hay log theo `NFR-03`, `NFR-08`) để hiển thị cùng nút sao chép và hướng dẫn bảo mật trên `/requests/confirmation`. Đồng thời xây dựng cơ chế thu hồi/cấp lại token sau xác minh thủ công dành riêng cho vai trò `SAL` (`/sales/requests/token` và `/api/v1/sales/requests/{request_code}/token/*`) kèm nhật ký kiểm toán `lookup_token_audit_logs` (`BR-17`).

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: FastAPI, Starlette SessionMiddleware, Jinja2, SQLAlchemy 2.x, Pydantic v2, Python `secrets`/`hashlib`/`hmac`, Bootstrap 5.3, Bootstrap Icons 1.11+, GSAP 3.12

**Storage**: SQLite (`freight_dev.db`) với SQLAlchemy ORM (`request_lookup_tokens`, `lookup_token_audit_logs`)

**Testing**: pytest, pytest-asyncio, httpx (`TestClient`)

**Target Platform**: Web application (Desktop `1366×768` & Mobile `390 px` responsive)

**Project Type**: Web service (FastAPI SSR Jinja2 + REST API)

**Performance Goals**: Sinh token + băm + ghi kiểm toán `< 10ms` bổ sung vào chu kỳ `POST /requests/new` và `POST /api/v1/public/requests`

**Constraints**:
- Token ngẫu nhiên tối thiểu 128 bit (`secrets.token_urlsafe(24)` = 192 bit entropy).
- Chỉ lưu bản băm một chiều (SHA-256 hex 64 ký tự); không lưu token bản rõ vào DB.
- Không ghi token vào URL (path hoặc query string) và không log token vào `logger` (`NFR-03`, `NFR-08`).
- Khi lưu yêu cầu thất bại, không phát sinh mã giả hay token giả (`PUB-03` AC #4).
- Chỉ vai trò `SAL` mới có quyền thu hồi/cấp lại token kèm lý do xác minh thủ công (`NFR-03`, `BR-17`); tất cả phản hồi chứa token mới đều gắn `Cache-Control: no-store`.

**Scale/Scope**: Bổ sung `src/models/lookup_token.py`, `src/schemas/lookup_token.py`, `src/repositories/lookup_token_repo.py`, `src/services/lookup_token_service.py`, `src/api/v1/sales_requests.py`, `src/web/sales_tokens.py`, `src/templates/sales/token_manage.html`, cập nhật `ServiceRequestService`, `PublicServiceRequestReceipt`, `src/web/public.py`, `src/templates/public/request_receipt.html`, `src/templates/base.html`, `src/core/security.py`, `src/main.py`, `tests/conftest.py`, và bổ sung unit/contract/integration tests cho PUB-03.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Nguyên tắc | Đánh giá (Pre-Design & Post-Design) | Trạng thái |
|------------|---------------------------------------|------------|
| **I. Layered Architecture** | `src/web/public.py` & `src/web/sales_tokens.py` & `src/api/v1/sales_requests.py` (Router) → `src/services/lookup_token_service.py` (Crypto, Token lifecycle, Audit logic) → `src/repositories/lookup_token_repo.py` (DAO) → `src/models/lookup_token.py` (ORM). Không có SQL hay nghiệp vụ trong Router/Template. | **PASS** |
| **II. State Machine Integrity** | Thực thi vòng đời trạng thái token rõ ràng (`ACTIVE` → `REVOKED`) và ghi nhật ký bất biến `LookupTokenAuditLog` (`ISSUED`, `REVOKED`, `REISSUED`) theo `BR-17`. | **PASS** |
| **III. Strict Concurrency** | Thao tác thu hồi token cũ + cấp token mới + ghi audit log nằm trong một transaction nguyên tử để tránh có nhiều hơn 1 token `ACTIVE` cùng lúc. | **PASS** |
| **IV. Automated Testing** | Bổ sung unit test (độ dài >= 128 bit, chỉ lưu hash, verify constant-time, thu hồi làm mất hiệu lực token cũ), contract test (`SAL` RBAC 401/403, reissue/revoke), integration test (hiển thị token trên `/requests/confirmation`, không có trong URL/log, không sinh giả khi lỗi, UI `SAL`). | **PASS** |
| **V. Security & Observability** | `NFR-03` & `NFR-08`: tuyệt đối không log raw token, `Cache-Control: no-store` cho `/requests/confirmation` và `/sales/*`, `require_role(["SAL"])` tại backend. | **PASS** |
| **VI. BMW Design DNA** | `request_receipt.html` mở rộng và `src/templates/sales/token_manage.html` tuân thủ `theme.css` (`0px` border-radius, `#1c69d4`, `#1a2129`, Bootstrap Icons 1.11+, responsive `390 px` & `1366×768`). | **PASS** |

## Project Structure

### Documentation (this feature)

```text
specs/010-public-request-confirmation/
├── spec.md                              # Đặc tả yêu cầu người dùng (PUB-03)
├── plan.md                              # Kế hoạch triển khai kỹ thuật (file này)
├── research.md                          # Khảo sát & quyết định kỹ thuật (Phase 0)
├── data-model.md                        # Mô hình dữ liệu RequestLookupToken & AuditLog (Phase 1)
├── quickstart.md                        # Kịch bản kiểm chứng đầu-cuối (Phase 1)
├── contracts/
│   └── lookup-token-contract.yaml       # Hợp đồng màn hình xác nhận & SAL token API/SSR (Phase 1)
└── checklists/
    └── requirements.md                  # Bảng kiểm tra chất lượng đặc tả
```

### Source Code (repository root)

```text
src/
├── core/
│   └── security.py                      # Thêm "/sales" vào danh sách apply_no_cache_headers
├── models/
│   ├── __init__.py                      # Export RequestLookupToken, LookupTokenAuditLog, enums
│   └── lookup_token.py                  # Model RequestLookupToken & LookupTokenAuditLog
├── schemas/
│   ├── service_request.py               # Bổ sung lookup_token & lookup_token_notice vào Receipt DTO
│   └── lookup_token.py                  # Schema cho SAL token status, audit item, reissue/revoke payload
├── repositories/
│   └── lookup_token_repo.py             # DAO cấp/thu hồi nguyên tử và truy vấn audit logs
├── services/
│   ├── lookup_token_service.py          # Sinh token 192-bit, SHA-256 hash, verify, reissue/revoke bởi SAL
│   └── service_request_service.py       # Gọi cấp token khi tạo mới ServiceRequest (không cấp khi replay/fail)
├── api/v1/
│   ├── api_router.py                    # Mount sales_requests_router
│   └── sales_requests.py                # REST API cho SAL xem trạng thái, thu hồi & cấp lại token
├── web/
│   ├── public.py                        # Truyền/đọc lookup_token qua session trên /requests/new -> /requests/confirmation
│   └── sales_tokens.py                  # SSR views cho SAL tra cứu & thu hồi/cấp lại token (/sales/requests/token)
├── templates/
│   ├── base.html                        # Thêm liên kết điều hướng Quản Lý Token Tra Cứu cho vai trò SAL
│   ├── public/
│   │   └── request_receipt.html         # Hiển thị token tra cứu, nút sao chép, hướng dẫn bảo mật & cảnh báo
│   └── sales/
│       └── token_manage.html            # Giao diện nội bộ SAL thu hồi / cấp lại token kèm audit trail
└── main.py                              # Đăng ký web_sales_tokens_router

tests/
├── conftest.py                          # Mount web_sales_tokens_router vào test_app
├── unit/
│   └── test_lookup_token_service.py     # Unit test entropy >= 128-bit, SHA-256 hash, verify, revoke/reissue, no log leak
├── integration/
│   └── test_public_confirmation_token.py # Integration test confirmation token, no URL/DB leak, failure safety, SAL UI
└── contract/
    └── test_sales_token_api.py          # Contract test API thu hồi/cấp lại bởi SAL và chặn 401/403 vai trò khác
```

**Structure Decision**: Tách `LookupTokenService` và `RequestLookupToken` thành module độc lập dưới `src/` để vừa tích hợp sạch vào `PUB-02`/`PUB-03`, vừa cung cấp trực tiếp hàm xác thực băm `verify_token()` cho `PUB-04` (tra cứu tiến độ công khai).

## Complexity Tracking

*Không có vi phạm hay ngoại lệ nào so với Hiến pháp dự án.*
