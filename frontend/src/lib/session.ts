import "server-only";

import { notFound } from "next/navigation";
import { cache } from "react";

import { api, read } from "@/lib/api/server";
import type { Me, OrgMembership, Role } from "@/lib/api/types";

/** The signed-in user, once per request however many components ask. */
export const getMe = cache(async (): Promise<Me> => read((await api()).GET("/api/v1/me/")));

/** The current org from the URL, and the user's role in it; 404 if not a member. */
export const getMembership = cache(
  async (slug: string): Promise<OrgMembership & { role: Role }> => {
    const me = await getMe();
    const membership = me.organizations.find((o) => o.slug === slug);
    if (!membership) notFound();
    // The schema marks role optional; Django always sends it. If it ever
    // didn't, show the least: hiding a button is safer than showing one.
    return { ...membership, role: membership.role ?? "viewer" };
  },
);
