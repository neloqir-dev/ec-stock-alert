"""定期実行の入口:在庫を確認 → 変化を記録 → 通知。

使い方:
    python -m stock_alert.main                   # Yahoo!ショッピングAPIから取得
    python -m stock_alert.main --source sample --data-dir trial --dry-run   # APIキーなしで試す
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import notify, sample_source, sheets, yahoo
from .config import Product, load_products
from .retry import describe_error
from .stock import (
    Event,
    Row,
    Snapshot,
    event_kind,
    latest_rows,
    level_of,
    read_events,
    read_history,
    write_events,
    write_history,
)

log = logging.getLogger("stock_alert")

JST = ZoneInfo("Asia/Tokyo")
TIME_FORMAT = "%Y-%m-%d %H:%M"
REQUEST_INTERVAL_SECONDS = 1.5  # Yahoo!の制限(1秒に1回)より長く空ける
RUN_LOG_FIELDS = ["実行日時", "取得元", "成功", "失敗", "変化", "メモ"]


def load_dotenv(path: Path) -> None:
    """手元で動かすとき用。.env の内容を環境変数に読み込む(設定済みの値は上書きしない)。"""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def read_meta(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def append_run_log(path: Path, row: dict[str, str]) -> None:
    is_new = not path.exists()
    with open(path, "a", encoding="utf-8-sig" if is_new else "utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=RUN_LOG_FIELDS, lineterminator="\n")
        if is_new:
            writer.writeheader()
        writer.writerow(row)


def collect(
    products: list[Product],
    source: str,
    at: str,
    latest: dict[str, Row],
    *,
    app_id: str = "",
    sleep=None,
    fetch_snapshot=None,
) -> tuple[list[tuple[Product, Snapshot]], list[tuple[str, str]]]:
    """全商品を1件ずつ確認する。1商品の失敗で全体は止めず、失敗した商品は一覧にして返す。"""
    sleep = sleep or time.sleep
    fetch_snapshot = fetch_snapshot or yahoo.fetch_snapshot
    snapshots: list[tuple[Product, Snapshot]] = []
    failures: list[tuple[str, str]] = []
    for index, product in enumerate(products):
        try:
            if source == "sample":
                snapshot = sample_source.next_snapshot(product, at, latest.get(product.id))
            else:
                if index > 0:
                    sleep(REQUEST_INTERVAL_SECONDS)
                snapshot = fetch_snapshot(product, app_id)
            snapshots.append((product, snapshot))
        except Exception as error:  # noqa: BLE001 - 失敗は記録して次の商品へ進む
            known = (yahoo.NotFoundError, yahoo.UnexpectedResponseError)
            reason = str(error) if isinstance(error, known) else describe_error(error)
            log.error("確認失敗: %s(%s)", product.name, reason)
            failures.append((product.name, reason))
    return snapshots, failures


def apply(
    at: str,
    snapshots: list[tuple[Product, Snapshot]],
    latest: dict[str, Row],
) -> tuple[list[Row], list[Event]]:
    """前回の記録と比べる。変化があったときだけ履歴の行を足し、状態が変わったら出来事にする。"""
    new_rows: list[Row] = []
    events: list[Event] = []
    for product, snapshot in snapshots:
        level = level_of(snapshot, product.low_stock)
        previous = latest.get(product.id)
        log.info(
            "確認: %s %s%s",
            product.name,
            level,
            "" if snapshot.quantity is None else f"(残り{snapshot.quantity}個)",
        )
        if previous is not None and (previous.level, previous.quantity) == (level, snapshot.quantity):
            continue
        new_rows.append(
            Row(at, product.id, product.name, level, snapshot.quantity, snapshot.shop_name, snapshot.url)
        )
        kind = event_kind(previous.level, level) if previous is not None else None
        if kind:
            events.append(Event(at, product.id, product.name, kind, previous.quantity, snapshot.quantity))
    return new_rows, events


def sheet_tabs(history: list[Row], events: list[Event]) -> list[dict]:
    """スプレッドシートに書き出す内容:今の在庫、在庫の履歴、通知した出来事。"""
    count = lambda q: "" if q is None else q  # noqa: E731
    rows = sorted(history, key=lambda r: (r.at, r.product_id))
    current = sorted(latest_rows(history).values(), key=lambda r: r.product_id)
    return [
        sheets.tab(
            "現在の在庫",
            ["商品名", "状態", "在庫数", "この状態になった日時", "店舗名", "商品URL"],
            [[r.product_name, r.level, count(r.quantity), r.at, r.shop_name, r.url] for r in current],
        ),
        sheets.tab(
            "在庫の履歴",
            ["日時", "商品名", "状態", "在庫数", "店舗名"],
            [[r.at, r.product_name, r.level, count(r.quantity), r.shop_name] for r in rows],
        ),
        sheets.tab(
            "出来事",
            ["日時", "商品名", "出来事", "前の在庫数", "今の在庫数"],
            [[e.at, e.product_name, e.kind, count(e.before_quantity), count(e.after_quantity)]
             for e in sorted(events, key=lambda e: (e.at, e.product_id))],
        ),
    ]


def run(args: argparse.Namespace) -> int:
    data_dir = Path(args.data_dir)
    history_path = data_dir / "history.csv"
    events_path = data_dir / "events.csv"
    meta_path = data_dir / "meta.json"
    at = args.now or datetime.now(JST).strftime(TIME_FORMAT)

    if args.source == "yahoo":
        app_id = os.environ.get("YAHOO_APP_ID", "")
        if not app_id:
            raise RuntimeError("YAHOO_APP_ID が設定されていません(.env または GitHub Secrets)")
        products = load_products(args.config)
    else:
        app_id = ""
        products = sample_source.products()

    meta = read_meta(meta_path)
    history = read_history(history_path)
    past_events = read_events(events_path)
    if history and meta.get("mode") != args.source:
        # サンプルデータと実データを混ぜない。取得元を切り替えたら記録は取り直す
        log.info("取得元が変わったため、これまでの記録を使わず新しく記録します")
        history, past_events, meta = [], [], {}

    # 同じ時刻にもう一度動かしても記録が重複しないよう、その時刻の分は取り直す
    history = [r for r in history if r.at != at]
    past_events = [e for e in past_events if e.at != at]

    latest = latest_rows(history)
    snapshots, failures = collect(products, args.source, at, latest, app_id=app_id)
    new_rows, events = apply(at, snapshots, latest)

    write_history(history_path, history + new_rows)
    write_events(events_path, past_events + events)
    meta_path.write_text(
        json.dumps(
            {
                "mode": args.source,
                "updated_at": at,
                "ok": len(snapshots),
                "failed": [{"name": name, "reason": reason} for name, reason in failures],
                # 画面に「残りわずか」の基準を出すため、商品ごとの設定も残す(未設定は null)
                "thresholds": {product.id: product.low_stock for product in products},
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    # 同じ失敗を確認のたびに通知しない。前回も失敗していた商品は通知から外す
    already_failing = {f["name"] for f in meta.get("failed", [])}
    new_failures = [f for f in failures if f[0] not in already_failing]
    message = notify.build_message(at, events, new_failures, os.environ.get("SITE_URL", ""))
    notify_failed: list[str] = []
    if message and args.dry_run:
        log.info("通知の内容(--dry-run のため送信しません):\n%s", message)
    elif message:
        notify_failed = notify.send(
            message,
            slack_url=os.environ.get("SLACK_WEBHOOK_URL", ""),
            discord_url=os.environ.get("DISCORD_WEBHOOK_URL", ""),
        )

    # スプレッドシートへの書き出し(設定してある場合だけ)。確認のみの実行では送らない
    if not args.dry_run and sheets.push_if_configured(sheet_tabs(history + new_rows, past_events + events)):
        notify_failed.append("スプレッドシート")

    append_run_log(
        data_dir / "run_log.csv",
        {
            "実行日時": at,
            "取得元": args.source,
            "成功": str(len(snapshots)),
            "失敗": str(len(failures)),
            "変化": str(len(events)),
            "メモ": "送信失敗: " + "・".join(notify_failed) if notify_failed else "",
        },
    )
    log.info("完了: 成功 %s件 / 失敗 %s件 / 変化 %s件", len(snapshots), len(failures), len(events))
    return 1 if failures or notify_failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="在庫切れ・入荷アラート")
    parser.add_argument("--source", choices=["yahoo", "sample"], default="yahoo")
    parser.add_argument("--config", default="config/products.toml")
    parser.add_argument("--data-dir", default="docs/data")
    parser.add_argument("--now", help="記録する日時(YYYY-MM-DD HH:MM)。省略時は現在(日本時間)")
    parser.add_argument("--dry-run", action="store_true", help="通知を送らず内容だけ表示する")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv(Path(".env"))

    try:
        return run(args)
    except Exception as error:  # noqa: BLE001 - 想定外の失敗も通知してから終了する
        log.exception("処理が途中で止まりました")
        if not args.dry_run:
            notify.send(
                f"【在庫アラート】処理が途中で止まりました\n{describe_error(error)}",
                slack_url=os.environ.get("SLACK_WEBHOOK_URL", ""),
                discord_url=os.environ.get("DISCORD_WEBHOOK_URL", ""),
            )
        return 1


if __name__ == "__main__":
    sys.exit(main())
