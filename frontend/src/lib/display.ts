import { useEffect, useState } from "react";

export function paise(value: string) {
  const [whole, fraction = ""] = value.split(".");
  return BigInt(whole) * 100n + BigInt(fraction.padEnd(2, "0"));
}
export function inr(value: string, count = 1) {
  const amount = paise(value) * BigInt(count);
  return (
    "₹" +
    (amount / 100n).toLocaleString("en-IN") +
    "." +
    (amount % 100n).toString().padStart(2, "0")
  );
}
export function localTime(value: string) {
  return new Date(value).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short",
  });
}
export function useNow(starts: string[]) {
  const [now, setNow] = useState(Date.now);
  const next = starts.reduce((nearest, start) => {
    const time = Date.parse(start);
    return time > now ? Math.min(nearest, time) : nearest;
  }, Infinity);
  useEffect(() => {
    const update = () => setNow(Date.now());
    const timer = window.setTimeout(
      update,
      Math.min(86400000, Math.max(0, next - Date.now())),
    );
    window.addEventListener("visibilitychange", update);
    window.addEventListener("focus", update);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("visibilitychange", update);
      window.removeEventListener("focus", update);
    };
  }, [next, now]);
  return now;
}
