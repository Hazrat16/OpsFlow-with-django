"use server";

import { redirect } from "next/navigation";

import { api, write, type ActionResult } from "@/lib/api/server";

export async function createOrganization(_: unknown, form: FormData): Promise<ActionResult> {
  const result = await write(
    (await api()).POST("/api/v1/orgs/", {
      body: { name: String(form.get("name") ?? "").trim() },
    }),
  );
  if (!result.ok) return result;
  redirect(`/orgs/${result.data.slug}/incidents`);
}

export async function acceptInvitation(token: string): Promise<ActionResult> {
  const result = await write(
    (await api()).POST("/api/v1/invitations/accept/", { body: { token } }),
  );
  if (!result.ok) return result;
  redirect(`/orgs/${result.data.slug}/incidents`);
}
