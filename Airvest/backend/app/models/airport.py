from sqlalchemy import String, Integer, Float, BigInteger
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Airport(Base):

    __tablename__ = "airports"

    airport_code: Mapped[str] = mapped_column(
        String(3),
        primary_key=True,
    )

    name: Mapped[str] = mapped_column(String(255))

    city: Mapped[str] = mapped_column(String(100))

    state_name: Mapped[str] = mapped_column(String(100))

    state_code: Mapped[str] = mapped_column(String(2))

    ownership: Mapped[str | None] = mapped_column(
        String(10)
    )

    service_level: Mapped[str | None] = mapped_column(
        String(50)
    )

    hub_type: Mapped[str | None] = mapped_column(
        String(50)
    )

    role: Mapped[str | None] = mapped_column(
        String(50)
    )

    enplanements: Mapped[int | None] = mapped_column(
        Integer
    )

    based_aircraft: Mapped[int | None] = mapped_column(
        Integer
    )

    development_estimate: Mapped[int | None] = mapped_column(
        BigInteger
    )