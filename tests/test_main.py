import json
import urllib.error

import pytest

from stock_alert import main as app
from stock_alert.config import Product
from stock_alert.stock import (
    KIND_LOW,
    KIND_RESTOCKED,
    KIND_SOLD_OUT,
    LEVEL_OK,
    Row,
    Snapshot,
    latest_rows,
    read_events,
    read_history,
)
from stock_alert.yahoo import NotFoundError

PRODUCT = Product(id="p1", name="商品1", item_code="store_1", low_stock=5)


def step(at, quantity, latest, available=None):
    available = quantity > 0 if available is None else available
    return app.apply(at, [(PRODUCT, Snapshot(available, quantity, "店舗"))], latest)


def test_first_observation_is_recorded_without_an_event():
    rows, events = step("2026-01-01 09:00", 20, {})
    assert [(r.level, r.quantity) for r in rows] == [(LEVEL_OK, 20)]
    assert events == []


def test_no_row_is_added_while_nothing_changes():
    latest = {"p1": Row("2026-01-01 09:00", "p1", "商品1", LEVEL_OK, 20)}
    assert step("2026-01-01 12:00", 20, latest) == ([], [])


def test_quantity_change_is_recorded_but_only_level_changes_notify():
    history = []
    kinds = []
    for hour, quantity in enumerate([20, 12, 5, 3, 0, 0, 30, 4]):
        rows, events = step(f"2026-01-01 {hour:02d}:00", quantity, latest_rows(history))
        history += rows
        kinds += [(e.kind, e.before_quantity, e.after_quantity) for e in events]

    assert [r.quantity for r in history] == [20, 12, 5, 3, 0, 30, 4]  # 0が続いた回は行を足さない
    assert kinds == [
        (KIND_LOW, 12, 5),
        (KIND_SOLD_OUT, 3, 0),
        (KIND_RESTOCKED, 0, 30),
        (KIND_LOW, 30, 4),
    ]


def test_sample_run_writes_all_files(tmp_path):
    code = app.main(["--source", "sample", "--data-dir", str(tmp_path), "--now", "2026-01-01 09:00", "--dry-run"])
    assert code == 0
    assert len(read_history(tmp_path / "history.csv")) == 12
    assert read_events(tmp_path / "events.csv") == []
    meta = json.loads((tmp_path / "meta.json").read_text(encoding="utf-8"))
    assert (meta["mode"], meta["updated_at"], meta["failed"]) == ("sample", "2026-01-01 09:00", [])
    assert meta["thresholds"]["coffee-beans-1kg"] == 5 and meta["thresholds"]["dog-food-3kg"] is None
    assert (tmp_path / "run_log.csv").exists()


def test_running_twice_at_the_same_time_does_not_duplicate_rows(tmp_path):
    args = ["--source", "sample", "--data-dir", str(tmp_path), "--now", "2026-01-01 09:00", "--dry-run"]
    app.main(args)
    first = (tmp_path / "history.csv").read_text(encoding="utf-8-sig")
    app.main(args)
    assert (tmp_path / "history.csv").read_text(encoding="utf-8-sig") == first


def test_switching_source_discards_sample_records(tmp_path, monkeypatch):
    app.main(["--source", "sample", "--data-dir", str(tmp_path), "--now", "2026-01-01 09:00", "--dry-run"])
    monkeypatch.setenv("YAHOO_APP_ID", "APPID")
    monkeypatch.setattr(app.yahoo, "fetch_snapshot", lambda product, app_id: Snapshot(True, 8, "店舗"))
    monkeypatch.setattr(app.time, "sleep", lambda _: None)

    code = app.main(["--source", "yahoo", "--data-dir", str(tmp_path), "--now", "2026-01-02 09:00", "--dry-run"])

    assert code == 0
    history = read_history(tmp_path / "history.csv")
    assert {r.at for r in history} == {"2026-01-02 09:00"}
    assert not any("サンプル" in r.product_name for r in history)


def test_collect_waits_between_requests_and_keeps_going_after_a_failure():
    products = [Product(id=f"p{i}", name=f"商品{i}", item_code=f"store_{i}") for i in range(3)]
    waits = []

    def fetch_snapshot(product, app_id):
        if product.id == "p0":
            raise urllib.error.HTTPError("https://example.invalid", 500, "error", None, None)
        if product.id == "p1":
            raise NotFoundError("商品が見つかりませんでした")
        return Snapshot(True, 3, "店舗")

    snapshots, failures = app.collect(
        products, "yahoo", "2026-01-01 09:00", {}, app_id="APPID", sleep=waits.append, fetch_snapshot=fetch_snapshot
    )

    assert [p.id for p, _ in snapshots] == ["p2"]
    assert failures == [("商品0", "HTTP 500"), ("商品1", "商品が見つかりませんでした")]
    assert waits == [app.REQUEST_INTERVAL_SECONDS] * 2


@pytest.fixture
def failing_run(tmp_path, monkeypatch):
    """毎回すべての商品の確認に失敗する状態で、通知された文面を集める。"""
    sent = []
    monkeypatch.setenv("YAHOO_APP_ID", "APPID")
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.example/x")
    monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)
    monkeypatch.setattr(app.time, "sleep", lambda _: None)
    monkeypatch.setattr(app.notify, "http_post_json", lambda url, payload: sent.append(payload["text"]))
    monkeypatch.setattr(
        app.notify, "send", lambda text, **kw: app.notify.__dict__["http_post_json"](kw["slack_url"], {"text": text}) or []
    )

    def fail(product, app_id):
        raise NotFoundError("商品が見つかりませんでした")

    monkeypatch.setattr(app.yahoo, "fetch_snapshot", fail)
    return tmp_path, sent


def test_the_same_failure_is_notified_only_once(failing_run):
    data_dir, sent = failing_run
    for hour in ("09:00", "12:00", "15:00"):
        code = app.main(["--source", "yahoo", "--data-dir", str(data_dir), "--now", f"2026-01-01 {hour}"])
        assert code == 1
    assert len(sent) == 1
    assert "確認できなかった商品 1件" in sent[0]


def test_missing_app_id_fails_without_touching_data(tmp_path, monkeypatch):
    monkeypatch.delenv("YAHOO_APP_ID", raising=False)
    monkeypatch.chdir(tmp_path)  # .env を読み込ませない
    code = app.main(["--source", "yahoo", "--data-dir", str(tmp_path / "data"), "--dry-run"])
    assert code == 1
    assert not (tmp_path / "data" / "history.csv").exists()


def test_stock_is_pushed_to_the_spreadsheet_when_configured(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setenv("SHEETS_WEBHOOK_URL", "https://script.example/exec")
    monkeypatch.setenv("SHEETS_TOKEN", "TOKEN")
    monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)
    monkeypatch.setattr(app.sheets, "http_post_json", lambda url, payload: sent.append(payload) or {"ok": True})

    for hour in range(0, 24, 3):
        assert app.main(["--source", "sample", "--data-dir", str(tmp_path), "--now", f"2026-01-01 {hour:02d}:00"]) == 0

    current, history, events = sent[-1]["tabs"]
    assert [t["name"] for t in sent[-1]["tabs"]] == ["現在の在庫", "在庫の履歴", "出来事"]
    assert current["rows"][0] == ["商品名", "状態", "在庫数", "この状態になった日時", "店舗名", "商品URL"]
    assert len(current["rows"]) == 1 + 12
    assert len(history["rows"]) - 1 == len(read_history(tmp_path / "history.csv"))
    assert len(events["rows"]) - 1 == len(read_events(tmp_path / "events.csv"))
    hidden = [row for row in current["rows"][1:] if "ドッグフード" in row[0]][0]
    assert hidden[2] == ""  # 在庫数が非公開の商品は、空欄で送る

    sent.clear()
    app.main(["--source", "sample", "--data-dir", str(tmp_path), "--now", "2026-01-02 00:00", "--dry-run"])
    assert sent == []
