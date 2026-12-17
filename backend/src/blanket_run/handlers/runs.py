"""Volunteer runs handler."""

from typing import Any

from blanket_run.ddb import build_attr_names, get_ddb_client, get_ddb_resource, get_table_names
from blanket_run.errors import UNKNOWN_ITEM, ApiError
from blanket_run.responses import ok
from blanket_run.txn import MAX_ATTEMPTS, backoff
from blanket_run.validation import str_field

_CLAIM_FIELDS = (
    "claimId",
    "pointId",
    "item",
    "shelterId",
    "originalQty",
    "qty",
    "requestVersion",
    "status",
)


def _batch_get(
    client: Any, table_name: str, keys: list[dict[str, str]]
) -> dict[tuple[str, ...], dict[str, Any]]:
    found: dict[tuple[str, ...], dict[str, Any]] = {}
    key_names = tuple(keys[0]) if keys else ()
    for offset in range(0, len(keys), 100):
        batch_keys = keys[offset : offset + 100]
        request_items: dict[str, Any] = {
            table_name: {
                "Keys": [dict(entry) for entry in batch_keys],
                "ConsistentRead": True,
            }
        }
        for attempt in range(MAX_ATTEMPTS):
            response = client.batch_get_item(RequestItems=request_items)
            for item in response.get("Responses", {}).get(table_name, []):
                found[tuple(str(item[key]) for key in key_names)] = item
            request_items = response.get("UnprocessedKeys", {})
            if not request_items:
                break
            if attempt + 1 == MAX_ATTEMPTS:
                raise RuntimeError(f"DynamoDB left unprocessed keys for {table_name}")
            backoff()
    return found


def handle_get_runs(event: dict[str, Any], params: dict[str, str]) -> dict[str, Any]:
    del params
    query = event.get("queryStringParameters") or {}
    volunteer = str_field(query, "volunteer")
    tables = get_table_names()
    resource = get_ddb_resource()
    claims_table = resource.Table(tables["claims"])

    names = build_attr_names(["volunteer", "status"])
    claims: list[dict[str, Any]] = []
    scan_args: dict[str, Any] = {
        "ConsistentRead": True,
        "FilterExpression": "#volunteer = :volunteer AND #status = :claimed",
        "ExpressionAttributeNames": names,
        "ExpressionAttributeValues": {":volunteer": volunteer, ":claimed": "claimed"},
    }
    while True:
        page = claims_table.scan(**scan_args)
        claims.extend(page.get("Items", []))
        last_key = page.get("LastEvaluatedKey")
        if not last_key:
            break
        scan_args["ExclusiveStartKey"] = last_key

    request_keys = list(
        {
            (claim["shelterId"], claim["item"]): {
                "shelterId": claim["shelterId"],
                "item": claim["item"],
            }
            for claim in claims
        }.values()
    )
    stock_keys = list(
        {
            (claim["pointId"], claim["item"]): {
                "pointId": claim["pointId"],
                "item": claim["item"],
            }
            for claim in claims
        }.values()
    )
    client = get_ddb_client(resource)
    requests = _batch_get(client, tables["requests"], request_keys)
    stocks = _batch_get(client, tables["stock"], stock_keys)

    runs: list[dict[str, Any]] = []
    for source_claim in claims:
        claim = {key: source_claim[key] for key in _CLAIM_FIELDS}
        request = requests.get((str(claim["shelterId"]), str(claim["item"])))
        stock = stocks.get((str(claim["pointId"]), str(claim["item"])))
        if request is None or stock is None:
            raise ApiError(
                UNKNOWN_ITEM,
                "A request or stock item for this run was not found",
                404,
            )
        remaining = int(request["remaining"])
        last_change = request.get("lastChange")
        request_summary = {
            "shelterName": request["shelterName"],
            "needed": int(request["needed"]),
            "fulfilled": int(request["fulfilled"]),
            "remaining": remaining,
            "version": int(request["version"]),
            "lastChange": last_change,
        }
        stock_qty = int(stock["qty"])
        runs.append(
            {
                "claim": claim,
                "request": request_summary,
                "changed": int(request["version"]) > int(claim["requestVersion"]),
                "lastChange": last_change,
                "unmet": max(0, remaining),
                "overAllocatedBy": max(0, -remaining),
                "maxAdjustQty": int(claim["qty"]) + min(stock_qty, max(0, remaining)),
                "_createdAt": source_claim.get("createdAt", ""),
            }
        )

    runs.sort(key=lambda run: run["_createdAt"], reverse=True)
    for run in runs:
        del run["_createdAt"]
    return ok({"runs": runs})
