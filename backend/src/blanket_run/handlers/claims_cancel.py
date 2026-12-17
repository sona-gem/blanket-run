"""POST /claims/{id}/cancel handler (Owner: Person A)."""

import logging
from datetime import UTC, datetime
from typing import Any

from botocore.exceptions import ClientError

from blanket_run import txn
from blanket_run.ddb import get_ddb_resource, get_table_names
from blanket_run.errors import (
    CLAIM_CHANGED,
    CLAIM_NOT_ACTIVE,
    CLAIM_NOT_FOUND,
    ApiError,
)
from blanket_run.responses import err, ok
from blanket_run.validation import str_field

logger = logging.getLogger(__name__)


def _record_activity_best_effort(
    activity_table: Any,
    *,
    claim: dict[str, Any],
    seen: int,
) -> None:
    created_at = datetime.now(UTC).isoformat()
    claim_id = claim["claimId"]
    try:
        activity_table.put_item(
            Item={
                "feed": "main",
                "sk": f"{created_at}#{claim_id}",
                "kind": "claim_cancelled",
                "text": (
                    f"{claim['volunteer']} cancelled {seen} {claim['item']} "
                    f"from {claim['pointId']} for {claim['shelterId']}"
                ),
            }
        )
    except Exception:
        logger.warning(
            "Failed to write Activity row for cancelled claim %s", claim_id, exc_info=True
        )


def handle_cancel_claim(event: dict[str, Any], params: dict[str, str]) -> dict[str, Any]:
    """Cancel an active claim and restore Stock.qty and Requests.remaining."""
    del event
    try:
        claim_id = str_field({"id": params.get("id")}, "id")
    except ApiError as exc:
        return err(exc.code, exc.message, exc.status, **exc.extra)

    resource = get_ddb_resource()
    client = resource.meta.client
    table_names = get_table_names()

    claims_table = resource.Table(table_names["claims"])
    activity_table = resource.Table(table_names["activity"])

    for attempt in range(txn.MAX_ATTEMPTS):
        claim_resp = claims_table.get_item(
            Key={"claimId": claim_id},
            ConsistentRead=True,
        )
        claim = claim_resp.get("Item")
        if claim is None:
            return err(CLAIM_NOT_FOUND, "Claim not found.", 404)

        status = claim.get("status")
        if status == "cancelled":
            return ok({"claim": claim, "alreadyDone": True}, status=200)
        if status != "claimed":
            return err(CLAIM_NOT_ACTIVE, "Claim is no longer active.", 409)

        seen = int(claim["qty"])
        transact_items = [
            {
                "Update": {
                    "TableName": table_names["claims"],
                    "Key": {"claimId": claim_id},
                    "UpdateExpression": "SET #s = :cancelled",
                    "ConditionExpression": "#s = :claimed AND qty = :seen",
                    "ExpressionAttributeNames": {"#s": "status"},
                    "ExpressionAttributeValues": {
                        ":cancelled": "cancelled",
                        ":claimed": "claimed",
                        ":seen": seen,
                    },
                }
            },
            {
                "Update": {
                    "TableName": table_names["stock"],
                    "Key": {"pointId": claim["pointId"], "item": claim["item"]},
                    "UpdateExpression": "ADD qty :seen",
                    "ConditionExpression": "attribute_exists(pointId)",
                    "ExpressionAttributeValues": {":seen": seen},
                }
            },
            {
                "Update": {
                    "TableName": table_names["requests"],
                    "Key": {"shelterId": claim["shelterId"], "item": claim["item"]},
                    "UpdateExpression": "ADD remaining :seen",
                    "ConditionExpression": "attribute_exists(shelterId)",
                    "ExpressionAttributeValues": {":seen": seen},
                }
            },
        ]

        try:
            client.transact_write_items(TransactItems=transact_items)
        except ClientError as exc:
            reasons = txn.cancellation_reasons(exc)
            if reasons is None:
                raise
            # 1. Transient conflict / throttling -> backoff and retry.
            if txn.any_retryable(reasons):
                if attempt + 1 < txn.MAX_ATTEMPTS:
                    txn.backoff()
                continue
            # 2. Action 0 failed -> claim status or qty changed; re-read from the top.
            reason_codes = txn.codes(reasons)
            if reason_codes and reason_codes[0] == "ConditionalCheckFailed":
                continue
            # 3. Anything else -> re-raise.
            raise

        cancelled_claim = {**claim, "status": "cancelled"}
        _record_activity_best_effort(activity_table, claim=cancelled_claim, seen=seen)
        return ok({"claim": cancelled_claim}, status=200)

    return err(CLAIM_CHANGED, "Claim changed or conflicted; please retry.", 409)
