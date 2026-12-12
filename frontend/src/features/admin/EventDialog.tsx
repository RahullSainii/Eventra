import { useRef, useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { Dialog } from "../../components/Dialog";
import { ApiError } from "../../api/client";
import type {
  EventRecord,
  EventDetails,
  EventCreate,
} from "../../api/contracts";
import { useAuth } from "../auth/AuthProvider";

export type Action =
  | { kind: "Create Event"; event?: never }
  | { kind: "Edit Details"; event: EventRecord };
const maxSeats = 2147483647;
function localInput(iso?: string) {
  if (!iso) return "";
  const date = new Date(iso);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 19);
}
function Metadata({ event }: { event?: EventRecord }) {
  return (
    <div className="metadata">
      <label>
        Event code
        <input name="event_code" defaultValue={event?.event_code} />
      </label>
      <label>
        Category
        <input
          list="categories"
          name="category"
          defaultValue={event?.category}
        />
      </label>
      <label className="wide">
        Event name
        <input name="name" defaultValue={event?.name} />
      </label>
      <label className="wide">
        Venue
        <input name="venue" defaultValue={event?.venue} />
      </label>
      <div className="wide">
        <label>
          Event date and time
          <input
            type="datetime-local"
            step="1"
            name="starts_at"
            defaultValue={localInput(event?.starts_at)}
            aria-describedby="zone"
          />
        </label>
        <p id="zone">
          Local time ({Intl.DateTimeFormat().resolvedOptions().timeZone}). Past
          events won’t appear in upcoming lists.
        </p>
      </div>
      <label>
        Ticket price
        <input
          name="ticket_price"
          placeholder="₹ 0.00"
          inputMode="decimal"
          defaultValue={event?.ticket_price}
        />
      </label>
      {event ? (
        <p>
          Manage inventory separately with Add Seats. Existing booking totals
          stay unchanged.
        </p>
      ) : (
        <label>
          Initial available seats
          <input name="seats_available" inputMode="numeric" />
        </label>
      )}
    </div>
  );
}
function read(data: FormData, key: string) {
  return String(data.get(key) ?? "").trim();
}
function whole(value: string) {
  return /^\d+$/.test(value) && Number(value) <= maxSeats;
}
function metadata(data: FormData, event?: EventRecord): EventDetails | string {
  const event_code = read(data, "event_code"),
    name = read(data, "name"),
    venue = read(data, "venue"),
    category = read(data, "category"),
    local = read(data, "starts_at"),
    ticket_price = read(data, "ticket_price");
  if (!event_code || !name || !venue || !category || !local || !ticket_price)
    return "Fill in all event details.";
  if (!/^(?:0*\d{1,10}(?:\.\d{0,2})?|\.\d{1,2})$/.test(ticket_price))
    return "Enter a price from ₹0 to ₹9,999,999,999.99 with at most two decimal places.";
  const date = new Date(local);
  if (
    !Number.isFinite(date.getTime()) ||
    date.getFullYear() > 9999 ||
    localInput(date.toISOString()).slice(0, local.length) !== local
  )
    return "Enter a valid local date and time.";
  const starts_at =
    event && localInput(event.starts_at) === localInput(date.toISOString())
      ? event.starts_at
      : date.toISOString();
  return { event_code, name, venue, category, starts_at, ticket_price };
}
export function EventDialog({
  action,
  close,
}: {
  action: Action;
  close: (text?: string) => void;
}) {
  const { api, cache } = useAuth().session!;
  const { event, kind } = action;
  const [error, setError] = useState("");
  const busy = useRef(false);
  const mutation = useMutation({
    mutationFn: (send: () => Promise<string>) => send(),
    networkMode: "always",
    onSuccess: (message) => {
      void cache.invalidateQueries({ queryKey: ["events"] });
      if (kind === "Edit Details")
        void cache.invalidateQueries({ queryKey: ["bookings"] });
      close(message);
    },
    onError: (reason) => {
      busy.current = false;
      if (reason instanceof ApiError) {
        if (reason.status === 409)
          return setError("This event code is already in use.");
        if (reason.status === 404) {
          void cache.invalidateQueries({ queryKey: ["events"] });
          return close("Event no longer available.");
        }
        if (reason.status < 500) return setError(reason.message);
      }
      void cache.invalidateQueries({ queryKey: ["events"] });
      setError(
        "Could not confirm the change. Check the event list before trying again.",
      );
    },
  });
  function send(request: () => Promise<string>) {
    busy.current = true;
    mutation.mutate(request);
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy.current) return;
    setError("");
    const data = new FormData(e.currentTarget);
    const details = metadata(data, event);
    if (typeof details === "string") return setError(details);
    if (event)
      return send(async () => {
        await api.put<EventRecord>(`/api/events/${event.id}`, details);
        return "Event updated.";
      });
    const count = read(data, "seats_available");
    if (!whole(count))
      return setError(
        "Enter initial seats as a whole number from 0 to 2,147,483,647.",
      );
    return send(async () => {
      await api.post<EventRecord>("/api/events", {
        ...details,
        seats_available: Number(count),
      } satisfies EventCreate);
      return "Event created.";
    });
  }
  const pending = mutation.isPending;
  return (
    <Dialog title={kind} pending={pending} close={() => close()}>
      <form onSubmit={submit} className="admin-form">
        <fieldset disabled={pending}>
          <Metadata event={event} />
        </fieldset>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <div className="actions">
          <button type="button" disabled={pending} onClick={() => close()}>
            Cancel
          </button>
          <button className="primary" disabled={pending}>
            {event ? "Save changes" : "Save event"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
