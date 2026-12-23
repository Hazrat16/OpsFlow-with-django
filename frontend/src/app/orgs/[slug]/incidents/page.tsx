import type { Metadata } from "next";
import Link from "next/link";

import { SeverityBadge, StatusBadge } from "@/components/incidents/badges";
import { ButtonLink } from "@/components/ui/button";
import { LocalTime } from "@/components/ui/local-time";
import { Card, EmptyState, PageHeader, Pager } from "@/components/ui/misc";
import { api, read } from "@/lib/api/server";
import { SEVERITIES, STATUSES, type IncidentStatus, type Severity } from "@/lib/api/types";
import { listServices } from "@/lib/data";
import { displayName } from "@/lib/people";
import { atLeast } from "@/lib/roles";
import { many, one } from "@/lib/search-params";
import { getMembership } from "@/lib/session";

export const metadata: Metadata = { title: "Incidents" };

const OPEN: IncidentStatus[] = ["triggered", "acknowledged"];

export default async function IncidentsPage({ params, searchParams }: PageProps<"/orgs/[slug]/incidents">) {
  const { slug } = await params;
  const sp = await searchParams;
  // No status in the URL means the default view: open incidents.
  const statusParam = many(sp.status);
  const status = (statusParam.length ? statusParam.filter((s) => s !== "all") : OPEN) as IncidentStatus[];
  const filters = {
    status,
    severity: many(sp.severity) as Severity[],
    service: one(sp.service),
    assignee: one(sp.assignee),
    search: one(sp.search),
    cursor: one(sp.cursor),
  };
  const [membership, services, page] = await Promise.all([
    getMembership(slug),
    listServices(slug),
    read(
      (await api()).GET("/api/v1/orgs/{org_slug}/incidents/", {
        params: {
          path: { org_slug: slug },
          query: { ...filters, page_size: 25 },
        },
      }),
    ),
  ]);
  const base = `/orgs/${slug}/incidents`;
  const statusValue = statusParam.length ? (statusParam.length === 1 ? statusParam[0] : "all") : "open";

  return (
    <>
      <PageHeader
        title="Incidents"
        actions={
          atLeast(membership.role, "responder") ? (
            <ButtonLink href={`${base}/new`}>New incident</ButtonLink>
          ) : null
        }
      />
      <form method="get" className="mb-4 flex flex-wrap items-end gap-3" role="search">
        <FilterSelect label="Status" name="status" defaultValue={statusValue === "open" ? "" : statusValue}>
          <option value="">Open</option>
          {STATUSES.map((s) => (
            <option key={s} value={s} className="capitalize">
              {s[0].toUpperCase() + s.slice(1)}
            </option>
          ))}
          <option value="all">All</option>
        </FilterSelect>
        <FilterSelect label="Severity" name="severity" defaultValue={filters.severity[0] ?? ""}>
          <option value="">Any</option>
          {SEVERITIES.map((s) => (
            <option key={s} value={s}>
              {s.toUpperCase()}
            </option>
          ))}
        </FilterSelect>
        <FilterSelect label="Service" name="service" defaultValue={filters.service ?? ""}>
          <option value="">Any</option>
          {services.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </FilterSelect>
        <FilterSelect label="Assignee" name="assignee" defaultValue={filters.assignee ?? ""}>
          <option value="">Anyone</option>
          <option value="me">Me</option>
          <option value="none">Unassigned</option>
        </FilterSelect>
        <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
          Search
          <input
            name="search"
            defaultValue={filters.search}
            placeholder="Title"
            className="h-[30px] rounded-md border-0 bg-white px-3 py-1.5 text-sm ring-1 ring-slate-300 ring-inset"
          />
        </label>
        <button className="h-[30px] rounded-md bg-white px-3 py-1.5 text-sm font-medium ring-1 ring-slate-300 ring-inset hover:bg-slate-50">
          Apply
        </button>
      </form>
      <Card>
        {page.results.length ? (
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs text-slate-500 uppercase">
              <tr>
                <th className="px-4 py-2 font-medium">#</th>
                <th className="px-4 py-2 font-medium">Title</th>
                <th className="px-4 py-2 font-medium">Service</th>
                <th className="px-4 py-2 font-medium">Severity</th>
                <th className="px-4 py-2 font-medium">Status</th>
                <th className="px-4 py-2 font-medium">Assignee</th>
                <th className="px-4 py-2 font-medium">Triggered</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {page.results.map((incident) => (
                <tr key={incident.id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5 font-mono text-slate-500">{incident.number}</td>
                  <td className="px-4 py-2.5">
                    <Link href={`${base}/${incident.number}`} className="font-medium text-slate-900 hover:text-indigo-700">
                      {incident.title}
                    </Link>
                  </td>
                  <td className="px-4 py-2.5 text-slate-600">{incident.service.name}</td>
                  <td className="px-4 py-2.5">
                    <SeverityBadge severity={incident.severity} />
                  </td>
                  <td className="px-4 py-2.5">
                    <StatusBadge status={incident.status} />
                  </td>
                  <td className="px-4 py-2.5 text-slate-600">{displayName(incident.assignee)}</td>
                  <td className="px-4 py-2.5 text-slate-600">
                    <LocalTime iso={incident.triggered_at} mode="relative" />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <EmptyState title="No incidents match.">
            {statusValue === "open" ? "Nothing is open right now." : "Try other filters."}
          </EmptyState>
        )}
        <Pager
          basePath={base}
          params={{
            status: statusParam.length ? statusValue : undefined,
            severity: filters.severity[0],
            service: filters.service,
            assignee: filters.assignee,
            search: filters.search,
          }}
          next={page.next}
          previous={page.previous}
        />
      </Card>
    </>
  );
}

function FilterSelect({
  label,
  name,
  defaultValue,
  children,
}: {
  label: string;
  name: string;
  defaultValue: string;
  children: React.ReactNode;
}) {
  return (
    <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">
      {label}
      <select
        name={name}
        defaultValue={defaultValue}
        className="h-[30px] rounded-md border-0 bg-white py-1.5 pr-8 pl-3 text-sm ring-1 ring-slate-300 ring-inset"
      >
        {children}
      </select>
    </label>
  );
}
