from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from backend.auth import get_current_user
from backend.database import bookings, events, get_engine


router = APIRouter()


class BookingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tickets: int = Field(strict=True, gt=0, le=2_147_483_647)


class BookingResponse(BaseModel):
    id: UUID
    event_id: UUID
    user_id: UUID
    tickets: int
    total_price: Decimal
    booked_at: AwareDatetime
    status: str


@router.post("/api/events/{event_id}/book", status_code=status.HTTP_201_CREATED)
def book_event(event_id: UUID, request: BookingRequest, account=Depends(get_current_user)) -> BookingResponse:
    lock_event = (
        select(events.c.starts_at, events.c.ticket_price, events.c.seats_available)
        .where(events.c.id == event_id)
        .with_for_update()
    )
    with get_engine().begin() as connection:
        event = connection.execute(lock_event).one_or_none()
        if event is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Event not found.")

        # A request can wait for the row lock across the start of the event.
        booked_at = connection.execute(select(func.clock_timestamp())).scalar_one()
        if booked_at >= event.starts_at:
            raise HTTPException(status.HTTP_409_CONFLICT, detail="Event has already started.")
        if request.tickets > event.seats_available:
            raise HTTPException(status.HTTP_409_CONFLICT, detail="Not enough seats available.")

        connection.execute(
            events.update()
            .where(events.c.id == event_id)
            .values(seats_available=events.c.seats_available - request.tickets)
        )
        statement = (
            bookings.insert()
            .values(
                id=uuid4(),
                event_id=event_id,
                user_id=account.id,
                tickets=request.tickets,
                total_price=event.ticket_price * request.tickets,
                booked_at=booked_at,
                status="confirmed",
            )
            .returning(*bookings.c)
        )
        return BookingResponse.model_validate(connection.execute(statement).mappings().one())
