import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import {
  ArrowRight,
  Mail,
  LockKeyhole,
  Eye,
  EyeOff,
  LoaderCircle,
} from "lucide-react";
import { ApiError, request } from "../../api/client";
import type { Registered } from "../../api/contracts";
import { Brand } from "../../components/Brand";
import { useAuth } from "./AuthProvider";

export function AuthPage({ register = false }: { register?: boolean }) {
  const { login, expired } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const registeredEmail = location.state?.registeredEmail;
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [errors, setErrors] = useState({ email: "", password: "" });
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    const email = String(fields.get("email")).trim();
    const password = String(fields.get("password"));
    const emailInput = form.elements.namedItem("email") as HTMLInputElement;
    const invalid = {
      email:
        !email || emailInput.validity.typeMismatch
          ? "Enter a valid email address."
          : "",
      password: password.length === 0 ? "Password is required." : "",
    };
    setError("");
    setErrors(invalid);
    if (invalid.email || invalid.password) {
      form
        .querySelector<HTMLInputElement>(invalid.email ? "#email" : "#password")
        ?.focus();
      return;
    }
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    try {
      if (register) {
        const account = await request<Registered>("/api/auth/register", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, password }),
          signal: controller.signal,
        });
        controller.signal.throwIfAborted();
        navigate("/login", {
          replace: true,
          state: { registeredEmail: account.email },
        });
      } else {
        await login({ email, password }, controller.signal);
      }
    } catch (reason) {
      if (!controller.signal.aborted)
        setError(
          reason instanceof ApiError
            ? reason.message
            : "Could not connect to Eventra. Please try again.",
        );
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return (
    <main className="auth-layout">
      <section className="auth-content">
        <Brand />
        <div className="form-area">
          <h1>{register ? "Create account" : "Welcome back"}</h1>
          <p className="subtitle">
            {register
              ? "Join Eventra to book tickets and manage your plans."
              : "Sign in to book events and manage your tickets."}
          </p>
          {error ? (
            <p className="notice error" role="alert">
              {error}
            </p>
          ) : !register && registeredEmail ? (
            <p role="status" className="notice">
              Account created. Sign in to continue.
            </p>
          ) : !register && expired ? (
            <p role="status" className="notice">
              Your session expired. Please sign in again.
            </p>
          ) : null}
          <form noValidate onSubmit={submit} className="grid gap-5">
            <div>
              <label htmlFor="email">Email address</label>
              <div className="input-wrap">
                <Mail aria-hidden="true" />
                <input
                  required
                  id="email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  placeholder="you@example.com"
                  defaultValue={registeredEmail ?? ""}
                  aria-invalid={!!errors.email}
                  aria-describedby={errors.email ? "email-error" : undefined}
                />
              </div>
              {errors.email && (
                <p className="error" id="email-error">
                  {errors.email}
                </p>
              )}
            </div>
            <div>
              <label htmlFor="password">Password</label>
              <div className="input-wrap">
                <LockKeyhole aria-hidden="true" />
                <input
                  required
                  id="password"
                  name="password"
                  type={visible ? "text" : "password"}
                  autoComplete={register ? "new-password" : "current-password"}
                  placeholder={
                    register ? "Create a password" : "Enter your password"
                  }
                  aria-invalid={!!errors.password}
                  aria-describedby={
                    errors.password ? "password-error" : undefined
                  }
                />
                <button
                  type="button"
                  className="reveal"
                  aria-label={visible ? "Hide password" : "Show password"}
                  onClick={() => setVisible(!visible)}
                >
                  {visible ? <EyeOff /> : <Eye />}
                </button>
              </div>
              {errors.password && (
                <p className="error" id="password-error">
                  {errors.password}
                </p>
              )}
            </div>
            <button disabled={busy} className="primary" type="submit">
              {busy
                ? register
                  ? "Creating account…"
                  : "Signing in…"
                : register
                  ? "Create account"
                  : "Sign in"}
              {busy ? (
                <LoaderCircle
                  aria-hidden="true"
                  className="motion-safe:animate-spin"
                />
              ) : (
                <ArrowRight aria-hidden="true" />
              )}
            </button>
          </form>
          <p className="switch">
            {register ? "Already have an account?" : "New to Eventra?"}{" "}
            <Link to={register ? "/login" : "/register"}>
              {register ? "Sign in" : "Create account"}
            </Link>
          </p>
        </div>
        <p className="session-note">
          <LockKeyhole size={15} aria-hidden="true" />
          Refreshing this page signs you out.
        </p>
      </section>
      <div className="concert" aria-hidden="true">
        <div className="stub">
          <span className="barcode" />
        </div>
      </div>
    </main>
  );
}
