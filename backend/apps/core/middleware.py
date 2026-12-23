import logging
import time

import sentry_sdk

from .request_id import new_request_id, reset_request_id, set_request_id

access_log = logging.getLogger("opsflow.access")


class RequestIDMiddleware:
    """First in MIDDLEWARE. For every request:

    * takes X-Request-ID from the proxy if valid, else makes one;
    * makes it available to all logging (and Celery tasks queued now);
    * tags Sentry events with it, and returns it in the response, so a
      user's bug report ("request id 3f2a...") leads straight to the logs;
    * writes one structured access-log line when the response is ready.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = new_request_id(request.headers.get("X-Request-ID"))
        token = set_request_id(request_id)
        sentry_sdk.get_isolation_scope().set_tag("request_id", request_id)
        started = time.perf_counter()
        try:
            response = self.get_response(request)
            response["X-Request-ID"] = request_id
            user = getattr(request, "user", None)
            access_log.info(
                "%s %s %s",
                request.method,
                request.path,
                response.status_code,
                extra={
                    "method": request.method,
                    # path only: query strings can carry tokens (?ticket=...)
                    "path": request.path,
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                    "user_id": str(user.pk) if user and user.is_authenticated else None,
                },
            )
            return response
        finally:
            reset_request_id(token)
