import type { Metadata } from "next";
import Link from "next/link";

import { ButtonLink } from "@/components/ui/button";
import { Card, EmptyState, PageHeader } from "@/components/ui/misc";
import { listPolicies, listServices } from "@/lib/data";
import { displayName } from "@/lib/people";
import { atLeast } from "@/lib/roles";
import { getMembership } from "@/lib/session";

export const metadata: Metadata = { title: "Escalation policies" };

export default async function PoliciesPage({ params }: PageProps<"/orgs/[slug]/escalation-policies">) {
  const { slug } = await params;
  const [membership, policies, services] = await Promise.all([getMembership(slug), listPolicies(slug), listServices(slug)]);
  const isAdmin = atLeast(membership.role, "admin");
  return (
    <>
      <PageHeader
        title="Escalation policies"
        description="Who gets paged, in what order, until someone acknowledges."
        actions={isAdmin ? <ButtonLink href={`/orgs/${slug}/escalation-policies/new`}>New policy</ButtonLink> : null}
      />
      <Card>
        {policies.length ? (
          <ul className="divide-y divide-slate-100">
            {policies.map((p) => {
              const used = services.filter((s) => s.escalation_policy === p.id).map((s) => s.name);
              return (
                <li key={p.id} className="px-4 py-3">
                  <p className="font-medium text-slate-900">
                    {isAdmin ? (
                      <Link href={`/orgs/${slug}/escalation-policies/${p.id}`} className="hover:text-indigo-700">
                        {p.name}
                      </Link>
                    ) : (
                      p.name
                    )}
                  </p>
                  <ol className="mt-1 text-sm text-slate-600">
                    {p.rules.map((r) => (
                      <li key={r.level}>
                        {r.level + 1}. {r.target_schedule ? `on call in ${r.target_schedule.name}` : displayName(r.target_user)}, then {r.delay_minutes} min
                      </li>
                    ))}
                  </ol>
                  <p className="mt-1 text-xs text-slate-500">
                    {p.repeat_count ? `Repeats ${p.repeat_count}×. ` : ""}
                    {used.length ? `Used by ${used.join(", ")}.` : "Not used by any service."}
                  </p>
                </li>
              );
            })}
          </ul>
        ) : (
          <EmptyState title="No escalation policies yet.">Incidents on services without one page nobody.</EmptyState>
        )}
      </Card>
    </>
  );
}
