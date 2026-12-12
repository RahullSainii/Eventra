import { useState } from "react";
import { Link } from "react-router";
import { Minus, Plus, CheckCircle } from "lucide-react";
import { Dialog } from "../../components/Dialog";
import { inr, localTime, useNow } from "../../lib/display";
import { useAuth } from "../auth/AuthProvider";
import type { Booking, EventRecord } from "../../api/contracts";
import { useTicketMutation } from "./useTicketMutation";

export function BookingDialog({
  event,
  close,
}: {
  event: EventRecord;
  close: () => void;
}) {
  const { api } = useAuth().session!;
  const [quantity, setQuantity] = useState("1");
  const count = Number(quantity);
  const started = useNow([event.starts_at]) >= Date.parse(event.starts_at);
  const valid =
    /^[1-9][0-9]*$/.test(quantity) && count <= event.seats_available;
  const { data, error, isPending, mutate, uncertain } = useTicketMutation(
    (tickets: number) =>
      api.post<Booking>(`/api/events/${event.id}/book`, { tickets }),
  );
  return (
    <Dialog
      title={data ? "Booking confirmed" : "Book tickets"}
      close={close}
      pending={isPending}
    >
      <div className="event-summary">
        <strong>{event.name}</strong>
        <p>{localTime(event.starts_at)}</p>
        <p>{event.venue}</p>
      </div>
      {data ? (
        <>
          <p className="success">
            <CheckCircle /> {data.tickets}{" "}
            {data.tickets === 1 ? "ticket" : "tickets"} confirmed
          </p>
          <p>Booking reference</p>
          <code>{data.id}</code>
          <div className="total">
            Total<strong>{inr(data.total_price)}</strong>
          </div>
          <Link className="primary" to="/bookings">
            My Bookings
          </Link>
        </>
      ) : (
        <>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (valid && !started && !isPending && !error) mutate(count);
            }}
          >
            <div className="quantity">
              <div>
                <label htmlFor="count">Tickets</label>
                <small>{event.seats_available} available</small>
              </div>
              <div>
                <button
                  type="button"
                  aria-label="Decrease quantity"
                  disabled={!valid || count <= 1 || isPending}
                  onClick={() => setQuantity(String(count - 1))}
                >
                  <Minus />
                </button>
                <input
                  id="count"
                  inputMode="numeric"
                  value={quantity}
                  disabled={isPending}
                  onChange={(e) => setQuantity(e.target.value)}
                  aria-invalid={!valid}
                />
                <button
                  type="button"
                  aria-label="Increase quantity"
                  disabled={
                    !valid || count >= event.seats_available || isPending
                  }
                  onClick={() => setQuantity(String(count + 1))}
                >
                  <Plus />
                </button>
              </div>
            </div>
            {!valid && (
              <p className="error">
                {event.seats_available
                  ? "Choose a whole quantity within availability."
                  : "Sold out"}
              </p>
            )}
            <div className="total">
              Estimated subtotal
              <strong>{valid ? inr(event.ticket_price, count) : "—"}</strong>
            </div>
            <small>
              {inr(event.ticket_price)} per ticket. The final price is confirmed
              when you book.
            </small>
            {error ? (
              <p className="notice error" role="alert">
                {uncertain
                  ? "We couldn't verify this booking. Check My Bookings before retrying."
                  : error.message}
              </p>
            ) : (
              <button
                className="primary"
                disabled={isPending || started || !valid}
              >
                {isPending
                  ? "Booking…"
                  : started
                    ? "Event started"
                    : "Confirm booking"}
              </button>
            )}
          </form>
          {uncertain && <Link to="/bookings">My Bookings</Link>}
        </>
      )}
    </Dialog>
  );
}
