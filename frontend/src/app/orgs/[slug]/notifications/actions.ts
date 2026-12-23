"use server";

import { refresh } from "next/cache";

import { api, write, type ActionResult } from "@/lib/api/server";

export async function markRead(slug: string, id: string): Promise<ActionResult> {
  const result = await write(
    (await api()).POST("/api/v1/orgs/{org_slug}/notifications/{id}/read/", { params: { path: { org_slug: slug, id } } }),
  );
  if (result.ok) refresh();
  return result.ok ? { ok: true, data: undefined } : result;
}

export async function markAllRead(slug: string): Promise<ActionResult> {
  const result = await write(
    (await api()).POST("/api/v1/orgs/{org_slug}/notifications/read-all/", { params: { path: { org_slug: slug } } }),
  );
  if (result.ok) refresh();
  return result.ok ? { ok: true, data: undefined } : result;
}
