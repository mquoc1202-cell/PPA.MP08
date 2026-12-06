import pytest
from typing import Generator
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

import src.models
from src.core.database import Base, get_db
from src.core.config import settings
from src.core.exceptions import register_exception_handlers
from src.core.logging import setup_logging
from src.core.security import hash_password
from src.models.user import User, UserRole

# Configure logging for tests
setup_logging("DEBUG")

# Create in-memory SQLite engine for fast, isolated tests
SQLALCHEMY_TEST_DATABASE_URL = "sqlite:///:memory:"
test_engine = create_engine(
    SQLALCHEMY_TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    """Create all tables at start and drop at end."""
    Base.metadata.create_all(bind=test_engine)
    yield
    Base.metadata.drop_all(bind=test_engine)

@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Provides a fresh database session per test with rollback on cleanup."""
    connection = test_engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(bind=connection)
    
    yield session
    
    session.close()
    transaction.rollback()
    connection.close()

@pytest.fixture
def test_app(db_session: Session) -> FastAPI:
    """Creates a test FastAPI application with session middleware and test db session override."""
    from src.api.v1.api_router import api_router
    from src.web.public import router as web_public_router
    from src.web.dashboard import router as dashboard_router
    from src.web.admin_trucks import router as admin_trucks_router
    from src.web.admin_drivers import router as admin_drivers_router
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
    try:
        from src.web.auth import router as web_auth_router
    except ImportError:
        web_auth_router = None

    app = FastAPI(title="Freight Test App")
    
    # Session middleware
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.SECRET_KEY,
        session_cookie=settings.SESSION_COOKIE_NAME,
        max_age=settings.SESSION_MAX_AGE,
        same_site="lax",
    )
    register_exception_handlers(app)
    from src.core.security import setup_security_middleware
    setup_security_middleware(app)
    
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    app.include_router(api_router, prefix="/api/v1")
    app.include_router(web_public_router)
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
    if web_auth_router:
        app.include_router(web_auth_router)

    return app

@pytest.fixture
def client(test_app: FastAPI) -> Generator[TestClient, None, None]:
    """TestClient configured with dependency overrides."""
    with TestClient(test_app) as c:
        yield c

@pytest.fixture
def seed_test_users(db_session: Session):
    """Seed test users for unit and integration tests."""
    pwd_hash = hash_password("password123")
    dsp = User(username="dsp_test", password_hash=pwd_hash, full_name="DSP Test", role="DSP", is_active=True)
    sal = User(username="sal_test", password_hash=pwd_hash, full_name="SAL Test", role="SAL", is_active=True)
    mgr = User(username="mgr_test", password_hash=pwd_hash, full_name="MGR Test", role="MGR", is_active=True)
    adm = User(username="adm_test", password_hash=pwd_hash, full_name="ADM Test", role="ADM", is_active=True)
    whs = User(username="whs_test", password_hash=pwd_hash, full_name="WHS Test", role="WHS", is_active=True)
    fin = User(username="fin_test", password_hash=pwd_hash, full_name="FIN Test", role="FIN", is_active=True)
    inactive = User(username="inactive_test", password_hash=pwd_hash, full_name="Inactive Test", role="DSP", is_active=False)
    db_session.add_all([dsp, sal, mgr, adm, whs, fin, inactive])
    db_session.flush()
    return {"dsp": dsp, "sal": sal, "mgr": mgr, "adm": adm, "whs": whs, "fin": fin, "inactive": inactive}


@pytest.fixture
def cancellation_order_factory(db_session: Session, seed_test_users):
    """Shared SAL-09 factory creating pre-execution orders (FREIGHT/RENTAL/WAREHOUSE) with optional ResourceBookings."""
    from datetime import date, datetime, timedelta
    from decimal import Decimal
    from zoneinfo import ZoneInfo

    from src.core.seed import seed_demo_customers, seed_public_contents
    from src.models.booking import BookingStatus, ResourceBooking, ResourceType, ServiceType as BookingServiceType
    from src.models.driver import Driver, DriverStatus
    from src.models.rental_record import RentalStatus
    from src.models.truck import Truck, TruckStatus
    from src.schemas.quote import QuoteLineInput
    from src.services.customer_service import CustomerService
    from src.services.quote_service import QuoteService
    from src.services.sales_intake_service import ServiceRequestIntakeService
    from src.services.service_order_service import ServiceOrderService

    hcm_tz = ZoneInfo("Asia/Ho_Chi_Minh")
    seq = {"n": 0}

    def _create(
        service_type: str = "FREIGHT",
        *,
        with_booking: bool = True,
        collected_amount_vnd: int = 0,
    ):
        seq["n"] += 1
        idx = seq["n"]
        seed_public_contents(db_session)
        seed_demo_customers(db_session)
        cust = CustomerService(db_session).list_customers(status="ACTIVE", search="CUS-DEMO-001")[0][0]
        sal = seed_test_users["sal"]
        future_24 = (datetime.now(hcm_tz) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
        future_72 = (datetime.now(hcm_tz) + timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M")
        future_96 = (datetime.now(hcm_tz) + timedelta(hours=96)).strftime("%Y-%m-%dT%H:%M")

        intake = ServiceRequestIntakeService(db_session)
        payload = {
            "service_type": service_type,
            "customer_name": cust.name,
            "contact_name": "Chị Lan",
            "phone": "0912345678",
            "customer_id": cust.id,
        }
        if service_type == "FREIGHT":
            payload.update(
                {
                    "pickup_location": "Kho Q7",
                    "dropoff_location": "Cảng Cát Lái",
                    "cargo_description": "Thép đóng kiện",
                    "estimated_weight_kg": 2000,
                    "expected_pickup_time": future_24,
                }
            )
        elif service_type == "RENTAL":
            payload.update(
                {
                    "desired_vehicle_type": "Xe 3.5T",
                    "expected_start_time": future_24,
                    "expected_end_time": future_72,
                    "rental_purpose": "Chở hàng nội bộ",
                }
            )
        else:
            payload.update(
                {
                    "cargo_description": "Hàng điện tử",
                    "expected_inbound_time": future_24,
                    "expected_outbound_time": future_96,
                    "lot_lines": [{"item_description": "Thùng", "counting_unit": "CARTON", "quantity": 10}],
                }
            )

        req = intake.create_internal_request(payload, actor_user_id=sal.id, actor_username=sal.username)
        clar = intake.transition_status(
            req.request_code,
            target_status="CLARIFYING",
            reason=None,
            version=req.version,
            actor_user_id=sal.id,
            actor_username=sal.username,
        )
        qsvc = QuoteService(db_session)
        draft = qsvc.create_draft_quote(
            request_code=clar.request_code,
            scope_summary=f"Phạm vi {service_type} #{idx}",
            expected_schedule_summary="03/12/2026",
            valid_until=datetime.now(hcm_tz).date() + timedelta(days=5),
            conditions="Thanh toán đúng hạn",
            internal_notes=None,
            lines=[
                QuoteLineInput(
                    description="Cước gốc",
                    unit="Gói",
                    quantity=Decimal("1"),
                    unit_price_vnd=10_000_000,
                )
            ],
            actor_user_id=sal.id,
            actor_username=sal.username,
        )
        issued = qsvc.issue_quote(
            draft.quote_code,
            version=draft.version,
            actor_user_id=sal.id,
            actor_username=sal.username,
        )
        detail = ServiceOrderService(db_session).confirm_quote_and_create_order(
            issued.quote_code,
            payment_due_date=date.today() + timedelta(days=10),
            quote_version=issued.version,
            feedback_content="Khách đồng ý chốt đơn",
            shipper_name="Kho A",
            shipper_phone="0901112223",
            consignee_name="Kho B",
            consignee_phone="0904445556",
            actor_user_id=sal.id,
            actor_username=sal.username,
            actor_role="SAL",
        )
        from src.models.service_order import ServiceOrder

        order_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == detail.order_code).one()
        if collected_amount_vnd > 0:
            order_row.collected_amount_vnd = collected_amount_vnd
            db_session.flush()

        if with_booking and service_type in ("FREIGHT", "RENTAL"):
            plate = f"51C-900{idx:02d}"
            truck = Truck(
                plate_number=plate,
                normalized_plate=f"51C900{idx:02d}",
                truck_type="Tải thùng 3.5T",
                capacity_kg=3500,
                status=TruckStatus.ACTIVE.value,
            )
            db_session.add(truck)
            db_session.flush()
            start_dt = datetime.now(hcm_tz).replace(tzinfo=None) + timedelta(hours=24)
            end_dt = datetime.now(hcm_tz).replace(tzinfo=None) + timedelta(hours=48)
            if service_type == "FREIGHT" and order_row.trip is not None:
                drv = Driver(
                    driver_code=f"DRV-CXL-{idx:02d}",
                    full_name=f"Tài xế Hủy {idx}",
                    phone_number=f"0988000{idx:03d}",
                    status=DriverStatus.ACTIVE.value,
                )
                db_session.add(drv)
                db_session.flush()
                order_row.trip.status = "ASSIGNED"
                order_row.trip.assigned_truck_id = truck.id
                order_row.trip.assigned_driver_id = drv.id
                order_row.operational_status = "ASSIGNED"
                db_session.add_all(
                    [
                        ResourceBooking(
                            resource_type=ResourceType.TRUCK.value,
                            resource_id=truck.id,
                            reference_code=order_row.trip.reference_code,
                            service_type=BookingServiceType.FREIGHT.value,
                            start_time=start_dt,
                            end_time=end_dt,
                            status=BookingStatus.CONFIRMED.value,
                        ),
                        ResourceBooking(
                            resource_type=ResourceType.DRIVER.value,
                            resource_id=drv.id,
                            reference_code=order_row.trip.reference_code,
                            service_type=BookingServiceType.FREIGHT.value,
                            start_time=start_dt,
                            end_time=end_dt,
                            status=BookingStatus.CONFIRMED.value,
                        ),
                    ]
                )
                db_session.flush()
            elif service_type == "RENTAL" and order_row.rental_record is not None:
                order_row.rental_record.status = RentalStatus.RESERVED.value
                order_row.rental_record.assigned_truck_id = truck.id
                order_row.operational_status = RentalStatus.RESERVED.value
                db_session.add(
                    ResourceBooking(
                        resource_type=ResourceType.TRUCK.value,
                        resource_id=truck.id,
                        reference_code=order_row.rental_record.rental_code,
                        service_type=BookingServiceType.RENTAL.value,
                        start_time=start_dt,
                        end_time=end_dt,
                        status=BookingStatus.CONFIRMED.value,
                    )
                )
                db_session.flush()

        db_session.commit()
        return ServiceOrderService(db_session).get_order_detail(detail.order_code, actor_role="MGR")

    return _create


@pytest.fixture
def rental_reservation_factory(db_session: Session, cancellation_order_factory):
    """
    Shared RNT-01 factory creating pre-reservation RENTAL records (UNASSIGNED, CONFIRMED order)
    plus configurable active/maintenance/inactive trucks and cross-service bookings.
    """
    from src.models.rental_record import RentalRecord
    from src.models.service_order import ServiceOrder
    from src.models.truck import Truck, TruckStatus

    seq = {"n": 0}

    def _create_truck(
        *,
        plate_number: str = None,
        truck_type: str = "Xe tải thùng 3.5T",
        capacity_kg: int = 3500,
        status: str = TruckStatus.ACTIVE.value,
    ) -> Truck:
        seq["n"] += 1
        idx = seq["n"]
        plate = plate_number or f"51D-77{idx:03d}"
        norm = "".join(ch for ch in plate.upper() if ch.isalnum())
        truck = Truck(
            plate_number=plate,
            normalized_plate=norm,
            truck_type=truck_type,
            capacity_kg=capacity_kg,
            status=status,
        )
        db_session.add(truck)
        db_session.commit()
        db_session.refresh(truck)
        return truck

    def _create_rental(*, collected_amount_vnd: int = 0):
        detail = cancellation_order_factory(
            "RENTAL",
            with_booking=False,
            collected_amount_vnd=collected_amount_vnd,
        )
        order_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == detail.order_code).one()
        rental = db_session.query(RentalRecord).filter(RentalRecord.id == order_row.linked_rental_id).one()
        return detail, order_row, rental

    return {"create_rental": _create_rental, "create_truck": _create_truck}


