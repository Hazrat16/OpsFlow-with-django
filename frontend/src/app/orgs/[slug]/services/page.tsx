import type { Metadata } from "next";
import Link from "next/link";

import { ButtonLink } from "@/components/ui/button";
import { Card, EmptyState, PageHeader } from "@/components/ui/misc";
import { listPolicies, listServices } from "@/lib/data";
import { atLeast } from "@/lib/roles";
import { getMembership } from "@/lib/session";

export const metadata: Metadata = { title: "Services" };

export default async function ServicesPage({ params }: PageProps<"/orgs/[slug]/services">) {
  const { slug } = await params;
  const [membership, services, policies] = await Promise.all([
    getMembership(slug),
    listServices(slug),
    listPolicies(slug),
  ]);
  const isAdmin = atLeast(membership.role, "admin");
  const policyName = Object.fromEntries(policies.map((p) => [p.id, p.name]));
  return (
    <>
      <PageHeader
        title="Services"
        description="What can break. Incidents are reported against a service, and its escalation policy decides who gets paged."
        actions={isAdmin ? <ButtonLink href={`/orgs/${slug}/services/new`}>New service</ButtonLink> : null}
      />
      <Card>
        {services.length ? (
          <ul className="divide-y divide-slate-100">
            {services.map((service) => (
              <li key={service.id} className="flex items-center justify-between gap-4 px-4 py-3">
                <div className="min-w-0">
                  <p className="font-medium text-slate-900">
                    {isAdmin ? (
                      <Link href={`/orgs/${slug}/services/${service.id}`} className="hover:text-indigo-700">
                        {service.name}
                      </Link>
                    ) : (
                      service.name
                    )}
                    {service.is_active === false ? (
                      <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-600">inactive</span>
                    ) : null}
                  </p>
                  {service.description ? <p className="truncate text-sm text-slate-600">{service.description}</p> : null}
                </div>
                <p className="shrink-0 text-sm text-slate-600">
                  {service.escalation_policy ? (
                    policyName[service.escalation_policy]
                  ) : (
                    <span className="text-amber-700">No escalation policy: nobody is paged</span>
                  )}
                </p>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState title="No services yet.">{isAdmin ? "Create one to start reporting incidents." : null}</EmptyState>
        )}
      </Card>
    </>
  );
}
