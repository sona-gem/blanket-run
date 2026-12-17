"""Unit tests for blanket_run.ddb helpers."""

from types import SimpleNamespace

import pytest

from blanket_run.ddb import (
    build_attr_names,
    get_ddb_client,
    get_table_names,
    table_name,
)


def test_table_name_respects_prefix_and_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STOCK_TABLE", raising=False)
    monkeypatch.delenv("TABLE_PREFIX", raising=False)
    assert table_name("Stock", "STOCK_TABLE") == "Stock"

    monkeypatch.setenv("TABLE_PREFIX", "dev-")
    assert table_name("Stock", "STOCK_TABLE") == "dev-Stock"

    monkeypatch.setenv("STOCK_TABLE", "CustomStockTable")
    assert table_name("Stock", "STOCK_TABLE") == "CustomStockTable"


def test_get_table_names_uses_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("STOCK_TABLE", "REQUESTS_TABLE", "CLAIMS_TABLE", "ACTIVITY_TABLE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("TABLE_PREFIX", "hack-")

    assert get_table_names() == {
        "stock": "hack-Stock",
        "requests": "hack-Requests",
        "claims": "hack-Claims",
        "activity": "hack-Activity",
    }


def test_build_attr_names_aliases_reserved_words() -> None:
    names = build_attr_names(["status", "item", "#status", "qty"])
    assert names == {
        "#status": "status",
        "#item": "item",
        "#qty": "qty",
    }

    with pytest.raises(ValueError):
        build_attr_names(["#"])


def test_get_ddb_client_returns_resource_meta_client() -> None:
    sentinel_client = object()
    fake_resource = SimpleNamespace(meta=SimpleNamespace(client=sentinel_client))
    assert get_ddb_client(fake_resource) is sentinel_client
