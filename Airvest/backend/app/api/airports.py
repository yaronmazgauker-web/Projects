
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.airport import Airport


router = APIRouter(prefix="/api/airports", tags=["Airports"])


@router.get("/")
def get_airports(
    state_code: str | None = None,
    state_name: str | None = None,
    service_level: str | None = None,
    hub_type: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db)
):
    query = db.query(Airport)

    # State filtering
    # The legacy "state" parameter is treated as a state code.
    if state_code:
        query = query.filter(Airport.state_code == state_code.upper())

    if state_name:
        query = query.filter(
            Airport.state_name.ilike(state_name.strip())
        )

    # Service level filtering
    if service_level:
        query = query.filter(
            Airport.service_level == service_level.upper()
        )

    # Hub type filtering
    if hub_type:
        query = query.filter(
            Airport.hub_type == hub_type.upper()
        )

    total = query.count()

    results = (
        query
        .order_by(Airport.airport_code)
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "airports": results
    }


@router.get("/{airport_code}")
def get_airport(
    airport_code: str,
    db: Session = Depends(get_db)
):
    airport = db.query(Airport).filter(
        Airport.airport_code == airport_code.upper()
    ).first()

    if not airport:
        raise HTTPException(
            status_code=404,
            detail="Airport not found"
        )

    return airport
