// 画面とテストの両方から使う、計算と判断の部分。
// ブラウザでは window.StockLogic、Node.js では require で読み込む。
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.StockLogic = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var OUT = "在庫切れ", LOW = "残りわずか", OK = "在庫あり";
  var RANK = {};
  RANK[OUT] = 0; RANK[LOW] = 1; RANK[OK] = 2;
  var MARKS = { "在庫切れ": "✕", "入荷": "○", "残りわずか": "△", "在庫回復": "↑" };
  var DEFAULT_LOW_STOCK = 5; // 基準の記録がない商品を、デモで動かすときの値

  function parseCsv(text) {
    var rows = [], row = [], field = "", quoted = false;
    for (var i = 0; i < text.length; i++) {
      var c = text[i];
      if (quoted) {
        if (c === '"' && text[i + 1] === '"') { field += '"'; i++; }
        else if (c === '"') { quoted = false; }
        else { field += c; }
      } else if (c === '"') {
        quoted = true;
      } else if (c === ",") {
        row.push(field); field = "";
      } else if (c === "\n" || c === "\r") {
        if (c === "\r" && text[i + 1] === "\n") i++;
        row.push(field); field = "";
        if (row.length > 1 || row[0] !== "") rows.push(row);
        row = [];
      } else {
        field += c;
      }
    }
    if (field !== "" || row.length) { row.push(field); rows.push(row); }
    return rows;
  }

  function toObjects(text) {
    var rows = parseCsv(text.replace(/^﻿/, ""));
    var head = rows.shift() || [];
    return rows.map(function (r) {
      var item = {};
      head.forEach(function (name, i) { item[name] = r[i] || ""; });
      return item;
    });
  }

  // 「2026-11-26 12:00」(日本時間)を時刻に変える
  function toTime(text) { return new Date(text.replace(" ", "T") + ":00+09:00").getTime(); }
  function toCount(text) { return text === "" || text == null ? null : Number(text); }

  function pad2(n) { return ("0" + n).slice(-2); }
  function stamp(ms) {
    var d = new Date(ms + 9 * 60 * 60 * 1000);
    return d.getUTCFullYear() + "-" + pad2(d.getUTCMonth() + 1) + "-" + pad2(d.getUTCDate()) +
      " " + pad2(d.getUTCHours()) + ":" + pad2(d.getUTCMinutes());
  }
  function shortDateTime(text) {
    var p = text.split(/[- :]/);
    return Number(p[1]) + "/" + Number(p[2]) + " " + p[3] + ":" + p[4];
  }

  // thresholds は、商品ごとの「残りわずか」の基準(設定されていない商品は null)
  function groupByProduct(records, thresholds) {
    var map = {}, order = [];
    records.forEach(function (r) {
      var row = {
        at: r["日時"], time: toTime(r["日時"]), id: r["商品ID"], name: r["商品名"], level: r["状態"],
        quantity: toCount(r["在庫数"]), shop: r["店舗名"], url: r["商品URL"]
      };
      if (!map[row.id]) { map[row.id] = []; order.push(row.id); }
      map[row.id].push(row);
    });
    return order.map(function (id) {
      var history = map[id].sort(function (a, b) { return a.time - b.time; });
      var latest = history[history.length - 1];
      // 今の状態になった時点までさかのぼる
      var since = latest;
      for (var i = history.length - 1; i >= 0 && history[i].level === latest.level; i--) since = history[i];
      var threshold = thresholds && thresholds[id] != null ? Number(thresholds[id]) : null;
      return { id: id, name: latest.name, history: history, latest: latest, since: since, threshold: threshold };
    });
  }

  // 期間内の状態の移り変わり(帯グラフ用)
  function segments(product, start, end) {
    var result = [];
    product.history.forEach(function (row, i) {
      var next = product.history[i + 1];
      var from = Math.max(row.time, start);
      var to = Math.min(next ? next.time : end, end);
      if (to <= from) return;
      var last = result[result.length - 1];
      if (last && last.level === row.level) last.to = to;
      else result.push({ level: row.level, from: from, to: to });
    });
    return result;
  }

  function outTime(product, start, end) {
    return segments(product, start, end).reduce(function (sum, s) {
      return s.level === OUT ? sum + (s.to - s.from) : sum;
    }, 0);
  }

  function hours(ms) {
    var h = Math.round(ms / 3600000);
    return h >= 48 ? Math.round(h / 24) + "日" : h + "時間";
  }

  // 在庫数の折れ線用の点。数量を公開していない商品は空になる
  function chartPoints(product, start, end) {
    var points = [];
    product.history.forEach(function (row, i) {
      if (row.quantity === null) return;
      var next = product.history[i + 1];
      if ((next ? next.time : end) <= start) return;
      points.push({ x: Math.max(row.time, start), y: row.quantity, at: row.at });
    });
    if (points.length) points.push({ x: end, y: points[points.length - 1].y, at: null });
    return points;
  }

  var FILTERS = {
    all: function () { return true; },
    out: function (p) { return p.latest.level === OUT; },
    low: function (p) { return p.latest.level === LOW; },
    ok: function (p) { return p.latest.level === OK; }
  };

  function normalize(text) { return String(text || "").toLowerCase().replace(/[\s　]+/g, ""); }

  function filterProducts(products, filter, query) {
    var test = FILTERS[filter] || FILTERS.all;
    var q = normalize(query);
    return products.filter(function (p) {
      return test(p) && (!q || normalize(p.name).indexOf(q) !== -1 || normalize(p.latest.shop).indexOf(q) !== -1);
    });
  }

  function counts(products) {
    var out = {};
    Object.keys(FILTERS).forEach(function (key) { out[key] = products.filter(FILTERS[key]).length; });
    return out;
  }

  // 数量が分からない商品は、数で並べるときは最後に回す
  function quantityOrLast(p) { return p.latest.quantity === null ? Infinity : p.latest.quantity; }

  var SORTS = {
    // 急ぐ順:在庫切れ → 残りわずか → 在庫あり。同じ状態の中では、残りの少ない順
    urgent: function (a, b) { return (RANK[a.latest.level] - RANK[b.latest.level]) || (quantityOrLast(a) - quantityOrLast(b)); },
    few: function (a, b) { return quantityOrLast(a) - quantityOrLast(b); },
    recent: function (a, b) { return b.since.time - a.since.time; },
    name: function (a, b) { return a.name.localeCompare(b.name, "ja"); }
  };

  function sortProducts(products, key) {
    return products.slice().sort(SORTS[key] || SORTS.urgent);
  }

  function levelFor(quantity, threshold) {
    if (quantity === 0) return OUT;
    return threshold !== null && quantity <= threshold ? LOW : OK;
  }

  // 状態が変わったときの出来事の名前(変わっていなければ null)
  function kindOf(before, after) {
    if (before === after) return null;
    if (after === OUT) return "在庫切れ";
    if (before === OUT) return "入荷";
    return after === LOW ? "残りわずか" : "在庫回復";
  }

  function pieces(quantity) {
    return quantity === null ? "" : "残り" + Number(quantity).toLocaleString("ja-JP") + "個";
  }

  // 通知に載る1行。通知を作るプログラム(notify.py)と同じ書き方にしてある
  function notifyLine(kind, name, beforeQuantity, afterQuantity) {
    var line = MARKS[kind] + " " + kind + " " + name;
    var now = pieces(afterQuantity), before = pieces(beforeQuantity);
    if (kind === "在庫切れ") return line + (before ? "(前回 " + before + ")" : "");
    if (now && before) return line + ":" + now + "(前回 " + before + ")";
    return now ? line + ":" + now : line;
  }

  // 出来事の表に出す「前 → 今(差)」。数量が分からないときは — にする
  function changeText(beforeText, afterText) {
    var before = toCount(beforeText), after = toCount(afterText);
    var show = function (n) { return n === null ? "—" : n.toLocaleString("ja-JP") + "個"; };
    if (before === null && after === null) return "—";
    var diff = before !== null && after !== null && after !== before
      ? "(" + (after > before ? "+" : "-") + Math.abs(after - before).toLocaleString("ja-JP") + ")" : "";
    return show(before) + " → " + show(after) + diff;
  }

  // デモ:在庫を動かして、次の見回りで見つかった、という状況を作る。商品の記録を書きかえて、結果を返す
  function demoChange(product, delta, now) {
    var before = product.latest;
    var threshold = product.threshold === null ? DEFAULT_LOW_STOCK : product.threshold;
    var quantity = Math.max(before.quantity + delta, 0);
    var level = levelFor(quantity, threshold);
    var row = {
      at: stamp(now), time: now, id: product.id, name: product.name,
      level: level, quantity: quantity, shop: before.shop, url: before.url
    };
    product.history.push(row);
    product.latest = row;
    if (level !== before.level) product.since = row;
    var kind = kindOf(before.level, level);
    return {
      kind: kind,
      before: before.quantity,
      after: quantity,
      at: row.at,
      text: kind ? notifyLine(kind, product.name, before.quantity, quantity) : ""
    };
  }

  return {
    OUT: OUT, LOW: LOW, OK: OK, MARKS: MARKS,
    toObjects: toObjects, toTime: toTime, toCount: toCount, stamp: stamp, shortDateTime: shortDateTime,
    groupByProduct: groupByProduct, segments: segments, outTime: outTime, hours: hours, chartPoints: chartPoints,
    filterProducts: filterProducts, counts: counts, sortProducts: sortProducts,
    levelFor: levelFor, kindOf: kindOf, notifyLine: notifyLine, changeText: changeText, demoChange: demoChange
  };
});
