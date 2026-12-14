from sqlalchemy import ForeignKey, String, Integer, Float
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
from app.models.analysis_run import JSON_TYPE

class AirportScore(Base):
    __tablename__ = 'airport_scores'
    analysis_run_id: Mapped[int] = mapped_column(ForeignKey('analysis_runs.id', ondelete='CASCADE'), primary_key=True)
    airport_code: Mapped[str] = mapped_column(String(3), ForeignKey('airports.airport_code'), primary_key=True)
    category: Mapped[str] = mapped_column(String(30), primary_key=True)
    score: Mapped[float | None] = mapped_column(Float, index=True)
    confidence_score: Mapped[float | None] = mapped_column(Float)
    coverage_pct: Mapped[float] = mapped_column(Float)
    national_rank: Mapped[int | None] = mapped_column(Integer)
    peer_rank: Mapped[int | None] = mapped_column(Integer)
    payload: Mapped[dict] = mapped_column(JSON_TYPE)
