"""Seed the demo DynamoDB tables; reset is deliberately guarded."""

import argparse
import os
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import ClientError

_STOCK_SEED = (
    {
        "pointId": "P1",
        "item": "blankets",
        "qty": 10,
        "pointName": "Kottayam Collection Point",
        "lat": Decimal("9.5916"),
        "lng": Decimal("76.5222"),
    },
    {
        "pointId": "P1",
        "item": "jackets",
        "qty": 6,
        "pointName": "Kottayam Collection Point",
        "lat": Decimal("9.5916"),
        "lng": Decimal("76.5222"),
    },
    {
        "pointId": "P2",
        "item": "blankets",
        "qty": 24,
        "pointName": "Ettumanoor Drop-off",
        "lat": Decimal("9.6706"),
        "lng": Decimal("76.5624"),
    },
    {
        "pointId": "P2",
        "item": "jackets",
        "qty": 12,
        "pointName": "Ettumanoor Drop-off",
        "lat": Decimal("9.6706"),
        "lng": Decimal("76.5624"),
    },
    {
        "pointId": "P3",
        "item": "blankets",
        "qty": 8,
        "pointName": "Pala Church Hall",
        "lat": Decimal("9.7140"),
        "lng": Decimal("76.6850"),
    },
    {
        "pointId": "P3",
        "item": "jackets",
        "qty": 15,
        "pointName": "Pala Church Hall",
        "lat": Decimal("9.7140"),
        "lng": Decimal("76.6850"),
    },
)
_REQUEST_SEED = (
    {
        "shelterId": "S1",
        "item": "blankets",
        "needed": 30,
        "fulfilled": 0,
        "remaining": 30,
        "version": 1,
        "shelterName": "St Mary's Night Shelter",
        "lat": Decimal("9.5985"),
        "lng": Decimal("76.5260"),
    },
    {
        "shelterId": "S1",
        "item": "jackets",
        "needed": 10,
        "fulfilled": 0,
        "remaining": 10,
        "version": 1,
        "shelterName": "St Mary's Night Shelter",
        "lat": Decimal("9.5985"),
        "lng": Decimal("76.5260"),
    },
    {
        "shelterId": "S2",
        "item": "blankets",
        "needed": 20,
        "fulfilled": 0,
        "remaining": 20,
        "version": 1,
        "shelterName": "Riverside Care Home",
        "lat": Decimal("9.6130"),
        "lng": Decimal("76.5450"),
    },
    {
        "shelterId": "S2",
        "item": "jackets",
        "needed": 15,
        "fulfilled": 0,
        "remaining": 15,
        "version": 1,
        "shelterName": "Riverside Care Home",
        "lat": Decimal("9.6130"),
        "lng": Decimal("76.5450"),
    },
    {
        "shelterId": "S3",
        "item": "blankets",
        "needed": 12,
        "fulfilled": 0,
        "remaining": 12,
        "version": 1,
        "shelterName": "Hope Street Shelter",
        "lat": Decimal("9.6600"),
        "lng": Decimal("76.5500"),
    },
    {
        "shelterId": "S3",
        "item": "jackets",
        "needed": 8,
        "fulfilled": 0,
        "remaining": 8,
        "version": 1,
        "shelterName": "Hope Street Shelter",
        "lat": Decimal("9.6600"),
        "lng": Decimal("76.5500"),
    },
)
_KEY_FIELDS = {
    "stock": ("pointId", "item"),
    "requests": ("shelterId", "item"),
    "claims": ("claimId",),
    "activity": ("feed", "sk"),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed Blanket Run DynamoDB tables.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--reset", action="store_true", help="Clear all demo items before seeding.")
    mode.add_argument(
        "--check", action="store_true", help="Verify the demo fixture without writes."
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Confirm the destructive reset (required together with --reset).",
    )
    args = parser.parse_args()
    if args.yes and not args.reset:
        parser.error("--yes is only valid with --reset")
    return args


def _helpers():
    source = str(Path(__file__).resolve().parents[1] / "backend" / "src")
    if source not in sys.path:
        sys.path.insert(0, source)
    from blanket_run.ddb import build_attr_names, get_table_names

    return build_attr_names, get_table_names


def _resource() -> Any:
    endpoint = os.environ.get("DYNAMODB_ENDPOINT")
    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
    options: dict[str, Any] = {}
    if endpoint:
        options["endpoint_url"] = endpoint
    if region:
        options["region_name"] = region
    return boto3.resource("dynamodb", **options)


def _count(table: Any) -> int:
    count = 0
    args: dict[str, Any] = {"ConsistentRead": True, "Select": "COUNT"}
    while True:
        page = table.scan(**args)
        count += int(page.get("Count", 0))
        last_key = page.get("LastEvaluatedKey")
        if not last_key:
            return count
        args["ExclusiveStartKey"] = last_key


def _configured_activity_table(resource: Any, table_name: str) -> Any | None:
    try:
        resource.meta.client.describe_table(TableName=table_name)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ResourceNotFoundException":
            return None
        raise
    return resource.Table(table_name)


def _delete_all(table: Any, key_fields: tuple[str, ...]) -> None:
    args: dict[str, Any] = {"ConsistentRead": True}
    while True:
        page = table.scan(**args)
        with table.batch_writer() as batch:
            for item in page.get("Items", []):
                batch.delete_item(Key={field: item[field] for field in key_fields})
        last_key = page.get("LastEvaluatedKey")
        if not last_key:
            return
        args["ExclusiveStartKey"] = last_key


def _insert_missing(
    table: Any, rows: tuple[dict[str, Any], ...], key_fields: tuple[str, ...]
) -> None:
    build_attr_names, _ = _helpers()
    key_names = build_attr_names(key_fields)
    condition = " AND ".join(f"attribute_not_exists(#{field})" for field in key_fields)
    for row in rows:
        try:
            table.put_item(
                Item=row,
                ConditionExpression=condition,
                ExpressionAttributeNames=key_names,
            )
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                raise


def _scan_items(table: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    args: dict[str, Any] = {"ConsistentRead": True}
    while True:
        page = table.scan(**args)
        items.extend(page.get("Items", []))
        last_key = page.get("LastEvaluatedKey")
        if not last_key:
            return items
        args["ExclusiveStartKey"] = last_key


def stock_baseline() -> dict[tuple[str, str], int]:
    """Return starting inventory by collection point and item."""
    return {(row["pointId"], row["item"]): row["qty"] for row in _STOCK_SEED}


def request_seed_keys() -> set[tuple[str, str]]:
    """Return shelter and item pairs required by the demo fixture."""
    return {(row["shelterId"], row["item"]) for row in _REQUEST_SEED}


def check_seed(resource: Any, tables: dict[str, str]) -> bool:
    """Check stock and request keys and counters, and confirm there are no claims."""
    stock_rows = _scan_items(resource.Table(tables["stock"]))
    request_rows = _scan_items(resource.Table(tables["requests"]))
    claims_count = _count(resource.Table(tables["claims"]))
    expected_stock = stock_baseline()
    actual_stock = {(row["pointId"], row["item"]): int(row["qty"]) for row in stock_rows}
    stock_ok = actual_stock == expected_stock and all(
        row.get("netDelta", 0) == 0 for row in stock_rows
    )
    request_fields = ("needed", "fulfilled", "remaining", "version")
    expected_requests = {
        (row["shelterId"], row["item"]): tuple(row[field] for field in request_fields)
        for row in _REQUEST_SEED
    }
    actual_requests = {
        (row["shelterId"], row["item"]): tuple(row.get(field) for field in request_fields)
        for row in request_rows
    }
    requests_ok = actual_requests == expected_requests
    claims_ok = claims_count == 0
    print(f"{'PASS' if stock_ok else 'FAIL'} stock matches seed")
    print(f"{'PASS' if requests_ok else 'FAIL'} request keys and counters match seed")
    print(f"{'PASS' if claims_ok else 'FAIL'} no claims exist")
    return stock_ok and requests_ok and claims_ok


def run_seed(
    resource: Any,
    tables: dict[str, str],
    *,
    reset: bool = False,
    confirmed: bool = False,
) -> bool:
    if reset and (os.environ.get("ALLOW_RESET") != "1" or not confirmed):
        raise PermissionError("Reset requires ALLOW_RESET=1 and --yes")

    stock_table = resource.Table(tables["stock"])
    requests_table = resource.Table(tables["requests"])
    claims_table = resource.Table(tables["claims"])
    activity_table = _configured_activity_table(resource, tables["activity"]) if reset else None
    if reset:
        active_tables = {
            "Stock": stock_table,
            "Requests": requests_table,
            "Claims": claims_table,
        }
        if activity_table is not None:
            active_tables["Activity"] = activity_table
        print(
            "Tables before reset: "
            + ", ".join(f"{name}={table.name}" for name, table in active_tables.items())
        )
        before = {name: _count(table) for name, table in active_tables.items()}
        print(f"Item counts before reset: {before}")
        _delete_all(stock_table, _KEY_FIELDS["stock"])
        _delete_all(requests_table, _KEY_FIELDS["requests"])
        _delete_all(claims_table, _KEY_FIELDS["claims"])
        if activity_table is not None:
            _delete_all(activity_table, _KEY_FIELDS["activity"])

    _insert_missing(stock_table, _STOCK_SEED, _KEY_FIELDS["stock"])
    _insert_missing(requests_table, _REQUEST_SEED, _KEY_FIELDS["requests"])
    passed = check_seed(resource, tables)

    if reset:
        after = {name: _count(table) for name, table in active_tables.items()}
        print(
            "Tables after reset: "
            + ", ".join(f"{name}={table.name}" for name, table in active_tables.items())
        )
        print(f"Item counts after reset: {after}")
    return passed


def main() -> None:
    args = parse_args()
    if args.reset and (os.environ.get("ALLOW_RESET") != "1" or not args.yes):
        raise SystemExit("Reset requires ALLOW_RESET=1 and both --reset --yes")
    _, get_table_names = _helpers()
    resource = _resource()
    tables = get_table_names()
    if args.check:
        passed = check_seed(resource, tables)
    else:
        passed = run_seed(resource, tables, reset=args.reset, confirmed=args.yes)
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
