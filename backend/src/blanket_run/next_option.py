"""Alternative claim suggestion helpers after a stock or need failure."""

from collections.abc import Iterable
from typing import Any

from boto3.dynamodb.conditions import Attr

from blanket_run.ddb import get_ddb_resource, get_table_names
from blanket_run.geo import haversine_km

Option = dict[str, Any]


def _to_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _coords(row: dict[str, Any]) -> tuple[float, float] | None:
    lat_raw = row.get("lat")
    lng_raw = row.get("lng")
    if lat_raw is None or lng_raw is None:
        return None
    try:
        return float(lat_raw), float(lng_raw)
    except (TypeError, ValueError):
        return None


def _matches_item(row: dict[str, Any], item: str) -> bool:
    return "item" not in row or row.get("item") == item


def choose_after_stock_failure(
    point_id: str,
    item: str,
    shelter_id: str,
    remaining: Any,
    stock_rows: Iterable[dict[str, Any]],
) -> Option | None:
    """Choose an alternative drop-off point (or smaller qty at the same point) from Stock rows."""
    need = _to_int(remaining)
    if need is None:
        return None
    need = max(0, need)
    if need == 0:
        return None

    rows = [row for row in stock_rows if _matches_item(row, item)]
    failed_point = next((row for row in rows if row.get("pointId") == point_id), None)
    if failed_point is None:
        return None

    same_qty = _to_int(failed_point.get("qty")) or 0
    if same_qty > 0:
        return {
            "pointId": point_id,
            "shelterId": shelter_id,
            "item": item,
            "qty": min(same_qty, need),
        }

    origin = _coords(failed_point)
    if origin is None:
        return None

    best_key: tuple[float, str] | None = None
    best_option: Option | None = None
    for row in rows:
        cand_id = row.get("pointId")
        if not cand_id or cand_id == point_id:
            continue
        cand_qty = _to_int(row.get("qty")) or 0
        if cand_qty <= 0:
            continue
        cand_coords = _coords(row)
        if cand_coords is None:
            continue

        dist = haversine_km(origin[0], origin[1], cand_coords[0], cand_coords[1])
        sort_key = (dist, str(cand_id))
        if best_key is None or sort_key < best_key:
            best_key = sort_key
            best_option = {
                "pointId": str(cand_id),
                "shelterId": shelter_id,
                "item": item,
                "qty": min(cand_qty, need),
            }

    return best_option


def choose_after_need_failure(
    point_id: str,
    item: str,
    failed_shelter_id: str,
    stock_rows: Iterable[dict[str, Any]],
    request_rows: Iterable[dict[str, Any]],
) -> Option | None:
    """Choose the nearest other shelter with remaining need for stock at point_id."""
    point_row = next(
        (row for row in stock_rows if _matches_item(row, item) and row.get("pointId") == point_id),
        None,
    )
    if point_row is None:
        return None

    point_qty = _to_int(point_row.get("qty")) or 0
    if point_qty <= 0:
        return None

    origin = _coords(point_row)
    if origin is None:
        return None

    best_key: tuple[float, str] | None = None
    best_option: Option | None = None
    for row in request_rows:
        if not _matches_item(row, item):
            continue
        cand_shelter = row.get("shelterId")
        if not cand_shelter or cand_shelter == failed_shelter_id:
            continue
        cand_remaining = _to_int(row.get("remaining")) or 0
        if cand_remaining <= 0:
            continue
        cand_coords = _coords(row)
        if cand_coords is None:
            continue

        dist = haversine_km(origin[0], origin[1], cand_coords[0], cand_coords[1])
        sort_key = (dist, str(cand_shelter))
        if best_key is None or sort_key < best_key:
            best_key = sort_key
            best_option = {
                "pointId": point_id,
                "shelterId": str(cand_shelter),
                "item": item,
                "qty": min(point_qty, cand_remaining),
            }

    return best_option


def _scan_by_item(table: Any, item: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    scan_kwargs: dict[str, Any] = {
        "ConsistentRead": True,
        "FilterExpression": Attr("item").eq(item),
    }
    while True:
        resp = table.scan(**scan_kwargs)
        items.extend(resp.get("Items", []))
        last_key = resp.get("LastEvaluatedKey")
        if not last_key:
            break
        scan_kwargs["ExclusiveStartKey"] = last_key
    return items


def suggest_after_stock_failure(
    point_id: str,
    item: str,
    shelter_id: str,
    *,
    resource: Any | None = None,
) -> Option | None:
    """Load Requests[shelter_id, item] and Stock for item, then suggest an alternative."""
    if resource is None:
        resource = get_ddb_resource()
    table_names = get_table_names()

    req_resp = resource.Table(table_names["requests"]).get_item(
        Key={"shelterId": shelter_id, "item": item},
        ConsistentRead=True,
    )
    req_item = req_resp.get("Item")
    if req_item is None:
        return None

    remaining = _to_int(req_item.get("remaining"))
    if remaining is None or remaining <= 0:
        return None

    stock_rows = _scan_by_item(resource.Table(table_names["stock"]), item)
    return choose_after_stock_failure(point_id, item, shelter_id, remaining, stock_rows)


def suggest_after_need_failure(
    point_id: str,
    item: str,
    failed_shelter_id: str,
    *,
    resource: Any | None = None,
) -> Option | None:
    """Load Stock[point_id, item] and Requests for item, then suggest an alternative."""
    if resource is None:
        resource = get_ddb_resource()
    table_names = get_table_names()

    stock_resp = resource.Table(table_names["stock"]).get_item(
        Key={"pointId": point_id, "item": item},
        ConsistentRead=True,
    )
    stock_item = stock_resp.get("Item")
    if stock_item is None:
        return None

    stock_qty = _to_int(stock_item.get("qty"))
    if stock_qty is None or stock_qty <= 0:
        return None

    request_rows = _scan_by_item(resource.Table(table_names["requests"]), item)
    return choose_after_need_failure(
        point_id,
        item,
        failed_shelter_id,
        [stock_item],
        request_rows,
    )
