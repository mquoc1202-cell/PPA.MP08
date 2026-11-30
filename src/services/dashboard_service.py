from datetime import date, datetime, time, timezone
from typing import List, Optional, Tuple
from zoneinfo import ZoneInfo
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.security import PermissionDeniedError
from src.repositories.dashboard_repo import DashboardRepository
from src.schemas.auth import UserSession
from src.schemas.dashboard import (
    DashboardDrilldownItem,
    DashboardFinanceMetrics,
    DashboardFleetMetrics,
    DashboardOrdersMetrics,
    DashboardRentalsMetrics,
    DashboardRequestsMetrics,
    DashboardSummaryPayload,
    DashboardTransportMetrics,
    DashboardWarehouseMetrics,
)

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


class DashboardService:
    """Service computing role-scoped operational & financial dashboard metrics (ADM-05 / POL-ADM-002)."""

    def __init__(self, db: Session):
        self.db = db
        self.repo = DashboardRepository(db)

    def _parse_date_range(
        self, from_date: Optional[date], to_date: Optional[date]
    ) -> Tuple[Optional[datetime], Optional[datetime]]:
        if from_date and to_date and from_date > to_date:
            raise BusinessRuleViolationError("Ngày bắt đầu (from_date) không được lớn hơn ngày kết thúc (to_date).")
        from_utc: Optional[datetime] = None
        to_utc: Optional[datetime] = None
        if from_date:
            from_utc = datetime.combine(from_date, time.min, tzinfo=VN_TZ).astimezone(timezone.utc).replace(tzinfo=None)
        if to_date:
            to_utc = datetime.combine(to_date, time.max, tzinfo=VN_TZ).astimezone(timezone.utc).replace(tzinfo=None)
        return from_utc, to_utc

    def get_summary(
        self,
        *,
        current_user: UserSession,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
    ) -> DashboardSummaryPayload:
        from_utc, to_utc = self._parse_date_range(from_date, to_date)
        now_utc_aware = datetime.now(timezone.utc)
        now_utc = now_utc_aware.replace(tzinfo=None)
        now_vn = now_utc_aware.astimezone(VN_TZ)
        today_vn = now_vn.date()

        can_requests = current_user.has_any_role(["MGR", "SAL"])
        can_orders = current_user.has_any_role(["MGR", "SAL"])
        can_transport = current_user.has_any_role(["MGR", "SAL", "DSP"])
        can_rentals = current_user.has_any_role(["MGR", "SAL", "DSP"])
        can_fleet = current_user.has_any_role(["MGR", "SAL", "DSP"])
        can_warehouse = current_user.has_any_role(["MGR", "SAL", "WHS"])
        can_finance = current_user.has_any_role(["MGR", "SAL", "FIN"])

        requests_metrics = None
        if can_requests:
            new_cnt, unass_cnt = self.repo.get_requests_snapshot()
            per_new = self.repo.get_requests_period_new(from_utc, to_utc)
            requests_metrics = DashboardRequestsMetrics(
                new_count=new_cnt,
                unassigned_count=unass_cnt,
                period_new_count=per_new,
            )

        orders_metrics = None
        if can_orders:
            total_active, by_type, by_status = self.repo.get_orders_snapshot()
            per_conf, per_comp, per_comp_val = self.repo.get_orders_period_metrics(from_utc, to_utc)
            orders_metrics = DashboardOrdersMetrics(
                total_active=total_active,
                by_service_type=by_type,
                by_status=by_status,
                period_confirmed_count=per_conf,
                period_completed_count=per_comp,
                period_completed_value_vnd=per_comp_val,
            )

        transport_metrics = None
        if can_transport:
            in_prog, over = self.repo.get_transport_snapshot(now_utc)
            transport_metrics = DashboardTransportMetrics(in_progress_count=in_prog, overdue_count=over)

        rentals_metrics = None
        if can_rentals:
            in_prog, over = self.repo.get_rentals_snapshot(now_utc)
            rentals_metrics = DashboardRentalsMetrics(in_progress_count=in_prog, overdue_count=over)

        fleet_metrics = None
        if can_fleet:
            f = self.repo.get_fleet_snapshot()
            fleet_metrics = DashboardFleetMetrics(**f)

        warehouse_metrics = None
        if can_warehouse:
            lots_cnt = self.repo.get_warehouse_lots_with_stock_count()
            warehouse_metrics = DashboardWarehouseMetrics(lots_with_stock_count=lots_cnt)

        finance_metrics = None
        if can_finance:
            tot_rem, over_ord, net_col = self.repo.get_finance_snapshot(today_vn, from_utc, to_utc)
            finance_metrics = DashboardFinanceMetrics(
                total_receivable_vnd=tot_rem,
                overdue_orders_count=over_ord,
                period_net_collected_vnd=net_col,
            )

        return DashboardSummaryPayload(
            snapshot_at_vn=now_vn.strftime("%Y-%m-%d %H:%M:%S"),
            period_from=from_date,
            period_to=to_date,
            requests=requests_metrics,
            orders=orders_metrics,
            transport=transport_metrics,
            rentals=rentals_metrics,
            fleet=fleet_metrics,
            warehouse=warehouse_metrics,
            finance=finance_metrics,
        )

    def get_drilldown(self, *, metric_key: str, current_user: UserSession) -> List[DashboardDrilldownItem]:
        now_utc_aware = datetime.now(timezone.utc)
        now_utc = now_utc_aware.replace(tzinfo=None)
        today_vn = now_utc_aware.astimezone(VN_TZ).date()

        if metric_key in ("new_requests", "unassigned_requests"):
            if not current_user.has_any_role(["MGR", "SAL"]):
                raise PermissionDeniedError("Bạn không có quyền xem chỉ số yêu cầu.")
            rows = (
                self.repo.drilldown_new_requests()
                if metric_key == "new_requests"
                else self.repo.drilldown_unassigned_requests()
            )
            return [
                DashboardDrilldownItem(
                    code=r.request_code,
                    title=r.customer_name,
                    status=r.status,
                    detail_url=f"/sales/requests/{r.request_code}",
                )
                for r in rows
            ]

        if metric_key == "overdue_trips":
            if not current_user.has_any_role(["MGR", "SAL", "DSP"]):
                raise PermissionDeniedError("Bạn không có quyền xem chỉ số chuyến hàng.")
            return [
                DashboardDrilldownItem(
                    code=t.reference_code,
                    title=f"{t.pickup_address} -> {t.delivery_address}",
                    status=t.status,
                    detail_url=f"/trips/{t.id}",
                )
                for t in self.repo.drilldown_overdue_trips(now_utc)
            ]

        if metric_key == "overdue_rentals":
            if not current_user.has_any_role(["MGR", "SAL", "DSP"]):
                raise PermissionDeniedError("Bạn không có quyền xem chỉ số thuê xe.")
            return [
                DashboardDrilldownItem(
                    code=rn.rental_code,
                    title=rn.desired_vehicle_type,
                    status=rn.status,
                    detail_url=f"/rentals/{rn.rental_code}",
                )
                for rn in self.repo.drilldown_overdue_rentals(now_utc)
            ]

        if metric_key == "lots_with_stock":
            if not current_user.has_any_role(["MGR", "SAL", "WHS"]):
                raise PermissionDeniedError("Bạn không có quyền xem chỉ số lô kho.")
            return [
                DashboardDrilldownItem(
                    code=lot.lot_code,
                    title=lot.cargo_description,
                    status=lot.status,
                    detail_url=f"/warehouse-lots/{lot.lot_code}",
                )
                for lot in self.repo.drilldown_lots_with_stock()
            ]

        if metric_key == "overdue_receivables":
            if not current_user.has_any_role(["MGR", "SAL", "FIN"]):
                raise PermissionDeniedError("Bạn không có quyền xem chỉ số tài chính.")
            return [
                DashboardDrilldownItem(
                    code=o.order_code,
                    title=o.scope_summary,
                    status=o.status,
                    detail_url=f"/finance/receivables/{o.order_code}",
                    meta={
                        "remaining_vnd": max(0, int(o.locked_amount_vnd or 0) - int(o.collected_amount_vnd or 0)),
                        "due_date": o.payment_due_date.isoformat() if o.payment_due_date else None,
                    },
                )
                for o in self.repo.drilldown_overdue_receivables(today_vn)
            ]

        raise EntityNotFoundError(f"Chỉ số '{metric_key}' không tồn tại.")
