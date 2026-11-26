"""Yahoo!ショッピング 商品コード検索(商品詳細)APIから在庫を取得する。

仕様: https://developer.yahoo.co.jp/webapi/shopping/shopping/v1/itemlookup.html
利用制限は 1秒に1回まで。呼び出し側(main.py)で間隔を空ける。
"""

from __future__ import annotations

import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Callable

from .config import Product
from .retry import call_with_retry
from .stock import Snapshot

ENDPOINT = "https://shopping.yahooapis.jp/ShoppingWebService/V1/itemLookup"
USER_AGENT = "ec-stock-alert/1.0"


class NotFoundError(LookupError):
    """指定した商品コードの商品が見つからなかった。"""


class UnexpectedResponseError(ValueError):
    """APIの応答が想定した形ではなかった。"""


def build_params(product: Product, app_id: str) -> dict[str, str]:
    # 在庫数と在庫の有無は responsegroup=large のときだけ返る
    return {"appid": app_id, "itemcode": product.item_code, "responsegroup": "large"}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(element: ET.Element | None, name: str) -> ET.Element | None:
    if element is None:
        return None
    return next((c for c in element if _local(c.tag) == name), None)


def _text(element: ET.Element | None, *path: str) -> str:
    for name in path:
        element = _child(element, name)
    return (element.text or "").strip() if element is not None else ""


def _find_all(element: ET.Element, name: str) -> list[ET.Element]:
    return [e for e in element.iter() if _local(e.tag) == name]


def parse_snapshot(xml_text: str) -> Snapshot:
    # 正規の応答には DOCTYPE や ENTITY の宣言は含まれない。含まれていたら読み込まずに止める
    if "<!DOCTYPE" in xml_text or "<!ENTITY" in xml_text:
        raise UnexpectedResponseError("APIの応答に想定外の宣言が含まれています")
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as error:
        raise UnexpectedResponseError("APIの応答を読み取れませんでした") from error

    if _local(root.tag) == "Error":
        raise UnexpectedResponseError("APIがエラーを返しました: " + _text(root, "Message"))

    hit = _child(_child(root, "Result"), "Hit")
    if hit is None or not _text(hit, "Name"):
        raise NotFoundError("商品が見つかりませんでした(item_code を確認してください)")

    # 数量は選択肢(色・サイズなど)ごとに並ぶことがあるため合計する。
    # 1つでも空(数量を公開していない)があれば、合計は出せないので「不明」とする。
    quantities = [(q.text or "").strip() for q in _find_all(hit, "Quantity")]
    quantity: int | None = None
    if quantities and all(q.lstrip("-").isdigit() for q in quantities):
        quantity = max(sum(int(q) for q in quantities), 0)

    availability = _text(hit, "Availability").lower()
    if availability:
        available = availability == "instock"
    else:
        available = quantity is None or quantity > 0

    return Snapshot(
        available=available,
        quantity=quantity,
        shop_name=_text(hit, "Store", "Name"),
        url=_text(hit, "Url"),
    )


def http_get_text(url: str, timeout: float = 20.0) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8")


def fetch_snapshot(
    product: Product,
    app_id: str,
    *,
    get_text: Callable[[str], str] = http_get_text,
    sleep: Callable[[float], None] | None = None,
) -> Snapshot:
    url = ENDPOINT + "?" + urllib.parse.urlencode(build_params(product, app_id))
    retry_options = {"sleep": sleep} if sleep else {}
    return parse_snapshot(call_with_retry(lambda: get_text(url), **retry_options))
