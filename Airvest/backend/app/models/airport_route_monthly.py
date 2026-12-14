from sqlalchemy import (
    BigInteger,
    Integer,
    String,
    Float,
    UniqueConstraint,
    CheckConstraint,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AirportRouteMonthly(Base):
    __tablename__ = "airport_route_monthly"

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )

    # Reporting period
    segment_type: Mapped[str] = mapped_column(String(15))
    year: Mapped[int] = mapped_column(Integer)
    month: Mapped[int] = mapped_column(Integer)

    # Airports
    origin_airport_id: Mapped[int] = mapped_column(Integer)
    destination_airport_id: Mapped[int] = mapped_column(Integer)

    origin_airport: Mapped[str] = mapped_column(String(4))
    destination_airport: Mapped[str] = mapped_column(String(4))

    # Airline
    airline_id: Mapped[int] = mapped_column(Integer)
    carrier: Mapped[str] = mapped_column(String(10))
    carrier_entity: Mapped[str] = mapped_column(String(20))
    carrier_name: Mapped[str | None] = mapped_column(String(255))

    # Aircraft and service
    aircraft_type: Mapped[int] = mapped_column(Integer)
    aircraft_config: Mapped[int] = mapped_column(Integer)
    service_class: Mapped[str] = mapped_column(String(1))

    # Passenger traffic
    passengers: Mapped[int] = mapped_column(BigInteger)
    available_seats: Mapped[int] = mapped_column(BigInteger)

    # Flight operations
    departures_scheduled: Mapped[int] = mapped_column(Integer)
    departures_performed: Mapped[int] = mapped_column(Integer)
    distance: Mapped[float | None] = mapped_column(Float)

    # Cargo
    payload: Mapped[int | None] = mapped_column(BigInteger)
    freight: Mapped[int | None] = mapped_column(BigInteger)
    mail: Mapped[int | None] = mapped_column(BigInteger)

    # Flight duration
    ramp_to_ramp: Mapped[int | None] = mapped_column(BigInteger)
    air_time: Mapped[int | None] = mapped_column(BigInteger)

    __table_args__ = (
        UniqueConstraint(
            "segment_type",
            "year",
            "month",
            "origin_airport_id",
            "destination_airport_id",
            "airline_id",
            "carrier_entity",
            "aircraft_type",
            "aircraft_config",
            "service_class",
            name="uq_airport_route_monthly",
        ),
        CheckConstraint(
            "month BETWEEN 1 AND 12",
            name="ck_route_month",
        ),
        CheckConstraint(
            "segment_type IN ('domestic', 'international')",
            name="ck_route_segment_type",
        ),
        Index(
            "ix_route_origin_period",
            "origin_airport",
            "year",
            "month",
        ),
        Index(
            "ix_route_destination_period",
            "destination_airport",
            "year",
            "month",
        ),
        Index(
            "ix_route_period",
            "year",
            "month",
        ),
    )