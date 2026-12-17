"""Unit tests for blanket_run.router and pre-wired handler stubs."""

import json

from blanket_run.errors import ApiError
from blanket_run.handler import lambda_handler
from blanket_run.responses import ok
from blanket_run.router import Router


def _event(method: str, path: str) -> dict:
    return {
        "rawPath": path,
        "requestContext": {"http": {"method": method}},
    }


def test_router_matches_static_and_param_routes() -> None:
    router = Router()
    router.register("GET", "/overview", lambda event, params: ok({"params": params}))
    router.register(
        "POST",
        "/claims/{id}/adjust",
        lambda event, params: ok({"id": params["id"]}),
    )

    resp1 = router.dispatch(_event("GET", "/overview"))
    assert resp1["statusCode"] == 200
    assert json.loads(resp1["body"]) == {"ok": True, "data": {"params": {}}}

    resp2 = router.dispatch(_event("POST", "/claims/abc-123/adjust"))
    assert resp2["statusCode"] == 200
    assert json.loads(resp2["body"]) == {"ok": True, "data": {"id": "abc-123"}}


def test_router_unquotes_path_params_and_normalizes_trailing_slash() -> None:
    router = Router()
    router.register(
        "PUT",
        "/requests/{shelterId}/{item}",
        lambda event, params: ok(params),
    )

    resp = router.dispatch(_event("PUT", "/requests/shelter%201/winter%20jackets/"))
    assert resp["statusCode"] == 200
    assert json.loads(resp["body"])["data"] == {
        "shelterId": "shelter 1",
        "item": "winter jackets",
    }


def test_router_returns_404_and_405() -> None:
    router = Router()
    router.register("GET", "/overview", lambda event, params: ok({}))

    not_found = router.dispatch(_event("GET", "/missing"))
    assert not_found["statusCode"] == 404
    assert json.loads(not_found["body"])["error"] == "NOT_FOUND"

    wrong_method = router.dispatch(_event("POST", "/overview"))
    assert wrong_method["statusCode"] == 405
    assert json.loads(wrong_method["body"])["error"] == "METHOD_NOT_ALLOWED"


def test_router_catches_api_error_with_extra() -> None:
    router = Router()

    def failing(event: dict, params: dict) -> dict:
        raise ApiError("STOCK_TOO_LOW", "Not enough blankets", 409, nextOption=None)

    router.register("POST", "/claims", failing)
    resp = router.dispatch(_event("POST", "/claims"))
    assert resp["statusCode"] == 409
    assert json.loads(resp["body"]) == {
        "ok": False,
        "error": "STOCK_TOO_LOW",
        "message": "Not enough blankets",
        "nextOption": None,
    }


def test_prewired_lambda_handler_routes_return_501_stubs() -> None:
    routes = [
        ("GET", "/overview"),
        ("POST", "/claims"),
        ("POST", "/claims/123/adjust"),
        ("POST", "/claims/123/deliver"),
        ("POST", "/claims/123/cancel"),
        ("PUT", "/requests/sh-1/blankets"),
        ("POST", "/stock/pt-1/blankets/delta"),
        ("GET", "/runs"),
    ]
    for method, path in routes:
        resp = lambda_handler(_event(method, path), None)
        assert resp["statusCode"] == 501
        body = json.loads(resp["body"])
        assert body["ok"] is False
        assert body["error"] == "NOT_IMPLEMENTED"
