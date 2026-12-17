"""GET /runs handler stub (Owner: Person B)."""

from typing import Any

from blanket_run.errors import NOT_IMPLEMENTED
from blanket_run.responses import err


def handle_get_runs(event: dict[str, Any], params: dict[str, str]) -> dict[str, Any]:
    """List runs for a volunteer, flagging mid-route shelter request changes.

    TODO(person-b):
    1. Read queryStringParameters['volunteer'] (400 INVALID_INPUT if missing/empty).
    2. Scan Claims for volunteer (acceptable at hackathon demo scale; see ARCHITECTURE.md).
    3. Batch/lookup matching Requests and compute changed = (claim.requestVersion < request.version)
       and lastChange from the Request.
    4. Return 200 with {runs: [...]}.
    """
    del event, params
    return err(NOT_IMPLEMENTED, "GET /runs is not implemented yet", 501)
