# Celery's autodiscover imports each app's tasks.py; the engine's tasks are
# defined next to the logic they run, so this re-export registers them.
from .engine import escalate, resume_overdue_escalations

__all__ = ["escalate", "resume_overdue_escalations"]
