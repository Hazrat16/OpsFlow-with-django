// The JWTs live in httpOnly cookies set by the Next.js server (ADR F-001):
// browser JavaScript never sees them, so an XSS can't steal a session.
// Used by proxy.ts and Server Actions; no "server-only" so proxy can import it.

export const ACCESS_COOKIE = "opsflow_access";
export const REFRESH_COOKIE = "opsflow_refresh";

export type TokenPair = { access: string; refresh: string };

/**
 * When the token expires (seconds since epoch), read from its payload.
 * Not verified: Django checks the signature on every request. This is only
 * used to decide when to refresh and how long the cookie should live.
 */
export function jwtExpiry(token: string): number | null {
  const payload = token.split(".")[1];
  if (!payload) return null;
  try {
    const json = JSON.parse(Buffer.from(payload, "base64url").toString("utf8"));
    return typeof json.exp === "number" ? json.exp : null;
  } catch {
    return null;
  }
}

/** Valid for at least `marginSeconds` more (refresh a little early). */
export function isFresh(token: string | undefined, nowSeconds: number, marginSeconds = 30) {
  if (!token) return false;
  const exp = jwtExpiry(token);
  return exp !== null && exp - marginSeconds > nowSeconds;
}

export function cookieOptions(token: string) {
  const exp = jwtExpiry(token);
  return {
    httpOnly: true,
    // Secure everywhere but `next dev`. Browsers accept Secure cookies on
    // http://localhost, so the local production stack works too.
    secure: process.env.NODE_ENV === "production" && process.env.COOKIE_SECURE !== "false",
    sameSite: "lax" as const, // sent on top-level navigation, not cross-site POSTs
    path: "/",
    ...(exp ? { expires: new Date(exp * 1000) } : {}),
  };
}

/** Only same-site paths: "/orgs/x" yes; "//evil.com", "https://..." no. */
export function safeNextPath(next: string | null | undefined, fallback = "/orgs") {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) {
    return fallback;
  }
  return next;
}
