import type { Metadata } from "next";

import { Card, PageHeader } from "@/components/ui/misc";
import { listPolicies } from "@/lib/data";

import { ServiceForm } from "../service-form";

export const metadata: Metadata = { title: "New service" };

export default async function NewServicePage({ params }: PageProps<"/orgs/[slug]/services/new">) {
  const { slug } = await params;
  const policies = await listPolicies(slug);
  return (
    <>
      <PageHeader title="New service" />
      <Card className="max-w-xl p-5">
        <ServiceForm slug={slug} policies={policies.map((p) => ({ id: p.id, name: p.name }))} />
      </Card>
    </>
  );
}
