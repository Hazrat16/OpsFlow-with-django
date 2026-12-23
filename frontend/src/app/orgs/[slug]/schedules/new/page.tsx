import type { Metadata } from "next";

import { Card, PageHeader } from "@/components/ui/misc";
import { listMembers } from "@/lib/data";
import { displayName } from "@/lib/people";
import { timeZones } from "@/lib/zones";

import { ScheduleForm } from "../schedule-form";

export const metadata: Metadata = { title: "New schedule" };

export default async function NewSchedulePage({ params }: PageProps<"/orgs/[slug]/schedules/new">) {
  const { slug } = await params;
  const members = await listMembers(slug);
  const people = members.filter((m) => m.role !== "viewer").map((m) => ({ id: m.user.id, name: displayName(m.user) }));
  return (
    <>
      <PageHeader title="New schedule" />
      <Card className="max-w-2xl p-5">
        <ScheduleForm slug={slug} people={people} zones={timeZones()} />
      </Card>
    </>
  );
}
