"""Error reporting. Off unless SENTRY_DSN is set."""

import sentry_sdk
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.django import DjangoIntegration


def init_sentry(
    *,
    dsn: str,
    environment: str,
    release: str | None,
    traces_sample_rate: float,
    **kwargs,
):
    sentry_sdk.init(
        dsn=dsn,
        environment=environment,
        release=release,
        integrations=[DjangoIntegration(), CeleryIntegration()],
        # An error report must not become a copy of user data. sentry-sdk 3
        # replaced send_default_pii with per-category switches: no user
        # identity, cookies, bodies, query strings, SQL parameters or local
        # variables (a frame's locals can hold a password or token). Headers
        # stay, with the SDK's denylist masking Authorization and friends.
        # The request_id tag (middleware) links an event to our logs instead.
        data_collection={
            "user_info": False,
            "cookies": {"mode": "off"},
            "http_bodies": [],
            "url_query_params": {"mode": "off"},
            "database_query_data": False,
            "stack_frame_variables": False,
        },
        traces_sample_rate=traces_sample_rate,
        **kwargs,
    )
