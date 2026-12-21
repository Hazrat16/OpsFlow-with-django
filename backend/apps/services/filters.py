import django_filters

from apps.core.filters import StrictBooleanFilter

from .models import Service


class ServiceFilter(django_filters.FilterSet):
    """Query-string filters for GET .../services/ (django-filter).

    Invalid values (?is_active=maybe) fail the FilterSet's form validation,
    which DjangoFilterBackend raises as a ValidationError: a 400 envelope.
    """

    is_active = StrictBooleanFilter()

    class Meta:
        model = Service
        fields = ["is_active"]
