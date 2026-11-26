"""監視する商品の設定ファイル(TOML)を読み込む。"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path


class ConfigError(ValueError):
    """設定ファイルの書き方に誤りがあるときのエラー。"""


@dataclass(frozen=True)
class Product:
    id: str
    name: str
    item_code: str  # 「ストアID_商品コード」
    low_stock: int | None = None  # この個数以下になったら「残りわずか」


_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_ITEM_CODE_PATTERN = re.compile(r"^[A-Za-z0-9-]+_.+$")


def load_products(path: str | Path) -> list[Product]:
    with open(path, "rb") as f:
        data = tomllib.load(f)
    return parse_products(data)


def _check_low_stock(value, where: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ConfigError(f"{where}: low_stock は0以上の整数で書いてください")
    return value


def parse_products(data: dict) -> list[Product]:
    entries = data.get("products") or []
    if not entries:
        raise ConfigError("監視する商品が1件も書かれていません([[products]] を追加してください)")
    default_low_stock = _check_low_stock(data.get("low_stock"), "全体の設定")

    products: list[Product] = []
    seen: set[str] = set()
    for number, entry in enumerate(entries, start=1):
        where = f"{number}件目の商品"
        product_id = str(entry.get("id", "")).strip()
        name = str(entry.get("name", "")).strip()
        item_code = str(entry.get("item_code", "")).strip()

        if not _ID_PATTERN.match(product_id):
            raise ConfigError(f"{where}: id は半角の英小文字・数字・ハイフンで書いてください")
        if product_id in seen:
            raise ConfigError(f"{where}: id「{product_id}」が重複しています")
        if not name:
            raise ConfigError(f"{where}: name(画面と通知に出す商品名)を書いてください")
        if not _ITEM_CODE_PATTERN.match(item_code):
            raise ConfigError(f"{where}: item_code は「ストアID_商品コード」の形で書いてください")

        low_stock = _check_low_stock(entry.get("low_stock"), where)
        seen.add(product_id)
        products.append(
            Product(
                id=product_id,
                name=name,
                item_code=item_code,
                low_stock=default_low_stock if low_stock is None else low_stock,
            )
        )
    return products
