"""Gunicorn in production (Step 8.3): a process manager around uvicorn
workers, so the ASGI app (HTTP + WebSockets) gets several processes, restarts
of crashed workers and graceful reloads. Settings come from the environment."""

import os

bind = "0.0.0.0:8000"
worker_class = "config.workers.OpsFlowUvicornWorker"
# 2 per CPU is the usual start for I/O-bound apps; containers get small CPUs.
workers = int(os.environ.get("WEB_CONCURRENCY", "2"))
# A worker silent this long is killed and replaced. WebSockets don't count:
# uvicorn's event loop keeps answering gunicorn's heartbeat while they idle.
timeout = 30
graceful_timeout = 30  # SIGTERM (deploys): finish in-flight requests first
keepalive = 5  # > nginx's upstream keepalive needs nothing more than this
# A heartbeat file per worker; /dev/shm is memory, so a slow disk or a
# read-only filesystem can't make healthy workers look dead.
worker_tmp_dir = "/dev/shm"
# Our RequestIDMiddleware writes the access log (with request ids); gunicorn's
# own would be a second, less useful copy.
accesslog = None
errorlog = "-"
# Which proxies may set X-Forwarded-For / -Proto. Default: none but localhost.
# Compose sets "*" because the web container is reachable only through nginx
# (ADR 054). Gunicorn also reads FORWARDED_ALLOW_IPS itself; explicit here.
forwarded_allow_ips = os.environ.get("FORWARDED_ALLOW_IPS", "127.0.0.1")
