from pydantic import BaseModel


class HealthData(BaseModel):
    service: str
    database: str
