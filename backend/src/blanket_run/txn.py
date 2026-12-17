"""Reading a failed DynamoDB transaction (TransactionCanceledException)."""
import random
import time
from enum import Enum

from botocore.exceptions import ClientError

MAX_ATTEMPTS = 3
RETRYABLE_CODES = {"TransactionConflict", "ThrottlingError", "ProvisionedThroughputExceeded"}


class Verdict(str, Enum):
    DUPLICATE = "DUPLICATE"          # the claim row already exists
    RETRY = "RETRY"                  # conflict or throttling, not a business failure
    STOCK_TOO_LOW = "STOCK_TOO_LOW"
    NEED_FAILED = "NEED_FAILED"      # remaining too small OR request version changed; caller re-reads
    OTHER = "OTHER"


def cancellation_reasons(exc: ClientError):
    """Per-action reasons, or None if this is not a cancelled transaction."""
    if exc.response.get("Error", {}).get("Code") != "TransactionCanceledException":
        return None
    return exc.response.get("CancellationReasons", [])


def codes(reasons):
    return [r.get("Code") for r in reasons]


def any_retryable(reasons) -> bool:
    return any(c in RETRYABLE_CODES for c in codes(reasons))


def attr_int(item, name):
    """Read an int from an ALL_OLD item that may be typed ({'N': '5'}) or native."""
    if not item or name not in item:
        return None
    v = item[name]
    return int(v["N"]) if isinstance(v, dict) and "N" in v else int(v)


def classify_claim_create(reasons) -> Verdict:
    c = codes(reasons) + [None] * 3          # action order: 0 stock, 1 request, 2 claim
    if c[2] == "ConditionalCheckFailed":
        return Verdict.DUPLICATE
    if any_retryable(reasons):
        return Verdict.RETRY
    if c[0] == "ConditionalCheckFailed":
        return Verdict.STOCK_TOO_LOW
    if c[1] == "ConditionalCheckFailed":
        return Verdict.NEED_FAILED
    return Verdict.OTHER


def backoff():
    time.sleep(random.uniform(0.02, 0.10))