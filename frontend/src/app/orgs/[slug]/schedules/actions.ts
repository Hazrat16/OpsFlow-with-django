"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { api, write, type ActionResult } from "@/lib/api/server";

function body(form: FormData) {
  return {
    name: String(form.get("name") ?? "").trim(),
    timezone: String(form.get("timezone") ?? "UTC"),
    rotation_start: String(form.get("rotation_start") ?? ""),
    handoff_time: String(form.get("handoff_time") ?? "09:00"),
    shift_days: Number(form.get("shift_days") ?? 7),
    rotation_user_ids: form.getAll("rotation_user_ids").map(String),
  };
}

export async function createSchedule(slug: string, _: unknown, form: FormData): Promise<ActionResult> {
  const result = await write(
    (await api()).POST("/api/v1/orgs/{org_slug}/schedules/", {
      params: { path: { org_slug: slug } },
      body: body(form),
    }),
  );
  if (!result.ok) return result;
  redirect(`/orgs/${slug}/schedules/${result.data.id}`);
}

export async function updateSchedule(slug: string, id: string, _: unknown, form: FormData): Promise<ActionResult> {
  const result = await write(
    (await api()).PATCH("/api/v1/orgs/{org_slug}/schedules/{id}/", {
      params: { path: { org_slug: slug, id } },
      body: body(form),
    }),
  );
  if (result.ok) refresh();
  return result.ok ? { ok: true, data: undefined } : result;
}

export async function deleteSchedule(slug: string, id: string): Promise<ActionResult> {
  const result = await write(
    (await api()).DELETE("/api/v1/orgs/{org_slug}/schedules/{id}/", {
      params: { path: { org_slug: slug, id } },
    }),
  );
  if (!result.ok) return result;
  redirect(`/orgs/${slug}/schedules`);
}

export async function addOverride(slug: string, scheduleId: string, _: unknown, form: FormData): Promise<ActionResult> {
  const result = await write(
    (await api()).POST("/api/v1/orgs/{org_slug}/schedules/{schedule_pk}/overrides/", {
      params: { path: { org_slug: slug, schedule_pk: scheduleId } },
      body: {
        user_id: String(form.get("user_id") ?? ""),
        start: String(form.get("start") ?? ""),
        end: String(form.get("end") ?? ""),
      },
    }),
  );
  if (result.ok) refresh();
  return result.ok ? { ok: true, data: undefined } : result;
}

export async function deleteOverride(slug: string, scheduleId: string, id: string): Promise<ActionResult> {
  const result = await write(
    (await api()).DELETE("/api/v1/orgs/{org_slug}/schedules/{schedule_pk}/overrides/{id}/", {
      params: { path: { org_slug: slug, schedule_pk: scheduleId, id } },
    }),
  );
  if (result.ok) refresh();
  return result.ok ? { ok: true, data: undefined } : result;
}
