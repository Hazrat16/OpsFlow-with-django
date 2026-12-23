"use server";

import { refresh } from "next/cache";

import { api, write, type ActionResult } from "@/lib/api/server";
import type { InvitationRole, Role } from "@/lib/api/types";

const done = (result: ActionResult<unknown>): ActionResult => {
  if (result.ok) refresh();
  return result.ok ? { ok: true, data: undefined } : result;
};

export async function invite(slug: string, _: unknown, form: FormData): Promise<ActionResult> {
  return done(
    await write(
      (await api()).POST("/api/v1/orgs/{org_slug}/invitations/", {
        params: { path: { org_slug: slug } },
        body: {
          email: String(form.get("email") ?? "").trim(),
          role: String(form.get("role") ?? "responder") as InvitationRole,
        },
      }),
    ),
  );
}

export async function revokeInvitation(slug: string, id: string): Promise<ActionResult> {
  return done(
    await write(
      (await api()).DELETE("/api/v1/orgs/{org_slug}/invitations/{id}/", {
        params: { path: { org_slug: slug, id } },
      }),
    ),
  );
}

export async function changeRole(slug: string, id: string, role: Role): Promise<ActionResult> {
  return done(
    await write(
      (await api()).PATCH("/api/v1/orgs/{org_slug}/members/{id}/", {
        params: { path: { org_slug: slug, id } },
        body: { role },
      }),
    ),
  );
}

export async function removeMember(slug: string, id: string): Promise<ActionResult> {
  return done(
    await write(
      (await api()).DELETE("/api/v1/orgs/{org_slug}/members/{id}/", {
        params: { path: { org_slug: slug, id } },
      }),
    ),
  );
}
