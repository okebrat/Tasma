/* Subtitr: WebVTT matnini yuklab, tasvir ustida ko'rsatadi. iPhone'ning o'z to'liq ekranida sahifa ko'rinmaydi,
   shuning uchun u yerda xuddi shu matn brauzerning o'z subtitri orqali chiqariladi. */
window.TasmaText = function (o) {
  "use strict";
  var video = o.video, out = o.out, box = o.box, cues = null, key = "", shown = "", own = null, timer = 0;

  function secs(h, m, s, ms) { return (h || 0) * 3600 + m * 60 + +s + ms / 1000; }
  function read(t) {
    var list = [], T = /(?:(\d+):)?(\d\d):(\d\d)\.(\d{3}) --> (?:(\d+):)?(\d\d):(\d\d)\.(\d{3})(.*)\n/;
    t.replace(/\r/g, "").split("\n\n").forEach(function (part) {
      var m = T.exec(part + "\n");
      if (m) list.push({ n: list.length, a: secs(m[1], m[2], m[3], m[4]), b: secs(m[5], m[6], m[7], m[8]), top: / line:0/.test(m[9]), text: part.slice(m.index + m[0].length) });
    });
    return list;
  }
  function plain(s) { return s.replace(/&nbsp;/g, " ").replace(/&(?:lrm|rlm);/g, "").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&"); }
  function words(text) {                                     // faqat <i>, <b>, <u>; qolgani oddiy matn bo'lib chiqadi
    var root = document.createElement("span"), at = root;
    text.split(/(<\/?[ibu]>)/).forEach(function (x) {
      var m = /^<(\/?)([ibu])>$/.exec(x);
      if (!m) at.appendChild(document.createTextNode(plain(x)));
      else if (m[1]) at = at === root ? root : at.parentNode;
      else at = at.appendChild(document.createElement(m[2]));
    });
    return root;
  }
  function draw() {
    var t = video.currentTime, now = cues ? cues.filter(function (c) { return c.a <= t && t < c.b; }) : [], sign = now.map(function (c) { return c.n; }).join();
    if (sign === shown) return;
    shown = sign; out.textContent = "";
    [true, false].forEach(function (top) {
      var list = now.filter(function (c) { return c.top === top; }), d;
      if (!list.length) return;
      d = document.createElement("div"); d.className = top ? "up" : "low";
      list.forEach(function (c) { d.appendChild(document.createElement("p")).appendChild(words(c.text)); });
      out.appendChild(d);
    });
  }
  function fit() { out.style.fontSize = Math.max(14, Math.min(46, Math.min(box.clientHeight, box.clientWidth * 0.62) * 0.052)).toFixed(1) + "px"; }
  addEventListener("resize", fit); fit();

  function away() { return !!video.webkitDisplayingFullscreen || !!video.webkitPresentationMode && video.webkitPresentationMode !== "inline"; }
  function lend() {
    var on = away() && cues;
    if (!on && !own) return;
    try {
      own = own || video.addTextTrack("subtitles", "Subtitr");
      own.mode = "hidden";
      while (own.cues && own.cues.length) own.removeCue(own.cues[0]);
      if (on) cues.forEach(function (c) { var q = new VTTCue(c.a, c.b, c.text); if (c.top) q.line = 0; own.addCue(q); });
      own.mode = on ? "showing" : "disabled";
    } catch (e) { /* bu brauzerda bunday imkoniyat yo'q */ }
  }
  ["webkitbeginfullscreen", "webkitendfullscreen", "webkitpresentationmodechanged"].forEach(function (e) { video.addEventListener(e, function () { setTimeout(lend, 50); }); });
  ["seeking", "seeked", "timeupdate"].forEach(function (e) { video.addEventListener(e, draw); });

  function off() { cues = null; clearInterval(timer); draw(); lend(); }
  return {
    // url: /play/subs/… yoki null. Bir xil subtitr qayta so'ralsa (havola yangilangan), ekrandagisi tegilmaydi
    set: function (url) {
      var k = url ? url.split("&t=")[0] : "", left = 2;
      if (k === key) return;
      key = k; off();
      if (!k) return;
      (function load() {
        fetch(url).then(function (r) { if (!r.ok) throw r; return r.text(); }).then(function (t) {
          if (key !== k) return;
          cues = read(t); clearInterval(timer); timer = setInterval(draw, 120); draw(); lend();
        }).catch(function () { if (key === k && left--) setTimeout(function () { if (key === k) load(); }, 3000); else if (key === k) key = ""; });
      })();
    }
  };
};
