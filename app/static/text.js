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
  // ---- rasmli subtitr (Blu-ray, DVD): list = [boshi, oxiri, x, y, eni, bo'yi, faylning qayeridan, hajmi] ----
  var pics = null, GROUP = 40;
  function lump(k) {                                         // k-guruhdagi rasmlar bitta so'rovda olinadi
    var p = pics, L = p.data.list, first = L[k * GROUP], last = L[Math.min(L.length, (k + 1) * GROUP) - 1];
    if (!first || p.got[k]) return;
    p.got[k] = tr("on the way");
    fetch(p.url, { headers: { Range: "bytes=" + first[6] + "-" + (last[6] + last[7] - 1) } }).then(function (r) { if (!r.ok) throw r; return r.arrayBuffer().then(function (b) { return { b: b, from: r.status === 206 ? first[6] : 0 }; }); })
      .then(function (x) {
        if (pics !== p) return;
        p.got[k] = x; shown = "";
        Object.keys(p.got).forEach(function (o) { if (Math.abs(o - k) > 2) delete p.got[o]; });
        draw();
      }).catch(function () { setTimeout(function () { if (pics === p) delete p.got[k]; }, 4000); });
  }
  function drawPics() {
    var t = video.currentTime, L = pics.data.list, now = [], next = L.length, sign;
    for (var i = 0; i < L.length; i++) { if (L[i][0] > t) { next = i; break; } if (t < L[i][1]) now.push(i); }
    now.forEach(function (i) { lump(Math.floor(i / GROUP)); });
    if (next < L.length && L[next][0] - t < 60) lump(Math.floor(next / GROUP));
    if (next + 6 < L.length) lump(Math.floor((next + 6) / GROUP));
    now = now.filter(function (i) { return (pics.got[Math.floor(i / GROUP)] || {}).b; });
    sign = "r" + now.join();
    if (sign === shown) return;
    shown = sign;
    Array.prototype.forEach.call(out.querySelectorAll("img"), function (m) { URL.revokeObjectURL(m.src); });
    out.textContent = "";
    now.forEach(function (i) {
      var x = L[i], g = pics.got[Math.floor(i / GROUP)], d = document.createElement("div"), m = document.createElement("img");
      m.alt = ""; m.src = URL.createObjectURL(new Blob([new Uint8Array(g.b, x[6] - g.from, x[7])], { type: "image/png" }));
      seat(m, d, x, pics.data.size); d.appendChild(m); out.appendChild(d);
    });
  }
  function seat(m, d, x, size) {
    var v = o.view(), W = box.clientWidth, H = box.clientHeight, sx = v.w / size[0], sy = size[0] > 720 ? sx : v.h / size[1], top = v.y + (v.h - size[1] * sy) / 2;
    var low = x[3] + x[5] / 2 > size[1] / 2, w = x[4] * sx, h = x[5] * sy, z = Math.min(Math.max(1, 330 / v.h), 1.7, W * 0.96 / w);      // kichik oynada harflar o'qiladigan bo'lsin
    var cx = v.x + (x[2] + x[4] / 2) * sx, edge = top + (low ? x[3] + x[5] : x[3]) * sy;
    w *= z; h *= z;
    // Qora hoshiya oynadan chiqarilganda unga yozilgan subtitr tasvir ustiga ko'chadi
    var y = Math.max(H * 0.02, Math.min(H * 0.98 - h, low ? edge - h : edge)), left = Math.max(0, Math.min(W - w, cx - w / 2));
    d.className = low ? "low" : "up"; d.style.cssText = "inset:0";
    m.style.cssText = "position:absolute;left:" + left.toFixed(1) + "px;top:" + y.toFixed(1) + "px;width:" + w.toFixed(1) + "px;height:" + h.toFixed(1) + "px";
  }

  function draw() {
    if (pics) return drawPics();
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
      own = own || video.addTextTrack("subtitles", tr("Subtitles::2"));
      own.mode = "hidden";
      while (own.cues && own.cues.length) own.removeCue(own.cues[0]);
      if (on) cues.forEach(function (c) { var q = new VTTCue(c.a, c.b, c.text); if (c.top) q.line = 0; own.addCue(q); });
      own.mode = on ? "showing" : "disabled";
    } catch (e) { /* bu brauzerda bunday imkoniyat yo'q */ }
  }
  ["webkitbeginfullscreen", "webkitendfullscreen", "webkitpresentationmodechanged"].forEach(function (e) { video.addEventListener(e, function () { setTimeout(lend, 50); }); });
  ["seeking", "seeked", "timeupdate"].forEach(function (e) { video.addEventListener(e, draw); });

  function off() { cues = pics = null; clearInterval(timer); draw(); if (!cues) { shown = ""; out.textContent = ""; } lend(); }
  return {
    // url: /play/subs/… yoki null. Bir xil subtitr qayta so'ralsa (havola yangilangan), ekrandagisi tegilmaydi
    fit: function () { fit(); if (pics) { shown = ""; draw(); } },
    set: function (url, bin) {
      var k = url ? url.split("&t=")[0] : "", left = 2;
      if (k === key) return;
      key = k; off();
      if (!k) return;
      (function load() {
        fetch(url).then(function (r) { if (!r.ok) throw r; return bin ? r.json() : r.text(); }).then(function (t) {
          if (key !== k) return;
          if (bin) pics = { data: t, url: bin, got: {} }; else cues = read(t);
          clearInterval(timer); timer = setInterval(draw, 120); draw(); lend();
        }).catch(function () { if (key === k && left--) setTimeout(function () { if (key === k) load(); }, 3000); else if (key === k) key = ""; });
      })();
    }
  };
};
