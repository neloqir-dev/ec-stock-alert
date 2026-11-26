import urllib.error

from stock_alert.notify import DISCORD_LIMIT, build_message, send
from stock_alert.stock import KIND_LOW, KIND_RECOVERED, KIND_RESTOCKED, KIND_SOLD_OUT, Event


def event(kind, before, after, name="コーヒー豆"):
    return Event("2026-01-02 09:00", "p1", name, kind, before, after)


def test_no_message_when_nothing_happened():
    assert build_message("2026-01-02 09:00", [], []) is None


def test_message_lists_events_in_priority_order():
    message = build_message(
        "2026-01-02 09:00",
        [
            event(KIND_RESTOCKED, 0, 40),
            event(KIND_RECOVERED, 4, 30),
            event(KIND_LOW, 6, 4),
            event(KIND_SOLD_OUT, 2, 0),
        ],
        [("イヤホン", "HTTP 500")],
        "https://example.github.io/ec-stock-alert/",
    )
    assert message.splitlines() == [
        "【在庫アラート】2026-01-02 09:00 変化 4件",
        "✕ 在庫切れ コーヒー豆(前回 残り2個)",
        "△ 残りわずか コーヒー豆:残り4個(前回 残り6個)",
        "○ 入荷 コーヒー豆:残り40個(前回 残り0個)",
        "↑ 在庫回復 コーヒー豆:残り30個(前回 残り4個)",
        "⚠ 確認できなかった商品 1件",
        "・イヤホン(HTTP 500)",
        "一覧画面: https://example.github.io/ec-stock-alert/",
    ]


def test_events_without_quantities_are_still_readable():
    message = build_message(
        "2026-01-02 09:00", [event(KIND_SOLD_OUT, None, None), event(KIND_RESTOCKED, None, None)], []
    )
    assert message.splitlines()[1:] == ["✕ 在庫切れ コーヒー豆", "○ 入荷 コーヒー豆"]


def test_failures_alone_still_produce_a_message():
    assert "確認できなかった商品 1件" in build_message("2026-01-02 09:00", [], [("イヤホン", "タイムアウト")])


def test_send_posts_to_both_services_with_their_formats():
    sent = []
    failed = send(
        "本文",
        slack_url="https://hooks.slack.example/x",
        discord_url="https://discord.example/y",
        post_json=lambda url, payload: sent.append((url, payload)),
    )
    assert failed == []
    assert sent == [
        ("https://hooks.slack.example/x", {"text": "本文"}),
        ("https://discord.example/y", {"content": "本文"}),
    ]


def test_long_message_is_shortened_for_discord():
    sent = []
    send("あ" * 3000, discord_url="https://discord.example/y", post_json=lambda u, p: sent.append(p))
    assert len(sent[0]["content"]) < 2000
    assert sent[0]["content"].startswith("あ" * DISCORD_LIMIT)


def test_failed_destination_is_reported_and_others_still_receive():
    sent = []

    def post_json(url, payload):
        if "slack" in url:
            raise urllib.error.URLError("down")
        sent.append(url)

    failed = send(
        "本文",
        slack_url="https://hooks.slack.example/x",
        discord_url="https://discord.example/y",
        post_json=post_json,
        sleep=lambda _: None,
    )
    assert failed == ["Slack"]
    assert sent == ["https://discord.example/y"]
