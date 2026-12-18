"""Unit tests for best-effort SNS notifications and handler integration."""

import json
import logging
from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock

import boto3
import pytest
from botocore.exceptions import ClientError
from moto import mock_aws

from blanket_run import notifications
from blanket_run.errors import ApiError
from blanket_run.handlers import claims_create, requests

CLAIM_ID = "550e8400-e29b-41d4-a716-446655440000"
TOPIC_ARN = "arn:aws:sns:us-east-1:123456789012:blanket-run-alerts"


def _setup_ddb(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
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
    return {
        "stock": ddb.Table("Stock"),
        "requests": ddb.Table("Requests"),
        "claims": ddb.Table("Claims"),
        "activity": ddb.Table("Activity"),
    }


def _seed_claim_tables(tables: dict[str, Any], *, stock_qty: int = 10, remaining: int = 10) -> None:
    tables["stock"].put_item(Item={"pointId": "pt-1", "item": "blankets", "qty": stock_qty})
    tables["requests"].put_item(
        Item={
            "shelterId": "sh-1",
            "item": "blankets",
            "shelterName": "St Mary's Night Shelter",
            "lat": Decimal("9.5985"),
            "lng": Decimal("76.5260"),
            "needed": 10,
            "fulfilled": 10 - remaining,
            "remaining": remaining,
            "version": 1,
        }
    )


def _claim_event(qty: int = 4, claim_id: str = CLAIM_ID) -> dict[str, Any]:
    return {
        "rawPath": "/claims",
        "requestContext": {"http": {"method": "POST"}},
        "body": json.dumps(
            {
                "claimId": claim_id,
                "pointId": "pt-1",
                "item": "blankets",
                "qty": qty,
                "shelterId": "sh-1",
                "volunteer": "Alex",
            }
        ),
    }


def _mock_sns(monkeypatch: pytest.MonkeyPatch, *, error: Exception | None = None) -> MagicMock:
    monkeypatch.setenv("SNS_TOPIC_ARN", TOPIC_ARN)
    sns_client = MagicMock()
    if error is not None:
        sns_client.publish.side_effect = error
    monkeypatch.setattr(notifications, "get_sns_client", lambda: sns_client)
    return sns_client


# --- notifications.py unit tests ---


def test_publish_notification_skips_when_topic_arn_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SNS_TOPIC_ARN", raising=False)
    sns_client = MagicMock()
    monkeypatch.setattr(notifications, "get_sns_client", lambda: sns_client)

    assert notifications.publish_notification("Subject", "Body") is False
    sns_client.publish.assert_not_called()

    monkeypatch.setenv("SNS_TOPIC_ARN", "   ")
    assert notifications.publish_notification("Subject", "Body") is False
    sns_client.publish.assert_not_called()


def test_publish_notification_publishes_with_sanitized_subject(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sns_client = _mock_sns(monkeypatch)
    long_subject = "Blanket Run:\n" + ("x" * 120)

    sent = notifications.publish_notification(long_subject, "Hello world")

    assert sent is True
    sns_client.publish.assert_called_once()
    kwargs = sns_client.publish.call_args.kwargs
    assert kwargs["TopicArn"] == TOPIC_ARN
    assert "\n" not in kwargs["Subject"]
    assert len(kwargs["Subject"]) == 100
    assert kwargs["Message"] == "Hello world"


def test_publish_notification_logs_and_returns_false_on_error(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    client_error = ClientError(
        {"Error": {"Code": "AuthorizationError", "Message": "Access denied"}},
        "Publish",
    )
    _mock_sns(monkeypatch, error=client_error)

    with caplog.at_level(logging.WARNING):
        sent = notifications.publish_notification("Blanket Run: Alert", "Details")

    assert sent is False
    assert "Failed to publish SNS notification" in caplog.text
    assert TOPIC_ARN not in caplog.text


# --- POST /claims SNS integration tests ---


def test_create_claim_publishes_sns_on_success(monkeypatch: pytest.MonkeyPatch) -> None:
    with mock_aws():
        tables = _setup_ddb(monkeypatch)
        _seed_claim_tables(tables)
        sns_client = _mock_sns(monkeypatch)

        resp = claims_create.handle_create_claim(_claim_event(qty=4), {})

        assert resp["statusCode"] == 201
        sns_client.publish.assert_called_once()
        kwargs = sns_client.publish.call_args.kwargs
        assert kwargs["TopicArn"] == TOPIC_ARN
        assert "4" in kwargs["Message"]
        assert "blankets" in kwargs["Message"]
        assert "pt-1" in kwargs["Message"]
        assert "sh-1" in kwargs["Message"]
        assert "Alex" in kwargs["Message"]


def test_create_claim_succeeds_even_when_sns_fails(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with mock_aws():
        tables = _setup_ddb(monkeypatch)
        _seed_claim_tables(tables, stock_qty=10, remaining=10)
        _mock_sns(monkeypatch, error=RuntimeError("SNS unavailable"))

        with caplog.at_level(logging.WARNING):
            resp = claims_create.handle_create_claim(_claim_event(qty=4), {})

        assert resp["statusCode"] == 201
        assert "Failed to publish SNS notification" in caplog.text
        stock_row = tables["stock"].get_item(
            Key={"pointId": "pt-1", "item": "blankets"}, ConsistentRead=True
        )["Item"]
        claim_row = (
            tables["claims"].get_item(Key={"claimId": CLAIM_ID}, ConsistentRead=True).get("Item")
        )
        assert stock_row["qty"] == 6
        assert claim_row is not None
        assert claim_row["qty"] == 4


def test_create_claim_does_not_publish_on_duplicate_or_business_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with mock_aws():
        tables = _setup_ddb(monkeypatch)
        _seed_claim_tables(tables, stock_qty=3, remaining=2)
        sns_client = _mock_sns(monkeypatch)

        # 409 STOCK_TOO_LOW -> no notification
        low_resp = claims_create.handle_create_claim(_claim_event(qty=5), {})
        assert low_resp["statusCode"] == 409
        sns_client.publish.assert_not_called()

        # 409 EXCEEDS_NEED -> no notification
        need_resp = claims_create.handle_create_claim(_claim_event(qty=3), {})
        assert need_resp["statusCode"] == 409
        sns_client.publish.assert_not_called()

        # Valid 201 claim -> 1 notification; duplicate retry -> still 1 total
        ok_resp = claims_create.handle_create_claim(_claim_event(qty=2), {})
        assert ok_resp["statusCode"] == 201
        assert sns_client.publish.call_count == 1

        dup_resp = claims_create.handle_create_claim(_claim_event(qty=2), {})
        assert dup_resp["statusCode"] == 200
        assert sns_client.publish.call_count == 1


def test_create_claim_transaction_conflict_retries_and_503_do_not_double_notify(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with mock_aws():
        tables = _setup_ddb(monkeypatch)
        _seed_claim_tables(tables, stock_qty=10, remaining=10)
        sns_client = _mock_sns(monkeypatch)

        real_resource = boto3.resource("dynamodb", region_name="us-east-1")
        real_client = real_resource.meta.client

        conflict_err = ClientError(
            {
                "Error": {
                    "Code": "TransactionCanceledException",
                    "Message": "Conflict",
                },
                "CancellationReasons": [
                    {"Code": "TransactionConflict"},
                    {"Code": "None"},
                    {"Code": "None"},
                ],
            },
            "TransactWriteItems",
        )

        # Fail all 3 attempts -> 503 RETRY_LATER, 0 notifications
        failing_client = MagicMock()
        failing_client.transact_write_items.side_effect = conflict_err
        monkeypatch.setattr(claims_create, "get_ddb_resource", lambda: real_resource)
        monkeypatch.setattr(claims_create, "get_ddb_client", lambda _res=None: failing_client)

        resp_503 = claims_create.handle_create_claim(
            _claim_event(qty=2), {}, sleep_fn=lambda _s: None
        )
        assert resp_503["statusCode"] == 503
        sns_client.publish.assert_not_called()

        # Conflict once, then succeed -> exactly 1 notification
        calls = 0

        def conflict_once(**kwargs: Any) -> Any:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise conflict_err
            return real_client.transact_write_items(**kwargs)

        flaky_client = MagicMock()
        flaky_client.transact_write_items.side_effect = conflict_once
        monkeypatch.setattr(claims_create, "get_ddb_client", lambda _res=None: flaky_client)

        resp_201 = claims_create.handle_create_claim(
            _claim_event(qty=2), {}, sleep_fn=lambda _s: None
        )
        assert resp_201["statusCode"] == 201
        sns_client.publish.assert_called_once()


# --- PUT /requests/{shelterId}/{item} SNS integration tests ---


def test_put_request_publishes_sns_on_success(monkeypatch: pytest.MonkeyPatch) -> None:
    with mock_aws():
        tables = _setup_ddb(monkeypatch)
        _seed_claim_tables(tables, stock_qty=10, remaining=8)
        sns_client = _mock_sns(monkeypatch)

        resp = requests.handle_put_request(
            {"body": json.dumps({"needed": 25})},
            {"shelterId": "sh-1", "item": "blankets"},
        )

        assert resp["statusCode"] == 200
        sns_client.publish.assert_called_once()
        kwargs = sns_client.publish.call_args.kwargs
        assert kwargs["TopicArn"] == TOPIC_ARN
        assert "St Mary's Night Shelter" in kwargs["Message"]
        assert "sh-1" in kwargs["Message"]
        assert "blankets" in kwargs["Message"]
        assert "10 to 25" in kwargs["Message"]


def test_put_request_succeeds_even_when_sns_fails(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with mock_aws():
        tables = _setup_ddb(monkeypatch)
        _seed_claim_tables(tables, stock_qty=10, remaining=8)
        _mock_sns(monkeypatch, error=RuntimeError("SNS down"))

        with caplog.at_level(logging.WARNING):
            resp = requests.handle_put_request(
                {"body": json.dumps({"needed": 15})},
                {"shelterId": "sh-1", "item": "blankets"},
            )

        assert resp["statusCode"] == 200
        assert "Failed to publish SNS notification" in caplog.text
        row = tables["requests"].get_item(
            Key={"shelterId": "sh-1", "item": "blankets"}, ConsistentRead=True
        )["Item"]
        assert row["needed"] == 15
        assert row["version"] == 2


def test_put_request_does_not_publish_on_failures_or_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with mock_aws():
        tables = _setup_ddb(monkeypatch)
        _seed_claim_tables(tables, stock_qty=10, remaining=6)
        sns_client = _mock_sns(monkeypatch)

        # 400 INVALID_INPUT (needed < fulfilled=4) -> no notification
        with pytest.raises(ApiError) as invalid:
            requests.handle_put_request(
                {"body": json.dumps({"needed": 3})},
                {"shelterId": "sh-1", "item": "blankets"},
            )
        assert invalid.value.code == "INVALID_INPUT"
        sns_client.publish.assert_not_called()

        # 404 UNKNOWN_ITEM -> no notification
        with pytest.raises(ApiError) as missing:
            requests.handle_put_request(
                {"body": json.dumps({"needed": 12})},
                {"shelterId": "sh-missing", "item": "blankets"},
            )
        assert missing.value.code == "UNKNOWN_ITEM"
        sns_client.publish.assert_not_called()

        # 3 consecutive conditional failures -> 409 REQUEST_CONFLICT, no notification
        real_resource = boto3.resource("dynamodb", region_name="us-east-1")
        real_table = real_resource.Table("Requests")
        update_calls = 0

        class FlakyTable:
            def __init__(self, fail_times: int) -> None:
                self._fail_times = fail_times

            def get_item(self, **kwargs: Any) -> Any:
                return real_table.get_item(**kwargs)

            def update_item(self, **kwargs: Any) -> Any:
                nonlocal update_calls
                update_calls += 1
                if update_calls <= self._fail_times:
                    raise ClientError(
                        {"Error": {"Code": "ConditionalCheckFailedException"}},
                        "UpdateItem",
                    )
                return real_table.update_item(**kwargs)

        class FlakyResource:
            def __init__(self, fail_times: int) -> None:
                self._fail_times = fail_times

            def Table(self, name: str) -> Any:
                if name == "Requests":
                    return FlakyTable(self._fail_times)
                return real_resource.Table(name)

        monkeypatch.setattr(requests, "backoff", lambda: None)
        monkeypatch.setattr(requests, "get_ddb_resource", lambda: FlakyResource(3))
        with pytest.raises(ApiError) as conflict:
            requests.handle_put_request(
                {"body": json.dumps({"needed": 14})},
                {"shelterId": "sh-1", "item": "blankets"},
            )
        assert conflict.value.code == "REQUEST_CONFLICT"
        sns_client.publish.assert_not_called()

        # Retry once then succeed -> exactly 1 notification
        update_calls = 0
        monkeypatch.setattr(requests, "get_ddb_resource", lambda: FlakyResource(1))
        ok_resp = requests.handle_put_request(
            {"body": json.dumps({"needed": 18})},
            {"shelterId": "sh-1", "item": "blankets"},
        )
        assert ok_resp["statusCode"] == 200
        sns_client.publish.assert_called_once()
