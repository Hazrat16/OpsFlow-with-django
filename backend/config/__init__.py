# Load the Celery app whenever Django starts, so @shared_task functions bind
# to it (and .delay() knows the broker) in runserver, shell and tests too.
from .celery import app as celery_app

__all__ = ("celery_app",)
