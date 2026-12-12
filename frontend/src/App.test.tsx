import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, createMemoryRouter, RouterProvider } from "react-router";
import { expect, it, vi } from "vitest";
import { App } from "./App";

const email = "guest@example.com";
const password = "  open sesame  ";
const account = { id: "example", email, role: "user" };

function start(path = "/login") {
  const fetcher = vi.fn();
  vi.stubGlobal("fetch", fetcher);
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
  return fetcher;
}

function submit() {
  fireEvent.change(screen.getByLabelText("Email address"), {
    target: { value: email },
  });
  fireEvent.change(screen.getByLabelText("Password"), {
    target: { value: password },
  });
  fireEvent.click(
    screen.getByRole("button", { name: /^(Sign in|Create account)$/ }),
  );
}

function token() {
  const claims = btoa(
    JSON.stringify({ exp: Math.floor(Date.now() / 1000) + 900 }),
  );
  return "header." + claims + ".signature";
}

it.each(["/register", "/login"])("blocks invalid credentials on %s", (path) => {
  const fetcher = start(path);
  fireEvent.change(screen.getByLabelText("Email address"), {
    target: { value: "bad" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: /^(Sign in|Create account)$/ }),
  );
  expect(screen.getByText(/valid email/i)).toBeVisible();
  expect(screen.getByText("Password is required.")).toBeVisible();
  expect(fetcher).not.toHaveBeenCalled();
});

it("registers once, preserves password spaces and prefills only email", async () => {
  const fetcher = start("/register");
  fetcher.mockResolvedValueOnce(
    Response.json({ id: "example", email }, { status: 201 }),
  );
  submit();
  expect(
    await screen.findByRole("heading", { name: "Welcome back" }),
  ).toBeVisible();
  expect(screen.getByLabelText("Email address")).toHaveValue(email);
  expect(screen.getByLabelText("Password")).toHaveValue("");
  expect(fetcher).toHaveBeenCalledTimes(1);
  expect(fetcher.mock.calls[0][0]).toBe("/api/auth/register");
  expect(JSON.parse(fetcher.mock.calls[0][1].body)).toEqual({
    email,
    password,
  });
});

it.each([
  ["/register", 409, "Email is already registered."],
  ["/login", 401, "Invalid email or password."],
] as const)("keeps %s errors on the form", async (path, status, detail) => {
  const fetcher = start(path);
  fetcher.mockResolvedValueOnce(Response.json({ detail }, { status }));
  submit();
  expect(await screen.findByRole("alert")).toHaveTextContent(detail);
  expect(screen.getByLabelText("Email address")).toHaveValue(email);
});

it.each(["user", "admin"])(
  "resolves server role for %s before protected navigation and signs out",
  async (role) => {
    const user = userEvent.setup();
    const fetcher = start("/admin");
    const access_token = token();
    fetcher
      .mockResolvedValueOnce(
        Response.json({ access_token, token_type: "bearer" }),
      )
      .mockResolvedValueOnce(Response.json({ ...account, role }));
    submit();
    expect(await screen.findByText(email)).toBeVisible();
    expect(fetcher.mock.calls[0][0]).toBe("/api/auth/login");
    expect(JSON.parse(fetcher.mock.calls[0][1].body)).toEqual({
      email,
      password,
    });
    expect(fetcher.mock.calls[1][0]).toBe("/api/auth/me");
    expect(fetcher.mock.calls[1][1].headers.Authorization).toBe(
      "Bearer " + access_token,
    );
    const link = screen.queryByRole("link", { name: "Administration" });
    if (role === "admin") {
      expect(link).toBeVisible();
      fetcher.mockResolvedValueOnce(Response.json([]));
      await user.click(link!);
      expect(
        screen.getByRole("heading", { name: "Manage upcoming events" }),
      ).toBeVisible();
    } else {
      expect(link).toBeNull();
      expect(screen.getByRole("heading", { name: "My account" })).toBeVisible();
    }
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(screen.queryByText(email)).toBeNull();
    expect(screen.getByRole("heading", { name: "Welcome back" })).toBeVisible();
  },
);

it("expires the session at the token deadline", async () => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2030-01-01T00:00:00Z"));
  const fetcher = start();
  fetcher
    .mockResolvedValueOnce(Response.json({ access_token: token() }))
    .mockResolvedValueOnce(Response.json(account));
  await act(async () => {
    submit();
  });
  expect(screen.getByText(email)).toBeVisible();
  await act(async () => vi.advanceTimersByTimeAsync(900000).then(() => {}));
  expect(screen.getByText(/session expired/i)).toBeVisible();
  expect(screen.queryByText(email)).toBeNull();
});

it("discards a late login after leaving the form", async () => {
  const fetcher = start();
  let resolve!: (response: Response) => void;
  fetcher.mockReturnValueOnce(
    new Promise<Response>((done) => {
      resolve = done;
    }),
  );
  submit();
  expect(screen.getByRole("button", { name: /signing in/i })).toBeDisabled();
  fireEvent.click(screen.getByRole("link", { name: "Create account" }));
  await act(async () => resolve(Response.json({ access_token: token() })));
  expect(screen.getByRole("heading", { name: "Create account" })).toBeVisible();
  expect(fetcher).toHaveBeenCalledTimes(1);
});
it("redirects an authenticated customer navigating directly to administration without fetching events", async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ access_token: token() }))
    .mockResolvedValueOnce(Response.json(account));
  vi.stubGlobal("fetch", fetcher);
  const router = createMemoryRouter([{ path: "*", element: <App /> }], {
    initialEntries: ["/login"],
  });
  render(<RouterProvider router={router} />);
  submit();
  await screen.findByText(email);
  await act(async () => {
    await router.navigate("/admin");
  });
  expect(router.state.location.pathname).toBe("/account");
  expect(screen.getByRole("heading", { name: "My account" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Create Event" })).toBeNull();
  expect(fetcher).toHaveBeenCalledTimes(2);
});
