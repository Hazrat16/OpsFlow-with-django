import django_filters

from apps.core.filters import StrictBooleanFilter

from .models import Notification


class NotificationFilter(django_filters.FilterSet):
    unread = StrictBooleanFilter(method="filter_unread")

    class Meta:
        model = Notification
        fields = ["unread"]

    def filter_unread(self, queryset, name, value):
        return queryset.filter(read_at__isnull=value)
