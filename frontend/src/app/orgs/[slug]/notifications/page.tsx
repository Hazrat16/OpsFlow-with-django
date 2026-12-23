import type { Metadata } from "next";
import Link from "next/link";

import { StatusBadge } from "@/components/incidents/badges";
import { LocalTime } from "@/components/ui/local-time";
import { Card, EmptyState, PageHeader, Pager } from "@/components/ui/misc";
import { api, read } from "@/lib/api/server";
import type { IncidentStatus } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { one } from "@/lib/search-params";

import { MarkAllRead, MarkRead } from "./inbox-controls";

export const metadata: Metadata = { title: "Inbox" };

export default async function InboxPage({ params, searchParams }: PageProps<"/orgs/[slug]/notifications">) {
  const { slug } = await params;
  const sp = await searchParams;
  const unreadOnly = one(sp.show) !== "all";
  const page = await read(
    (await api()).GET("/api/v1/orgs/{org_slug}/notifications/", {
      params: {
        path: { org_slug: slug },
        query: { ...(unreadOnly ? { unread: true } : {}), cursor: one(sp.cursor), page_size: 25 },
      },
    }),
  );
  const base = `/orgs/${slug}/notifications`;
  const tab = (active: boolean) =>
    cn("rounded-md px-3 py-1.5 text-sm font-medium", active ? "bg-slate-200 text-slate-900" : "text-slate-600 hover:bg-slate-100");
  return (
    <>
      <PageHeader title="Inbox" description="Pages sent to you." actions={unreadOnly && page.results.length ? <MarkAllRead slug={slug} /> : null} />
      <div className="mb-4 flex gap-2">
        <Link href={base} className={tab(unreadOnly)}>
          Unread
        </Link>
        <Link href={`${base}?show=all`} className={tab(!unreadOnly)}>
          All
        </Link>
      </div>
      <Card>
        {page.results.length ? (
          <ul className="divide-y divide-slate-100">
            {page.results.map((n) => (
              <li key={n.id} className={cn("flex items-center justify-between gap-4 px-4 py-3", !n.read_at && "bg-indigo-50/50")}>
                <div className="min-w-0">
                  <Link href={`/orgs/${slug}/incidents/${n.incident.number}`} className="font-medium text-slate-900 hover:text-indigo-700">
                    #{n.incident.number} {n.incident.title}
                  </Link>
                  <p className="text-sm text-slate-600">{n.message}</p>
                  <p className="mt-1 flex items-center gap-2 text-xs text-slate-500">
                    <StatusBadge status={n.incident.status as IncidentStatus} />
                    <LocalTime iso={n.created_at} mode="relative" />
                  </p>
                </div>
                {!n.read_at ? <MarkRead slug={slug} id={n.id} /> : null}
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState title={unreadOnly ? "Nothing unread." : "No notifications yet."} />
        )}
        <Pager basePath={base} params={{ show: unreadOnly ? undefined : "all" }} next={page.next} previous={page.previous} />
      </Card>
    </>
  );
}
