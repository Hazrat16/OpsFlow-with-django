// Headers the Next.js server passes on to Django about the browser's request.
//
// Client IP: Django throttles logins per IP. Every call reaches Django from
// this server, so without this, all users would share one throttle bucket
// (20 failed logins anywhere = everyone locked out). Only behind a proxy we
// run (nginx, the ALB: TRUST_PROXY=true) is X-Forwarded-For meaningful, and
// only its last entry, the one our proxy added; earlier entries are whatever
// the client sent (ADR 054, F-005).
//
// Request id: nginx's X-Request-ID, so one id follows a click through nginx,
// Next.js and Django's logs (Django validates it).

const REQUEST_ID = /^[A-Za-z0-9._-]{1,64}$/;

export function forwardedHeaders(incoming: Headers, trustProxy = process.env.TRUST_PROXY === "true") {
  const out: Record<string, string> = {};
  if (trustProxy) {
    const chain = incoming.get("x-forwarded-for");
    const client = chain?.split(",").at(-1)?.trim();
    if (client) out["X-Forwarded-For"] = client;
  }
  const requestId = incoming.get("x-request-id");
  if (requestId && REQUEST_ID.test(requestId)) out["X-Request-ID"] = requestId;
  return out;
}
