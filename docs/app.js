// 一覧画面:data/history.csv・data/events.csv・data/meta.json を読み込んで表示する
(function () {
  "use strict";

  // Yahoo! JAPAN の規定のクレジット表示(改変しないこと)
  var YAHOO_CREDIT =
    "<!-- Begin Yahoo! JAPAN Web Services Attribution Snippet -->\n" +
    '<span style="margin:15px 15px 15px 15px"><a href="https://developer.yahoo.co.jp/sitemap/">Webサービス by Yahoo! JAPAN</a></span>\n' +
    "<!-- End Yahoo! JAPAN Web Services Attribution Snippet -->";

  var DAY = 24 * 60 * 60 * 1000;
  var EVENTS_SHOWN = 15;
  var LEVEL_CLASS = { "在庫あり": "ok", "残りわずか": "low", "在庫切れ": "out" };
  var KIND_CLASS = { "在庫切れ": "kind-out", "残りわずか": "kind-low", "入荷": "kind-in", "在庫回復": "kind-in" };

  var state = { products: [], filter: "all", period: 30, charts: [], now: 0 };

  function parseCsv(text) {
    var rows = [];
    var row = [];
    var field = "";
    var quoted = false;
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
  function toCount(text) { return text === "" ? null : Number(text); }

  function shortDateTime(text) {
    var p = text.split(/[- :]/);
    return Number(p[1]) + "/" + Number(p[2]) + " " + p[3] + ":" + p[4];
  }

  function shortDate(ms) {
    var d = new Date(ms + 9 * 60 * 60 * 1000);
    return (d.getUTCMonth() + 1) + "/" + d.getUTCDate();
  }

  function groupByProduct(records) {
    var map = {};
    var order = [];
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
      return { id: id, name: latest.name, history: history, latest: latest, since: since };
    });
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function isSafeUrl(url) { return /^https:\/\//.test(url); }

  // 表示期間の中での、状態ごとの区間を作る
  function segments(product, start, end) {
    var result = [];
    product.history.forEach(function (row, i) {
      var next = product.history[i + 1];
      var from = Math.max(row.time, start);
      var to = Math.min(next ? next.time : end, end);
      if (to <= from) return;
      var last = result[result.length - 1];
      if (last && last.level === row.level) { last.to = to; }
      else { result.push({ level: row.level, from: from, to: to }); }
    });
    return result;
  }

  function hours(ms) {
    var h = Math.round(ms / 3600000);
    return h >= 48 ? Math.round(h / 24) + "日" : h + "時間";
  }

  function buildCard(product, start, end) {
    var latest = product.latest;
    var card = el("article", "card level-" + LEVEL_CLASS[latest.level]);
    card.dataset.id = product.id;

    var head = el("div", "card-head");
    head.appendChild(el("h2", "", product.name));
    head.appendChild(el("span", "badge badge-" + (LEVEL_CLASS[latest.level] === "ok" ? "in" : LEVEL_CLASS[latest.level]), latest.level));
    card.appendChild(head);

    var priceRow = el("div", "price-row");
    if (latest.quantity !== null) {
      var count = el("span", "price", "残り " + latest.quantity.toLocaleString("ja-JP"));
      count.appendChild(el("small", "", "個"));
      priceRow.appendChild(count);
    } else {
      priceRow.appendChild(el("span", "price", latest.level));
    }
    priceRow.appendChild(el("span", "since", shortDateTime(product.since.at) + " から" + latest.level));
    card.appendChild(priceRow);

    var segs = segments(product, start, end);
    var outTime = segs.filter(function (s) { return s.level === "在庫切れ"; })
      .reduce(function (sum, s) { return sum + (s.to - s.from); }, 0);
    var facts = el("ul", "facts");
    if (latest.shop) facts.appendChild(el("li", "", "店舗 " + latest.shop));
    facts.appendChild(el("li", "", "期間内の在庫切れ " + (outTime ? "計 " + hours(outTime) : "なし")));
    if (latest.quantity === null) facts.appendChild(el("li", "", "在庫数は非公開"));
    card.appendChild(facts);

    var label = el("div", "timeline-label");
    label.appendChild(el("span", "", shortDate(start)));
    label.appendChild(el("span", "", "状態の移り変わり"));
    label.appendChild(el("span", "", shortDate(end)));
    card.appendChild(label);

    var bar = el("div", "timeline");
    bar.setAttribute("role", "img");
    bar.setAttribute("aria-label", "状態の移り変わり。" + segs.map(function (s) {
      return shortDate(s.from) + "から" + s.level;
    }).join("、"));
    var covered = segs.length ? segs[0].from : end;
    if (covered > start) {
      var blank = el("span", "");
      blank.style.flex = String(covered - start);
      bar.appendChild(blank);
    }
    segs.forEach(function (s) {
      var part = el("span", "seg-" + LEVEL_CLASS[s.level]);
      part.style.flex = String(s.to - s.from);
      part.title = shortDate(s.from) + " から " + s.level;
      bar.appendChild(part);
    });
    card.appendChild(bar);

    var points = chartPoints(product, start, end);
    var canvas = null;
    if (points.length) {
      var box = el("div", "chart-box");
      canvas = document.createElement("canvas");
      canvas.setAttribute("role", "img");
      canvas.setAttribute("aria-label", product.name + " の在庫数の推移。現在は残り " + latest.quantity + "個。");
      box.appendChild(canvas);
      card.appendChild(box);
    }

    if (isSafeUrl(latest.url)) {
      var link = el("a", "card-link", "店舗の商品ページを開く");
      link.href = latest.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      card.appendChild(link);
    }
    // デモ用のボタン(在庫数が分かる商品だけ)。画面の中だけで在庫を動かし、通知の見本を出す
    if (latest.quantity !== null) {
      var actions = el("div", "demo-actions");
      var sell = el("button", "demo-button", "1個売れたことにする");
      sell.type = "button";
      sell.disabled = latest.quantity === 0;
      sell.addEventListener("click", function () { demoChange(product, -1); });
      var restock = el("button", "demo-button", "20個入荷したことにする");
      restock.type = "button";
      restock.addEventListener("click", function () { demoChange(product, 20); });
      actions.appendChild(sell);
      actions.appendChild(restock);
      card.appendChild(actions);
    }
    return { card: card, canvas: canvas, points: points };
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

  function drawChart(canvas, points, start, end) {
    if (!window.Chart || !canvas) return null;
    var css = getComputedStyle(document.documentElement);
    var accent = css.getPropertyValue("--accent").trim();
    var muted = css.getPropertyValue("--muted").trim();
    var line = css.getPropertyValue("--line").trim();

    return new Chart(canvas, {
      type: "line",
      data: {
        datasets: [{
          data: points,
          stepped: true,
          borderColor: accent,
          backgroundColor: accent + "22",
          fill: true,
          borderWidth: 2,
          pointRadius: 0,
          pointHoverRadius: 4,
          pointBackgroundColor: accent
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        parsing: false,
        interaction: { mode: "nearest", axis: "x", intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: {
            displayColors: false,
            callbacks: {
              title: function (items) {
                var p = items[0].raw;
                return p.at ? shortDateTime(p.at) : "最後の確認時点";
              },
              label: function (item) { return "残り " + item.raw.y.toLocaleString("ja-JP") + "個"; }
            }
          }
        },
        scales: {
          x: {
            type: "linear",
            min: start,
            max: end,
            grid: { display: false },
            border: { color: line },
            ticks: {
              color: muted,
              maxRotation: 0,
              font: { size: 11 },
              stepSize: state.period > 7 ? 5 * DAY : DAY,
              callback: function (v) { return shortDate(v); }
            }
          },
          y: {
            beginAtZero: true,
            grace: "10%",
            grid: { color: line },
            border: { display: false },
            ticks: {
              color: muted,
              maxTicksLimit: 5,
              precision: 0,
              font: { size: 11 },
              callback: function (v) { return v + "個"; }
            }
          }
        }
      }
    });
  }

  var DEMO_LOW_STOCK = 5; // デモでの「残りわずか」の基準
  var DEMO_MARKS = { "在庫切れ": "✕", "入荷": "○", "残りわずか": "△", "在庫回復": "↑" };

  // 商品ごとの「残りわずか」の基準は、これまでの記録から読み取る(記録になければ初期値を使う)
  function thresholdOf(product) {
    var seen = product.history.filter(function (row) { return row.level === "残りわずか" && row.quantity !== null; })
      .map(function (row) { return row.quantity; });
    return seen.length ? Math.max.apply(null, seen) : DEMO_LOW_STOCK;
  }

  function levelFor(quantity, threshold) {
    return quantity === 0 ? "在庫切れ" : quantity <= threshold ? "残りわずか" : "在庫あり";
  }

  function pad2(n) { return ("0" + n).slice(-2); }

  function stamp(ms) {
    var d = new Date(ms + 9 * 60 * 60 * 1000);
    return d.getUTCFullYear() + "-" + pad2(d.getUTCMonth() + 1) + "-" + pad2(d.getUTCDate()) +
      " " + pad2(d.getUTCHours()) + ":" + pad2(d.getUTCMinutes());
  }

  // デモ:在庫を動かして、次の見回りで見つかった、という状況を画面の中で再現する
  function demoChange(product, delta) {
    var before = product.latest;
    var quantity = Math.max(before.quantity + delta, 0);
    var level = levelFor(quantity, thresholdOf(product));
    state.now += 3 * 60 * 60 * 1000;
    var row = {
      at: stamp(state.now), time: state.now, id: product.id, name: product.name,
      level: level, quantity: quantity, shop: before.shop, url: before.url
    };
    product.history.push(row);
    product.latest = row;
    if (level !== before.level) product.since = row;

    var kind = null;
    if (level !== before.level) {
      kind = level === "在庫切れ" ? "在庫切れ" : before.level === "在庫切れ" ? "入荷"
        : level === "残りわずか" ? "残りわずか" : "在庫回復";
    }
    renderSummary(state.meta);
    render();
    document.dispatchEvent(new CustomEvent("stock:changed", { detail: {
      id: product.id,
      kind: kind,
      text: kind
        ? DEMO_MARKS[kind] + " " + kind + " " + product.name +
          (kind === "在庫切れ" ? "(前回 残り" + before.quantity + "個)" : ":残り" + quantity + "個(前回 残り" + before.quantity + "個)")
        : ""
    } }));
  }

  function matchesFilter(product) {
    if (state.filter === "out") return product.latest.level === "在庫切れ";
    if (state.filter === "low") return product.latest.level === "残りわずか";
    return true;
  }

  function render() {
    state.charts.forEach(function (c) { if (c) c.destroy(); });
    state.charts = [];
    var end = state.now;
    var start = end - state.period * DAY;
    var container = document.getElementById("cards");
    container.textContent = "";
    var shown = state.products.filter(matchesFilter);
    shown.forEach(function (product) {
      var built = buildCard(product, start, end);
      container.appendChild(built.card);
      state.charts.push(drawChart(built.canvas, built.points, start, end));
    });
    document.getElementById("empty").hidden = shown.length > 0;
  }

  function countText(text) { return text === "" ? "–" : Number(text).toLocaleString("ja-JP") + "個"; }

  function renderEvents(events) {
    var body = document.getElementById("events-body");
    var recent = events.slice().sort(function (a, b) { return a["日時"] < b["日時"] ? 1 : -1; }).slice(0, EVENTS_SHOWN);
    recent.forEach(function (event) {
      var tr = document.createElement("tr");
      tr.appendChild(el("td", "when", shortDateTime(event["日時"])));
      tr.appendChild(el("td", "kind " + (KIND_CLASS[event["出来事"]] || ""), event["出来事"]));
      tr.appendChild(el("td", "", event["商品名"]));
      tr.appendChild(el("td", "", countText(event["前の在庫数"]) + " → " + countText(event["今の在庫数"])));
      body.appendChild(tr);
    });
    document.getElementById("events-empty").hidden = recent.length > 0;
    document.querySelector(".table-wrap").hidden = recent.length === 0;
  }

  function setTile(id, count) {
    var node = document.getElementById(id);
    node.textContent = String(count);
    node.appendChild(el("small", "", "件"));
  }

  function countLevel(level) {
    return state.products.filter(function (p) { return p.latest.level === level; }).length;
  }

  function renderSummary(meta) {
    state.meta = meta;
    setTile("tile-total", state.products.length);
    setTile("tile-out", countLevel("在庫切れ"));
    setTile("tile-low", countLevel("残りわずか"));
    document.getElementById("updated").textContent = meta.updated_at ? "最終確認 " + meta.updated_at : "";
    document.getElementById("sample-banner").hidden = meta.mode !== "sample";
    if (meta.failed && meta.failed.length) {
      var banner = document.getElementById("failure-banner");
      banner.textContent = "前回の確認で " + meta.failed.length + "件の商品を確認できませんでした:" +
        meta.failed.map(function (f) { return f.name; }).join("、");
      banner.hidden = false;
    }
    if (meta.mode === "yahoo") {
      document.getElementById("credit").innerHTML = YAHOO_CREDIT;
    }
  }

  function bindControls() {
    document.querySelectorAll(".chip[data-filter]").forEach(function (chip) {
      chip.addEventListener("click", function () {
        state.filter = chip.dataset.filter;
        document.querySelectorAll(".chip[data-filter]").forEach(function (other) {
          other.setAttribute("aria-pressed", String(other === chip));
        });
        render();
      });
    });
    document.getElementById("period").addEventListener("change", function (event) {
      state.period = Number(event.target.value);
      render();
    });
    window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", render);
  }

  function fetchText(path) {
    return fetch(path, { cache: "no-cache" }).then(function (r) {
      if (r.status === 404) return "";
      if (!r.ok) throw new Error(path + ": " + r.status);
      return r.text();
    });
  }

  Promise.all([
    fetchText("data/history.csv"),
    fetchText("data/events.csv"),
    fetch("data/meta.json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : {}; })
  ]).then(function (results) {
    var meta = results[2];
    var rank = { "在庫切れ": 0, "残りわずか": 1, "在庫あり": 2 };
    state.products = groupByProduct(toObjects(results[0])).sort(function (a, b) {
      return rank[a.latest.level] - rank[b.latest.level];
    });
    if (!state.products.length) {
      document.getElementById("updated").textContent = "";
      document.getElementById("no-data").hidden = false;
      document.querySelectorAll(".tiles, .controls, .key, .events").forEach(function (node) { node.hidden = true; });
      return;
    }
    // 帯とグラフの右端は「最後に確認した時刻」にそろえる
    var lastRow = Math.max.apply(null, state.products.map(function (p) { return p.latest.time; }));
    state.now = meta.updated_at ? Math.max(toTime(meta.updated_at), lastRow) : lastRow;
    renderSummary(meta);
    renderEvents(toObjects(results[1]));
    bindControls();
    render();
    document.dispatchEvent(new CustomEvent("app:ready"));
  }).catch(function (error) {
    console.error(error);
    document.getElementById("updated").textContent = "";
    document.getElementById("load-error").hidden = false;
  });
})();
