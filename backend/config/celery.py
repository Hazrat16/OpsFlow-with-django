"""The Celery app: background tasks, run by a separate worker process.

    celery -A config worker -l info        # runs tasks
    celery -A config beat -l info          # puts periodic tasks on the queue

Node comparison: like BullMQ. Django (the producer) puts a message on a
Redis list; a worker process (the consumer) takes it and runs the function.
"""

import os

from celery import Celery
from celery.signals import before_task_publish, task_postrun, task_prerun

from apps.core.request_id import (
    get_request_id,
    new_request_id,
    reset_request_id,
    set_request_id,
)

# The worker is its own process; it needs Django's settings like manage.py does.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("opsflow")
# Every CELERY_* Django setting configures Celery (CELERY_BROKER_URL → broker_url).
app.config_from_object("django.conf:settings", namespace="CELERY")
# Imports tasks.py from every installed app.
app.autodiscover_tasks()


# Request ids across the queue (Phase 8.5): a task queued while handling a
# request carries that request's id, so its log lines can be found with the
# request's. Celery passes custom message headers to the task as
# self.request.<name>.
@before_task_publish.connect
def _attach_request_id(headers=None, **kwargs):
    if headers is not None and (request_id := get_request_id()):
        headers["request_id"] = request_id


@task_prerun.connect
def _restore_request_id(task=None, **kwargs):
    # A worker turns custom message headers into request attributes; an
    # eager call (tests) keeps them in request.headers.
    incoming = getattr(task.request, "request_id", None) or (
        task.request.headers or {}
    ).get("request_id")
    # A task queued by beat (no request) gets its own id.
    task.request.request_id_token = set_request_id(new_request_id(incoming))


@task_postrun.connect
def _clear_request_id(task=None, **kwargs):
    if token := getattr(task.request, "request_id_token", None):
        reset_request_id(token)
