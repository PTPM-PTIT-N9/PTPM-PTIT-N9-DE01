from fastapi import FastAPI

from app import models as _models  # noqa: F401 - register model metadata
from app.routers.health import router as health_router

app = FastAPI(title="Identity & Auth Service", version="0.1.0")
app.include_router(health_router)
