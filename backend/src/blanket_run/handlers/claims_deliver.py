"""POST /claims/{id}/deliver handler."""

from typing import Any

from botocore.exceptions import ClientError

from blanket_run.ddb import build_attr_names, get_ddb_client, get_ddb_resource, get_table_names
from blanket_run.errors import (
    CLAIM_CHANGED,
    CLAIM_NOT_ACTIVE,
    CLAIM_NOT_FOUND,
    RETRY_LATER,
    UNKNOWN_ITEM,
    ApiError,
)
from blanket_run.responses import ok
from blanket_run.txn import (
    MAX_ATTEMPTS,
    any_retryable,
    backoff,
    cancellation_reasons,
    codes,
)
from blanket_run.validation import str_field


def _read_claim(table: Any, claim_id: str) -> dict[str, Any] | None:
    return table.get_item(Key={"claimId": claim_id}, ConsistentRead=True).get("Item")


def _request_summary(table: Any, claim: dict[str, Any]) -> dict[str, Any]:
    request = table.get_item(
        Key={"shelterId": claim["shelterId"], "item": claim["item"]},
        ConsistentRead=True,
    ).get("Item")
    if request is None:
        raise ApiError(UNKNOWN_ITEM, "Shelter request was not found", 404)
    remaining = int(request["remaining"])
    return {
        "shelterId": request["shelterId"],
        "item": request["item"],
        "shelterName": request["shelterName"],
        "needed": int(request["needed"]),
        "fulfilled": int(request["fulfilled"]),
        "remaining": remaining,
        "unmet": max(0, remaining),
        "overAllocatedBy": max(0, -remaining),
        "version": int(request["version"]),
        "lastChange": request.get("lastChange"),
    }


def _response(
    claim: dict[str, Any],
    requests_table: Any,
    *,
    already_done: bool = False,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "claim": claim,
        "request": _request_summary(requests_table, claim),
    }
    if already_done:
        data["alreadyDone"] = True
    return ok(data)


def handle_deliver_claim(event: dict[str, Any], params: dict[str, str]) -> dict[str, Any]:
    del event
    claim_id = str_field({"id": params.get("id")}, "id")
    tables = get_table_names()
    resource = get_ddb_resource()
    client = get_ddb_client(resource)
    claims_table = resource.Table(tables["claims"])
    requests_table = resource.Table(tables["requests"])
    claim_changed_retries = 0

    for attempt in range(MAX_ATTEMPTS):
        claim = _read_claim(claims_table, claim_id)
        if claim is None:
            raise ApiError(CLAIM_NOT_FOUND, "Claim was not found", 404)
        if claim.get("status") == "delivered":
            return _response(claim, requests_table, already_done=True)
        if claim.get("status") != "claimed":
            raise ApiError(CLAIM_NOT_ACTIVE, "Claim is no longer active", 409)

        quantity = int(claim["qty"])
        claim_names = build_attr_names(["status", "qty"])
        request_names = build_attr_names(["shelterId", "item", "fulfilled"])
        claim_update = {
            "TableName": tables["claims"],
            "Key": {"claimId": claim_id},
            "UpdateExpression": "SET #status = :delivered",
            "ConditionExpression": "#status = :claimed AND #qty = :qty",
            "ExpressionAttributeNames": claim_names,
            "ExpressionAttributeValues": {
                ":delivered": "delivered",
                ":claimed": "claimed",
                ":qty": quantity,
            },
            "ReturnValuesOnConditionCheckFailure": "ALL_OLD",
        }
        request_update = {
            "TableName": tables["requests"],
            "Key": {"shelterId": claim["shelterId"], "item": claim["item"]},
            "UpdateExpression": "ADD #fulfilled :qty",
            "ConditionExpression": ("attribute_exists(#shelterId) AND attribute_exists(#item)"),
            "ExpressionAttributeNames": request_names,
            "ExpressionAttributeValues": {":qty": quantity},
            "ReturnValuesOnConditionCheckFailure": "ALL_OLD",
        }
        try:
            client.transact_write_items(
                TransactItems=[{"Update": claim_update}, {"Update": request_update}]
            )
            updated = _read_claim(claims_table, claim_id)
            if updated is None:
                raise RuntimeError("Delivered claim disappeared after transaction")
            return _response(updated, requests_table)
        except ClientError as exc:
            reasons = cancellation_reasons(exc)
            if reasons is None:
                raise
            reason_codes = codes(reasons) + [None] * 2
            if reason_codes[0] == "ConditionalCheckFailed":
                current = _read_claim(claims_table, claim_id)
                if current is None:
                    raise ApiError(CLAIM_NOT_FOUND, "Claim was not found", 404) from exc
                if current.get("status") == "delivered":
                    return _response(current, requests_table, already_done=True)
                if current.get("status") != "claimed":
                    raise ApiError(CLAIM_NOT_ACTIVE, "Claim is no longer active", 409) from exc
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
            if reason_codes[1] == "ConditionalCheckFailed":
                raise ApiError(UNKNOWN_ITEM, "Shelter request was not found", 404) from exc
            raise

    raise ApiError(RETRY_LATER, "The transaction is busy; please retry", 503)
