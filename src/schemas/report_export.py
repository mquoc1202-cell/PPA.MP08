import enum
from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class ReportType(str, enum.Enum):
    ORDERS = "ORDERS"
    VEHICLE_SCHEDULE = "VEHICLE_SCHEDULE"
    INVENTORY = "INVENTORY"
    RECEIVABLES = "RECEIVABLES"


class ExportScope(str, enum.Enum):
    ALL = "ALL"
    PAGE = "PAGE"


class ReportExportAuditItem(BaseModel):
    id: int
    report_type: str
    export_scope: str
    filter_summary: Optional[str] = None
    row_count: int
    actor_username: str
    exported_at: datetime
