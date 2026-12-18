"""POST /stock/{pointId}/{item}/delta handler."""

import json
from typing import Any

from botocore.exceptions import ClientError

from blanket_run.ddb import build_attr_names, get_ddb_resource, get_table_names
from blanket_run.errors import INVALID_INPUT, STOCK_TOO_LOW, UNKNOWN_ITEM, ApiError
from blanket_run.responses import ok
from blanket_run.txn import attr_int
from blanket_run.validation import int_field, str_field


def _body(event: dict[str, Any]) -> dict[str, Any]:
    try:
        body = json.loads(event.get("body") or "{}")
    except (TypeError, json.JSONDecodeError) as exc:
        raise ApiError(INVALID_INPUT, "Request body must be valid JSON", 400) from exc
    if not isinstance(body, dict):
        raise ApiError(INVALID_INPUT, "Request body must be a JSON object", 400)
    return body


def handle_stock_delta(event: dict[str, Any], params: dict[str, str]) -> dict[str, Any]:
    point_id = str_field({"pointId": params.get("pointId")}, "pointId")
    item = str_field({"item": params.get("item")}, "item")
    body = _body(event)
    if set(body) != {"delta"}:
        raise ApiError(INVALID_INPUT, "Request body must contain only delta", 400)
    delta = int_field(body, "delta", min_value=None, non_zero=True)

    table = get_ddb_resource().Table(get_table_names()["stock"])
    key = {"pointId": point_id, "item": item}
    names = build_attr_names(["pointId", "item", "qty", "netDelta"])
    values: dict[str, Any] = {":delta": delta}
    condition = "attribute_exists(#pointId) AND attribute_exists(#item)"
    if delta < 0:
        condition += " AND #qty >= :minimum"
        values[":minimum"] = -delta

    try:
        updated = table.update_item(
            Key=key,
            UpdateExpression="ADD #qty :delta, #netDelta :delta",
            ConditionExpression=condition,
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
            ReturnValuesOnConditionCheckFailure="ALL_OLD",
        )["Attributes"]
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
            raise
        available = attr_int(exc.response.get("Item"), "qty")
        if available is None:
            current = table.get_item(Key=key, ConsistentRead=True).get("Item")
            if current is None:
                raise ApiError(UNKNOWN_ITEM, "Stock item was not found", 404) from exc
            available = int(current["qty"])
        raise ApiError(
            STOCK_TOO_LOW,
            f"Only {available} units are available",
            409,
            available=available,
        ) from exc

    return ok({"stock": updated})
