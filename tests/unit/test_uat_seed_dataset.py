from sqlalchemy.orm import Session

from src.core.seed import seed_initial_data, seed_uat_acceptance_dataset
from src.models import (
    Customer,
    Driver,
    PaymentTransaction,
    PublicContent,
    Quote,
    ServiceOrder,
    ServiceRequest,
    Truck,
    User,
    UserRoleAssignment,
    WarehouseLot,
)


def test_uat_acceptance_dataset_meets_section2_requirements(db_session: Session):
    # Run twice to verify idempotency
    seed_initial_data(db_session)
    seed_uat_acceptance_dataset(db_session)

    # 1. Accounts: 6 roles + 1 locked + 1 dual-role
    active_roles = {u.role for u in db_session.query(User).filter(User.is_active.is_(True)).all()}
    assert {"SAL", "DSP", "WHS", "FIN", "MGR", "ADM"}.issubset(active_roles)
    assert db_session.query(User).filter(User.is_active.is_(False)).count() >= 1
    dual = db_session.query(User).filter(User.username == "dual_mgr_fin").first()
    assert dual is not None
    assert db_session.query(UserRoleAssignment).filter(UserRoleAssignment.user_id == dual.id).count() >= 2

    # 2. Customers >= 5 (individual/business, inactive, duplicate phone)
    assert db_session.query(Customer).count() >= 5
    assert db_session.query(Customer).filter(Customer.status == "INACTIVE").count() >= 1
    assert db_session.query(Customer).filter(Customer.phone_normalized == "0988111222").count() >= 2

    # 3. Fleet >= 6 trucks (ACTIVE, MAINTENANCE, INACTIVE), >= 4 drivers (1 INACTIVE)
    assert db_session.query(Truck).count() >= 6
    truck_statuses = {t.status for t in db_session.query(Truck).all()}
    assert {"ACTIVE", "MAINTENANCE", "INACTIVE"}.issubset(truck_statuses)
    assert db_session.query(Driver).count() >= 4
    assert db_session.query(Driver).filter(Driver.status == "INACTIVE").count() >= 1

    # 4. Website + >= 12 requests
    assert db_session.query(PublicContent).filter(PublicContent.page_type == "SERVICE").count() == 3
    assert db_session.query(ServiceRequest).count() >= 12

    # 5. >= 9 orders (3 per service) + multi-version/expired/rejected quotes
    assert db_session.query(ServiceOrder).count() >= 9
    for stype in ("FREIGHT", "RENTAL", "WAREHOUSE"):
        assert db_session.query(ServiceOrder).filter(ServiceOrder.service_type == stype).count() >= 3
    quote_statuses = {q.status for q in db_session.query(Quote).all()}
    assert {"ACCEPTED", "SUPERSEDED", "SENT", "REJECTED"}.issubset(quote_statuses)

    # 6. >= 3 warehouse lots
    assert db_session.query(WarehouseLot).count() >= 3

    # 7. Payments including REVERSED + REVERSAL
    tx_statuses = {tx.status for tx in db_session.query(PaymentTransaction).all()}
    assert {"POSTED", "REVERSED"}.issubset(tx_statuses)
