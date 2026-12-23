// A name, a bar and its number per row: compares magnitudes across named
// things (services, severities). One hue; the label carries the identity.

const HUE = "#2370cd";

export function BarList({
  rows,
  emptyText,
}: {
  rows: { key: string; label: React.ReactNode; value: number; note?: string }[];
  emptyText: string;
}) {
  if (!rows.length || rows.every((r) => r.value === 0)) {
    return <p className="px-4 py-6 text-center text-sm text-slate-500">{emptyText}</p>;
  }
  const max = Math.max(...rows.map((r) => r.value));
  return (
    <ul className="space-y-3 px-4 py-4">
      {rows.map((row) => (
        <li key={row.key} className="grid grid-cols-[8rem_1fr_auto] items-center gap-3 text-sm">
          <span className="truncate text-slate-700">{row.label}</span>
          <svg className="h-3 w-full" viewBox="0 0 100 12" preserveAspectRatio="none" aria-hidden="true">
            {row.value > 0 ? (
              <rect x="0" y="0" height="12" width={Math.max(1, (row.value / max) * 100)} rx="2" fill={HUE} />
            ) : null}
          </svg>
          <span className="text-right text-slate-900 tabular-nums">
            {row.value}
            {row.note ? <span className="ml-1 text-xs text-slate-500">{row.note}</span> : null}
          </span>
        </li>
      ))}
    </ul>
  );
}
