from fastapi import FastAPI

from app import models as _models  # noqa: F401 - register model metadata
from app.routers.carts import router as carts_router
from app.routers.health import router as health_router
from app.routers.analytics import router as analytics_router
from app.routers.order_lifecycle import router as order_lifecycle_router
from app.routers.payment_webhooks import router as payment_webhooks_router
from app.routers.orders import router as orders_router
from app.routers.vouchers import router as vouchers_router

app = FastAPI(title="Order Service", version="0.1.0")
app.include_router(health_router)
app.include_router(carts_router)
app.include_router(orders_router)
app.include_router(order_lifecycle_router)
app.include_router(payment_webhooks_router)
app.include_router(analytics_router)
app.include_router(vouchers_router)
