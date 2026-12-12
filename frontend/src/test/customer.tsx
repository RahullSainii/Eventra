import { render, screen, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { App } from "../App";

export const event = {
  id: "event",
  event_code: "EV",
  name: "Summer Stage",
  venue: "Garden",
  category: "Music",
  ticket_price: "12.35",
  seats_available: 3,
  starts_at: "2099-02-03T10:00:00Z",
};
export function change(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}
export function click(name: string) {
  fireEvent.click(screen.getByRole("button", { name }));
}
export async function customer(role: "user" | "admin" = "user") {
  const claims = btoa(
    JSON.stringify({ exp: Math.floor(Date.now() / 1000) + 900 }),
  );
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(
      Response.json({ access_token: "h." + claims + ".s" }),
    )
    .mockResolvedValueOnce(
      Response.json({ id: "user", role, email: "reader@example.com" }),
    );
  vi.stubGlobal("fetch", fetcher);
  render(
    <MemoryRouter initialEntries={["/login"]}>
      <App />
    </MemoryRouter>,
  );
  change("Email address", "reader@example.com");
  change("Password", "pass");
  click("Sign in");
  await screen.findByText("reader@example.com");
  return fetcher;
}
