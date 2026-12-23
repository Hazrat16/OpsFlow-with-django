import type { Metadata } from "next";

import { Card, EmptyState, PageHeader } from "@/components/ui/misc";
import { listMembers, listServices } from "@/lib/data";
import { displayName } from "@/lib/people";

import { NewIncidentForm } from "./new-incident-form";

export const metadata: Metadata = { title: "New incident" };

export default async function NewIncidentPage({ params }: PageProps<"/orgs/[slug]/incidents/new">) {
  const { slug } = await params;
  const [services, members] = await Promise.all([listServices(slug), listMembers(slug)]);
  const active = services.filter((s) => s.is_active !== false);
  const responders = members
    .filter((m) => m.role !== "viewer")
    .map((m) => ({ id: m.user.id, name: displayName(m.user) }));
  return (
    <>
      <PageHeader title="New incident" description="Pages the service's escalation policy right away." />
      <Card className="max-w-2xl">
        {active.length ? (
          <div className="p-5">
            <NewIncidentForm slug={slug} services={active.map((s) => ({ id: s.id, name: s.name }))} responders={responders} />
          </div>
        ) : (
          <EmptyState title="No active services.">An admin creates services first.</EmptyState>
        )}
      </Card>
    </>
  );
}
