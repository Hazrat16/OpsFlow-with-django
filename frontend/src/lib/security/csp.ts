// Content-Security-Policy with a fresh nonce per request (set in proxy.ts;
// Next.js reads it from the request header and puts it on its own scripts).
// Scripts: only ours, by nonce ('strict-dynamic' lets them load chunks).
// An injected <script> or inline handler doesn't run, which is what makes an
// XSS hard to turn into anything.

export function buildCsp(nonce: string, { dev, wsOrigin }: { dev: boolean; wsOrigin: string }) {
  return [
    "default-src 'self'",
    // React dev tooling needs eval; production doesn't.
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ""}`,
    // Inline style *attributes* can't carry a nonce, and React/Next set some.
    // Style injection is far less dangerous than script injection.
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self'",
    `connect-src 'self'${wsOrigin ? ` ${wsOrigin}` : ""}`,
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
}

export function newNonce() {
  return Buffer.from(crypto.randomUUID()).toString("base64");
}
