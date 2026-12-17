"""HTTP response builders for AWS Lambda Function URL (payload format v2)."""

import json
from decimal import Decimal
from typing import Any


class _DecimalEncoder(json.JSONEncoder):
    """JSON encoder that converts DynamoDB Decimal values to int or float."""

    def default(self, o: Any) -> Any:
        if isinstance(o, Decimal):
            if o.is_finite() and o == o.to_integral_value():
                return int(o)
            return float(o)
        return super().default(o)


def _json_response(status: int, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(payload, cls=_DecimalEncoder),
    }


def ok(data: Any = None, status: int = 200) -> dict[str, Any]:
    """Return a successful JSON response envelope."""
    return _json_response(status, {"ok": True, "data": data})


def err(code: str, message: str, status: int, **extra: Any) -> dict[str, Any]:
    """Return an error JSON response envelope."""
    payload: dict[str, Any] = {
        "ok": False,
        "error": code,
        "message": message,
        **extra,
    }
    return _json_response(status, payload)
