"""PUT /requests/{shelterId}/{item} handler stub (Owner: Person B)."""

from typing import Any

from blanket_run.errors import NOT_IMPLEMENTED
from blanket_run.responses import err


def handle_put_request(event: dict[str, Any], params: dict[str, str]) -> dict[str, Any]:
    """Update a shelter's needed quantity and bump request version.

    TODO(person-b):
    1. Validate shelterId, item, and body {needed} (int_field).
    2. Fetch existing Request (404 UNKNOWN_ITEM if missing).
    3. Recompute remaining = needed - fulfilled - active_claimed_qty, increment version,
       and set lastChange summary string.
    4. Write Activity entry (and optionally publish SNS notification).
    5. Return 200 with updated {request}.
    """
    del event, params
    return err(NOT_IMPLEMENTED, "PUT /requests/{shelterId}/{item} is not implemented yet", 501)
