from celery import shared_task
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken


@shared_task
def flush_expired_tokens() -> int:
    """Beat, nightly. simplejwt records every refresh token it issues (to
    be able to blacklist it). Once a token has expired it is useless either
    way, so its rows go. (Same as `manage.py flushexpiredtokens`; the
    blacklist rows are deleted with them, by cascade.)"""
    deleted, _ = OutstandingToken.objects.filter(
        expires_at__lte=timezone.now()
    ).delete()
    return deleted
