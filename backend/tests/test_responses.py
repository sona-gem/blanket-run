"""Unit tests for blanket_run.responses."""

import json
from decimal import Decimal

from blanket_run.responses import err, ok


def test_ok_encodes_decimals_cleanly() -> None:
    resp = ok(
        {
            "qty": Decimal("12"),
            "lat": Decimal("47.6062"),
            "lng": Decimal("-122.3321"),
            "nested": [Decimal("0"), Decimal("3.5")],
        },
        status=201,
    )
    assert resp["statusCode"] == 201
    assert resp["headers"] == {"Content-Type": "application/json"}

    body = json.loads(resp["body"])
    assert body == {
        "ok": True,
        "data": {
            "qty": 12,
            "lat": 47.6062,
            "lng": -122.3321,
            "nested": [0, 3.5],
        },
    }
    assert type(body["data"]["qty"]) is int
    assert type(body["data"]["nested"][0]) is int
    assert type(body["data"]["lat"]) is float


def test_err_includes_extra_fields() -> None:
    resp = err(
        "STOCK_TOO_LOW",
        "Only 4 blankets left",
        409,
        nextOption={"pointId": "pt-2", "shelterId": "sh-1", "item": "blankets", "qty": 4},
    )
    assert resp["statusCode"] == 409
    assert json.loads(resp["body"]) == {
        "ok": False,
        "error": "STOCK_TOO_LOW",
        "message": "Only 4 blankets left",
        "nextOption": {
            "pointId": "pt-2",
            "shelterId": "sh-1",
            "item": "blankets",
            "qty": 4,
        },
    }
