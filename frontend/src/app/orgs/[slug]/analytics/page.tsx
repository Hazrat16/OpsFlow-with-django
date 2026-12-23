import type { Metadata } from "next";

import { BarList } from "@/components/charts/bar-list";
import { ColumnChart } from "@/components/charts/column-chart";
import { Card, CardHeader, PageHeader } from "@/components/ui/misc";
import { api, read } from "@/lib/api/server";
import { SEVERITIES } from "@/lib/api/types";
import { formatDuration } from "@/lib/format";
import { one } from "@/lib/search-params";

import { RANGES, RangeFilter } from "./range-filter";

export const metadata: Metadata = { title: "Analytics" };

export default async function AnalyticsPage({ params, searchParams }: PageProps<"/orgs/[slug]/analytics">) {
  const { slug } = await params;
  const sp = await searchParams;
  const days = one(sp.days) ?? "30";
  const range = days in RANGES ? Number(days) : 30;
  const tz = one(sp.tz) ?? "UTC";
  const until = new Date();
  const since = new Date(until.getTime() - range * 86_400_000);
  const summary = await read(
    (await api()).GET("/api/v1/orgs/{org_slug}/analytics/summary/", {
      params: {
        path: { org_slug: slug },
        query: { since: since.toISOString(), until: until.toISOString(), tz },
      },
    }),
  );
  const byStatus = summary.by_status as Record<string, number>;
  const bySeverity = summary.by_severity as Record<string, number>;
  const open = (byStatus.triggered ?? 0) + (byStatus.acknowledged ?? 0);
  const dayLabel = new Intl.DateTimeFormat("en", { month: "short", day: "numeric", timeZone: "UTC" });

  return (
    <>
      <PageHeader
        title="Analytics"
        description={`Incidents triggered in the range; days in ${tz}.`}
        actions={<RangeFilter days={String(range)} />}
      />
      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Incidents" value={String(summary.total)} />
        <Stat label="Still open" value={String(open)} />
        <Stat label="Mean time to acknowledge" value={formatDuration(summary.mtta_seconds)} />
        <Stat label="Mean time to resolve" value={formatDuration(summary.mttr_seconds)} />
      </div>
      <Card className="mb-6">
        <CardHeader title="Incidents per day" />
        <div className="p-4">
          <ColumnChart
            title="Incidents per day"
            unit="incidents"
            data={summary.daily.map((d) => ({
              key: d.date,
              label: dayLabel.format(new Date(`${d.date}T00:00:00Z`)),
              value: d.count,
            }))}
          />
        </div>
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="By service" />
          <BarList
            emptyText="No incidents in this range."
            rows={summary.by_service.map((s) => ({
              key: s.id,
              label: s.name,
              value: s.count,
              note: s.open ? `${s.open} open` : undefined,
            }))}
          />
        </Card>
        <Card>
          <CardHeader title="By severity" />
          <BarList
            emptyText="No incidents in this range."
            rows={SEVERITIES.map((s) => ({ key: s, label: s.toUpperCase(), value: bySeverity[s] ?? 0 }))}
          />
        </Card>
      </div>
    </>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <Card className="px-4 py-3">
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-slate-900 tabular-nums">{value}</p>
    </Card>
  );
}
