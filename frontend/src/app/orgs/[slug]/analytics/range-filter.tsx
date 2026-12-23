"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect } from "react";

export const RANGES = { "7": "Last 7 days", "30": "Last 30 days", "90": "Last 90 days" } as const;

// Daily buckets follow the viewer's time zone, which only the browser
// knows: put it in the URL once, so the server asks Django for it.
export function RangeFilter({ days }: { days: string }) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();

  useEffect(() => {
    if (!params.get("tz")) {
      const next = new URLSearchParams(params);
      next.set("tz", Intl.DateTimeFormat().resolvedOptions().timeZone);
      router.replace(`${pathname}?${next}`);
    }
  }, [params, pathname, router]);

  return (
    <label className="flex items-center gap-2 text-sm text-slate-600">
      Range
      <select
        value={days}
        onChange={(e) => {
          const next = new URLSearchParams(params);
          next.set("days", e.target.value);
          router.push(`${pathname}?${next}`);
        }}
        className="rounded-md border-0 bg-white py-1.5 pr-8 pl-3 text-sm ring-1 ring-slate-300 ring-inset"
      >
        {Object.entries(RANGES).map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
    </label>
  );
}
