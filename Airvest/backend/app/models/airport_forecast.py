from sqlalchemy import (
    BigInteger,
    Integer,
    String,
    ForeignKey,
    UniqueConstraint,
    CheckConstraint,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AirportForecast(Base):

    __tablename__ = "airport_forecasts"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    airport_code: Mapped[str] = mapped_column(
        String(3),
        ForeignKey("airports.airport_code"),
        nullable=False,
    )

    forecast_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    fiscal_year: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    scenario: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # Enplanements

    air_carrier_enplanements: Mapped[int | None] = mapped_column(
        BigInteger
    )

    air_taxi_enplanements: Mapped[int | None] = mapped_column(
        BigInteger
    )

    commuter_enplanements: Mapped[int | None] = mapped_column(
        BigInteger
    )

    us_flag_enplanements: Mapped[int | None] = mapped_column(
        BigInteger
    )

    foreign_flag_enplanements: Mapped[int | None] = mapped_column(
        BigInteger
    )

    # Operations

    air_carrier_operations: Mapped[int | None] = mapped_column(
        BigInteger
    )

    air_taxi_operations: Mapped[int | None] = mapped_column(
        BigInteger
    )

    general_aviation_itinerant_operations: Mapped[
        int | None
    ] = mapped_column(BigInteger)

    military_itinerant_operations: Mapped[
        int | None
    ] = mapped_column(BigInteger)

    general_aviation_local_operations: Mapped[
        int | None
    ] = mapped_column(BigInteger)

    military_local_operations: Mapped[
        int | None
    ] = mapped_column(BigInteger)

    overflights: Mapped[int | None] = mapped_column(
        BigInteger
    )

    __table_args__ = (

        UniqueConstraint(
            "airport_code",
            "forecast_version",
            "fiscal_year",
            "scenario",
            name="uq_airport_forecast",
        ),

        CheckConstraint(
            "scenario IN (0, 1)",
            name="ck_forecast_scenario",
        ),

        CheckConstraint(
            "fiscal_year BETWEEN 1976 AND 2100",
            name="ck_forecast_year",
        ),

        Index(
            "ix_forecast_airport_year",
            "airport_code",
            "fiscal_year",
        ),

        Index(
            "ix_forecast_version_year",
            "forecast_version",
            "fiscal_year",
        ),
    )