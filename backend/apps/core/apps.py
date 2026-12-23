from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Shared building blocks (abstract models, later: base permissions,
    exception handling). Holds no tables of its own."""

    name = "apps.core"

    def ready(self):
        from apps.core import checks  # noqa: F401 - registers the checks
