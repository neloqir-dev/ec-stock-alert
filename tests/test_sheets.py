import urllib.error

import pytest

from stock_alert import sheets
from stock_alert.sheets import SheetError, clean_name, push, push_if_configured, safe_cell, tab


def test_safe_cell_keeps_numbers_and_neutralizes_formulas():
    assert safe_cell(1200) == 1200
    assert safe_cell(2.5) == 2.5
    assert safe_cell(None) == ""
    assert safe_cell(True) == "はい"
    assert safe_cell("通常の文字") == "通常の文字"
    assert safe_cell("=HYPERLINK(\"x\")") == "'=HYPERLINK(\"x\")"
    assert [safe_cell(v) for v in ("+81", "-5", "@name")] == ["'+81", "'-5", "'@name"]


def test_tab_puts_the_header_first_and_cleans_the_name():
    result = tab("価格/履歴[A]", ["日付", "価格"], [["2026-01-01", 1200]])
    assert result == {"name": "価格 履歴 A", "rows": [["日付", "価格"], ["2026-01-01", 1200]]}
    assert clean_name("???") == "データ"
    assert len(clean_name("あ" * 200)) == 90


def test_push_sends_token_and_tabs():
    sent = []

    def post_json(url, payload):
        sent.append((url, payload))
        return {"ok": True, "tabs": ["履歴"]}

    tabs = [tab("履歴", ["日付"], [["2026-01-01"]])]
    push("https://script.example/exec", "TOKEN", tabs, post_json=post_json)
    assert sent == [("https://script.example/exec", {"token": "TOKEN", "tabs": tabs})]


def test_push_retries_on_temporary_failures():
    calls = []
    waits = []

    def post_json(url, payload):
        calls.append(1)
        if len(calls) < 3:
            raise urllib.error.HTTPError(url, 503, "error", None, None)
        return {"ok": True}

    push("https://script.example/exec", "TOKEN", [], post_json=post_json, sleep=waits.append)
    assert (len(calls), waits) == (3, [2.0, 4.0])


def test_push_explains_a_wrong_token_and_other_errors():
    with pytest.raises(SheetError, match="合言葉"):
        push("u", "TOKEN", [], post_json=lambda url, payload: {"ok": False, "error": "unauthorized"})
    with pytest.raises(SheetError, match="busy"):
        push("u", "TOKEN", [], post_json=lambda url, payload: {"ok": False, "error": "busy"})


def test_nothing_happens_when_not_configured():
    called = []
    assert push_if_configured([], env={}, push_func=lambda *a: called.append(a)) == ""
    assert called == []


def test_configured_push_passes_url_and_token():
    called = []
    env = {"SHEETS_WEBHOOK_URL": "https://script.example/exec", "SHEETS_TOKEN": "TOKEN"}
    tabs = [tab("履歴", ["日付"], [])]
    assert push_if_configured(tabs, env=env, push_func=lambda *a: called.append(a)) == ""
    assert called == [("https://script.example/exec", "TOKEN", tabs)]


def test_failure_is_returned_as_a_reason_without_raising():
    env = {"SHEETS_WEBHOOK_URL": "https://script.example/exec?secret=1"}

    def broken(url, token, tabs):
        raise urllib.error.HTTPError(url, 500, "error", None, None)

    reason = push_if_configured([], env=env, push_func=broken)
    assert reason == "HTTP 500"  # 理由にURLは含めない

    def refused(url, token, tabs):
        raise SheetError("スプレッドシートに書き出せませんでした(busy)")

    assert "busy" in push_if_configured([], env=env, push_func=refused)


def test_html_response_is_explained(monkeypatch):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"<!doctype html><title>Sign in</title>"

    monkeypatch.setattr(sheets.urllib.request, "urlopen", lambda request, timeout: Response())
    with pytest.raises(SheetError, match="公開の設定"):
        sheets.http_post_json("https://script.example/exec", {"token": "T", "tabs": []})
