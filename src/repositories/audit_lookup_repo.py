from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional
from sqlalchemy.orm import Session

from src.models.account_audit_log import AccountAuditLog
from src.models.payment_due_date_log import PaymentDueDateAuditLog
from src.models.payment_transaction import PaymentTransaction
from src.models.public_content import PublicContent
from src.models.public_content_audit import PublicContentAuditLog
from src.models.quote import Quote
from src.models.quote_audit import QuoteAuditLog
from src.models.rental_audit import RentalAuditLog
from src.models.rental_record import RentalRecord
from src.models.report_export_audit import ReportExportAuditLog
from src.models.service_order import ServiceOrder, ServiceOrderAuditLog
from src.models.service_request import ServiceRequest
from src.models.service_request_audit import ServiceRequestAuditLog
from src.models.shared_catalog import CatalogAuditLog
from src.models.trip import Trip
from src.models.trip_event import TripEvent
from src.models.user import User
from src.models.warehouse_lot import WarehouseLot
from src.models.warehouse_lot_audit import WarehouseLotAuditLog


@dataclass
class RawAuditRow:
    source_table: str
    entity_type: str
    entity_code: str
    entity_id: Optional[int]
    action: str
    actor_username: Optional[str]
    before_value: Optional[str]
    after_value: Optional[str]
    reason: Optional[str]
    created_at_utc: datetime


class AuditLookupRepository:
    """Read-only repository aggregating immutable business audit logs across modules (ADM-04)."""

    def __init__(self, db: Session):
        self.db = db

    def _user_map(self) -> Dict[int, str]:
        return {uid: uname for uid, uname in self.db.query(User.id, User.username).all()}

    def fetch_all_entries(self) -> List[RawAuditRow]:
        users = self._user_map()
        rows: List[RawAuditRow] = []

        # 1. ServiceRequestAuditLog
        req_codes = {i: c for i, c in self.db.query(ServiceRequest.id, ServiceRequest.request_code).all()}
        for r in self.db.query(ServiceRequestAuditLog).all():
            code = req_codes.get(r.service_request_id, f"REQ#{r.service_request_id}")
            rows.append(
                RawAuditRow(
                    source_table="service_request_audit_logs",
                    entity_type="REQUEST",
                    entity_code=code,
                    entity_id=r.service_request_id,
                    action=r.action,
                    actor_username=r.actor_username or users.get(r.actor_user_id),
                    before_value=r.previous_status,
                    after_value=r.new_status,
                    reason=r.reason or r.change_summary,
                    created_at_utc=r.created_at,
                )
            )

        # 2. QuoteAuditLog
        quote_codes = {i: c for i, c in self.db.query(Quote.id, Quote.quote_code).all()}
        for q in self.db.query(QuoteAuditLog).all():
            code = quote_codes.get(q.quote_id, f"QUO#{q.quote_id}")
            rows.append(
                RawAuditRow(
                    source_table="quote_audit_logs",
                    entity_type="QUOTE",
                    entity_code=code,
                    entity_id=q.quote_id,
                    action=q.action,
                    actor_username=q.actor_username or users.get(q.actor_user_id),
                    before_value=q.previous_status,
                    after_value=q.new_status,
                    reason=q.change_summary,
                    created_at_utc=q.created_at,
                )
            )

        # 3. ServiceOrderAuditLog
        ord_codes = {i: c for i, c in self.db.query(ServiceOrder.id, ServiceOrder.order_code).all()}
        for o in self.db.query(ServiceOrderAuditLog).all():
            code = ord_codes.get(o.service_order_id, f"ORD#{o.service_order_id}")
            rows.append(
                RawAuditRow(
                    source_table="service_order_audit_logs",
                    entity_type="ORDER",
                    entity_code=code,
                    entity_id=o.service_order_id,
                    action=o.action,
                    actor_username=o.actor_username or users.get(o.actor_user_id),
                    before_value=o.previous_status,
                    after_value=o.new_status,
                    reason=o.reason or o.change_summary,
                    created_at_utc=o.created_at,
                )
            )

        # 4. TripEvent
        trip_codes = {i: c for i, c in self.db.query(Trip.id, Trip.reference_code).all()}
        for t in self.db.query(TripEvent).all():
            code = trip_codes.get(t.trip_id, f"TRIP#{t.trip_id}")
            rows.append(
                RawAuditRow(
                    source_table="trip_events",
                    entity_type="TRIP",
                    entity_code=code,
                    entity_id=t.trip_id,
                    action=t.event_type,
                    actor_username=users.get(t.recorded_by_user_id),
                    before_value=t.from_status,
                    after_value=t.to_status,
                    reason=t.notes,
                    created_at_utc=t.recorded_at,
                )
            )

        # 5. RentalAuditLog
        rental_codes = {i: c for i, c in self.db.query(RentalRecord.id, RentalRecord.rental_code).all()}
        for rn in self.db.query(RentalAuditLog).all():
            code = rental_codes.get(rn.rental_record_id, f"RNT#{rn.rental_record_id}")
            rows.append(
                RawAuditRow(
                    source_table="rental_audit_logs",
                    entity_type="RENTAL",
                    entity_code=code,
                    entity_id=rn.rental_record_id,
                    action=rn.action,
                    actor_username=rn.actor_username or users.get(rn.actor_user_id),
                    before_value=rn.previous_status,
                    after_value=rn.new_status,
                    reason=rn.reason or rn.change_summary,
                    created_at_utc=rn.created_at,
                )
            )

        # 6. WarehouseLotAuditLog
        lot_codes = {i: c for i, c in self.db.query(WarehouseLot.id, WarehouseLot.lot_code).all()}
        for w in self.db.query(WarehouseLotAuditLog).all():
            code = lot_codes.get(w.warehouse_lot_id, f"LOT#{w.warehouse_lot_id}")
            rows.append(
                RawAuditRow(
                    source_table="warehouse_lot_audits",
                    entity_type="WAREHOUSE_LOT",
                    entity_code=code,
                    entity_id=w.warehouse_lot_id,
                    action=w.action,
                    actor_username=w.actor_username or users.get(w.actor_user_id),
                    before_value=w.previous_status,
                    after_value=w.new_status,
                    reason=w.change_summary,
                    created_at_utc=w.created_at,
                )
            )

        # 7. PaymentTransaction & PaymentDueDateAuditLog
        for p in self.db.query(PaymentTransaction).all():
            ord_code = ord_codes.get(p.service_order_id, f"ORD#{p.service_order_id}")
            rows.append(
                RawAuditRow(
                    source_table="payment_transactions",
                    entity_type="PAYMENT",
                    entity_code=ord_code,
                    entity_id=p.service_order_id,
                    action=f"PAYMENT_{p.transaction_type}_{p.status}",
                    actor_username=p.recorded_by_username or users.get(p.recorded_by_user_id),
                    before_value=p.reversed_transaction_code,
                    after_value=f"{p.transaction_code}:{p.amount_vnd}",
                    reason=p.reversal_reason or p.notes,
                    created_at_utc=p.created_at,
                )
            )
        for pd in self.db.query(PaymentDueDateAuditLog).all():
            ord_code = ord_codes.get(pd.service_order_id, f"ORD#{pd.service_order_id}")
            rows.append(
                RawAuditRow(
                    source_table="payment_due_date_audit_logs",
                    entity_type="PAYMENT",
                    entity_code=ord_code,
                    entity_id=pd.service_order_id,
                    action="DUE_DATE_UPDATED",
                    actor_username=pd.updated_by_username or users.get(pd.updated_by_user_id),
                    before_value=str(pd.previous_due_date) if pd.previous_due_date else None,
                    after_value=str(pd.new_due_date),
                    reason=pd.reason,
                    created_at_utc=pd.created_at,
                )
            )

        # 8. AccountAuditLog
        for a in self.db.query(AccountAuditLog).all():
            target_uname = users.get(a.target_user_id, f"USER#{a.target_user_id}")
            rows.append(
                RawAuditRow(
                    source_table="account_audit_logs",
                    entity_type="ACCOUNT",
                    entity_code=target_uname,
                    entity_id=a.target_user_id,
                    action=a.action,
                    actor_username=users.get(a.actor_user_id),
                    before_value=a.before_value,
                    after_value=a.after_value,
                    reason=a.reason,
                    created_at_utc=a.created_at,
                )
            )

        # 9. CatalogAuditLog
        for c in self.db.query(CatalogAuditLog).all():
            rows.append(
                RawAuditRow(
                    source_table="catalog_audit_logs",
                    entity_type="CATALOG",
                    entity_code=c.target_code,
                    entity_id=None,
                    action=c.action,
                    actor_username=users.get(c.actor_user_id),
                    before_value=c.before_value,
                    after_value=c.after_value,
                    reason=c.reason,
                    created_at_utc=c.created_at,
                )
            )

        # 10. PublicContentAuditLog
        cms_slugs = {i: s for i, s in self.db.query(PublicContent.id, PublicContent.slug).all()}
        for pc in self.db.query(PublicContentAuditLog).all():
            slug = cms_slugs.get(pc.public_content_id, f"CMS#{pc.public_content_id}")
            rows.append(
                RawAuditRow(
                    source_table="public_content_audit_logs",
                    entity_type="CMS",
                    entity_code=slug,
                    entity_id=pc.public_content_id,
                    action=pc.action,
                    actor_username=pc.actor_username or users.get(pc.actor_user_id),
                    before_value=pc.previous_status,
                    after_value=pc.new_status,
                    reason=pc.change_summary,
                    created_at_utc=pc.created_at,
                )
            )

        # 11. ReportExportAuditLog
        for re_log in self.db.query(ReportExportAuditLog).all():
            rows.append(
                RawAuditRow(
                    source_table="report_export_audit_logs",
                    entity_type="REPORT_EXPORT",
                    entity_code=re_log.report_type,
                    entity_id=re_log.id,
                    action=f"EXPORT_{re_log.export_scope}",
                    actor_username=re_log.actor_username or users.get(re_log.actor_user_id),
                    before_value=None,
                    after_value=f"rows={re_log.row_count}",
                    reason=re_log.filter_summary,
                    created_at_utc=re_log.exported_at,
                )
            )

        return rows
