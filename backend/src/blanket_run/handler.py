"""AWS Lambda entrypoint with all API routes pre-registered."""

from typing import Any

from blanket_run.handlers.claims_adjust import handle_adjust_claim
from blanket_run.handlers.claims_cancel import handle_cancel_claim
from blanket_run.handlers.claims_create import handle_create_claim
from blanket_run.handlers.claims_deliver import handle_deliver_claim
from blanket_run.handlers.overview import handle_get_overview
from blanket_run.handlers.requests import handle_put_request
from blanket_run.handlers.runs import handle_get_runs
from blanket_run.handlers.stock import handle_stock_delta
from blanket_run.router import Router


def build_router() -> Router:
    """Create and wire the application router once for all endpoints."""
    router = Router()
    router.register("GET", "/overview", handle_get_overview)
    router.register("POST", "/claims", handle_create_claim)
    router.register("POST", "/claims/{id}/adjust", handle_adjust_claim)
    router.register("POST", "/claims/{id}/deliver", handle_deliver_claim)
    router.register("POST", "/claims/{id}/cancel", handle_cancel_claim)
    router.register("PUT", "/requests/{shelterId}/{item}", handle_put_request)
    router.register("POST", "/stock/{pointId}/{item}/delta", handle_stock_delta)
    router.register("GET", "/runs", handle_get_runs)
    return router


_ROUTER = build_router()


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """AWS Lambda Function URL (payload format v2) entrypoint."""
    return _ROUTER.dispatch(event, context)
