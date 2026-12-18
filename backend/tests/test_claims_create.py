"""Unit tests for POST /claims failure-handling logic and handler (TDD first)."""

import json
from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock

import boto3
import pytest
from botocore.exceptions import ClientError
from moto import mock_aws

from blanket_run.handler import lambda_handler
from blanket_run.handlers.claims_create import (
    handle_create_claim,
    resolve_transaction_cancellation,
)

CLAIM_ID = "550e8400-e29b-41d4-a716-446655440000"


def _tx_canceled_error(reasons: list[dict[str, Any]]) -> ClientError:
    return ClientError(
        {
            "Error": {
                "Code": "TransactionCanceledException",
                "Message": "Transaction cancelled",
            },
            "CancellationReasons": reasons,
        },
        "TransactWriteItems",
    )


def _post_claims_event(body: dict[str, Any] | str) -> dict[str, Any]:
    return {
        "rawPath": "/claims",
        "requestContext": {"http": {"method": "POST"}},
        "body": body if isinstance(body, str) else json.dumps(body),
    }


def _setup_tables(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, dict[str, Any]]:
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
    ddb.create_table(
        TableName="Claims",
        KeySchema=[{"AttributeName": "claimId", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "claimId", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    ddb.create_table(
        TableName="Activity",
        KeySchema=[
            {"AttributeName": "feed", "KeyType": "HASH"},
            {"AttributeName": "sk", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "feed", "AttributeType": "S"},
            {"AttributeName": "sk", "AttributeType": "S"},
        ],
        BillingMode="PAY_PER_REQUEST",
    )
    return ddb, {
        "stock": ddb.Table("Stock"),
        "requests": ddb.Table("Requests"),
        "claims": ddb.Table("Claims"),
        "activity": ddb.Table("Activity"),
    }


# --- Failure-handling tests using fabricated CancellationReasons lists ---


def test_cancellation_action_2_duplicate_takes_precedence_over_other_reasons() -> None:
    existing_claim = {
        "claimId": CLAIM_ID,
        "pointId": "pt-1",
        "item": "blankets",
        "originalQty": 5,
        "qty": 5,
        "shelterId": "sh-1",
        "volunteer": "Alex",
        "requestVersion": 1,
        "status": "claimed",
        "createdAt": "2026-12-15T00:00:00+00:00",
    }
    claims_table = MagicMock()
    claims_table.get_item.return_value = {"Item": existing_claim}
    requests_table = MagicMock()

    # Even if action 0 or 1 also show errors, action 2 failing must win first.
    reasons = [
        {"Code": "ConditionalCheckFailed"},
        {"Code": "TransactionConflict"},
        {"Code": "ConditionalCheckFailed"},
    ]
    decision = resolve_transaction_cancellation(
        _tx_canceled_error(reasons),
        reasons,
        attempt=1,
        max_attempts=3,
        claims_table=claims_table,
        requests_table=requests_table,
        claim_id=CLAIM_ID,
        point_id="pt-1",
        shelter_id="sh-1",
        item="blankets",
        qty=5,
        expected_version=1,
    )

    assert decision.action == "return"
    assert decision.response is not None
    assert decision.response["statusCode"] == 200
    body = json.loads(decision.response["body"])
    assert body == {"ok": True, "data": {"claim": existing_claim}}
    claims_table.get_item.assert_called_once_with(
        Key={"claimId": CLAIM_ID},
        ConsistentRead=True,
    )


@pytest.mark.parametrize(
    "transient_code",
    ["TransactionConflict", "ThrottlingError", "ProvisionedThroughputExceeded"],
)
def test_cancellation_transient_errors_retry_then_503(transient_code: str) -> None:
    reasons = [
        {"Code": "ConditionalCheckFailed", "Item": {"qty": {"N": "2"}}},
        {"Code": transient_code},
        {"Code": "None"},
    ]
    exc = _tx_canceled_error(reasons)
    claims_table = MagicMock()
    requests_table = MagicMock()

    # Attempt 1 (< max_attempts=3): transient check precedes action 0 check.
    d1 = resolve_transaction_cancellation(
        exc,
        reasons,
        attempt=1,
        max_attempts=3,
        claims_table=claims_table,
        requests_table=requests_table,
        claim_id=CLAIM_ID,
        point_id="pt-1",
        shelter_id="sh-1",
        item="blankets",
        qty=5,
        expected_version=1,
    )
    assert d1.action == "retry_backoff"
    assert d1.response is None

    # Attempt 3 (== max_attempts): returns 503 RETRY_LATER.
    d3 = resolve_transaction_cancellation(
        exc,
        reasons,
        attempt=3,
        max_attempts=3,
        claims_table=claims_table,
        requests_table=requests_table,
        claim_id=CLAIM_ID,
        point_id="pt-1",
        shelter_id="sh-1",
        item="blankets",
        qty=5,
        expected_version=1,
    )
    assert d3.action == "return"
    assert d3.response is not None
    assert d3.response["statusCode"] == 503
    assert json.loads(d3.response["body"])["error"] == "RETRY_LATER"


def test_cancellation_action_0_failed_with_all_old_returns_409_stock_too_low() -> None:
    reasons = [
        {
            "Code": "ConditionalCheckFailed",
            "Item": {
                "pointId": {"S": "pt-1"},
                "item": {"S": "blankets"},
                "qty": {"N": "3"},
            },
        },
        {"Code": "None"},
        {"Code": "None"},
    ]
    decision = resolve_transaction_cancellation(
        _tx_canceled_error(reasons),
        reasons,
        attempt=1,
        max_attempts=3,
        claims_table=MagicMock(),
        requests_table=MagicMock(),
        claim_id=CLAIM_ID,
        point_id="pt-1",
        shelter_id="sh-1",
        item="blankets",
        qty=10,
        expected_version=1,
    )
    assert decision.action == "return"
    assert decision.response is not None
    assert decision.response["statusCode"] == 409
    body = json.loads(decision.response["body"])
    assert body["ok"] is False
    assert body["error"] == "STOCK_TOO_LOW"
    assert body["available"] == 3


def test_cancellation_action_0_failed_without_old_item_returns_404_unknown_item() -> None:
    reasons = [
        {"Code": "ConditionalCheckFailed"},
        {"Code": "None"},
        {"Code": "None"},
    ]
    decision = resolve_transaction_cancellation(
        _tx_canceled_error(reasons),
        reasons,
        attempt=1,
        max_attempts=3,
        claims_table=MagicMock(),
        requests_table=MagicMock(),
        claim_id=CLAIM_ID,
        point_id="pt-missing",
        shelter_id="sh-1",
        item="blankets",
        qty=10,
        expected_version=1,
    )
    assert decision.action == "return"
    assert decision.response is not None
    assert decision.response["statusCode"] == 404
    assert json.loads(decision.response["body"])["error"] == "UNKNOWN_ITEM"


def test_cancellation_action_1_version_changed_retries_with_new_version() -> None:
    reasons = [
        {"Code": "None"},
        {"Code": "ConditionalCheckFailed"},
        {"Code": "None"},
    ]
    requests_table = MagicMock()
    requests_table.get_item.return_value = {
        "Item": {
            "shelterId": "sh-1",
            "item": "blankets",
            "remaining": Decimal("20"),
            "version": Decimal("2"),
        }
    }

    decision = resolve_transaction_cancellation(
        _tx_canceled_error(reasons),
        reasons,
        attempt=1,
        max_attempts=3,
        claims_table=MagicMock(),
        requests_table=requests_table,
        claim_id=CLAIM_ID,
        point_id="pt-1",
        shelter_id="sh-1",
        item="blankets",
        qty=5,
        expected_version=1,
    )
    assert decision.action == "retry_version"
    assert decision.new_version == 2
    requests_table.get_item.assert_called_once_with(
        Key={"shelterId": "sh-1", "item": "blankets"},
        ConsistentRead=True,
    )


def test_cancellation_action_1_same_version_returns_409_exceeds_need() -> None:
    reasons = [
        {"Code": "None"},
        {"Code": "ConditionalCheckFailed"},
        {"Code": "None"},
    ]
    requests_table = MagicMock()
    requests_table.get_item.return_value = {
        "Item": {
            "shelterId": "sh-1",
            "item": "blankets",
            "remaining": Decimal("2"),
            "version": Decimal("1"),
        }
    }

    decision = resolve_transaction_cancellation(
        _tx_canceled_error(reasons),
        reasons,
        attempt=1,
        max_attempts=3,
        claims_table=MagicMock(),
        requests_table=requests_table,
        claim_id=CLAIM_ID,
        point_id="pt-1",
        shelter_id="sh-1",
        item="blankets",
        qty=5,
        expected_version=1,
    )
    assert decision.action == "return"
    assert decision.response is not None
    assert decision.response["statusCode"] == 409
    assert json.loads(decision.response["body"])["error"] == "EXCEEDS_NEED"


def test_cancellation_anything_else_reraises() -> None:
    reasons = [
        {"Code": "ValidationError"},
        {"Code": "None"},
        {"Code": "None"},
    ]
    exc = _tx_canceled_error(reasons)
    with pytest.raises(ClientError) as exc_info:
        resolve_transaction_cancellation(
            exc,
            reasons,
            attempt=1,
            max_attempts=3,
            claims_table=MagicMock(),
            requests_table=MagicMock(),
            claim_id=CLAIM_ID,
            point_id="pt-1",
            shelter_id="sh-1",
            item="blankets",
            qty=5,
            expected_version=1,
        )
    assert exc_info.value is exc


# --- End-to-end handler tests (validation + moto DynamoDB) ---


@pytest.mark.parametrize("bad_qty", [True, False, 1.5, "5", 0, -2])
def test_create_claim_rejects_invalid_qty(bad_qty: Any) -> None:
    event = _post_claims_event(
        {
            "claimId": CLAIM_ID,
            "pointId": "pt-1",
            "item": "blankets",
            "qty": bad_qty,
            "shelterId": "sh-1",
            "volunteer": "Alex",
        }
    )
    resp = lambda_handler(event, None)
    assert resp["statusCode"] == 400
    assert json.loads(resp["body"])["error"] == "INVALID_INPUT"


def test_create_claim_success_and_idempotent_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    with mock_aws():
        _, tables = _setup_tables(monkeypatch)
        tables["stock"].put_item(
            Item={
                "pointId": "pt-1",
                "item": "blankets",
                "qty": 12,
                "pointName": "North Hub",
                "lat": Decimal("47.61"),
                "lng": Decimal("-122.33"),
            }
        )
        tables["requests"].put_item(
            Item={
                "shelterId": "sh-1",
                "item": "blankets",
                "needed": 20,
                "fulfilled": 0,
                "remaining": 15,
                "version": 1,
                "shelterName": "Downtown Shelter",
                "lat": Decimal("47.60"),
                "lng": Decimal("-122.32"),
                "lastChange": None,
            }
        )

        event = _post_claims_event(
            {
                "claimId": CLAIM_ID,
                "pointId": "pt-1",
                "item": "blankets",
                "qty": 5,
                "shelterId": "sh-1",
                "volunteer": "Alex",
            }
        )

        resp1 = handle_create_claim(event, {})
        assert resp1["statusCode"] == 201
        claim = json.loads(resp1["body"])["data"]["claim"]
        assert claim["claimId"] == CLAIM_ID
        assert claim["qty"] == 5
        assert claim["originalQty"] == 5
        assert claim["requestVersion"] == 1
        assert claim["status"] == "claimed"

        # Stock and Requests updated atomically
        assert (
            tables["stock"].get_item(Key={"pointId": "pt-1", "item": "blankets"})["Item"]["qty"]
            == 7
        )
        assert (
            tables["requests"].get_item(Key={"shelterId": "sh-1", "item": "blankets"})["Item"][
                "remaining"
            ]
            == 10
        )

        # Activity row written best-effort
        activities = tables["activity"].scan()["Items"]
        assert len(activities) == 1
        assert activities[0]["kind"] == "claim_created"

        # Repeated claimId returns 200 with existing claim without decrementing again
        resp2 = handle_create_claim(event, {})
        assert resp2["statusCode"] == 200
        assert json.loads(resp2["body"])["data"]["claim"] == claim
        assert (
            tables["stock"].get_item(Key={"pointId": "pt-1", "item": "blankets"})["Item"]["qty"]
            == 7
        )


def test_create_claim_missing_request_returns_404(monkeypatch: pytest.MonkeyPatch) -> None:
    with mock_aws():
        _setup_tables(monkeypatch)
        event = _post_claims_event(
            {
                "claimId": CLAIM_ID,
                "pointId": "pt-1",
                "item": "blankets",
                "qty": 5,
                "shelterId": "sh-missing",
                "volunteer": "Alex",
            }
        )
        resp = handle_create_claim(event, {})
        assert resp["statusCode"] == 404
        assert json.loads(resp["body"])["error"] == "UNKNOWN_ITEM"


def test_create_claim_activity_failure_is_best_effort(monkeypatch: pytest.MonkeyPatch) -> None:
    with mock_aws():
        _, tables = _setup_tables(monkeypatch)
        tables["stock"].put_item(Item={"pointId": "pt-1", "item": "blankets", "qty": 10})
        tables["requests"].put_item(
            Item={
                "shelterId": "sh-1",
                "item": "blankets",
                "needed": 10,
                "fulfilled": 0,
                "remaining": 10,
                "version": 1,
            }
        )
        # Delete Activity table so PutItem fails after transaction succeeds
        tables["activity"].delete()

        event = _post_claims_event(
            {
                "claimId": CLAIM_ID,
                "pointId": "pt-1",
                "item": "blankets",
                "qty": 4,
                "shelterId": "sh-1",
                "volunteer": "Alex",
            }
        )
        resp = handle_create_claim(event, {})
        assert resp["statusCode"] == 201


def test_create_claim_stock_too_low_returns_409_with_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with mock_aws():
        _, tables = _setup_tables(monkeypatch)
        tables["stock"].put_item(Item={"pointId": "pt-1", "item": "blankets", "qty": 3})
        tables["requests"].put_item(
            Item={
                "shelterId": "sh-1",
                "item": "blankets",
                "needed": 10,
                "fulfilled": 0,
                "remaining": 10,
                "version": 1,
            }
        )

        event = _post_claims_event(
            {
                "claimId": CLAIM_ID,
                "pointId": "pt-1",
                "item": "blankets",
                "qty": 5,
                "shelterId": "sh-1",
                "volunteer": "Alex",
            }
        )
        resp = handle_create_claim(event, {})
        assert resp["statusCode"] == 409
        body = json.loads(resp["body"])
        assert body["error"] == "STOCK_TOO_LOW"
        assert body["available"] == 3
        assert body["nextOption"] == {
            "pointId": "pt-1",
            "shelterId": "sh-1",
            "item": "blankets",
            "qty": 3,
        }


def test_create_claim_missing_stock_returns_404_unknown_item(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with mock_aws():
        _, tables = _setup_tables(monkeypatch)
        tables["requests"].put_item(
            Item={
                "shelterId": "sh-1",
                "item": "blankets",
                "needed": 10,
                "fulfilled": 0,
                "remaining": 10,
                "version": 1,
            }
        )

        event = _post_claims_event(
            {
                "claimId": CLAIM_ID,
                "pointId": "pt-missing",
                "item": "blankets",
                "qty": 5,
                "shelterId": "sh-1",
                "volunteer": "Alex",
            }
        )
        resp = handle_create_claim(event, {})
        assert resp["statusCode"] == 404
        assert json.loads(resp["body"])["error"] == "UNKNOWN_ITEM"


def test_create_claim_exceeds_need_returns_409(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with mock_aws():
        _, tables = _setup_tables(monkeypatch)
        tables["stock"].put_item(
            Item={"pointId": "pt-1", "item": "blankets", "qty": 20, "lat": 9, "lng": 76}
        )
        tables["requests"].put_item(
            Item={"shelterId": "sh-2", "item": "blankets", "remaining": 6, "lat": 9, "lng": 77}
        )
        tables["requests"].put_item(
            Item={
                "shelterId": "sh-1",
                "item": "blankets",
                "needed": 10,
                "fulfilled": 8,
                "remaining": 2,
                "version": 1,
            }
        )

        event = _post_claims_event(
            {
                "claimId": CLAIM_ID,
                "pointId": "pt-1",
                "item": "blankets",
                "qty": 5,
                "shelterId": "sh-1",
                "volunteer": "Alex",
            }
        )
        resp = handle_create_claim(event, {})
        assert resp["statusCode"] == 409
        body = json.loads(resp["body"])
        assert body["error"] == "EXCEEDS_NEED"
        assert body["remaining"] == 2
        assert body["nextOption"] == {
            "pointId": "pt-1",
            "shelterId": "sh-2",
            "item": "blankets",
            "qty": 6,
        }
