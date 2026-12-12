import {
  createContext,
  useContext,
  useState,
  useEffect,
  type ReactNode,
} from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createSession, request } from "../../api/client";
import type { Account, Credentials, LoginResult } from "../../api/contracts";

type Session = {
  account: Account;
  api: ReturnType<typeof createSession>;
  cache: QueryClient;
  expiresAt: number;
};
type Auth = {
  session: Session | null;
  expired: string;
  login: (credentials: Credentials, signal: AbortSignal) => Promise<void>;
  logout: () => void;
};
const AuthContext = createContext<Auth | null>(null);

export function useAuth() {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("Missing authentication provider");
  return auth;
}

// The browser uses exp only for scheduling. FastAPI verifies the token and role.
function deadline(token: string) {
  const payload = token.split(".")[1].replaceAll("-", "+").replaceAll("_", "/");
  const { exp } = JSON.parse(atob(payload));
  if (!Number.isFinite(exp)) throw new Error("Invalid expiration");
  return exp * 1000;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [expired, setExpired] = useState("");

  async function login(credentials: Credentials, signal: AbortSignal) {
    const { access_token } = await request<LoginResult>("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(credentials),
      signal,
    });
    signal.throwIfAborted();
    const expiresAt = deadline(access_token);
    const cache = new QueryClient({
      defaultOptions: {
        mutations: { retry: false },
        queries: { retry: false },
      },
    });
    const api = createSession(access_token, (message) => {
      cache.clear();
      setSession(null);
      setExpired(message ?? "Your session expired. Please sign in again.");
    });
    signal.addEventListener("abort", api.close, { once: true });
    try {
      const account = await api.get<Account>("/api/auth/me");
      signal.throwIfAborted();
      setExpired("");
      setSession({ api, account, expiresAt, cache });
    } finally {
      signal.removeEventListener("abort", api.close);
    }
  }

  function logout() {
    session?.api.close();
    session?.cache.clear();
    setSession(null);
    setExpired("");
  }

  const api = session?.api;
  const cache = session?.cache;
  const expiresAt = session?.expiresAt;
  useEffect(() => {
    if (!api || !cache || expiresAt === undefined) return;
    const timer = window.setTimeout(
      api.expire,
      Math.max(0, expiresAt - Date.now()),
    );
    const refresh = async () => {
      if (Date.now() >= expiresAt) return api.expire();
      try {
        const account = await api.get<Account>("/api/auth/me");
        setSession((current) =>
          current?.api === api && current.account.role !== account.role
            ? { ...current, account }
            : current,
        );
      } catch {
        // The session handles 401. A temporary connection failure can wait for the next focus.
      }
    };
    window.addEventListener("focus", refresh);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("focus", refresh);
      api.close();
      cache.clear();
    };
  }, [api, cache, expiresAt]);

  return (
    <AuthContext.Provider value={{ session, expired, login, logout }}>
      {session ? (
        <QueryClientProvider client={session.cache}>
          {children}
        </QueryClientProvider>
      ) : (
        children
      )}
    </AuthContext.Provider>
  );
}
