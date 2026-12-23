import type { Metadata } from "next";

import { LocalTime } from "@/components/ui/local-time";
import { Card, CardHeader, EmptyState, PageHeader } from "@/components/ui/misc";
import { api, read } from "@/lib/api/server";
import { listMembers } from "@/lib/data";
import { displayName } from "@/lib/people";
import { atLeast } from "@/lib/roles";
import { getMe, getMembership } from "@/lib/session";

import { InviteForm, MemberControls, RevokeInvitation } from "./member-controls";

export const metadata: Metadata = { title: "Members" };

export default async function MembersPage({ params }: PageProps<"/orgs/[slug]/members">) {
  const { slug } = await params;
  const [me, membership, members] = await Promise.all([getMe(), getMembership(slug), listMembers(slug)]);
  const isAdmin = atLeast(membership.role, "admin");
  // Invitations are admin-only in Django (a responder would get 403).
  const invitations = isAdmin
    ? (
        await read(
          (await api()).GET("/api/v1/orgs/{org_slug}/invitations/", {
            params: { path: { org_slug: slug }, query: { page_size: 100 } },
          }),
        )
      ).results
    : [];
  return (
    <>
      <PageHeader title="Members" />
      <div className="max-w-3xl space-y-6">
        <Card>
          <ul className="divide-y divide-slate-100">
            {members.map((m) => (
              <li key={m.id} className="flex items-center justify-between gap-4 px-4 py-3">
                <div className="min-w-0">
                  <p className="font-medium text-slate-900">
                    {displayName(m.user)} {m.user.id === me.id ? <span className="text-xs text-slate-500">(you)</span> : null}
                  </p>
                  <p className="truncate text-sm text-slate-600">{m.user.email}</p>
                </div>
                {isAdmin && m.user.id !== me.id ? (
                  <MemberControls
                    slug={slug}
                    id={m.id}
                    role={m.role ?? "viewer"}
                    canGrantOwner={membership.role === "owner"}
                  />
                ) : (
                  <span className="text-sm text-slate-600 capitalize">{m.role}</span>
                )}
              </li>
            ))}
          </ul>
        </Card>
        {isAdmin ? (
          <Card>
            <CardHeader title="Invitations" />
            <div className="border-b border-slate-200 p-4">
              <InviteForm slug={slug} />
            </div>
            {invitations.length ? (
              <ul className="divide-y divide-slate-100">
                {invitations.map((inv) => (
                  <li key={inv.id} className="flex items-center justify-between gap-4 px-4 py-3 text-sm">
                    <div>
                      <p className="font-medium text-slate-900">{inv.email}</p>
                      <p className="text-slate-600">
                        <span className="capitalize">{inv.role}</span> · expires <LocalTime iso={inv.expires_at} mode="relative" />
                      </p>
                    </div>
                    <RevokeInvitation slug={slug} id={inv.id} />
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState title="No pending invitations." />
            )}
          </Card>
        ) : null}
      </div>
    </>
  );
}
