"""POST /claims/{id}/adjust handler stub (Owner: Person B)."""

from typing import Any

from blanket_run.errors import NOT_IMPLEMENTED
from blanket_run.responses import err


def handle_adjust_claim(event: dict[str, Any], params: dict[str, str]) -> dict[str, Any]:
    """Adjust an active claim's quantity or acknowledge a shelter request change.

    TODO(person-b):
    1. Validate params['id'] and body ({qty} or {keep: true}).
    2. Fetch Claim and corresponding Request.
    3. If claim is not active -> 409 CLAIM_NOT_ACTIVE.
    4. If {keep: true}, update claim.requestVersion to current request.version.
    5. If {qty}, transactionally adjust Claim.qty, Stock.qty, and Requests.remaining,
       and sync Claim.requestVersion.
    6. Return 200 with updated {claim}.
    """
    del event, params
    return err(NOT_IMPLEMENTED, "POST /claims/{id}/adjust is not implemented yet", 501)
