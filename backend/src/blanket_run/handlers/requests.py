"""Shelter request update handler."""

import json
from datetime import UTC, datetime
from typing import Any

from botocore.exceptions import ClientError

from blanket_run.ddb import build_attr_names, get_ddb_resource, get_table_names
from blanket_run.errors import INVALID_INPUT, UNKNOWN_ITEM, ApiError
from blanket_run.notifications import notify_request_updated
from blanket_run.responses import ok
from blanket_run.txn import MAX_ATTEMPTS, backoff
from blanket_run.validation import int_field, str_field

REQUEST_CONFLICT = "REQUEST_CONFLICT"


def _body(event: dict[str, Any]) -> dict[str, Any]:
    try:
        body = json.loads(event.get("body") or "{}")
    except (TypeError, json.JSONDecodeError) as exc:
        raise ApiError(INVALID_INPUT, "Request body must be valid JSON", 400) from exc
    if not isinstance(body, dict):
        raise ApiError(INVALID_INPUT, "Request body must be a JSON object", 400)
    return body


def _with_derived(request: dict[str, Any]) -> dict[str, Any]:
    result = dict(request)
    remaining = int(result["remaining"])
    result["unmet"] = max(0, remaining)
    result["overAllocatedBy"] = max(0, -remaining)
    return result


def handle_put_request(event: dict[str, Any], params: dict[str, str]) -> dict[str, Any]:
    shelter_id = str_field({"shelterId": params.get("shelterId")}, "shelterId")
    item = str_field({"item": params.get("item")}, "item")
    needed = int_field(_body(event), "needed")

    resource = get_ddb_resource()
    table = resource.Table(get_table_names()["requests"])
    key = {"shelterId": shelter_id, "item": item}
    names = build_attr_names(["needed", "fulfilled", "version", "lastChange", "remaining"])

    for attempt in range(MAX_ATTEMPTS):
        response = table.get_item(Key=key, ConsistentRead=True)
        current = response.get("Item")
        if current is None:
            raise ApiError(UNKNOWN_ITEM, "Shelter request was not found", 404)

        fulfilled = int(current.get("fulfilled", 0))
        if needed < fulfilled:
            raise ApiError(
                INVALID_INPUT,
                "Needed quantity cannot be below the fulfilled quantity",
                400,
            )

        old_needed = int(current["needed"])
        version = int(current["version"])
        change = {
            "from": old_needed,
            "to": needed,
            "at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        }
        try:
            updated = table.update_item(
                Key=key,
                UpdateExpression=(
                    "SET #needed = :needed, #version = :nextVersion, "
                    "#lastChange = :lastChange ADD #remaining :diff"
                ),
                ConditionExpression=("#version = :seenVersion AND #fulfilled <= :needed"),
                ExpressionAttributeNames=names,
                ExpressionAttributeValues={
                    ":needed": needed,
                    ":nextVersion": version + 1,
                    ":lastChange": change,
                    ":diff": needed - old_needed,
                    ":seenVersion": version,
                },
                ReturnValues="ALL_NEW",
            )["Attributes"]
            result = _with_derived(updated)
            notify_request_updated(result)
            return ok({"request": result})
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                raise
            if attempt + 1 == MAX_ATTEMPTS:
                raise ApiError(
                    REQUEST_CONFLICT,
                    "the request was edited by someone else, please retry",
                    409,
                ) from exc
            backoff()

    raise ApiError(
        REQUEST_CONFLICT,
        "the request was edited by someone else, please retry",
        409,
    )
