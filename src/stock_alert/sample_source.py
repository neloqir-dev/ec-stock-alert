"""APIキーなしで動かすための、架空のサンプルデータ。

商品名・店舗名・在庫数はすべて作りもので、実在の商品や店舗とは関係ありません。
同じ日時なら何度動かしても同じ値になります。
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from .config import Product
from .stock import LEVEL_OUT, Row, Snapshot


@dataclass(frozen=True)
class SampleItem:
    product: Product
    shop: str
    lot: int  # 1回の入荷で入る個数
    sales: float  # 売れ行きの速さ(大きいほど早く減る)
    shows_quantity: bool = True


CATALOG: list[SampleItem] = [
    SampleItem(Product("coffee-beans-1kg", "【サンプル】コーヒー豆 ブレンド 1kg", "sample_a1", 5), "サンプル商店A", 40, 0.9),
    SampleItem(Product("protein-vanilla-1kg", "【サンプル】プロテイン バニラ味 1kg", "sample_a2", 5), "サンプル商店A", 30, 0.6),
    SampleItem(Product("wireless-earphones", "【サンプル】ワイヤレスイヤホン", "sample_b1", 3), "サンプル商店B", 12, 0.25),
    SampleItem(Product("mobile-battery-10000", "【サンプル】モバイルバッテリー 10000mAh", "sample_b2", 5), "サンプル商店B", 25, 0.5),
    SampleItem(Product("laundry-detergent-refill", "【サンプル】洗濯洗剤 詰め替え 大容量", "sample_c1", 10), "サンプル商店C", 60, 1.4),
    SampleItem(Product("dog-food-3kg", "【サンプル】ドッグフード チキン 3kg", "sample_c2", None), "サンプル商店C", 20, 0.4, False),
    SampleItem(Product("green-tea-2l-6", "【サンプル】緑茶 2L 6本入り", "sample_a3", 8), "サンプル商店A", 48, 1.1),
    SampleItem(Product("usb-c-cable-1m", "【サンプル】USB-Cケーブル 1m", "sample_b3", 10), "サンプル商店B", 80, 1.6),
    SampleItem(Product("yoga-mat-6mm", "【サンプル】ヨガマット 6mm", "sample_b4", 3), "サンプル商店B", 14, 0.2),
    SampleItem(Product("cat-litter-7l", "【サンプル】猫砂 7L", "sample_c3", 6), "サンプル商店C", 36, 0.8),
    SampleItem(Product("hand-soap-refill", "【サンプル】ハンドソープ 詰め替え", "sample_c4", 10), "サンプル商店C", 55, 1.2),
    SampleItem(Product("desk-light-led", "【サンプル】LEDデスクライト", "sample_a4", None), "サンプル商店A", 10, 0.2, False),
]

RESTOCK_RATE = 0.12  # 在庫切れの間、1回の確認ごとに入荷する確率
HIDDEN_SELL_OUT_RATE = 0.01  # 数量を公開しない商品が在庫切れになる確率


def products() -> list[Product]:
    return [item.product for item in CATALOG]


def _item(product_id: str) -> SampleItem:
    return next(item for item in CATALOG if item.product.id == product_id)


def next_snapshot(product: Product, at: str, previous: Row | None) -> Snapshot:
    """前回の記録から、その時点の在庫を作る。"""
    item = _item(product.id)
    rng = random.Random(f"{product.id}:{at}")

    if not item.shows_quantity:
        was_out = previous is not None and previous.level == LEVEL_OUT
        available = rng.random() < RESTOCK_RATE if was_out else rng.random() >= HIDDEN_SELL_OUT_RATE
        return Snapshot(available=available, quantity=None, shop_name=item.shop)

    if previous is None or previous.quantity is None:
        quantity = int(item.lot * 0.7)
    elif previous.quantity == 0:
        quantity = item.lot if rng.random() < RESTOCK_RATE else 0
    else:
        # 売れる個数は 0〜4個の範囲でばらつかせる
        sold = sum(1 for _ in range(4) if rng.random() < item.sales / 8)
        quantity = max(previous.quantity - sold, 0)
    return Snapshot(available=quantity > 0, quantity=quantity, shop_name=item.shop)
