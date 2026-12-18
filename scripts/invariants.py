"""Read-only stock and request checks for the canonical Blanket Run demo fixture."""

from collections import Counter
from typing import Any

from seed import _helpers, _resource, _scan_items, request_seed_keys, stock_baseline


def check_invariants(resource: Any, tables: dict[str, str]) -> list[str]:
    """Check the seeded counters after requests have stopped changing."""
    stock = {
        (row["pointId"], row["item"]): row for row in _scan_items(resource.Table(tables["stock"]))
    }
    requests = {
        (row["shelterId"], row["item"]): row
        for row in _scan_items(resource.Table(tables["requests"]))
    }
    claims = _scan_items(resource.Table(tables["claims"]))
    baseline = stock_baseline()
    committed_stock: Counter[tuple[str, str]] = Counter()
    open_need: Counter[tuple[str, str]] = Counter()
    delivered: Counter[tuple[str, str]] = Counter()
    problems = []

    for claim in claims:
        stock_key = (claim["pointId"], claim["item"])
        request_key = (claim["shelterId"], claim["item"])
        status = claim["status"]
        qty = claim["qty"]
        if stock_key not in stock or request_key not in requests:
            problems.append(f"Claim {claim['claimId']} references missing stock or request")
        if qty <= 0 or qty != int(qty) or status not in ("claimed", "delivered", "cancelled"):
            problems.append(f"Claim {claim['claimId']} has invalid quantity or status")
            continue
        if status != "cancelled":
            committed_stock[stock_key] += int(qty)
        if status == "claimed":
            open_need[request_key] += int(qty)
        elif status == "delivered":
            delivered[request_key] += int(qty)

    for key in sorted(baseline.keys() - stock.keys()):
        problems.append(f"Missing seeded stock row {key}")
    for key, row in sorted(stock.items()):
        qty = row["qty"]
        if qty < 0 or qty != int(qty):
            problems.append(f"Stock {key} has invalid quantity {qty}")
        if key not in baseline:
            problems.append(f"Stock {key} is outside the canonical demo fixture")
            continue
        actual = qty + committed_stock[key]
        expected = baseline[key] + row.get("netDelta", 0)
        if actual != expected:
            problems.append(
                f"Stock {key} does not conserve units (actual {actual}, expected {expected})"
            )

    request_keys = request_seed_keys()
    for key in sorted(request_keys - requests.keys()):
        problems.append(f"Missing seeded request row {key}")
    for key in sorted(requests.keys() - request_keys):
        problems.append(f"Request {key} is outside the canonical demo fixture")
    for key, row in sorted(requests.items()):
        if row["fulfilled"] != delivered[key]:
            problems.append(
                f"Request {key} fulfilled={row['fulfilled']}, expected {delivered[key]}"
            )
        expected = row["needed"] - delivered[key] - open_need[key]
        if row["remaining"] != expected:
            problems.append(f"Request {key} remaining={row['remaining']}, expected {expected}")

    return problems


def main() -> None:
    _, get_table_names = _helpers()
    problems = check_invariants(_resource(), get_table_names())
    for problem in problems:
        print(f"FAIL {problem}")
    if problems:
        raise SystemExit(1)
    print("PASS stock conservation, delivery totals, and remaining need")


if __name__ == "__main__":
    main()
