from datetime import date
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class DashboardRequestsMetrics(BaseModel):
    new_count: int = 0
    unassigned_count: int = 0
    period_new_count: int = 0


class DashboardOrdersMetrics(BaseModel):
    total_active: int = 0
    by_service_type: Dict[str, int] = Field(default_factory=dict)
    by_status: Dict[str, int] = Field(default_factory=dict)
    period_confirmed_count: int = 0
    period_completed_count: int = 0
    period_completed_value_vnd: int = 0
    period_completed_value_label: str = "Tổng giá trị đơn đã hoàn tất"


class DashboardTransportMetrics(BaseModel):
    in_progress_count: int = 0
    overdue_count: int = 0


class DashboardRentalsMetrics(BaseModel):
    in_progress_count: int = 0
    overdue_count: int = 0


class DashboardFleetMetrics(BaseModel):
    total_trucks: int = 0
    active_trucks: int = 0
    in_use_trucks: int = 0
    maintenance_trucks: int = 0
    inactive_trucks: int = 0
    total_drivers: int = 0
    active_drivers: int = 0
    inactive_drivers: int = 0
    active_bookings: int = 0


class DashboardWarehouseMetrics(BaseModel):
    lots_with_stock_count: int = 0


class DashboardFinanceMetrics(BaseModel):
    total_receivable_vnd: int = 0
    overdue_orders_count: int = 0
    period_net_collected_vnd: int = 0


class DashboardSummaryPayload(BaseModel):
    snapshot_at_vn: str
    period_from: Optional[date] = None
    period_to: Optional[date] = None
    requests: Optional[DashboardRequestsMetrics] = None
    orders: Optional[DashboardOrdersMetrics] = None
    transport: Optional[DashboardTransportMetrics] = None
    rentals: Optional[DashboardRentalsMetrics] = None
    fleet: Optional[DashboardFleetMetrics] = None
    warehouse: Optional[DashboardWarehouseMetrics] = None
    finance: Optional[DashboardFinanceMetrics] = None


class DashboardSummaryResponse(BaseModel):
    success: bool = True
    data: Optional[DashboardSummaryPayload] = None
    error: Optional[str] = None
    meta: Dict[str, Any] = Field(default_factory=dict)


class DashboardDrilldownItem(BaseModel):
    code: str
    title: str
    status: str
    detail_url: Optional[str] = None
    meta: Dict[str, Any] = Field(default_factory=dict)


class DashboardDrilldownResponse(BaseModel):
    success: bool = True
    data: List[DashboardDrilldownItem] = Field(default_factory=list)
    error: Optional[str] = None
    meta: Dict[str, Any] = Field(default_factory=dict)
