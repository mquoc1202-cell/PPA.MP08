# Quickstart Validation: Tra cứu lịch sử thao tác (ADM-04)

1. Đăng nhập bằng `mgr_user` (`MGR`) và mở **Lịch Sử Thao Tác** (`/audit-logs`).
2. Lọc theo `entity_type`, `entity_code`, `actor`, `action`, `from_date`, `to_date` → xác nhận hiển thị `BUSINESS_AUDIT`, thời gian `Asia/Ho_Chi_Minh`, trước/sau, lý do.
3. Click link đối tượng nguồn (ví dụ đơn hàng/chuyến hàng/lô kho) → mở đúng trang chi tiết.
4. Đăng nhập bằng `sal_user`, `dsp_user`, `whs_user`, `fin_user` → truy cập `/audit-logs` và `/api/v1/audit-logs` nhận `403`.
5. Chạy `pytest tests/unit/test_audit_lookup_service.py tests/contract/test_audit_lookup_api.py tests/integration/test_audit_lookup_workflow.py -v`.
