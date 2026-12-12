import { useState } from "react";
import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { CalendarDays, MapPin, Ticket } from "lucide-react";
import { useAuth } from "../auth/AuthProvider";
import { inr, localTime, useNow } from "../../lib/display";
import type { HistoryEntry } from "../../api/contracts";

export function MyBookings() {
  const { api } = useAuth().session!;
  const [filter, setFilter] = useState("All");
  const history = useQuery({
    queryKey: ["bookings"],
    queryFn: ({ signal }) =>
      api.get<HistoryEntry[]>("/api/bookings/me", signal),
  });
  const rows = history.data ?? [];
  const now = useNow(rows.map((row) => row.event.starts_at));
  const upcoming = (row: HistoryEntry) => Date.parse(row.event.starts_at) > now;
  const matches = rows.filter((row) => {
    if (filter === "All") return true;
    if (row.status === "cancelled") return filter === "Cancelled";
    return filter === (upcoming(row) ? "Upcoming" : "Past");
  });
  return (
    <main className="catalogue history">
      <h1>My bookings</h1>
      <p className="subtitle">Your tickets and booking history.</p>
      {history.isPending ? (
        <p role="status">Loading bookings…</p>
      ) : history.isError ? (
        <div role="alert" className="panel">
          Could not load bookings.{" "}
          <button onClick={() => history.refetch()}>Try again</button>
        </div>
      ) : !rows.length ? (
        <div className="panel">
          <Ticket />
          <h2>No bookings yet</h2>
          <Link to="/events">Discover Events</Link>
        </div>
      ) : (
        <>
          <div className="tabs">
            {["All", "Upcoming", "Past", "Cancelled"].map((label) => (
              <button
                key={label}
                aria-pressed={filter === label}
                onClick={() => setFilter(label)}
              >
                {label}
              </button>
            ))}
          </div>
          {!matches.length && (
            <p className="panel">No {filter.toLowerCase()} bookings.</p>
          )}
          {matches.map((row) => (
            <article key={row.id} className="ticket">
              <div className="card-body">
                <div className="flex items-center gap-3 text-sm">
                  <span className={row.status}>
                    {row.status === "confirmed" ? "Confirmed" : "Cancelled"}
                  </span>
                  {upcoming(row) ? "Upcoming" : "Past"} · {row.event.event_code}
                </div>
                <h2>{row.event.name}</h2>
                <p>
                  <CalendarDays />
                  {localTime(row.event.starts_at)}
                </p>
                <p>
                  <MapPin />
                  {row.event.venue}
                </p>
                <div className="reference">
                  Booked {localTime(row.booked_at)}
                  <br />
                  Reference <code>{row.id}</code>
                </div>
              </div>
              <div className="ticket-end">
                <span>
                  {row.tickets} {row.tickets === 1 ? "ticket" : "tickets"}
                </span>
                <strong>{inr(row.total_price)}</strong>
              </div>
            </article>
          ))}
        </>
      )}
    </main>
  );
}
