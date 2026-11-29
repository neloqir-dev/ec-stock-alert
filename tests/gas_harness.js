// gas/sheet_writer.js を、Googleの機能を模したもので動かして結果をJSONで出す(テスト用)。
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function run(body, options = {}) {
  const sheets = Object.assign({}, options.sheets);
  const context = {
    PropertiesService: { getScriptProperties: () => ({ getProperty: () => ("token" in options ? options.token : "SECRET") }) },
    LockService: { getScriptLock: () => ({ waitLock: () => { if (options.busy) throw new Error("timeout"); }, releaseLock: () => {} }) },
    SpreadsheetApp: {
      getActiveSpreadsheet: () => ({
        getSheetByName: (name) => (name in sheets ? sheetOf(name) : null),
        insertSheet: (name) => { sheets[name] = []; return sheetOf(name); },
      }),
    },
    ContentService: { MimeType: { JSON: "json" }, createTextOutput: (text) => ({ text, setMimeType() { return this; } }) },
  };
  function sheetOf(name) {
    return {
      clearContents: () => { sheets[name] = []; },
      setFrozenRows: () => {},
      getRange: (row, column, rows, columns) => ({
        setValues: (values) => {
          if (values.length !== rows || values.some((v) => v.length !== columns)) throw new Error("範囲と値の大きさが違います");
          sheets[name] = values;
        },
      }),
    };
  }
  vm.createContext(context);
  vm.runInContext(fs.readFileSync(path.join(__dirname, "..", "gas", "sheet_writer.js"), "utf8"), context);
  const contents = typeof body === "string" ? body : JSON.stringify(body);
  const output = JSON.parse(context.doPost({ postData: { contents } }).text);
  return { output, sheets, get: JSON.parse(context.doGet().text) };
}

const cases = {
  accepted: run({ token: "SECRET", tabs: [
    { name: "履歴", rows: [["日付", "価格", "メモ"], ["2026-01-01", 1200], ["2026-01-02", 1100, "=IMPORTXML(\"x\")", "余分"]] },
    { name: "最新", rows: [["商品"], ["+81"], [null]] },
  ] }),
  overwrite: run({ token: "SECRET", tabs: [{ name: "履歴", rows: [["日付"], ["2026-02-01"]] }] },
    { sheets: { 履歴: [["古い見出し"], ["古い行1"], ["古い行2"]] } }),
  wrongToken: run({ token: "WRONG", tabs: [{ name: "履歴", rows: [["a"]] }] }),
  noTokenConfigured: run({ token: "", tabs: [{ name: "履歴", rows: [["a"]] }] }, { token: "" }),
  notJson: run("これはJSONではない"),
  noTabs: run({ token: "SECRET", tabs: [] }),
  busy: run({ token: "SECRET", tabs: [{ name: "履歴", rows: [["a"]] }] }, { busy: true }),
};
console.log(JSON.stringify(cases));
