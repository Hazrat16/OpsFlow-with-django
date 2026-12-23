"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";

import type { OrgMembership } from "@/lib/api/types";
import { cn } from "@/lib/cn";

export function NavLink({ href, children, badge }: { href: string; children: string; badge?: number }) {
  const pathname = usePathname();
  const active = pathname === href || pathname.startsWith(`${href}/`);
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex items-center justify-between rounded-md px-3 py-2 text-sm font-medium",
        active ? "bg-indigo-50 text-indigo-800" : "text-slate-700 hover:bg-slate-100",
      )}
    >
      {children}
      {badge ? (
        <span className="rounded-full bg-indigo-600 px-1.5 py-0.5 text-xs text-white" aria-label={`${badge} unread`}>
          {badge > 99 ? "99+" : badge}
        </span>
      ) : null}
    </Link>
  );
}

export function OrgSwitcher({ current, orgs }: { current: string; orgs: OrgMembership[] }) {
  const router = useRouter();
  return (
    <label className="block">
      <span className="sr-only">Organization</span>
      <select
        value={current}
        onChange={(e) =>
          e.target.value === "__all"
            ? router.push("/orgs")
            : router.push(`/orgs/${e.target.value}/incidents`)
        }
        className="block w-full rounded-md border-0 bg-white px-3 py-2 text-sm font-semibold text-slate-900 ring-1 ring-slate-300 ring-inset"
      >
        {orgs.map((o) => (
          <option key={o.slug} value={o.slug}>
            {o.name}
          </option>
        ))}
        <option value="__all">All organizations…</option>
      </select>
    </label>
  );
}
