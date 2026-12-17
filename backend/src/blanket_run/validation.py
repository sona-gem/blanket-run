"""Strict request input validation helpers."""

from typing import Any
from uuid import UUID

from blanket_run.errors import INVALID_INPUT, ApiError


def int_field(
    data: dict[str, Any],
    name: str,
    *,
    min_value: int | None = 1,
    non_zero: bool = False,
) -> int:
    """Validate an integer field strictly (rejects bool, float, str, and out-of-range)."""
    if name not in data or data[name] is None:
        raise ApiError(INVALID_INPUT, f"Missing required integer field '{name}'", 400)

    value = data[name]
    # Check exact type because bool is a subclass of int in Python.
    if type(value) is not int:
        raise ApiError(INVALID_INPUT, f"Field '{name}' must be a whole integer", 400)

    if non_zero and value == 0:
        raise ApiError(INVALID_INPUT, f"Field '{name}' must be non-zero", 400)

    if min_value is not None and value < min_value:
        raise ApiError(
            INVALID_INPUT,
            f"Field '{name}' must be at least {min_value}",
            400,
        )

    return value


def str_field(
    data: dict[str, Any],
    name: str,
    *,
    max_length: int = 200,
) -> str:
    """Validate a non-empty string field and return it trimmed."""
    if name not in data or data[name] is None:
        raise ApiError(INVALID_INPUT, f"Missing required string field '{name}'", 400)

    value = data[name]
    if not isinstance(value, str):
        raise ApiError(INVALID_INPUT, f"Field '{name}' must be a string", 400)

    trimmed = value.strip()
    if not trimmed:
        raise ApiError(INVALID_INPUT, f"Field '{name}' must not be empty", 400)

    if len(trimmed) > max_length:
        raise ApiError(
            INVALID_INPUT,
            f"Field '{name}' must be at most {max_length} characters",
            400,
        )

    return trimmed


def uuid_field(data: dict[str, Any], name: str) -> str:
    """Validate a UUID string field and return its canonical lowercase form."""
    raw = str_field(data, name, max_length=64)
    try:
        parsed = UUID(raw)
    except ValueError as exc:
        raise ApiError(INVALID_INPUT, f"Field '{name}' must be a valid UUID", 400) from exc
    return str(parsed)
