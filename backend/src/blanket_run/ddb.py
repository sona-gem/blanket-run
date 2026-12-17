"""DynamoDB client, table name resolution, and reserved-word alias helpers."""

import os
from collections.abc import Iterable
from typing import Any

import boto3


def table_name(base_name: str, env_var: str) -> str:
    """Resolve a table name from env_var, or fall back to TABLE_PREFIX + base_name."""
    explicit = os.environ.get(env_var, "").strip()
    if explicit:
        return explicit
    prefix = os.environ.get("TABLE_PREFIX", "")
    return f"{prefix}{base_name}"


def get_table_names() -> dict[str, str]:
    """Return configured DynamoDB table names for all four tables."""
    return {
        "stock": table_name("Stock", "STOCK_TABLE"),
        "requests": table_name("Requests", "REQUESTS_TABLE"),
        "claims": table_name("Claims", "CLAIMS_TABLE"),
        "activity": table_name("Activity", "ACTIVITY_TABLE"),
    }


def get_ddb_resource() -> Any:
    """Create a boto3 DynamoDB ServiceResource."""
    return boto3.resource("dynamodb")


def get_ddb_client(resource: Any | None = None) -> Any:
    """Return the low-level DynamoDB client from a boto3 resource."""
    ddb = resource if resource is not None else get_ddb_resource()
    return ddb.meta.client


def build_attr_names(attrs: Iterable[str]) -> dict[str, str]:
    """Build ExpressionAttributeNames aliases (#attr -> attr) for every given attribute.

    Always alias DynamoDB reserved words such as `status` and `item`.
    """
    names: dict[str, str] = {}
    for attr in attrs:
        clean = attr.lstrip("#")
        if not clean:
            raise ValueError("Attribute name must not be empty")
        names[f"#{clean}"] = clean
    return names
