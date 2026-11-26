"""SlackとDiscordへの通知(どちらもWebhook)。"""

from __future__ import annotations

import json
import logging
import urllib.request
from typing import Callable

from .retry import call_with_retry, describe_error
from .stock import KIND_LOW, KIND_RECOVERED, KIND_RESTOCKED, KIND_SOLD_OUT, Event

log = logging.getLogger(__name__)

DISCORD_LIMIT = 1900  # Discordは1通2,000文字まで
USER_AGENT = "ec-stock-alert/1.0"

_MARKS = {KIND_SOLD_OUT: "✕", KIND_RESTOCKED: "○", KIND_LOW: "△", KIND_RECOVERED: "↑"}
_ORDER = [KIND_SOLD_OUT, KIND_LOW, KIND_RESTOCKED, KIND_RECOVERED]


def pieces(quantity: int | None) -> str:
    return "" if quantity is None else f"残り{quantity:,}個"


def format_event(event: Event) -> str:
    line = f"{_MARKS[event.kind]} {event.kind} {event.product_name}"
    now = pieces(event.after_quantity)
    before = pieces(event.before_quantity)
    if event.kind == KIND_SOLD_OUT:
        return line + (f"(前回 {before})" if before else "")
    if now and before:
        return f"{line}:{now}(前回 {before})"
    return f"{line}:{now}" if now else line


def build_message(
    at: str,
    events: list[Event],
    failures: list[tuple[str, str]],
    site_url: str = "",
) -> str | None:
    """通知文を作る。知らせることがなければ None(通知しない)。"""
    if not events and not failures:
        return None

    lines = [f"【在庫アラート】{at} 変化 {len(events)}件"]
    for kind in _ORDER:
        lines.extend(format_event(e) for e in events if e.kind == kind)
    if failures:
        lines.append(f"⚠ 確認できなかった商品 {len(failures)}件")
        lines.extend(f"・{name}({reason})" for name, reason in failures)
    if site_url:
        lines.append(f"一覧画面: {site_url}")
    return "\n".join(lines)


def http_post_json(url: str, payload: dict, timeout: float = 15.0) -> None:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout):
        pass


def send(
    text: str,
    *,
    slack_url: str = "",
    discord_url: str = "",
    post_json: Callable[[str, dict], None] = http_post_json,
    sleep: Callable[[float], None] | None = None,
) -> list[str]:
    """登録されている宛先すべてに送る。送れなかった宛先の名前を返す。"""
    targets = []
    if slack_url:
        targets.append(("Slack", slack_url, {"text": text}))
    if discord_url:
        content = text if len(text) <= DISCORD_LIMIT else text[:DISCORD_LIMIT] + "\n…(以下省略)"
        targets.append(("Discord", discord_url, {"content": content}))
    if not targets:
        log.info("通知先が未登録のため、通知は送りません")
        return []

    retry_options = {"sleep": sleep} if sleep else {}
    failed: list[str] = []
    for name, url, payload in targets:
        try:
            call_with_retry(lambda: post_json(url, payload), **retry_options)
            log.info("%s に通知しました", name)
        except Exception as error:  # noqa: BLE001 - 通知の失敗で全体を止めない
            log.error("%s への通知に失敗しました(%s)", name, describe_error(error))
            failed.append(name)
    return failed
