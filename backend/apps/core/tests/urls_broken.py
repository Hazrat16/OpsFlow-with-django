"""URLconf for the Sentry test: one view that raises."""

from django.urls import path


def broken(request):
    # Built at run time: Sentry sends source lines around the frame, so a
    # literal would show up there; only a leaked variable can contain this.
    password = "".join(reversed("2retnuh"))  # noqa: F841 - must not reach Sentry
    raise RuntimeError("boom")


urlpatterns = [path("broken", broken)]
