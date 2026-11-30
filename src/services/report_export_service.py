import csv
import io
from datetime import date, datetime, time, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError
from src.core.logging import get_logger
from src.core.security import PermissionDeniedError
from src.models.service_order import ServiceOrderStatus
from src.repositories.report_export_repo import ReportExportRepository
from src.schemas.auth import UserSession
from src.schemas.report_export import ExportScope, ReportExportAuditItem, ReportType

logger = get_logger("report_export_service")
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

_REPORT_ROLE_MATRIX: Dict[str, List[str]] = {
    ReportType.ORDERS.value: ["MGR", "SAL"],
    ReportType.VEHICLE_SCHEDULE.value: ["MGR", "SAL", "DSP"],
    ReportType.INVENTORY.value: ["MGR", "SAL", "WHS", "DSP"],
    ReportType.RECEIVABLES.value: ["MGR", "SAL", "FIN"],
}

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection (=, +, -, @, tab, CR) in text cells (ADM-06)."""
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    stripped = text.lstrip(" ")
    if stripped.startswith(_FORMULA_PREFIXES):
        return f"'{text}"
    return text


class ReportExportService:
    """Service enforcing per-report RBAC, CSV formula neutralization, and BR-17 export audit (ADM-06)."""

    def __init__(self, db: Session):
        self.db = db
        self.repo = ReportExportRepository(db)

    def allowed_report_types_for_user(self, current_user: UserSession) -> List[str]:
        return [
            rt
            for rt, roles in _REPORT_ROLE_MATRIX.items()
            if current_user.has_any_role(roles)
        ]

    def _to_vn_str(self, dt_utc_naive: Optional[datetime]) -> str:
        if dt_utc_naive is None:
            return ""
        return dt_utc_naive.replace(tzinfo=timezone.utc).astimezone(VN_TZ).strftime("%Y-%m-%d %H:%M:%S")

    def export_csv(
        self,
        *,
        current_user: UserSession,
        report_type: str,
        status: Optional[str] = None,
        search: Optional[str] = None,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
        export_scope: str = ExportScope.ALL.value,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[str, bytes]:
        rt = (report_type or "").strip().upper()
        if rt not in _REPORT_ROLE_MATRIX:
            raise BusinessRuleViolationError(f"Loại báo cáo '{report_type}' không hợp lệ.")

        allowed_roles = _REPORT_ROLE_MATRIX[rt]
        if not current_user.has_any_role(allowed_roles):
            raise PermissionDeniedError(f"Bạn không có quyền xuất báo cáo '{rt}'.")

        scope = (export_scope or ExportScope.ALL.value).strip().upper()
        if scope not in (ExportScope.ALL.value, ExportScope.PAGE.value):
            raise BusinessRuleViolationError("Phạm vi xuất phải là ALL hoặc PAGE.")

        if from_date and to_date and from_date > to_date:
            raise BusinessRuleViolationError("Ngày bắt đầu (from_date) không được lớn hơn ngày kết thúc (to_date).")

        from_utc: Optional[datetime] = None
        to_utc: Optional[datetime] = None
        if from_date:
            from_utc = datetime.combine(from_date, time.min, tzinfo=VN_TZ).astimezone(timezone.utc).replace(tzinfo=None)
        if to_date:
            to_utc = datetime.combine(to_date, time.max, tzinfo=VN_TZ).astimezone(timezone.utc).replace(tzinfo=None)

        now_vn = datetime.now(timezone.utc).astimezone(VN_TZ)
        exported_at_vn = now_vn.strftime("%Y-%m-%d %H:%M:%S")
        file_ts = now_vn.strftime("%Y%m%d_%H%M%S")
        filename = f"report_{rt.lower()}_{file_ts}.csv"

        headers: List[str] = []
        data_rows: List[List[Any]] = []
        summary_row: Optional[List[Any]] = None

        if rt == ReportType.ORDERS.value:
            all_rows = self.repo.query_orders(status=status, search=search, from_utc=from_utc, to_utc=to_utc)
            selected = all_rows if scope == ExportScope.ALL.value else all_rows[(page - 1) * page_size : page * page_size]
            headers = ["Mã Đơn", "Dịch Vụ", "Khách Hàng", "Trạng Thái", "Ngày Xác Nhận (VN)", "Đơn Vị Tiền", "Giá Trị Chốt (VND)"]
            total_amount = 0
            for order, cust_name in selected:
                amt = int(order.locked_amount_vnd or 0)
                if order.status != ServiceOrderStatus.CANCELLED.value:
                    total_amount += amt
                data_rows.append([
                    order.order_code,
                    order.service_type,
                    cust_name or "",
                    order.status,
                    self._to_vn_str(order.confirmed_at),
                    "VND",
                    amt,
                ])
            summary_row = ["TỔNG ĐỐI CHIẾU", f"{len(data_rows)} đơn", "", "", "", "VND", total_amount]

        elif rt == ReportType.VEHICLE_SCHEDULE.value:
            all_rows = self.repo.query_vehicle_schedule(status=status, search=search, from_utc=from_utc, to_utc=to_utc)
            selected = all_rows if scope == ExportScope.ALL.value else all_rows[(page - 1) * page_size : page * page_size]
            headers = ["Mã Lịch", "Biển Số Xe", "Loại Nghiệp Vụ", "Mã Nguồn", "Trạng Thái", "Bắt Đầu (VN)", "Kết Thúc (VN)"]
            for booking, plate in selected:
                data_rows.append([
                    f"BK-{booking.id}",
                    plate or "",
                    booking.service_type,
                    booking.source_reference_code,
                    booking.status,
                    self._to_vn_str(booking.start_time),
                    self._to_vn_str(booking.end_time),
                ])
            summary_row = ["TỔNG ĐỐI CHIẾU", f"{len(data_rows)} lượt giữ lịch", "", "", "", "", ""]

        elif rt == ReportType.INVENTORY.value:
            all_rows = self.repo.query_inventory(status=status, search=search)
            selected = all_rows if scope == ExportScope.ALL.value else all_rows[(page - 1) * page_size : page * page_size]
            headers = ["Mã Lô", "Trạng Thái Lô", "Khách Hàng", "Mã Hàng", "Mô Tả Hàng", "Đơn Vị Đếm", "Tồn Hiện Tại", "Ngày Nhập Đầu (VN)"]
            for line, lot, cust_name in selected:
                data_rows.append([
                    lot.lot_code,
                    lot.status,
                    cust_name or "",
                    line.item_code,
                    line.item_description,
                    line.counting_unit,
                    line.current_stock_quantity,
                    self._to_vn_str(lot.first_inbound_at),
                ])
            summary_row = ["TỔNG ĐỐI CHIẾU", f"{len(data_rows)} dòng tồn", "", "", "", "(Không cộng khác đơn vị)", "", ""]

        elif rt == ReportType.RECEIVABLES.value:
            all_rows = self.repo.query_receivables(status=status, search=search, from_utc=from_utc, to_utc=to_utc)
            selected = all_rows if scope == ExportScope.ALL.value else all_rows[(page - 1) * page_size : page * page_size]
            headers = ["Mã Đơn", "Khách Hàng", "Trạng Thái", "Hạn Thanh Toán", "Đơn Vị Tiền", "Phải Thu Hiệu Lực (VND)", "Đã Thu (VND)", "Còn Phải Thu (VND)"]
            sum_eff = 0
            sum_col = 0
            sum_rem = 0
            for order, cust_name in selected:
                is_cancelled = order.status == ServiceOrderStatus.CANCELLED.value
                eff = 0 if is_cancelled else int(order.locked_amount_vnd or 0)
                col = int(order.collected_amount_vnd or 0)
                rem = 0 if is_cancelled else max(0, eff - col)
                sum_eff += eff
                sum_col += col
                sum_rem += rem
                data_rows.append([
                    order.order_code,
                    cust_name or "",
                    order.status,
                    order.payment_due_date.isoformat() if order.payment_due_date else "",
                    "VND",
                    eff,
                    col,
                    rem,
                ])
            summary_row = ["TỔNG ĐỐI CHIẾU", f"{len(data_rows)} đơn", "", "", "VND", sum_eff, sum_col, sum_rem]

        filter_summary = (
            f"status={status or 'ALL'}; search={search or ''}; "
            f"from={from_date.isoformat() if from_date else ''}; "
            f"to={to_date.isoformat() if to_date else ''}; scope={scope}"
        )

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Loại báo cáo", rt])
        writer.writerow(["Điều kiện lọc", sanitize_csv_cell(filter_summary)])
        writer.writerow(["Thời điểm xuất (Asia/Ho_Chi_Minh)", exported_at_vn])
        writer.writerow([])
        writer.writerow(headers)
        for row in data_rows:
            writer.writerow([sanitize_csv_cell(c) for c in row])
        if summary_row:
            writer.writerow([sanitize_csv_cell(c) for c in summary_row])

        csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")

        self.repo.add_export_audit(
            report_type=rt,
            export_scope=scope,
            filter_summary=filter_summary,
            row_count=len(data_rows),
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
        logger.info("User '%s' exported %s (%s rows, scope=%s)", current_user.username, rt, len(data_rows), scope)
        return filename, csv_bytes

    def list_recent_exports(self, limit: int = 20) -> List[ReportExportAuditItem]:
        rows = self.repo.list_recent_exports(limit=limit)
        return [
            ReportExportAuditItem(
                id=r.id,
                report_type=r.report_type,
                export_scope=r.export_scope,
                filter_summary=r.filter_summary,
                row_count=r.row_count,
                actor_username=r.actor_username,
                exported_at=r.exported_at,
            )
            for r in rows
        ]
