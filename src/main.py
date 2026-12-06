from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from src.core.config import settings
from src.core.logging import setup_logging, get_logger
import src.models
from src.core.database import Base, engine, SessionLocal
from src.core.seed import seed_initial_data
from src.core.exceptions import register_exception_handlers
from src.api.v1.api_router import api_router
from src.web.public import router as web_public_router
from src.web.dashboard import router as dashboard_router
from src.web.admin_trucks import router as admin_trucks_router
from src.web.admin_drivers import router as admin_drivers_router
from src.web.auth import router as web_auth_router
from src.web.trips import router as web_trips_router
from src.web.schedule import router as web_schedule_router
from src.web.sales_tokens import router as web_sales_tokens_router
from src.web.sales_requests_intake import router as web_sales_intake_router
from src.web.sales_quotes import router as web_sales_quotes_router
from src.web.sales_orders import router as web_sales_orders_router
from src.web.sales_surcharges import router as web_sales_surcharges_router
from src.web.sales_cancellations import router as web_sales_cancellations_router
from src.web.rentals import router as web_rentals_router
from src.web.sales_customers import router as web_sales_customers_router
from src.web.admin_public_contents import router as web_admin_cms_router
from src.web.admin_users import router as web_admin_users_router
from src.web.admin_catalogs import router as web_admin_catalogs_router
from src.web.audit_logs import router as web_audit_logs_router
from src.web.reports import router as web_reports_router
from src.web.warehouse import router as web_warehouse_router
from src.web.warehouse_inbound import router as web_warehouse_inbound_router
from src.web.warehouse_outbound import router as web_warehouse_outbound_router
from src.web.warehouse_inventory import router as web_warehouse_inventory_router
from src.web.warehouse_adjustments import router as web_warehouse_adjustments_router
from src.web.finance_receivables import router as web_finance_receivables_router
from src.web.finance_payments import router as web_finance_payments_router
from src.web.knowledge import router as web_knowledge_router
from src.web.idp import router as web_idp_router

# Setup centralized logging
setup_logging(settings.LOG_LEVEL)
logger = get_logger("main")

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing database schema...")
    Base.metadata.create_all(bind=engine)
    
    # Auto-migrate SQLite schema if columns were added to models
    with engine.connect() as conn:
        try:
            cursor = conn.exec_driver_sql("PRAGMA table_info(resource_bookings)")
            columns = [row[1] for row in cursor.fetchall()]
            if columns and "service_type" not in columns:
                logger.info("Migrating resource_bookings: adding service_type column...")
                conn.exec_driver_sql("ALTER TABLE resource_bookings ADD COLUMN service_type VARCHAR(20) NOT NULL DEFAULT 'FREIGHT'")
                conn.commit()

            # Auto-migrate trips table with TRN-03 tracking columns
            cursor = conn.exec_driver_sql("PRAGMA table_info(trips)")
            trip_cols = [row[1] for row in cursor.fetchall()]
            new_trip_cols = [
                ("actual_cargo_weight_kg", "INTEGER"),
                ("handover_person", "VARCHAR(100)"),
                ("cargo_condition", "VARCHAR(255)"),
                ("discrepancy_notes", "VARCHAR(500)"),
                ("actual_pickup_time", "DATETIME"),
                ("actual_depart_time", "DATETIME"),
                ("pickup_recorded_at", "DATETIME"),
                ("depart_recorded_at", "DATETIME"),
                ("actual_delivery_time", "DATETIME"),
                ("actual_completed_time", "DATETIME"),
                ("recipient_name", "VARCHAR(100)"),
                ("delivery_notes", "VARCHAR(500)"),
                ("delivery_recorded_at", "DATETIME"),
                ("completed_recorded_at", "DATETIME"),
            ]
            for col_name, col_type in new_trip_cols:
                if trip_cols and col_name not in trip_cols:
                    logger.info("Migrating trips: adding %s column...", col_name)
                    conn.exec_driver_sql(f"ALTER TABLE trips ADD COLUMN {col_name} {col_type}")
                    conn.commit()
            # Auto-migrate trip_issues table with TRN-05 columns
            cursor = conn.exec_driver_sql("PRAGMA table_info(trip_issues)")
            issue_cols = [row[1] for row in cursor.fetchall()]
            new_issue_cols = [
                ("occurred_at", "DATETIME"),
                ("handled_by", "VARCHAR(150)"),
                ("estimated_resolution_time", "DATETIME"),
                ("resolution_notes", "VARCHAR(1000)"),
                ("resolved_at", "DATETIME"),
            ]
            for col_name, col_type in new_issue_cols:
                if issue_cols and col_name not in issue_cols:
                    logger.info("Migrating trip_issues: adding %s column...", col_name)
                    conn.exec_driver_sql(f"ALTER TABLE trip_issues ADD COLUMN {col_name} {col_type}")
                    conn.commit()

            # Auto-migrate service_requests with PUB-04 linking columns (BR-05)
            cursor = conn.exec_driver_sql("PRAGMA table_info(service_requests)")
            sr_cols = [row[1] for row in cursor.fetchall()]
            if sr_cols and "order_code" not in sr_cols:
                logger.info("Migrating service_requests: adding order_code column...")
                conn.exec_driver_sql("ALTER TABLE service_requests ADD COLUMN order_code VARCHAR(30)")
                conn.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS ix_service_requests_order_code ON service_requests(order_code)")
                conn.commit()
            if sr_cols and "linked_trip_id" not in sr_cols:
                logger.info("Migrating service_requests: adding linked_trip_id column...")
                conn.exec_driver_sql("ALTER TABLE service_requests ADD COLUMN linked_trip_id INTEGER")
                conn.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS ix_service_requests_linked_trip_id ON service_requests(linked_trip_id)")
                conn.commit()
            if sr_cols and "customer_id" not in sr_cols:
                logger.info("Migrating service_requests: adding customer_id column...")
                conn.exec_driver_sql("ALTER TABLE service_requests ADD COLUMN customer_id INTEGER")
                conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_service_requests_customer_id ON service_requests(customer_id)")
                conn.commit()
            for col_name, col_type in [
                ("assigned_user_id", "INTEGER"),
                ("linked_from_request_id", "INTEGER"),
                ("closed_reason", "VARCHAR(500)"),
                ("version", "INTEGER NOT NULL DEFAULT 1"),
            ]:
                if sr_cols and col_name not in sr_cols:
                    logger.info("Migrating service_requests: adding %s column...", col_name)
                    conn.exec_driver_sql(f"ALTER TABLE service_requests ADD COLUMN {col_name} {col_type}")
                    conn.commit()

            # Auto-migrate request_lookup_tokens / audit logs
            cursor = conn.exec_driver_sql("PRAGMA table_info(lookup_token_audit_logs)")
            tlog_cols = [row[1] for row in cursor.fetchall()]
            if tlog_cols and "verification_method" not in tlog_cols:
                logger.info("Migrating lookup_token_audit_logs: adding verification_method column...")
                conn.exec_driver_sql("ALTER TABLE lookup_token_audit_logs ADD COLUMN verification_method VARCHAR(200)")
                conn.commit()

            # Auto-migrate request_lookup_tokens with PUB-04 expires_at column (NFR-03)
            cursor = conn.exec_driver_sql("PRAGMA table_info(request_lookup_tokens)")
            tok_cols = [row[1] for row in cursor.fetchall()]
            if tok_cols and "expires_at" not in tok_cols:
                logger.info("Migrating request_lookup_tokens: adding expires_at column...")
                conn.exec_driver_sql("ALTER TABLE request_lookup_tokens ADD COLUMN expires_at DATETIME")
                conn.commit()

            # Auto-migrate service_orders with SAL-07 contact tracking and SAL-09 cancellation columns
            cursor = conn.exec_driver_sql("PRAGMA table_info(service_orders)")
            so_cols = [row[1] for row in cursor.fetchall()]
            for col_name, col_type in [
                ("contact_notes", "VARCHAR(2000)"),
                ("contact_updated_by_username", "VARCHAR(50)"),
                ("contact_updated_at", "DATETIME"),
                ("collected_amount_vnd", "INTEGER NOT NULL DEFAULT 0"),
                ("cancelled_by_user_id", "INTEGER"),
                ("cancelled_by_username", "VARCHAR(50)"),
                ("cancelled_at", "DATETIME"),
                ("cancellation_reason", "VARCHAR(500)"),
            ]:
                if so_cols and col_name not in so_cols:
                    logger.info("Migrating service_orders: adding %s column...", col_name)
                    conn.exec_driver_sql(f"ALTER TABLE service_orders ADD COLUMN {col_name} {col_type}")
                    conn.commit()

            # Auto-migrate rental_records with RNT-01 reservation, optimistic lock & RNT-03 handover columns
            cursor = conn.exec_driver_sql("PRAGMA table_info(rental_records)")
            rnt_cols = [row[1] for row in cursor.fetchall()]
            for col_name, col_type in [
                ("reserved_start_time", "DATETIME"),
                ("reserved_end_time", "DATETIME"),
                ("reserved_by_user_id", "INTEGER"),
                ("reserved_by_username", "VARCHAR(50)"),
                ("reserved_at", "DATETIME"),
                ("version", "INTEGER NOT NULL DEFAULT 1"),
                ("actual_handover_at", "DATETIME"),
                ("handover_recorded_at", "DATETIME"),
                ("handover_by_user_id", "INTEGER"),
                ("handover_by_username", "VARCHAR(50)"),
                ("handover_receiver_name", "VARCHAR(200)"),
                ("handover_receiver_phone", "VARCHAR(30)"),
                ("handover_odometer_km", "INTEGER"),
                ("handover_body_condition", "VARCHAR(2000)"),
                ("handover_fuel_level", "VARCHAR(500)"),
                ("handover_accessories", "VARCHAR(2000)"),
                ("handover_idempotency_key", "VARCHAR(80)"),
                ("identity_verification_required", "BOOLEAN NOT NULL DEFAULT 0"),
                ("identity_verification_note", "VARCHAR(500)"),
                ("identity_doc_retention_until", "DATETIME"),
                ("actual_return_at", "DATETIME"),
                ("return_recorded_at", "DATETIME"),
                ("return_by_user_id", "INTEGER"),
                ("return_by_username", "VARCHAR(50)"),
                ("return_person_name", "VARCHAR(200)"),
                ("return_person_phone", "VARCHAR(30)"),
                ("return_odometer_km", "INTEGER"),
                ("return_body_condition", "VARCHAR(2000)"),
                ("return_fuel_level", "VARCHAR(500)"),
                ("return_accessories", "VARCHAR(2000)"),
                ("return_needs_maintenance", "BOOLEAN NOT NULL DEFAULT 0"),
                ("return_maintenance_note", "VARCHAR(500)"),
                ("late_minutes", "INTEGER NOT NULL DEFAULT 0"),
                ("return_idempotency_key", "VARCHAR(80)"),
                ("completed_at", "DATETIME"),
                ("completed_by_user_id", "INTEGER"),
                ("completed_by_username", "VARCHAR(50)"),
                ("completion_note", "VARCHAR(1000)"),
                ("completion_idempotency_key", "VARCHAR(80)"),
            ]:
                if rnt_cols and col_name not in rnt_cols:
                    logger.info("Migrating rental_records: adding %s column...", col_name)
                    conn.exec_driver_sql(f"ALTER TABLE rental_records ADD COLUMN {col_name} {col_type}")
                    conn.commit()

            # Auto-migrate rental_audit_logs with RNT-02 customer_communication_note column
            cursor = conn.exec_driver_sql("PRAGMA table_info(rental_audit_logs)")
            ral_cols = [row[1] for row in cursor.fetchall()]
            if ral_cols and "customer_communication_note" not in ral_cols:
                logger.info("Migrating rental_audit_logs: adding customer_communication_note column...")
                conn.exec_driver_sql(
                    "ALTER TABLE rental_audit_logs ADD COLUMN customer_communication_note VARCHAR(1000)"
                )
                conn.commit()

            # Auto-migrate warehouse_lots & warehouse_lot_lines with WHS-01 preparation & line lock columns
            cursor = conn.exec_driver_sql("PRAGMA table_info(warehouse_lots)")
            whs_cols = [row[1] for row in cursor.fetchall()]
            for col_name, col_type in [
                ("storage_requirements", "VARCHAR(2000)"),
                ("handling_notes", "VARCHAR(2000)"),
                ("prepared_by_user_id", "INTEGER"),
                ("prepared_by_username", "VARCHAR(50)"),
                ("prepared_at", "DATETIME"),
                ("preparation_idempotency_key", "VARCHAR(80)"),
                ("first_inbound_at", "DATETIME"),
                ("completed_at", "DATETIME"),
                ("completed_by_user_id", "INTEGER"),
                ("completed_by_username", "VARCHAR(50)"),
                ("completion_note", "VARCHAR(1000)"),
                ("completion_idempotency_key", "VARCHAR(80)"),
                ("version", "INTEGER NOT NULL DEFAULT 1"),
            ]:
                if whs_cols and col_name not in whs_cols:
                    logger.info("Migrating warehouse_lots: adding %s column...", col_name)
                    conn.exec_driver_sql(f"ALTER TABLE warehouse_lots ADD COLUMN {col_name} {col_type}")
                    conn.commit()

            cursor = conn.exec_driver_sql("PRAGMA table_info(warehouse_lot_lines)")
            whl_cols = [row[1] for row in cursor.fetchall()]
            for col_name, col_type in [
                ("item_code", "VARCHAR(60)"),
                ("has_transactions", "BOOLEAN NOT NULL DEFAULT 0"),
                ("total_received_quantity", "INTEGER NOT NULL DEFAULT 0"),
                ("total_issued_quantity", "INTEGER NOT NULL DEFAULT 0"),
            ]:
                if whl_cols and col_name not in whl_cols:
                    logger.info("Migrating warehouse_lot_lines: adding %s column...", col_name)
                    conn.exec_driver_sql(f"ALTER TABLE warehouse_lot_lines ADD COLUMN {col_name} {col_type}")
                    conn.commit()

            cursor = conn.exec_driver_sql(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='warehouse_lot_audits'"
            )
            audit_ddl_row = cursor.fetchone()
            if audit_ddl_row and audit_ddl_row[0] and "RELEASE_POSTED" not in audit_ddl_row[0]:
                logger.info("Migrating warehouse_lot_audits: expanding action CHECK constraint for WHS-02/WHS-03...")
                conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
                conn.exec_driver_sql(
                    "ALTER TABLE warehouse_lot_audits RENAME TO _warehouse_lot_audits_old"
                )
                conn.exec_driver_sql(
                    """
                    CREATE TABLE warehouse_lot_audits (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        warehouse_lot_id INTEGER NOT NULL REFERENCES warehouse_lots(id) ON DELETE CASCADE,
                        action VARCHAR(40) NOT NULL,
                        previous_status VARCHAR(20),
                        new_status VARCHAR(20) NOT NULL,
                        actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                        actor_username VARCHAR(50) NOT NULL,
                        actor_role VARCHAR(20) NOT NULL,
                        change_summary VARCHAR(1500) NOT NULL,
                        created_at DATETIME NOT NULL,
                        CONSTRAINT ck_warehouse_lot_audit_action_valid CHECK (
                            action IN (
                                'LOT_CREATED', 'LOT_PREPARED', 'LOT_UPDATED',
                                'LINE_ADDED', 'LINE_UPDATED', 'LOT_IN_STORAGE',
                                'LOT_COMPLETED', 'LOT_CANCELLED',
                                'RECEIPT_DRAFT_CREATED', 'RECEIPT_DRAFT_UPDATED',
                                'RECEIPT_CANCELLED', 'RECEIPT_POSTED',
                                'RELEASE_DRAFT_CREATED', 'RELEASE_DRAFT_UPDATED',
                                'RELEASE_CANCELLED', 'RELEASE_POSTED'
                            )
                        )
                    )
                    """
                )
                conn.exec_driver_sql(
                    "INSERT INTO warehouse_lot_audits (id, warehouse_lot_id, action, previous_status, new_status, actor_user_id, actor_username, actor_role, change_summary, created_at) "
                    "SELECT id, warehouse_lot_id, action, previous_status, new_status, actor_user_id, actor_username, actor_role, change_summary, created_at FROM _warehouse_lot_audits_old"
                )
                conn.exec_driver_sql(
                    "CREATE INDEX IF NOT EXISTS ix_warehouse_lot_audits_warehouse_lot_id ON warehouse_lot_audits(warehouse_lot_id)"
                )
                conn.exec_driver_sql(
                    "CREATE INDEX IF NOT EXISTS ix_warehouse_lot_audits_created_at ON warehouse_lot_audits(created_at)"
                )
                conn.exec_driver_sql("PRAGMA foreign_keys=ON")
                conn.commit()

            cursor = conn.exec_driver_sql(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='service_order_audit_logs'"
            )
            so_audit_ddl_row = cursor.fetchone()
            if so_audit_ddl_row and so_audit_ddl_row[0] and (
                "FINANCE_EXCEPTION_APPROVED" not in so_audit_ddl_row[0]
                or "PAYMENT_RECORDED" not in so_audit_ddl_row[0]
                or "PAYMENT_REVERSED" not in so_audit_ddl_row[0]
                or "PAYMENT_DUE_DATE_UPDATED" not in so_audit_ddl_row[0]
            ):
                logger.info("Migrating service_order_audit_logs: expanding action CHECK constraint for WHS-06 / PAY-01..04...")
                conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
                conn.exec_driver_sql(
                    "ALTER TABLE service_order_audit_logs RENAME TO _service_order_audit_logs_old"
                )
                conn.exec_driver_sql(
                    """
                    CREATE TABLE service_order_audit_logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        service_order_id INTEGER NOT NULL REFERENCES service_orders(id) ON DELETE CASCADE,
                        action VARCHAR(30) NOT NULL,
                        previous_status VARCHAR(20),
                        new_status VARCHAR(20) NOT NULL,
                        actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                        actor_username VARCHAR(50) NOT NULL,
                        reason VARCHAR(500),
                        change_summary VARCHAR(1000),
                        created_at DATETIME NOT NULL,
                        CONSTRAINT ck_service_order_audit_action_valid CHECK (
                            action IN (
                                'CREATED_CONFIRMED', 'NOTE_UPDATED', 'CONTACT_NOTE_UPDATED',
                                'SURCHARGE_REQUESTED', 'SURCHARGE_APPROVED', 'SURCHARGE_REJECTED',
                                'CANCELLATION_REQUESTED', 'CANCELLATION_REQUEST_REJECTED',
                                'CANCELLED', 'WAREHOUSE_LOT_COMPLETED', 'FINANCE_EXCEPTION_APPROVED',
                                'PAYMENT_RECORDED', 'PAYMENT_REVERSED', 'PAYMENT_DUE_DATE_UPDATED'
                            )
                        )
                    )
                    """
                )
                conn.exec_driver_sql(
                    "INSERT INTO service_order_audit_logs (id, service_order_id, action, previous_status, new_status, actor_user_id, actor_username, reason, change_summary, created_at) "
                    "SELECT id, service_order_id, action, previous_status, new_status, actor_user_id, actor_username, reason, change_summary, created_at FROM _service_order_audit_logs_old"
                )
                conn.exec_driver_sql("DROP TABLE _service_order_audit_logs_old")
                conn.exec_driver_sql(
                    "CREATE INDEX IF NOT EXISTS ix_service_order_audit_logs_service_order_id ON service_order_audit_logs(service_order_id)"
                )
                conn.exec_driver_sql(
                    "CREATE INDEX IF NOT EXISTS ix_service_order_audit_logs_created_at ON service_order_audit_logs(created_at)"
                )
                conn.exec_driver_sql("PRAGMA foreign_keys=ON")
                conn.commit()

            cursor = conn.exec_driver_sql("PRAGMA table_info(payment_transactions)")
            ptx_cols = [row[1] for row in cursor.fetchall()]
            for col_name, col_type in [
                ("reversed_transaction_id", "INTEGER"),
                ("reversed_transaction_code", "VARCHAR(30)"),
                ("reversed_by_transaction_code", "VARCHAR(30)"),
                ("reversal_reason", "VARCHAR(500)"),
            ]:
                if ptx_cols and col_name not in ptx_cols:
                    logger.info("Migrating payment_transactions: adding %s column...", col_name)
                    conn.exec_driver_sql(f"ALTER TABLE payment_transactions ADD COLUMN {col_name} {col_type}")
                    conn.commit()
            if ptx_cols:
                conn.exec_driver_sql(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_pay_tx_reversed_tx_id ON payment_transactions(reversed_transaction_id)"
                )
                conn.exec_driver_sql(
                    "CREATE INDEX IF NOT EXISTS ix_pay_tx_rev_idem ON payment_transactions(reversed_transaction_id, idempotency_key)"
                )
                conn.commit()

            # Auto-migrate users table with ADM-01 session_version & lockout columns
            cursor = conn.exec_driver_sql("PRAGMA table_info(users)")
            user_cols = [row[1] for row in cursor.fetchall()]
            for col_name, col_type in [
                ("must_change_password", "BOOLEAN NOT NULL DEFAULT 0"),
                ("session_version", "INTEGER NOT NULL DEFAULT 1"),
                ("failed_login_count", "INTEGER NOT NULL DEFAULT 0"),
                ("failed_window_started_at", "DATETIME"),
                ("locked_until", "DATETIME"),
            ]:
                if user_cols and col_name not in user_cols:
                    logger.info("Migrating users: adding %s column...", col_name)
                    conn.exec_driver_sql(f"ALTER TABLE users ADD COLUMN {col_name} {col_type}")
                    conn.commit()

            # Auto-migrate legacy users.ck_user_role_valid to allow all 6 internal roles
            users_ddl_row = conn.exec_driver_sql(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='users'"
            ).fetchone()
            users_ddl = users_ddl_row[0] if users_ddl_row else ""
            if users_ddl and any(role_tok not in users_ddl for role_tok in ("'ADM'", "'WHS'", "'FIN'")):
                logger.info("Migrating users table: updating ck_user_role_valid to 6 internal roles...")
                conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
                conn.exec_driver_sql("ALTER TABLE users RENAME TO _users_old")
                conn.exec_driver_sql(
                    """
                    CREATE TABLE users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        username VARCHAR(50) NOT NULL,
                        password_hash VARCHAR(255) NOT NULL,
                        full_name VARCHAR(100) NOT NULL,
                        role VARCHAR(20) NOT NULL DEFAULT 'DSP',
                        is_active BOOLEAN NOT NULL DEFAULT 1,
                        session_version INTEGER NOT NULL DEFAULT 1,
                        failed_login_count INTEGER NOT NULL DEFAULT 0,
                        failed_window_started_at DATETIME,
                        locked_until DATETIME,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        CONSTRAINT ck_user_role_valid CHECK (role IN ('DSP', 'SAL', 'MGR', 'ADM', 'WHS', 'FIN')),
                        CONSTRAINT ck_username_length CHECK (length(username) >= 3)
                    )
                    """
                )
                conn.exec_driver_sql(
                    "INSERT INTO users (id, username, password_hash, full_name, role, is_active, session_version, failed_login_count, failed_window_started_at, locked_until, created_at, updated_at) "
                    "SELECT id, username, password_hash, full_name, role, is_active, COALESCE(session_version, 1), COALESCE(failed_login_count, 0), failed_window_started_at, locked_until, created_at, updated_at FROM _users_old"
                )
                conn.exec_driver_sql("DROP TABLE _users_old")
                conn.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username ON users (username)")
                conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_users_id ON users (id)")
                conn.exec_driver_sql("PRAGMA foreign_keys=ON")
                conn.commit()
        except Exception as e:
            logger.warning("Auto-migration check skipped: %s", e)
            
    logger.info("Database initialized successfully.")
    
    # Auto-seed initial demo data if database is empty
    with SessionLocal() as db:
        seed_initial_data(db)
        
    yield
    logger.info("Application shutting down...")

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Hệ thống Quản lý Vận tải Hàng hóa - Module TRN-01 Quản lý xe và tài xế",
    version="1.0.0",
    lifespan=lifespan
)

# Register central error masking & exception handling
register_exception_handlers(app)

# Session Middleware with secure signed cookies
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.SECRET_KEY,
    session_cookie=settings.SESSION_COOKIE_NAME,
    max_age=settings.SESSION_MAX_AGE,
    same_site="lax",
    https_only=settings.SESSION_COOKIE_SECURE,
)

# Cache-Control & Security Headers Middleware (FR-006)
from src.core.security import setup_security_middleware
setup_security_middleware(app)

# Mount Static assets (CSS, JS, images, design tokens)
app.mount("/static", StaticFiles(directory="src/static"), name="static")

# Include REST API Routers (/api/v1/trucks, /api/v1/drivers)
app.include_router(api_router, prefix=settings.API_V1_PREFIX)

# Include Public Website Router (PUB-01) and SSR Admin Web Routers
app.include_router(web_public_router)
app.include_router(web_auth_router)
app.include_router(dashboard_router)
app.include_router(admin_trucks_router)
app.include_router(admin_drivers_router)
app.include_router(web_trips_router)
app.include_router(web_schedule_router)
app.include_router(web_sales_tokens_router)
app.include_router(web_sales_intake_router)
app.include_router(web_sales_quotes_router)
app.include_router(web_sales_orders_router)
app.include_router(web_sales_surcharges_router)
app.include_router(web_sales_cancellations_router)
app.include_router(web_rentals_router)
app.include_router(web_sales_customers_router)
app.include_router(web_admin_cms_router)
app.include_router(web_admin_users_router)
app.include_router(web_admin_catalogs_router)
app.include_router(web_audit_logs_router)
app.include_router(web_reports_router)
app.include_router(web_warehouse_router)
app.include_router(web_warehouse_inbound_router)
app.include_router(web_warehouse_outbound_router)
app.include_router(web_warehouse_inventory_router)
app.include_router(web_warehouse_adjustments_router)
app.include_router(web_finance_receivables_router)
app.include_router(web_finance_payments_router)
app.include_router(web_knowledge_router)
app.include_router(web_idp_router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("src.main:app", host="127.0.0.1", port=8000, reload=True)
