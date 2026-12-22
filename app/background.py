"""Run slow side work (e.g. SES email) after the response, so the user isn't kept waiting."""

import logging
import threading
from collections.abc import Callable

from flask import copy_current_request_context, current_app, has_request_context

logger = logging.getLogger(__name__)


def run_after_response(
    func: Callable[[], None], description: str
) -> threading.Thread | None:
    """Run ``func`` in a background thread with a copy of the current request context.

    ``url_for(..., _external=True)`` keeps working there, but the thread gets its own
    app context and database session: ``func`` must load what it needs by id, not
    reuse ORM objects from the request. Exceptions are logged, never raised.

    Runs inline (returning None) when ``BACKGROUND_TASKS`` is off, as in tests, or
    outside a request. Otherwise returns the started thread.
    """

    def _run() -> None:
        try:
            func()
        except Exception:
            logger.exception("Background task failed: %s", description)

    if (
        not current_app.config.get("BACKGROUND_TASKS", True)
        or not has_request_context()
    ):
        _run()
        return None

    # Not a daemon: a worker shutting down lets an in-flight email finish
    thread = threading.Thread(
        target=copy_current_request_context(_run), name=f"bg: {description}"
    )
    thread.start()
    return thread
