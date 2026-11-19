from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    version: str
    uptime_s: float


class RootResponse(BaseModel):
    name: str
    version: str
    docs: str
