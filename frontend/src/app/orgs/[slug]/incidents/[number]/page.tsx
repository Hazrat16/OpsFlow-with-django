import type { Metadata } from "next";
import Link from "next/link";

import { SeverityBadge, StatusBadge } from "@/components/incidents/badges";
import { LocalTime } from "@/components/ui/local-time";
import { Card, CardHeader } from "@/components/ui/misc";
import { api, read } from "@/lib/api/server";
import { listMembers } from "@/lib/data";
import { displayName } from "@/lib/people";
import { atLeast } from "@/lib/roles";
import { getMembership } from "@/lib/session";

import { Activity } from "./activity";
import { AssignForm, CommentForm, EditIncident, TransitionButtons } from "./incident-controls";

export async function generateMetadata({ params }: PageProps<"/orgs/[slug]/incidents/[number]">): Promise<Metadata> {
  const { number } = await params;
  return { title: `Incident #${number}` };
}

export default async function IncidentPage({ params }: PageProps<"/orgs/[slug]/incidents/[number]">) {
  const { slug, number: raw } = await params;
  const number = Number(raw);
  const client = await api();
  const path = { org_slug: slug, number };
  const childPath = { org_slug: slug, incident_number: number };
  const [membership, members, incident, timeline, comments] = await Promise.all([
    getMembership(slug),
    listMembers(slug),
    read(client.GET("/api/v1/orgs/{org_slug}/incidents/{number}/", { params: { path } })),
    read(
      client.GET("/api/v1/orgs/{org_slug}/incidents/{incident_number}/timeline/", {
        params: { path: childPath, query: { page_size: 100, ordering: "created_at" } },
      }),
    ),
    read(
      client.GET("/api/v1/orgs/{org_slug}/incidents/{incident_number}/comments/", {
        params: { path: childPath, query: { page_size: 100 } },
      }),
    ),
  ]);
  const canAct = atLeast(membership.role, "responder");
  const responders = members
    .filter((m) => m.role !== "viewer")
    .map((m) => ({ id: m.user.id, name: displayName(m.user) }));
  const names = Object.fromEntries(members.map((m) => [m.user.id, displayName(m.user)]));

  return (
    <>
      <nav className="mb-2 text-sm">
        <Link href={`/orgs/${slug}/incidents`} className="text-slate-500 hover:text-slate-900">
          ← Incidents
        </Link>
      </nav>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-xl font-semibold text-slate-900">
            <span className="font-mono text-slate-400">#{incident.number}</span> {incident.title}
          </h1>
          <div className="mt-2 flex items-center gap-2">
            <StatusBadge status={incident.status} />
            <SeverityBadge severity={incident.severity} />
            <span className="text-sm text-slate-600">on {incident.service.name}</span>
          </div>
        </div>
        {canAct ? <TransitionButtons slug={slug} number={number} status={incident.status} /> : null}
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_18rem]">
        <div className="space-y-6">
          <Card>
            <CardHeader
              title="Description"
              actions={
                canAct ? (
                  <EditIncident
                    slug={slug}
                    number={number}
                    initial={{ title: incident.title, description: incident.description, severity: incident.severity }}
                  />
                ) : null
              }
            />
            <p className="px-4 py-3 text-sm whitespace-pre-wrap text-slate-700">
              {incident.description || <span className="text-slate-400">No description.</span>}
            </p>
          </Card>
          <Card>
            <CardHeader title="Activity" />
            <Activity events={timeline.results} comments={comments.results} names={names} truncated={Boolean(timeline.next)} />
            {canAct ? (
              <div className="border-t border-slate-200 p-4">
                <CommentForm slug={slug} number={number} />
              </div>
            ) : null}
          </Card>
        </div>
        <Card className="h-fit">
          <dl className="divide-y divide-slate-100 text-sm">
            <Row label="Assignee">
              {canAct ? (
                <AssignForm slug={slug} number={number} current={incident.assignee?.id ?? ""} responders={responders} />
              ) : (
                displayName(incident.assignee)
              )}
            </Row>
            <Row label="Triggered">
              <LocalTime iso={incident.triggered_at} />
            </Row>
            <Row label="Acknowledged">
              <LocalTime iso={incident.acknowledged_at} />
            </Row>
            <Row label="Resolved">
              <LocalTime iso={incident.resolved_at} />
            </Row>
            <Row label="Reported by">{displayName(incident.created_by)}</Row>
          </dl>
        </Card>
      </div>
    </>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="px-4 py-3">
      <dt className="text-xs font-medium text-slate-500">{label}</dt>
      <dd className="mt-1 text-slate-900">{children}</dd>
    </div>
  );
}
