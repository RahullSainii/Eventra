import { test, expect } from "@playwright/test";
import process from "node:process";

const button = (scope, name) =>
  scope.getByRole("button", { name, exact: true });
const nav = (page, name) =>
  page.getByRole("navigation").getByRole("link", { name, exact: true });
const dialog = (page) => page.getByRole("dialog");
const card = (page, name) =>
  page.getByRole("article").filter({ hasText: name });
const row = (page, name) => page.getByRole("row").filter({ hasText: name });

async function login(page, user) {
  const email = user + "@example.test";
  if (user !== "admin") {
    await page.goto("/register");
    await page.getByLabel("Email address").fill(email);
    await page
      .getByLabel("Password", { exact: true })
      .fill(process.env.E2E_PASSWORD);
    await button(page, "Create account").click();
    await expect(button(page, "Sign in")).toBeVisible();
  } else await page.goto("/login");
  await page.getByLabel("Email address").fill(email);
  await page
    .getByLabel("Password", { exact: true })
    .fill(process.env.E2E_PASSWORD);
  await button(page, "Sign in").click();
  await expect(page.getByText(email)).toBeVisible();
}
async function discover(page) {
  await nav(page, "Discover Events").click();
  await expect(card(page, "Bay Nights")).toBeVisible();
}
async function book(page, name, count = 1) {
  await button(card(page, name), "Book tickets").click();
  if (count === 2) await button(page, "Increase quantity").click();
  await button(page, "Confirm booking").click();
  await expect(dialog(page)).toHaveAccessibleName("Booking confirmed");
  await expect(
    dialog(page).getByText(count === 2 ? "₹246.90" : "₹123.45"),
  ).toBeVisible();
  await dialog(page).getByRole("link", { name: "My Bookings" }).click();
  await expect(card(page, name)).toContainText("Confirmed");
}
async function cancel(page, name) {
  await button(card(page, name), "Cancel booking").click();
  await button(dialog(page), "Confirm cancellation").click();
  await expect(card(page, name)).toContainText("Cancelled");
}
async function admin(page) {
  await login(page, "admin");
  await nav(page, "Administration").click();
  await expect(row(page, "Bay Nights")).toBeVisible();
}
async function save(page, label) {
  await button(dialog(page), label).click();
  await expect(dialog(page)).toHaveCount(0);
}
async function edit(page, name) {
  await button(row(page, name), "Edit Details").click();
  await dialog(page).getByLabel("Ticket price").fill("875.25");
  await dialog(page).getByLabel("Venue").fill("West Gallery");
  await save(page, "Save changes");
  await expect(row(page, name)).toContainText("West Gallery");
  await expect(row(page, name)).toContainText("₹875.25");
}

test("register, search, book two and restore inventory", async ({ page }) => {
  await login(page, "customer");
  await discover(page);
  await page.getByLabel("Event name").fill("bay");
  await button(page, "Apply Filters").click();
  await expect(page.getByRole("article")).toHaveCount(1);
  await expect(card(page, "Bay Nights")).toContainText("8 seats available");
  await book(page, "Bay Nights", 2);
  await discover(page);
  await expect(card(page, "Bay Nights")).toContainText("6 seats available");
  await nav(page, "My Bookings").click();
  await cancel(page, "Bay Nights");
  await discover(page);
  await expect(card(page, "Bay Nights")).toContainText("8 seats available");
});

test("create, edit, reopen and delete across two accounts", async ({
  page,
  browser,
}) => {
  const viewer = await browser.newPage();
  await login(viewer, "viewer");
  await admin(page);
  const name = "Morning Piano";
  await button(page, "Create Event").click();
  for (const [label, value] of Object.entries({
    "Event name": name,
    "Event code": "PIANO",
    Category: "Classical",
    Venue: "Hall",
    "Event date and time": "2099-03-01T10:30",
    "Ticket price": "800.00",
    "Initial available seats": "0",
  }))
    await dialog(page).getByLabel(label).fill(value);
  await save(page, "Save event");
  await expect(row(page, name)).toContainText("Sold out");
  await edit(page, name);
  await button(row(page, name), "Add Seats").click();
  await dialog(page).getByLabel("Seats to add").fill("12");
  await save(page, "Confirm addition");
  await expect(row(page, name).getByText("12", { exact: true })).toBeVisible();
  await discover(viewer);
  await expect(card(viewer, name)).toContainText("12 seats available");
  await button(row(page, name), "Delete Event").click();
  await save(page, "Confirm deletion");
  await expect(row(page, name)).toHaveCount(0);
  await nav(viewer, "My account").click();
  await discover(viewer);
  await expect(card(viewer, name)).toHaveCount(0);
});

test("price history and deletion protection before and after cancellation", async ({
  page,
  browser,
}) => {
  const staff = await browser.newPage();
  await login(page, "history");
  await discover(page);
  await book(page, "Jazz Garden", 2);
  await admin(staff);
  await edit(staff, "Jazz Garden");
  await nav(page, "My account").click();
  const refreshed = page.waitForResponse((r) =>
    r.url().endsWith("/api/bookings/me"),
  );
  await nav(page, "My Bookings").click();
  expect((await (await refreshed).json())[0].total_price).toBe("246.90");
  await expect(card(page, "Jazz Garden")).toContainText("₹246.90");
  for (const status of ["Confirmed", "Cancelled"]) {
    await expect(card(page, "Jazz Garden")).toContainText(status);
    await button(row(staff, "Jazz Garden"), "Delete Event").click();
    await button(dialog(staff), "Confirm deletion").click();
    await expect(dialog(staff).getByRole("alert")).toContainText(
      "confirmed or cancelled",
    );
    await button(dialog(staff), "Close").click();
    if (status === "Confirmed") await cancel(page, "Jazz Garden");
  }
});

test("a stale last-seat request recovers to sold out", async ({
  page,
  browser,
}) => {
  const other = await browser.newPage();
  await login(page, "first");
  await login(other, "second");
  for (const p of [page, other]) {
    await discover(p);
    await expect(card(p, "Last Light")).toContainText("1 seat available");
  }
  await button(card(other, "Last Light"), "Book tickets").click();
  await book(page, "Last Light");
  await button(other, "Confirm booking").click();
  await expect(dialog(other).getByRole("alert")).toContainText(
    "Not enough seats",
  );
  await button(dialog(other), "Close").click();
  await expect(button(card(other, "Last Light"), "Sold out")).toBeDisabled();
  await nav(other, "My Bookings").click();
  await expect(other.getByText("No bookings yet")).toBeVisible();
  await discover(page);
  await expect(button(card(page, "Last Light"), "Sold out")).toBeDisabled();
});

test("protected routes and account switching isolate history", async ({
  page,
}) => {
  for (const path of ["/events", "/bookings", "/admin"]) {
    await page.goto(path);
    await expect(page).toHaveURL(/\/login$/);
  }
  await login(page, "owner");
  await expect(nav(page, "Administration")).toHaveCount(0);
  await page.evaluate(() => {
    globalThis.history.pushState({}, "", "/admin");
    globalThis.dispatchEvent(new globalThis.PopStateEvent("popstate"));
  });
  await expect(page).toHaveURL(/\/account$/);
  await discover(page);
  await book(page, "Studio Art");
  await button(page, "Sign out").click();
  await expect(page).toHaveURL(/\/login$/);
  await page.getByRole("link", { name: "Create account" }).click();
  await page.getByLabel("Email address").fill("next@example.test");
  await page
    .getByLabel("Password", { exact: true })
    .fill(process.env.E2E_PASSWORD);
  await button(page, "Create account").click();
  await expect(button(page, "Sign in")).toBeVisible();
  await page
    .getByLabel("Password", { exact: true })
    .fill(process.env.E2E_PASSWORD);
  await button(page, "Sign in").click();
  await nav(page, "My Bookings").click();
  await expect(page.getByText("No bookings yet")).toBeVisible();
  await expect(card(page, "Studio Art")).toHaveCount(0);
});
