import type { Metadata } from "next";

import { Card, CardHeader, PageHeader } from "@/components/ui/misc";
import { api, read } from "@/lib/api/server";
import { listPolicies } from "@/lib/data";

import { DeleteService, ServiceForm } from "../service-form";

export const metadata: Metadata = { title: "Edit service" };

export default async function EditServicePage({ params }: PageProps<"/orgs/[slug]/services/[id]">) {
  const { slug, id } = await params;
  const [service, policies] = await Promise.all([
    read((await api()).GET("/api/v1/orgs/{org_slug}/services/{id}/", { params: { path: { org_slug: slug, id } } })),
    listPolicies(slug),
  ]);
  return (
    <>
      <PageHeader title={service.name} />
      <div className="max-w-xl space-y-6">
        <Card className="p-5">
          <ServiceForm
            slug={slug}
            policies={policies.map((p) => ({ id: p.id, name: p.name }))}
            initial={{
              id: service.id,
              name: service.name,
              description: service.description ?? "",
              escalation_policy: service.escalation_policy ?? null,
              is_active: service.is_active !== false,
            }}
          />
        </Card>
        <Card>
          <CardHeader title="Danger zone" />
          <div className="p-4">
            <DeleteService slug={slug} id={service.id} />
          </div>
        </Card>
      </div>
    </>
  );
}
