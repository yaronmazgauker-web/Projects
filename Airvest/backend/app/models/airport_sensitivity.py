from sqlalchemy import ForeignKey, String, Integer, Float
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
from app.models.analysis_run import JSON_TYPE

class AirportSensitivity(Base):
    __tablename__ = 'airport_sensitivity'
    analysis_run_id: Mapped[int] = mapped_column(ForeignKey('analysis_runs.id', ondelete='CASCADE'), primary_key=True)
    airport_code: Mapped[str] = mapped_column(String(3), ForeignKey('airports.airport_code'), primary_key=True)
    category: Mapped[str] = mapped_column(String(30), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON_TYPE)
