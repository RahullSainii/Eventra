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

export function createSession(token: string, onExpired: () => void) {
  const controller = new AbortController();
  const { signal } = controller;
  function close() {
    controller.abort();
  }
  function expire() {
    if (signal.aborted) return;
    close();
    onExpired();
  }
  async function get<T>(
    path: `/api/${string}`,
    querySignal?: AbortSignal,
  ): Promise<T> {
    signal.throwIfAborted();
    try {
      const result = await request<T>(path, {
        signal: querySignal ? AbortSignal.any([signal, querySignal]) : signal,
        headers: { Authorization: "Bearer " + token },
      });
      signal.throwIfAborted();
      return result;
    } catch (error) {
      signal.throwIfAborted();
      if (error instanceof ApiError && error.status === 401) expire();
      throw error;
    }
  }
  return { get, close, expire };
}
