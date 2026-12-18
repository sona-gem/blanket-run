"""POST /claims handler (Owner: Person A)."""

import base64
import json
import logging
import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

from boto3.dynamodb.types import TypeDeserializer
from botocore.exceptions import BotoCoreError, ClientError

from blanket_run.ddb import get_ddb_client, get_ddb_resource, get_table_names
from blanket_run.errors import (
    EXCEEDS_NEED,
    INVALID_INPUT,
    RETRY_LATER,
    STOCK_TOO_LOW,
    UNKNOWN_ITEM,
    ApiError,
)
from blanket_run.next_option import (
    suggest_after_need_failure,
    suggest_after_stock_failure,
)
from blanket_run.notifications import notify_claim_created
from blanket_run.responses import err, ok
from blanket_run.validation import int_field, str_field, uuid_field

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
_TRANSIENT_REASON_CODES = frozenset(
    {
        "TransactionConflict",
        "ThrottlingError",
        "ProvisionedThroughputExceeded",
    }
)

_DESERIALIZER = TypeDeserializer()


@dataclass(frozen=True)
class CancellationDecision:
    """Outcome of inspecting TransactionCanceledException CancellationReasons."""

    action: Literal["return", "retry_backoff", "retry_version"]
    response: dict[str, Any] | None = None
    new_version: int | None = None


def _deserialize_item(raw_item: dict[str, Any]) -> dict[str, Any]:
    # Support both DynamoDB wire format ({"qty": {"N": "3"}}) and plain Python dicts.
    if all(isinstance(v, dict) and len(v) == 1 for v in raw_item.values()):
        return {key: _DESERIALIZER.deserialize(val) for key, val in raw_item.items()}
    return dict(raw_item)


def _reason_code(reasons: list[dict[str, Any]], index: int) -> str | None:
    if index >= len(reasons):
        return None
    code = reasons[index].get("Code")
    return None if code in (None, "None") else str(code)


def _parse_body(event: dict[str, Any]) -> dict[str, Any]:
    raw_body = event.get("body")
    if raw_body is None or raw_body == "":
        raise ApiError(INVALID_INPUT, "Request body is required", 400)

    if isinstance(raw_body, dict):
        return raw_body

    if not isinstance(raw_body, str):
        raise ApiError(INVALID_INPUT, "Request body must be JSON", 400)

    if event.get("isBase64Encoded"):
        try:
            raw_body = base64.b64decode(raw_body).decode("utf-8")
        except (ValueError, UnicodeDecodeError) as exc:
            raise ApiError(INVALID_INPUT, "Invalid base64 request body", 400) from exc

    try:
        parsed = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise ApiError(INVALID_INPUT, "Request body must be valid JSON", 400) from exc

    if not isinstance(parsed, dict):
        raise ApiError(INVALID_INPUT, "Request body must be a JSON object", 400)
    return parsed


def _fetch_existing_claim(
    claims_table: Any,
    claim_id: str,
    fallback_old_item: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    resp = claims_table.get_item(Key={"claimId": claim_id}, ConsistentRead=True)
    item = resp.get("Item")
    if item is not None:
        return dict(item)
    if fallback_old_item is not None:
        return _deserialize_item(fallback_old_item)
    return None


def _next_option(
    suggest: Callable[..., dict[str, Any] | None],
    resource: Any | None,
    point_id: str,
    item: str,
    shelter_id: str,
) -> dict[str, Any] | None:
    if resource is None:
        return None
    try:
        return suggest(point_id, item, shelter_id, resource=resource)
    except (BotoCoreError, ClientError):
        logger.warning("Could not read alternative pickup availability", exc_info=True)
        return None


def resolve_transaction_cancellation(
    exc: ClientError,
    reasons: list[dict[str, Any]],
    *,
    attempt: int,
    max_attempts: int,
    claims_table: Any,
    requests_table: Any,
    claim_id: str,
    point_id: str,
    shelter_id: str,
    item: str,
    qty: int,
    expected_version: int,
    resource: Any | None = None,
) -> CancellationDecision:
    """Evaluate CancellationReasons (one per action, in order) using the spec precedence."""
    # 1. Action 2 failed -> duplicate claimId: return the existing claim (200).
    if _reason_code(reasons, 2) == "ConditionalCheckFailed":
        existing = _fetch_existing_claim(
            claims_table,
            claim_id,
            reasons[2].get("Item") if len(reasons) > 2 else None,
        )
        if existing is not None:
            return CancellationDecision(
                action="return", response=ok({"claim": existing}, status=200)
            )
        raise exc

    # 2. Any transient conflict / throttling -> backoff and retry, max attempts then 503.
    if any(_reason_code(reasons, i) in _TRANSIENT_REASON_CODES for i in range(len(reasons))):
        if attempt < max_attempts:
            return CancellationDecision(action="retry_backoff")
        return CancellationDecision(
            action="return",
            response=err(RETRY_LATER, "Database busy; please retry", 503),
        )

    # 3. Action 0 failed -> 409 STOCK_TOO_LOW with available count from ALL_OLD (or 404 if missing).
    if _reason_code(reasons, 0) == "ConditionalCheckFailed":
        old_raw = reasons[0].get("Item") if reasons else None
        if not old_raw:
            return CancellationDecision(
                action="return",
                response=err(
                    UNKNOWN_ITEM,
                    f"Unknown stock point '{point_id}' for item '{item}'",
                    404,
                ),
            )
        old_stock = _deserialize_item(old_raw)
        raw_qty = old_stock.get("qty", 0)
        available = int(raw_qty) if isinstance(raw_qty, (int, Decimal)) else int(str(raw_qty))
        return CancellationDecision(
            action="return",
            response=err(
                STOCK_TOO_LOW,
                f"Only {available} {item} available at {point_id}",
                409,
                available=available,
                nextOption=_next_option(
                    suggest_after_stock_failure, resource, point_id, item, shelter_id
                ),
            ),
        )

    # 4. Action 1 failed -> re-read request; if version changed retry, else 409 EXCEEDS_NEED.
    if _reason_code(reasons, 1) == "ConditionalCheckFailed":
        req_resp = requests_table.get_item(
            Key={"shelterId": shelter_id, "item": item},
            ConsistentRead=True,
        )
        req_item = req_resp.get("Item")
        if req_item is None:
            return CancellationDecision(
                action="return",
                response=err(
                    UNKNOWN_ITEM,
                    f"Unknown request for shelter '{shelter_id}' and item '{item}'",
                    404,
                ),
            )
        new_version = int(req_item["version"])
        if new_version != expected_version:
            if attempt < max_attempts:
                return CancellationDecision(action="retry_version", new_version=new_version)
            return CancellationDecision(
                action="return",
                response=err(RETRY_LATER, "Request updated concurrently; please retry", 503),
            )
        return CancellationDecision(
            action="return",
            response=err(
                EXCEEDS_NEED,
                f"Requested qty {qty} exceeds remaining shelter need",
                409,
                remaining=max(0, int(req_item["remaining"])),
                nextOption=_next_option(
                    suggest_after_need_failure, resource, point_id, item, shelter_id
                ),
            ),
        )

    # 5. Anything else -> re-raise.
    raise exc


def _record_activity_best_effort(
    activity_table: Any,
    *,
    claim_id: str,
    created_at: str,
    volunteer: str,
    qty: int,
    item: str,
    point_id: str,
    shelter_id: str,
) -> None:
    try:
        activity_table.put_item(
            Item={
                "feed": "main",
                "sk": f"{created_at}#{claim_id}",
                "kind": "claim_created",
                "text": f"{volunteer} claimed {qty} {item} from {point_id} for {shelter_id}",
            }
        )
    except Exception:
        logger.warning("Failed to write Activity row for claim %s", claim_id, exc_info=True)


def handle_create_claim(
    event: dict[str, Any],
    params: dict[str, str],
    *,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Create a claim transactionally or return an existing claim for idempotent claimId."""
    del params
    try:
        body = _parse_body(event)
        claim_id = uuid_field(body, "claimId")
        point_id = str_field(body, "pointId")
        item = str_field(body, "item")
        qty = int_field(body, "qty")
        shelter_id = str_field(body, "shelterId")
        volunteer = str_field(body, "volunteer")
    except ApiError as exc:
        return err(exc.code, exc.message, exc.status, **exc.extra)

    resource = get_ddb_resource()
    client = get_ddb_client(resource)
    table_names = get_table_names()

    claims_table = resource.Table(table_names["claims"])
    requests_table = resource.Table(table_names["requests"])
    activity_table = resource.Table(table_names["activity"])

    existing = _fetch_existing_claim(claims_table, claim_id)
    if existing is not None:
        return ok({"claim": existing}, status=200)

    req_resp = requests_table.get_item(
        Key={"shelterId": shelter_id, "item": item},
        ConsistentRead=True,
    )
    req_item = req_resp.get("Item")
    if req_item is None:
        return err(
            UNKNOWN_ITEM,
            f"Unknown request for shelter '{shelter_id}' and item '{item}'",
            404,
        )

    version = int(req_item["version"])
    created_at = datetime.now(UTC).isoformat()

    for attempt in range(1, MAX_ATTEMPTS + 1):
        claim_item: dict[str, Any] = {
            "claimId": claim_id,
            "pointId": point_id,
            "item": item,
            "originalQty": qty,
            "qty": qty,
            "shelterId": shelter_id,
            "volunteer": volunteer,
            "requestVersion": version,
            "status": "claimed",
            "createdAt": created_at,
        }
        transact_items = [
            {
                "Update": {
                    "TableName": table_names["stock"],
                    "Key": {"pointId": point_id, "item": item},
                    "UpdateExpression": "SET qty = qty - :n",
                    "ConditionExpression": "qty >= :n",
                    "ExpressionAttributeValues": {":n": qty},
                    "ReturnValuesOnConditionCheckFailure": "ALL_OLD",
                }
            },
            {
                "Update": {
                    "TableName": table_names["requests"],
                    "Key": {"shelterId": shelter_id, "item": item},
                    "UpdateExpression": "SET remaining = remaining - :n",
                    "ConditionExpression": "remaining >= :n AND #v = :v",
                    "ExpressionAttributeNames": {"#v": "version"},
                    "ExpressionAttributeValues": {":n": qty, ":v": version},
                    "ReturnValuesOnConditionCheckFailure": "ALL_OLD",
                }
            },
            {
                "Put": {
                    "TableName": table_names["claims"],
                    "Item": claim_item,
                    "ConditionExpression": "attribute_not_exists(claimId)",
                    "ReturnValuesOnConditionCheckFailure": "ALL_OLD",
                }
            },
        ]

        try:
            client.transact_write_items(TransactItems=transact_items)
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code")
            if error_code != "TransactionCanceledException":
                raise
            reasons = exc.response.get("CancellationReasons") or []
            decision = resolve_transaction_cancellation(
                exc,
                reasons,
                attempt=attempt,
                max_attempts=MAX_ATTEMPTS,
                claims_table=claims_table,
                requests_table=requests_table,
                claim_id=claim_id,
                point_id=point_id,
                shelter_id=shelter_id,
                item=item,
                qty=qty,
                expected_version=version,
                resource=resource,
            )
            if decision.action == "return":
                assert decision.response is not None
                return decision.response
            if decision.action == "retry_backoff":
                sleep_fn(random.uniform(0.02, 0.08) * attempt)
                continue
            if decision.action == "retry_version":
                assert decision.new_version is not None
                version = decision.new_version
                continue

        _record_activity_best_effort(
            activity_table,
            claim_id=claim_id,
            created_at=created_at,
            volunteer=volunteer,
            qty=qty,
            item=item,
            point_id=point_id,
            shelter_id=shelter_id,
        )
        notify_claim_created(claim_item)
        return ok({"claim": claim_item}, status=201)

    return err(RETRY_LATER, "Transaction retries exhausted; please retry", 503)
