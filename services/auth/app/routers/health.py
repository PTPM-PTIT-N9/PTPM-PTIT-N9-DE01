from fastapi import APIRouter, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database import engine
from app.schemas.health import HealthData
from app.schemas.response import ApiResponse

router = APIRouter(tags=["health"])
SERVICE = "auth"
DATABASE = "auth_db"


@router.get("/health", response_model=ApiResponse[HealthData])
def health():
    return ApiResponse(
        success=True,
        code="OK",
        message="service is healthy",
        data=HealthData(service=SERVICE, database=DATABASE),
    )


@router.get("/health/ready", response_model=ApiResponse[HealthData])
def readiness():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="MySQL connection is unavailable") from exc
    return ApiResponse(
        success=True,
        code="READY",
        message="service and database are ready",
        data=HealthData(service=SERVICE, database=DATABASE),
    )
