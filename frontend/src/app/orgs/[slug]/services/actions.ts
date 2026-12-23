"use server";

import { redirect } from "next/navigation";

import { api, write, type ActionResult } from "@/lib/api/server";

function body(form: FormData) {
  const policy = String(form.get("escalation_policy") ?? "");
  return {
    name: String(form.get("name") ?? "").trim(),
    description: String(form.get("description") ?? "").trim(),
    escalation_policy: policy || null,
    is_active: form.get("is_active") === "on",
  };
}

export async function createService(slug: string, _: unknown, form: FormData): Promise<ActionResult> {
  const result = await write(
    (await api()).POST("/api/v1/orgs/{org_slug}/services/", {
      params: { path: { org_slug: slug } },
      body: { ...body(form), is_active: true },
    }),
  );
  if (!result.ok) return result;
  redirect(`/orgs/${slug}/services`);
}

export async function updateService(slug: string, id: string, _: unknown, form: FormData): Promise<ActionResult> {
  const result = await write(
    (await api()).PATCH("/api/v1/orgs/{org_slug}/services/{id}/", {
      params: { path: { org_slug: slug, id } },
      body: body(form),
    }),
  );
  if (!result.ok) return result;
  redirect(`/orgs/${slug}/services`);
}

export async function deleteService(slug: string, id: string): Promise<ActionResult> {
  const result = await write(
    (await api()).DELETE("/api/v1/orgs/{org_slug}/services/{id}/", {
      params: { path: { org_slug: slug, id } },
    }),
  );
  if (!result.ok) return result;
  redirect(`/orgs/${slug}/services`);
}
