"""POST /claims/{id}/adjust handler."""

import json
from typing import Any

from botocore.exceptions import ClientError

from blanket_run.ddb import build_attr_names, get_ddb_client, get_ddb_resource, get_table_names
from blanket_run.errors import (
    CLAIM_CHANGED,
    CLAIM_NOT_ACTIVE,
    CLAIM_NOT_FOUND,
    EXCEEDS_NEED,
    INVALID_INPUT,
    RETRY_LATER,
    STOCK_TOO_LOW,
    UNKNOWN_ITEM,
    ApiError,
)
from blanket_run.responses import ok
from blanket_run.txn import (
    MAX_ATTEMPTS,
    any_retryable,
    attr_int,
    backoff,
    cancellation_reasons,
    codes,
)
from blanket_run.validation import int_field, str_field


def _body(event: dict[str, Any]) -> dict[str, Any]:
    try:
        body = json.loads(event.get("body") or "{}")
    except (TypeError, json.JSONDecodeError) as exc:
        raise ApiError(INVALID_INPUT, "Request body must be valid JSON", 400) from exc
    if not isinstance(body, dict):
        raise ApiError(INVALID_INPUT, "Request body must be a JSON object", 400)
    return body


def _get_item(table: Any, key: dict[str, str]) -> dict[str, Any]:
    item = table.get_item(Key=key, ConsistentRead=True).get("Item")
    if item is None:
        raise ApiError(UNKNOWN_ITEM, "A stock or request item was not found", 404)
    return item


def _read_claim(table: Any, claim_id: str) -> dict[str, Any]:
    claim = table.get_item(Key={"claimId": claim_id}, ConsistentRead=True).get("Item")
    if claim is None:
        raise ApiError(CLAIM_NOT_FOUND, "Claim was not found", 404)
    if claim.get("status") != "claimed":
        raise ApiError(CLAIM_NOT_ACTIVE, "Claim is no longer active", 409)
    return claim


def _claim_changed(claim_table: Any, claim_id: str) -> dict[str, Any]:
    current = claim_table.get_item(Key={"claimId": claim_id}, ConsistentRead=True).get("Item")
    if current is None:
        raise ApiError(CLAIM_NOT_FOUND, "Claim was not found", 404)
    if current.get("status") != "claimed":
        raise ApiError(CLAIM_NOT_ACTIVE, "Claim is no longer active", 409)
    return current


def _result(resource: Any, tables: dict[str, str], claim: dict[str, Any]) -> dict[str, Any]:
    request = _get_item(
        resource.Table(tables["requests"]),
        {"shelterId": claim["shelterId"], "item": claim["item"]},
    )
    stock = _get_item(
        resource.Table(tables["stock"]),
        {"pointId": claim["pointId"], "item": claim["item"]},
    )
    remaining = int(request["remaining"])
    max_adjust_qty = int(claim["qty"]) + min(int(stock["qty"]), max(0, remaining))
    return ok({"claim": claim, "maxAdjustQty": max_adjust_qty})


def _failed_claim_update(
    claim_table: Any,
    claim_id: str,
    seen_qty: int,
    seen_version: int,
) -> dict[str, Any] | None:
    current = _claim_changed(claim_table, claim_id)
    if int(current["qty"]) != seen_qty or int(current["requestVersion"]) != seen_version:
        return current
    raise ApiError(CLAIM_CHANGED, "Claim changed; reload and try again", 409, claim=current)


def handle_adjust_claim(event: dict[str, Any], params: dict[str, str]) -> dict[str, Any]:
    claim_id = str_field({"id": params.get("id")}, "id")
    body = _body(event)
    is_keep = body.get("keep") is True
    if is_keep:
        if set(body) != {"keep"}:
            raise ApiError(INVALID_INPUT, "Send either {keep: true} or {qty}", 400)
        requested_qty = None
    else:
        if "keep" in body:
            raise ApiError(INVALID_INPUT, "The keep field must be true", 400)
        requested_qty = int_field(body, "qty")
        if set(body) != {"qty"}:
            raise ApiError(INVALID_INPUT, "Send either {keep: true} or {qty}", 400)

    tables = get_table_names()
    resource = get_ddb_resource()
    client = get_ddb_client(resource)
    claims_table = resource.Table(tables["claims"])
    requests_table = resource.Table(tables["requests"])
    stock_table = resource.Table(tables["stock"])
    claim_changed_retries = 0

    for attempt in range(MAX_ATTEMPTS):
        claim = _read_claim(claims_table, claim_id)
        request_key = {"shelterId": claim["shelterId"], "item": claim["item"]}
        stock_key = {"pointId": claim["pointId"], "item": claim["item"]}
        request = _get_item(requests_table, request_key)
        current_qty = int(claim["qty"])
        request_version = int(request["version"])
        new_qty = current_qty if is_keep else int(requested_qty)
        delta = new_qty - current_qty
        if delta == 0:
            names = build_attr_names(["requestVersion", "status", "qty"])
            try:
                updated = claims_table.update_item(
                    Key={"claimId": claim_id},
                    UpdateExpression="SET #requestVersion = :version",
                    ConditionExpression="#status = :claimed AND #qty = :qty",
                    ExpressionAttributeNames=names,
                    ExpressionAttributeValues={
                        ":version": request_version,
                        ":claimed": "claimed",
                        ":qty": current_qty,
                    },
                    ReturnValues="ALL_NEW",
                )["Attributes"]
                return _result(resource, tables, updated)
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                    raise
                current = _failed_claim_update(
                    claims_table, claim_id, current_qty, int(claim["requestVersion"])
                )
                if claim_changed_retries == 0:
                    claim_changed_retries += 1
                    continue
                raise ApiError(
                    CLAIM_CHANGED,
                    "Claim changed; reload and try again",
                    409,
                    claim=current,
                ) from exc

        request_names = build_attr_names(["remaining", "shelterId", "item"])
        stock_names = build_attr_names(["qty", "pointId", "item"])
        claim_names = build_attr_names(["qty", "requestVersion", "status"])
        if delta > 0:
            stock_update = {
                "TableName": tables["stock"],
                "Key": stock_key,
                "UpdateExpression": "ADD #qty :decrement",
                "ConditionExpression": (
                    "attribute_exists(#pointId) AND attribute_exists(#item) AND #qty >= :delta"
                ),
                "ExpressionAttributeNames": stock_names,
                "ExpressionAttributeValues": {":decrement": -delta, ":delta": delta},
                "ReturnValuesOnConditionCheckFailure": "ALL_OLD",
            }
            request_update = {
                "TableName": tables["requests"],
                "Key": request_key,
                "UpdateExpression": "ADD #remaining :decrement",
                "ConditionExpression": (
                    "attribute_exists(#shelterId) AND attribute_exists(#item) "
                    "AND #remaining >= :delta"
                ),
                "ExpressionAttributeNames": request_names,
                "ExpressionAttributeValues": {":decrement": -delta, ":delta": delta},
                "ReturnValuesOnConditionCheckFailure": "ALL_OLD",
            }
        else:
            released = -delta
            stock_update = {
                "TableName": tables["stock"],
                "Key": stock_key,
                "UpdateExpression": "ADD #qty :released",
                "ConditionExpression": ("attribute_exists(#pointId) AND attribute_exists(#item)"),
                "ExpressionAttributeNames": stock_names,
                "ExpressionAttributeValues": {":released": released},
                "ReturnValuesOnConditionCheckFailure": "ALL_OLD",
            }
            request_update = {
                "TableName": tables["requests"],
                "Key": request_key,
                "UpdateExpression": "ADD #remaining :released",
                "ConditionExpression": ("attribute_exists(#shelterId) AND attribute_exists(#item)"),
                "ExpressionAttributeNames": request_names,
                "ExpressionAttributeValues": {":released": released},
                "ReturnValuesOnConditionCheckFailure": "ALL_OLD",
            }
        claim_update = {
            "TableName": tables["claims"],
            "Key": {"claimId": claim_id},
            "UpdateExpression": ("SET #qty = :newQty, #requestVersion = :version"),
            "ConditionExpression": "#status = :claimed AND #qty = :seenQty",
            "ExpressionAttributeNames": claim_names,
            "ExpressionAttributeValues": {
                ":newQty": new_qty,
                ":version": request_version,
                ":claimed": "claimed",
                ":seenQty": current_qty,
            },
            "ReturnValuesOnConditionCheckFailure": "ALL_OLD",
        }

        try:
            client.transact_write_items(
                TransactItems=[
                    {"Update": stock_update},
                    {"Update": request_update},
                    {"Update": claim_update},
                ]
            )
            updated = _read_claim(claims_table, claim_id)
            return _result(resource, tables, updated)
        except ClientError as exc:
            reasons = cancellation_reasons(exc)
            if reasons is None:
                raise
            reason_codes = codes(reasons) + [None] * 3
            if reason_codes[2] == "ConditionalCheckFailed":
                current = _failed_claim_update(
                    claims_table, claim_id, current_qty, int(claim["requestVersion"])
                )
                if claim_changed_retries == 0:
                    claim_changed_retries += 1
                    continue
                raise ApiError(
                    CLAIM_CHANGED,
                    "Claim changed; reload and try again",
                    409,
                    claim=current,
                ) from exc
            if any_retryable(reasons):
                if attempt + 1 == MAX_ATTEMPTS:
                    raise ApiError(
                        RETRY_LATER,
                        "The transaction is busy; please retry",
                        503,
                    ) from exc
                backoff()
                continue
            if reason_codes[0] == "ConditionalCheckFailed":
                old = reasons[0].get("Item")
                available = attr_int(old, "qty")
                if available is None:
                    current_stock = stock_table.get_item(Key=stock_key, ConsistentRead=True).get(
                        "Item"
                    )
                    if current_stock is None:
                        raise ApiError(UNKNOWN_ITEM, "Stock item was not found", 404) from exc
                    available = int(current_stock["qty"])
                raise ApiError(
                    STOCK_TOO_LOW,
                    f"Only {available} units are available",
                    409,
                    available=available,
                ) from exc
            if reason_codes[1] == "ConditionalCheckFailed":
                old = reasons[1].get("Item")
                remaining = attr_int(old, "remaining")
                if remaining is None:
                    current_request = requests_table.get_item(
                        Key=request_key, ConsistentRead=True
                    ).get("Item")
                    if current_request is None:
                        raise ApiError(UNKNOWN_ITEM, "Shelter request was not found", 404) from exc
                    remaining = int(current_request["remaining"])
                raise ApiError(
                    EXCEEDS_NEED,
                    f"Only {remaining} units of need remain",
                    409,
                    remaining=remaining,
                ) from exc
            raise

    raise ApiError(RETRY_LATER, "The transaction is busy; please retry", 503)
