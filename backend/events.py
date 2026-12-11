from decimal import Decimal
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from backend.auth import get_current_user, require_admin
from backend.database import events, get_engine


router = APIRouter(prefix="/api/events")
NonBlankText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class EventCreate(BaseModel):
    event_code: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1)]
    name: NonBlankText
    venue: NonBlankText
    category: NonBlankText
    starts_at: AwareDatetime
    ticket_price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    seats_available: int = Field(strict=True, ge=0, le=2_147_483_647)


class EventResponse(EventCreate):
    id: UUID


def _upcoming_events(
    *, name: str | None = None, venue: str | None = None, category: str | None = None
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
    with get_engine().connect() as connection:
        return [EventResponse.model_validate(row) for row in connection.execute(statement).mappings()]


@router.get("", dependencies=[Depends(get_current_user)])
def list_upcoming_events() -> list[EventResponse]:
    return _upcoming_events()


@router.get("/search", dependencies=[Depends(get_current_user)])
def search_events(
    name: str | None = None, venue: str | None = None, category: str | None = None
) -> list[EventResponse]:
    if name is None and venue is None and category is None:
        raise HTTPException(422, detail="Supply a name, venue, or category to search.")
    return _upcoming_events(name=name, venue=venue, category=category)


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
