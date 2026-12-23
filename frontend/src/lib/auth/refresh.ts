// Refresh tokens rotate (Django blacklists the old one on use). A page load
// sends several requests at once; if each refreshed with the same token,
// all but the first would be rejected and the user logged out. So refreshes
// are de-duplicated per token, and the result is kept for a short while for
// requests that arrive just after with the old cookie (ADR F-001).
// Per process: with several frontend instances, see docs/deploy-aws.md.

import type { TokenPair } from "./tokens";

const KEEP_MS = 30_000;
const recent = new Map<string, { result: Promise<TokenPair | null>; at: number }>();

export class RefreshUnavailable extends Error {}

export function refreshTokens(
  apiUrl: string,
  refresh: string,
  now = Date.now(),
  fetchImpl: typeof fetch = fetch,
  extraHeaders: Record<string, string> = {}, // client IP / request id (forwarding.ts)
): Promise<TokenPair | null> {
  for (const [key, entry] of recent) {
    if (now - entry.at > KEEP_MS) recent.delete(key);
  }
  const existing = recent.get(refresh);
  if (existing) return existing.result;

  const result = (async () => {
    let response: Response;
    try {
      response = await fetchImpl(`${apiUrl}/api/v1/auth/token/refresh/`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...extraHeaders },
        body: JSON.stringify({ refresh }),
        cache: "no-store",
      });
    } catch {
      throw new RefreshUnavailable("API unreachable");
    }
    if (response.status === 401 || response.status === 400) return null; // expired/revoked
    if (!response.ok) throw new RefreshUnavailable(`API answered ${response.status}`);
    const body = (await response.json()) as TokenPair;
    return { access: body.access, refresh: body.refresh };
  })();
  recent.set(refresh, { result, at: now });
  // A failure to reach the API isn't an answer about the token: don't keep it.
  result.catch(() => recent.delete(refresh));
  return result;
}

export function _resetRefreshCache() {
  recent.clear();
}
