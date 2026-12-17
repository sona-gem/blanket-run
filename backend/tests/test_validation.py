"""Unit tests for blanket_run.validation."""

import pytest

from blanket_run.errors import INVALID_INPUT, ApiError
from blanket_run.validation import int_field, str_field, uuid_field


def test_int_field_accepts_positive_int() -> None:
    assert int_field({"qty": 5}, "qty") == 5


@pytest.mark.parametrize("bad_value", [True, False, 1.0, 2.5, "5", 0, -3, None])
def test_int_field_rejects_non_int_and_non_positive(bad_value: object) -> None:
    with pytest.raises(ApiError) as exc_info:
        int_field({"qty": bad_value}, "qty")
    assert exc_info.value.code == INVALID_INPUT
    assert exc_info.value.status == 400


def test_int_field_allows_negative_when_non_zero() -> None:
    assert int_field({"delta": -4}, "delta", min_value=None, non_zero=True) == -4
    with pytest.raises(ApiError) as exc_info:
        int_field({"delta": 0}, "delta", min_value=None, non_zero=True)
    assert exc_info.value.code == INVALID_INPUT


def test_str_field_trims_and_validates() -> None:
    assert str_field({"volunteer": "  Alex  "}, "volunteer") == "Alex"

    for payload in [
        {},
        {"volunteer": None},
        {"volunteer": ""},
        {"volunteer": "   "},
        {"volunteer": 123},
    ]:
        with pytest.raises(ApiError) as exc_info:
            str_field(payload, "volunteer")
        assert exc_info.value.code == INVALID_INPUT

    with pytest.raises(ApiError):
        str_field({"volunteer": "a" * 10}, "volunteer", max_length=5)


def test_uuid_field_validates_and_normalizes() -> None:
    raw = "550E8400-E29B-41D4-A716-446655440000"
    assert uuid_field({"claimId": raw}, "claimId") == raw.lower()

    with pytest.raises(ApiError) as exc_info:
        uuid_field({"claimId": "not-a-uuid"}, "claimId")
    assert exc_info.value.code == INVALID_INPUT
