from sqlalchemy import (
    BigInteger,
    Integer,
    String,
    UniqueConstraint,
    CheckConstraint,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AirportMonthlyPerformance(Base):
    __tablename__ = "airport_monthly_performance"

    # Identification
    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    airport_id: Mapped[int] = mapped_column(Integer)
    airport_code: Mapped[str] = mapped_column(String(4))

    year: Mapped[int] = mapped_column(Integer)
    month: Mapped[int] = mapped_column(Integer)

    # Departures
    scheduled_departures: Mapped[int] = mapped_column(Integer)
    performed_departures: Mapped[int] = mapped_column(Integer)
    cancelled_departures: Mapped[int] = mapped_column(Integer)
    diverted_departures: Mapped[int] = mapped_column(Integer)

    # Arrivals
    scheduled_arrivals: Mapped[int] = mapped_column(Integer)
    performed_arrivals: Mapped[int] = mapped_column(Integer)
    cancelled_arrivals: Mapped[int] = mapped_column(Integer)
    diverted_arrivals: Mapped[int] = mapped_column(Integer)

    diverted_arrivals_reached_destination: Mapped[int] = (
        mapped_column(Integer)
    )

    diverted_arrivals_not_reached_destination: Mapped[int] = (
        mapped_column(Integer)
    )

    diverted_arrivals_unknown_destination: Mapped[int] = (
        mapped_column(Integer)
    )

    # Departure delays
    delayed_departures: Mapped[int] = mapped_column(Integer)

    departure_delay_minutes: Mapped[int] = mapped_column(
        BigInteger
    )

    departure_delay_count: Mapped[int] = mapped_column(Integer)

    departure_delay_indicator_count: Mapped[int] = (
        mapped_column(Integer)
    )

    # Arrival delays
    delayed_arrivals: Mapped[int] = mapped_column(Integer)

    arrival_delay_minutes: Mapped[int] = mapped_column(
        BigInteger
    )

    arrival_delay_count: Mapped[int] = mapped_column(Integer)

    arrival_delay_indicator_count: Mapped[int] = (
        mapped_column(Integer)
    )

    # Taxi times
    taxi_out_minutes: Mapped[int] = mapped_column(BigInteger)
    taxi_out_count: Mapped[int] = mapped_column(Integer)

    taxi_in_minutes: Mapped[int] = mapped_column(BigInteger)
    taxi_in_count: Mapped[int] = mapped_column(Integer)

    # Reported delay causes
    carrier_delay_minutes: Mapped[int] = mapped_column(
        BigInteger
    )

    weather_delay_minutes: Mapped[int] = mapped_column(
        BigInteger
    )

    nas_delay_minutes: Mapped[int] = mapped_column(
        BigInteger
    )

    security_delay_minutes: Mapped[int] = mapped_column(
        BigInteger
    )

    late_aircraft_delay_minutes: Mapped[int] = mapped_column(
        BigInteger
    )

    delay_cause_count: Mapped[int] = mapped_column(Integer)

    # Cancellation causes (departures)
    carrier_cancellations: Mapped[int] = mapped_column(Integer)
    weather_cancellations: Mapped[int] = mapped_column(Integer)
    nas_cancellations: Mapped[int] = mapped_column(Integer)
    security_cancellations: Mapped[int] = mapped_column(Integer)
    unknown_cancellations: Mapped[int] = mapped_column(Integer)

    __table_args__ = (
        UniqueConstraint(
            "airport_id",
            "year",
            "month",
            name="uq_airport_monthly_performance",
        ),

        CheckConstraint(
            "month BETWEEN 1 AND 12",
            name="ck_performance_month",
        ),

        CheckConstraint(
            "year BETWEEN 1987 AND 2100",
            name="ck_performance_year",
        ),

        Index(
            "ix_performance_airport_period",
            "airport_code",
            "year",
            "month",
        ),

        Index(
            "ix_performance_period",
            "year",
            "month",
        ),
    )