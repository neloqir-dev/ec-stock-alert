import pytest

from stock_alert.stock import (
    EVENT_FIELDS,
    HISTORY_FIELDS,
    KIND_LOW,
    KIND_RECOVERED,
    KIND_RESTOCKED,
    KIND_SOLD_OUT,
    LEVEL_LOW,
    LEVEL_OK,
    LEVEL_OUT,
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


@pytest.mark.parametrize(
    "snapshot, low_stock, expected",
    [
        (Snapshot(True, 20), 5, LEVEL_OK),
        (Snapshot(True, 5), 5, LEVEL_LOW),
        (Snapshot(True, 1), 5, LEVEL_LOW),
        (Snapshot(True, 0), 5, LEVEL_OUT),
        (Snapshot(False, 3), 5, LEVEL_OUT),
        (Snapshot(False, None), 5, LEVEL_OUT),
        (Snapshot(True, None), 5, LEVEL_OK),  # 数量が非公開なら「残りわずか」は判定しない
        (Snapshot(True, 2), None, LEVEL_OK),  # 基準を決めていなければ「残りわずか」は使わない
    ],
)
def test_level_of(snapshot, low_stock, expected):
    assert level_of(snapshot, low_stock) == expected


@pytest.mark.parametrize(
    "before, after, expected",
    [
        (LEVEL_OK, LEVEL_OK, None),
        (LEVEL_LOW, LEVEL_LOW, None),
        (LEVEL_OUT, LEVEL_OUT, None),
        (LEVEL_OK, LEVEL_OUT, KIND_SOLD_OUT),
        (LEVEL_LOW, LEVEL_OUT, KIND_SOLD_OUT),
        (LEVEL_OUT, LEVEL_OK, KIND_RESTOCKED),
        (LEVEL_OUT, LEVEL_LOW, KIND_RESTOCKED),
        (LEVEL_OK, LEVEL_LOW, KIND_LOW),
        (LEVEL_LOW, LEVEL_OK, KIND_RECOVERED),
    ],
)
def test_event_kind(before, after, expected):
    assert event_kind(before, after) == expected


def test_latest_rows_picks_the_newest_per_product():
    history = [
        Row("2026-01-01 09:00", "p1", "A", LEVEL_OK, 10),
        Row("2026-01-02 09:00", "p1", "A", LEVEL_LOW, 3),
        Row("2026-01-01 12:00", "p2", "B", LEVEL_OUT, 0),
    ]
    latest = latest_rows(history)
    assert latest["p1"].quantity == 3
    assert latest["p2"].level == LEVEL_OUT


def test_history_round_trip_keeps_unknown_quantity(tmp_path):
    path = tmp_path / "data" / "history.csv"
    rows = [
        Row("2026-01-01 09:00", "p1", "商品, \"特価\"", LEVEL_OK, 10, "店舗A", "https://example.com/a"),
        Row("2026-01-01 09:00", "p2", "B", LEVEL_OK, None),
    ]
    write_history(path, rows)
    assert read_history(path) == rows
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # Excelで文字化けしないためのBOM
    assert raw.decode("utf-8-sig").splitlines()[0] == ",".join(HISTORY_FIELDS)


def test_events_round_trip(tmp_path):
    path = tmp_path / "events.csv"
    events = [
        Event("2026-01-01 09:00", "p1", "A", KIND_SOLD_OUT, 2, 0),
        Event("2026-01-02 09:00", "p2", "B", KIND_RESTOCKED, None, None),
    ]
    write_events(path, events)
    assert read_events(path) == events
    assert path.read_text(encoding="utf-8-sig").splitlines()[0] == ",".join(EVENT_FIELDS)


def test_missing_files_read_as_empty(tmp_path):
    assert read_history(tmp_path / "none.csv") == []
    assert read_events(tmp_path / "none.csv") == []
