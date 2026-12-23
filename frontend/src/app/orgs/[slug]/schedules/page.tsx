import type { Metadata } from "next";
import Link from "next/link";

import { ButtonLink } from "@/components/ui/button";
import { LocalTime } from "@/components/ui/local-time";
import { Card, EmptyState, PageHeader } from "@/components/ui/misc";
import { api } from "@/lib/api/server";
import { listSchedules } from "@/lib/data";
import { displayName } from "@/lib/people";
import { atLeast } from "@/lib/roles";
import { getMembership } from "@/lib/session";

export const metadata: Metadata = { title: "Schedules" };

export default async function SchedulesPage({ params }: PageProps<"/orgs/[slug]/schedules">) {
  const { slug } = await params;
  const [membership, schedules] = await Promise.all([getMembership(slug), listSchedules(slug)]);
  const client = await api();
  const onCall = await Promise.all(
    schedules.map((s) =>
      client
        .GET("/api/v1/orgs/{org_slug}/schedules/{id}/on-call/", { params: { path: { org_slug: slug, id: s.id } } })
        .then((r) => r.data ?? null),
    ),
  );
  return (
    <>
      <PageHeader
        title="Schedules"
        description="Who is on call, in turn. Escalation policies can page whoever is on call now."
        actions={
          atLeast(membership.role, "admin") ? <ButtonLink href={`/orgs/${slug}/schedules/new`}>New schedule</ButtonLink> : null
        }
      />
      <Card>
        {schedules.length ? (
          <ul className="divide-y divide-slate-100">
            {schedules.map((s, i) => (
              <li key={s.id} className="flex items-center justify-between gap-4 px-4 py-3">
                <div>
                  <Link href={`/orgs/${slug}/schedules/${s.id}`} className="font-medium text-slate-900 hover:text-indigo-700">
                    {s.name}
                  </Link>
                  <p className="text-sm text-slate-600">
                    {s.rotation.length} in rotation · {s.timezone}
                  </p>
                </div>
                <div className="text-right text-sm">
                  <p className="font-medium text-slate-900">{onCall[i]?.user ? displayName(onCall[i]?.user) : "Nobody"}</p>
                  {onCall[i]?.end ? (
                    <p className="text-slate-500">
                      until <LocalTime iso={onCall[i]?.end} />
                      {onCall[i]?.source === "override" ? " (override)" : null}
                    </p>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState title="No schedules yet." />
        )}
      </Card>
    </>
  );
}
