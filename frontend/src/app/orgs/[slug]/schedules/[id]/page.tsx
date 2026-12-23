import type { Metadata } from "next";
import Link from "next/link";

import { LocalTime } from "@/components/ui/local-time";
import { Card, CardHeader, EmptyState, PageHeader } from "@/components/ui/misc";
import { api, read } from "@/lib/api/server";
import type { OnCall } from "@/lib/api/types";
import { listMembers } from "@/lib/data";
import { displayName } from "@/lib/people";
import { atLeast } from "@/lib/roles";
import { getMembership } from "@/lib/session";
import { timeZones } from "@/lib/zones";

import { OverrideForm, RemoveOverride } from "../overrides";
import { DeleteSchedule, ScheduleForm } from "../schedule-form";

export const metadata: Metadata = { title: "Schedule" };

export default async function SchedulePage({ params }: PageProps<"/orgs/[slug]/schedules/[id]">) {
  const { slug, id } = await params;
  const client = await api();
  const path = { org_slug: slug, id };
  const [membership, members, schedule, overrides] = await Promise.all([
    getMembership(slug),
    listMembers(slug),
    read(client.GET("/api/v1/orgs/{org_slug}/schedules/{id}/", { params: { path } })),
    read(
      client.GET("/api/v1/orgs/{org_slug}/schedules/{schedule_pk}/overrides/", {
        params: { path: { org_slug: slug, schedule_pk: id }, query: { page_size: 100 } },
      }),
    ),
  ]);
  // Now and the next shifts: ask "who is on call at <end of the last one>".
  const shifts: OnCall[] = [];
  let at: string | undefined;
  for (let i = 0; i < 4; i++) {
    const shift = await read(
      client.GET("/api/v1/orgs/{org_slug}/schedules/{id}/on-call/", { params: { path, query: at ? { at } : {} } }),
    );
    shifts.push(shift);
    if (!shift.end) break;
    at = shift.end;
  }
  const isAdmin = atLeast(membership.role, "admin");
  const people = members.filter((m) => m.role !== "viewer").map((m) => ({ id: m.user.id, name: displayName(m.user) }));

  return (
    <>
      <nav className="mb-2 text-sm">
        <Link href={`/orgs/${slug}/schedules`} className="text-slate-500 hover:text-slate-900">
          ← Schedules
        </Link>
      </nav>
      <PageHeader title={schedule.name} description={`${schedule.timezone} · handoff ${schedule.handoff_time?.slice(0, 5)} every ${schedule.shift_days} day(s)`} />
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-6">
          <Card>
            <CardHeader title="On call" />
            <ol className="divide-y divide-slate-100">
              {shifts.map((s, i) => (
                <li key={s.at} className="flex items-center justify-between px-4 py-3 text-sm">
                  <span className={i === 0 ? "font-semibold text-slate-900" : "text-slate-700"}>
                    {i === 0 ? "Now: " : ""}
                    {s.user ? displayName(s.user) : "Nobody"}
                    {s.source === "override" ? <span className="ml-1 text-xs text-amber-700">(override)</span> : null}
                  </span>
                  <span className="text-slate-500">
                    {s.end ? (
                      <>
                        until <LocalTime iso={s.end} />
                      </>
                    ) : null}
                  </span>
                </li>
              ))}
            </ol>
          </Card>
          <Card>
            <CardHeader title="Overrides" />
            {overrides.results.length ? (
              <ul className="divide-y divide-slate-100">
                {overrides.results.map((o) => (
                  <li key={o.id} className="flex items-center justify-between gap-2 px-4 py-3 text-sm">
                    <span>
                      <span className="font-medium">{displayName(o.user)}</span>{" "}
                      <span className="text-slate-600">
                        <LocalTime iso={o.start} /> → <LocalTime iso={o.end} />
                      </span>
                    </span>
                    {isAdmin ? <RemoveOverride slug={slug} scheduleId={id} id={o.id} /> : null}
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState title="No overrides." />
            )}
            {isAdmin && people.length ? (
              <div className="border-t border-slate-200 p-4">
                <OverrideForm slug={slug} scheduleId={id} people={people} />
              </div>
            ) : null}
          </Card>
        </div>
        {isAdmin ? (
          <div className="space-y-6">
            <Card className="p-5">
              <ScheduleForm
                slug={slug}
                people={people}
                zones={timeZones()}
                initial={{
                  id: schedule.id,
                  name: schedule.name,
                  timezone: schedule.timezone,
                  rotation_start: schedule.rotation_start,
                  handoff_time: schedule.handoff_time ?? "09:00",
                  shift_days: schedule.shift_days ?? 7,
                  rotation: schedule.rotation.map((u) => u.id),
                }}
              />
            </Card>
            <Card>
              <CardHeader title="Danger zone" />
              <div className="p-4">
                <DeleteSchedule slug={slug} id={id} />
              </div>
            </Card>
          </div>
        ) : (
          <Card>
            <CardHeader title="Rotation" />
            <ol className="list-decimal py-3 pr-4 pl-10 text-sm">
              {schedule.rotation.map((u) => (
                <li key={u.id}>{displayName(u)}</li>
              ))}
            </ol>
          </Card>
        )}
      </div>
    </>
  );
}
