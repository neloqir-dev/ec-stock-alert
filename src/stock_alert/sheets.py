"""Googleスプレッドシートへの書き出し(使う場合だけ動く)。

スプレッドシート側に置いた受け口(gas/sheet_writer.js)へ、表の中身を送る。
送るたびに、その名前のシートを丸ごと書きかえるので、何度送っても行が重複しない。
環境変数 SHEETS_WEBHOOK_URL が未設定なら、何もしない。
"""

from __future__ import annotations

import json
import logging
import os
import re
import urllib.request
from typing import Callable

from .retry import call_with_retry, describe_error

log = logging.getLogger(__name__)

USER_AGENT = "ec-stock-alert/1.0"
NAME_LIMIT = 90  # シート名の長さの上限(Googleの上限は100文字)


class SheetError(RuntimeError):
    """スプレッドシートに書き出せなかった。"""


def safe_cell(value):
    """セルに入れる値にそろえる。数は数のまま、文字は「式」として実行されない形にする。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "はい" if value else "いいえ"
    if isinstance(value, (int, float)):
        return value
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def clean_name(name: str) -> str:
    """シート名に使えない記号を除く。"""
    return re.sub(r"[\[\]*?/\\:]", " ", name).strip()[:NAME_LIMIT] or "データ"


def tab(name: str, header: list[str], rows: list[list]) -> dict:
    """1枚のシートに書く内容(1行目は見出し)。"""
    return {"name": clean_name(name), "rows": [[safe_cell(v) for v in row] for row in [header, *rows]]}


def http_post_json(url: str, payload: dict, timeout: float = 60.0) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read().decode("utf-8", "replace")
    try:
        data = json.loads(body)
    except ValueError as error:
        # 受け口の公開設定が「全員」でないと、ログイン画面(HTML)が返ってくる
        raise SheetError("受け口の応答を読み取れません。公開の設定(アクセスできるユーザー)を確認してください") from error
    return data if isinstance(data, dict) else {}


def push(
    url: str,
    token: str,
    tabs: list[dict],
    *,
    post_json: Callable[[str, dict], dict] | None = None,
    sleep: Callable[[float], None] | None = None,
) -> None:
    """シートの中身を送る。通信の失敗は間隔を広げて3回までやり直す。"""
    post_json = post_json or http_post_json  # 呼ばれた時点のものを使う(テストで差し替えられるように)
    options = {"sleep": sleep} if sleep else {}
    data = call_with_retry(lambda: post_json(url, {"token": token, "tabs": tabs}), **options)
    if not data.get("ok"):
        reason = data.get("error") or "理由は不明"
        if reason == "unauthorized":
            reason = "合言葉(SHEETS_TOKEN)が、スプレッドシート側の設定と一致しません"
        raise SheetError(f"スプレッドシートに書き出せませんでした({reason})")


def push_if_configured(tabs: list[dict], *, env=None, push_func=None) -> str:
    """設定があれば書き出す。失敗しても全体は止めず、理由を返す(成功・未設定なら空文字)。"""
    env = os.environ if env is None else env
    push_func = push_func or push
    url = env.get("SHEETS_WEBHOOK_URL", "")
    if not url:
        return ""
    try:
        push_func(url, env.get("SHEETS_TOKEN", ""), tabs)
    except Exception as error:  # noqa: BLE001 - 書き出しの失敗で、記録や通知まで止めない
        reason = str(error) if isinstance(error, SheetError) else describe_error(error)
        log.error("スプレッドシートへの書き出しに失敗しました(%s)", reason)
        return reason
    log.info("スプレッドシートに書き出しました(%s)", "、".join(t["name"] for t in tabs))
    return ""
