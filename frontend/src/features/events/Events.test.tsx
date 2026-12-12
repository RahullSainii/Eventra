import { screen, fireEvent, act } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { event, customer, click, change } from "../../test/customer";

async function discover() {
  const api = await customer();
  api.mockResolvedValueOnce(Response.json([event]));
  fireEvent.click(screen.getByRole("link", { name: "Discover Events" }));
  expect(screen.getByRole("status")).toHaveTextContent(/loading/i);
  await screen.findByText(event.name);
  return api;
}
it("renders the upcoming catalogue, applies all fields together and clears empty results", async () => {
  const api = await discover();
  expect(api.mock.calls[2][0]).toBe("/api/events");
  expect(screen.getByText(event.venue)).toBeVisible();
  expect(screen.getByText("₹12.35")).toBeVisible();
  change("Event name", "Summer");
  change("Venue", "Gard");
  change("Category", "Music");
  change("From (UTC)", "2030-02-01");
  change("To (UTC)", "2030-02-03");
  change("Min price", "0");
  change("Max price", "12.35");
  api.mockResolvedValueOnce(Response.json([]));
  click("Apply Filters");
  expect(await screen.findByText("No matching events")).toBeVisible();
  const url = new URL(api.mock.calls[3][0], "http://localhost");
  expect(url.pathname).toBe("/api/events/search");
  expect(Object.fromEntries(url.searchParams)).toEqual({
    name: "Summer",
    venue: "Gard",
    category: "Music",
    date_from: "2030-02-01",
    date_to: "2030-02-03",
    min_price: "0",
    max_price: "12.35",
  });
  api.mockResolvedValueOnce(Response.json([event]));
  click("Clear Filters");
  expect(await screen.findByText(event.name)).toBeVisible();
  expect(screen.getByLabelText("Venue")).toHaveValue("");
  expect(api.mock.calls.at(-1)?.[0]).toBe("/api/events");
});
it.each([
  ["From (UTC)", "To (UTC)", "2030-04-02", "2030-04-01", "date_from"],
  ["Min price", "Max price", "10.11", "10.10", "min_price"],
])("validates %s and allows one bound", async (from, to, high, low, key) => {
  const api = await discover();
  change(from, high);
  change(to, low);
  click("Apply Filters");
  expect(screen.getByRole("alert")).toBeVisible();
  expect(api).toHaveBeenCalledTimes(3);
  change(to, "");
  api.mockResolvedValueOnce(Response.json([]));
  click("Apply Filters");
  await screen.findByText("No matching events");
  expect(api.mock.calls[3][0]).toBe("/api/events/search?" + key + "=" + high);
});
it("disables sold out events and updates the start cutoff without navigation", async () => {
  const api = await customer();
  api.mockResolvedValueOnce(
    Response.json([
      { ...event, starts_at: new Date(Date.now() + 60000).toISOString() },
      { ...event, id: "sold", seats_available: 0 },
    ]),
  );
  fireEvent.click(screen.getByRole("link", { name: "Discover Events" }));
  expect(
    await screen.findByRole("button", { name: "Sold out" }),
  ).toBeDisabled();
  expect(screen.getByRole("button", { name: "Book tickets" })).toBeEnabled();
  vi.useFakeTimers();
  vi.setSystemTime(Date.now() + 61000);
  act(() => window.dispatchEvent(new Event("visibilitychange")));
  expect(screen.getByRole("button", { name: "Started" })).toBeDisabled();
});
