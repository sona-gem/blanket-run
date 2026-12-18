import importlib.util
import json
import os
import runpy
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import boto3
import pytest
from botocore.exceptions import ClientError
from moto import mock_aws

from blanket_run.errors import ApiError
from blanket_run.handlers import claims_adjust, claims_deliver, overview, requests, runs, stock

_REPO = Path(__file__).resolve().parents[2]
_SEED_SPEC = importlib.util.spec_from_file_location(
    "blanket_run_seed_script", _REPO / "scripts" / "seed.py"
)
assert _SEED_SPEC is not None and _SEED_SPEC.loader is not None
seed_script = importlib.util.module_from_spec(_SEED_SPEC)
_SEED_SPEC.loader.exec_module(seed_script)


@pytest.fixture
def ddb(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    endpoint = os.environ.get("DYNAMODB_ENDPOINT")
    mock = None
    if endpoint:
        monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
        monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
        resource = boto3.resource(
            "dynamodb",
            endpoint_url=endpoint,
            region_name=os.environ.get("AWS_REGION", "us-east-1"),
        )
    else:
        mock = mock_aws()
        mock.start()
        resource = boto3.resource("dynamodb", region_name="us-east-1")

    prefix = "BlanketRunTest" + uuid.uuid4().hex[:12]
    names = {
        "stock": prefix + "Stock",
        "requests": prefix + "Requests",
        "claims": prefix + "Claims",
        "activity": prefix + "Activity",
    }
    for env_key, table_key in (
        ("STOCK_TABLE", "stock"),
        ("REQUESTS_TABLE", "requests"),
        ("CLAIMS_TABLE", "claims"),
        ("ACTIVITY_TABLE", "activity"),
    ):
        monkeypatch.setenv(env_key, names[table_key])

    client = resource.meta.client
    schemas = {
        "stock": (("pointId", "HASH"), ("item", "RANGE")),
        "requests": (("shelterId", "HASH"), ("item", "RANGE")),
        "claims": (("claimId", "HASH"),),
        "activity": (("feed", "HASH"), ("sk", "RANGE")),
    }
    for table_key, keys in schemas.items():
        client.create_table(
            TableName=names[table_key],
            KeySchema=[{"AttributeName": name, "KeyType": key_type} for name, key_type in keys],
            AttributeDefinitions=[
                {"AttributeName": name, "AttributeType": "S"} for name, _ in keys
            ],
            BillingMode="PAY_PER_REQUEST",
        )

    for module in (claims_adjust, claims_deliver, overview, requests, runs, stock):
        monkeypatch.setattr(module, "get_ddb_resource", lambda resource=resource: resource)

    yield {"resource": resource, "tables": names}

    if endpoint:
        for table_name in names.values():
            try:
                resource.Table(table_name).delete()
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") != "ResourceNotFoundException":
                    raise
    elif mock is not None:
        mock.stop()


def _put(ddb: dict[str, Any], table: str, item: dict[str, Any]) -> None:
    ddb["resource"].Table(ddb["tables"][table]).put_item(Item=item)


def _request(
    ddb: dict[str, Any],
    *,
    needed: int = 10,
    fulfilled: int = 2,
    remaining: int = 6,
    version: int = 3,
    shelter_id: str = "S1",
    item: str = "blankets",
    last_change: dict[str, Any] | None = None,
) -> None:
    _put(
        ddb,
        "requests",
        {
            "shelterId": shelter_id,
            "item": item,
            "needed": needed,
            "fulfilled": fulfilled,
            "remaining": remaining,
            "version": version,
            "shelterName": "Shelter One",
            "lat": Decimal("9.6"),
            "lng": Decimal("76.5"),
            "lastChange": last_change,
        },
    )


def _stock(
    ddb: dict[str, Any], *, qty: int = 8, point_id: str = "P1", item: str = "blankets"
) -> None:
    _put(
        ddb,
        "stock",
        {
            "pointId": point_id,
            "item": item,
            "qty": qty,
            "pointName": "Point One",
            "lat": Decimal("9.59"),
            "lng": Decimal("76.52"),
        },
    )


def _claim(
    ddb: dict[str, Any],
    *,
    claim_id: str = "C1",
    qty: int = 3,
    status: str = "claimed",
    request_version: int = 1,
    created_at: str = "2026-12-17T10:00:00Z",
    shelter_id: str = "S1",
    point_id: str = "P1",
    item: str = "blankets",
    volunteer: str = "Alex",
) -> None:
    _put(
        ddb,
        "claims",
        {
            "claimId": claim_id,
            "pointId": point_id,
            "item": item,
            "originalQty": qty,
            "qty": qty,
            "shelterId": shelter_id,
            "volunteer": volunteer,
            "requestVersion": request_version,
            "status": status,
            "createdAt": created_at,
        },
    )


def _event(body: dict[str, Any] | None = None, **extra: Any) -> dict[str, Any]:
    event = dict(extra)
    if body is not None:
        event["body"] = json.dumps(body)
    return event


def _payload(response: dict[str, Any]) -> dict[str, Any]:
    return json.loads(response["body"])["data"]


def test_request_edit_updates_version_change_and_overallocation(ddb: dict[str, Any]) -> None:
    _request(ddb, needed=10, fulfilled=2, remaining=1, version=4)
    response = requests.handle_put_request(
        _event({"needed": 5}), {"shelterId": "S1", "item": "blankets"}
    )
    result = _payload(response)["request"]
    assert result["needed"] == 5
    assert result["remaining"] == -4
    assert result["unmet"] == 0
    assert result["overAllocatedBy"] == 4
    assert result["version"] == 5
    assert result["lastChange"]["from"] == 10
    assert result["lastChange"]["to"] == 5
    assert result["lastChange"]["at"].endswith("Z")


def test_request_edit_rejects_below_fulfilled_and_missing(ddb: dict[str, Any]) -> None:
    _request(ddb, fulfilled=4)
    with pytest.raises(ApiError) as invalid:
        requests.handle_put_request(_event({"needed": 3}), {"shelterId": "S1", "item": "blankets"})
    assert invalid.value.code == "INVALID_INPUT"
    with pytest.raises(ApiError) as missing:
        requests.handle_put_request(
            _event({"needed": 5}), {"shelterId": "NOPE", "item": "blankets"}
        )
    assert missing.value.code == "UNKNOWN_ITEM"


def test_request_edit_returns_conflict_after_three_condition_failures(
    ddb: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    _request(ddb)
    real_resource = ddb["resource"]
    real_table = real_resource.Table(ddb["tables"]["requests"])
    calls = 0

    def conflict(**kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        raise ClientError(
            {"Error": {"Code": "ConditionalCheckFailedException"}},
            "UpdateItem",
        )

    class ConflictTable:
        def get_item(self, **kwargs: Any) -> Any:
            return real_table.get_item(**kwargs)

        def update_item(self, **kwargs: Any) -> Any:
            return conflict(**kwargs)

    class ConflictResource:
        def Table(self, table_name: str) -> Any:
            if table_name == ddb["tables"]["requests"]:
                return ConflictTable()
            return real_resource.Table(table_name)

    monkeypatch.setattr(requests, "get_ddb_resource", ConflictResource)
    monkeypatch.setattr(requests, "backoff", lambda: None)
    with pytest.raises(ApiError) as error:
        requests.handle_put_request(_event({"needed": 11}), {"shelterId": "S1", "item": "blankets"})
    assert error.value.code == "REQUEST_CONFLICT"
    assert calls == 3


def test_runs_returns_change_need_and_max_adjust_qty(ddb: dict[str, Any]) -> None:
    _request(
        ddb,
        needed=12,
        fulfilled=2,
        remaining=-1,
        version=3,
        last_change={"from": 10, "to": 12, "at": "2026-12-17T10:00:00Z"},
    )
    _stock(ddb, qty=7)
    _claim(ddb, qty=4, request_version=2)
    _claim(
        ddb,
        claim_id="C2",
        qty=2,
        request_version=3,
        created_at="2026-12-17T11:00:00Z",
        status="delivered",
    )
    run = _payload(runs.handle_get_runs({"queryStringParameters": {"volunteer": "Alex"}}, {}))[
        "runs"
    ][0]
    assert run["claim"]["claimId"] == "C1"
    assert run["changed"] is True
    assert run["request"]["lastChange"]["from"] == 10
    assert run["unmet"] == 0
    assert run["overAllocatedBy"] == 1
    assert run["maxAdjustQty"] == 4


def test_runs_requires_volunteer(ddb: dict[str, Any]) -> None:
    with pytest.raises(ApiError) as error:
        runs.handle_get_runs({"queryStringParameters": {}}, {})
    assert error.value.code == "INVALID_INPUT"


def test_adjust_keep_uses_qty_guard_and_updates_request_version(ddb: dict[str, Any]) -> None:
    _request(ddb)
    _stock(ddb)
    _claim(ddb, request_version=1)
    response = claims_adjust.handle_adjust_claim(_event({"keep": True}), {"id": "C1"})
    data = _payload(response)
    assert data["claim"]["requestVersion"] == 3
    assert data["maxAdjustQty"] == 9


def test_adjust_up_and_down_are_atomic(ddb: dict[str, Any]) -> None:
    _request(ddb, needed=10, fulfilled=0, remaining=8, version=2)
    _stock(ddb, qty=8)
    _claim(ddb, qty=3, request_version=2)
    raised = _payload(claims_adjust.handle_adjust_claim(_event({"qty": 5}), {"id": "C1"}))
    assert raised["claim"]["qty"] == 5
    assert (
        ddb["resource"]
        .Table(ddb["tables"]["stock"])
        .get_item(Key={"pointId": "P1", "item": "blankets"}, ConsistentRead=True)["Item"]["qty"]
        == 6
    )
    assert (
        ddb["resource"]
        .Table(ddb["tables"]["requests"])
        .get_item(Key={"shelterId": "S1", "item": "blankets"}, ConsistentRead=True)["Item"][
            "remaining"
        ]
        == 6
    )

    lowered = _payload(claims_adjust.handle_adjust_claim(_event({"qty": 2}), {"id": "C1"}))
    assert lowered["claim"]["qty"] == 2
    assert (
        ddb["resource"]
        .Table(ddb["tables"]["stock"])
        .get_item(Key={"pointId": "P1", "item": "blankets"}, ConsistentRead=True)["Item"]["qty"]
        == 9
    )
    assert (
        ddb["resource"]
        .Table(ddb["tables"]["requests"])
        .get_item(Key={"shelterId": "S1", "item": "blankets"}, ConsistentRead=True)["Item"][
            "remaining"
        ]
        == 9
    )


@pytest.mark.parametrize(
    ("stock_qty", "remaining", "expected", "extra_name", "extra_value"),
    [
        (1, 8, "STOCK_TOO_LOW", "available", 1),
        (8, 1, "EXCEEDS_NEED", "remaining", 1),
    ],
)
def test_adjust_maps_stock_and_need_conditions(
    ddb: dict[str, Any],
    stock_qty: int,
    remaining: int,
    expected: str,
    extra_name: str,
    extra_value: int,
) -> None:
    _request(ddb, needed=10, fulfilled=0, remaining=remaining, version=2)
    _stock(ddb, qty=stock_qty)
    _claim(ddb, qty=3, request_version=2)
    with pytest.raises(ApiError) as error:
        claims_adjust.handle_adjust_claim(_event({"qty": 5}), {"id": "C1"})
    assert error.value.code == expected
    assert error.value.extra[extra_name] == extra_value
    assert (
        ddb["resource"]
        .Table(ddb["tables"]["claims"])
        .get_item(Key={"claimId": "C1"}, ConsistentRead=True)["Item"]["qty"]
        == 3
    )


def test_adjust_rejects_inactive_claim(ddb: dict[str, Any]) -> None:
    _claim(ddb, status="cancelled")
    with pytest.raises(ApiError) as error:
        claims_adjust.handle_adjust_claim(_event({"keep": True}), {"id": "C1"})
    assert error.value.code == "CLAIM_NOT_ACTIVE"


def test_adjust_retries_transaction_conflicts(
    ddb: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    _request(ddb, needed=10, fulfilled=0, remaining=8, version=2)
    _stock(ddb, qty=8)
    _claim(ddb, qty=3, request_version=2)
    real_client = ddb["resource"].meta.client
    calls = 0

    class RetryClient:
        def transact_write_items(self, **kwargs: Any) -> Any:
            nonlocal calls
            calls += 1
            assert all(
                action["Update"]["ReturnValuesOnConditionCheckFailure"] == "ALL_OLD"
                for action in kwargs["TransactItems"]
            )
            if calls < 3:
                raise ClientError(
                    {
                        "Error": {"Code": "TransactionCanceledException"},
                        "CancellationReasons": [
                            {"Code": "TransactionConflict"},
                            {"Code": "None"},
                            {"Code": "None"},
                        ],
                    },
                    "TransactWriteItems",
                )
            return real_client.transact_write_items(**kwargs)

    monkeypatch.setattr(claims_adjust, "get_ddb_client", lambda resource: RetryClient())
    monkeypatch.setattr(claims_adjust, "backoff", lambda: None)
    result = claims_adjust.handle_adjust_claim(_event({"qty": 5}), {"id": "C1"})
    assert _payload(result)["claim"]["qty"] == 5
    assert calls == 3


def test_deliver_updates_fulfilled_once_and_is_idempotent(ddb: dict[str, Any]) -> None:
    _request(ddb, needed=10, fulfilled=2, remaining=3)
    _claim(ddb, qty=3)
    first = _payload(claims_deliver.handle_deliver_claim({}, {"id": "C1"}))
    assert first["claim"]["status"] == "delivered"
    assert first["request"]["fulfilled"] == 5
    assert first["request"]["remaining"] == 3
    second = _payload(claims_deliver.handle_deliver_claim({}, {"id": "C1"}))
    assert second["alreadyDone"] is True
    assert second["request"]["fulfilled"] == 5


def test_deliver_retries_transaction_conflicts(
    ddb: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    _request(ddb)
    _claim(ddb)
    real_client = ddb["resource"].meta.client
    calls = 0

    class RetryClient:
        def transact_write_items(self, **kwargs: Any) -> Any:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise ClientError(
                    {
                        "Error": {"Code": "TransactionCanceledException"},
                        "CancellationReasons": [
                            {"Code": "TransactionConflict"},
                            {"Code": "None"},
                        ],
                    },
                    "TransactWriteItems",
                )
            return real_client.transact_write_items(**kwargs)

    monkeypatch.setattr(claims_deliver, "get_ddb_client", lambda resource: RetryClient())
    monkeypatch.setattr(claims_deliver, "backoff", lambda: None)
    result = claims_deliver.handle_deliver_claim({}, {"id": "C1"})
    assert _payload(result)["claim"]["status"] == "delivered"
    assert calls == 2


def test_deliver_rejects_cancelled_claim(ddb: dict[str, Any]) -> None:
    _request(ddb)
    _claim(ddb, status="cancelled")
    with pytest.raises(ApiError) as error:
        claims_deliver.handle_deliver_claim({}, {"id": "C1"})
    assert error.value.code == "CLAIM_NOT_ACTIVE"


def test_stock_delta_and_error_paths(ddb: dict[str, Any]) -> None:
    _stock(ddb, qty=4)
    response = stock.handle_stock_delta(_event({"delta": 3}), {"pointId": "P1", "item": "blankets"})
    assert _payload(response)["stock"]["qty"] == 7
    with pytest.raises(ApiError) as too_low:
        stock.handle_stock_delta(_event({"delta": -8}), {"pointId": "P1", "item": "blankets"})
    assert too_low.value.code == "STOCK_TOO_LOW"
    assert too_low.value.extra["available"] == 7
    with pytest.raises(ApiError) as unknown:
        stock.handle_stock_delta(_event({"delta": 1}), {"pointId": "missing", "item": "blankets"})
    assert unknown.value.code == "UNKNOWN_ITEM"
    assert (
        ddb["resource"]
        .Table(ddb["tables"]["stock"])
        .get_item(Key={"pointId": "missing", "item": "blankets"}, ConsistentRead=True)
        .get("Item")
        is None
    )


@pytest.mark.parametrize("delta", [True, 1.5, 0, "2"])
def test_stock_delta_requires_nonzero_integer(ddb: dict[str, Any], delta: Any) -> None:
    with pytest.raises(ApiError) as error:
        stock.handle_stock_delta(_event({"delta": delta}), {"pointId": "P1", "item": "blankets"})
    assert error.value.code == "INVALID_INPUT"


def test_overview_distance_grouping_and_unknown_from(ddb: dict[str, Any]) -> None:
    _stock(ddb, qty=4)
    _stock(ddb, qty=5, point_id="P2")
    point_two = (
        ddb["resource"]
        .Table(ddb["tables"]["stock"])
        .get_item(
            Key={"pointId": "P2", "item": "blankets"},
            ConsistentRead=True,
        )["Item"]
    )
    point_two["pointName"] = "Point Two"
    point_two["lat"] = Decimal("9.60")
    _put(ddb, "stock", point_two)
    _request(ddb, remaining=3, needed=10, fulfilled=2)
    _claim(ddb)
    response = _payload(overview.handle_get_overview({"queryStringParameters": {"from": "P1"}}, {}))
    assert response["points"][0]["pointId"] == "P1"
    assert response["points"][0]["distanceKm"] == 0.0
    assert response["shelters"][0]["requests"][0]["claimedOpen"] == 5
    assert response["shelters"][0]["requests"][0]["unmet"] == 3
    assert len(response["claims"]) == 1
    assert response["activity"] == []
    with pytest.raises(ApiError) as error:
        overview.handle_get_overview({"queryStringParameters": {"from": "unknown"}}, {})
    assert error.value.code == "INVALID_INPUT"


def test_overview_ties_sort_by_rounded_distance_name_and_id(ddb: dict[str, Any]) -> None:
    _stock(ddb, point_id="P1")
    _stock(ddb, point_id="P2")
    _stock(ddb, point_id="P3")
    _stock(ddb, point_id="P4")
    point_table = ddb["resource"].Table(ddb["tables"]["stock"])
    points = {
        "P1": ("Origin", Decimal("0"), Decimal("0")),
        "P2": ("Zulu", Decimal("0"), Decimal("0.009")),
        "P3": ("Alpha", Decimal("0"), Decimal("0.009")),
        "P4": ("Alpha", Decimal("0"), Decimal("0.009")),
    }
    for point_id, (name, lat, lng) in points.items():
        point = point_table.get_item(
            Key={"pointId": point_id, "item": "blankets"},
            ConsistentRead=True,
        )["Item"]
        point["pointName"] = name
        point["lat"] = lat
        point["lng"] = lng
        _put(ddb, "stock", point)

    data = _payload(overview.handle_get_overview({"queryStringParameters": {"from": "P1"}}, {}))
    assert [point["pointId"] for point in data["points"]] == ["P1", "P3", "P4", "P2"]
    assert [point["distanceKm"] for point in data["points"]] == [0.0, 1.0, 1.0, 1.0]


def test_seed_is_idempotent_and_reset_is_guarded(
    ddb: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tables = ddb["tables"]
    monkeypatch.delenv("ALLOW_RESET", raising=False)
    with pytest.raises(PermissionError):
        seed_script.run_seed(ddb["resource"], tables, reset=True, confirmed=True)

    assert seed_script.run_seed(ddb["resource"], tables) is True
    stock_table = ddb["resource"].Table(tables["stock"])
    stock_table.update_item(
        Key={"pointId": "P1", "item": "blankets"},
        UpdateExpression="SET qty = :qty",
        ExpressionAttributeValues={":qty": 11},
    )
    assert seed_script.run_seed(ddb["resource"], tables) is False
    monkeypatch.setenv("ALLOW_RESET", "1")
    _claim(ddb)
    ddb["resource"].Table(tables["activity"]).put_item(Item={"feed": "main", "sk": "test#1"})
    assert seed_script.run_seed(ddb["resource"], tables, reset=True, confirmed=True) is True
    assert (
        stock_table.get_item(Key={"pointId": "P1", "item": "blankets"}, ConsistentRead=True)[
            "Item"
        ]["qty"]
        == 10
    )
    assert ddb["resource"].Table(tables["claims"]).scan(ConsistentRead=True)["Count"] == 0
    assert ddb["resource"].Table(tables["activity"]).scan(ConsistentRead=True)["Count"] == 0


def test_seed_check_is_read_only_and_detects_legacy_request_keys(
    ddb: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    resource, tables = ddb["resource"], ddb["tables"]
    monkeypatch.setattr(seed_script, "_resource", lambda: resource)
    monkeypatch.setattr("sys.argv", ["seed.py", "--check"])

    with pytest.raises(SystemExit) as exc:
        seed_script.main()
    assert exc.value.code == 1
    assert resource.Table(tables["stock"]).scan(ConsistentRead=True)["Count"] == 0
    assert resource.Table(tables["requests"]).scan(ConsistentRead=True)["Count"] == 0

    assert seed_script.run_seed(resource, tables)
    seed_script.main()
    _request(ddb, shelter_id="vaikom", item="blanket", needed=8, fulfilled=0, remaining=8)
    with pytest.raises(SystemExit) as exc:
        seed_script.main()
    assert exc.value.code == 1
    assert (
        resource.Table(tables["requests"]).get_item(
            Key={"shelterId": "vaikom", "item": "blanket"}, ConsistentRead=True
        )["Item"]["needed"]
        == 8
    )


def test_invariants_include_stock_deltas_and_detect_drift(
    ddb: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    resource, tables = ddb["resource"], ddb["tables"]
    assert seed_script.run_seed(resource, tables)
    monkeypatch.syspath_prepend(str(_REPO / "scripts"))
    check = runpy.run_path(str(_REPO / "scripts" / "invariants.py"))["check_invariants"]

    response = stock.handle_stock_delta(
        {"body": json.dumps({"delta": 2})}, {"pointId": "P1", "item": "blankets"}
    )
    assert _payload(response)["stock"]["netDelta"] == 2
    assert check(resource, tables) == []

    resource.Table(tables["stock"]).update_item(
        Key={"pointId": "P1", "item": "blankets"},
        UpdateExpression="SET qty = :qty",
        ExpressionAttributeValues={":qty": 14},
    )
    resource.Table(tables["requests"]).update_item(
        Key={"shelterId": "S1", "item": "blankets"},
        UpdateExpression="SET fulfilled = :value, remaining = :value",
        ExpressionAttributeValues={":value": 2},
    )
    errors = check(resource, tables)
    assert any("does not conserve units" in error for error in errors)
    assert any("fulfilled=2" in error for error in errors)
    assert any("remaining=2" in error for error in errors)
