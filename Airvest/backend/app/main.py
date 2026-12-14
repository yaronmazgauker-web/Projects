
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends
from app.security import analyst, login, secret
import os
from sqlalchemy import text

from app.database import Base, engine, SessionLocal
from app.models.airport import Airport
from app.api.airports import router as airports_router
from app.api.chat import router as chat_router
from app.models.airport_route_monthly import AirportRouteMonthly
from app.models.airport_monthly_performance import (
    AirportMonthlyPerformance,
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    secret()
    if len(os.getenv("AIRVEST_PASSWORD", "")) < 12: raise RuntimeError("Configure AIRVEST_PASSWORD (12+ characters)")
    with engine.connect() as conn: conn.execute(text("SELECT 1 FROM analysis_runs LIMIT 1"))
    yield


app = FastAPI(
    title="Airvest",
    description="Airvest API",
    version="0.1.0",
    lifespan=lifespan
)

app.include_router(airports_router, dependencies=[Depends(analyst)])
app.post("/api/auth/login")(login)
app.include_router(chat_router)


@app.get("/health")
def health_check():
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))

    return {"status": "healthy", "database": "connected"}
