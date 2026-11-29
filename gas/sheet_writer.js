/**
 * スプレッドシート側の受け口(Google Apps Script)。
 * 送られてきた表を、名前で指定されたシートに丸ごと書き込む。
 *
 * 使い方:
 *   1. 書き出したいスプレッドシートで「拡張機能」→「Apps Script」を開き、このファイルの中身を貼る
 *   2. 「プロジェクトの設定」→「スクリプト プロパティ」に SHEETS_TOKEN(自分で決めた長い合言葉)を登録する
 *   3. 「デプロイ」→「新しいデプロイ」→「ウェブアプリ」→ アクセスできるユーザー「全員」で公開する
 *
 * URLを知っているだけでは書き込めない。合言葉が一致した送信だけを受け付ける。
 * 受け取るのは表の中身だけで、メールの送信など、ほかの動作は一切しない。
 */

var MAX_TABS = 20;
var MAX_ROWS = 20000;
var MAX_COLUMNS = 50;

function doPost(e) {
  var body;
  try {
    body = JSON.parse(e.postData.contents);
  } catch (error) {
    return json_({ ok: false, error: "bad_request" });
  }

  var token = PropertiesService.getScriptProperties().getProperty("SHEETS_TOKEN");
  if (!token || body.token !== token) {
    return json_({ ok: false, error: "unauthorized" });
  }

  var tabs = body.tabs;
  if (!Array.isArray(tabs) || tabs.length === 0 || tabs.length > MAX_TABS) {
    return json_({ ok: false, error: "bad_request" });
  }

  // 複数の送信が同時に来ても、書き込みが混ざらないよう順番に処理する
  var lock = LockService.getScriptLock();
  try {
    lock.waitLock(30000);
  } catch (error) {
    return json_({ ok: false, error: "busy" });
  }

  try {
    var book = SpreadsheetApp.getActiveSpreadsheet();
    var written = [];
    for (var i = 0; i < tabs.length; i++) {
      var name = String(tabs[i].name || "").slice(0, 100);
      var rows = tabs[i].rows;
      if (!name || !Array.isArray(rows) || rows.length > MAX_ROWS) {
        return json_({ ok: false, error: "bad_request" });
      }
      var table = rectangle_(rows);
      var sheet = book.getSheetByName(name) || book.insertSheet(name);
      sheet.clearContents();
      if (table.length) {
        sheet.getRange(1, 1, table.length, table[0].length).setValues(table);
        sheet.setFrozenRows(1);
      }
      written.push(name);
    }
    return json_({ ok: true, tabs: written });
  } catch (error) {
    return json_({ ok: false, error: String(error) });
  } finally {
    lock.releaseLock();
  }
}

/** 動作確認用。ブラウザでURLを開くと、受け口が動いているかどうかだけが分かる。 */
function doGet() {
  return json_({ ok: true, message: "スプレッドシートの受け口は動いています" });
}

/** 行ごとの長さをそろえ、セルの値を安全な形にする。 */
function rectangle_(rows) {
  var width = 0;
  rows.forEach(function (row) { width = Math.max(width, Array.isArray(row) ? row.length : 0); });
  width = Math.min(width, MAX_COLUMNS);
  return rows.map(function (row) {
    var cells = [];
    for (var i = 0; i < width; i++) cells.push(cell_(Array.isArray(row) ? row[i] : ""));
    return cells;
  });
}

/** 数は数のまま、文字は「式」として実行されない形にする(= + - @ で始まる文字には ' を付ける)。 */
function cell_(value) {
  if (value === null || value === undefined) return "";
  if (typeof value === "number") return isFinite(value) ? value : "";
  var text = String(value);
  return /^[=+\-@]/.test(text) ? "'" + text : text;
}

function json_(data) {
  return ContentService.createTextOutput(JSON.stringify(data)).setMimeType(ContentService.MimeType.JSON);
}
