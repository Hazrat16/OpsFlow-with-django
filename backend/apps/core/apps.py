from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Shared building blocks (abstract models, later: base permissions,
    exception handling). Holds no tables of its own."""

    name = "apps.core"
