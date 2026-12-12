import { screen, fireEvent, within, waitFor } from "@testing-library/react";
import { expect, it } from "vitest";
import userEvent from "@testing-library/user-event";
import { event, customer, click, change } from "../../test/customer";
import { inr } from "../../lib/display";
const entry = {
  event,
  id: "ref-1",
  status: "confirmed",
  tickets: 2,
  total_price: "29.95",
  booked_at: "2025-01-01T10:00:00Z",
};

it("returns keyboard focus to the trigger when the native dialog is dismissed", async () => {
  const user = userEvent.setup();
  const api = await customer();
  api.mockResolvedValueOnce(Response.json([event]));
  await user.click(screen.getByRole("link", { name: "Discover Events" }));
  const trigger = await screen.findByRole("button", { name: "Book tickets" });
  trigger.focus();
  await user.keyboard("{Enter}");
  const dialog = screen.getByRole("dialog");
  within(dialog).getByRole("button", { name: "Close" }).focus();
  fireEvent(dialog, new Event("cancel", { cancelable: true }));
  expect(trigger).toHaveFocus();
});

async function openBooking() {
  const api = await customer();
  api.mockResolvedValueOnce(Response.json([event]));
  fireEvent.click(screen.getByRole("link", { name: "Discover Events" }));
  fireEvent.click(await screen.findByRole("button", { name: "Book tickets" }));
  return api;
}
async function history(rows: unknown[]) {
  const api = await customer();
  api.mockResolvedValueOnce(Response.json(rows));
  fireEvent.click(screen.getByRole("link", { name: "My Bookings" }));
  return api;
}
it("offers cancellation only before start for a confirmed booking and allows dismissal", async () => {
  const api = await history([
    entry,
    { ...entry, id: "cancelled", status: "cancelled" },
    {
      ...entry,
      id: "past",
      event: { ...event, starts_at: "2001-01-01T00:00:00Z" },
    },
  ]);
  fireEvent.click(
    await screen.findByRole("button", { name: "Cancel booking" }),
  );
  const dialog = screen.getByRole("dialog", { name: "Cancel booking?" });
  expect(dialog).toHaveTextContent(event.name);
  expect(dialog).toHaveTextContent("2 tickets");
  fireEvent(dialog, new Event("cancel", { cancelable: true }));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(api).toHaveBeenCalledTimes(3);
});

it("waits for confirmation, sends one cancellation and refreshes the original ticket", async () => {
  const api = await history([entry]);
  fireEvent.click(
    await screen.findByRole("button", { name: "Cancel booking" }),
  );
  let send!: (r: Response) => void;
  const cancelled = { ...entry, status: "cancelled" };
  api
    .mockReturnValueOnce(
      new Promise<Response>((done) => {
        send = done;
      }),
    )
    .mockResolvedValueOnce(Response.json([cancelled]));
  const button = screen.getByRole("button", { name: "Confirm cancellation" });
  fireEvent.click(button);
  fireEvent.click(button);
  await waitFor(() => expect(api).toHaveBeenCalledTimes(4));
  expect(api.mock.calls[3][0]).toBe("/api/bookings/ref-1/cancel");
  expect(api.mock.calls[3][1].method).toBe("POST");
  expect(screen.getByText("Confirmed")).toBeVisible();
  send(Response.json(cancelled));
  expect(await screen.findByText("Booking cancelled.")).toBeVisible();
  const ticket = within(screen.getByRole("article"));
  expect(await ticket.findByText("Cancelled")).toBeVisible();
  expect(ticket.getByText(entry.id)).toBeVisible();
  expect(ticket.getByText("₹29.95")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Cancel booking" })).toBeNull();
});

it.each([409, 403, 404, 503])(
  "reconciles cancellation after HTTP %i",
  async (status) => {
    const api = await history([entry]);
    fireEvent.click(
      await screen.findByRole("button", { name: "Cancel booking" }),
    );
    api
      .mockResolvedValueOnce(
        Response.json({ detail: "Booking unavailable." }, { status }),
      )
      .mockResolvedValueOnce(
        Response.json([{ ...entry, status: "cancelled" }]),
      );
    click("Confirm cancellation");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      status === 503 ? /verify/i : /Booking unavailable/,
    );
    expect(api.mock.calls.at(-1)?.[0]).toBe("/api/bookings/me");
    click("Close");
    expect(
      await within(screen.getByRole("article")).findByText("Cancelled"),
    ).toBeVisible();
  },
);

it("keeps paise through large totals", () => {
  expect(inr("9999999999.99", 2147483647)).toBe(
    "₹2,14,74,83,64,69,97,85,25,163.53",
  );
});
it("validates whole tickets, submits once and displays the server price", async () => {
  const api = await openBooking();
  const dialog = within(screen.getByRole("dialog"));
  for (const value of ["0", "4", "1.5", "-1", ""]) {
    change("Tickets", value);
    expect(
      dialog.getByRole("button", { name: "Confirm booking" }),
    ).toBeDisabled();
  }
  change("Tickets", "1");
  click("Increase quantity");
  expect(dialog.getByText("₹24.70")).toBeVisible();
  let send!: (r: Response) => void;
  api.mockReturnValueOnce(
    new Promise<Response>((done) => {
      send = done;
    }),
  );
  const submit = dialog.getByRole("button", { name: "Confirm booking" });
  fireEvent.click(submit);
  fireEvent.click(submit);
  await waitFor(() => expect(api).toHaveBeenCalledTimes(4));
  expect(api.mock.calls[3][0]).toBe("/api/events/event/book");
  expect(api.mock.calls[3][1]).toMatchObject({
    method: "POST",
    body: '{"tickets":2}',
  });
  api.mockResolvedValueOnce(Response.json([{ ...event, seats_available: 1 }]));
  send(Response.json(entry, { status: 201 }));
  expect(await dialog.findByText("₹29.95")).toBeVisible();
  expect(dialog.getByText(entry.id)).toBeVisible();
  expect(dialog.getByRole("link", { name: "My Bookings" })).toBeVisible();
  expect(await screen.findByText("1 seat available")).toBeInTheDocument();
});
it("refreshes inventory on booking conflict", async () => {
  const api = await openBooking();
  api
    .mockResolvedValueOnce(
      Response.json({ detail: "Not enough seats available." }, { status: 409 }),
    )
    .mockResolvedValueOnce(Response.json([{ ...event, seats_available: 0 }]));
  click("Confirm booking");
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Not enough seats",
  );
  expect(
    await screen.findByRole("button", { name: "Sold out" }),
  ).toBeDisabled();
});
it("directs uncertain customers to history without a retry", async () => {
  const api = await openBooking();
  api
    .mockRejectedValueOnce(new TypeError("network"))
    .mockResolvedValueOnce(Response.json([event]));
  click("Confirm booking");
  expect(await screen.findByRole("alert")).toHaveTextContent(
    /check my bookings/i,
  );
  expect(
    api.mock.calls.filter(([path]) => path.endsWith("/book")),
  ).toHaveLength(1);
});
it("filters historical tickets locally and retains the stored total", async () => {
  const api = await history([
    entry,
    {
      ...entry,
      id: "past",
      event: { ...event, starts_at: "2000-01-01T00:00:00Z" },
    },
    { ...entry, id: "old", status: "cancelled" },
  ]);
  await screen.findByText("past");
  click("Upcoming");
  expect(screen.getByText("₹29.95")).toBeVisible();
  expect(screen.getByText("ref-1")).toBeVisible();
  click("Past");
  expect(screen.getByText("past")).toBeVisible();
  expect(screen.queryByText("ref-1")).toBeNull();
  click("Cancelled");
  expect(screen.getByText("old")).toBeVisible();
  click("All");
  expect(screen.getAllByRole("article")).toHaveLength(3);
  expect(api).toHaveBeenCalledTimes(3);
});
it("offers discovery when history is empty", async () => {
  await history([]);
  expect(await screen.findByText("No bookings yet")).toBeVisible();
  expect(
    within(screen.getByRole("main")).getByRole("link", {
      name: "Discover Events",
    }),
  ).toBeVisible();
});
