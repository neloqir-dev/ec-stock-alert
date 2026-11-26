import pytest

from stock_alert.config import ConfigError, load_products, parse_products


def test_repository_config_is_valid():
    products = load_products("config/products.toml")
    assert len(products) >= 1
    assert products[0].low_stock == 5


def test_default_and_individual_low_stock():
    products = parse_products(
        {
            "low_stock": 5,
            "products": [
                {"id": "a", "name": "A", "item_code": "store_a"},
                {"id": "b", "name": "B", "item_code": "store_b", "low_stock": 10},
            ],
        }
    )
    assert [p.low_stock for p in products] == [5, 10]


def test_low_stock_is_optional():
    products = parse_products({"products": [{"id": "a", "name": "A", "item_code": "store_a"}]})
    assert products[0].low_stock is None


@pytest.mark.parametrize(
    "entry, expected",
    [
        ({"id": "A B", "name": "x", "item_code": "s_1"}, "id は"),
        ({"id": "a", "name": "", "item_code": "s_1"}, "name"),
        ({"id": "a", "name": "x"}, "item_code"),
        ({"id": "a", "name": "x", "item_code": "nounderscore"}, "item_code"),
        ({"id": "a", "name": "x", "item_code": "s_1", "low_stock": -1}, "low_stock"),
        ({"id": "a", "name": "x", "item_code": "s_1", "low_stock": "5"}, "low_stock"),
    ],
)
def test_invalid_entries_are_rejected(entry, expected):
    with pytest.raises(ConfigError, match=expected):
        parse_products({"products": [entry]})


def test_duplicate_ids_are_rejected():
    entry = {"id": "a", "name": "x", "item_code": "s_1"}
    with pytest.raises(ConfigError, match="重複"):
        parse_products({"products": [entry, entry]})


def test_empty_config_is_rejected():
    with pytest.raises(ConfigError, match="1件も"):
        parse_products({})
