"use server";

import { redirect } from "next/navigation";

import { failure, api, write, type ActionResult } from "@/lib/api/server";
import { ApiError } from "@/lib/api/errors";

type RuleInput = { delay_minutes: number; target_user_id: string | null; target_schedule_id: string | null };

function parse(form: FormData): { name: string; repeat_count: number; rules: RuleInput[] } | null {
  try {
    const rules = JSON.parse(String(form.get("rules") ?? "[]")) as RuleInput[];
    if (!Array.isArray(rules)) return null;
    return {
      name: String(form.get("name") ?? "").trim(),
      repeat_count: Number(form.get("repeat_count") ?? 0),
      // Only the three fields Django expects, whatever the client sent.
      rules: rules.map((r) => ({
        delay_minutes: Number(r.delay_minutes),
        target_user_id: r.target_user_id || null,
        target_schedule_id: r.target_schedule_id || null,
      })),
    };
  } catch {
    return null;
  }
}

const malformed = () => failure(new ApiError(400, "validation_error", "The rules couldn't be read."));

export async function createPolicy(slug: string, _: unknown, form: FormData): Promise<ActionResult> {
  const body = parse(form);
  if (!body) return malformed();
  const result = await write(
    (await api()).POST("/api/v1/orgs/{org_slug}/escalation-policies/", { params: { path: { org_slug: slug } }, body }),
  );
  if (!result.ok) return result;
  redirect(`/orgs/${slug}/escalation-policies`);
}

export async function updatePolicy(slug: string, id: string, _: unknown, form: FormData): Promise<ActionResult> {
  const body = parse(form);
  if (!body) return malformed();
  const result = await write(
    (await api()).PATCH("/api/v1/orgs/{org_slug}/escalation-policies/{id}/", {
      params: { path: { org_slug: slug, id } },
      body,
    }),
  );
  if (!result.ok) return result;
  redirect(`/orgs/${slug}/escalation-policies`);
}

export async function deletePolicy(slug: string, id: string): Promise<ActionResult> {
  const result = await write(
    (await api()).DELETE("/api/v1/orgs/{org_slug}/escalation-policies/{id}/", {
      params: { path: { org_slug: slug, id } },
    }),
  );
  if (!result.ok) return result;
  redirect(`/orgs/${slug}/escalation-policies`);
}
