"use client";

import { useSyncExternalStore } from "react";

// Times are rendered in the viewer's time zone, which only the browser knows.
// The server renders UTC; the browser swaps in local time after hydration.
const subscribe = () => () => {};

export function LocalTime({
  iso,
  mode = "datetime",
}: {
  iso: string | null | undefined;
  mode?: "datetime" | "relative" | "date";
}) {
  const isClient = useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
  if (!iso) return <span className="text-slate-400">—</span>;
  const date = new Date(iso);
  const absolute = isClient
    ? date.toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: mode === "date" ? undefined : "short",
      })
    : `${date.toISOString().slice(0, 16).replace("T", " ")} UTC`;
  const text = mode === "relative" && isClient ? relative(date) : absolute;
  return (
    <time dateTime={iso} title={absolute}>
      {text}
    </time>
  );
}

export function relative(date: Date, now = Date.now()) {
  const seconds = Math.round((date.getTime() - now) / 1000);
  const units: [Intl.RelativeTimeFormatUnit, number][] = [
    ["day", 86400],
    ["hour", 3600],
    ["minute", 60],
  ];
  const fmt = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
  for (const [unit, size] of units) {
    if (Math.abs(seconds) >= size) return fmt.format(Math.round(seconds / size), unit);
  }
  return fmt.format(seconds, "second");
}
