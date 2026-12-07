from fastapi import APIRouter
from src.api.v1.trucks import router as trucks_router
from src.api.v1.drivers import router as drivers_router
from src.api.v1.auth import router as auth_router
from src.api.v1.trips import router as trips_router
from src.api.v1.schedule import router as schedule_router
from src.api.v1.public_requests import router as public_requests_router
from src.api.v1.public_lookup import router as public_lookup_router
from src.api.v1.sales_requests import router as sales_requests_router
from src.api.v1.sales_intake import router as sales_intake_router
from src.api.v1.sales_quotes import router as sales_quotes_router
from src.api.v1.sales_orders import router as sales_orders_router
from src.api.v1.sales_surcharges import router as sales_surcharges_router
from src.api.v1.sales_cancellations import router as sales_cancellations_router
from src.api.v1.rentals import router as rentals_router
from src.api.v1.sales_customers import router as sales_customers_router
from src.api.v1.admin_public_contents import router as admin_public_contents_router
from src.api.v1.warehouse import router as warehouse_router
from src.api.v1.warehouse_inbound import router as warehouse_inbound_router
from src.api.v1.warehouse_outbound import router as warehouse_outbound_router
from src.api.v1.warehouse_inventory import router as warehouse_inventory_router
from src.api.v1.warehouse_adjustments import router as warehouse_adjustments_router
from src.api.v1.finance_receivables import router as finance_receivables_router
from src.api.v1.finance_payments import router as finance_payments_router
from src.api.v1.admin_users import router as admin_users_router
from src.api.v1.admin_catalogs import router as admin_catalogs_router
from src.api.v1.audit_logs import router as audit_logs_router
from src.api.v1.dashboard import router as dashboard_api_router
from src.api.v1.reports import router as reports_api_router
from src.api.v1.ai_sri01 import router as ai_sri01_router
from src.api.v1.ai_sri02 import router as ai_sri02_router
from src.api.v1.ai_sri03 import router as ai_sri03_router
from src.api.v1.ai_sri04 import router as ai_sri04_router
from src.api.v1.ai_sri05 import router as ai_sri05_router
from src.api.v1.ai_oka01 import router as ai_oka01_router
from src.api.v1.ai_oka02 import router as ai_oka02_router
from src.api.v1.ai_oka04 import router as ai_oka04_router
from src.api.v1.ai_idp01 import router as ai_idp01_router
from src.api.v1.ai_idp02 import router as ai_idp02_router
from src.api.v1.ai_idp04 import router as ai_idp04_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(trips_router)
api_router.include_router(schedule_router)
api_router.include_router(trucks_router)
api_router.include_router(drivers_router)
api_router.include_router(public_requests_router)
api_router.include_router(public_lookup_router)
api_router.include_router(sales_requests_router)
api_router.include_router(sales_intake_router)
api_router.include_router(sales_quotes_router)
api_router.include_router(sales_orders_router)
api_router.include_router(sales_surcharges_router)
api_router.include_router(sales_cancellations_router)
api_router.include_router(rentals_router)
api_router.include_router(sales_customers_router)
api_router.include_router(admin_public_contents_router)
api_router.include_router(warehouse_router)
api_router.include_router(warehouse_inbound_router)
api_router.include_router(warehouse_outbound_router)
api_router.include_router(warehouse_inventory_router)
api_router.include_router(warehouse_adjustments_router)
api_router.include_router(finance_receivables_router)
api_router.include_router(finance_payments_router)
api_router.include_router(admin_users_router)
api_router.include_router(admin_catalogs_router)
api_router.include_router(audit_logs_router)
api_router.include_router(dashboard_api_router)
api_router.include_router(reports_api_router)
api_router.include_router(ai_sri01_router)
api_router.include_router(ai_sri02_router)
api_router.include_router(ai_sri03_router)
api_router.include_router(ai_sri04_router)
api_router.include_router(ai_sri05_router)
api_router.include_router(ai_oka01_router)
api_router.include_router(ai_oka02_router)
api_router.include_router(ai_oka04_router)
api_router.include_router(ai_idp01_router)
api_router.include_router(ai_idp02_router)
api_router.include_router(ai_idp04_router)
