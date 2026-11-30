const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const Logic = require("../../docs/logic.js");

const csv = (rows) => "﻿日時,商品ID,商品名,状態,在庫数,店舗名,商品URL\n" + rows.join("\n") + "\n";
const sample = () => Logic.groupByProduct(Logic.toObjects(csv([
  "2026-01-01 09:00,a,りんご,在庫あり,20,A店,",
  "2026-01-01 12:00,a,りんご,残りわずか,4,A店,",
  "2026-01-01 15:00,a,りんご,在庫切れ,0,A店,",
  "2026-01-01 09:00,b,みかん,在庫あり,30,B店,",
  "2026-01-01 09:00,c,ぶどう,在庫あり,,C店,",
  "2026-01-01 09:00,d,もも,在庫あり,9,A店,",
  "2026-01-01 12:00,d,もも,残りわずか,3,A店,",
])), { a: 5, b: 5, c: null, d: 3 });
const T = (text) => Logic.toTime(text);

test("商品ごとに、今の状態と、いつからその状態かをまとめる", () => {
  const [a, b, c] = sample();
  assert.deepEqual([a.latest.level, a.since.at, a.threshold], ["在庫切れ", "2026-01-01 15:00", 5]);
  assert.deepEqual([b.latest.quantity, b.threshold], [30, 5]);
  assert.deepEqual([c.latest.quantity, c.threshold], [null, null]); // 数量が非公開の商品
});

test("状態の移り変わりと、在庫切れの合計時間", () => {
  const a = sample()[0];
  const parts = Logic.segments(a, T("2026-01-01 09:00"), T("2026-01-01 21:00"));
  assert.deepEqual(parts.map((p) => [p.level, (p.to - p.from) / 3600000]), [["在庫あり", 3], ["残りわずか", 3], ["在庫切れ", 6]]);
  assert.equal(Logic.outTime(a, T("2026-01-01 09:00"), T("2026-01-01 21:00")), 6 * 3600000);
  assert.equal(Logic.hours(6 * 3600000), "6時間");
  assert.equal(Logic.hours(72 * 3600000), "3日");
});

test("しぼり込み、件数、さがす", () => {
  const list = sample();
  assert.deepEqual(Logic.counts(list), { all: 4, out: 1, low: 1, ok: 2 });
  assert.deepEqual(Logic.filterProducts(list, "ok", "").map((p) => p.id), ["b", "c"]);
  assert.deepEqual(Logic.filterProducts(list, "all", "a店").map((p) => p.id), ["a", "d"]);
  assert.deepEqual(Logic.filterProducts(list, "low", "りんご"), []);
});

test("並べ方。数量が分からない商品は、数で並べるときは最後", () => {
  const list = sample();
  assert.deepEqual(Logic.sortProducts(list, "urgent").map((p) => p.id), ["a", "d", "b", "c"]);
  assert.deepEqual(Logic.sortProducts(list, "few").map((p) => p.id), ["a", "d", "b", "c"]);
  assert.deepEqual(Logic.sortProducts(list, "recent").map((p) => p.id).slice(0, 2), ["a", "d"]);
});

test("数と基準から状態を決める。基準のない商品は、残りわずかにならない", () => {
  assert.equal(Logic.levelFor(0, 5), "在庫切れ");
  assert.equal(Logic.levelFor(5, 5), "残りわずか");
  assert.equal(Logic.levelFor(6, 5), "在庫あり");
  assert.equal(Logic.levelFor(1, null), "在庫あり");
  assert.equal(Logic.kindOf("在庫あり", "在庫あり"), null);
  assert.equal(Logic.kindOf("在庫切れ", "残りわずか"), "入荷");
  assert.equal(Logic.kindOf("残りわずか", "在庫あり"), "在庫回復");
});

test("通知の見本は、通知を作るプログラムと同じ書き方になる", () => {
  assert.equal(Logic.notifyLine("在庫切れ", "りんご", 3, 0), "✕ 在庫切れ りんご(前回 残り3個)");
  assert.equal(Logic.notifyLine("残りわずか", "りんご", 12, 5), "△ 残りわずか りんご:残り5個(前回 残り12個)");
  assert.equal(Logic.notifyLine("入荷", "ぶどう", null, null), "○ 入荷 ぶどう");
  assert.equal(Logic.notifyLine("入荷", "りんご", 0, 1200), "○ 入荷 りんご:残り1,200個(前回 残り0個)");
});

test("出来事の「前 → 今(差)」。数量が分からないときは — にする", () => {
  assert.equal(Logic.changeText("12", "5"), "12個 → 5個(-7)");
  assert.equal(Logic.changeText("0", "20"), "0個 → 20個(+20)");
  assert.equal(Logic.changeText("", ""), "—");
  assert.equal(Logic.changeText("", "8"), "— → 8個");
});

test("デモで在庫を動かすと、状態が変わったときだけ通知の文が出る", () => {
  const d = sample()[3]; // もも: 残り3個、基準3個
  const now = T("2026-01-01 15:00");
  const same = Logic.demoChange(d, -1, now);
  assert.deepEqual([same.kind, same.after, d.latest.level], [null, 2, "残りわずか"]);
  const out = Logic.demoChange(d, -5, now + 3 * 3600000);
  assert.deepEqual([out.kind, out.after, out.text], ["在庫切れ", 0, "✕ 在庫切れ もも(前回 残り2個)"]);
  const back = Logic.demoChange(d, 20, now + 6 * 3600000);
  assert.deepEqual([back.kind, back.text], ["入荷", "○ 入荷 もも:残り20個(前回 残り0個)"]);
  assert.equal(d.since.at, "2026-01-01 21:00");
});

test("公開しているサンプルに、基準と、3つの状態がそろっている", () => {
  const dir = path.join(__dirname, "../../docs/data");
  const meta = JSON.parse(fs.readFileSync(path.join(dir, "meta.json"), "utf8"));
  const list = Logic.groupByProduct(Logic.toObjects(fs.readFileSync(path.join(dir, "history.csv"), "utf8")), meta.thresholds);
  assert.equal(list.length, Object.keys(meta.thresholds).length);
  const counts = Logic.counts(list);
  assert.ok(counts.out >= 1 && counts.low >= 1 && counts.ok >= 1, JSON.stringify(counts));
  for (const p of list) {
    if (p.latest.quantity === null) continue;
    assert.equal(p.latest.level, Logic.levelFor(p.latest.quantity, p.threshold), p.id); // 画面の基準と、記録された状態が合う
  }
});

test("画面が使う部品が、ページにそろっている", () => {
  const html = fs.readFileSync(path.join(__dirname, "../../docs/index.html"), "utf8");
  const js = fs.readFileSync(path.join(__dirname, "../../docs/app.js"), "utf8") + fs.readFileSync(path.join(__dirname, "../../docs/demo.js"), "utf8");
  for (const m of js.matchAll(/\$\("([a-z-]+)"\)|getElementById\("([a-z-]+)"\)/g)) {
    const id = m[1] || m[2];
    if (id === "chart") continue; // 商品を開いたときに作る
    assert.ok(html.includes(`id="${id}"`), id);
  }
});
