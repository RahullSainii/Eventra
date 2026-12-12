export type Credentials = { email: string; password: string };
export type Registered = { id: string; email: string };
export type Account = Registered & { role: "user" | "admin" };
export type LoginResult = { access_token: string; token_type: "bearer" };

export type EventDetails = {
  event_code: string;
  name: string;
  venue: string;
  category: string;
  starts_at: string;
  ticket_price: string;
};
export type EventCreate = EventDetails & { seats_available: number };
export type EventRecord = EventCreate & { id: string };
export type EventFilters = Partial<
  Record<
    | "name"
    | "venue"
    | "category"
    | "date_from"
    | "date_to"
    | "min_price"
    | "max_price",
    string
  >
>;
export type SeatAddition = { seats: number };
export type BookingRequest = { tickets: number };
export type BookingDetails = {
  id: string;
  tickets: number;
  total_price: string;
  booked_at: string;
  status: "confirmed" | "cancelled";
};
export type Booking = BookingDetails & { event_id: string; user_id: string };
export type HistoryEntry = BookingDetails & {
  event: Pick<
    EventRecord,
    "id" | "event_code" | "name" | "venue" | "starts_at"
  >;
};
