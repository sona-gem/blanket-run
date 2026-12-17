"""Seed script for Blanket Run DynamoDB tables (STUB - Owner: Person C)."""

import argparse


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed Blanket Run DynamoDB tables.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help=(
            "Clear existing items before seeding "
            "(announce to team before running on shared tables)."
        ),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    # TODO(person-c): Load table names from blanket_run.ddb.get_table_names(),
    # optionally clear tables when args.reset is True, and seed drop-off Stock,
    # shelter Requests, and initial Activity entries using Decimal for lat/lng.
    raise NotImplementedError(f"TODO(person-c): implement seed.py (reset={args.reset})")


if __name__ == "__main__":
    main()
