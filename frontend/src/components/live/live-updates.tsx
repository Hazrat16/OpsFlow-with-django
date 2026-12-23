"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { liveUrl } from "@/app/orgs/live-actions";
import { cn } from "@/lib/cn";
import { LiveConnection, type LiveStatus } from "@/lib/live/connection";

const LABEL: Record<LiveStatus, string> = {
  connecting: "Connecting…",
  live: "Live",
  offline: "Offline, retrying",
  revoked: "No access",
};

/** Keeps the current page in sync with the org's incident events. */
export function LiveUpdates({ slug }: { slug: string }) {
  const router = useRouter();
  const [status, setStatus] = useState<LiveStatus>("connecting");

  useEffect(() => {
    const live = new LiveConnection({
      getUrl: () => liveUrl(slug),
      openSocket: (url) => new WebSocket(url),
      onChange: () => router.refresh(),
      onStatus: setStatus,
    });
    live.start();
    const wake = () => document.visibilityState === "visible" && live.retryNow();
    window.addEventListener("online", wake);
    document.addEventListener("visibilitychange", wake);
    return () => {
      live.stop();
      window.removeEventListener("online", wake);
      document.removeEventListener("visibilitychange", wake);
    };
  }, [slug, router]);

  useEffect(() => {
    if (status === "revoked") router.push("/orgs");
  }, [status, router]);

  return (
    <p className="flex items-center gap-2 px-3 text-xs text-slate-500" role="status" aria-live="polite">
      <span
        aria-hidden="true"
        className={cn(
          "size-2 rounded-full",
          status === "live" ? "bg-emerald-500" : status === "connecting" ? "bg-amber-400" : "bg-slate-400",
        )}
      />
      {LABEL[status]}
    </p>
  );
}
