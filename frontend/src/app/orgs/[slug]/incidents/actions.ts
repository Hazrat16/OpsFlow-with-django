"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { api, write, type ActionResult } from "@/lib/api/server";
import type { Severity } from "@/lib/api/types";

// Each action calls Django with the user's own token: Django decides whether
// this user may do it (role, org membership). Nothing here trusts the form
// for authorisation; slug and number only build the URL Django checks.

const text = (form: FormData, key: string) => String(form.get(key) ?? "").trim();

export async function createIncident(slug: string, _: unknown, form: FormData): Promise<ActionResult> {
  const assignee = text(form, "assignee");
  const result = await write(
    (await api()).POST("/api/v1/orgs/{org_slug}/incidents/", {
      params: { path: { org_slug: slug } },
      body: {
        service: text(form, "service"),
        title: text(form, "title"),
        description: text(form, "description"),
        severity: text(form, "severity") as Severity,
        assignee: assignee || null,
      },
    }),
  );
  if (!result.ok) return result;
  redirect(`/orgs/${slug}/incidents/${result.data.number}`);
}

type Transition = "acknowledge" | "resolve";

export async function transitionIncident(
  slug: string,
  number: number,
  transition: Transition,
): Promise<ActionResult> {
  const client = await api();
  const params = { path: { org_slug: slug, number } };
  const result =
    transition === "acknowledge"
      ? await write(client.POST("/api/v1/orgs/{org_slug}/incidents/{number}/acknowledge/", { params }))
      : await write(client.POST("/api/v1/orgs/{org_slug}/incidents/{number}/resolve/", { params }));
  if (result.ok) refresh();
  return result.ok ? { ok: true, data: undefined } : result;
}

export async function assignIncident(
  slug: string,
  number: number,
  _: unknown,
  form: FormData,
): Promise<ActionResult> {
  const assignee = text(form, "assignee");
  const result = await write(
    (await api()).POST("/api/v1/orgs/{org_slug}/incidents/{number}/assign/", {
      params: { path: { org_slug: slug, number } },
      body: { assignee: assignee || null },
    }),
  );
  if (result.ok) refresh();
  return result.ok ? { ok: true, data: undefined } : result;
}

export async function updateIncident(
  slug: string,
  number: number,
  _: unknown,
  form: FormData,
): Promise<ActionResult> {
  const result = await write(
    (await api()).PATCH("/api/v1/orgs/{org_slug}/incidents/{number}/", {
      params: { path: { org_slug: slug, number } },
      body: {
        title: text(form, "title"),
        description: text(form, "description"),
        severity: text(form, "severity") as Severity,
      },
    }),
  );
  if (result.ok) refresh();
  return result.ok ? { ok: true, data: undefined } : result;
}

export async function addComment(
  slug: string,
  number: number,
  _: unknown,
  form: FormData,
): Promise<ActionResult> {
  const result = await write(
    (await api()).POST("/api/v1/orgs/{org_slug}/incidents/{incident_number}/comments/", {
      params: { path: { org_slug: slug, incident_number: number } },
      body: { body: text(form, "body") },
    }),
  );
  if (result.ok) refresh();
  return result.ok ? { ok: true, data: undefined } : result;
}
