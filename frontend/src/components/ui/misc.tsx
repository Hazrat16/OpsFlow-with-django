import Link from "next/link";
import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
      <div className="min-w-0">
        <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
        {description ? <p className="mt-1 text-sm text-slate-600">{description}</p> : null}
      </div>
      {actions ? <div className="flex shrink-0 gap-2">{actions}</div> : null}
    </div>
  );
}

export function Card({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <section className={cn("rounded-lg bg-white shadow-xs ring-1 ring-slate-200", className)}>
      {children}
    </section>
  );
}

export function CardHeader({ title, actions }: { title: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
      <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
      {actions}
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="px-6 py-12 text-center">
      <p className="text-sm font-medium text-slate-900">{title}</p>
      {children ? <div className="mt-1 text-sm text-slate-600">{children}</div> : null}
    </div>
  );
}

/** Cursor pagination (Django gives absolute next/previous URLs). */
export function Pager({
  basePath,
  params,
  next,
  previous,
}: {
  basePath: string;
  params: Record<string, string | undefined>;
  next?: string | null;
  previous?: string | null;
}) {
  const href = (apiUrl: string | null | undefined) => {
    if (!apiUrl) return null;
    const cursor = new URL(apiUrl).searchParams.get("cursor");
    const query = new URLSearchParams(
      Object.entries({ ...params, cursor: cursor ?? undefined }).filter(
        (e): e is [string, string] => Boolean(e[1]),
      ),
    );
    return `${basePath}?${query}`;
  };
  const prev = href(previous);
  const nxt = href(next);
  if (!prev && !nxt) return null;
  const link = "rounded-md px-3 py-1.5 text-sm font-medium ring-1 ring-slate-300 ring-inset";
  return (
    <nav aria-label="Pagination" className="flex justify-between border-t border-slate-200 px-4 py-3">
      {prev ? (
        <Link href={prev} className={cn(link, "bg-white hover:bg-slate-50")}>
          ← Newer
        </Link>
      ) : (
        <span />
      )}
      {nxt ? (
        <Link href={nxt} className={cn(link, "bg-white hover:bg-slate-50")}>
          Older →
        </Link>
      ) : null}
    </nav>
  );
}
