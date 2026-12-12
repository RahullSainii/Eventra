import { fireEvent, screen, within, waitFor } from "@testing-library/react";
import { it, expect } from "vitest";
import { customer, click, event, change } from "../../test/customer";
import { localTime } from "../../lib/display";

async function dashboard(item = event) {
  const api = await customer("admin");
  api.mockResolvedValueOnce(Response.json([item]));
  fireEvent.click(screen.getByRole("link", { name: "Administration" }));
  await screen.findByText(item.name);
  return api;
}
function field(label: string, value: string) {
  fireEvent.change(within(screen.getByRole("dialog")).getByLabelText(label), {
    target: { value },
  });
}
const date = "2099-02-03T12:34";
function fill() {
  field("Event code", "NX");
  field("Event name", "New show");
  field("Venue", "Hall");
  field("Category", "Custom");
  field("Event date and time", date);
  field("Ticket price", "9999999999.99");
  field("Initial available seats", "0");
}
it("renders the management row and filters upcoming events", async () => {
  const api = await dashboard();
  const row = within(screen.getByText(event.name).closest("tr")!);
  for (const value of [
    "EV",
    "Music",
    "Garden",
    localTime(event.starts_at),
    "₹12.35",
    "3",
  ])
    expect(row.getByText(value)).toBeVisible();
  api.mockResolvedValueOnce(Response.json([]));
  change("Event name", "missing");
  click("Apply Filters");
  await screen.findByText("No matching events");
  expect(api.mock.lastCall?.[0]).toBe("/api/events/search?name=missing");
});
it("creates once with exact price, local time converted to ISO and zero inventory, then reloads", async () => {
  const api = await dashboard();
  click("Create Event");
  fill();
  let finish!: (response: Response) => void;
  api
    .mockReturnValueOnce(new Promise<Response>((resolve) => (finish = resolve)))
    .mockResolvedValueOnce(Response.json([{ ...event, name: "New show" }]));
  click("Save event");
  click("Save event");
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Save event" })).toBeDisabled(),
  );
  expect(api).toHaveBeenCalledTimes(4);
  expect(api.mock.lastCall?.[0]).toBe("/api/events");
  expect(api.mock.lastCall?.[1].method).toBe("POST");
  expect(JSON.parse(api.mock.lastCall?.[1].body)).toEqual({
    event_code: "NX",
    name: "New show",
    venue: "Hall",
    category: "Custom",
    starts_at: new Date(date).toISOString(),
    ticket_price: "9999999999.99",
    seats_available: 0,
  });
  expect(screen.queryByText("New show")).toBeNull();
  finish(Response.json({ ...event, name: "New show" }, { status: 201 }));
  await screen.findByText("New show");
  expect(api.mock.lastCall?.[0]).toBe("/api/events");
});
it("rejects blank metadata, unsupported prices and inventory, retains input on duplicate code", async () => {
  const api = await dashboard();
  click("Create Event");
  for (const [label, value] of [
    ["Venue", "   "],
    ["Ticket price", "-1"],
    ["Ticket price", "0.001"],
    ["Ticket price", "10000000000"],
    ["Initial available seats", "-1"],
    ["Initial available seats", "2.5"],
    ["Initial available seats", "2147483648"],
  ]) {
    fill();
    field(label, value);
    click("Save event");
    expect(await screen.findByRole("alert")).toBeVisible();
    expect(api).toHaveBeenCalledTimes(3);
  }
  fill();
  api.mockResolvedValueOnce(
    Response.json({ detail: "Conflict" }, { status: 409 }),
  );
  click("Save event");
  await screen.findByText(/event code.*already/i);
  expect(screen.getByDisplayValue("New show")).toBeVisible();
});
it("prefills metadata and PUTs only the editable fields, then refreshes the row", async () => {
  const api = await dashboard();
  const trigger = screen.getByRole("button", { name: "Edit Details" });
  trigger.focus();
  trigger.click();
  const dialog = within(
    await screen.findByRole("dialog", { name: "Edit Details" }),
  );
  for (const value of ["Summer Stage", "Music", "Garden", "EV", "12.35"])
    expect(dialog.getByDisplayValue(value)).toBeVisible();
  const input = dialog.getByLabelText(
    "Event date and time",
  ) as HTMLInputElement;
  expect(Date.parse(input.value)).toBe(Date.parse(event.starts_at));
  expect(dialog.queryByLabelText(/seats/i)).toBeNull();
  click("Close");
  expect(trigger).toHaveFocus();
  click("Edit Details");
  field("Event name", "Updated");
  const updated = { ...event, name: "Updated" };
  api
    .mockResolvedValueOnce(Response.json(updated))
    .mockResolvedValueOnce(Response.json([updated]));
  click("Save changes");
  await screen.findByText("Updated");
  const [path, options] = api.mock.calls[3];
  expect(path).toBe("/api/events/event");
  expect(options.method).toBe("PUT");
  expect(JSON.parse(options.body)).toEqual({
    event_code: "EV",
    name: "Updated",
    category: "Music",
    venue: "Garden",
    ticket_price: "12.35",
    starts_at: event.starts_at,
  });
});
it("reopens sold-out events, blocks invalid increments and shows the server count instead of the estimate", async () => {
  const api = await dashboard({ ...event, seats_available: 0 });
  click("Add Seats");
  for (const value of ["0", "-1", "2.1", "2147483648"]) {
    field("Seats to add", value);
    click("Confirm addition");
    expect(await screen.findByRole("alert")).toBeVisible();
    expect(api).toHaveBeenCalledTimes(3);
  }
  field("Seats to add", "5");
  expect(screen.getByText(/Estimated availability: 5/)).toBeVisible();
  const updated = { ...event, seats_available: 7 };
  api
    .mockResolvedValueOnce(Response.json(updated))
    .mockResolvedValueOnce(Response.json([updated]));
  click("Confirm addition");
  click("Confirm addition");
  await screen.findByText(/7 seats available/);
  expect(api.mock.calls[3][0]).toBe("/api/events/event/add-seats");
  expect(api.mock.calls[3][1]).toMatchObject({
    method: "POST",
    body: JSON.stringify({ seats: 5 }),
  });
  await screen.findByText("7");
  expect(api).toHaveBeenCalledTimes(5);
});
it("shows the aggregate capacity error without modifying inventory", async () => {
  const api = await dashboard();
  click("Add Seats");
  field("Seats to add", "2147483644");
  const detail = "Seat addition exceeds the supported capacity limit.";
  api.mockResolvedValueOnce(Response.json({ detail }, { status: 422 }));
  click("Confirm addition");
  await screen.findByText(detail);
  expect(screen.getByText("3")).toBeVisible();
});
it("requires explicit confirmation and waits for a single empty 204 before refreshing", async () => {
  const api = await dashboard();
  click("Delete Event");
  const dialog = within(screen.getByRole("dialog", { name: "Delete Event" }));
  expect(dialog.getByText(event.name)).toBeVisible();
  expect(dialog.getByText(event.event_code)).toBeVisible();
  expect(api).toHaveBeenCalledTimes(3);
  let finish!: (response: Response) => void;
  api
    .mockReturnValueOnce(new Promise<Response>((resolve) => (finish = resolve)))
    .mockResolvedValueOnce(Response.json([]));
  click("Confirm deletion");
  click("Confirm deletion");
  await waitFor(() =>
    expect(dialog.getByRole("button", { name: "Close" })).toBeDisabled(),
  );
  expect(api.mock.lastCall?.[0]).toBe("/api/events/event");
  expect(api.mock.lastCall?.[1].method).toBe("DELETE");
  expect(screen.getByRole("table")).toHaveTextContent(event.name);
  finish(new Response(null, { status: 204 }));
  await screen.findByText("No upcoming events");
  expect(api).toHaveBeenCalledTimes(5);
});
it("keeps the row and explains the booking history conflict", async () => {
  const api = await dashboard();
  click("Delete Event");
  api.mockResolvedValueOnce(
    Response.json({ detail: "Conflict" }, { status: 409 }),
  );
  click("Confirm deletion");
  expect(await screen.findByRole("alert")).toHaveTextContent(
    /confirmed or cancelled/i,
  );
  expect(screen.getByRole("table")).toHaveTextContent(event.name);
});
it("refreshes stale data after a 404", async () => {
  const api = await dashboard();
  click("Delete Event");
  api
    .mockResolvedValueOnce(
      Response.json({ detail: "Event not found." }, { status: 404 }),
    )
    .mockResolvedValueOnce(Response.json([]));
  click("Confirm deletion");
  await screen.findByText(/no longer available/);
  await screen.findByText("No upcoming events");
});
it("clears admin access on server denial and explains why sign-in is required", async () => {
  const api = await dashboard();
  click("Delete Event");
  api.mockResolvedValueOnce(
    Response.json({ detail: "Forbidden" }, { status: 403 }),
  );
  click("Confirm deletion");
  await screen.findByText(/administrator access changed/i);
  expect(screen.queryByText("Administration")).toBeNull();
  expect(screen.getByRole("button", { name: "Sign in" })).toBeVisible();
});
