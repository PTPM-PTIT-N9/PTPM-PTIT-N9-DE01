from fastapi import FastAPI

from app import models as _models  # noqa: F401 - register model metadata
from app.routers.health import router as health_router
from app.routers.payments import router as payments_router

app = FastAPI(title="Payment Service", version="0.1.0")
app.include_router(health_router)
app.include_router(payments_router)
