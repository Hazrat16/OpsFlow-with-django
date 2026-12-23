import type { IncidentStatus, Severity } from "@/lib/api/types";
import { cn } from "@/lib/cn";

const badge = "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset";

const severityStyle: Record<Severity, string> = {
  sev1: "bg-red-50 text-red-800 ring-red-300",
  sev2: "bg-orange-50 text-orange-800 ring-orange-300",
  sev3: "bg-amber-50 text-amber-800 ring-amber-300",
  sev4: "bg-slate-50 text-slate-700 ring-slate-300",
};

const statusStyle: Record<IncidentStatus, string> = {
  triggered: "bg-red-600 text-white ring-red-600",
  acknowledged: "bg-amber-100 text-amber-900 ring-amber-300",
  resolved: "bg-emerald-50 text-emerald-800 ring-emerald-300",
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  return <span className={cn(badge, severityStyle[severity])}>{severity.toUpperCase()}</span>;
}

export function StatusBadge({ status }: { status: IncidentStatus }) {
  return <span className={cn(badge, statusStyle[status], "capitalize")}>{status}</span>;
}
