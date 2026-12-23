import type { Metadata } from "next";

import { Card, CardHeader, PageHeader } from "@/components/ui/misc";
import { api, read } from "@/lib/api/server";
import { listMembers, listSchedules } from "@/lib/data";
import { displayName } from "@/lib/people";

import { DeletePolicy, PolicyEditor } from "../policy-editor";

export const metadata: Metadata = { title: "Edit escalation policy" };

export default async function EditPolicyPage({ params }: PageProps<"/orgs/[slug]/escalation-policies/[id]">) {
  const { slug, id } = await params;
  const [policy, members, schedules] = await Promise.all([
    read((await api()).GET("/api/v1/orgs/{org_slug}/escalation-policies/{id}/", { params: { path: { org_slug: slug, id } } })),
    listMembers(slug),
    listSchedules(slug),
  ]);
  return (
    <>
      <PageHeader title={policy.name} />
      <div className="max-w-3xl space-y-6">
        <Card className="p-5">
          <PolicyEditor
            slug={slug}
            people={members.filter((m) => m.role !== "viewer").map((m) => ({ id: m.user.id, name: displayName(m.user) }))}
            schedules={schedules.map((s) => ({ id: s.id, name: s.name }))}
            initial={{
              id: policy.id,
              name: policy.name,
              repeat_count: policy.repeat_count ?? 0,
              rules: policy.rules.map((r) => ({
                key: `level-${r.level}`,
                delay_minutes: r.delay_minutes,
                target: r.target_schedule ? `schedule:${r.target_schedule.id}` : `user:${r.target_user?.id ?? ""}`,
              })),
            }}
          />
        </Card>
        <Card>
          <CardHeader title="Danger zone" />
          <div className="p-4">
            <DeletePolicy slug={slug} id={id} />
          </div>
        </Card>
      </div>
    </>
  );
}
