"""スプレッドシート側の受け口(gas/sheet_writer.js)を、Googleの機能を模したもので動かして確かめる。"""

import json
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js がない環境では実行しない")


@pytest.fixture(scope="module")
def cases():
    result = subprocess.run(["node", "tests/gas_harness.js"], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def test_tables_are_written_to_named_sheets(cases):
    accepted = cases["accepted"]
    assert accepted["output"] == {"ok": True, "tabs": ["履歴", "最新"]}
    assert accepted["sheets"]["履歴"] == [
        ["日付", "価格", "メモ", ""],
        ["2026-01-01", 1200, "", ""],  # 行の長さをそろえ、数は数のまま入れる
        ["2026-01-02", 1100, "'=IMPORTXML(\"x\")", "余分"],  # 式として実行されない形にする
    ]
    assert accepted["sheets"]["最新"] == [["商品"], ["'+81"], [""]]


def test_existing_sheet_is_replaced_not_appended(cases):
    assert cases["overwrite"]["sheets"]["履歴"] == [["日付"], ["2026-02-01"]]


def test_requests_without_the_right_token_change_nothing(cases):
    for name in ("wrongToken", "noTokenConfigured"):
        assert cases[name]["output"] == {"ok": False, "error": "unauthorized"}
        assert cases[name]["sheets"] == {}


def test_bad_requests_and_busy_state_are_reported(cases):
    assert cases["notJson"]["output"] == {"ok": False, "error": "bad_request"}
    assert cases["noTabs"]["output"] == {"ok": False, "error": "bad_request"}
    assert cases["busy"]["output"] == {"ok": False, "error": "busy"}
    assert cases["busy"]["sheets"] == {}


def test_health_check_reveals_nothing_but_status(cases):
    assert cases["accepted"]["get"] == {"ok": True, "message": "スプレッドシートの受け口は動いています"}
