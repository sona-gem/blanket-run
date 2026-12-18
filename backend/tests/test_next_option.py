"""Unit tests for next_option pure selectors and DynamoDB loaders (TDD first)."""

from decimal import Decimal
from typing import Any

import boto3
import pytest
from moto import mock_aws

from blanket_run.next_option import (
    choose_after_need_failure,
    choose_after_stock_failure,
    suggest_after_need_failure,
    suggest_after_stock_failure,
)


def _stock(
    point_id: str, qty: int | Decimal, lat: float, lng: float, item: str = "blankets"
) -> dict:
    return {
        "pointId": point_id,
        "item": item,
        "qty": qty,
        "lat": lat,
        "lng": lng,
    }


def _req(
    shelter_id: str,
    remaining: int | Decimal,
    lat: float,
    lng: float,
    item: str = "blankets",
) -> dict:
    return {
        "shelterId": shelter_id,
        "item": item,
        "remaining": remaining,
        "lat": lat,
        "lng": lng,
    }


# --- Pure function tests: choose_after_stock_failure ---


def test_stock_failure_same_point_still_has_stock() -> None:
    rows = [
        _stock("pt-1", 4, 47.60, -122.33),
        _stock("pt-2", 20, 47.61, -122.33),
    ]
    result = choose_after_stock_failure("pt-1", "blankets", "sh-1", 10, rows)
    assert result == {
        "pointId": "pt-1",
        "shelterId": "sh-1",
        "item": "blankets",
        "qty": 4,
    }


def test_stock_failure_same_point_qty_capped_by_remaining() -> None:
    rows = [_stock("pt-1", 12, 47.60, -122.33)]
    result = choose_after_stock_failure("pt-1", "blankets", "sh-1", 5, rows)
    assert result == {
        "pointId": "pt-1",
        "shelterId": "sh-1",
        "item": "blankets",
        "qty": 5,
    }


def test_stock_failure_same_point_empty_picks_nearest_other_even_if_smaller_stock() -> None:
    rows = [
        _stock("pt-origin", 0, 47.6000, -122.3300),
        _stock("pt-near-small", 3, 47.6050, -122.3300),  # ~0.56 km away, smaller stock
        _stock("pt-far-large", 50, 47.7000, -122.3300),  # ~11.1 km away, larger stock
        _stock("pt-empty", 0, 47.6010, -122.3300),  # closer but 0 stock
    ]
    result = choose_after_stock_failure("pt-origin", "blankets", "sh-1", 10, rows)
    assert result == {
        "pointId": "pt-near-small",
        "shelterId": "sh-1",
        "item": "blankets",
        "qty": 3,
    }


def test_stock_failure_other_point_qty_capped_by_remaining() -> None:
    rows = [
        _stock("pt-origin", 0, 47.6000, -122.3300),
        _stock("pt-near", 25, 47.6100, -122.3300),
    ]
    result = choose_after_stock_failure("pt-origin", "blankets", "sh-1", 6, rows)
    assert result == {
        "pointId": "pt-near",
        "shelterId": "sh-1",
        "item": "blankets",
        "qty": 6,
    }


@pytest.mark.parametrize("remaining", [0, -3])
def test_stock_failure_zero_or_negative_remaining_returns_none(remaining: int) -> None:
    rows = [_stock("pt-1", 10, 47.60, -122.33)]
    assert choose_after_stock_failure("pt-1", "blankets", "sh-1", remaining, rows) is None


def test_stock_failure_unknown_point_returns_none() -> None:
    rows = [_stock("pt-other", 10, 47.60, -122.33)]
    assert choose_after_stock_failure("pt-missing", "blankets", "sh-1", 5, rows) is None


def test_stock_failure_distance_tie_is_deterministic() -> None:
    # Symmetric offsets from (0.0, 0.0) -> identical haversine distance.
    rows = [
        _stock("pt-origin", 0, 0.0, 0.0),
        _stock("pt-b", 5, 0.0, 0.1),
        _stock("pt-a", 7, 0.0, -0.1),
    ]
    result = choose_after_stock_failure("pt-origin", "blankets", "sh-1", 10, rows)
    assert result == {
        "pointId": "pt-a",
        "shelterId": "sh-1",
        "item": "blankets",
        "qty": 7,
    }


# --- Pure function tests: choose_after_need_failure ---


def test_need_failure_picks_nearest_other_shelter_and_caps_qty() -> None:
    stock_rows = [_stock("pt-1", 8, 47.6000, -122.3300)]
    request_rows = [
        _req("sh-failed", 0, 47.6005, -122.3300),
        _req("sh-near", 5, 47.6100, -122.3300),
        _req("sh-far", 20, 47.7000, -122.3300),
        _req("sh-zero", 0, 47.6020, -122.3300),
    ]
    result = choose_after_need_failure("pt-1", "blankets", "sh-failed", stock_rows, request_rows)
    assert result == {
        "pointId": "pt-1",
        "shelterId": "sh-near",
        "item": "blankets",
        "qty": 5,
    }


def test_need_failure_capped_by_point_qty() -> None:
    stock_rows = [_stock("pt-1", 3, 47.6000, -122.3300)]
    request_rows = [_req("sh-other", 15, 47.6100, -122.3300)]
    result = choose_after_need_failure("pt-1", "blankets", "sh-failed", stock_rows, request_rows)
    assert result == {
        "pointId": "pt-1",
        "shelterId": "sh-other",
        "item": "blankets",
        "qty": 3,
    }


def test_need_failure_no_other_shelter_returns_none() -> None:
    stock_rows = [_stock("pt-1", 10, 47.6000, -122.3300)]
    request_rows = [_req("sh-failed", 5, 47.6010, -122.3300)]
    assert (
        choose_after_need_failure("pt-1", "blankets", "sh-failed", stock_rows, request_rows) is None
    )


def test_need_failure_point_has_no_stock_or_unknown_returns_none() -> None:
    request_rows = [_req("sh-other", 5, 47.6100, -122.3300)]
    assert (
        choose_after_need_failure(
            "pt-1",
            "blankets",
            "sh-failed",
            [_stock("pt-1", 0, 47.60, -122.33)],
            request_rows,
        )
        is None
    )
    assert (
        choose_after_need_failure("pt-missing", "blankets", "sh-failed", [], request_rows) is None
    )


def test_need_failure_distance_tie_is_deterministic() -> None:
    stock_rows = [_stock("pt-1", 10, 0.0, 0.0)]
    request_rows = [
        _req("sh-b", 6, 0.0, 0.1),
        _req("sh-a", 4, 0.0, -0.1),
    ]
    result = choose_after_need_failure("pt-1", "blankets", "sh-failed", stock_rows, request_rows)
    assert result == {
        "pointId": "pt-1",
        "shelterId": "sh-a",
        "item": "blankets",
        "qty": 4,
    }


# --- Loader tests (Decimal handling, pagination, missing data, moto) ---


def _setup_moto_tables(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("STOCK_TABLE", "Stock")
    monkeypatch.setenv("REQUESTS_TABLE", "Requests")
    monkeypatch.setenv("CLAIMS_TABLE", "Claims")
    monkeypatch.setenv("ACTIVITY_TABLE", "Activity")

    ddb = boto3.resource("dynamodb", region_name="us-east-1")
    ddb.create_table(
        TableName="Stock",
        KeySchema=[
            {"AttributeName": "pointId", "KeyType": "HASH"},
            {"AttributeName": "item", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "pointId", "AttributeType": "S"},
            {"AttributeName": "item", "AttributeType": "S"},
        ],
        BillingMode="PAY_PER_REQUEST",
    )
    ddb.create_table(
        TableName="Requests",
        KeySchema=[
            {"AttributeName": "shelterId", "KeyType": "HASH"},
            {"AttributeName": "item", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "shelterId", "AttributeType": "S"},
            {"AttributeName": "item", "AttributeType": "S"},
        ],
        BillingMode="PAY_PER_REQUEST",
    )
    return {"stock": ddb.Table("Stock"), "requests": ddb.Table("Requests")}


def test_loaders_with_moto_decimals_and_missing_data(monkeypatch: pytest.MonkeyPatch) -> None:
    with mock_aws():
        tables = _setup_moto_tables(monkeypatch)
        tables["stock"].put_item(
            Item={
                "pointId": "pt-1",
                "item": "blankets",
                "qty": Decimal("0"),
                "lat": Decimal("47.6000"),
                "lng": Decimal("-122.3300"),
            }
        )
        tables["stock"].put_item(
            Item={
                "pointId": "pt-2",
                "item": "blankets",
                "qty": Decimal("7"),
                "lat": Decimal("47.6100"),
                "lng": Decimal("-122.3300"),
            }
        )
        tables["stock"].put_item(
            Item={
                "pointId": "pt-jackets",
                "item": "jackets",
                "qty": Decimal("99"),
                "lat": Decimal("47.6001"),
                "lng": Decimal("-122.3300"),
            }
        )
        tables["requests"].put_item(
            Item={
                "shelterId": "sh-1",
                "item": "blankets",
                "remaining": Decimal("5"),
                "lat": Decimal("47.6050"),
                "lng": Decimal("-122.3300"),
            }
        )
        tables["requests"].put_item(
            Item={
                "shelterId": "sh-2",
                "item": "blankets",
                "remaining": Decimal("9"),
                "lat": Decimal("47.6200"),
                "lng": Decimal("-122.3300"),
            }
        )

        # Stock failure loader picks pt-2 (ignoring jackets row)
        assert suggest_after_stock_failure("pt-1", "blankets", "sh-1") == {
            "pointId": "pt-2",
            "shelterId": "sh-1",
            "item": "blankets",
            "qty": 5,
        }
        # Need failure loader picks sh-1 for pt-2
        assert suggest_after_need_failure("pt-2", "blankets", "sh-2") == {
            "pointId": "pt-2",
            "shelterId": "sh-1",
            "item": "blankets",
            "qty": 5,
        }
        # Missing rows never raise and return None
        assert suggest_after_stock_failure("pt-1", "blankets", "sh-missing") is None
        assert suggest_after_need_failure("pt-missing", "blankets", "sh-1") is None


def test_loader_scan_follows_last_evaluated_key(monkeypatch: pytest.MonkeyPatch) -> None:
    scan_calls: list[dict[str, Any]] = []

    class FakeRequestsTable:
        def get_item(self, *, Key: dict[str, Any], ConsistentRead: bool = False) -> dict[str, Any]:
            assert ConsistentRead is True
            return {
                "Item": {
                    "shelterId": Key["shelterId"],
                    "item": Key["item"],
                    "remaining": Decimal("6"),
                }
            }

    class FakeStockTable:
        def scan(self, **kwargs: Any) -> dict[str, Any]:
            assert kwargs.get("ConsistentRead") is True
            assert "FilterExpression" in kwargs
            scan_calls.append(kwargs)
            if "ExclusiveStartKey" not in kwargs:
                return {
                    "Items": [
                        _stock("pt-origin", Decimal("0"), Decimal("47.60"), Decimal("-122.33"))
                    ],
                    "LastEvaluatedKey": {"pointId": "pt-origin", "item": "blankets"},
                }
            return {
                "Items": [_stock("pt-page2", Decimal("4"), Decimal("47.61"), Decimal("-122.33"))],
            }

    class FakeResource:
        def Table(self, name: str) -> Any:
            return FakeRequestsTable() if name == "Requests" else FakeStockTable()

    monkeypatch.setattr("blanket_run.next_option.get_ddb_resource", lambda: FakeResource())
    monkeypatch.setattr(
        "blanket_run.next_option.get_table_names",
        lambda: {
            "stock": "Stock",
            "requests": "Requests",
            "claims": "Claims",
            "activity": "Activity",
        },
    )

    result = suggest_after_stock_failure("pt-origin", "blankets", "sh-1")
    assert len(scan_calls) == 2
    assert scan_calls[1]["ExclusiveStartKey"] == {"pointId": "pt-origin", "item": "blankets"}
    assert result == {
        "pointId": "pt-page2",
        "shelterId": "sh-1",
        "item": "blankets",
        "qty": 4,
    }
