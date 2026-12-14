from dataclasses import dataclass

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models.airport_route_monthly import (
    AirportRouteMonthly,
)
from app.models.airport_monthly_performance import (
    AirportMonthlyPerformance,
)


@dataclass(frozen=True, order=True)
class YearMonth:

    year: int
    month: int

    def __post_init__(self):

        if not 1 <= self.year <= 9999:
            raise ValueError("Invalid year")

        if not 1 <= self.month <= 12:
            raise ValueError("Month must be between 1 and 12")

    def shift(self, months: int) -> "YearMonth":

        index = (
            (self.year - 1) * 12
            + self.month - 1
            + months
        )

        year, month = divmod(index, 12)

        return YearMonth(year + 1, month + 1)

    def __str__(self) -> str:

        return f"{self.year:04d}-{self.month:02d}"


@dataclass(frozen=True)
class Period:

    start: YearMonth
    end: YearMonth

    def __post_init__(self):

        if self.start > self.end:
            raise ValueError(
                "Period start must precede period end"
            )

    @property
    def month_count(self) -> int:

        return (
            (self.end.year - self.start.year) * 12
            + self.end.month
            - self.start.month
            + 1
        )

    def months(self) -> list[YearMonth]:

        return [
            self.start.shift(i)
            for i in range(self.month_count)
        ]

    def previous_year(self) -> "Period":

        return Period(
            start=self.start.shift(-12),
            end=self.end.shift(-12),
        )

    def to_dict(self) -> dict:

        return {
            "start": str(self.start),
            "end": str(self.end),
            "month_count": self.month_count,
        }


def full_year(year: int) -> Period:

    return Period(
        start=YearMonth(year, 1),
        end=YearMonth(year, 12),
    )


def year_to_date(
    year: int,
    last_month: int,
) -> Period:

    return Period(
        start=YearMonth(year, 1),
        end=YearMonth(year, last_month),
    )


def trailing_months(
    end: YearMonth,
    count: int = 12,
) -> Period:

    if count < 1:
        raise ValueError("Count must be positive")

    return Period(
        start=end.shift(-(count - 1)),
        end=end,
    )


def period_filter(
    year_column,
    month_column,
    period: Period,
):

    start_condition = or_(
        year_column > period.start.year,
        and_(
            year_column == period.start.year,
            month_column >= period.start.month,
        ),
    )

    end_condition = or_(
        year_column < period.end.year,
        and_(
            year_column == period.end.year,
            month_column <= period.end.month,
        ),
    )

    return and_(
        start_condition,
        end_condition,
    )


def get_available_months(
    db: Session,
    model,
    *conditions,
) -> set[YearMonth]:

    stmt = (
        select(model.year, model.month)
        .where(*conditions)
        .distinct()
    )

    rows = db.execute(stmt).all()

    return {
        YearMonth(year, month)
        for year, month in rows
    }


def get_common_available_months(
    db: Session,
) -> set[YearMonth]:

    domestic = get_available_months(
        db,
        AirportRouteMonthly,
        AirportRouteMonthly.segment_type == "domestic",
    )

    international = get_available_months(
        db,
        AirportRouteMonthly,
        AirportRouteMonthly.segment_type == "international",
    )

    ontime = get_available_months(
        db,
        AirportMonthlyPerformance,
    )

    return domestic & international & ontime


def get_latest_common_month(
    db: Session,
) -> YearMonth:

    available = get_common_available_months(db)

    if not available:
        raise ValueError(
            "No common months across BTS datasets"
        )

    return max(available)


def get_latest_complete_year(
    db: Session,
) -> int:

    available = get_common_available_months(db)

    years = sorted(
        {month.year for month in available},
        reverse=True,
    )

    for year in years:

        expected = set(full_year(year).months())

        if expected.issubset(available):
            return year

    raise ValueError("No complete year available")


def validate_period_coverage(
    period: Period,
    available: set[YearMonth],
) -> dict:

    expected = set(period.months())

    covered = expected & available

    missing = expected - available

    return {
        "expected_months": len(expected),
        "available_months": len(covered),
        "missing_months": [
            str(month)
            for month in sorted(missing)
        ],
        "coverage_pct": round(
            len(covered) / len(expected) * 100,
            2,
        ),
        "is_complete": not missing,
    }

def fiscal_year(year: int) -> Period:
    """
    US federal fiscal year:
    October 1 through September 30.
    """
    return Period(
        start=YearMonth(year - 1, 10),
        end=YearMonth(year, 9),
    )


def get_latest_complete_fiscal_year(db) -> int:
    available = set(get_common_available_months(db))

    if not available:
        raise ValueError("No common data available")

    latest = max(available)

    candidate = (
        latest.year + 1
        if latest.month >= 10
        else latest.year
    )

    earliest = min(available).year

    for year in range(candidate, earliest - 1, -1):

        expected = set(fiscal_year(year).months())

        if expected.issubset(available):
            return year

    raise ValueError("No complete fiscal year available")