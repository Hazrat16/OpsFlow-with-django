"""The gunicorn worker class (Step 8.3)."""

from uvicorn_worker import UvicornWorker


class OpsFlowUvicornWorker(UvicornWorker):
    CONFIG_KWARGS = {
        **UvicornWorker.CONFIG_KWARGS,
        # Django has no ASGI lifespan handler; "off" skips a startup probe
        # that only logs "unsupported".
        "lifespan": "off",
        # No "server: uvicorn" header telling scanners what to try.
        "server_header": False,
    }
