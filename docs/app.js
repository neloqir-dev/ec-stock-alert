// 一覧画面:data/ の履歴・出来事・確認の記録を読み込んで表示する。
// 計算と判断は logic.js にあり、ここは表示だけを受け持つ。
(function () {
  "use strict";
  var Logic = window.StockLogic;

  // Yahoo! JAPAN の規定のクレジット表示(改変しないこと)
  var YAHOO_CREDIT =
    "<!-- Begin Yahoo! JAPAN Web Services Attribution Snippet -->\n" +
    '<span style="margin:15px 15px 15px 15px"><a href="https://developer.yahoo.co.jp/sitemap/">Webサービス by Yahoo! JAPAN</a></span>\n' +
    "<!-- End Yahoo! JAPAN Web Services Attribution Snippet -->";

  var DAY = 24 * 60 * 60 * 1000;
  var CHECK_INTERVAL = 3 * 60 * 60 * 1000;
  var EVENTS_SHOWN = 8;
  var LEVEL_CLASS = {};
  LEVEL_CLASS[Logic.OK] = "ok"; LEVEL_CLASS[Logic.LOW] = "low"; LEVEL_CLASS[Logic.OUT] = "out";
  var LEVEL_MARK = {};
  LEVEL_MARK[Logic.OK] = "●"; LEVEL_MARK[Logic.LOW] = "△"; LEVEL_MARK[Logic.OUT] = "✕";
  var KIND_CLASS = { "在庫切れ": "out", "残りわずか": "low", "入荷": "ok", "在庫回復": "ok" };

  var state = {
    products: [], events: [], meta: {},
    filter: "all", query: "", sort: "urgent", period: 30,
    open: null, allEvents: false, now: 0, chart: null
  };

  function $(id) { return document.getElementById(id); }
  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function isSafeUrl(url) { return /^https:\/\//.test(url); }
  function shortDate(ms) {
    var d = new Date(ms + 9 * 60 * 60 * 1000);
    return (d.getUTCMonth() + 1) + "/" + d.getUTCDate();
  }

  // 状態は、色だけでなく、記号と言葉でも伝える
  function levelNode(level) {
    var node = el("span", "level level-" + LEVEL_CLASS[level]);
    node.appendChild(el("span", "level-mark", LEVEL_MARK[level]));
    node.appendChild(document.createTextNode(level));
    return node;
  }

  function quantityNode(product) {
    var node = el("span", "qty");
    if (product.latest.quantity === null) {
      node.appendChild(el("span", "qty-none", "数は非公開"));
      return node;
    }
    node.appendChild(el("b", "", product.latest.quantity.toLocaleString("ja-JP")));
    node.appendChild(document.createTextNode("個"));
    node.appendChild(el("small", "", product.threshold === null ? "基準なし" : "基準 " + product.threshold + "個以下"));
    return node;
  }

  // ---------- 一覧 ----------
  function buildRow(product) {
    var cls = LEVEL_CLASS[product.latest.level];
    var isOpen = state.open === product.id;
    var li = el("li", "row-item is-" + cls + (isOpen ? " is-open" : ""));
    var button = el("button", "row");
    button.type = "button";
    button.dataset.id = product.id;
    button.setAttribute("aria-expanded", String(isOpen));

    var name = el("span", "row-name");
    name.appendChild(el("span", "row-title", product.name));
    name.appendChild(el("span", "row-shop", product.latest.shop));
    button.appendChild(name);
    button.appendChild(levelNode(product.latest.level));
    button.appendChild(quantityNode(product));
    var since = el("span", "since", Logic.shortDateTime(product.since.at));
    since.appendChild(el("small", "", Logic.hours(state.now - product.since.time) + "前から"));
    button.appendChild(since);

    button.addEventListener("click", function () {
      state.open = isOpen ? null : product.id;
      render();
    });
    li.appendChild(button);
    if (isOpen) li.appendChild(buildDetail(product));
    return li;
  }

  function buildDetail(product) {
    var start = state.now - state.period * DAY;
    var box = el("div", "detail");

    var period = el("div", "period");
    period.setAttribute("role", "group");
    period.setAttribute("aria-label", "表示する期間");
    [7, 30].forEach(function (days) {
      var b = el("button", "", days + "日");
      b.type = "button";
      b.setAttribute("aria-pressed", String(state.period === days));
      b.addEventListener("click", function () { state.period = days; render(); });
      period.appendChild(b);
    });
    box.appendChild(period);

    // 状態の移り変わりの帯
    var strip = el("div", "strip");
    var parts = Logic.segments(product, start, state.now);
    var total = state.now - start;
    parts.forEach(function (part) {
      var seg = el("span", "seg seg-" + LEVEL_CLASS[part.level]);
      seg.style.width = ((part.to - part.from) / total * 100) + "%";
      strip.appendChild(seg);
    });
    strip.setAttribute("role", "img");
    strip.setAttribute("aria-label", "この" + state.period + "日間の状態の移り変わり。在庫切れの合計は " +
      Logic.hours(Logic.outTime(product, start, state.now)));
    box.appendChild(strip);
    var ends = el("div", "strip-ends");
    ends.appendChild(el("span", "", shortDate(start)));
    ends.appendChild(el("span", "", "最終確認 " + shortDate(state.now)));
    box.appendChild(ends);

    var facts = el("dl", "facts");
    [
      ["この" + state.period + "日間の在庫切れ", Logic.hours(Logic.outTime(product, start, state.now))],
      ["残りわずかの基準", product.threshold === null ? "決めていません" : product.threshold + "個以下"],
      ["最終確認", Logic.shortDateTime(Logic.stamp(state.now))]
    ].forEach(function (item) {
      var div = el("div");
      div.appendChild(el("dt", "", item[0]));
      div.appendChild(el("dd", "", item[1]));
      facts.appendChild(div);
    });
    box.appendChild(facts);

    var points = Logic.chartPoints(product, start, state.now);
    if (points.length) {
      var chartBox = el("div", "chart-box");
      var canvas = document.createElement("canvas");
      canvas.id = "chart";
      canvas.setAttribute("role", "img");
      canvas.setAttribute("aria-label", product.name + " の在庫数の移り変わり。いまは " + product.latest.quantity + "個。");
      chartBox.appendChild(canvas);
      box.appendChild(chartBox);
      box.appendChild(el("p", "detail-note", "階段の線が在庫数です。点線は「残りわずか」の基準で、線がこの数以下になると通知が届きます。"));
    } else {
      box.appendChild(el("p", "detail-note", "この商品は、店舗が在庫数を公開していません。「在庫あり」か「在庫切れ」かだけを記録しています。"));
    }

    // デモ:在庫を動かす
    var demo = el("div", "demo");
    demo.appendChild(el("p", "demo-title", "在庫を動かしてみる(デモ)"));
    if (product.latest.quantity === null) {
      demo.appendChild(el("p", "detail-note", "在庫数が非公開の商品は、デモでは動かせません。"));
    } else {
      [[-1, "1個売れた"], [-5, "5個売れた"], [20, "20個入荷した"]].forEach(function (item) {
        var b = el("button", "demo-button", item[1]);
        b.type = "button";
        b.addEventListener("click", function () { demoChange(product, item[0]); });
        demo.appendChild(b);
      });
      demo.appendChild(el("p", "detail-note", "次の見回りで見つかった、という状況を画面の中だけで再現します。状態が変わったときだけ、右下に通知の見本が出ます。"));
    }
    box.appendChild(demo);

    if (isSafeUrl(product.latest.url)) {
      var link = el("a", "detail-link", "店舗の商品ページを開く");
      link.href = product.latest.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      box.appendChild(link);
    }
    return box;
  }

  function drawChart(product) {
    if (state.chart) { state.chart.destroy(); state.chart = null; }
    var canvas = $("chart");
    if (!canvas || !window.Chart) return;
    var start = state.now - state.period * DAY;
    var points = Logic.chartPoints(product, start, state.now);
    var css = getComputedStyle(document.documentElement);
    var ink = css.getPropertyValue("--ink").trim();
    var muted = css.getPropertyValue("--muted").trim();
    var line = css.getPropertyValue("--line").trim();
    var low = css.getPropertyValue("--low").trim();
    var datasets = [{
      data: points.map(function (p) { return { x: p.x, y: p.y }; }),
      stepped: true,
      borderColor: ink,
      borderWidth: 2,
      pointRadius: 0,
      pointHoverRadius: 4,
      pointHitRadius: 10
    }];
    if (product.threshold !== null) {
      datasets.push({
        data: [{ x: start, y: product.threshold }, { x: state.now, y: product.threshold }],
        borderColor: low,
        borderWidth: 1.5,
        borderDash: [6, 4],
        pointRadius: 0,
        pointHitRadius: 0
      });
    }
    state.chart = new Chart(canvas, {
      type: "line",
      data: { datasets: datasets },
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
            filter: function (item) { return item.datasetIndex === 0; },
            callbacks: {
              title: function (items) { return items.length ? Logic.shortDateTime(Logic.stamp(items[0].parsed.x)) : ""; },
              label: function (item) { return "残り " + item.parsed.y + "個"; }
            }
          }
        },
        scales: {
          x: {
            type: "linear", min: start, max: state.now,
            grid: { display: false }, border: { color: line },
            ticks: { color: muted, maxTicksLimit: 6, maxRotation: 0, font: { size: 12 }, callback: function (v) { return shortDate(v); } }
          },
          y: {
            beginAtZero: true, grace: "10%",
            grid: { color: line }, border: { display: false },
            ticks: { color: muted, maxTicksLimit: 5, precision: 0, font: { size: 12 } }
          }
        }
      }
    });
  }

  function render() {
    var shown = Logic.sortProducts(Logic.filterProducts(state.products, state.filter, state.query), state.sort);
    var rows = $("rows");
    rows.textContent = "";
    shown.forEach(function (product) { rows.appendChild(buildRow(product)); });
    $("empty").hidden = shown.length > 0;
    var open = shown.filter(function (p) { return p.id === state.open; })[0];
    if (open) drawChart(open);
    else if (state.chart) { state.chart.destroy(); state.chart = null; }
  }

  // ---------- 出来事 ----------
  function renderEvents() {
    var list = $("event-list");
    list.textContent = "";
    var sorted = state.events.slice().sort(function (a, b) { return a["日時"] < b["日時"] ? 1 : -1; });
    (state.allEvents ? sorted.slice(0, 40) : sorted.slice(0, EVENTS_SHOWN)).forEach(function (event) {
      var li = el("li", "event event-" + (KIND_CLASS[event["出来事"]] || "ok") + (event.demo ? " is-demo" : ""));
      li.appendChild(el("time", "event-when", Logic.shortDateTime(event["日時"])));
      var kind = el("span", "event-kind");
      kind.appendChild(el("span", "level-mark", Logic.MARKS[event["出来事"]] || ""));
      kind.appendChild(document.createTextNode(event["出来事"]));
      li.appendChild(kind);
      li.appendChild(el("span", "event-name", event["商品名"]));
      li.appendChild(el("span", "event-change", Logic.changeText(event["前の在庫数"], event["今の在庫数"])));
      list.appendChild(li);
    });
    $("events-empty").hidden = sorted.length > 0;
    var more = $("events-more");
    more.hidden = state.allEvents || sorted.length <= EVENTS_SHOWN;
  }

  // ---------- まとめと操作 ----------
  function renderSummary() {
    var meta = state.meta;
    var counts = Logic.counts(state.products);
    Object.keys(counts).forEach(function (key) { $("count-" + key).textContent = String(counts[key]); });
    $("updated").textContent = meta.updated_at ? "最終確認 " + Logic.shortDateTime(Logic.stamp(state.now)) + "(3時間ごとに確認)" : "";
    $("sample-banner").hidden = meta.mode !== "sample";
    if (meta.failed && meta.failed.length) {
      var banner = $("failure-banner");
      banner.textContent = "前回の確認で " + meta.failed.length + "件の商品を確認できませんでした:" +
        meta.failed.map(function (f) { return f.name; }).join("、");
      banner.hidden = false;
    }
    if (meta.mode === "yahoo") $("credit").innerHTML = YAHOO_CREDIT;
  }

  function demoChange(product, delta) {
    state.now += CHECK_INTERVAL;
    var result = Logic.demoChange(product, delta, state.now);
    if (result.kind) {
      state.events.push({
        "日時": result.at, "商品ID": product.id, "商品名": product.name, "出来事": result.kind,
        "前の在庫数": String(result.before), "今の在庫数": String(result.after), demo: true
      });
    }
    renderSummary();
    renderEvents();
    render();
    document.dispatchEvent(new CustomEvent("stock:changed", { detail: { id: product.id, kind: result.kind, text: result.text } }));
  }

  function bindControls() {
    Array.prototype.forEach.call(document.querySelectorAll(".chip[data-filter]"), function (chip) {
      chip.addEventListener("click", function () {
        state.filter = chip.dataset.filter;
        Array.prototype.forEach.call(document.querySelectorAll(".chip[data-filter]"), function (other) {
          other.setAttribute("aria-pressed", String(other === chip));
        });
        render();
      });
    });
    $("search").addEventListener("input", function (event) { state.query = event.target.value; render(); });
    $("sort").addEventListener("change", function (event) { state.sort = event.target.value; render(); });
    $("events-more").addEventListener("click", function () { state.allEvents = true; renderEvents(); });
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
    state.meta = results[2] || {};
    state.products = Logic.groupByProduct(Logic.toObjects(results[0]), state.meta.thresholds);
    state.events = Logic.toObjects(results[1]);
    if (!state.products.length) {
      $("updated").textContent = "";
      $("no-data").hidden = false;
      return;
    }
    // 帯とグラフの右端は「最後に確認した時刻」にそろえる
    var lastRow = Math.max.apply(null, state.products.map(function (p) { return p.latest.time; }));
    state.now = state.meta.updated_at ? Math.max(Logic.toTime(state.meta.updated_at), lastRow) : lastRow;
    // いちばん急ぐ商品を、最初から開いておく
    var first = Logic.sortProducts(state.products, "urgent")[0];
    if (first && first.latest.level !== Logic.OK) state.open = first.id;

    $("workspace").hidden = false;
    renderSummary();
    renderEvents();
    bindControls();
    render();
    document.dispatchEvent(new CustomEvent("app:ready"));
  }).catch(function (error) {
    console.error(error);
    $("updated").textContent = "";
    $("load-error").hidden = false;
  });
})();
