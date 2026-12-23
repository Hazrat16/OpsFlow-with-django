import type { Metadata } from "next";

import { Card, PageHeader } from "@/components/ui/misc";
import { listMembers, listSchedules } from "@/lib/data";
import { displayName } from "@/lib/people";

import { PolicyEditor } from "../policy-editor";

export const metadata: Metadata = { title: "New escalation policy" };

export default async function NewPolicyPage({ params }: PageProps<"/orgs/[slug]/escalation-policies/new">) {
  const { slug } = await params;
  const [members, schedules] = await Promise.all([listMembers(slug), listSchedules(slug)]);
  return (
    <>
      <PageHeader title="New escalation policy" />
      <Card className="max-w-3xl p-5">
        <PolicyEditor
          slug={slug}
          people={members.filter((m) => m.role !== "viewer").map((m) => ({ id: m.user.id, name: displayName(m.user) }))}
          schedules={schedules.map((s) => ({ id: s.id, name: s.name }))}
        />
      </Card>
    </>
  );
}
