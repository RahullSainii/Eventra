import { useSearchParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { MapPin, CalendarDays, Ticket } from "lucide-react";
import { useAuth } from "../auth/AuthProvider";
import type { EventRecord } from "../../api/contracts";
import { useNow, localTime, inr } from "../../lib/display";
import { Filters } from "./Filters";
import { useState } from "react";
import { BookingDialog } from "../bookings/BookingDialog";

const photos: Record<string, string> = {
  music: "music",
  conference: "tech",
  art: "art",
  workshop: "art",
  sports: "sports",
  food: "food",
  theatre: "theatre",
  running: "outdoors",
  comedy: "comedy",
  jazz: "jazz",
  dance: "dance",
  film: "film",
  photography: "photo",
};

export function Events() {
  const { api } = useAuth().session!;
  const [params, setParams] = useSearchParams();
  const [selected, setSelected] = useState<EventRecord | null>(null);
  const search = params.toString();
  const client = useQueryClient();
  const events = useQuery({
    queryKey: ["events", search],
    queryFn: ({ signal }) =>
      api.get<EventRecord[]>(
        search ? `/api/events/search?${search}` : "/api/events",
        signal,
      ),
  });
  const items = events.data ?? [];
  const now = useNow(items.map((e) => e.starts_at));
  const all = client.getQueryData<EventRecord[]>(["events", ""]) ?? items;
  const categories = [...new Set(all.map((e) => e.category))].sort();
  return (
    <main className="catalogue">
      <h1>Discover events</h1>
      <p className="subtitle">Find your next concert, workshop or night out.</p>
      <Filters
        key={search}
        params={params}
        apply={setParams}
        categories={categories}
      />
      {events.isPending ? (
        <p className="panel" role="status">
          Loading events…
        </p>
      ) : events.isError ? (
        <div role="alert" className="panel">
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
        <>
          <h2 className="section-title">
            {search ? "Search results" : "Upcoming events"}{" "}
            <span>{items.length}</span>
          </h2>
          <div className="event-grid">
            {items.map((event) => {
              const started = Date.parse(event.starts_at) <= now;
              const seats = event.seats_available;
              const category = event.category.toLowerCase();
              const image = Object.hasOwn(photos, category)
                ? photos[category]
                : undefined;
              return (
                <article className="event-card" key={event.id}>
                  <div className="cover">
                    <img
                      loading="lazy"
                      src={image ? `/events/${image}.jpg` : "/concert.jpg"}
                      alt=""
                      onError={(e) => {
                        if (!e.currentTarget.src.endsWith("/concert.jpg"))
                          e.currentTarget.src = "/concert.jpg";
                        else e.currentTarget.hidden = true;
                      }}
                    />
                    <span>{event.category}</span>
                  </div>
                  <div className="card-body">
                    <h3>{event.name}</h3>
                    <p>
                      <CalendarDays />
                      {localTime(event.starts_at)}
                    </p>
                    <p>
                      <MapPin />
                      {event.venue}
                    </p>
                    <p className={seats <= 10 ? "limited" : ""}>
                      <Ticket />
                      {seats} {seats === 1 ? "seat" : "seats"} available
                    </p>
                    <footer>
                      <strong>{inr(event.ticket_price)}</strong>
                      <button
                        className="primary"
                        disabled={started || !seats}
                        onClick={() => setSelected(event)}
                      >
                        {started
                          ? "Started"
                          : seats
                            ? "Book tickets"
                            : "Sold out"}
                      </button>
                    </footer>
                  </div>
                </article>
              );
            })}
          </div>
        </>
      )}
      {selected && (
        <BookingDialog
          event={items.find((item) => item.id === selected.id) ?? selected}
          close={() => setSelected(null)}
        />
      )}
    </main>
  );
}
