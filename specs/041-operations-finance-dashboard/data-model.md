# Data Model: Dashboard vận hành và tài chính cơ bản (ADM-05)

## 1. Read Models (`src/schemas/dashboard.py`)
- `DashboardRequestsMetrics`: `new_count`, `unassigned_count`, `period_new_count`
- `DashboardOrdersMetrics`: `total_active`, `by_service_type` (`FREIGHT`, `RENTAL`, `WAREHOUSE`), `by_status` (`CONFIRMED`, `IN_PROGRESS`, `COMPLETED`, `CANCELLED`), `period_confirmed_count`, `period_completed_count`, `period_completed_value_vnd` (nhãn: *"Tổng giá trị đơn đã hoàn tất"*)
- `DashboardTransportMetrics`: `in_progress_count`, `overdue_count`
- `DashboardRentalsMetrics`: `in_progress_count`, `overdue_count`
- `DashboardFleetMetrics`: `total_trucks`, `active_trucks`, `in_use_trucks`, `maintenance_trucks`, `inactive_trucks`, `total_drivers`, `active_drivers`, `active_bookings`
- `DashboardWarehouseMetrics`: `lots_with_stock_count` (`DISTINCT` lô có tồn > 0, không cộng dồn khác đơn vị)
- `DashboardFinanceMetrics`: `total_receivable_vnd`, `overdue_orders_count`, `period_net_collected_vnd`
- `DashboardSummaryPayload`: `snapshot_at_vn`, `period_from`, `period_to`, cùng các miền optional (`None` nếu ngoài quyền vai trò).
