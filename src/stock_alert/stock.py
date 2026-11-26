"""在庫の状態の判定と、履歴・出来事(CSV)の読み書き。"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

LEVEL_OK = "在庫あり"
LEVEL_LOW = "残りわずか"
LEVEL_OUT = "在庫切れ"

KIND_SOLD_OUT = "在庫切れ"
KIND_RESTOCKED = "入荷"
KIND_LOW = "残りわずか"
KIND_RECOVERED = "在庫回復"

# Excelでそのまま開けるよう、見出しは日本語・文字コードはBOM付きUTF-8にする
HISTORY_FIELDS = ["日時", "商品ID", "商品名", "状態", "在庫数", "店舗名", "商品URL"]
EVENT_FIELDS = ["日時", "商品ID", "商品名", "出来事", "前の在庫数", "今の在庫数"]


@dataclass(frozen=True)
class Snapshot:
    """取得した時点の在庫。quantity が None のときは、店舗が数量を公開していない。"""

    available: bool
    quantity: int | None = None
    shop_name: str = ""
    url: str = ""


@dataclass(frozen=True)
class Row:
    at: str  # YYYY-MM-DD HH:MM(日本時間)
    product_id: str
    product_name: str
    level: str
    quantity: int | None = None
    shop_name: str = ""
    url: str = ""


@dataclass(frozen=True)
class Event:
    at: str
    product_id: str
    product_name: str
    kind: str
    before_quantity: int | None = None
    after_quantity: int | None = None


def level_of(snapshot: Snapshot, low_stock: int | None) -> str:
    if not snapshot.available or snapshot.quantity == 0:
        return LEVEL_OUT
    if snapshot.quantity is not None and low_stock is not None and snapshot.quantity <= low_stock:
        return LEVEL_LOW
    return LEVEL_OK


def event_kind(previous_level: str, level: str) -> str | None:
    """状態が変わったときだけ出来事を返す。同じ状態が続く間は None(通知しない)。"""
    if previous_level == level:
        return None
    if level == LEVEL_OUT:
        return KIND_SOLD_OUT
    if previous_level == LEVEL_OUT:
        return KIND_RESTOCKED
    return KIND_LOW if level == LEVEL_LOW else KIND_RECOVERED


def latest_rows(history: list[Row]) -> dict[str, Row]:
    latest: dict[str, Row] = {}
    for row in sorted(history, key=lambda r: r.at):
        latest[row.product_id] = row
    return latest


def _to_text(quantity: int | None) -> str:
    return "" if quantity is None else str(quantity)


def _to_number(text: str | None) -> int | None:
    return int(text) if text not in (None, "") else None


def _read(path: str | Path) -> list[dict[str, str]]:
    path = Path(path)
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _write(path: str | Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_history(path: str | Path) -> list[Row]:
    return [
        Row(
            at=r["日時"],
            product_id=r["商品ID"],
            product_name=r["商品名"],
            level=r["状態"],
            quantity=_to_number(r.get("在庫数")),
            shop_name=r.get("店舗名", ""),
            url=r.get("商品URL", ""),
        )
        for r in _read(path)
    ]


def write_history(path: str | Path, history: list[Row]) -> None:
    ordered = sorted(history, key=lambda r: (r.at, r.product_id))
    _write(
        path,
        HISTORY_FIELDS,
        [
            {
                "日時": r.at,
                "商品ID": r.product_id,
                "商品名": r.product_name,
                "状態": r.level,
                "在庫数": _to_text(r.quantity),
                "店舗名": r.shop_name,
                "商品URL": r.url,
            }
            for r in ordered
        ],
    )


def read_events(path: str | Path) -> list[Event]:
    return [
        Event(
            at=r["日時"],
            product_id=r["商品ID"],
            product_name=r["商品名"],
            kind=r["出来事"],
            before_quantity=_to_number(r.get("前の在庫数")),
            after_quantity=_to_number(r.get("今の在庫数")),
        )
        for r in _read(path)
    ]


def write_events(path: str | Path, events: list[Event]) -> None:
    ordered = sorted(events, key=lambda e: (e.at, e.product_id))
    _write(
        path,
        EVENT_FIELDS,
        [
            {
                "日時": e.at,
                "商品ID": e.product_id,
                "商品名": e.product_name,
                "出来事": e.kind,
                "前の在庫数": _to_text(e.before_quantity),
                "今の在庫数": _to_text(e.after_quantity),
            }
            for e in ordered
        ],
    )
