import urllib.error
import urllib.parse

import pytest

from stock_alert.config import Product
from stock_alert.retry import call_with_retry, describe_error
from stock_alert.yahoo import (
    NotFoundError,
    UnexpectedResponseError,
    build_params,
    fetch_snapshot,
    parse_snapshot,
)

PRODUCT = Product(id="a", name="A", item_code="example-store_abc-123", low_stock=5)


def response(availability="instock", quantities=("12",), name="テスト商品"):
    inventories = "".join(
        f"<Inventory><Quantity>{q}</Quantity><AllowOverdraft>0</AllowOverdraft></Inventory>" for q in quantities
    )
    availability_tag = f"<Availability>{availability}</Availability>" if availability else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<ResultSet xmlns="urn:yahoo:jp:itemLookup" totalResultsReturned="1" firstResultPosition="1">
  <Result>
    <Hit index="1">
      <Name>{name}</Name>
      <Url>https://store.shopping.yahoo.co.jp/example-store/abc-123.html</Url>
      <Price currency="JPY">4536</Price>
      <PriceLabel taxIncluded="true">
        <DefaultPrice>4536</DefaultPrice>
        <Inventiries>{inventories}</Inventiries>
      </PriceLabel>
      {availability_tag}
      <Store><Id>example-store</Id><Name>テスト商店</Name></Store>
    </Hit>
  </Result>
</ResultSet>"""


def http_error(code):
    return urllib.error.HTTPError("https://example.invalid/?appid=SECRET", code, "error", None, None)


def test_build_params_requests_stock_details():
    assert build_params(PRODUCT, "APPID") == {
        "appid": "APPID",
        "itemcode": "example-store_abc-123",
        "responsegroup": "large",
    }


def test_parse_in_stock_with_quantity():
    snapshot = parse_snapshot(response())
    assert (snapshot.available, snapshot.quantity) == (True, 12)
    assert snapshot.shop_name == "テスト商店"
    assert snapshot.url.endswith("abc-123.html")


def test_parse_out_of_stock():
    snapshot = parse_snapshot(response(availability="outofstock", quantities=("0",)))
    assert (snapshot.available, snapshot.quantity) == (False, 0)


def test_quantities_of_options_are_added_up():
    assert parse_snapshot(response(quantities=("3", "0", "4"))).quantity == 7


def test_quantity_is_unknown_when_the_shop_does_not_publish_it():
    assert parse_snapshot(response(quantities=("",))).quantity is None
    assert parse_snapshot(response(quantities=("3", ""))).quantity is None
    assert parse_snapshot(response(quantities=())).quantity is None


def test_availability_falls_back_to_quantity_when_missing():
    assert parse_snapshot(response(availability="", quantities=("0",))).available is False
    assert parse_snapshot(response(availability="", quantities=("2",))).available is True


def test_missing_item_raises_not_found():
    with pytest.raises(NotFoundError):
        parse_snapshot(response(name=""))
    with pytest.raises(NotFoundError):
        parse_snapshot('<ResultSet xmlns="urn:yahoo:jp:itemLookup"><Result/></ResultSet>')


def test_error_and_broken_responses_are_reported():
    with pytest.raises(UnexpectedResponseError, match="エラー"):
        parse_snapshot("<Error><Message>bad request</Message></Error>")
    with pytest.raises(UnexpectedResponseError):
        parse_snapshot("<html>not xml")
    with pytest.raises(UnexpectedResponseError, match="宣言"):
        parse_snapshot('<!DOCTYPE x [<!ENTITY a "b">]><ResultSet/>')


def test_fetch_snapshot_builds_url_and_parses():
    seen = []

    def get_text(url):
        seen.append(url)
        return response(quantities=("2",))

    snapshot = fetch_snapshot(PRODUCT, "APPID", get_text=get_text)
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(seen[0]).query)
    assert query["itemcode"] == ["example-store_abc-123"]
    assert query["responsegroup"] == ["large"]
    assert snapshot.quantity == 2


def test_fetch_snapshot_retries_on_server_error_then_succeeds():
    calls = []
    waits = []

    def get_text(url):
        calls.append(url)
        if len(calls) < 3:
            raise http_error(503)
        return response()

    snapshot = fetch_snapshot(PRODUCT, "APPID", get_text=get_text, sleep=waits.append)
    assert snapshot.quantity == 12
    assert waits == [2.0, 4.0]


def test_retry_gives_up_after_three_attempts_and_skips_client_errors():
    calls = []

    def fail_with(code):
        def func():
            calls.append(code)
            raise http_error(code)

        return func

    with pytest.raises(urllib.error.HTTPError):
        call_with_retry(fail_with(429), sleep=lambda _: None)
    with pytest.raises(urllib.error.HTTPError):
        call_with_retry(fail_with(403), sleep=lambda _: None)
    assert calls == [429, 429, 429, 403]


def test_error_description_never_contains_the_url():
    assert describe_error(http_error(403)) == "HTTP 403"
