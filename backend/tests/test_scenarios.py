"""DynamoDB Local integration and concurrency scenarios for owned handlers."""

import json
import os
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

import boto3
import pytest
from botocore.exceptions import ClientError

from blanket_run.errors import ApiError
from blanket_run.handlers import claims_adjust, claims_deliver, overview, requests, runs, stock
from blanket_run.txn import backoff as transaction_backoff

_LOCAL_ONLY_REASON = "DYNAMODB_ENDPOINT is not set; these scenarios require DynamoDB Local"
pytestmark = pytest.mark.skipif(
    not os.environ.get("DYNAMODB_ENDPOINT", "").strip(),
    reason=_LOCAL_ONLY_REASON,
)

_MODULES = (claims_adjust, claims_deliver, overview, requests, runs, stock)
_SEEDED_STOCK = {("P1", "blankets"): 10, ("P2", "blankets"): 24}
_METRICS_LOCK = threading.Lock()
_PARALLEL_METRICS = {
    "transaction_conflicts": 0,
    "transaction_retries": 0,
    "request_conflicts": 0,
}


@pytest.fixture(scope="session")
def scenario_db() -> dict[str, Any]:
    endpoint = os.environ.get("DYNAMODB_ENDPOINT", "").strip()
    if not endpoint:
        pytest.skip(_LOCAL_ONLY_REASON)

    env = pytest.MonkeyPatch()
    env.setenv("AWS_ACCESS_KEY_ID", "test")
    env.setenv("AWS_SECRET_ACCESS_KEY", "test")
    env.setenv("AWS_DEFAULT_REGION", os.environ.get("AWS_REGION", "us-east-1"))
    resource = boto3.resource(
        "dynamodb",
        endpoint_url=endpoint,
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
    )
    prefix = f"BlanketScenario{uuid.uuid4().hex[:12]}"
    tables = {
        "stock": f"{prefix}Stock",
        "requests": f"{prefix}Requests",
        "claims": f"{prefix}Claims",
    }
    env_names = {
        "STOCK_TABLE": "stock",
        "REQUESTS_TABLE": "requests",
        "CLAIMS_TABLE": "claims",
    }
    for env_key, table_key in env_names.items():
        env.setenv(env_key, tables[table_key])
    env.setenv("ACTIVITY_TABLE", f"{prefix}Activity")

    schemas = {
        "stock": (("pointId", "HASH"), ("item", "RANGE")),
        "requests": (("shelterId", "HASH"), ("item", "RANGE")),
        "claims": (("claimId", "HASH"),),
    }
    client = resource.meta.client
    created: list[str] = []
    try:
        for table_key, keys in schemas.items():
            client.create_table(
                TableName=tables[table_key],
                KeySchema=[{"AttributeName": name, "KeyType": key_type} for name, key_type in keys],
                AttributeDefinitions=[
                    {"AttributeName": name, "AttributeType": "S"} for name, _ in keys
                ],
                BillingMode="PAY_PER_REQUEST",
            )
            created.append(tables[table_key])
            client.get_waiter("table_exists").wait(TableName=tables[table_key])

        for module in _MODULES:
            env.setattr(module, "get_ddb_resource", lambda resource=resource: resource)

        state = {
            "resource": resource,
            "tables": tables,
            "seeded_stock": dict(_SEEDED_STOCK),
            "stock_deltas": {},
            "delta_lock": threading.Lock(),
        }
        reset_scenario(state)
        yield state
    finally:
        for table_name in created:
            try:
                resource.Table(table_name).delete()
                client.get_waiter("table_not_exists").wait(TableName=table_name)
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") != "ResourceNotFoundException":
                    raise
        env.undo()


@pytest.fixture(autouse=True)
def reset_and_check_invariants(scenario_db: dict[str, Any]) -> Any:
    reset_scenario(scenario_db)
    yield
    assert_invariants(scenario_db)


def _all_items(table: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    args: dict[str, Any] = {"ConsistentRead": True}
    while True:
        page = table.scan(**args)
        items.extend(page.get("Items", []))
        last_key = page.get("LastEvaluatedKey")
        if not last_key:
            return items
        args["ExclusiveStartKey"] = last_key


def _clear(table: Any) -> None:
    items = _all_items(table)
    key_names = [entry["AttributeName"] for entry in table.key_schema]
    for item in items:
        table.delete_item(Key={name: item[name] for name in key_names})


def _put(state: dict[str, Any], table: str, item: dict[str, Any]) -> None:
    state["resource"].Table(state["tables"][table]).put_item(Item=item)


def _read(state: dict[str, Any], table: str, key: dict[str, str]) -> dict[str, Any]:
    return (
        state["resource"]
        .Table(state["tables"][table])
        .get_item(
            Key=key,
            ConsistentRead=True,
        )["Item"]
    )


def reset_scenario(state: dict[str, Any]) -> None:
    resource = state["resource"]
    for table_name in state["tables"].values():
        _clear(resource.Table(table_name))
    state["stock_deltas"] = {}

    points = (
        ("P1", "Kottayam Collection Point", Decimal("9.5916"), Decimal("76.5222"), 10),
        ("P2", "Ettumanoor Drop-off", Decimal("9.6706"), Decimal("76.5624"), 24),
    )
    for point_id, point_name, lat, lng, qty in points:
        _put(
            state,
            "stock",
            {
                "pointId": point_id,
                "item": "blankets",
                "qty": qty,
                "pointName": point_name,
                "lat": lat,
                "lng": lng,
            },
        )

    shelters = (
        ("S1", "St Mary's Night Shelter", Decimal("9.5985"), Decimal("76.5260"), 30),
        ("S2", "Riverside Care Home", Decimal("9.6130"), Decimal("76.5450"), 20),
    )
    for shelter_id, shelter_name, lat, lng, needed in shelters:
        _put(
            state,
            "requests",
            {
                "shelterId": shelter_id,
                "item": "blankets",
                "needed": needed,
                "fulfilled": 0,
                "remaining": needed,
                "version": 1,
                "shelterName": shelter_name,
                "lat": lat,
                "lng": lng,
            },
        )


def seed_claim(
    state: dict[str, Any],
    *,
    claim_id: str,
    qty: int,
    shelter_id: str = "S1",
    point_id: str = "P1",
    status: str = "claimed",
    volunteer: str = "Alex",
) -> None:
    request_key = {"shelterId": shelter_id, "item": "blankets"}
    stock_key = {"pointId": point_id, "item": "blankets"}
    request = _read(state, "requests", request_key)
    stock_item = _read(state, "stock", stock_key)
    if status in {"claimed", "delivered"}:
        stock_item["qty"] = int(stock_item["qty"]) - qty
        assert stock_item["qty"] >= 0
        if status == "claimed":
            request["remaining"] = int(request["remaining"]) - qty
        else:
            request["fulfilled"] = int(request["fulfilled"]) + qty
            request["remaining"] = int(request["remaining"]) - qty
        _put(state, "stock", stock_item)
        _put(state, "requests", request)

    _put(
        state,
        "claims",
        {
            "claimId": claim_id,
            "pointId": point_id,
            "item": "blankets",
            "originalQty": qty,
            "qty": qty,
            "shelterId": shelter_id,
            "volunteer": volunteer,
            "requestVersion": int(request["version"]),
            "status": status,
            "createdAt": f"2026-12-17T10:00:{int(claim_id.strip('C')) % 60:02d}Z",
        },
    )


def _event(body: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"body": json.dumps(body)} if body is not None else {}


def _payload(response: dict[str, Any]) -> dict[str, Any]:
    return json.loads(response["body"])["data"]


def _get_request(state: dict[str, Any], shelter_id: str = "S1") -> dict[str, Any]:
    return _read(state, "requests", {"shelterId": shelter_id, "item": "blankets"})


def _get_stock(state: dict[str, Any], point_id: str = "P1") -> dict[str, Any]:
    return _read(state, "stock", {"pointId": point_id, "item": "blankets"})


def _get_claim(state: dict[str, Any], claim_id: str) -> dict[str, Any]:
    return _read(state, "claims", {"claimId": claim_id})


def _stock_delta(
    state: dict[str, Any],
    point_id: str,
    delta: int,
) -> dict[str, Any]:
    response = stock.handle_stock_delta(
        _event({"delta": delta}),
        {"pointId": point_id, "item": "blankets"},
    )
    with state["delta_lock"]:
        key = (point_id, "blankets")
        state["stock_deltas"][key] = state["stock_deltas"].get(key, 0) + delta
    return _payload(response)["stock"]


def assert_invariants(state: dict[str, Any]) -> None:
    resource = state["resource"]
    stock_items = _all_items(resource.Table(state["tables"]["stock"]))
    requests_items = _all_items(resource.Table(state["tables"]["requests"]))
    claims = _all_items(resource.Table(state["tables"]["claims"]))

    for stock_item in stock_items:
        point_item = (stock_item["pointId"], stock_item["item"])
        claimed_or_delivered = sum(
            int(claim["qty"])
            for claim in claims
            if (claim["pointId"], claim["item"]) == point_item
            and claim["status"] in {"claimed", "delivered"}
        )
        seeded_qty = state["seeded_stock"].get(point_item, 0)
        seeded_qty += state["stock_deltas"].get(point_item, 0)
        assert int(stock_item["qty"]) >= 0
        assert int(stock_item["qty"]) + claimed_or_delivered == seeded_qty

    for request in requests_items:
        request_claimed = sum(
            int(claim["qty"])
            for claim in claims
            if (claim["shelterId"], claim["item"]) == (request["shelterId"], request["item"])
            and claim["status"] == "claimed"
        )
        request_delivered = sum(
            int(claim["qty"])
            for claim in claims
            if (claim["shelterId"], claim["item"]) == (request["shelterId"], request["item"])
            and claim["status"] == "delivered"
        )
        assert int(request["remaining"]) == (
            int(request["needed"]) - int(request["fulfilled"]) - request_claimed
        )
        assert int(request["fulfilled"]) == request_delivered


def _expect_api_error(
    call: Callable[[], Any],
    *,
    code: str,
    status: int,
) -> ApiError:
    with pytest.raises(ApiError) as caught:
        call()
    assert caught.value.code == code
    assert caught.value.status == status
    return caught.value


def test_shelter_edit_raises_and_lowers_request(scenario_db: dict[str, Any]) -> None:
    response = requests.handle_put_request(
        _event({"needed": 50}),
        {"shelterId": "S1", "item": "blankets"},
    )
    raised = _payload(response)["request"]
    assert (raised["needed"], raised["version"], raised["remaining"]) == (50, 2, 50)
    assert raised["lastChange"]["from"] == 30
    assert raised["lastChange"]["to"] == 50
    changed_at = datetime.fromisoformat(raised["lastChange"]["at"].replace("Z", "+00:00"))
    assert changed_at.tzinfo is not None
    assert changed_at.utcoffset() == timedelta(0)

    lowered = _payload(
        requests.handle_put_request(
            _event({"needed": 25}),
            {"shelterId": "S1", "item": "blankets"},
        )
    )["request"]
    assert (lowered["needed"], lowered["version"], lowered["remaining"]) == (25, 3, 25)
    assert lowered["lastChange"]["from"] == 50
    assert lowered["lastChange"]["to"] == 25
    assert_invariants(scenario_db)


def test_shelter_edit_below_claims_overallocates_without_cancelling(
    scenario_db: dict[str, Any],
) -> None:
    seed_claim(scenario_db, claim_id="C1", qty=10)
    result = _payload(
        requests.handle_put_request(
            _event({"needed": 5}),
            {"shelterId": "S1", "item": "blankets"},
        )
    )["request"]
    assert result["remaining"] == -5
    assert result["unmet"] == 0
    assert result["overAllocatedBy"] == 5
    assert _get_claim(scenario_db, "C1")["status"] == "claimed"
    assert_invariants(scenario_db)


@pytest.mark.parametrize(
    ("params", "body", "error_code", "status"),
    [
        ({"shelterId": "S1", "item": "blankets"}, {"needed": 0}, "INVALID_INPUT", 400),
        ({"shelterId": "S1", "item": "blankets"}, {"needed": 1}, "INVALID_INPUT", 400),
        ({"shelterId": "missing", "item": "blankets"}, {"needed": 20}, "UNKNOWN_ITEM", 404),
        ({"shelterId": "S1", "item": "pillows"}, {"needed": 20}, "UNKNOWN_ITEM", 404),
    ],
)
def test_shelter_edit_rejects_invalid_and_unknown_requests(
    scenario_db: dict[str, Any],
    params: dict[str, str],
    body: dict[str, int],
    error_code: str,
    status: int,
) -> None:
    seed_claim(scenario_db, claim_id="C1", qty=4, status="delivered")
    _expect_api_error(
        lambda: requests.handle_put_request(_event(body), params),
        code=error_code,
        status=status,
    )
    assert_invariants(scenario_db)


def test_runs_change_keep_and_max_adjust_quantities(scenario_db: dict[str, Any]) -> None:
    seed_claim(scenario_db, claim_id="C1", qty=9, point_id="P1", shelter_id="S1")
    seed_claim(scenario_db, claim_id="C2", qty=20, point_id="P2", shelter_id="S2")
    _payload(
        requests.handle_put_request(
            _event({"needed": 31}),
            {"shelterId": "S1", "item": "blankets"},
        )
    )

    response = _payload(runs.handle_get_runs({"queryStringParameters": {"volunteer": "Alex"}}, {}))[
        "runs"
    ]
    by_id = {run["claim"]["claimId"]: run for run in response}
    assert by_id["C1"]["changed"] is True
    assert by_id["C1"]["maxAdjustQty"] == 10
    assert by_id["C1"]["request"]["lastChange"]["from"] == 30
    assert by_id["C2"]["changed"] is False
    assert by_id["C2"]["request"]["remaining"] == 0
    assert by_id["C2"]["maxAdjustQty"] == 20

    _payload(claims_adjust.handle_adjust_claim(_event({"keep": True}), {"id": "C1"}))
    refreshed = _payload(
        runs.handle_get_runs({"queryStringParameters": {"volunteer": "Alex"}}, {})
    )["runs"]
    assert {run["claim"]["claimId"]: run["changed"] for run in refreshed} == {
        "C1": False,
        "C2": False,
    }
    assert_invariants(scenario_db)


def test_adjust_up_and_down_conserves_stock_and_need(scenario_db: dict[str, Any]) -> None:
    seed_claim(scenario_db, claim_id="C1", qty=3)
    raised = _payload(claims_adjust.handle_adjust_claim(_event({"qty": 5}), {"id": "C1"}))
    assert raised["claim"]["qty"] == 5
    assert _get_stock(scenario_db)["qty"] == 5
    assert _get_request(scenario_db)["remaining"] == 25

    lowered = _payload(claims_adjust.handle_adjust_claim(_event({"qty": 2}), {"id": "C1"}))
    assert lowered["claim"]["qty"] == 2
    assert _get_stock(scenario_db)["qty"] == 8
    assert _get_request(scenario_db)["remaining"] == 28
    assert_invariants(scenario_db)


def test_adjust_up_with_short_stock_reports_available_and_changes_nothing(
    scenario_db: dict[str, Any],
) -> None:
    seed_claim(scenario_db, claim_id="C1", qty=3)
    _stock_delta(scenario_db, "P1", -6)
    before = (_get_stock(scenario_db), _get_request(scenario_db), _get_claim(scenario_db, "C1"))
    error = _expect_api_error(
        lambda: claims_adjust.handle_adjust_claim(_event({"qty": 5}), {"id": "C1"}),
        code="STOCK_TOO_LOW",
        status=409,
    )
    assert error.extra["available"] == 1
    assert (
        _get_stock(scenario_db),
        _get_request(scenario_db),
        _get_claim(scenario_db, "C1"),
    ) == before
    assert_invariants(scenario_db)


def test_adjust_up_when_need_is_covered_reports_remaining_and_changes_nothing(
    scenario_db: dict[str, Any],
) -> None:
    seed_claim(scenario_db, claim_id="C1", qty=3)
    _payload(
        requests.handle_put_request(
            _event({"needed": 4}),
            {"shelterId": "S1", "item": "blankets"},
        )
    )
    before = (_get_stock(scenario_db), _get_request(scenario_db), _get_claim(scenario_db, "C1"))
    error = _expect_api_error(
        lambda: claims_adjust.handle_adjust_claim(_event({"qty": 5}), {"id": "C1"}),
        code="EXCEEDS_NEED",
        status=409,
    )
    assert error.extra["remaining"] == 1
    assert (
        _get_stock(scenario_db),
        _get_request(scenario_db),
        _get_claim(scenario_db, "C1"),
    ) == before
    assert_invariants(scenario_db)


@pytest.mark.parametrize("status", ["delivered", "cancelled"])
def test_adjust_rejects_inactive_claim_without_changes(
    scenario_db: dict[str, Any],
    status: str,
) -> None:
    seed_claim(scenario_db, claim_id="C1", qty=3, status=status)
    before = (_get_stock(scenario_db), _get_request(scenario_db), _get_claim(scenario_db, "C1"))
    _expect_api_error(
        lambda: claims_adjust.handle_adjust_claim(_event({"qty": 2}), {"id": "C1"}),
        code="CLAIM_NOT_ACTIVE",
        status=409,
    )
    assert (
        _get_stock(scenario_db),
        _get_request(scenario_db),
        _get_claim(scenario_db, "C1"),
    ) == before
    assert_invariants(scenario_db)


def test_deliver_twice_counts_fulfilled_once(scenario_db: dict[str, Any]) -> None:
    seed_claim(scenario_db, claim_id="C1", qty=3)
    first = _payload(claims_deliver.handle_deliver_claim({}, {"id": "C1"}))
    second = _payload(claims_deliver.handle_deliver_claim({}, {"id": "C1"}))
    assert first["claim"]["status"] == "delivered"
    assert first["request"]["fulfilled"] == 3
    assert first["request"]["remaining"] == 27
    assert second["alreadyDone"] is True
    assert second["request"]["fulfilled"] == 3
    assert_invariants(scenario_db)


def test_deliver_rejects_cancelled_claim_without_changes(scenario_db: dict[str, Any]) -> None:
    seed_claim(scenario_db, claim_id="C1", qty=3, status="cancelled")
    before = (_get_stock(scenario_db), _get_request(scenario_db), _get_claim(scenario_db, "C1"))
    _expect_api_error(
        lambda: claims_deliver.handle_deliver_claim({}, {"id": "C1"}),
        code="CLAIM_NOT_ACTIVE",
        status=409,
    )
    assert (
        _get_stock(scenario_db),
        _get_request(scenario_db),
        _get_claim(scenario_db, "C1"),
    ) == before
    assert_invariants(scenario_db)


def test_stock_delta_add_remove_and_errors(scenario_db: dict[str, Any]) -> None:
    assert _stock_delta(scenario_db, "P1", 3)["qty"] == 13
    assert _stock_delta(scenario_db, "P1", -2)["qty"] == 11
    error = _expect_api_error(
        lambda: stock.handle_stock_delta(
            _event({"delta": -12}),
            {"pointId": "P1", "item": "blankets"},
        ),
        code="STOCK_TOO_LOW",
        status=409,
    )
    assert error.extra["available"] == 11
    _expect_api_error(
        lambda: stock.handle_stock_delta(
            _event({"delta": 1}),
            {"pointId": "missing", "item": "blankets"},
        ),
        code="UNKNOWN_ITEM",
        status=404,
    )
    _expect_api_error(
        lambda: stock.handle_stock_delta(
            _event({"delta": 1}),
            {"pointId": "P1", "item": "jackets"},
        ),
        code="UNKNOWN_ITEM",
        status=404,
    )
    _expect_api_error(
        lambda: stock.handle_stock_delta(
            _event({"delta": 0}),
            {"pointId": "P1", "item": "blankets"},
        ),
        code="INVALID_INPUT",
        status=400,
    )
    assert _get_stock(scenario_db)["qty"] == 11
    assert_invariants(scenario_db)


def test_overview_nearest_sort_and_overallocation(scenario_db: dict[str, Any]) -> None:
    seed_claim(scenario_db, claim_id="C1", qty=10, point_id="P2", shelter_id="S1")
    _payload(
        requests.handle_put_request(
            _event({"needed": 5}),
            {"shelterId": "S1", "item": "blankets"},
        )
    )
    data = _payload(overview.handle_get_overview({"queryStringParameters": {"from": "P1"}}, {}))
    assert [point["pointId"] for point in data["points"]] == ["P1", "P2"]
    assert [shelter["shelterId"] for shelter in data["shelters"]] == ["S1", "S2"]
    assert data["points"][0]["distanceKm"] == 0.0
    assert data["points"][1]["distanceKm"] > data["points"][0]["distanceKm"]
    assert data["shelters"][0]["distanceKm"] < data["shelters"][1]["distanceKm"]
    request = data["shelters"][0]["requests"][0]
    assert request["remaining"] == -5
    assert request["unmet"] == 0
    assert request["overAllocatedBy"] == 5
    _expect_api_error(
        lambda: overview.handle_get_overview(
            {"queryStringParameters": {"from": "unknown"}},
            {},
        ),
        code="INVALID_INPUT",
        status=400,
    )
    assert_invariants(scenario_db)


def _parallel_calls(*calls: Callable[[], Any]) -> list[dict[str, Any]]:
    barrier = threading.Barrier(len(calls))

    def invoke(call: Callable[[], Any]) -> dict[str, Any]:
        barrier.wait(timeout=15)
        try:
            return {"ok": True, "response": call()}
        except ApiError as exc:
            return {"ok": False, "code": exc.code, "status": exc.status, "extra": exc.extra}

    with ThreadPoolExecutor(max_workers=len(calls)) as executor:
        futures = [executor.submit(invoke, call) for call in calls]
        return [future.result(timeout=30) for future in futures]


@pytest.fixture
def parallel_metrics(
    scenario_db: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, int]:
    del scenario_db
    with _METRICS_LOCK:
        for key in _PARALLEL_METRICS:
            _PARALLEL_METRICS[key] = 0
    local = threading.local()
    resource = boto3.resource(
        "dynamodb",
        endpoint_url=os.environ["DYNAMODB_ENDPOINT"],
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
    )
    real_client = resource.meta.client

    class ObservedClient:
        def __getattr__(self, name: str) -> Any:
            return getattr(real_client, name)

        def transact_write_items(self, **kwargs: Any) -> Any:
            local.transaction_conflict = False
            try:
                return real_client.transact_write_items(**kwargs)
            except ClientError as exc:
                reasons = exc.response.get("CancellationReasons", [])
                local.transaction_conflict = any(
                    reason.get("Code") == "TransactionConflict" for reason in reasons
                )
                if local.transaction_conflict:
                    with _METRICS_LOCK:
                        _PARALLEL_METRICS["transaction_conflicts"] += 1
                raise

    def retry_backoff() -> None:
        if getattr(local, "transaction_conflict", False):
            with _METRICS_LOCK:
                _PARALLEL_METRICS["transaction_retries"] += 1
            local.transaction_conflict = False
        transaction_backoff()

    for module in (claims_adjust, claims_deliver):
        monkeypatch.setattr(module, "get_ddb_client", lambda _resource: ObservedClient())
        monkeypatch.setattr(module, "backoff", retry_backoff)

    original_request_handler = requests.handle_put_request

    def count_request_conflict(event: dict[str, Any], params: dict[str, str]) -> Any:
        try:
            return original_request_handler(event, params)
        except ApiError as exc:
            if exc.code == "REQUEST_CONFLICT":
                with _METRICS_LOCK:
                    _PARALLEL_METRICS["request_conflicts"] += 1
            raise

    monkeypatch.setattr(requests, "handle_put_request", count_request_conflict)
    return _PARALLEL_METRICS


def test_parallel_scenarios_twenty_repetitions(
    scenario_db: dict[str, Any],
    parallel_metrics: dict[str, int],
) -> None:
    for _ in range(20):
        reset_scenario(scenario_db)
        edit_results = _parallel_calls(
            lambda: requests.handle_put_request(
                _event({"needed": 40}),
                {"shelterId": "S1", "item": "blankets"},
            ),
            lambda: requests.handle_put_request(
                _event({"needed": 50}),
                {"shelterId": "S1", "item": "blankets"},
            ),
        )
        assert all(result["ok"] for result in edit_results)
        edited = _get_request(scenario_db)
        assert edited["version"] == 3
        assert edited["remaining"] == edited["needed"]
        assert_invariants(scenario_db)

        reset_scenario(scenario_db)
        seed_claim(scenario_db, claim_id="C1", qty=1, shelter_id="S1")
        seed_claim(scenario_db, claim_id="C2", qty=1, shelter_id="S2")
        _stock_delta(scenario_db, "P1", -4)
        adjust_results = _parallel_calls(
            lambda: claims_adjust.handle_adjust_claim(_event({"qty": 5}), {"id": "C1"}),
            lambda: claims_adjust.handle_adjust_claim(_event({"qty": 5}), {"id": "C2"}),
        )
        assert sum(result["ok"] for result in adjust_results) == 1
        assert sorted(result.get("code", "OK") for result in adjust_results) == [
            "OK",
            "STOCK_TOO_LOW",
        ]
        assert_invariants(scenario_db)

        reset_scenario(scenario_db)
        seed_claim(scenario_db, claim_id="C1", qty=3)
        delivery_results = _parallel_calls(
            lambda: claims_deliver.handle_deliver_claim({}, {"id": "C1"}),
            lambda: claims_deliver.handle_deliver_claim({}, {"id": "C1"}),
        )
        assert all(result["ok"] for result in delivery_results)
        delivery_data = [_payload(result["response"]) for result in delivery_results]
        assert sum(data.get("alreadyDone") is True for data in delivery_data) == 1
        assert _get_request(scenario_db)["fulfilled"] == 3
        assert _get_claim(scenario_db, "C1")["status"] == "delivered"
        assert_invariants(scenario_db)

        reset_scenario(scenario_db)

        def remove_last_units() -> Any:
            return _stock_delta(scenario_db, "P1", -7)

        stock_results = _parallel_calls(remove_last_units, remove_last_units)
        assert sum(result["ok"] for result in stock_results) == 1
        assert sorted(result.get("code", "OK") for result in stock_results) == [
            "OK",
            "STOCK_TOO_LOW",
        ]
        assert _get_stock(scenario_db)["qty"] == 3
        assert_invariants(scenario_db)

        reset_scenario(scenario_db)
        seed_claim(scenario_db, claim_id="C1", qty=2)
        mixed_results = _parallel_calls(
            lambda: requests.handle_put_request(
                _event({"needed": 28}),
                {"shelterId": "S1", "item": "blankets"},
            ),
            lambda: claims_adjust.handle_adjust_claim(_event({"qty": 4}), {"id": "C1"}),
        )
        assert all(result["ok"] for result in mixed_results)
        assert_invariants(scenario_db)

    print(
        "Parallel scenario metrics: "
        f"TransactionConflict retries={parallel_metrics['transaction_retries']}, "
        f"conflict responses={parallel_metrics['transaction_conflicts']}, "
        f"REQUEST_CONFLICT results={parallel_metrics['request_conflicts']}"
    )
