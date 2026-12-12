import "./admin.css";
import { useState } from "react";
import { Plus } from "lucide-react";
import type { EventRecord } from "../../api/contracts";
import { inr, localTime } from "../../lib/display";
import { useCatalogue } from "../events/useCatalogue";
import { Filters } from "../events/Filters";
import { EventDialog, type Action } from "./EventDialog";

export function Admin() {
  const { events, items, search, params, setParams, categories } =
    useCatalogue();
  const [action, setAction] = useState<Action | null>(null);
  const [message, setMessage] = useState("");
  function open(value: Action) {
    setMessage("");
    setAction(value);
  }
  return (
    <main className="catalogue management">
      <div className="management-title">
        <h1>Manage upcoming events</h1>
        <button
          className="primary"
          onClick={() => open({ kind: "Create Event" })}
        >
          <Plus size={18} />
          Create Event
        </button>
      </div>
      <Filters
        key={search}
        params={params}
        apply={setParams}
        categories={categories}
      />
      {message && (
        <p className="notice" role="status">
          {message}
        </p>
      )}
      {events.isPending ? (
        <p role="status" className="panel">
          Loading events…
        </p>
      ) : events.isError ? (
        <div className="panel" role="alert">
          Could not load events.{" "}
          <button onClick={() => events.refetch()}>Try again</button>
        </div>
      ) : !items.length ? (
        <div className="panel">
          <h2>{search ? "No matching events" : "No upcoming events"}</h2>
          {search && (
            <button onClick={() => setParams({})}>Show all events</button>
          )}
        </div>
      ) : (
        <table aria-label="Upcoming events">
          <thead>
            <tr>
              {[
                "Event",
                "Venue & time",
                "Ticket price",
                "Available",
                "Actions",
              ].map((label) => (
                <th key={label} scope="col">
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {items.map((event: EventRecord) => (
              <tr key={event.id}>
                <th scope="row">
                  <strong>{event.name}</strong>
                  <small>
                    <span>{event.event_code}</span> ·{" "}
                    <span>{event.category}</span>
                  </small>
                </th>
                <td>
                  <span>{event.venue}</span>
                  <small>{localTime(event.starts_at)}</small>
                </td>
                <td data-label="Ticket price">{inr(event.ticket_price)}</td>
                <td data-label="Available">
                  <span
                    className={event.seats_available ? "inventory" : "sold"}
                  >
                    {event.seats_available || "Sold out"}
                  </span>
                </td>
                <td>
                  <div
                    className="row-actions"
                    role="group"
                    aria-label={event.name}
                  >
                    <button
                      onClick={() => open({ kind: "Edit Details", event })}
                    >
                      Edit Details
                    </button>
                    <button onClick={() => open({ kind: "Add Seats", event })}>
                      Add Seats
                    </button>
                    <button
                      className="delete-action"
                      onClick={() => open({ kind: "Delete Event", event })}
                    >
                      Delete Event
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {action && (
        <EventDialog
          action={action}
          close={(text = "") => {
            setAction(null);
            setMessage(text);
          }}
        />
      )}
    </main>
  );
}
