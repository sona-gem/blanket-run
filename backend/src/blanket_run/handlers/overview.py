"""GET /overview handler stub (Owner: Person C)."""

from typing import Any

from blanket_run.errors import NOT_IMPLEMENTED
from blanket_run.responses import err


def handle_get_overview(event: dict[str, Any], params: dict[str, str]) -> dict[str, Any]:
    """Return full snapshot of stock, requests, claims, and recent activity.

    TODO(person-c):
    1. Scan Stock, Requests, Claims, and query/scan recent Activity items.
    2. Return 200 with {stock, requests, claims, activity}.
    """
    del event, params
    return err(NOT_IMPLEMENTED, "GET /overview is not implemented yet", 501)
