from django.apps import AppConfig


class RealtimeConfig(AppConfig):
    name = "apps.realtime"

    def ready(self):
        # Connects the signal receivers (broadcasts, session revocation).
        from . import signals  # noqa: F401
