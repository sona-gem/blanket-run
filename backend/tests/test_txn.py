from blanket_run import txn
from blanket_run.txn import Verdict


def r(*codes):
    return [{"Code": c} for c in codes]


def test_duplicate_wins():
    assert (
        txn.classify_claim_create(r("ConditionalCheckFailed", "None", "ConditionalCheckFailed"))
        is Verdict.DUPLICATE
    )


def test_conflict_is_retry():
    assert txn.classify_claim_create(r("TransactionConflict", "None", "None")) is Verdict.RETRY


def test_throttle_is_retry():
    assert txn.classify_claim_create(r("None", "ThrottlingError", "None")) is Verdict.RETRY


def test_retry_beats_stock_failure():
    assert (
        txn.classify_claim_create(r("ConditionalCheckFailed", "TransactionConflict", "None"))
        is Verdict.RETRY
    )


def test_stock_too_low():
    assert (
        txn.classify_claim_create(r("ConditionalCheckFailed", "None", "None"))
        is Verdict.STOCK_TOO_LOW
    )


def test_need_failed():
    assert (
        txn.classify_claim_create(r("None", "ConditionalCheckFailed", "None"))
        is Verdict.NEED_FAILED
    )


def test_other():
    assert txn.classify_claim_create(r("ValidationError", "None", "None")) is Verdict.OTHER


def test_attr_int_typed_and_native():
    assert txn.attr_int({"qty": {"N": "5"}}, "qty") == 5
    assert txn.attr_int({"qty": 5}, "qty") == 5
    assert txn.attr_int(None, "qty") is None
