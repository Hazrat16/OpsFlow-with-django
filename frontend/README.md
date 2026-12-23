# OpsFlow web app

Next.js 16 (App Router), React 19, TypeScript, Tailwind 4. It is a
**backend-for-frontend**: the browser talks only to this server, and this
server calls the Django API ([../backend](../backend)) server to server.

## Running it

Django must be running on http://127.0.0.1:8000 (see the root README).

```bash
cp .env.example .env.local   # defaults work for local development
npm install
npm run dev                  # http://localhost:3000
```

| Script | What |
|---|---|
| `npm run dev` | dev server with hot reload |
| `npm run build` / `npm start` | production build; `start` runs the standalone server the Docker image runs (`PORT`, `HOSTNAME` from the environment) |
| `npm run lint` · `npm run typecheck` | ESLint · route types + `tsc` |
| `npm test` | unit tests (Vitest) |
| `npm run e2e` | browser tests (Playwright) against Django + Next.js; reuses servers you already run |
| `npm run api:schema` | regenerate `src/lib/api/openapi.yml` and `schema.d.ts` from Django. Run it after any API change; CI fails if they are stale |

The first e2e run needs a browser: `npx playwright install chromium`. The
tests create users on `@e2e.opsflow.test` and delete them afterwards.

## How it fits together

```
browser ──cookies──► Next.js (this) ──Bearer JWT──► Django ──► Postgres / Redis
   │                                                  ▲
   └──── WebSocket (single-use ticket) ───────────────┘
```

- **Tokens never reach browser JavaScript.** Login stores the access and
  refresh JWTs in httpOnly cookies. `src/proxy.ts` refreshes them before they
  expire and guards the signed-in routes.
- **Reads** happen in Server Components through `src/lib/api/server.ts`
  (`api()` + `read()`); **writes** are Server Actions (`actions.ts` next to
  each page) that return form errors from Django's error envelope.
- **Django decides who may do what.** Role checks in the UI only hide buttons
  a user can't use.
- **Live updates:** the org layout opens a WebSocket with a ticket from a
  Server Action, and refreshes the page when an incident changes.
- **Security headers:** a CSP with a fresh nonce per request (`src/lib/security/csp.ts`),
  `X-Frame-Options: DENY`, nosniff, and a same-origin referrer policy.

The decisions and their reasons are in [../PROGRESS.md](../PROGRESS.md)
(ADRs F-001 to F-008).

## Layout

```
src/
  proxy.ts               auth guard, token refresh, CSP
  app/(auth)/            login, register, logout
  app/invitations/       accept an invitation (token in the URL fragment)
  app/orgs/[slug]/       incidents, services, schedules, escalation policies,
                         inbox, analytics, members
  components/            ui/, charts/, shell/, incidents/, live/
  lib/api/               generated types, typed client, error mapping
  lib/auth/              cookies, refresh
e2e/                     Playwright specs
```

## Environment

All read at run time, so one build runs everywhere. See `.env.example`.

| Variable | Default | |
|---|---|---|
| `API_URL` | `http://127.0.0.1:8000` | where this server reaches Django |
| `WS_PUBLIC_URL` | `ws://127.0.0.1:8000` | where browsers open the WebSocket |
| `TRUST_PROXY` | `false` | `true` only behind nginx / the load balancer |
| `COOKIE_SECURE` | on in production | `false` only for plain-HTTP production builds off localhost |
