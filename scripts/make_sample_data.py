"""架空のサンプル記録(30日分・3時間ごと)を作り、sample/ と docs/data/(公開画面)に置く。

使い方:
    PYTHONPATH=src python scripts/make_sample_data.py --end "2026-11-27 06:00"
"""

from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime, timedelta
from pathlib import Path

from stock_alert import sample_source
from stock_alert.main import TIME_FORMAT, apply, collect
from stock_alert.stock import Event, Row, latest_rows, write_events, write_history

ROOT = Path(__file__).resolve().parent.parent
DAYS = 30
INTERVAL_HOURS = 3


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--end", required=True, help="最後の日時(YYYY-MM-DD HH:MM)")
    args = parser.parse_args()

    end = datetime.strptime(args.end, TIME_FORMAT)
    steps = DAYS * 24 // INTERVAL_HOURS
    history: list[Row] = []
    events: list[Event] = []
    for step in range(steps, -1, -1):
        at = (end - timedelta(hours=INTERVAL_HOURS * step)).strftime(TIME_FORMAT)
        latest = latest_rows(history)
        snapshots, _ = collect(sample_source.products(), "sample", at, latest)
        new_rows, new_events = apply(at, snapshots, latest)
        history += new_rows
        events += new_events

    sample_dir = ROOT / "sample"
    write_history(sample_dir / "history.csv", history)
    write_events(sample_dir / "events.csv", events)
    (sample_dir / "meta.json").write_text(
        json.dumps(
            {
                "mode": "sample", "updated_at": args.end, "ok": len(sample_source.CATALOG), "failed": [],
                "thresholds": {item.product.id: item.product.low_stock for item in sample_source.CATALOG},
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    data_dir = ROOT / "docs" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    for name in ("history.csv", "events.csv", "meta.json"):
        shutil.copyfile(sample_dir / name, data_dir / name)
    print(f"履歴 {len(history)}行 / 出来事 {len(events)}件のサンプルを作成しました")


if __name__ == "__main__":
    main()
