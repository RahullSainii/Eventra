export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

type ValidationIssue = { loc: (string | number)[]; msg: string };
async function errorMessage(response: Response) {
  const fallback = "Unable to complete your request. Please try again.";
  if (response.status >= 500) return fallback;
  const body = await response.json().catch(() => null);
  const detail: string | ValidationIssue[] | undefined = body?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail))
    return detail
      .map((issue) =>
        [issue.loc.slice(1).join("."), issue.msg].filter(Boolean).join(": "),
      )
      .join(". ");
  return fallback;
}

export async function request<T>(
  path: `/api/${string}`,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch(path, {
    ...options,
    cache: "no-store",
    redirect: "error",
  });
  if (!response.ok)
    throw new ApiError(response.status, await errorMessage(response));
  if (response.status === 204) return undefined as T;
  return response.json();
}

export function createSession(
  token: string,
  onExpired: (message?: string) => void,
) {
  const controller = new AbortController();
  const { signal } = controller;
  function close() {
    controller.abort();
  }
  function expire(message?: string) {
    if (signal.aborted) return;
    close();
    onExpired(message);
  }
  async function send<T>(
    path: `/api/${string}`,
    options: RequestInit,
    querySignal?: AbortSignal,
  ): Promise<T> {
    signal.throwIfAborted();
    try {
      const result = await request<T>(path, {
        ...options,
        signal: querySignal ? AbortSignal.any([signal, querySignal]) : signal,
        headers: { ...options.headers, Authorization: "Bearer " + token },
      });
      signal.throwIfAborted();
      return result;
    } catch (error) {
      signal.throwIfAborted();
      if (error instanceof ApiError && error.status === 401) expire();
      throw error;
    }
  }
  function get<T>(path: `/api/${string}`, querySignal?: AbortSignal) {
    return send<T>(path, {}, querySignal);
  }
  function write<T>(
    method: "POST" | "PUT" | "DELETE",
    path: `/api/${string}`,
    body?: unknown,
  ) {
    return send<T>(path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: JSON.stringify(body),
    });
  }
  return {
    get,
    close,
    expire,
    post: <T>(path: `/api/${string}`, body?: unknown) =>
      write<T>("POST", path, body),
    delete: (path: `/api/${string}`) => write<void>("DELETE", path),
    put: <T>(path: `/api/${string}`, body: unknown) =>
      write<T>("PUT", path, body),
  };
}
