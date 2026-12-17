"""Data invariant verifier for Blanket Run DynamoDB tables (STUB - Owner: Person D)."""


def main() -> None:
    # TODO(person-d): Scan Stock, Requests, and Claims and assert:
    # 1. Stock.qty >= 0 everywhere.
    # 2. Stock.qty + sum(claimed/delivered qty) == seeded qty + net deltas.
    # 3. Requests.remaining == needed - fulfilled - sum(claimed qty).
    raise NotImplementedError("TODO(person-d): implement invariants.py")


if __name__ == "__main__":
    main()
