import { Navigate, NavLink, Route, Routes, useLocation } from "react-router";
import { LogOut } from "lucide-react";
import { Brand } from "./components/Brand";
import { Events } from "./features/events/Events";
import { MyBookings } from "./features/bookings/MyBookings";
import { AuthProvider, useAuth } from "./features/auth/AuthProvider";
import { AuthPage } from "./features/auth/AuthPage";

function ApplicationRoutes() {
  const { session, logout } = useAuth();
  const { pathname } = useLocation();
  if (!session)
    return (
      <Routes>
        <Route path="/login" element={<AuthPage key="login" />} />
        <Route
          path="/register"
          element={<AuthPage key="register" register />}
        />
        <Route path="*" element={<Navigate replace to="/login" />} />
      </Routes>
    );
  const { account } = session;
  const admin = account.role === "admin";
  if (
    !["/account", "/events", "/bookings"].includes(pathname) &&
    !(admin && pathname === "/admin")
  ) {
    return <Navigate replace to="/account" />;
  }
  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-5 px-6 py-5">
          <Brand />
          <nav className="customer-nav" aria-label="Main">
            <NavLink to="/events">Discover Events</NavLink>
            <NavLink to="/bookings">My Bookings</NavLink>
            <NavLink to="/account">My account</NavLink>
            {admin && <NavLink to="/admin">Administration</NavLink>}
          </nav>
          <button className="flex items-center gap-2 min-h-11" onClick={logout}>
            <LogOut size={18} />
            Sign out
          </button>
        </div>
      </header>
      {pathname === "/events" ? (
        <Events />
      ) : pathname === "/bookings" ? (
        <MyBookings />
      ) : (
        <main className="mx-auto max-w-2xl px-5 py-14">
          <h1>
            {pathname === "/admin" ? "Administrator access" : "My account"}
          </h1>
          <dl className="mt-7 grid gap-6 rounded-2xl border border-slate-200 bg-white p-7 wrap-anywhere">
            <div>
              <dt>Email address</dt>
              <dd>{account.email}</dd>
            </div>
            <div>
              <dt>Account type</dt>
              <dd>{admin ? "Administrator" : "Customer"}</dd>
            </div>
            <div>
              <dt>Account ID</dt>
              <dd>{account.id}</dd>
            </div>
          </dl>
          <p className="mt-5 text-sm text-slate-600">
            Your session lasts 15 minutes. Refreshing the page signs you out.
          </p>
        </main>
      )}
    </div>
  );
}
export function App() {
  return (
    <AuthProvider>
      <ApplicationRoutes />
    </AuthProvider>
  );
}
