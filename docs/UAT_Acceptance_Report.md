# Báo Cáo Nghiệm Thu & Truy Vết Yêu Cầu (UAT Acceptance & Traceability Report)

> **Tài liệu tham chiếu:** `docs/08_Acceptance_and_Traceability.pdf` (Mục 1 – Mục 8)  
> **Ngày lập báo cáo:** 2026-11-30  
> **Trạng thái tổng thể:** **PASS** (352 kiểm thử nền + 17 kiểm thử nghiệm thu E2E/NEG/NFR = **369 passed, 0 failed**)

---

## 1. Bộ Dữ Liệu UAT & Tài Khoản Kiểm Thử (Mục 2)

Đã triển khai hàm `seed_uat_acceptance_dataset(db)` (idempotent) trong `src/core/seed.py` và kiểm chứng qua `tests/unit/test_uat_seed_dataset.py` + lifespan `TestClient(app)`:

| Nhóm dữ liệu | Yêu cầu Mục 2 | Kết quả thực tế trong DB | Trạng thái |
| :--- | :--- | :--- | :--- |
| **Tài khoản** | Đủ 6 vai trò (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`), >= 1 tài khoản khóa, >= 1 tài khoản kiêm 2 vai trò | `14` users (đủ 6 vai trò), `1` tài khoản khóa (`locked_user`), `1` tài khoản kiêm nhiệm `dual_mgr_fin` (`MGR` + `FIN`) | **PASS** |
| **Khách hàng** | >= 5 khách (cá nhân/doanh nghiệp, `INACTIVE`, 2 hồ sơ trùng SĐT) | `5` customers, `1` `INACTIVE`, cặp trùng SĐT `0988111222` | **PASS** |
| **Xe / Tài xế** | >= 6 xe (>= 2 tải trọng, `ACTIVE`/`MAINTENANCE`/`INACTIVE`), >= 4 tài xế (có `INACTIVE`) | `7` trucks (có `29C-000.99` `INACTIVE`), `6` drivers (có `TX005` `INACTIVE`) | **PASS** |
| **Website / Yêu cầu** | Đủ 3 dịch vụ, bản nháp/ẩn; >= 12 yêu cầu (thiếu, đóng không tiếp tục, đã tạo đơn) | `12` `PublicContent`, `15` `ServiceRequest` (`CLARIFYING`, `CLOSED_LOST`, `CONFIRMED`) | **PASS** |
| **Báo giá / Đơn** | >= 9 đơn (3/dịch vụ qua nhiều trạng thái), báo giá nhiều phiên bản, hết hạn, từ chối | `12` `Quote` (`ACCEPTED`, `SUPERSEDED`, `SENT` quá hạn, `REJECTED`), `9` `ServiceOrder` | **PASS** |
| **Kho vận** | >= 3 lô (lô 2 dòng khác ĐVT, nhập nhiều lần, xuất một phần, điều chỉnh, lô tồn 0 chờ đóng) | `3` `WarehouseLot` (`LOT-UAT-001..003`), `2` phiếu nhập, `1` phiếu xuất, `1` điều chỉnh (`ADJ-UAT-001`) | **PASS** |
| **Thanh toán** | Chưa thu, thu một phần, thu đủ, quá hạn, đã đảo, đơn hoàn tất còn phải thu | `5` `PaymentTransaction` (`POSTED`, `REVERSED`, `REVERSAL`, một phần/đủ/quá hạn/hoàn tất còn dư nợ) | **PASS** |

---

## 2. Kịch Bản Đầu Cuối Bắt Buộc (Mục 3)

Triển khai tự động tại `tests/e2e/test_e2e_acceptance.py` (**3/3 PASSED**):

| Mã | Tên kịch bản | Phạm vi liên thông | Kết quả |
| :--- | :--- | :--- | :--- |
| **E2E-01** | Vận tải từ website tới hoàn tất và thu tiền | `PUB-01..04` → `SAL-01..07` → `TRN-01..04` → `PAY-01/02/04` → `ADM-04/05` | **PASS** |
| **E2E-02** | Thuê xe và trả muộn có phát sinh | `SAL-08` + `RNT-01..05` + `PAY-01/02/04` + `ADM-04/05` | **PASS** |
| **E2E-03** | Kho nhập nhiều lần xuất từng phần và nối vận tải | `WHS-01..06` + `TRN-02..04` + `PAY-01/02` | **PASS** |

> **Lỗi phát hiện & đã khắc phục trong quá trình chạy E2E-01:** `src/repositories/dashboard_repo.py:259` dùng sai enum `PaymentTransactionType.RECEIPT.value` (không tồn tại) thay cho `PaymentTransactionType.COLLECTION.value`; đã sửa và xác minh qua `E2E-01`.

---

## 3. Kiểm Tra Ngoại Lệ & Kiểm Soát Nghiệp Vụ (Mục 4)

Triển khai tự động tại `tests/e2e/test_neg_acceptance.py` bao phủ toàn bộ **NEG-01 đến NEG-24** (**9/9 test functions PASSED**):

- **Nhóm Public & Intake (`NEG-01` – `NEG-03`)**: Validate form/ngày/trọng lượng âm, idempotency theo `submission_key`, token sai/thu hồi không lộ hồ sơ, cảnh báo trùng SĐT không tự gộp, chặn tạo mới với khách `INACTIVE`.
- **Nhóm Báo giá & Đơn hàng (`NEG-04` – `NEG-05`)**: Chặn chấp thuận báo giá `SUPERSEDED`/`EXPIRED`, xác nhận lặp giữ nguyên 1 đơn duy nhất.
- **Nhóm Điều phối & Thuê xe (`NEG-06` – `NEG-11`)**: Chặn trùng lịch cross-service (vận tải vs thuê xe), cho phép lịch liền kề (`end == next_start`), chặn xe thiếu tải/`MAINTENANCE`/tài xế `INACTIVE`, chặn ngừng xe khi còn lịch tương lai, chặn giao hàng trước nhận hàng/thiếu bằng chứng, chặn km trả < km giao hoặc trả trước bàn giao.
- **Nhóm Kho vận (`NEG-12` – `NEG-15`)**: Chặn xuất vượt tồn & idempotency không trừ đôi, chặn điều chỉnh giảm nhập vượt nguồn tồn, chặn đổi ĐVT sau giao dịch & tách riêng `unit_totals`, chặn đóng lô khi còn tồn/phiếu nháp/phụ phí chờ.
- **Nhóm Phụ phí, Thanh toán, Hủy đơn & Phân quyền (`NEG-16` – `NEG-24`)**: Phụ phí chờ duyệt không cộng công nợ, chặn thu vượt số dư & đảo thu 2 lần, hủy đơn hợp lệ giải phóng booking & chặn hủy khi đã thu/đang chạy, tính đúng `is_payment_overdue`, chặn RBAC sai vai trò & khóa ADM cuối cùng, ẩn CMS `DRAFT`/`HIDDEN`, kiểm tra audit log bất biến.

---

## 4. Ma Trận Truy Vết User Story (Mục 5)

| Phân hệ | User Story | Thành phần mã nguồn chính (`src/`) | Bằng chứng kiểm thử (`tests/`) |
| :--- | :--- | :--- | :--- |
| **Public Website** | `PUB-01` – `PUB-05` | `api/v1/public_requests.py`, `api/v1/public_lookup.py`, `services/public_content_service.py`, `services/service_request_service.py`, `services/progress_lookup_service.py` | `E2E-01/02`, `NEG-01/02/23`, `test_public_website.py`, `test_public_progress_lookup.py` |
| **Kinh doanh** | `SAL-01` – `SAL-09` | `services/customer_service.py`, `sales_intake_service.py`, `sales_assignment_service.py`, `quote_service.py`, `service_order_service.py`, `surcharge_service.py`, `order_cancellation_service.py` | `E2E-01/02/03`, `NEG-02/03/04/05/16/19/24`, `tests/unit/test_*sales*`, `test_quote_*` |
| **Vận tải** | `TRN-01` – `TRN-05` | `services/truck_service.py`, `driver_service.py`, `dispatch_service.py`, `trip_tracking_service.py`, `delivery_service.py`, `incident_service.py` | `E2E-01/03`, `NEG-06/07/08/09/10`, `test_dispatch.py`, `test_delivery.py` |
| **Thuê xe** | `RNT-01` – `RNT-05` | `services/rental_reservation_service.py`, `api/v1/rentals.py`, `web/rentals.py` | `E2E-02`, `NEG-06/07/08/10/11`, `test_rental_*` |
| **Kho vận** | `WHS-01` – `WHS-06` | `services/warehouse_service.py`, `warehouse_inbound_service.py`, `warehouse_outbound_service.py`, `warehouse_inventory_service.py`, `warehouse_adjustment_service.py` | `E2E-03`, `NEG-12/13/14/15`, `test_warehouse_*` |
| **Thanh toán** | `PAY-01` – `PAY-04` | `services/receivable_service.py`, `payment_service.py`, `api/v1/finance_*.py` | `E2E-01/02/03`, `NEG-16/17/18/20`, `test_payment_*` |
| **Quản trị** | `ADM-01` – `ADM-05` | `services/admin_user_service.py`, `shared_catalog_service.py`, `audit_lookup_service.py`, `dashboard_service.py` | `E2E-01/02`, `NEG-14/20/21/22/24`, `test_admin_*`, `test_dashboard_*` |
| **Xuất báo cáo** | `ADM-06` (*Should*) | `services/report_export_service.py`, `api/v1/reports.py`, `web/reports.py` | `test_report_export_service.py`, `test_report_export_api.py`, `test_report_export_workflow.py` |

---

## 5. Kiểm Tra Phi Chức Năng (Mục 6)

Triển khai tự động tại `tests/e2e/test_nfr_acceptance.py` (**5/5 PASSED**):

| Yêu cầu | Nội dung xác nhận | Kết quả |
| :--- | :--- | :--- |
| **NFR-01/02/03** | Đăng nhập sai bị từ chối, truy cập nội bộ khi chưa đăng nhập chuyển hướng `/login`, không lộ `password_hash` hay token | **PASS** (`test_nfr_01_02_03_auth_and_token_hygiene`) |
| **NFR-04** | Mô phỏng 20 phiên đồng thời gửi request `/` và `/lookup` qua `httpx.AsyncClient`; `error_rate = 0%`, `p95 < 5000ms` | **PASS** (`test_nfr_04_twenty_concurrent_sessions_p95_and_error_rate`) |
| **NFR-05** | Idempotency & concurrency safety (`NEG-01/05/07/12/16/17/18`) | **PASS** |
| **NFR-07/12** | Làm sạch thẻ `<script>` XSS trong CMS và chặn tệp đính kèm vượt quá `5 MB` | **PASS** (`test_nfr_07_12_upload_validation_and_xss_sanitization`) |
| **NFR-09** | Sao lưu nóng SQLite (`sqlite3.Connection.backup`) và đối chiếu toàn vẹn số bản ghi các bảng nghiệp vụ chính | **PASS** (`test_nfr_09_sqlite_backup_and_restore_integrity`) |
| **NFR-10/11** | Smoke test `/docs` (Swagger UI) và `/openapi.json` trả về `200 OK` với đầy đủ schema API | **PASS** (`test_nfr_10_11_openapi_and_docs_smoke_test`) |

---

## 6. Bộ Bàn Giao & Tiêu Chí Kết Thúc (Mục 7)

- **Tài liệu đặc tả & thiết kế:** Đầy đủ `docs/00_Overall_SRS.pdf` – `docs/08_Acceptance_and_Traceability.pdf` và thư mục `specs/` (từ `001` đến `039`).
- **Tài liệu API & dữ liệu UAT:** OpenAPI 3.0 tại `/docs` & `/openapi.json`; bộ dữ liệu UAT idempotent tại `src/core/seed.py` và `freight.db`.
- **Tiêu chí Go-Live:**
  - Tất cả yêu cầu **Must** và **Should** (`ADM-06`) đã triển khai và vượt qua kiểm thử tự động (`352` unit/contract/integration + `17` E2E/NEG/NFR).
  - Số tồn kho, công nợ phải thu, lịch điều phối/thuê xe đối chiếu nhất quán; không còn lỗi Sev-1/Sev-2 mở.

---

## 7. Kiểm Soát Tài Liệu Nghiệp Vụ & Lịch Sử Phiên Bản (Mục 8)

- **Kiểm tra sử dụng tài liệu (`8.1`):** Các module Policy, SOP, Template, FAQ và Company Profile được kiểm thử qua các bộ test tương ứng (`test_e2e_acceptance.py`, `test_neg_acceptance.py`, `test_public_website.py`).
- **Kiểm toán phiên bản lịch sử (`8.2`):** Đã quét toàn bộ `tests/` và `specs/` đối với các mã tài liệu có phiên bản cũ (`POL-COM-003 v1.0`, `POL-TRN-001 v1.0/v1.1`, `SOP-WHS-001 v1.0`, `SOP-ADM-001 v1.0`). Kết quả: **0 test case** lấy phiên bản `v1.0` hoặc `SUPERSEDED` làm nguồn kỳ vọng; toàn bộ spec kho vận sử dụng phiên bản hiện hành `SOP-WHS-001 v1.1 ACTIVE`.
