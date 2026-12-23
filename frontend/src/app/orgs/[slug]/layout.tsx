import { Suspense } from "react";

import { LiveUpdates } from "@/components/live/live-updates";
import { NavLink, OrgSwitcher } from "@/components/shell/nav";
import { UserMenu } from "@/components/shell/user-menu";
import { api } from "@/lib/api/server";
import { atLeast } from "@/lib/roles";
import { getMe, getMembership } from "@/lib/session";

// Layouts don't re-render on every navigation, so nothing here is a security
// check: each page's data comes from Django, which checks every request.

export default async function OrgLayout({ children, params }: LayoutProps<"/orgs/[slug]">) {
  const { slug } = await params;
  const [me, membership] = await Promise.all([getMe(), getMembership(slug)]);
  const base = `/orgs/${slug}`;
  return (
    <div className="flex min-h-screen">
      <aside className="flex w-60 shrink-0 flex-col gap-6 border-r border-slate-200 bg-white px-3 py-4">
        <p className="px-3 text-lg font-bold tracking-tight text-indigo-700">OpsFlow</p>
        <OrgSwitcher current={slug} orgs={me.organizations} />
        <LiveUpdates slug={slug} />
        <nav className="flex flex-col gap-1" aria-label="Main">
          <NavLink href={`${base}/incidents`}>Incidents</NavLink>
          <Suspense fallback={<NavLink href={`${base}/notifications`}>Inbox</NavLink>}>
            <InboxLink base={base} slug={slug} />
          </Suspense>
          <NavLink href={`${base}/services`}>Services</NavLink>
          <NavLink href={`${base}/schedules`}>Schedules</NavLink>
          <NavLink href={`${base}/escalation-policies`}>Escalation policies</NavLink>
          <NavLink href={`${base}/analytics`}>Analytics</NavLink>
          <NavLink href={`${base}/members`}>{atLeast(membership.role, "admin") ? "Members & invites" : "Members"}</NavLink>
        </nav>
        <div className="mt-auto border-t border-slate-200 px-3 pt-4">
          <p className="mb-2 text-xs text-slate-500">
            {membership.name} · <span className="capitalize">{membership.role}</span>
          </p>
          <UserMenu email={me.email} />
        </div>
      </aside>
      <main className="min-w-0 flex-1 px-8 py-6">{children}</main>
    </div>
  );
}

async function InboxLink({ base, slug }: { base: string; slug: string }) {
  // Pages are cursor-paginated (no total), so count one page of unread.
  const { data } = await (await api()).GET("/api/v1/orgs/{org_slug}/notifications/", {
    params: { path: { org_slug: slug }, query: { unread: true, page_size: 100 } },
  });
  return (
    <NavLink href={`${base}/notifications`} badge={data?.results.length ?? 0}>
      Inbox
    </NavLink>
  );
}
