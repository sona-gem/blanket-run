"""Unit tests for POST /claims/{id}/cancel using a fake DynamoDB resource/client."""

import json
from copy import deepcopy
from decimal import Decimal
from typing import Any

import pytest
from botocore.exceptions import ClientError

from blanket_run.handler import lambda_handler
from blanket_run.handlers.claims_cancel import handle_cancel_claim

CLAIM_ID = "550e8400-e29b-41d4-a716-446655440000"


def _tx_canceled(reasons: list[dict[str, Any]]) -> ClientError:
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


class FakeTable:
    def __init__(self, name: str, ddb: "FakeDynamoDB") -> None:
        self.name = name
        self._ddb = ddb

    def get_item(
        self,
        *,
        Key: dict[str, Any],
        ConsistentRead: bool = False,
    ) -> dict[str, Any]:
        assert ConsistentRead is True
        if self.name == "Claims":
            item = self._ddb.claims.get(Key["claimId"])
        elif self.name == "Stock":
            item = self._ddb.stock.get((Key["pointId"], Key["item"]))
        elif self.name == "Requests":
            item = self._ddb.requests.get((Key["shelterId"], Key["item"]))
        else:
            item = None
        return {"Item": deepcopy(item)} if item is not None else {}

    def put_item(self, *, Item: dict[str, Any]) -> None:
        if self._ddb.fail_activity:
            raise ClientError(
                {"Error": {"Code": "InternalServerError", "Message": "Activity down"}},
                "PutItem",
            )
        self._ddb.activity.append(deepcopy(Item))


class FakeClient:
    def __init__(self, ddb: "FakeDynamoDB") -> None:
        self._ddb = ddb
        self.calls: list[list[dict[str, Any]]] = []

    def transact_write_items(self, *, TransactItems: list[dict[str, Any]]) -> None:
        self.calls.append(deepcopy(TransactItems))
        if self._ddb.queued_errors:
            next_err = self._ddb.queued_errors.pop(0)
            if callable(next_err):
                next_err(self._ddb)
            else:
                raise next_err

        # Verify exact 3-action order and reserved-word aliasing, then apply atomically.
        assert len(TransactItems) == 3
        claim_act = TransactItems[0]["Update"]
        stock_act = TransactItems[1]["Update"]
        req_act = TransactItems[2]["Update"]

        assert claim_act["TableName"] == "Claims"
        assert claim_act["ExpressionAttributeNames"]["#s"] == "status"

        claim_id = claim_act["Key"]["claimId"]
        claim = self._ddb.claims.get(claim_id)
        seen = claim_act["ExpressionAttributeValues"][":seen"]
        if (
            claim is None
            or claim["status"] != claim_act["ExpressionAttributeValues"][":claimed"]
            or int(claim["qty"]) != seen
        ):
            raise _tx_canceled(
                [
                    {"Code": "ConditionalCheckFailed"},
                    {"Code": "None"},
                    {"Code": "None"},
                ]
            )

        stock_key = (stock_act["Key"]["pointId"], stock_act["Key"]["item"])
        if stock_key not in self._ddb.stock:
            raise _tx_canceled(
                [
                    {"Code": "None"},
                    {"Code": "ConditionalCheckFailed"},
                    {"Code": "None"},
                ]
            )

        req_key = (req_act["Key"]["shelterId"], req_act["Key"]["item"])
        if req_key not in self._ddb.requests:
            raise _tx_canceled(
                [
                    {"Code": "None"},
                    {"Code": "None"},
                    {"Code": "ConditionalCheckFailed"},
                ]
            )

        claim["status"] = claim_act["ExpressionAttributeValues"][":cancelled"]
        self._ddb.stock[stock_key]["qty"] += stock_act["ExpressionAttributeValues"][":seen"]
        self._ddb.requests[req_key]["remaining"] += req_act["ExpressionAttributeValues"][":seen"]


class FakeMeta:
    def __init__(self, client: FakeClient) -> None:
        self.client = client


class FakeDynamoDB:
    def __init__(self) -> None:
        self.claims: dict[str, dict[str, Any]] = {}
        self.stock: dict[tuple[str, str], dict[str, Any]] = {}
        self.requests: dict[tuple[str, str], dict[str, Any]] = {}
        self.activity: list[dict[str, Any]] = []
        self.queued_errors: list[Any] = []
        self.fail_activity = False
        self.client = FakeClient(self)
        self.meta = FakeMeta(self.client)

    def Table(self, name: str) -> FakeTable:
        return FakeTable(name, self)


def _wire_fake_ddb(monkeypatch: pytest.MonkeyPatch) -> FakeDynamoDB:
    fake = FakeDynamoDB()
    monkeypatch.setattr(
        "blanket_run.handlers.claims_cancel.get_ddb_resource",
        lambda: fake,
    )
    monkeypatch.setattr(
        "blanket_run.handlers.claims_cancel.get_table_names",
        lambda: {
            "stock": "Stock",
            "requests": "Requests",
            "claims": "Claims",
            "activity": "Activity",
        },
    )
    return fake


def _seed_active_claim(
    fake: FakeDynamoDB,
    *,
    status: str = "claimed",
    original_qty: int = 8,
    qty: int = 5,
) -> None:
    fake.claims[CLAIM_ID] = {
        "claimId": CLAIM_ID,
        "pointId": "pt-1",
        "item": "blankets",
        "originalQty": Decimal(original_qty),
        "qty": Decimal(qty),
        "shelterId": "sh-1",
        "volunteer": "Alex",
        "requestVersion": Decimal(1),
        "status": status,
        "createdAt": "2026-12-15T00:00:00Z",
    }
    fake.stock[("pt-1", "blankets")] = {
        "pointId": "pt-1",
        "item": "blankets",
        "qty": Decimal(4),
    }
    fake.requests[("sh-1", "blankets")] = {
        "shelterId": "sh-1",
        "item": "blankets",
        "needed": Decimal(20),
        "fulfilled": Decimal(0),
        "remaining": Decimal(10),
        "version": Decimal(1),
    }


def _cancel_event(claim_id: str = CLAIM_ID) -> dict[str, Any]:
    return {
        "rawPath": f"/claims/{claim_id}/cancel",
        "requestContext": {"http": {"method": "POST"}},
    }


def test_cancel_missing_claim_returns_404(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _wire_fake_ddb(monkeypatch)
    resp = lambda_handler(_cancel_event(), None)
    assert resp["statusCode"] == 404
    assert json.loads(resp["body"])["error"] == "CLAIM_NOT_FOUND"
    assert fake.client.calls == []
    assert fake.activity == []


def test_cancel_already_cancelled_returns_200_already_done(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _wire_fake_ddb(monkeypatch)
    _seed_active_claim(fake, status="cancelled", qty=5)

    resp = handle_cancel_claim(_cancel_event(), {"id": CLAIM_ID})
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert body["ok"] is True
    assert body["data"]["alreadyDone"] is True
    assert body["data"]["claim"]["status"] == "cancelled"
    assert fake.client.calls == []
    assert fake.activity == []
    assert fake.stock[("pt-1", "blankets")]["qty"] == 4
    assert fake.requests[("sh-1", "blankets")]["remaining"] == 10


def test_cancel_delivered_claim_returns_409_claim_not_active(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _wire_fake_ddb(monkeypatch)
    _seed_active_claim(fake, status="delivered", qty=5)

    resp = handle_cancel_claim(_cancel_event(), {"id": CLAIM_ID})
    assert resp["statusCode"] == 409
    assert json.loads(resp["body"])["error"] == "CLAIM_NOT_ACTIVE"
    assert fake.client.calls == []
    assert fake.activity == []


def test_cancel_success_restores_current_qty_and_writes_activity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _wire_fake_ddb(monkeypatch)
    # originalQty=8, current qty=5 -> must restore 5, not 8.
    _seed_active_claim(fake, status="claimed", original_qty=8, qty=5)

    resp = handle_cancel_claim(_cancel_event(), {"id": CLAIM_ID})
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert body["ok"] is True
    assert body["data"]["claim"]["status"] == "cancelled"
    assert "alreadyDone" not in body["data"]

    assert fake.claims[CLAIM_ID]["status"] == "cancelled"
    assert fake.stock[("pt-1", "blankets")]["qty"] == 9
    assert fake.requests[("sh-1", "blankets")]["remaining"] == 15
    assert len(fake.activity) == 1
    assert fake.activity[0]["kind"] == "claim_cancelled"

    # Verify transaction structure and order
    assert len(fake.client.calls) == 1
    tx = fake.client.calls[0]
    assert tx[0]["Update"]["TableName"] == "Claims"
    assert tx[0]["Update"]["ConditionExpression"] == "#s = :claimed AND qty = :seen"
    assert tx[1]["Update"]["TableName"] == "Stock"
    assert tx[1]["Update"]["UpdateExpression"] == "ADD qty :seen"
    assert tx[1]["Update"]["ConditionExpression"] == "attribute_exists(pointId)"
    assert tx[2]["Update"]["TableName"] == "Requests"
    assert tx[2]["Update"]["UpdateExpression"] == "ADD remaining :seen"
    assert tx[2]["Update"]["ConditionExpression"] == "attribute_exists(shelterId)"


@pytest.mark.parametrize(
    "conflict_code",
    ["TransactionConflict", "ThrottlingError", "ProvisionedThroughputExceeded"],
)
def test_cancel_conflict_then_success(
    monkeypatch: pytest.MonkeyPatch,
    conflict_code: str,
) -> None:
    fake = _wire_fake_ddb(monkeypatch)
    _seed_active_claim(fake, status="claimed", original_qty=8, qty=5)

    backoff_calls: list[bool] = []
    monkeypatch.setattr(
        "blanket_run.handlers.claims_cancel.txn.backoff",
        lambda: backoff_calls.append(True),
    )

    fake.queued_errors.append(
        _tx_canceled(
            [
                {"Code": "None"},
                {"Code": conflict_code},
                {"Code": "None"},
            ]
        )
    )

    resp = handle_cancel_claim(_cancel_event(), {"id": CLAIM_ID})
    assert resp["statusCode"] == 200
    assert len(backoff_calls) == 1
    assert len(fake.client.calls) == 2
    assert fake.stock[("pt-1", "blankets")]["qty"] == 9
    assert fake.requests[("sh-1", "blankets")]["remaining"] == 15
    assert len(fake.activity) == 1


def test_cancel_qty_changed_then_success(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _wire_fake_ddb(monkeypatch)
    _seed_active_claim(fake, status="claimed", original_qty=8, qty=5)

    def _mutate_qty_and_fail(ddb: FakeDynamoDB) -> None:
        # Simulate concurrent adjust reducing qty from 5 -> 3 and returning 2 to stock/request.
        ddb.claims[CLAIM_ID]["qty"] = Decimal(3)
        ddb.stock[("pt-1", "blankets")]["qty"] += 2
        ddb.requests[("sh-1", "blankets")]["remaining"] += 2
        raise _tx_canceled(
            [
                {"Code": "ConditionalCheckFailed"},
                {"Code": "None"},
                {"Code": "None"},
            ]
        )

    fake.queued_errors.append(_mutate_qty_and_fail)

    resp = handle_cancel_claim(_cancel_event(), {"id": CLAIM_ID})
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert body["data"]["claim"]["status"] == "cancelled"
    assert body["data"]["claim"]["qty"] == 3
    assert len(fake.client.calls) == 2
    # Stock: 4 + 2 (adjust) + 3 (cancel) = 9; Requests: 10 + 2 + 3 = 15
    assert fake.stock[("pt-1", "blankets")]["qty"] == 9
    assert fake.requests[("sh-1", "blankets")]["remaining"] == 15
    assert len(fake.activity) == 1


def test_cancel_attempts_exhausted_returns_409_claim_changed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _wire_fake_ddb(monkeypatch)
    _seed_active_claim(fake, status="claimed", qty=5)

    monkeypatch.setattr(
        "blanket_run.handlers.claims_cancel.txn.backoff",
        lambda: None,
    )

    for _ in range(3):
        fake.queued_errors.append(
            _tx_canceled(
                [
                    {"Code": "ConditionalCheckFailed"},
                    {"Code": "None"},
                    {"Code": "None"},
                ]
            )
        )

    resp = handle_cancel_claim(_cancel_event(), {"id": CLAIM_ID})
    assert resp["statusCode"] == 409
    assert json.loads(resp["body"])["error"] == "CLAIM_CHANGED"
    assert len(fake.client.calls) == 3
    assert fake.activity == []


def test_cancel_non_action_0_failure_reraises(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _wire_fake_ddb(monkeypatch)
    _seed_active_claim(fake, status="claimed", qty=5)
    fake.queued_errors.append(
        _tx_canceled(
            [
                {"Code": "None"},
                {"Code": "ConditionalCheckFailed"},
                {"Code": "None"},
            ]
        )
    )

    with pytest.raises(ClientError):
        handle_cancel_claim(_cancel_event(), {"id": CLAIM_ID})
    assert fake.activity == []


def test_cancel_activity_failure_is_best_effort(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _wire_fake_ddb(monkeypatch)
    _seed_active_claim(fake, status="claimed", qty=5)
    fake.fail_activity = True

    resp = handle_cancel_claim(_cancel_event(), {"id": CLAIM_ID})
    assert resp["statusCode"] == 200
    assert json.loads(resp["body"])["data"]["claim"]["status"] == "cancelled"
