# Quickstart Validation Guide: PAY-01 — Xác định khoản phải thu

**Feature Branch**: `033-payment-receivable-determination`  
**Created**: 2026-11-29

---

## Prerequisites

- Python 3.11+, FastAPI application initialized (`Base.metadata.create_all` creating `cancellation_financial_exceptions` and updated `service_order_audit_logs` check constraint).
- Test users seeded for roles: `fin_test` (`FIN`), `sal_test` (`SAL`), `mgr_test` (`MGR`), `dsp_test` (`DSP`), `whs_test` (`WHS`), `adm_test` (`ADM`).

---

## Validation Commands

```powershell
# Chạy unit + contract + integration tests cho PAY-01
python -m pytest tests/unit/test_payment_receivable_service.py tests/contract/test_payment_receivable_api.py tests/integration/test_payment_receivable_workflow.py -v

# Chạy toàn bộ regression suite
python -m pytest --tb=short -q
```

---

## End-to-End Validation Scenarios

### Kịch bản 1 — Ví dụ đối chiếu bắt buộc (SRS / `06_Payment_Tracking.pdf`)
1. Tạo đơn dịch vụ `CONFIRMED` từ báo giá chốt `2.000.000 đồng` (kèm 1 báo giá `DRAFT` hoặc `SUPERSEDED` khác trên cùng yêu cầu).
2. Tạo 1 phụ phí `200.000 đồng` và để `MGR` phê duyệt (`APPROVED`); tạo thêm 1 phụ phí `100.000 đồng` giữ ở `PENDING`.
3. Đăng nhập `FIN` gọi [`GET /api/v1/finance/receivables/{order_code}`](./contracts/payment-receivables-api.md#12-get-apiv1financereceivablesorder_code) hoặc mở `/finance/receivables/{order_code}`:
   - `locked_amount_vnd == 2000000`, `approved_surcharges_vnd == 200000`, `total_receivable_vnd == 2200000`.
   - Phụ phí `100.000` và báo giá nháp xuất hiện ở vùng tham khảo loại trừ (`included_in_receivable = false`).
   - `collected_amount_vnd == 0`, `remaining_amount_vnd == 2200000`, `payment_status == "UNPAID"`.
4. Cho `MGR` từ chối phụ phí `100.000` (`REJECTED`) → kiểm tra lại `total_receivable_vnd` vẫn giữ nguyên `2200000`.

### Kịch bản 2 — Tách biệt hoàn thành vận hành và thanh toán (`BR-06`)
1. Chuyển đơn vận hành ở Kịch bản 1 sang trạng thái hoàn tất (`COMPLETED`) khi `collected_amount_vnd == 0`.
2. Mở `/finance/receivables/{order_code}`: xác nhận `order_status == "COMPLETED"` nhưng `payment_status == "UNPAID"` và `remaining_amount_vnd == 2200000` (không tự chuyển `PAID`).

### Kịch bản 3 — Bất biến nguồn giá & phân quyền `FIN` (`FR-005`)
1. Đăng nhập `FIN`, kiểm tra giao diện chi tiết `/finance/receivables/{order_code}` không có form sửa giá/phụ phí (`can_edit_pricing_sources == false`).
2. Thử gọi API sửa/phát hành báo giá hoặc duyệt phụ phí bằng session `FIN` → nhận `403 Forbidden`.

### Kịch bản 4 — Đơn `CANCELLED` & Hồ sơ nghĩa vụ ngoại lệ (`FR-007`, `FR-008`)
1. Tạo đơn `CONFIRMED` giá chốt `3.000.000 đồng`, sau đó `MGR` hủy hợp lệ (`CANCELLED`).
2. Kiểm tra `GET /api/v1/finance/receivables` (mặc định): đơn hủy không xuất hiện trong danh sách cần thu.
3. Kiểm tra `GET /api/v1/finance/receivables/{order_code}`: `total_receivable_vnd == 0`, `remaining_amount_vnd == 0`, `payment_status == "NOT_APPLICABLE"`, vẫn giữ `locked_amount_vnd == 3000000`.
4. Đăng nhập `FIN`, gọi `POST /api/v1/finance/receivables/{order_code}/exceptions` (`500.000 đồng`, lý do hợp lệ) → `201 Created`, ghi nhận `FINANCE_EXCEPTION_APPROVED`, gửi lại cùng `idempotency_key` → `200 OK` replay; `total_receivable_vnd` chuẩn vẫn là `0`, `exception_total_vnd == 500000`.

### Kịch bản 5 — Phân quyền & Cô lập công khai (`FR-009`, `FR-010`, `BR-18`)
1. `SAL`, `MGR` xem được `/finance/receivables` và `/finance/receivables/{order_code}` (read-only), nhưng bị `403` khi POST `/exceptions`.
2. `DSP` truy cập `/api/v1/finance/receivables/{order_code}/coordination`: thành công với đơn `FREIGHT`/`RENTAL` (không thấy số tiền/giá chốt), nhận `403` với đơn `WAREHOUSE` và nhận `403` tại `/api/v1/finance/receivables`.
3. `WHS` truy cập coordination thành công với đơn `WAREHOUSE`, nhận `403` với đơn `FREIGHT`.
4. `ADM` và ẩn danh bị chặn toàn bộ.
5. `PUB-04` (`POST /api/v1/public/lookup`) không lộ số tiền, phụ phí, công nợ hay nghĩa vụ ngoại lệ.
