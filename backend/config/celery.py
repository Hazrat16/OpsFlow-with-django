"""The Celery app: background tasks, run by a separate worker process.

    celery -A config worker -l info        # runs tasks
    celery -A config beat -l info          # puts periodic tasks on the queue

Node comparison: like BullMQ. Django (the producer) puts a message on a
Redis list; a worker process (the consumer) takes it and runs the function.
"""

import os

from celery import Celery

# The worker is its own process; it needs Django's settings like manage.py does.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("opsflow")
# Every CELERY_* Django setting configures Celery (CELERY_BROKER_URL → broker_url).
app.config_from_object("django.conf:settings", namespace="CELERY")
# Imports tasks.py from every installed app.
app.autodiscover_tasks()
