from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Response, status
from psycopg.errors import ForeignKeyViolation, UniqueViolation
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from backend.auth import get_current_user, require_admin
from backend.database import bookings, events, get_engine


router = APIRouter(prefix="/api/events")
MAX_CAPACITY = 2_147_483_647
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
    seats_available: int = Field(strict=True, ge=0, le=MAX_CAPACITY)


class EventResponse(EventCreate):
    id: UUID


class SeatAddition(BaseModel):
    seats: int = Field(strict=True, gt=0, le=MAX_CAPACITY)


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


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_admin)])
def delete_event(event_id: UUID) -> Response:
    lock_event = select(events.c.id).where(events.c.id == event_id).with_for_update()
    has_history = select(select(bookings.c.id).where(bookings.c.event_id == event_id).exists())
    conflict_detail = "Events with booking history cannot be deleted."
    try:
        with get_engine().begin() as connection:
            if connection.execute(lock_event).scalar_one_or_none() is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Event not found.")
            # A booking may have committed while this transaction waited for the event lock.
            if connection.execute(has_history).scalar_one():
                raise HTTPException(status.HTTP_409_CONFLICT, detail=conflict_detail)
            connection.execute(events.delete().where(events.c.id == event_id))
    except IntegrityError as error:
        cause = error.orig
        if (
            isinstance(cause, ForeignKeyViolation)
            and cause.diag.table_name == "bookings"
            and cause.diag.constraint_name == "bookings_event_id_fkey"
        ):
            raise HTTPException(status.HTTP_409_CONFLICT, detail=conflict_detail) from error
        raise
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{event_id}/add-seats", dependencies=[Depends(require_admin)])
def add_seats(event_id: UUID, addition: SeatAddition) -> EventResponse:
    lock_event = select(events.c.seats_available).where(events.c.id == event_id).with_for_update()
    confirmed_tickets = select(func.sum(bookings.c.tickets)).where(
        bookings.c.event_id == event_id, bookings.c.status == "confirmed"
    )
    with get_engine().begin() as connection:
        available = connection.execute(lock_event).scalar_one_or_none()
        if available is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Event not found.")

        # Leave room to restore every confirmed ticket on cancellation.
        outstanding = connection.execute(confirmed_tickets).scalar_one() or 0
        new_available = available + addition.seats
        if new_available + outstanding > MAX_CAPACITY:
            raise HTTPException(422, detail="Seat addition exceeds the supported capacity limit.")

        statement = (
            events.update()
            .where(events.c.id == event_id)
            .values(seats_available=new_available)
            .returning(*events.c)
        )
        result = EventResponse.model_validate(connection.execute(statement).mappings().one())
    return result
