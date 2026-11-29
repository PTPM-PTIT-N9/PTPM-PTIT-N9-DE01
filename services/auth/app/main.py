from fastapi import FastAPI

from app import models as _models  # noqa: F401 - register model metadata
from app.routers.auth import router as auth_router
from app.routers.health import router as health_router
from app.routers.users import router as users_router

app = FastAPI(title="Identity & Auth Service", version="0.1.0")
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(users_router)
