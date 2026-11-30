// 画面の演出とデモ:見回りの進行表示と、通知の見本。
// 在庫を動かすボタンは画面の中だけの再現で、ページを閉じると元に戻る。どこにも通信しない。
(function () {
  "use strict";

  var CHECK_MS = 520;
  var TOAST_MS = 6000;
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function toast(title, text, quiet) {
    var box = el("div", "toast" + (quiet ? " is-quiet" : ""));
    box.appendChild(el("strong", "", title));
    box.appendChild(document.createTextNode(text));
    var stack = document.getElementById("toasts");
    stack.appendChild(box);
    while (stack.children.length > 3) stack.removeChild(stack.firstChild);
    setTimeout(function () { if (box.parentNode) box.parentNode.removeChild(box); }, TOAST_MS);
  }

  function patrol() {
    var lamp = document.getElementById("patrol-lamp");
    var text = document.getElementById("patrol-text");
    var button = document.getElementById("patrol-again");
    var cards = Array.prototype.slice.call(document.querySelectorAll("#rows .row"));
    button.disabled = true;
    lamp.className = "patrol-lamp is-on";

    var index = 0;
    (function next() {
      cards.forEach(function (card) { card.classList.remove("is-checking"); });
      if (index === cards.length) {
        lamp.className = "patrol-lamp is-done";
        text.textContent = "見回り完了。" + cards.length + "商品を確認しました";
        button.disabled = false;
        return;
      }
      cards[index].classList.add("is-checking");
      text.textContent = "見回り中 " + (index + 1) + " / " + cards.length + "  " + cards[index].querySelector(".row-title").textContent;
      index += 1;
      setTimeout(next, reduceMotion ? 0 : CHECK_MS);
    })();
  }

  document.addEventListener("app:ready", function () {
    document.getElementById("patrol").hidden = false;
    document.getElementById("patrol-again").addEventListener("click", patrol);
    patrol();
  });

  document.addEventListener("stock:changed", function (event) {
    var card = document.querySelector('#rows .row[data-id="' + event.detail.id + '"]');
    if (card) card.classList.add("is-changed");
    if (event.detail.kind) {
      toast("通知の見本(Slack / Discord に届く内容)", event.detail.text, false);
    } else {
      toast("通知なし", "状態が変わっていないので、通知は送りません。", true);
    }
  });
})();
