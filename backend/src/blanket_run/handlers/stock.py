"""POST /stock/{pointId}/{item}/delta handler stub (Owner: Person C)."""

from typing import Any

from blanket_run.errors import NOT_IMPLEMENTED
from blanket_run.responses import err


def handle_stock_delta(event: dict[str, Any], params: dict[str, str]) -> dict[str, Any]:
    """Apply a non-zero integer delta to a drop-off point's stock.

    TODO(person-c):
    1. Validate pointId, item, and body {delta} (int_field(..., min_value=None, non_zero=True)).
    2. Conditionally update Stock.qty ensuring qty + delta >= 0 (use alias_names for #item).
    3. Map missing key -> 404 UNKNOWN_ITEM and negative resulting stock -> 409 STOCK_TOO_LOW.
    4. Append Activity entry and return 200 with updated {stock}.
    """
    del event, params
    return err(NOT_IMPLEMENTED, "POST /stock/{pointId}/{item}/delta is not implemented yet", 501)
