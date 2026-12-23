# syntax=docker/dockerfile:1
# OpsFlow frontend image (F5): the Next.js server in standalone mode. It holds
# no secrets; API_URL, WS_PUBLIC_URL, TRUST_PROXY and COOKIE_SECURE are read
# at run time, so one image runs in every environment.
#
#   docker build -t opsflow-frontend ./frontend

ARG NODE_VERSION=26

# --- deps: node_modules from the lockfile only ---------------------------------
FROM node:${NODE_VERSION}-trixie-slim AS deps
WORKDIR /app
# npm ci fails if package.json and package-lock.json disagree.
RUN --mount=type=cache,target=/root/.npm \
    --mount=type=bind,source=package.json,target=package.json \
    --mount=type=bind,source=package-lock.json,target=package-lock.json \
    npm ci --no-audit --no-fund

# --- build: next build -> .next/standalone (server + only the modules it uses) ---
FROM node:${NODE_VERSION}-trixie-slim AS builder
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

# --- runtime: no npm cache, no source, no root ---------------------------------
FROM node:${NODE_VERSION}-trixie-slim AS runtime

RUN groupadd --system --gid 10001 opsflow \
    && useradd --system --uid 10001 --gid opsflow --no-create-home --shell /usr/sbin/nologin opsflow

ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000

WORKDIR /app
# Owned by root, run as opsflow: the server can read its code but not change it.
# .next/standalone already holds .next/static (postbuild: scripts/copy-static.mjs).
COPY --from=builder /app/.next/standalone ./

USER opsflow
EXPOSE 3000
HEALTHCHECK --interval=10s --timeout=5s --start-period=15s --retries=3 \
    CMD ["node", "-e", "fetch('http://127.0.0.1:3000/healthz').then(r => process.exit(r.ok ? 0 : 1), () => process.exit(1))"]
CMD ["node", "server.js"]
