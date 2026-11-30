# Quickstart Validation: Dashboard vận hành & tài chính (ADM-05)

1. Đăng nhập bằng `mgr_user` (`MGR`) → mở `/dashboard` và gọi `GET /api/v1/dashboard/summary`.
2. Kiểm tra đầy đủ 7 miền chỉ số, thời gian `snapshot_at_vn`, lọc `from_date` & `to_date` theo `Asia/Ho_Chi_Minh`.
3. Kiểm tra drill-down `GET /api/v1/dashboard/drilldown/overdue_receivables` và `lots_with_stock` khớp số lượng trên thẻ.
4. Đăng nhập `dsp_user` (`DSP`) và `whs_user` (`WHS`) → gọi `GET /api/v1/dashboard/summary`, xác nhận `finance` là `null` và `GET /api/v1/dashboard/drilldown/overdue_receivables` trả `403`.
5. Chạy `pytest tests/unit/test_dashboard_service.py tests/contract/test_dashboard_api.py tests/integration/test_dashboard_workflow.py -v`.
