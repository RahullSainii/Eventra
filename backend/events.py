from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from psycopg.errors import NumericValueOutOfRange, UniqueViolation
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DataError, IntegrityError

from backend.auth import get_current_user, require_admin
from backend.database import events, get_engine


router = APIRouter(prefix="/api/events")
NonBlankText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class EventDetails(BaseModel):
    event_code: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1)]
    name: NonBlankText
    venue: NonBlankText
    category: NonBlankText
    starts_at: AwareDatetime
    ticket_price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)


class EventUpdate(EventDetails):
    model_config = ConfigDict(extra="forbid")


class EventCreate(EventDetails):
    seats_available: int = Field(strict=True, ge=0, le=2_147_483_647)


class EventResponse(EventCreate):
    id: UUID


class SeatAddition(BaseModel):
    seats: int = Field(strict=True, gt=0, le=2_147_483_647)


def _upcoming_events(
    *,
    name: str | None = None,
    venue: str | None = None,
    category: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
) -> list[EventResponse]:
    statement = (
        select(events)
        .where(events.c.starts_at > func.now())
        .order_by(events.c.starts_at, events.c.id)
    )
    if name is not None:
        statement = statement.where(events.c.name.icontains(name, autoescape=True))
    if venue is not None:
        statement = statement.where(events.c.venue.icontains(venue, autoescape=True))
    if category is not None:
        statement = statement.where(func.lower(events.c.category) == func.lower(category))
    if date_from is not None:
        start = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        statement = statement.where(events.c.starts_at >= start)
    if date_to is not None:
        end = datetime.combine(date_to, time.max, tzinfo=timezone.utc)
        statement = statement.where(events.c.starts_at <= end)
    if min_price is not None:
        statement = statement.where(events.c.ticket_price >= min_price)
    if max_price is not None:
        statement = statement.where(events.c.ticket_price <= max_price)
    with get_engine().connect() as connection:
        return [EventResponse.model_validate(row) for row in connection.execute(statement).mappings()]


@router.get("", dependencies=[Depends(get_current_user)])
def list_upcoming_events() -> list[EventResponse]:
    return _upcoming_events()


@router.get("/search", dependencies=[Depends(get_current_user)])
def search_events(
    name: str | None = None,
    venue: str | None = None,
    category: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
) -> list[EventResponse]:
    if all(value is None for value in (name, venue, category, date_from, date_to, min_price, max_price)):
        raise HTTPException(422, detail="Supply at least one search filter.")
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(422, detail="date_from must be on or before date_to.")
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(422, detail="min_price must be less than or equal to max_price.")
    return _upcoming_events(
        name=name, venue=venue, category=category, date_from=date_from, date_to=date_to,
        min_price=min_price, max_price=max_price,
    )


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)])
def create_event(event: EventCreate) -> EventResponse:
    statement = (
        insert(events)
        .values(id=uuid4(), **event.model_dump())
        .on_conflict_do_nothing(index_elements=[events.c.event_code])
        .returning(*events.c)
    )
    with get_engine().begin() as connection:
        row = connection.execute(statement).mappings().one_or_none()
        if row is None:
            raise HTTPException(status.HTTP_409_CONFLICT, detail="Event code already exists.")
        return EventResponse.model_validate(row)


@router.put("/{event_id}", dependencies=[Depends(require_admin)])
def update_event(event_id: UUID, event: EventUpdate) -> EventResponse:
    statement = (
        events.update()
        .where(events.c.id == event_id)
        .values(**event.model_dump())
        .returning(*events.c)
    )
    try:
        with get_engine().begin() as connection:
            row = connection.execute(statement).mappings().one_or_none()
            if row is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Event not found.")
            return EventResponse.model_validate(row)
    except IntegrityError as error:
        cause = error.orig
        if isinstance(cause, UniqueViolation) and cause.diag.constraint_name == "events_event_code_key":
            raise HTTPException(status.HTTP_409_CONFLICT, detail="Event code already exists.") from error
        raise


@router.post("/{event_id}/add-seats", dependencies=[Depends(require_admin)])
def add_seats(event_id: UUID, addition: SeatAddition) -> EventResponse:
    statement = (
        events.update()
        .where(events.c.id == event_id)
        .values(seats_available=events.c.seats_available + addition.seats)
        .returning(*events.c)
    )
    try:
        with get_engine().begin() as connection:
            row = connection.execute(statement).mappings().one_or_none()
            if row is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Event not found.")
            return EventResponse.model_validate(row)
    except DataError as error:
        if isinstance(error.orig, NumericValueOutOfRange):
            raise HTTPException(422, detail="Resulting seat count exceeds the supported limit.") from error
        raise
