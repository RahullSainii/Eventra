import { it, expect, vi } from "vitest";
import { request } from "./client";

it("accepts an empty 204 without parsing JSON", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response(null, { status: 204 })),
  );
  await expect(
    request<void>("/api/events/id", { method: "DELETE" }),
  ).resolves.toBeUndefined();
});

it.each([
  [
    409,
    { detail: "Email is already registered." },
    "Email is already registered.",
  ],
  [
    422,
    {
      detail: [
        {
          loc: ["body", "email"],
          type: "missing",
          msg: "Field required",
          input: "private",
        },
      ],
    },
    "email: Field required",
  ],
])("reports a safe message for %i", async (status, body, message) => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(Response.json(body, { status })),
  );
  await expect(request("/api/auth/register")).rejects.toMatchObject({
    status,
    message,
  });
});

it("ends a session only once for simultaneous unauthorized responses", async () => {
  const fetcher = vi.fn(async () =>
    Response.json({ detail: "Invalid access token." }, { status: 401 }),
  );
  vi.stubGlobal("fetch", fetcher);
  const expired = vi.fn();
  const { createSession } = await import("./client");
  const session = createSession("sample", expired);
  await Promise.allSettled([
    session.get("/api/auth/me"),
    session.get("/api/auth/me"),
  ]);
  expect(fetcher).toHaveBeenCalledTimes(2);
  expect(expired).toHaveBeenCalledTimes(1);
});

it("isolates a late unauthorized response after logout", async () => {
  let resolve!: (value: Response) => void;
  const pendingResponse = new Promise<Response>((done) => {
    resolve = done;
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(() => pendingResponse),
  );
  const expired = vi.fn();
  const { createSession } = await import("./client");
  const session = createSession("sample", expired);
  const pending = session.get("/api/auth/me");
  session.close();
  resolve(Response.json({ detail: "Invalid access token." }, { status: 401 }));
  await expect(pending).rejects.toMatchObject({ name: "AbortError" });
  expect(expired).not.toHaveBeenCalled();
});
