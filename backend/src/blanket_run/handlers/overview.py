"""GET /overview handler."""

from typing import Any

from blanket_run.ddb import get_ddb_resource, get_table_names
from blanket_run.errors import INVALID_INPUT, ApiError
from blanket_run.geo import haversine_km
from blanket_run.responses import ok
from blanket_run.validation import str_field


def _scan_all(table: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    args: dict[str, Any] = {"ConsistentRead": True}
    while True:
        page = table.scan(**args)
        items.extend(page.get("Items", []))
        last_key = page.get("LastEvaluatedKey")
        if not last_key:
            return items
        args["ExclusiveStartKey"] = last_key


def _distance_km(origin: dict[str, Any], destination: dict[str, Any]) -> float:
    return haversine_km(
        float(origin["lat"]),
        float(origin["lng"]),
        float(destination["lat"]),
        float(destination["lng"]),
    )


def handle_get_overview(event: dict[str, Any], params: dict[str, str]) -> dict[str, Any]:
    del params
    query = event.get("queryStringParameters") or {}
    from_id = str_field(query, "from") if "from" in query else None
    tables = get_table_names()
    resource = get_ddb_resource()
    stock = _scan_all(resource.Table(tables["stock"]))
    requests = _scan_all(resource.Table(tables["requests"]))
    claims = _scan_all(resource.Table(tables["claims"]))

    points_by_id: dict[str, dict[str, Any]] = {}
    for row in stock:
        point = points_by_id.setdefault(
            row["pointId"],
            {
                "pointId": row["pointId"],
                "name": row["pointName"],
                "lat": row["lat"],
                "lng": row["lng"],
                "items": [],
            },
        )
        point["items"].append({"item": row["item"], "qty": int(row["qty"])})
    for point in points_by_id.values():
        point["items"].sort(key=lambda entry: entry["item"].casefold())

    shelters_by_id: dict[str, dict[str, Any]] = {}
    for row in requests:
        shelter = shelters_by_id.setdefault(
            row["shelterId"],
            {
                "shelterId": row["shelterId"],
                "name": row["shelterName"],
                "lat": row["lat"],
                "lng": row["lng"],
                "requests": [],
            },
        )
        needed = int(row["needed"])
        fulfilled = int(row["fulfilled"])
        remaining = int(row["remaining"])
        shelter["requests"].append(
            {
                "item": row["item"],
                "needed": needed,
                "fulfilled": fulfilled,
                "remaining": remaining,
                "claimedOpen": needed - fulfilled - remaining,
                "unmet": max(0, remaining),
                "overAllocatedBy": max(0, -remaining),
                "version": int(row["version"]),
                "lastChange": row.get("lastChange"),
            }
        )
    for shelter in shelters_by_id.values():
        shelter["requests"].sort(key=lambda entry: entry["item"].casefold())

    api_requests = []
    for row in requests:
        needed = int(row["needed"])
        fulfilled = int(row["fulfilled"])
        remaining = int(row["remaining"])
        api_requests.append(
            {
                **row,
                "lastChange": row.get("lastChange"),
                "claimedOpen": needed - fulfilled - remaining,
                "unmet": max(0, remaining),
                "overAllocatedBy": max(0, -remaining),
            }
        )

    points = list(points_by_id.values())
    shelters = list(shelters_by_id.values())
    if from_id is not None:
        origin = points_by_id.get(from_id)
        if origin is None:
            raise ApiError(INVALID_INPUT, "Unknown collection point in from parameter", 400)
        for collection in (points, shelters):
            for entry in collection:
                entry["distanceKm"] = round(_distance_km(origin, entry), 1)
            id_field = "pointId" if collection is points else "shelterId"
            collection.sort(
                key=lambda entry: (
                    entry["distanceKm"],
                    entry["name"].casefold(),
                    entry[id_field],
                )
            )
    else:
        points.sort(key=lambda entry: entry["name"].casefold())
        shelters.sort(key=lambda entry: entry["name"].casefold())

    claims.sort(key=lambda claim: claim.get("createdAt", ""), reverse=True)
    latest_claims = claims[:20]
    return ok(
        {
            "points": points,
            "shelters": shelters,
            "claims": latest_claims,
            "stock": stock,
            "requests": api_requests,
            "activity": [],
        }
    )
