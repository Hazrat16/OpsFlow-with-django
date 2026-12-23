"use server";

import { api, write } from "@/lib/api/server";
import { WS_PUBLIC_URL } from "@/lib/config";

/**
 * A one-time WebSocket URL for this org's live events. The ticket is
 * single-use and valid 30 s (ADR 047), so handing it to the browser is the
 * design: the JWT itself never leaves the server.
 */
export async function liveUrl(slug: string): Promise<{ url: string } | { error: string; code: string }> {
  const result = await write(
    (await api()).POST("/api/v1/orgs/{org_slug}/ws-ticket/", { params: { path: { org_slug: slug } } }),
  );
  if (!result.ok) return { error: result.error.message, code: result.error.code };
  const { ticket, path } = result.data;
  return { url: `${WS_PUBLIC_URL}${path}?ticket=${encodeURIComponent(ticket)}` };
}
