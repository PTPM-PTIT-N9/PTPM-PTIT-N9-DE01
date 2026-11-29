from fastapi import FastAPI

from app import models as _models  # noqa: F401 - register model metadata
from app.routers.categories import router as categories_router
from app.routers.health import router as health_router
from app.routers.products import router as products_router

app = FastAPI(title="Product Service", version="0.1.0")
app.include_router(health_router)
app.include_router(categories_router)
app.include_router(products_router)
