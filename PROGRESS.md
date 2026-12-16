# OpsFlow — Progress Log

Running record of phases, architectural decisions, and pending work.
Updated at the end of every session.

## Phase status

| Phase | Topic | Status |
|-------|-------|--------|
| 1 | Python + Django fundamentals | 🟡 In progress — Lesson 1 |
| 2 | Project architecture, models, ORM, migrations, admin | ⬜ |
| 3 | DRF: serializers, views, viewsets, routers, validation, errors | ⬜ |
| 4 | JWT, custom user, org isolation, RBAC | ⬜ |
| 5 | Incident lifecycle, transactions, audit log, query optimization | ⬜ |
| 6 | Redis, Celery, background jobs, escalation | ⬜ |
| 7 | Channels + WebSockets | ⬜ |
| 8 | Testing, security, Docker, CI/CD, monitoring, AWS | ⬜ |

## Architectural decisions (ADR log)

| # | Date | Decision | Reason |
|---|------|----------|--------|
| 001 | 2026-12-16 | Use **uv** for the Python version (3.13), venv, deps and lockfile | System Python is 3.10 and has no `ensurepip`. Django 6.x needs 3.12+. A lockfile gives reproducible Docker/CI builds. |
| 002 | 2026-12-16 | Keep the repo on the NTFS drive. Put the venv at `~/.venvs/opsflow` (`UV_PROJECT_ENVIRONMENT`), set `UV_LINK_MODE=copy` and `core.fileMode=false` | NTFS (fuseblk) breaks venv symlinks and exec bits, and uv's hardlinks can't cross filesystems |
| 003 | 2026-12-16 | Condensed Python track (3 lessons + mini-capstone) before Django | Experienced engineer. Focus on idioms Django depends on. |
| 004 | 2026-12-16 | `.venv` in the repo is a **symlink** to `~/.venvs/opsflow`. `link-mode = "copy"` lives in `pyproject.toml` | Env vars only exist in interactive shells. Without them uv silently built a second venv on NTFS. Now uv, VS Code and any subprocess all find the same venv with no env vars. |

## Session log

### Session 1 — 2026-12-16
- Assessed JS/TS → Python/Django skill transfer
- Environment setup plan (uv, Python 3.13, ruff, pytest)
- Lesson 1: data model, mutability, truthiness, functions/args, comprehensions, unpacking, modules
- Exercises: `learning/lesson01/ex_01..03`

### Session 2 — 2026-12-16
- Environment set up: uv, Python 3.13.18, venv at `~/.venvs/opsflow`, ruff + pytest, git repo initialised
- Hardened setup (ADR 004): `.venv` symlink, ruff/pytest config in pyproject, VS Code interpreter set to `${workspaceFolder}/.venv`, Ruff extension installed

## Concepts learned
- (filled in as lessons are reviewed)

## Pending tasks
- [x] Install uv + Python 3.13, set env vars, `git init`, `uv init`, `uv add --dev ruff pytest` (Session 2)
- [ ] Solve `learning/lesson01/ex_01_data_model.py`
- [ ] Solve `learning/lesson01/ex_02_functions.py`
- [ ] Solve `learning/lesson01/ex_03_comprehensions.py`
- [ ] Code review of Lesson 1 solutions
- [ ] Lesson 2: classes, dunders, properties, dataclasses
- [ ] Lesson 3: decorators, context managers, exceptions, typing, generators, pytest
- [ ] Mini-capstone: pure-Python Incident state machine + tests
