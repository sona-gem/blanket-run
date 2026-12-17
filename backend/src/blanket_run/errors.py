"""API error codes and exception type."""

from typing import Any

STOCK_TOO_LOW = "STOCK_TOO_LOW"
EXCEEDS_NEED = "EXCEEDS_NEED"
CLAIM_NOT_ACTIVE = "CLAIM_NOT_ACTIVE"
CLAIM_CHANGED = "CLAIM_CHANGED"
CLAIM_NOT_FOUND = "CLAIM_NOT_FOUND"
UNKNOWN_ITEM = "UNKNOWN_ITEM"
INVALID_INPUT = "INVALID_INPUT"
RETRY_LATER = "RETRY_LATER"
NOT_IMPLEMENTED = "NOT_IMPLEMENTED"

NOT_FOUND = "NOT_FOUND"
METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"


class ApiError(Exception):
    """Structured error raised by handlers and validators."""

    def __init__(
        self,
        code: str,
        message: str,
        status: int = 400,
        **extra: Any,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.extra = extra
