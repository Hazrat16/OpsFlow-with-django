// Server-side settings, read at run time (not baked into the bundle), so one
// Docker image runs anywhere.

/** Django, as the Next.js server reaches it (never the browser). */
export const API_URL = (process.env.API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

/**
 * Where the browser opens WebSockets (F4). Default: Django in development.
 * Behind nginx it's the site's own origin (ws(s)://host), set via WS_PUBLIC_URL.
 */
export const WS_PUBLIC_URL = (process.env.WS_PUBLIC_URL ?? "ws://127.0.0.1:8000").replace(/\/$/, "");
