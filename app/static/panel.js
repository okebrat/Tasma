(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var S = null, main = $("main"), sheet = $("sheet"), CHUNK = 8 * 1024 * 1024;

  function el(tag, props) {
    var n = document.createElement(tag), k;
    for (k in props || {}) {
      if (k === "on") for (var e in props.on) n.addEventListener(e, props.on[e]);
      else if (k in n && k !== "style" && k !== "list") n[k] = props[k];
      else n.setAttribute(k, props[k]);
    }
    for (var i = 2; i < arguments.length; i++) [].concat(arguments[i]).forEach(function (c) {
      if (c !== null && c !== undefined && c !== false) n.append(c);
    });
    return n;
  }
  function btn(text, fn, cls, extra) { return el("button", Object.assign({ type: "button", className: cls || "", on: { click: fn } }, extra), text); }
  function toast(t) { $("toast").textContent = t; $("toast").hidden = false; clearTimeout(toast.t); toast.t = setTimeout(function () { $("toast").hidden = true; }, 4200); (sheet.open ? sheet : document.body).append($("toast")); }

  function api(method, url, data, ms) {                        // ms: shuncha vaqtda javob kelmasa, aloqa yo'q deb hisoblanadi
    var cut = ms && window.AbortController ? new AbortController() : null, watch = cut && setTimeout(function () { cut.abort(); }, ms);
    return fetch(url, { method: method, signal: cut ? cut.signal : undefined, headers: { "X-Panel": "1", "Content-Type": data instanceof Blob ? data.type : "application/json" }, body: data instanceof Blob ? data : data ? JSON.stringify(data) : undefined })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (d) {
          clearTimeout(watch);
          if (r.status < 500) link.alive = Date.now();
          if (r.status === 401) { location.reload(); throw new Error("Panelga qaytadan kiring."); }
          if (!r.ok) throw Object.assign(new Error(d.error || "Server javob bermadi (" + r.status + ")."), { code: r.status, tight: !!d.tight });
          return d;
        });
      }, function () { clearTimeout(watch); throw new Error("Server bilan aloqa yo‘q. Internetni tekshiring."); });
  }

  // ---- aloqa holati -------------------------------------------------------------------------
  // Aloqa uzilsa, ekranda oxirgi olingan raqamlar qoladi. Ular eski ekani va soati aytiladi, chiziqlar kulrang bo'ladi
  var link = { down: "", at: 0, alive: Date.now(), miss: 0 };
  function clock(t) {
    var d = new Date(t), two = function (x) { return (x < 10 ? "0" : "") + x; };
    return (d.toDateString() === new Date().toDateString() ? "" : two(d.getDate()) + "." + two(d.getMonth() + 1) + " kuni ") + "soat " + two(d.getHours()) + ":" + two(d.getMinutes());
  }
  function stale() { return link.down && link.at ? " (" + clock(link.at) + " dagi holat)" : ""; }
  function linked() { link.at = link.alive = Date.now(); link.miss = 0; if (link.down) { setLink(""); toast("Aloqa tiklandi"); } }
  function unlinked(e) {
    var off = navigator.onLine === false;
    if (e.code && e.code < 500 || upd.busy && !off) return;     // yangilanish paytida panel bir necha soniya javob bermasligi odatiy hol
    link.miss++;
    if (!off && S && (link.miss < 2 || Date.now() - link.alive < 5000)) return;       // bitta so'rov o'tmasa, hali uzilish emas
    setLink(off ? "off" : e.code ? "server" : "net");
  }
  function setLink(kind) {
    if (link.down === kind) return;
    link.down = kind;
    var box = $("link") || el("div", { id: "link" });
    box.setAttribute("role", "status"); box.hidden = !kind;
    box.replaceChildren(el("b", {}, { off: "Internet yo‘q. ", net: "Server bilan aloqa yo‘q. ", server: "Server javob bermayapti. " }[kind] || ""),
      (link.at ? "Ekranda " + clock(link.at) + " dagi holat turibdi. " : "") + (kind === "off" ? "Serverdagi ishlar to‘xtamaydi, internet qaytsa, bu yer o‘zi yangilanadi." : "Aloqa tiklansa, o‘zi yangilanadi."));
    document.body.classList.toggle("stale", !!kind);
    placeLink(box);
    if (S) { draw(); freshSheet(); }
  }
  function placeLink(box) {                                   // ochiq oyna sahifani yopib turadi, xabar uning ichiga ko'chadi
    box = box || $("link");
    if (!box) return;
    sheet.open ? sheet.prepend(box) : document.body.append(box);
    document.documentElement.style.setProperty("--linkh", (box.hidden ? 0 : box.offsetHeight) + "px");
  }
  addEventListener("resize", function () { if (link.down) placeLink(); });
  function act(p, done) { return p.then(function (d) { if (done) toast(done); return load().then(function () { return d; }); }).catch(function (e) { toast(e.message); throw e; }); }
  var quiet = function () {};

  function num(x, d) { return x.toFixed(d).replace(".", ","); }
  function speed(b) {
    return b >= 1e9 ? num(b / 1e9, 2).replace(/,?0+$/, "") + " Gbit/s" : b >= 1e7 ? Math.round(b / 1e6) + " Mbit/s" : b >= 1e5 ? num(b / 1e6, 1) + " Mbit/s" : Math.round(b / 1e3) + " Kbit/s";
  }
  function size(b) { return b >= 1099511627776 ? num(b / 1099511627776, 2) + " TB" : b >= 1073741824 ? (b / 1073741824).toFixed(1).replace(".", ",") + " GB" : Math.max(1, Math.round(b / 1048576)) + " MB"; }
  function percent(p) { return p < 0.1 ? num(Math.floor(p * 1000) / 10, 1) + "%" : Math.floor(p * 100) + "%"; }       // uzoq ishda 1% ham ancha vaqt: boshida o'ndan biri ham ko'rinadi
  function span(s) {
    s = Math.round(s || 0); var h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60;
    return h ? h + " soat" + (m ? " " + m + " daqiqa" : "") : m ? m + " daqiqa" : s + " soniya";
  }
  function copy(text) {
    var ok = function () { toast("Nusxalandi"); };
    if (navigator.clipboard && isSecureContext) return navigator.clipboard.writeText(text).then(ok, function () { old(); });
    old();
    function old() { var t = el("textarea", { value: text }); (sheet.open ? sheet : document.body).append(t); t.select(); document.execCommand("copy"); t.remove(); ok(); }
  }
  var vids = {}, homes = {};                                  // video va u turgan serial id bo'yicha: ro'yxat katta bo'lsa ham tez
  function byId(list, id) { return S && list === S.videos ? vids[id] : list.filter(function (x) { return x.id === id; })[0]; }

  // ---- yuklash ------------------------------------------------------------------
  var ups = [], busy = false, lock = null, ACCEPT = $("pick").accept;
  function addFiles(files, series, replace, paused) {
    if (replace || paused) dropUps(replace || paused.id);
    [].forEach.call(files, function (f) { ups.push({ file: f, series: series, replace: replace, id: paused && paused.id, resume: paused && paused.id, sent: paused ? paused.received : 0, state: "wait" }); });
    pump(); redraw();
  }
  function redraw() { draw(); freshSheet(); }
  // Shu video uchun ketayotgan yuklash: o'zi ham, o'rniga yuklanayotgan fayl ham
  function upOf(id) { return ups.filter(function (u) { return u.id === id || u.replace === id; })[0]; }
  function dropUps(id) { ups = ups.filter(function (u) { if (u.id !== id && u.replace !== id) return true; u.gone = true; u.state = "stop"; }); }
  async function pump() {
    if (busy) return;
    busy = true;
    await awake();
    var u;
    while ((u = ups.filter(function (x) { return x.state === "wait"; })[0])) {
      u.state = "send";
      try { await send(u); u.state = "done"; ups = ups.filter(function (x) { return x !== u; }); }
      catch (e) {
        if (e.lost || e.other) {                               // fayl endi o'qilmaydi yoki boshqa oynada yuklanyapti: yozuv serverdagi holatiga qaytadi
          ups = ups.filter(function (x) { return x !== u; });
          if (e.lost || e.differs) dropFile(u.id);
          if (e.differs && !u.auto) { if (confirm(e.message + " Boshidan yuklansinmi?")) addFiles([u.file], null, u.replace || u.id); }
          else if (!u.auto) toast(e.message);
        } else if (!u.gone) { u.state = "fail"; u.error = e.message; u.net = !e.code; if (e.code === 404) u.id = u.resume = undefined; }      // serverdan o'chirilgan: keyingisi boshidan
      }
      redraw();
      await load().catch(quiet);                               // internet yo'q bo'lsa ham navbat qotib qolmasin
    }
    busy = false;
    if (lock) { lock.release().catch(quiet); lock = null; }
  }
  async function awake() { try { lock = navigator.wakeLock && await navigator.wakeLock.request("screen"); } catch (e) {} }
  // Internet qaytganda yoki panelga qaytilganda uzilgan yuklash o'zi davom etadi. Ekranni yoniq tutish ruxsati ham sahifadan chiqqanda yo'qoladi, qayta olinadi
  function comeback() {
    if (document.hidden) return;
    var n = 0;
    ups.forEach(function (u) { if (u.state === "fail" && u.net) { u.state = "wait"; n++; } });
    if (n) { pump(); redraw(); } else if (busy) awake();
    if (link.down || Date.now() - link.at > 3000) load().catch(quiet);          // qaytilganda eski raqamlar darhol yangilanadi
  }
  addEventListener("online", comeback);
  addEventListener("offline", function () { unlinked({}); later(); ups.forEach(function (u) { if (u.state === "send" && u.x) u.x.abort(); }); });
  document.addEventListener("visibilitychange", comeback);
  async function send(u) {
    var ask = { filename: u.file.name, size: u.file.size, series_id: u.series, replace: u.replace, resume: u.resume, compare: true };
    function begin() {
      return api("POST", "/api/videos", ask).catch(function (e) {
        if (!e.tight || ask.anyway) throw e;                   // faylning o'zi sig'adi, tayyorlashga joy yetmasligi mumkin
        if (!confirm(e.message + " Baribir yuklansinmi?")) throw Object.assign(new Error("Yuklanmadi: diskda joy kam."), { other: true });
        ask.anyway = true; return begin();
      });
    }
    var r = await begin();
    if (r.samples && r.samples.length && !await alike(u.file, r.samples)) {
      if (u.resume) throw Object.assign(new Error("“" + u.file.name + "” boshqa fayl: hajmi bir xil, lekin ichi yarmida qolgan yuklashnikiga mos kelmadi."), { differs: true, other: true });
      ask.fresh = true; r = await begin();                     // nomi va hajmi tasodifan bir xil: alohida yangi yuklash
    }
    var at = r.received;
    if (r.note) toast(r.note);
    if (u.gone) throw new Error("To‘xtatildi");
    u.id = r.id;
    // Bitta faylni ikki oyna birdaniga yuklamasin
    if (!navigator.locks) return pour(u, at);
    return navigator.locks.request("tasma-" + u.id, { ifAvailable: true }, function (own) {
      if (!own) throw Object.assign(new Error("Bu fayl panelning boshqa oynasida yuklanyapti."), { other: true });
      return pour(u, at);
    });
  }
  // Serverdagi yarim faylning bir necha joyidan olingan namunalar shu fayldagi bilan bir xilmi
  async function alike(file, samples) {
    for (var i = 0; i < samples.length; i++) {
      var want = atob(samples[i][1]), have;
      try { have = new Uint8Array(await file.slice(samples[i][0], samples[i][0] + want.length).arrayBuffer()); } catch (e) { throw lostFile(); }
      if (have.length !== want.length) return false;
      for (var k = 0; k < want.length; k++) if (have[k] !== want.charCodeAt(k)) return false;
    }
    return true;
  }
  async function pour(u, at) {
    var tries = 0;
    if (!await legible(u, at)) throw lostFile();
    u.t0 = Date.now(); u.from = at;
    load().catch(quiet);
    setTimeout(function () { if (ups.indexOf(u) >= 0) keepFile(u); }, 3000);
    while (at < u.file.size) {
      if (u.state === "stop") throw new Error("To‘xtatildi");
      try {
        at = await put(u, at);
        tries = 0;
      } catch (e) {
        if (e.received !== undefined) { at = e.received; continue; }
        if (e.final || ++tries > 60) throw e;          // internet uzilsa, 5 daqiqagacha kutadi
        if (!await legible(u, at)) throw lostFile();
        u.wait = true; redraw();
        await new Promise(function (ok) { setTimeout(ok, 5000); });
      }
    }
  }
  // Bo'lak hajmi internet tezligiga moslanadi (taxminan 10 soniyalik): sekin aloqada ham oxiriga yetadi, uzilganda kam qismi qayta yuklanadi
  var PART = 524288;
  function flows(u) { if (u.wait) { u.wait = false; redraw(); } }                      // aloqa tiklandi
  function put(u, at) {
    return new Promise(function (ok, no) {
      var x = u.x = new XMLHttpRequest(), part = Math.min(u.part || 4 * PART, u.file.size - at), t0 = Date.now(), watch;
      function stall(ms) { clearTimeout(watch); watch = setTimeout(function () { x.abort(); }, ms); }       // osilib qolgan so'rov kutib o'tirilmaydi
      x.open("PUT", "/api/videos/" + u.id + "/data?offset=" + at);
      x.setRequestHeader("X-Panel", "1");
      x.upload.onprogress = function (e) { if (e.loaded) { flows(u); link.alive = Date.now(); } u.sent = at + e.loaded; meter(u); stall(40000); };
      x.upload.onload = function () { stall(120000); };
      x.onload = function () {
        clearTimeout(watch);
        var d = {}; try { d = JSON.parse(x.responseText); } catch (e) {}
        flows(u);
        if (x.status === 200) {
          if (part >= PART) u.part = Math.round(Math.max(PART, Math.min(CHUNK, part / Math.max(Date.now() - t0, 1) * 10000)));
          return ok(d.received);
        }
        var err = new Error(d.error || "Server javob bermadi (" + x.status + ")");
        err.code = x.status;
        if (x.status === 409) err.received = d.received;
        err.final = x.status === 401 || x.status === 404 || x.status === 400;
        if (x.status === 404) err.message = "Yuklash bekor qilindi";
        no(err);
      };
      x.onerror = x.onabort = function () { clearTimeout(watch); u.part = Math.max(PART, Math.round(part / 2)); no(new Error("Internet uzildi")); };
      stall(40000);
      x.send(u.file.slice(at, at + part));
    });
  }
  function meter(u, now) {
    // Bitta yuklash bir necha joyda ko'rinadi: ro'yxatda ham, ochiq oynada ham. Sahifadan ketganlari tashlab yuboriladi
    u.views = (u.views || []).filter(function (w) { return w.bar.isConnected || Date.now() - w.at < 5000; });
    if (!u.t0 || !now && !u.views.length) return;
    var p = u.sent / u.file.size, sec = (Date.now() - u.t0) / 1000, sp = (u.sent - u.from) / Math.max(sec, 1);
    var t = Math.floor(p * 100) + "%, " + size(sp) + "/s" + (sec > 5 && sp > 0 ? ", " + span((u.file.size - u.sent) / sp) + " qoldi" : "");
    u.views.forEach(function (w) { w.bar.style.width = p * 100 + "%"; w.text.textContent = w.before + t; });
  }
  // Yuklash foizi va chizig'i: [matn, chiziq]. before – foizdan oldingi so'zlar
  function upLine(u, before) {
    var w = { bar: el("i"), text: el("span", { className: "small mute" }, before ? before.replace(/: $/, "") : "Yuklanyapti"), before: before || "", at: Date.now() };
    (u.views = u.views || []).push(w);
    if (u.state === "send") meter(u, true);
    return [w.text, el("div", { className: "lane up" }, w.bar)];
  }
  // ---- yuklanayotgan faylning vaqtinchalik nusxasi -------------------------------------------
  // Sahifa yopilsa yoki yangilansa, brauzer tanlangan faylni unutadi. Nusxasi shu qurilmaning o'zida (IndexedDB) tursa, yuklash so'ramasdan davom etadi.
  // Yuklab bo'lingach yoki bekor qilingach o'chiriladi
  var shelf = {}, shelfDb = null, KEEP_MAX = 4 * 1073741824;
  function shelfDo(mode, fn) {
    shelfDb = shelfDb || new Promise(function (ok, no) {
      var r = indexedDB.open("tasma", 1);
      r.onupgradeneeded = function () { r.result.createObjectStore("files", { keyPath: "id" }); };
      r.onsuccess = function () { ok(r.result); };
      r.onerror = function () { no(r.error); };
    });
    return shelfDb.then(function (db) {
      return new Promise(function (ok, no) {
        var t = db.transaction("files", mode), q = fn(t.objectStore("files"));
        t.oncomplete = function () { ok(q.result); };
        t.onerror = t.onabort = function () { no(t.error); };
      });
    });
  }
  async function keepFile(u) {
    if (shelf[u.id] || u.file.size <= CHUNK || u.file.size > KEEP_MAX) return;
    try {
      var room = await navigator.storage.estimate(), one = { id: u.id, file: u.file, name: u.file.name, series: u.series, replace: u.replace };
      if (room.quota - room.usage < u.file.size * 2) return;    // qurilmada joy kam: nusxasiz davom etadi
      await shelfDo("readwrite", function (s) { return s.put(one); });
      shelf[one.id] = one;
      if (ups.indexOf(u) < 0) sweepShelf();
    } catch (e) {}                                             // yashirin rejim yoki eski brauzer: avvalgidek ishlaydi
  }
  function dropFile(id) { delete shelf[id]; if (shelfDb) shelfDo("readwrite", function (s) { return s.delete(id); }).catch(quiet); }
  function halfway(id) {                                       // serverda yarmida turgan yuklash: { n: yozuvi, v: ro'yxatdagi video }
    for (var i = 0; i < S.videos.length; i++) { var v = S.videos[i], n = v.id === id ? v : v.swap && v.swap.id === id ? v.swap : null; if (n) return n.status === "uploading" ? { n: n, v: v } : null; }
    return null;
  }
  function sweepShelf() { Object.keys(shelf).forEach(function (id) { if (!halfway(id) && !ups.some(function (u) { return u.id === id; })) dropFile(id); }); }
  function takeShelf() {                                       // panel ochilganda bir marta
    if (!window.indexedDB || !navigator.storage) return;
    shelfDo("readonly", function (s) { return s.getAll(); }).then(function (all) {
      var n = 0;
      all.forEach(function (one) {
        var x = halfway(one.id);
        if (!x || !one.file || one.file.size !== x.n.size) return dropFile(one.id);
        if (!one.file.name) one.file = new File([one.file], one.name);
        shelf[one.id] = one;
        if (one.hold || upOf(one.id)) return;
        ups.push({ file: one.file, series: one.series, replace: one.replace, id: one.id, resume: one.id, sent: x.n.received, state: "wait", auto: true }); n++;
      });
      if (!all.length) return;
      if (n) toast(n > 1 ? n + " ta yuklash qolgan joyidan davom etyapti" : "Yuklash qolgan joyidan davom etyapti");
      pump(); redraw();
    }).catch(quiet);
  }
  // Telefon tanlangan faylning o'zini o'chirib yuborgan bo'lishi mumkin: "internet uzildi" deb kutib o'tirmaydi
  function legible(u, at) { return u.file.slice(at, at + 1).arrayBuffer().then(function (b) { return b.byteLength > 0 || at >= u.file.size; }, function () { return false; }); }
  function lostFile() { return Object.assign(new Error("Brauzer bu faylni endi o‘qiy olmayapti. Uni qaytadan tanlang, qolgan joyidan davom etadi."), { lost: true }); }
  addEventListener("beforeunload", function (e) { if (ups.some(function (u) { return /send|wait/.test(u.state) && !shelf[u.id]; })) { e.preventDefault(); e.returnValue = ""; } });
  function choose(series, replace, one) {                     // tugma ochiq oynada bo'lsa, fayl maydoni ham shu oynada turadi
    var i = el("input", { type: "file", hidden: true, multiple: !replace && !one, accept: ACCEPT, on: { change: function () { if (this.files.length) one ? one(this.files[0]) : addFiles(this.files, series, replace); this.remove(); } } });
    (sheet.open ? sheet : document.body).append(i); i.click();
  }

  function upBits(u) {
    var line = upLine(u);
    return [u.state === "fail" ? el("span", { className: "small err" }, u.error)
        : u.wait ? el("span", { className: "small err" }, "Internet uzildi. O‘zi qayta ulanadi.")
        : u.state === "wait" ? el("span", { className: "small mute" }, "Yuklash navbatida, " + size(u.file.size)) : line[0],
      u.state === "fail" ? el("div", { className: "btns" }, btn("Davom ettirish", function () { u.state = "wait"; pump(); redraw(); }),
        btn("Ro‘yxatdan olish", function () {
          u.gone = true; ups = ups.filter(function (x) { return x !== u; });
          var one = shelf[u.id]; if (one) { one.hold = true; shelfDo("readwrite", function (s) { return s.put(one); }).catch(quiet); }       // o'zi qayta boshlanmasin, tugma bilan davom etadi
          redraw(); })) : line[1]];
  }
  function upRow(u) { return el("div", { className: "item" }, el("div", { className: "pic" }), el("b", {}, u.file.name), upBits(u)); }

  // ---- faylni almashtirish: yangisi tayyor bo'lguncha eskisi ko'rinadi ----------------
  function swapping(v) { var u = upOf(v.id); return v.swap || u && u.replace ? { u: u && u.replace ? u : null, n: v.swap } : null; }
  // Ro'yxatdagi satr uchun: [matn, chiziq]
  function swapLine(v) {
    var x = swapping(v), say = "Yangi fayl: ", t;
    if (!x) return null;
    if (!x.u) {
      t = status(x.n).textContent;
      return [el("span", { className: "small " + (/error|uploading/.test(x.n.status) ? "err" : "mute") }, /error|uploading/.test(x.n.status) || x.n.error ? say + t : "Yangi fayl " + t.charAt(0).toLowerCase() + t.slice(1)), laneOf(x.n)];
    }
    if (x.u.state === "send" && !x.u.wait) return upLine(x.u, "Yangi fayl yuklanyapti: ");
    var bad = x.u.state === "fail" || x.u.wait;
    return [el("span", { className: "small " + (bad ? "err" : "mute") }, say + (x.u.wait ? "internet uzildi, o‘zi qayta ulanadi" : bad ? x.u.error : "yuklash navbatida, " + size(x.u.file.size))), null];
  }
  // Faylning yo'li: yuklanadi, tayyorlanadi, ochiladi (yoki eskisining o'rniga o'tadi). Qaysi bosqichda turgani bir qarashda ko'rinadi.
  // n – serverdagi yozuv, u – shu brauzerdan ketayotgan yuklash
  function steps(n, u, swap) {
    var lost = n && n.status === "error" && !n.has_source, first = !!u || lost || /uploading|fetching/.test(n.status), bad = !first && n.status === "error", run = !first && n.status === "processing";
    function step(kind) { return el("li", { className: kind, "aria-current": kind === "now" ? "step" : null }, [].concat.apply([], [].slice.call(arguments, 1))); }
    function short() { var s = status(n); s.textContent = s.textContent.replace(/^Yuklandi, t/, "T"); return s; }
    return el("ol", { className: "steps" },
      first ? step(lost || n && n.status === "uploading" && !u || u && u.state === "fail" ? "bad" : "now", u ? upBits(u) : [status(n), laneOf(n)])
        : step("done", el("span", { className: "small" }, "Fayl serverga to‘liq yuklandi, " + size(n.size))),
      first ? step("next", el("span", { className: "small mute" }, "Tayyorlash")) : step(bad ? "bad" : "now", short(), laneOf(n),
        run ? el("span", { className: "small mute" }, (n.why ? n.why + " Shuning uchun boshidan oxirigacha qayta kodlanyapti, bu uzoq davom etadi. " : "")
          + "Bu ish serverda ketyapti: sahifani yopsangiz ham, internetingiz uzilsa ham to‘xtamaydi.") : null),
      step("next", el("span", { className: "small mute" }, swap ? "Tayyor bo‘lgach, eskisining o‘rniga o‘zi o‘tadi" : "Tayyor bo‘lgach, video o‘zi ochiladi")));
  }
  function stateBits(v) {
    var x = swapping(v), out = v.status === "ready" || x && !v.playable ? [] : v.playable ? [status(v), laneOf(v)].filter(Boolean) : [steps(v, upOf(v.id), false)];
    if (canStop(v)) out.push(el("div", { className: "btns" }, stopBtn(v)));
    if (!x && pausedOf(v)) out.push(el("div", { className: "btns" }, resumeBtn(v)));
    if (x) out.push(el("div", { className: "swap" }, el("b", {}, "Yangi fayl: " + (x.u ? x.u.file.name : x.n.filename)), steps(x.n, x.u, true),
      v.playable ? el("span", { className: "small mute" }, "U tayyor bo‘lguncha eski video ko‘rsatiladi.") : null,
      el("div", { className: "btns" }, resumeBtn(v),
        !x.u && canStop(x.n) ? stopBtn(x.n) : null,
        !x.u && x.n.status === "error" && (x.n.has_source || x.n.refetch) ? btn("Qayta urinish", function () { act(api("POST", "/api/videos/" + x.n.id + "/retry"), "Navbatga qo‘yildi").catch(quiet); }) : null,
        x.u ? x.u.state === "fail" && btn("Boshqa fayl", function () { replaceSheet(v); }) : /uploading|error/.test(x.n.status) && btn("Boshqa fayl", function () { replaceSheet(v); }),
        btn("Almashtirishni bekor qilish", function () {
          var gone = x.n ? x.n.id : x.u && x.u.id;
          dropUps(v.id);
          act(gone ? api("DELETE", "/api/videos/" + gone) : Promise.resolve(), "Bekor qilindi").catch(quiet);
        }, "danger"))));
    return out;
  }
  // Asl fayli serverda bo'lsa, qayta tayyorlash mumkin; tayyor bo'lguncha eski nusxa ko'rsatilaveradi
  // Yarmida to'xtab qolgan yuklash (sahifa yopilgan yoki telefon uxlagan): brauzer faylni unutadi, uni yana ko'rsatish kerak
  function pausedOf(v) { var n = v.swap || v; return n.status === "uploading" && !upOf(v.id) ? n : null; }
  function resumeBtn(v) {
    var n = pausedOf(v), home = seriesOf(v.id), kept = n && shelf[n.id];
    function go(f) { addFiles([f], home && home.id, v.swap && v.id, n); }
    if (kept) return btn("Davom ettirish", function () { delete kept.hold; go(kept.file); }, "main");
    return n && btn("Faylni tanlab davom ettirish", function () {
      choose(null, null, function (f) {
        if (f.size === n.size) go(f);
        else if (confirm("Bu boshqa fayl: hajmi " + size(f.size) + ", yarmida qolgani esa " + size(n.size) + " edi. “" + f.name + "” boshidan yuklansinmi?")) addFiles([f], null, v.id);
      });
    }, "main");
  }
  function canRedo(v) { return v.redo && !v.refetch && (v.status === "ready" || v.status === "error") && !swapping(v); }
  function redo(v) { return api("POST", "/api/videos/" + v.id + "/retry"); }
  // Navbatdagi yoki ketayotgan ishni to'xtatish
  function canStop(v) { return /queued|processing|fetching/.test(v.status) && !swapping(v); }
  function halt(v) { return api("POST", "/api/videos/" + v.id + "/stop"); }
  function stopBtn(v) {
    return btn("To‘xtatish", function () {
      if (confirm(v.playable ? "To‘xtatilsinmi? Video hozirgi holicha ko‘rsatilaveradi." : v.status === "fetching" ? "Yuklash to‘xtatilsinmi? Keyin qolgan joyidan davom ettirish mumkin." : "Tayyorlash to‘xtatilsinmi? Keyin boshidan tayyorlanadi."))
        act(halt(v), "To‘xtatildi").catch(quiet);
    }, "danger");
  }
  function replaceSheet(v) {
    show("Faylni almashtirish", [el("section", {},
      el("p", {}, "“" + v.title + "” o‘rniga to‘g‘ri faylni tanlang."),
      el("p", { className: "mute" }, "Havola, nom, rasm, statistika va serialdagi o‘rni o‘zgarmaydi. " + (v.playable ? "Yangi fayl tayyor bo‘lguncha tomoshabinlar eski videoni ko‘radi." : "")),
      el("div", { className: "btns" }, btn("Fayl tanlash", function () { openVideo(v.id); choose(null, v.id); }, "main"),
        btn("Havoladan", function () { linkSheet(null, v.id); }), btn("Serverdan", function () { importSheet(null, v.id); }), btn("Orqaga", function () { openVideo(v.id); })))]);
  }

  // ---- videolar -----------------------------------------------------------------
  function tracks(v) {
    return el("div", { className: "tracks" },
      el("div", { className: "v" }, v.levels.map(function (q) { return el("i", {}, q + "p" + (v.fps >= 59 ? Math.round(v.fps) : "")); })),
      v.audio.length ? el("div", { className: "a" }, v.audio.filter(function (a) { return !a.hidden; }).map(function (a) { return el("i", {}, a.name + (a.wide ? " 7.1" : a.ch === 6 ? " 5.1" : "")); })) : null);
  }
  function status(v) {
    if (v.status === "ready") return el("span", { className: "small mute" }, span(v.duration) + ", " + size(v.hls_size + (v.has_source ? v.size : 0)));
    if (v.status === "error") return el("span", { className: "small err" }, v.error);
    if (v.status === "queued") return el("span", { className: "small mute" }, v.partial ? "Ochiq, qo‘shimcha sifatlar navbatda" : v.playable ? "Qayta tayyorlash navbatida" : "Yuklandi, tayyorlash navbatida");
    if (v.status === "fetching") return el("span", { className: "small " + (v.error ? "err" : "mute") }, v.error || (!v.received ? "Havoladan yuklash navbatida: " + v.host
      : "Serverga yuklanyapti: " + (v.size ? Math.floor(v.received / v.size * 100) + "%, " + size(v.received) + " / " + size(v.size) : size(v.received)) + (stale() || (v.eta ? ", taxminan " + span(v.eta) + " qoldi" : ""))));
    if (v.status === "uploading") return el("span", { className: "small err" }, "Yuklash " + Math.floor(v.received / v.size * 100) + "% da to‘xtagan. " + (shelf[v.id] ? "Qolgan joyidan davom ettirish mumkin." : "Shu faylni yana tanlang, qolgan joyidan davom etadi."));
    return el("span", { className: "small mute" }, (v.partial ? "Ochiq, qo‘shimcha sifatlar tayyorlanyapti" : v.playable ? "Qayta tayyorlanyapti" : "Yuklandi, tayyorlanyapti") + (v.tries > 1 ? " (" + v.tries + "-urinish)" : "") + ": " + (v.progress ? percent(v.progress) : "fayl tekshirilyapti") + (stale() || (v.eta ? ", taxminan " + span(v.eta) + " qoldi" : "")));
  }
  function laneOf(v) {                                        // ketayotgan ishning yurib turadigan chizig'i
    var get = v.status === "fetching", bar = el("i");
    if (!get && v.status !== "processing") return null;
    bar.style.width = (get ? v.size ? v.received / v.size : 0 : v.progress) * 100 + "%";
    return el("div", { className: "lane" + (get ? " up" : "") }, bar);
  }
  // Boshqa serverga ko'chirish holati: ro'yxatlarda videoning o'z yonida
  function movingLines(v) {
    return v.moving.map(function (k) {
      var bar = el("i"); bar.style.width = k.progress * 100 + "%";
      return el("div", { className: "moving" }, el("span", { className: "small " + (k.state === "error" ? "err" : "mute") }, k.name + (k.state === "copy" ? "’ga ko‘chirilyapti: " + Math.floor(k.progress * 100) + "%"
        : k.state === "error" ? "’ga ko‘chmadi: " + k.error : "’ga ko‘chirish navbatida")), k.state === "copy" ? el("div", { className: "lane thin" }, bar) : null);
    });
  }
  function row(v, file) {
    var pic = el("div", { className: "pic" });
    if (v.poster) pic.style.backgroundImage = "url('" + v.poster + "')";
    var sw = swapLine(v);
    return el("button", { type: "button", className: "item", on: { click: function () { openVideo(v.id); } } },
      pic, el("b", {}, v.title, file ? el("small", { className: "mute why" }, file) : null), sw ? sw[0] : status(v),
      el("div", {}, sw ? sw[1] : laneOf(v), v.playable && [tracks(v)].concat(movingLines(v), liveLine(v.id))));
  }
  // ---- qidiruv, saralash va holat bo'yicha ajratish -------------------------------------------
  // Yozuvdagi farqlar xalaqit bermaydi: "Bo‘ri", "bori", "Бўри" bitta; nuqta, chiziqcha va katta-kichik harf ham
  var CYR = { а: "a", б: "b", в: "v", г: "g", д: "d", е: "e", ё: "yo", ж: "j", з: "z", и: "i", й: "y", к: "k", л: "l", м: "m", н: "n", о: "o", п: "p", р: "r", с: "s", т: "t", у: "u", ф: "f", х: "h", ц: "ts",
    ч: "ch", ш: "sh", щ: "sh", ъ: "", ы: "i", ь: "", э: "e", ю: "yu", я: "ya", ў: "o", қ: "q", ғ: "g", ҳ: "h", і: "i" }, plains = new Map();
  function plain(t) {
    var out = plains.get(t);
    if (out !== undefined) return out;
    out = String(t).normalize("NFC").toLowerCase().replace(/[а-яёўқғҳі]/g, function (x) { return CYR[x]; }).normalize("NFD")
      .replace(/[\u0300-\u036f'`´‘’ʻʼ]/g, "").replace(/ı/g, "i").replace(/zh/g, "j").replace(/kh|x/g, "h").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
    if (plains.size > 20000) plains.clear();
    plains.set(t, out);
    return out;
  }
  function forms(t) { t = String(t); return /ё/i.test(t) ? [plain(t), plain(t.replace(/ё/gi, "е"))] : [plain(t)]; }       // ruschada "ё" ko'pincha "е" deb yoziladi
  // Hamma so'zlar bo'lishi kerak, tartibi muhim emas. Qisqa raqam boshqa raqamning ichidan topilmaydi: "3" yozilsa 13 yoki 2013 chiqmaydi
  function seek(q) {
    var want = forms(q).map(function (f) { return f.split(" ").filter(Boolean).map(function (w) { return /^\d{1,3}$/.test(w) ? new RegExp("(^|\\D)0*" + w) : w; }); });
    return function (text) {
      var hay = forms(text).join(" "), tight = hay.replace(/ /g, "");
      return want.some(function (ws) { return ws.every(function (w) { return w.test ? w.test(hay) : hay.indexOf(w) >= 0 || w.length > 3 && tight.indexOf(w) >= 0; }); });
    };
  }
  // "bo‘ri 2-fasl 5-qism", "s02e05", "bo‘ri 5" → { s: fasl, e: qism, rest: qolgan so'zlar }
  function asked(q) {
    var o = { s: null, e: null }, t = " " + plain(q) + " ";
    function take(re, f) { t = t.replace(re, function () { f(arguments); return " "; }); }
    take(/ s(\d{1,2}) ?e(\d{1,4}) /, function (m) { o.s = +m[1]; o.e = +m[2]; });
    take(/ (\d{1,2}) ?(?:fasl|sezon|season) /, function (m) { o.s = +m[1]; });
    take(/ (\d{1,4}) ?(?:qism|seriya|epizod|episode) /, function (m) { o.e = +m[1]; });
    if (o.s === null && o.e === null) take(/ (\d{1,3}) $/, function (m) { o.e = +m[1]; });
    o.rest = t.trim();
    return o;
  }
  function epText(e) { var v = byId(S.videos, e.video_id) || {}; return e.title + " " + (v.title || "") + " " + (v.filename || ""); }
  function inSeries(s, q) {                                  // null – topilmadi, [] – nomi mos, [qismlar] – ichidagi qismlari mos
    if (seek(q)(s.title)) return [];
    var a = asked(q), hits = a.s === null && a.e === null || a.rest && !seek(a.rest)(s.title) ? []
      : s.episodes.filter(function (e) { return (a.s === null || e.season === a.s) && (a.e === null || e.episode === a.e); });
    if (!hits.length) hits = s.episodes.filter(function (e) { return seek(q)(epText(e)); });
    return hits.length ? hits : null;
  }
  function videoFits(q) { var m = seek(q); return function (v) { return m(v.title + " " + v.filename); }; }

  var STEP = 40, find = { q: "", state: "", n: STEP, keep: false };
  var SORTS = { videolar: [["new", "Yangilari"], ["old", "Eskilari"], ["name", "Nomi"], ["views", "Ko‘p ko‘rilgani"], ["size", "Katta hajmlisi"]],
    seriallar: [["new", "Yangilangani"], ["name", "Nomi"], ["views", "Ko‘p ko‘rilgani"], ["count", "Ko‘p qismlisi"]] };
  function sortOf(page) { var k = ""; try { k = localStorage.getItem("saralash-" + page); } catch (e) {} return SORTS[page].some(function (x) { return x[0] === k; }) ? k : "new"; }
  function views(id) { return T && T.views[id] || 0; }
  function byName(a, b) { return a.title.localeCompare(b.title, "uz", { numeric: true, sensitivity: "base" }); }
  function kindOf(v) { var u = upOf(v.id), x = v.swap || v; return u ? u.state === "fail" ? "bad" : "work" : /error|uploading/.test(x.status) ? "bad" : x.status === "ready" ? "" : "work"; }
  function seriesKinds(s) {
    var k = {};
    s.episodes.forEach(function (e) { var v = byId(S.videos, e.video_id); if (v) k[kindOf(v)] = 1; });
    ups.forEach(function (u) { if (u.series === s.id) k[u.state === "fail" ? "bad" : "work"] = 1; });
    return k;
  }
  // Tozalash tugmasi bor qidiruv maydoni
  function seekBox(label, value, go, id) {
    var i = el("input", { type: "search", value: value || "", placeholder: label, "aria-label": label, autocomplete: "off", spellcheck: false, enterKeyHint: "search", on: {
        input: function () { x.hidden = !this.value; go(this.value); }, keydown: function (e) { if (e.key === "Enter") { e.preventDefault(); this.blur(); } } } }),
      x = btn("×", function () { i.value = ""; x.hidden = true; go(""); i.focus(); }, "", { "aria-label": "Tozalash", hidden: !value });
    if (id) i.id = id;
    return el("div", { className: "seek" }, i, x);
  }
  function finder(page, label) {
    var pick = el("select", { "aria-label": "Tartib", on: { change: function () { try { localStorage.setItem("saralash-" + page, this.value); } catch (e) {} find.n = STEP; this.blur(); relist(); } } },
      SORTS[page].map(function (x) { return el("option", { value: x[0] }, x[1]); }));
    pick.value = sortOf(page);
    return el("div", { className: "find" }, seekBox(label, find.q, function (q) { find.q = q; find.n = STEP; relist(true); }, "find"), pick);
  }
  function clearFind() { find.q = find.state = ""; find.n = STEP; draw(true); }
  var LISTS = { videolar: foundVideos, seriallar: foundSeries };
  function relist(typed) {
    var box = $("found"), page = box && box.dataset.page;
    if (!box) return;
    box.replaceChildren.apply(box, LISTS[page]().filter(Boolean));
    paintLive();
    // Yozilganda natijalar boshidan ko'rinadi. Telefonda maydon ekran tepasiga chiqadi: klaviatura natijalarni yopib qo'ymasin
    box.style.minHeight = find.q && innerWidth < 820 ? "85vh" : "";
    if (typed && find.q) { var y = box.getBoundingClientRect().top - 66; if (y < 0 || innerWidth < 820) scrollBy(0, y); }
  }
  // Holat tugmalari, topilganlar soni, ro'yxatning o'zi va "Yana ko'rsatish"
  function listing(page, all, kinds, list, draw1, other, first) {
    var n = { "": all.length, work: 0, bad: 0 }, on = !!(find.q.trim() || find.state), word = page === "videolar" ? "video" : "serial";
    all.forEach(function (x) { var k = kinds(x); if (k.work) n.work++; if (k.bad) n.bad++; });
    var chips = n.work || n.bad || find.state ? el("div", { className: "chips", role: "group", "aria-label": "Holati" }, [["", "Hammasi"], ["work", "Jarayonda"], ["bad", "Xato"]].map(function (c) {
      return c[0] && !n[c[0]] && find.state !== c[0] ? null : btn(c[1] + " " + n[c[0]], function () { find.state = c[0]; find.n = STEP; relist(); }, "", { "aria-pressed": String(find.state === c[0]) }); })) : null;
    var left = list.length - find.n, q = find.q.trim();
    return [chips, on && (list.length || first.length) ? el("p", { className: "small mute", role: "status" }, "Topildi: " + (list.length + first.length) + " ta") : null,
      list.length || first.length ? el("div", { className: "rows" }, first, list.slice(0, find.n).map(draw1)) : on ? el("div", { className: "none", role: "status" },
        el("p", {}, q ? "“" + q + "” bo‘yicha " + word + " topilmadi." : find.state === "bad" ? "Xato " + word + " yo‘q." : "Hozir jarayonda " + word + " yo‘q."), btn("Hammasini ko‘rsatish", clearFind)) : null,
      left > 0 ? el("div", { className: "btns more" }, btn("Yana ko‘rsatish (" + left + " ta qoldi)", function () { find.n += STEP; relist(); })) : null,
      q && other ? el("p", { className: "small" }, el("a", { href: page === "videolar" ? "#seriallar" : "#videolar", on: { click: function () { find.keep = true; } } },
        (page === "videolar" ? "Seriallar" : "Videolar") + " bo‘limida ham topildi: " + other + " ta")) : null];
  }
  function singles() { return S.videos.filter(function (v) { return !seriesOf(v.id) && !(v.status === "uploading" && upOf(v.id)); }); }
  function foundVideos() {
    var all = singles(), q = find.q.trim(), fits = videoFits(q), m = seek(q), how = sortOf("videolar");
    var own = ups.filter(function (u) { return !u.series && !u.replace && (!q || m(u.file.name)) && (!find.state || find.state === (u.state === "fail" ? "bad" : "work")); });
    var list = all.filter(function (v) { return (!find.state || kindOf(v) === find.state) && (!q || fits(v)); });
    if (how === "old") list.reverse(); else if (how === "name") list.sort(byName);
    else if (how === "views") list.sort(function (a, b) { return views(b.id) - views(a.id); });
    else if (how === "size") list.sort(function (a, b) { return b.hls_size + (b.has_source ? b.size : 0) - a.hls_size - (a.has_source ? a.size : 0); });
    // Nomi yozilgan so'zdan boshlanadiganlari oldinda, faqat fayl nomi mos kelganlari oxirida
    if (q) { var p = plain(q), rank = function (v) { var t = plain(v.title); return t.indexOf(p) === 0 ? 0 : m(v.title) ? 1 : 2; }; list = list.map(function (v) { return [rank(v), v]; }).sort(function (a, b) { return a[0] - b[0]; }).map(function (x) { return x[1]; }); }
    return listing("videolar", all, function (v) { var k = {}; k[kindOf(v)] = 1; return k; }, list, function (v) { return row(v, q && !m(v.title) ? v.filename : ""); },
      q ? S.series.filter(function (s) { return inSeries(s, q); }).length : 0, own.map(upRow));
  }
  function foundSeries() {
    var q = find.q.trim(), how = sortOf("seriallar"), hits = {}, fresh = {};
    var list = S.series.filter(function (s) { if (q) { hits[s.id] = inSeries(s, q); if (!hits[s.id]) return false; } return !find.state || seriesKinds(s)[find.state]; });
    if (how === "name") list.sort(byName); else if (how === "views") list.sort(function (a, b) { return views("s:" + b.id) - views("s:" + a.id); });
    else if (how === "count") list.sort(function (a, b) { return b.episodes.length - a.episodes.length; });
    else {                                                     // oxirgi qismi qachon qo'shilgan bo'lsa, shunga qarab
      list.forEach(function (s) { fresh[s.id] = s.episodes.reduce(function (m, e) { return Math.max(m, (byId(S.videos, e.video_id) || {}).created || 0); }, s.created || 0); });
      list.sort(function (a, b) { return fresh[b.id] - fresh[a.id]; });
    }
    if (q) list = list.filter(function (s) { return !hits[s.id].length; }).concat(list.filter(function (s) { return hits[s.id].length; }));
    return listing("seriallar", S.series, seriesKinds, list, function (s) { return seriesRow(s, hits[s.id] || [], q); }, q ? singles().filter(videoFits(q)).length : 0, []);
  }
  addEventListener("keydown", function (e) {                  // kompyuterda "/" qidiruvga olib boradi
    if (e.key === "/" && $("find") && !sheet.open && !/INPUT|TEXTAREA|SELECT/.test((document.activeElement || {}).tagName)) { e.preventDefault(); $("find").focus(); $("find").select(); }
  });
  // Uzun tanlov ro'yxati uchun: qidiruv va ko'rinib turganlarini birdaniga belgilash
  function sifter(rows, many, value) {
    var none = el("p", { className: "small mute", hidden: true }, "Topilmadi."), all = btn("Hammasini belgilash", function () {
      var on = !seen().every(function (r) { return r.node.querySelector("input").checked; });
      seen().forEach(function (r) { var i = r.node.querySelector("input"); if (i.checked !== on) { i.checked = on; i.dispatchEvent(new Event("change")); } });
      name();
    });
    function seen() { return rows.filter(function (r) { return !r.node.hidden; }); }
    function name() { var s = seen(); all.textContent = s.length && s.every(function (r) { return r.node.querySelector("input").checked; }) ? "Belgilarni olib tashlash" : s.length < rows.length ? "Topilganlarni belgilash (" + s.length + ")" : "Hammasini belgilash"; all.disabled = !s.length; }
    function go(q) { var m = seek(q); rows.forEach(function (r) { r.node.hidden = !!q.trim() && !m(r.text); }); none.hidden = seen().length > 0; if (many) name(); }
    if (many) rows.forEach(function (r) { r.node.addEventListener("change", name); });
    if (value) go(value);
    return [rows.length > 8 || value ? seekBox("Qidirish", value, go) : null, many && rows.length > 1 ? el("div", { className: "btns" }, all) : null, none];
  }

  // Tayyor videolarning diskda qolgan asl fayllari
  function spare() { return S.videos.filter(function (v) { return v.has_source && v.status === "ready" && !v.partial && !v.swap && v.looked && !v.lost.length; }); }
  // Asl faylda bor, tayyor nusxaga o'tmagan narsalar
  function lost(v) {
    var pics = v.lost.filter(function (x) { return x !== "hevc"; });
    return (pics.length ? ["rasmli subtitr (" + pics.join(", ") + ")"] : []).concat(v.lost.indexOf("hevc") >= 0 ? ["H.265 asl tasvir"] : []);
  }
  function spareNote(always) {
    var list = spare(), sum = list.reduce(function (a, v) { return a + v.size; }, 0);
    if (!list.length || !always && (S.settings.keep_source || sum < 1073741824)) return null;
    return el("div", { className: "spare" }, el("p", { className: "small mute" }, list.length + " ta tayyor videoning asl fayli diskda turibdi: " + size(sum) + "."),
      el("div", { className: "btns" }, btn("Asl fayllarni tozalash", function () {
        if (!confirm(list.length + " ta asl fayl o‘chirilsinmi? " + size(sum) + " joy bo‘shaydi. Videolar ishlayveradi, pastroq sifatlarni keyin ham qo‘shsa bo‘ladi. Boshidan qayta tayyorlash uchun esa faylni qaytadan yuklash kerak bo‘ladi.")) return;
        act(api("POST", "/api/sources/clean")).then(function (d) { toast(size(d.freed) + " joy bo‘shadi"); draw(true); }).catch(quiet);
      })));
  }

  function pageVideos() {
    var own = ups.filter(function (u) { return !u.series && !u.replace; }), parts = Object.keys(homes).length, list = singles();
    var stuck = list.filter(isStuck);
    return [el("div", { className: "top" }, el("h1", {}, "Videolar"),
        el("div", {}, btn("Serverdan", openImport), btn("Havoladan", function () { linkSheet(null); }), btn("Video yuklash", function () { choose(); }, "main"))),
      parts ? el("p", { className: "small mute" }, "Serial qismlari ", el("a", { href: "#seriallar" }, "Seriallar"), " bo‘limida turadi: " + parts + " ta.") : null,
      stuck.length ? el("div", { className: "btns stuck" }, btn("Xato bilan to‘xtaganlarni o‘chirish (" + stuck.length + ")", function () { cleanSheet(stuck); }, "danger")) : null,
      spareNote(false),
      !list.length && !own.length
        ? el("div", { className: "empty" }, el("h2", {}, parts ? "Alohida video yo‘q" : "Birinchi videoni yuklang"),
            el("p", { className: "mute" }, "MP4, MKV, AVI, MOV, TS va boshqa formatlar bo‘ladi. Sifatlar va ovoz tillari o‘zi ajratiladi."))
        : null,
      list.length + own.length > 1 ? finder("videolar", "Video qidirish") : null,
      list.length || own.length ? el("div", { id: "found", "data-page": "videolar" }, foundVideos()) : null];
  }

  var sheetSync = null;                                       // ochiq serial oynasini yangilab turadigan funksiya
  // Oynalar izma-iz: serial → qism → fayl almashtirish. "Orqaga" tugmasi ham, telefon yoki brauzernikisi ham bitta oldingisiga qaytaradi.
  // me: { id, again: shu oynani qayta ochish, up: iz bo'lmasa ham qaytiladigan joy, root: undan oldingi iz unutiladi }
  var trail = [];
  function prior() {
    for (var i = trail.length - 2; i >= 0; i--) if (trail[i].again) return trail[i];
    return trail.length ? trail[trail.length - 1].up : null;
  }
  function goBack() {
    var to = prior(), y = to && to.y || 0;
    if (!to) return false;
    to.again(); if (y) sheet.scrollTop = y;
    return true;
  }
  function show(title, nodes, me) {
    me = Object.assign({ id: title, y: 0 }, me);
    if (!sheet.open) trail = []; else if (trail.length) trail[trail.length - 1].y = sheet.scrollTop;
    var at = trail.findIndex(function (x) { return x.id === me.id; });
    trail = (at >= 0 ? trail.slice(0, at) : me.root ? [] : trail).concat(me);
    sheetSync = null; delete sheet.dataset.video; delete sheet.dataset.node;
    var to = prior();
    $("sheetbody").replaceChildren(el("div", { className: "bar" }, to && btn("‹ Orqaga", goBack, "goback", { title: to.title ? "“" + to.title + "”ga qaytish" : "" }), el("h2", {}, title), btn("Yopish", function () { sheet.close(); })));
    $("sheetbody").append.apply($("sheetbody"), nodes.filter(Boolean));
    if (!sheet.open) { sheet.showModal(); placeLink(); history.pushState({ sheet: 1 }, ""); }
    sheet.scrollTop = 0;
  }
  if (history.state && history.state.sheet) history.replaceState(null, "");      // sahifa yangilangan, oyna esa yopiq
  addEventListener("popstate", function () {
    if (!sheet.open || history.state && history.state.sheet) return;
    if (goBack()) history.pushState({ sheet: 1 }, ""); else sheet.close();
  });
  sheet.addEventListener("close", function () { trail = []; if (history.state && history.state.sheet) history.back(); $("sheetbody").replaceChildren(); document.body.append($("toast")); placeLink(); draw(); });
  sheet.addEventListener("click", function (e) { if (e.target === sheet) sheet.close(); });

  function codeBox(title, text, hint) {
    return el("section", {}, el("h2", {}, title), hint && el("p", { className: "small mute" }, hint),
      el("textarea", { readOnly: true, rows: text.length > 90 ? 4 : 2, value: text, "aria-label": title, on: { focus: function () { this.select(); } } }),
      el("div", { className: "btns" }, btn("Nusxalash", function () { copy(text); }, "main")));
  }
  function publicUrl(path) { return (S.server.video_https ? "https://" + S.server.video : location.origin) + path; }
  function frame(path) {
    return '<iframe src="' + publicUrl(path) + '" style="width:100%;aspect-ratio:16/9;border:0" referrerpolicy="no-referrer-when-downgrade" allow="autoplay; fullscreen; picture-in-picture; encrypted-media"></iframe>';
  }
  function titleForm(val, save) {
    var i = el("input", { value: val, maxLength: 200, "aria-label": "Nomi" });
    return el("form", { className: "inline", on: { submit: function (e) { e.preventDefault(); act(save(i.value), "Saqlandi").catch(quiet); } } }, i, el("button", {}, "Saqlash"));
  }

  function openVideo(id) {
    var v = byId(S.videos, id);
    if (!v) return;
    var ready = v.status === "ready", play = v.playable, up = v.status === "uploading", home = seriesOf(id), add = el("select", { "aria-label": "Serial" }, S.series.map(function (s) { return el("option", { value: s.id }, s.title); }));
    function back() { home ? openSeries(home.id) : sheet.close(); }
    function beside(d) {                                    // shu serialdagi qo'shni qism
      var list = home.episodes, x = list[list.findIndex(function (e) { return e.video_id === id; }) + d];
      return x ? function () { openVideo(x.video_id); } : null;
    }
    var ep = home && home.episodes.filter(function (e) { return e.video_id === id; })[0], bits = stateBits(v);
    show(v.title, [
      play && el("iframe", { src: "/v/" + id, allow: "autoplay; fullscreen", title: v.title }),
      home ? el("div", { className: "btns home" }, btn("‹", beside(-1), "", { disabled: !beside(-1), "aria-label": "Oldingi qism" }), el("span", { className: "small" }, ep.season + "-fasl, " + ep.episode + "-qism"), btn("›", beside(1), "", { disabled: !beside(1), "aria-label": "Keyingi qism" }),
        sheet.open && trail.length && trail[0].id !== "s:" + home.id && trail[0].id !== "e:" + home.id ? btn("“" + home.title + "” seriali", function () { openSeries(home.id); }) : null) : null,
      el("section", { id: "vstate", hidden: !bits.length }, bits),
      play && el("section", {}, el("h2", {}, "Statistika"), figures(id), charts(id)),
      up ? null : codeBox("Saytga qo‘yish kodi", frame("/v/" + id), (play ? "" : "Kodni hozirdan qo‘yishingiz mumkin: video tayyor bo‘lgach, o‘zi ochiladi. ") + (embedHint() || "")),
      el("section", {}, el("h2", {}, "Nomi"), titleForm(v.title, function (t) { return api("PATCH", "/api/videos/" + id, { title: t }); })),
      home || !S.series.length ? null : el("section", {}, el("h2", {}, "Serialga qo‘shish"), el("div", { className: "inline" }, add, btn("Qo‘shish", function () {
        act(api("POST", "/api/series/" + add.value + "/add", { videos: [id] }), "Serialga qo‘shildi").then(function (r) { if (r.note) toast(r.note); openSeries(add.value); }).catch(quiet); }))),
      v.poster ? coverEditor(v) : null,
      play ? frameEditor(v) : null,
      levelEditor(v.swap || v),
      ready && v.audio.length ? audioEditor(v) : null,
      play ? subsEditor(v) : null,
      play ? introEditor(v, home) : null,
      up ? null : el("section", { id: "vgeo" }, el("h2", {}, "Qaysi davlatlarda ko‘rsatiladi"), geoEditor(v.geo, S.settings.geo, function (r) {
        act(api("PATCH", "/api/videos/" + id, { geo: r }), "Saqlandi").catch(quiet);
      })),
      ready ? copiesBlock(id) : null,
      play ? codeBox("m3u8 havola", publicUrl("/v/" + id + ".m3u8"), "O‘z playeringiz bo‘lsa kerak bo‘ladi. Bu ham faqat ruxsat berilgan domenlarda ishlaydi.") : null,
      play ? codeBox("Rasm havolasi", publicUrl("/v/" + id + ".jpg"), "Rasmni saytingizda yoki o‘z playeringizda ko‘rsatish uchun. Almashtirsangiz ham havola o‘zgarmaydi.") : null,
      el("section", {}, el("h2", {}, "Fayl"),
        el("p", { className: "small mute" }, v.filename + (play ? ". Tayyor video " + size(v.hls_size) + (v.has_source ? ", asl fayl " + size(v.size) : ", asl fayl o‘chirilgan") : v.size ? ", " + size(v.size) : ""), v.host && ". Manba: " + v.host),
        !ready || !v.has_source || S.settings.keep_source ? null : v.lost.length ? el("p", { className: "small" }, "Asl fayl o‘zi o‘chmaydi: unda tayyor nusxaga o‘tmagan narsa bor – " + lost(v).join(" va ") + "." + (v.lost.indexOf("hevc") >= 0 ? " “Sifatlar” bo‘limida H.265’ni asl holicha uzatishni yoqsangiz, u ham saqlanadi." : "") + " Kerak bo‘lmasa, o‘zingiz o‘chiring.")
          : v.looked < 0 ? el("p", { className: "small" }, "Fayl ichini tekshirib bo‘lmadi, shuning uchun asl fayl o‘zi o‘chirilmadi.") : null,
        el("div", { className: "btns", id: "vfile" }, fileBtns(v)))
    ], { id: home ? "e:" + home.id : "v:" + id, title: v.title, again: function () { openVideo(id); }, up: home && { title: home.title, again: function () { openSeries(home.id); } } });
    sheet.dataset.extra = extraKey(v); sheet.dataset.video = id; sheet.dataset.seen = [v.status, v.playable, v.version].join("|"); sheet.dataset.own = ownKey(v); sheet.dataset.acts = actsKey(v);
  }
  function actsKey(v) { return [!!swapping(v), v.refetch, canRedo(v), v.has_source, v.status].join("|"); }
  // Fayl almashtirilayotganda eskisiga tegishli tugmalar turmaydi: yangisi bilan ishlash yuqoridagi blokda
  function fileBtns(v) {
    var id = v.id, x = swapping(v), home = seriesOf(id);
    function back() { home ? openSeries(home.id) : sheet.close(); }
    return [x ? null : btn("Faylni almashtirish", function () { replaceSheet(v); }),
          !x && v.refetch && btn("Qayta yuklash", function () { act(redo(v), "Yuklash davom etadi").then(back).catch(quiet); }, "main"),
          canRedo(v) && btn("Qayta tayyorlash", function () { act(redo(v), v.has_source ? "Navbatga qo‘yildi" : "Pastroq sifatlar yangidan tayyorlanadi").then(back).catch(quiet); }),
          !x && v.has_source && v.status === "ready" && btn("Asl faylni o‘chirish", function () {
            if (confirm("Asl fayl o‘chirilsinmi? " + size(v.size) + " joy bo‘shaydi. Video ishlayveradi, pastroq sifatlarni keyin ham qo‘shsa bo‘ladi: ular tayyor nusxadan olinadi." + (v.lost.length ? " Diqqat: " + lost(v).join(" va ") + " faqat shu faylda bor, u bilan birga yo‘qoladi." : "")))
              act(api("DELETE", "/api/videos/" + id + "/source"), "Asl fayl o‘chirildi").then(function () { openVideo(id); }).catch(quiet);
          }, "danger"),
          btn("Videoni o‘chirish", function () {
            if (confirm("“" + v.title + "” butunlay o‘chirilsinmi? Uni qaytarib bo‘lmaydi."))
              { dropUps(id); act(api("DELETE", "/api/videos/" + id), "Video o‘chirildi").then(back).catch(quiet); }
          }, "danger")].filter(Boolean);
  }
  // Subtitr va intro topilganda oyna qayta ochilmasdan yangilanadi, lekin tomoshabin emas, siz to'ldirayotgan maydonga tegilmaydi
  function extraKey(v) { return JSON.stringify([v.subs, v.skips, v.looked]); }
  function freshExtra(v, a) {
    if (sheet.dataset.extra === extraKey(v) || !$("vsubs") || !$("vintro") || a && ($("vsubs").contains(a) || $("vintro").contains(a))) return;
    sheet.dataset.extra = extraKey(v);
    $("vsubs").replaceWith(subsEditor(v)); $("vintro").replaceWith(introEditor(v, seriesOf(v.id)));
  }
  function ownKey(v) { var x = v.swap || v; return x.id + x.top + x.codec; }
  sheet.addEventListener("close", function () { delete sheet.dataset.video; });
  // Ochiq turgan oynada tayyorlash holati yangilanib turadi; video ochilsa yoki tayyor bo'lsa, oyna qayta chiziladi
  function freshSheet() {
    if (sheet.open && sheetSync) return sheetSync();
    var v = sheet.open && sheet.dataset.video && byId(S.videos, sheet.dataset.video), a = document.activeElement;
    if (!v) return;
    var bits = stateBits(v), was = sheet.dataset.seen.split("|"), other = was[2] !== String(v.version);
    if ($("vstate")) { $("vstate").replaceChildren.apply($("vstate"), bits); $("vstate").hidden = !bits.length; }
    if (sheet.dataset.acts !== actsKey(v)) { sheet.dataset.acts = actsKey(v); $("vfile").replaceChildren.apply($("vfile"), fileBtns(v)); }
    if (sheet.dataset.own !== ownKey(v) && (v.swap || !v.playable)) { sheet.dataset.own = ownKey(v); $("vlevels").replaceWith(levelEditor(v.swap || v)); }
    freshExtra(v, a);
    if (sheet.dataset.seen === [v.status, v.playable, v.version].join("|")) return;
    var typing = a && sheet.contains(a) && (/INPUT|TEXTAREA/.test(a.tagName) || a.tagName === "IFRAME" && !other);
    if (typing || (v.playable && was[1] === "true" && !other && v.status !== "ready")) return;
    var y = sheet.scrollTop; openVideo(v.id); sheet.scrollTop = y;
  }

  // Rasm brauzerda kichraytirilib JPEG qilinadi: telefon rasmlari (HEIC, katta hajm) ham o'tadi
  function shrink(file) {
    return new Promise(function (ok, no) {
      var img = new Image(), url = URL.createObjectURL(file), fail = function () { URL.revokeObjectURL(url); no(new Error("Bu rasm ochilmadi. JPG yoki PNG rasm tanlang.")); };
      img.onerror = fail;
      img.onload = function () {
        var k = Math.min(1, 1280 / Math.max(img.naturalWidth, img.naturalHeight)), cv = document.createElement("canvas");
        cv.width = Math.max(2, Math.round(img.naturalWidth * k)); cv.height = Math.max(2, Math.round(img.naturalHeight * k));
        cv.getContext("2d").drawImage(img, 0, 0, cv.width, cv.height);
        URL.revokeObjectURL(url);
        cv.toBlob(function (b) { if (b) ok(b); else fail(); }, "image/jpeg", 0.9);
      };
      img.src = url;
    });
  }
  function coverEditor(v) {
    var pic = el("div", { className: "cover" }), input = el("input", { type: "file", accept: "image/*", hidden: true });
    pic.style.backgroundImage = "url('" + v.poster + "')";
    function save(p, text) { act(p, text).then(function () { openVideo(v.id); }).catch(quiet); }
    input.addEventListener("change", function () {
      if (input.files[0]) save(shrink(input.files[0]).then(function (b) { return api("PUT", "/api/videos/" + v.id + "/cover", b); }), "Rasm saqlandi");
    });
    return el("section", { id: "cover" }, el("h2", {}, "Rasm"),
      el("p", { className: "small mute" }, v.cover ? "Siz yuklagan rasm. Player ishga tushguncha shu ko‘rinadi." : "Videodan olingan kadr. Player ishga tushguncha shu ko‘rinadi."), pic, input,
      el("div", { className: "btns" }, btn("Rasm yuklash", function () { input.click(); }, "main"),
        v.cover && btn("Videodagi kadrga qaytarish", function () { save(api("DELETE", "/api/videos/" + v.id + "/cover"), "Videodagi kadr qo‘yildi"); })));
  }

  // ---- hudud cheklovi: umumiy sozlamada (parent yo'q) va har bir videoda ----------------------
  var geoEdit = null;                                         // saqlanmagan tanlov sahifa yangilanganda yo'qolmasin
  var NEAR = ["UZ", "KZ", "KG", "TJ", "TM", "RU", "AZ", "TR"], CIS = ["UZ", "KZ", "KG", "TJ", "TM", "RU", "BY", "AZ", "AM", "MD"];
  function land(x) { return DAVLATLAR[x] || x; }
  function geoText(r) {
    var names = r.list.slice(0, 4).map(land).join(", ") + (r.list.length > 4 ? " va yana " + (r.list.length - 4) + " ta" : "");
    return r.mode === "only" ? "faqat shu yerlarda ochiladi: " + names : r.mode === "except" ? "shu yerlarda yopiq: " + names : "hamma joyda ochiq";
  }
  function geoEditor(rule, parent, save) {
    var now = rule ? { mode: rule.mode, list: rule.list.slice() } : { mode: parent ? "" : "off", list: [] }, box = el("div", { className: "geo" });
    if (!parent) now = geoEdit = geoEdit || now;
    var all = Object.keys(DAVLATLAR).sort(function (a, b) { return land(a).localeCompare(land(b), "uz"); });
    function add(x) { if (x) (x === "CIS" ? CIS : [x]).forEach(function (k) { if (now.list.indexOf(k) < 0) now.list.push(k); }); paint(); }
    function option(x) { return now.list.indexOf(x) < 0 ? el("option", { value: x }, land(x)) : null; }
    function paint() {
      var me = S.geo.me, shut = now.mode === "only" ? now.list.length && now.list.indexOf(me) < 0 : now.mode === "except" && now.list.indexOf(me) >= 0;
      var modes = [["off", "Hamma joyda ochiq"], ["only", "Faqat tanlangan davlatlarda ochiq"], ["except", "Tanlangan davlatlarda yopiq"]];
      if (parent) modes.unshift(["", "Umumiy sozlamadagidek"]);
      box.replaceChildren.apply(box, [
        el("select", { "aria-label": "Qayerda ko‘rsatiladi", on: { change: function () { now.mode = this.value; paint(); } } }, modes.map(function (m) { return el("option", { value: m[0], selected: m[0] === now.mode }, m[1]); })),
        parent && !now.mode ? el("p", { className: "small mute" }, "Hozir: " + geoText(parent) + ".") : null,
        now.mode === "only" || now.mode === "except" ? el("div", { className: "lands" }, now.list.map(function (x) {
          return el("button", { type: "button", "aria-label": land(x) + " olib tashlansin", on: { click: function () { now.list.splice(now.list.indexOf(x), 1); paint(); } } }, land(x), el("span", { "aria-hidden": "true" }, "×"));
        }), el("select", { className: "add", "aria-label": "Davlat qo‘shish", on: { change: function () { add(this.value); } } }, el("option", { value: "" }, "+ Davlat qo‘shish"), el("option", { value: "CIS" }, "MDH davlatlari, hammasi"),
          el("optgroup", { label: "Yaqin davlatlar" }, NEAR.map(option)), el("optgroup", { label: "Hamma davlatlar" }, all.map(option)))) : null,
        me && shut ? el("p", { className: "small err" }, "Diqqat: siz hozir turgan davlat (" + land(me) + ") ham yopiladi. Panelda siz videoni ko‘raverasiz.") : null,
        !S.geo.ready && now.mode && now.mode !== "off" ? el("p", { className: "small mute" }, "Davlatlar bazasi yuklanyapti, bir-ikki daqiqadan keyin saqlash mumkin.") : null,
        el("div", { className: "btns" }, btn("Saqlash", function () { save(now.mode ? now : null); }, "main"))].filter(Boolean));
    }
    paint();
    return box;
  }

  // ---- sifatlar: asl sifat doim bor, qolganlari har bir videoga tanlanadi ----------------------
  var LOWER = [1440, 1080, 720, 480, 360, 240];
  function levelEditor(v) {
    var top = v.playable ? v.levels[0] : 0, own = top || v.top, can = LOWER.filter(function (q) { return q <= own * 0.87; }), have = v.levels.slice(1);
    var on = (v.choice || (v.playable && !v.partial ? have : S.settings.split ? S.settings.qualities : [])).filter(function (q) { return can.indexOf(q) >= 0; });
    var box = el("section", { id: "vlevels" }), h = v.hevc, hd = h && h.q;
    var was = !!hd || v.keep === 1 || v.keep < 0 && S.settings.hevc && !v.playable, keep = was, hevc = v.codec === "hevc" && (v.has_source || hd);
    function names(a) { return a.slice().sort(function (x, y) { return y - x; }).map(function (q) { return q + "p"; }).join(", "); }
    function paint() {
      var gone = have.filter(function (q) { return on.indexOf(q) < 0; }), add = on.filter(function (q) { return have.indexOf(q) < 0; });
      box.replaceChildren.apply(box, [el("h2", {}, "Sifatlar"),
        el("p", { className: "small mute" }, (top ? "Video asl sifatida ochiladi: " + top + "p" + (v.sizes[top] ? " (" + size(v.sizes[top]) + ")" : "") + ". " : own ? "Faylning asl sifati: " + own + "p. " : "") +
          (!own ? v.codec ? "Faylning asl sifatini aniqlab bo‘lmadi." : "Faylning asl sifati aniqlangach, undan pastlari shu yerda chiqadi." : can.length ? "Interneti sekin tomoshabinlar uchun pastroq sifat ham kerak bo‘lsa, belgilang. Tayyorlash vaqt oladi va diskda joy egallaydi." : "Undan pastroq sifat kerak emas.")),
        can.length ? el("div", { className: "checks" }, can.map(function (q) {
          return el("label", {}, el("input", { type: "checkbox", checked: on.indexOf(q) >= 0, on: { change: function () {
            on = on.filter(function (x) { return x !== q; }).concat(this.checked ? q : []); paint(); } } }), q + "p", have.indexOf(q) >= 0 && v.sizes[q] ? el("span", { className: "small mute" }, size(v.sizes[q])) : null);
        })) : null,
        !hevc ? null : el("div", { id: "vhevc" },
          el("label", { className: "check" }, el("input", { type: "checkbox", checked: keep, on: { change: function () { keep = this.checked; paint(); } } }), "HEVC (H.265) asl holicha ham uzatilsin"),
          el("p", { className: "small mute" }, hd ? "Tayyor: " + h.q + "p" + (h.range ? " HDR" : "") + ", " + size(h.size) + ", o‘rtacha " + (h.avg / 1e6).toFixed(1) + " Mbit/s." :
            "Yuklagan faylingiz HEVC. Tasviri qayta kodlanmaydi, HDR bo‘lsa u ham saqlanadi. Ocha oladigan qurilmalarga shu, qolganlariga H.264 nusxa ko‘rsatiladi. Diskda yana taxminan " + size(v.size) + " joy oladi."),
          h && h.error && keep ? el("p", { className: "small" }, "Qo‘shilmadi: " + h.error + " Video H.264 nusxada ko‘rsatilyapti.") : null),
        top && (add.length || gone.length) ? el("p", { className: "small" }, (add.length ? "Tayyorlanadi: " + names(add) + ". " : "") + (gone.length ? "O‘chiriladi: " + names(gone) + "." : "")) : null,
        can.length || hevc ? el("div", { className: "btns" }, btn("Sifatlarni saqlash", function () {
          var drop = names(gone) + (hd && !keep ? (gone.length ? " va " : "") + "asl HEVC nusxa" : "");
          if (top && drop && !confirm(drop + " o‘chirilsinmi? " + (hd && !keep && !v.has_source ? "Asl fayl serverda yo‘q: HEVC keyin kerak bo‘lsa, videoni qaytadan yuklash kerak bo‘ladi." : "Keyin kerak bo‘lsa, qaytadan tayyorlash mumkin."))) return;
          act(api("PATCH", "/api/videos/" + v.id, hevc && (keep !== was || v.keep >= 0) ? { qualities: on, hevc: keep } : { qualities: on }), top && (add.length || keep && !hd && hevc) ? "Navbatga qo‘yildi" : "Saqlandi").then(function () { openVideo(v.id); }).catch(quiet);
        }, "main")) : null].filter(Boolean));
    }
    paint();
    return box;
  }

  function audioEditor(v) {
    var list = v.audio.map(function (a) { return Object.assign({}, a); }), wrap = el("div");
    function move(i, d) { var x = list.splice(i, 1)[0]; list.splice(i + d, 0, x); paint(); }
    function paint() {
      wrap.replaceChildren.apply(wrap, list.map(function (a, i) {
        return el("div", { className: "aud" },
          el("input", { type: "radio", name: "def", checked: a.default, title: "Boshida shu ovoz yoqiladi", "aria-label": a.name + " boshida yoqilsin", on: { change: function () { list.forEach(function (x) { x.default = x === a; }); } } }),
          el("input", { value: a.name, maxLength: 80, "aria-label": i + 1 + "-ovoz nomi", on: { input: function () { a.name = this.value; } } }),
          btn("↑", function () { move(i, -1); }, "", { disabled: !i, "aria-label": "Yuqoriga" }),
          btn("↓", function () { move(i, 1); }, "", { disabled: i === list.length - 1, "aria-label": "Pastga" }),
          el("label", { className: "check small hid" }, el("input", { type: "checkbox", checked: !a.hidden, on: { change: function () { a.hidden = !this.checked; } } }), "Playerda ko‘rinsin"), a.ch === 6 ? el("span", { className: "small mute" }, a.wide ? "7.1" : "5.1") : null);
      }));
    }
    paint();
    return el("section", {}, el("h2", {}, "Ovoz tillari"),
      el("p", { className: "small mute" }, "Player menyusida shu tartibda chiqadi. Belgilangani boshida yoqiladi."), wrap,
      el("div", { className: "btns" }, btn("Ovozlarni saqlash", function () {
        act(api("PATCH", "/api/videos/" + v.id, { audio: list }), "Ovozlar saqlandi").then(function () { openVideo(v.id); }).catch(quiet);
      }, "main")));
  }

  // .srt fayllarni tanlash va yuborish. url: videoniki yoki serialniki (u holda qismi fayl nomidan bilinadi)
  function subsPicker(url, after) {
    return el("input", { type: "file", multiple: true, accept: ".srt,.ass,.ssa,.vtt,text/plain", hidden: true, on: { change: async function () {
      var files = Array.from(this.files), done = [], wrong = [];
      this.value = "";
      for (var i = 0; i < files.length; i++) try {
        done.push((await api("POST", url + "?name=" + encodeURIComponent(files[i].name), new Blob([files[i]], { type: "application/octet-stream" }))).added);
      } catch (e) { wrong.push(files[i].name + ": " + e.message); }
      if (!files.length) return;
      toast((done.length ? "Qo‘shildi: " + (done.length > 4 ? done.length + " ta subtitr" : done.join(", ")) + ". " : "") + (wrong.length ? wrong[0] + (wrong.length > 1 ? " Yana " + (wrong.length - 1) + " tasi qo‘shilmadi." : "") : ""));
      load().then(function () { after(done.length); }).catch(quiet);
    } } });
  }
  function subsEditor(v) {
    var list = v.subs.map(function (s) { return Object.assign({}, s); }), text = list.filter(function (s) { return !s.pic || s.ready; }), pics = list.filter(function (s) { return s.pic && !s.ready; });
    var file = subsPicker("/api/videos/" + v.id + "/subs", function () { openVideo(v.id); });
    var wrap = el("div", {}, text.map(function (s) {
      return el("div", { className: "aud subt" },
        el("input", { type: "checkbox", checked: s.default, title: "Boshida yoqilgan bo‘lsin", "aria-label": s.name + " boshida yoqilgan bo‘lsin", on: { change: function () {
          var me = this; wrap.querySelectorAll(".subt>input[type=checkbox]").forEach(function (x) { if (x !== me) x.checked = false; });
          text.forEach(function (x) { x.default = x === s && me.checked; });
        } } }),
        el("input", { value: s.name, maxLength: 80, "aria-label": "Subtitr nomi", on: { input: function () { s.name = this.value; } } }),
        el("label", { className: "small shift" }, "Surish, soniya", el("input", { value: s.shift || 0, inputMode: "text", autocomplete: "off", "aria-label": s.name + ": necha soniya kech chiqsin", on: { input: function () { s.shift = this.value.replace(",", ".").trim() || 0; } } })),
        el("label", { className: "check small hid" }, el("input", { type: "checkbox", checked: !s.hidden, on: { change: function () { s.hidden = !this.checked; } } }), "Playerda ko‘rinsin" + (s.pic ? " (rasmli)" : "")),
        btn("O‘chirish", function () {
          if (confirm("“" + s.name + "” o‘chirilsinmi?" + (s.own ? "" : " U faylning ichidan olingan, qaytarish uchun uni .srt qilib yuklash kerak bo‘ladi.")))
            act(api("DELETE", "/api/videos/" + v.id + "/subs/" + s.n), "Subtitr o‘chirildi").then(function () { openVideo(v.id); }).catch(quiet);
        }, "danger", { "aria-label": s.name + " subtitrini o‘chirish" }));
    }));
    return el("section", { id: "vsubs" }, el("h2", {}, "Subtitrlar"),
      el("p", { className: "small mute" }, text.length ? "Tomoshabin playerdan tanlaydi yoki o‘chiradi. Chapdagi belgi qo‘yilgani boshidan yoqilgan bo‘ladi. Gapdan oldin yoki keyin chiqsa, suring: 1.5 kechroq, -1.5 ertaroq."
        : !v.looked && v.has_source ? "Fayl ichidagi subtitrlar tekshirilyapti." : "Fayl ichida matnli subtitr yo‘q. SRT, ASS yoki WebVTT faylni o‘zingiz qo‘shishingiz mumkin."),
      pics.length ? el("p", { className: "small" }, "Faylda rasmli subtitr bor: " + pics.map(function (s) { return s.name + " (" + s.pic + ")"; }).join(", ") + ". " + (pics.some(function (s) { return s.ready === undefined || s.ready === null; }) && v.has_source ? "Rasmlari ajratib olinyapti." : "Uni o‘qib bo‘lmadi va playerda chiqmaydi. O‘rniga .srt fayl yuklang.")) : null,
      text.some(function (s) { return s.pic; }) ? el("p", { className: "small mute" }, "“Rasmli” belgisi borlari Blu-ray yoki DVD’dagidek rasm bo‘lib chiqadi. Televizorga uzatilganda va iPhone’ning to‘liq ekranida ko‘rinmaydi, u yerda ham kerak bo‘lsa .srt yuklang.") : null,
      wrap, file,
      el("div", { className: "btns" }, text.length ? btn("Subtitrlarni saqlash", function () {
        act(api("PATCH", "/api/videos/" + v.id, { subs: text }), "Subtitrlar saqlandi").then(function () { openVideo(v.id); }).catch(quiet);
      }, "main") : null, btn("Subtitr yuklash", function () { file.click(); })));
  }

  // ---- intro ------------------------------------------------------------------
  function toClock(t) { t = Math.round(t); var h = Math.floor(t / 3600), m = Math.floor(t / 60) % 60, s = t % 60; return (h ? h + ":" + (m < 10 ? "0" : "") : "") + m + ":" + (s < 10 ? "0" : "") + s; }
  function toSecs(x) {                                        // 1:25, 85 yoki 1:02:03
    var p = String(x).trim().split(":");
    if (!p[0] || p.length > 3 || p.some(function (y) { return !/^\d+([.,]\d+)?$/.test(y); })) return null;
    return p.reduce(function (a, y) { return a * 60 + parseFloat(y.replace(",", ".")); }, 0);
  }
  var BY = { auto: "Ovozdan o‘zi topilgan.", file: "Faylning o‘zida belgilangan.", hand: "Siz belgilagansiz." };
  function introEditor(v, home) {
    var s = v.skips.intro || {}, mates = home ? home.episodes.filter(function (e) { return e.season === home.episodes.filter(function (x) { return x.video_id === v.id; })[0].season; }).length : 0;
    var a = el("input", { id: "in-a", value: s.b ? toClock(s.a) : "", placeholder: "0:45", autocomplete: "off" }), b = el("input", { id: "in-b", value: s.b ? toClock(s.b) : "", placeholder: "2:15", autocomplete: "off" });
    function send(value, season, done) { act(api("PATCH", "/api/videos/" + v.id, { intro: value, season: season }), done).then(function () { openVideo(v.id); }).catch(quiet); }
    function save(season) {
      var x = toSecs(a.value), y = toSecs(b.value);
      if (x === null || y === null) return toast("Vaqtni 1:25 ko‘rinishida yozing.");
      send([x, y], season, season ? "Faslning hamma qismiga qo‘yildi" : "Saqlandi");
    }
    return el("section", { id: "vintro" }, el("h2", {}, "Introni o‘tkazish"),
      el("p", { className: "small mute" }, s.b ? BY[s.by] + " Shu vaqtda playerda “Introni o‘tkazish” tugmasi chiqadi." : s.by === "none" ? "Bu qismda intro yo‘q deb belgilangan."
        : mates > 1 ? "Hozircha topilmagan. Tasma bir fasl qismlarining ovozini solishtirib, takrorlanadigan joyini o‘zi topadi. Topolmasa, vaqtini yozing."
        : home ? "Faslda yana bir qism bo‘lsa, intro o‘zi topiladi. Hozir vaqtini qo‘lda yozish mumkin." : "Vaqtini yozsangiz, playerda “Introni o‘tkazish” tugmasi chiqadi."),
      el("div", { className: "span2" }, el("label", { className: "small" }, "Boshi", a), el("label", { className: "small" }, "Oxiri", b)),
      el("div", { className: "btns" }, btn("Saqlash", function () { save(false); }, "main"), mates > 1 ? btn("Faslning hamma qismiga", function () { save(true); }) : null,
        s.b ? btn("Intro yo‘q", function () { send(null, false, "Tugma endi chiqmaydi"); }) : null,
        mates > 1 && (s.by === "hand" || s.by === "none") ? btn("Yana o‘zi topsin", function () { send("auto", false, "Tasma qaytadan solishtiradi"); }) : null));
  }

  function frameEditor(v) {
    var f = v.frame, high = f.length ? Math.round((1 - f[3]) * 100) : 0, side = f.length ? Math.round((1 - f[2]) * 100) : 0;
    if (!f.length) return null;
    return el("section", { id: "vframe" }, el("h2", {}, "Qora hoshiya"),
      el("p", { className: "small mute" }, "Faylning o‘ziga qora chiziq yozilgan: " + [high ? "tepa va pastda jami " + high + "%" : "", side ? "yonlarda jami " + side + "%" : ""].filter(Boolean).join(", ") + ". Player ularni oynadan chiqarib, tasvirni kattaroq ko‘rsatadi. Video qayta kodlanmaydi."),
      el("label", { className: "check" }, el("input", { type: "checkbox", checked: !v.whole, on: { change: function () { act(api("PATCH", "/api/videos/" + v.id, { whole: !this.checked }), "Saqlandi").then(function () { openVideo(v.id); }).catch(quiet); } } }), "Hoshiyasiz ko‘rsatilsin"));
  }
  function introNote(s) {
    var vs = s.episodes.map(function (e) { return byId(S.videos, e.video_id); }).filter(function (v) { return v && v.playable; }), n = vs.filter(function (v) { return v.skips.intro && v.skips.intro.b; }).length;
    return vs.length < 2 ? null : el("p", { className: "small mute" }, n ? "Introsi topilgan qismlar: " + vs.length + " tadan " + n + " tasi. Vaqtini qismning oynasida ko‘rasiz va tuzatasiz." : "Intro hozircha topilmagan. Vaqtini qismning oynasida qo‘lda yozib, butun faslga qo‘yish mumkin.");
  }

  function linkSheet(series, replace) {
    function back() { replace ? openVideo(replace) : series ? openSeries(series) : sheet.close(); }
    var box = el("textarea", { rows: replace ? 2 : 5, spellcheck: false, placeholder: "https://…/film.mkv", "aria-label": "Havolalar" });
    show("Havola orqali yuklash", [
      el("section", {}, el("p", { className: "mute" }, "Faylni server o‘zi yuklab oladi, telefon yoki kompyuteringizdan o‘tmaydi. Sahifani yopsangiz ham davom etadi."), box,
        el("p", { className: "small mute" }, (replace ? "" : "Bir nechta bo‘lsa, har birini yangi qatorga yozing. ") + "Faylning o‘ziga olib boradigan havola kerak. Yandex Disk, Google Drive va Dropbox’ning ochiq ulashish havolasi ham bo‘ladi."),
        el("div", { className: "btns" }, btn("Yuklab olish", function () {
          act(api("POST", "/api/videos/fetch", { urls: box.value, series_id: series, replace: replace }), "Yuklash boshlandi").then(function () { if (replace) dropUps(replace); back(); }).catch(quiet);
        }, "main"), series || replace ? btn("Orqaga", back) : null))]);
    box.focus();
  }
  function openImport() { importSheet(null); }
  function importSheet(series, replace) {
    function back() { replace ? openVideo(replace) : series ? openSeries(series) : sheet.close(); }
    api("GET", "/api/import").then(function (d) {
      var picked = {}, rows = d.files.map(function (f) {
        return { text: f.name, node: el("label", { className: "pick" }, el("input", { type: replace ? "radio" : "checkbox", name: "imp", on: { change: function () { if (replace) picked = {}; picked[f.name] = this.checked; } } }), el("span", {}, f.name), el("span", { className: "small mute", style: "flex:none" }, size(f.size))) };
      });
      show("Serverdagi fayllar", [
        el("p", { className: "mute" }, "Katta fayllarni SFTP orqali shu papkaga tashlang: " + d.folder + ". Keyin ularni shu yerdan qo‘shing."),
        d.files.length ? el("section", {}, sifter(rows, !replace), rows.map(function (r) { return r.node; }), el("div", { className: "btns" }, btn(replace ? "Shu fayl bilan almashtirish" : "Tanlanganlarni qo‘shish", function () {
          var names = d.files.map(function (f) { return f.name; }).filter(function (n) { return picked[n]; });
          if (!names.length) return toast("Avval fayllarni belgilang.");
          act(api("POST", "/api/import", { names: names, series_id: series, replace: replace }), "Navbatga qo‘shildi").then(function () { if (replace) dropUps(replace); back(); }).catch(quiet);
        }, "main"), series || replace ? btn("Orqaga", back) : null)) : el("section", {}, el("p", {}, "Hozir papka bo‘sh."), series || replace ? el("div", { className: "btns" }, btn("Orqaga", back)) : null)
      ]);
    }).catch(function (e) { toast(e.message); });
  }

  // ---- seriallar ------------------------------------------------------------------
  function seriesOf(vid) { return homes[vid]; }
  function seriesState(s) {                                   // ro'yxatda: qaysi qism yuklanyapti, tayyorlanyapti, nechtasi navbatda yoki xato
    var out = [], wait = 0, bad = 0, got = false;
    function name(e) { return e.season + "-fasl " + e.episode + "-qism "; }
    function add(text, lane) { out.push(el("span", { className: "small mute" }, text), lane); }
    ups.forEach(function (u) {
      var e = s.episodes.filter(function (x) { return x.video_id === (u.replace || u.id); })[0];
      if (u.series !== s.id && !(u.replace && e)) return;
      if (u.state === "fail") bad++; else if (u.state === "send") out = out.concat(upLine(u, (e ? name(e) : "“" + u.file.name + "” ") + "yuklanyapti: ")); else wait++;
    });
    s.episodes.forEach(function (e) {
      var v = byId(S.videos, e.video_id), x = v && v.swap || v;
      if (!v || upOf(v.id) || x.status === "ready") return;
      if (x.status === "processing") add(name(e) + "tayyorlanyapti: " + (x.progress ? percent(x.progress) : "fayl tekshirilyapti") + stale(), laneOf(x));
      else if (x.status === "error" || x.status === "uploading") bad++;
      else if (x.status === "fetching" && x.received && !got) { got = true; add(name(e) + "havoladan yuklanyapti" + (x.size ? ": " + Math.floor(x.received / x.size * 100) + "%" : ""), laneOf(x)); }
      else wait++;
    });
    if (wait) out.push(el("span", { className: "small mute" }, "Navbatda " + wait + " ta qism"));
    if (bad) out.push(el("span", { className: "small err" }, bad + " ta qismda xato"));
    return [el("div", { className: "works" }, out)];
  }
  function pageSeries() {
    var i = el("input", { placeholder: "Serial nomi", maxLength: 200, "aria-label": "Serial nomi" });
    return [el("div", { className: "top" }, el("h1", {}, "Seriallar")),
      el("form", { className: "inline", on: { submit: function (e) { e.preventDefault(); act(api("POST", "/api/series", { title: i.value }), "Serial yaratildi").then(function (d) { i.value = ""; openSeries(d.id); }).catch(quiet); } } }, i, el("button", { className: "main" }, "Yaratish")),
      S.series.length > 1 ? finder("seriallar", "Serial yoki qism qidirish") : null,
      el("div", { id: "found", "data-page": "seriallar", style: S.series.length > 1 ? "" : "margin-top:18px" }, S.series.length ? foundSeries() : null),
      !S.series.length && el("p", { className: "mute", style: "padding:14px 0" }, "Serial yarating va qismlarini yuklang. Hammasi bitta havolada, bitta playerda ochiladi.")];
  }
  function seriesPic(s) {                                     // umumiy rasmi, bo'lmasa birinchi qismniki
    var first = s.poster ? null : s.episodes.map(function (e) { return byId(S.videos, e.video_id); }).filter(function (v) { return v && v.poster; })[0];
    return s.poster || (first ? first.poster : "");
  }
  function seriesCover(id) {                                  // faqat shu bo'lim yangilanadi: oynadagi saqlanmagan o'zgarishlar yo'qolmaydi
    var box = el("section", { id: "cover" }), input = el("input", { type: "file", accept: "image/*", hidden: true });
    function save(p, text) { act(p, text).then(paint).catch(quiet); }
    input.addEventListener("change", function () {
      var f = input.files[0];
      if (f) save(shrink(f).then(function (b) { return api("PUT", "/api/series/" + id + "/cover", b); }), "Rasm saqlandi");
      input.value = "";
    });
    function paint() {
      var s = byId(S.series, id), src = s && s.poster, pic = el("div", { className: "cover" });
      if (!s) return;
      if (src) pic.style.backgroundImage = "url('" + src + "')";
      box.replaceChildren(el("h2", {}, "Serial rasmi"), el("div", { className: "sidepic" }, src ? pic : null, el("div", {},
        el("p", { className: "small mute" }, s.poster ? "Playerda serialning hamma qismida shu rasm ko‘rinadi. Alohida rasm yuklangan qismda o‘ziniki qoladi."
          : "Umumiy rasm yuklasangiz, playerda serialning hamma qismida o‘sha ko‘rinadi. Hozir har bir qismning o‘z rasmi chiqadi."),
        input, el("div", { className: "btns" }, btn(s.poster ? "Boshqa rasm yuklash" : "Rasm yuklash", function () { input.click(); }),
          s.poster && btn("Rasmni olib tashlash", function () { save(api("DELETE", "/api/series/" + id + "/cover"), "Rasm olib tashlandi"); })))));
    }
    paint();
    return box;
  }
  function seriesRow(s, hits, q) {
    var src = seriesPic(s), pic = el("div", { className: "pic" });
    if (src) pic.style.backgroundImage = "url('" + src + "')";
    var seasons = {}; s.episodes.forEach(function (e) { seasons[e.season] = 1; });
    var item = el("button", { type: "button", className: "item", on: { click: function () { openSeries(s.id, ""); } } }, pic, el("b", {}, s.title),
      el("span", { className: "small mute" }, s.episodes.length ? Object.keys(seasons).length + " fasl, " + s.episodes.length + " qism" : "Hali qism yo‘q"),
      el("div", {}, seriesState(s).concat(s.episodes.length ? liveLine("s:" + s.id) : [])));
    return !hits.length ? item : el("div", { className: "withhits" }, item, el("div", { className: "hits" }, hits.slice(0, 5).map(function (e) {
      return el("button", { type: "button", className: "link", on: { click: function () { openVideo(e.video_id); } } }, e.season + "-fasl " + e.episode + "-qism", el("small", { className: "mute why" }, e.title || (byId(S.videos, e.video_id) || {}).filename)); }),
      hits.length > 5 ? btn("Yana " + (hits.length - 5) + " ta qism", function () { openSeries(s.id, q); }, "link") : null));
  }
  // Serial oynasidagi qidiruv, tanlangan fasl va turgan joyi: qismni ochib qaytganda yo'qolmaydi
  var part = {};
  sheet.addEventListener("close", function () { part = {}; });
  function openSeries(id, q) {
    var s = byId(S.series, id);
    if (!s) return;
    if (part.id !== id) part = { id: id, q: "", s: null, y: 0 };
    if (q !== undefined) part.q = q;
    var tools = el("div", { className: "parttools" }), nothing = el("p", { className: "small mute", role: "status", hidden: true }, "Bunday qism topilmadi.");
    function sift() {
      var text = part.q.trim(), a = asked(text), lone = /^\d{1,3}$/.test(plain(text)) ? String(+plain(text)) : "", m = seek(text), rest = a.rest && seek(a.rest), n = 0;
      var named = (a.s !== null || a.e !== null) && (!rest || rest(s.title));
      list.forEach(function (e) {
        if (e.node.contains(document.activeElement)) { n++; return; }                // shu qatorga yozilyapti
        var ok = part.s === null || String(e.season) === part.s;
        if (ok && text) ok = lone ? String(e.episode).indexOf(lone) === 0 : named && (a.s === null || +e.season === a.s) && (a.e === null || +e.episode === a.e) || m(epText(e));
        e.node.hidden = !ok; if (ok) n++;
      });
      nothing.hidden = !list.length || n > 0; head.hidden = !n;
    }
    function siftTools() {                                     // qism ko'p bo'lsagina chiqadi
      var ss = {}; list.forEach(function (e) { ss[e.season] = 1; });
      var names = Object.keys(ss).sort(function (a, b) { return a - b; }), key = (list.length > 8 || part.q ? "q" : "") + (names.length > 1 && list.length > 8 ? names.join() : "");
      if (part.s !== null && !ss[part.s]) part.s = null;
      if (tools.dataset.key !== key) {
        tools.dataset.key = key;
        tools.replaceChildren.apply(tools, [key ? seekBox("Qism raqami yoki nomi", part.q, function (t) { part.q = t; sift(); }) : null, names.length > 1 && list.length > 8 ? el("div", { className: "chips", role: "group", "aria-label": "Fasl" }, [null].concat(names).map(function (x) {
          return btn(x === null ? "Hamma fasl" : x + "-fasl", function () { part.s = x; press(); sift(); }, "", { "data-s": x === null ? "" : x }); })) : null].filter(Boolean));
      }
      press();
      function press() { tools.querySelectorAll(".chips button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.s === (part.s === null ? "" : part.s))); }); }
    }
    var list = [], known = {}, gone = {}, dirty = false, had = s.episodes.length, wrap = el("div"), queue = el("div"),
      empty = el("p", { className: "mute" }, "Hali qism yo‘q. Fayllarni birdaniga tanlash mumkin: qism raqami fayl nomidan olinadi."),
      head = el("div", { className: "ep th" }, el("span", {}, "Fasl"), el("span", {}, "Qism"), el("span", {}, "Nomi (ixtiyoriy)")),
      save = el("div", { className: "btns" }, btn("Qismlarni saqlash", function () { store("Qismlar saqlandi").then(function () { openSeries(id); }).catch(quiet); }, "main"));
    // Hammasini birdaniga: hozir band yoki qayta tayyorlanadigan narsasi yo'q qismlar o'tkazib yuboriladi
    function mine() { return list.map(function (e) { return byId(S.videos, e.video_id); }).filter(Boolean); }
    var none = el("div", { className: "btns" }, btn("Hammasini to‘xtatish", async function () {
      var vs = mine().filter(canStop), n = 0;
      if (!confirm(vs.length + " ta qismdagi ish to‘xtatilsinmi? Ochiq qismlar hozirgi holicha ko‘rsatilaveradi.")) return;
      this.disabled = true;
      for (var i = 0; i < vs.length; i++) try { await halt(vs[i]); n++; } catch (e) {}
      this.disabled = false;
      toast(n + " ta qismda to‘xtatildi"); load().catch(quiet);
    }, "danger"));
    var srt = subsPicker("/api/series/" + id + "/subs", function (n) { if (n && !dirty) openSeries(id); });
    var all = el("div", { className: "btns" }, btn("Hamma qismni qayta tayyorlash", async function () {
      var vs = mine(), can = vs.filter(canRedo), rest = vs.length - can.length;
      if (!confirm(can.length + " ta qism navbatga qo‘yiladi. Tayyor bo‘lguncha eski nusxalari ko‘rsatiladi." + (rest ? " Qolgan " + rest + " tasi o‘tkazib yuboriladi: hozir band yoki qayta tayyorlanadigan sifati yo‘q." : ""))) return;
      this.disabled = true;
      var n = 0, wrong = "";
      for (var i = 0; i < can.length; i++) try { await redo(can[i]); n++; } catch (e) { wrong = e.message; }
      this.disabled = false;
      toast(n + " ta qism navbatga qo‘yildi" + (wrong ? ". " + wrong : "")); load().catch(quiet);
    }));
    function store(done) { return act(api("PATCH", "/api/series/" + id, { episodes: list.map(function (e) { return { video_id: e.video_id, season: e.season, episode: e.episode, title: e.title }; }) }), done); }
    function num(e, key, lab) { return el("input", { type: "number", min: 0, value: e[key], inputMode: "numeric", "aria-label": lab, on: { input: function () { e[key] = this.value; dirty = true; } } }); }
    // Saqlanmagan raqam va nomlar boshqa oynaga o'tganda yo'qolmasin
    function leave(fn) { return function () { part.y = sheet.scrollTop; (dirty ? store("Qismlar saqlandi") : Promise.resolve()).then(fn).catch(quiet); }; }
    function make(e) {
      var info = el("div", { className: "file" }), last;
      e.node = el("div", { className: "ep" }, num(e, "season", "Fasl"), num(e, "episode", "Qism"),
        el("input", { value: e.title, maxLength: 200, "aria-label": "Qism nomi", on: { input: function () { e.title = this.value; dirty = true; } } }),
        btn("×", function () { gone[e.video_id] = 1; dirty = true; sync(); }, "danger", { "aria-label": "Serialdan olish", title: "Serialdan olish" }), info);
      e.paint = function () {
        var v = byId(S.videos, e.video_id), u = v && upOf(v.id), x = v && v.swap || v;
        if (!v) return;
        var key = JSON.stringify([link.down, v.filename, v.swap && v.swap.filename, x.status, x.error, x.received, x.eta, percent(x.progress), v.moving, v.version, v.has_source, v.refetch, !!shelf[x.id], u && [u.state, u.wait, u.error, u.replace]]);
        if (key === last) return;
        last = key;
        info.replaceChildren.apply(info, [el("span", { className: "name" }, v.filename)].concat(
          swapping(v) ? [el("span", { className: "name" }, "Yangi fayl: " + (u ? u.file.name : v.swap.filename))].concat(u ? upBits(u) : [status(v.swap), laneOf(v.swap)]) : u ? upBits(u) : [status(v), laneOf(v)].concat(movingLines(v), v.status === "ready" ? liveLine(v.id) : []),
          el("div", { className: "btns" }, btn("Ochish", leave(function () { openVideo(v.id); })), swapping(v) ? null : btn("Faylni almashtirish", leave(function () { replaceSheet(v); })),
            canStop(v) ? stopBtn(v) : null, resumeBtn(v),
            canRedo(v) ? btn("Qayta tayyorlash", function () { act(redo(v), "Navbatga qo‘yildi").catch(quiet); }) : null,
            v.refetch && !swapping(v) ? btn("Qayta yuklash", function () { act(redo(v), "Yuklash davom etadi").catch(quiet); }) : null)).filter(Boolean));
      };
      return e;
    }
    // Yangi yuklangan qismlar o'z o'rniga qo'shiladi, yozilayotgan maydonlarga tegilmaydi
    function sync() {
      var now = byId(S.series, id);
      if (!now) return sheet.close();
      if (!had && now.episodes.length) return openSeries(id);
      now.episodes.forEach(function (e) {
        if (known[e.video_id]) return;
        known[e.video_id] = 1;
        var x = make(Object.assign({}, e)), at = list.findIndex(function (y) { return +y.season > e.season || +y.season === e.season && +y.episode > e.episode; });
        if (at < 0) { list.push(x); wrap.append(x.node); } else { wrap.insertBefore(x.node, list[at].node); list.splice(at, 0, x); }
      });
      list = list.filter(function (e) {
        var stay = !gone[e.video_id] && now.episodes.some(function (x) { return x.video_id === e.video_id; });
        if (!stay) e.node.remove();
        return stay;
      });
      list.forEach(function (e) { e.paint(); });
      var wait = ups.filter(function (u) { return u.series === id && !(u.id && known[u.id]); }), key = JSON.stringify(wait.map(function (u) { return [u.file.name, u.state, u.wait, u.error]; }));
      if (queue.dataset.key !== key) { queue.dataset.key = key; queue.replaceChildren.apply(queue, wait.map(function (u) { return el("div", { className: "ep" }, el("div", { className: "file" }, el("span", { className: "name" }, u.file.name), upBits(u))); })); }
      empty.hidden = list.length || wait.length; head.hidden = !list.length; save.hidden = !list.length && !dirty;
      siftTools(); sift();
      all.hidden = mine().filter(canRedo).length < 2; none.hidden = mine().filter(canStop).length < 2;
      paintLive();
    }
    show(s.title, [
      s.episodes.length ? codeBox("Saytga qo‘yish kodi", frame("/s/" + id), embedHint("Barcha qismlar shu bitta havolada. Tayyor bo‘lgan qismlar o‘zi qo‘shiladi.")) : null,
      seriesCover(id),
      el("section", {}, el("h2", {}, "Qismlar"),
        el("div", { className: "btns" }, btn("Qismlarni yuklash", function () { choose(id); }, "main"),
          btn("Yuklanganlardan tanlash", leave(function () { pickVideos(id); })), btn("Serverdan", leave(function () { importSheet(id); })), btn("Havoladan", leave(function () { linkSheet(id); }))),
        introNote(s), srt,
        empty, tools, head, wrap, nothing, queue, save, all, had ? el("div", { className: "btns" }, btn("Subtitr fayllarini yuklash", function () { srt.click(); })) : null, none),
      had ? el("section", {}, el("h2", {}, "Statistika"), figures("s:" + id), charts("s:" + id)) : null,
      s.episodes.some(function (e) { return (byId(S.videos, e.video_id) || {}).playable; }) ? el("section", {}, el("h2", {}, "Ko‘rib chiqish"), el("iframe", { src: "/s/" + id, allow: "autoplay; fullscreen", title: s.title, loading: "lazy" })) : null,
      el("section", {}, el("h2", {}, "Nomi"), titleForm(s.title, function (t) { return api("PATCH", "/api/series/" + id, { title: t }); })),
      s.poster ? codeBox("Rasm havolasi", publicUrl("/s/" + id + ".jpg"), "Rasmni saytingizda ko‘rsatish uchun. Almashtirsangiz ham havola o‘zgarmaydi.") : null,
      el("div", { className: "btns" }, btn("Serialni o‘chirish", function () {
        if (confirm("“" + s.title + "” seriali o‘chirilsinmi? Videolarning o‘zi “Videolar” bo‘limida qoladi."))
          act(api("DELETE", "/api/series/" + id), "Serial o‘chirildi").then(function () { sheet.close(); }).catch(quiet);
      }, "danger"))
    ], { id: "s:" + id, title: s.title, root: true, again: function () { openSeries(id); } });
    sheetSync = sync; sync();
    if (part.y) { sheet.scrollTop = part.y; part.y = 0; } else if (q) tools.scrollIntoView();
  }
  // Hech qachon ochilmagan va xato bilan to'xtagan yozuvlar. Ishlayotgan yoki ochiq videolar bu yerga tushmaydi
  function isStuck(v) { return v.status === "error" && !v.playable && !swapping(v); }
  function cleanSheet(list) {
    var picked = {};
    list.forEach(function (v) { picked[v.id] = v.refetch && !/to‘xtatildi/.test(v.error || ""); });       // havolasi ishlamaganlari oldindan belgilanadi
    show("Xato bilan to‘xtaganlar", [el("section", {}, el("p", { className: "small mute" }, "Belgilanganlari ro‘yxatdan butunlay o‘chadi, serverdagi chala fayli ham. Ochiq videolarga tegilmaydi."),
      list.map(function (v) {
        return el("label", { className: "pick" }, el("input", { type: "checkbox", checked: picked[v.id], on: { change: function () { picked[v.id] = this.checked; } } }),
          el("span", {}, v.title, el("small", { className: "err why" }, v.error || "")));
      }), el("div", { className: "btns" }, btn("Tanlanganlarni o‘chirish", async function () {
        var go = list.filter(function (v) { var x = byId(S.videos, v.id); return picked[v.id] && x && isStuck(x); }), n = 0, wrong = "";
        if (!go.length) return toast("Hech narsa belgilanmagan.");
        if (!confirm(go.length + " ta yozuv o‘chirilsinmi? Buni qaytarib bo‘lmaydi.")) return;
        this.disabled = true;
        for (var i = 0; i < go.length; i++) try { await api("DELETE", "/api/videos/" + go[i].id); n++; } catch (e) { wrong = e.message; }
        toast(n + " ta yozuv o‘chirildi" + (wrong ? ". " + wrong : "")); sheet.close(); load().catch(quiet);
      }, "danger"), btn("Bekor qilish", function () { sheet.close(); })))]);
  }
  function pickVideos(sid) {
    var picked = {}, bare = function (t) { return t.toLowerCase().replace(/[^a-z0-9а-яёўқғҳ]+/g, ""); }, name = bare(byId(S.series, sid).title);
    // Boshqa serialdagilar chiqmaydi, nomi shu serialga o'xshaganlari boshida turadi
    var free = S.videos.filter(function (v) { return !seriesOf(v.id); }).reverse().map(function (v) { return { v: v, like: name && bare(v.title + v.filename).indexOf(name) >= 0 ? 0 : 1 }; })
      .sort(function (a, b) { return a.like - b.like || a.v.title.localeCompare(b.v.title, "uz", { numeric: true }); }).map(function (x) { return x.v; });
    var rows = free.map(function (v) {
      return { text: v.title + " " + v.filename, node: el("label", { className: "pick" }, el("input", { type: "checkbox", on: { change: function () { picked[v.id] = this.checked; } } }), el("span", {}, v.title)) };
    });
    show("Yuklangan videolar", [free.length ? el("section", {}, sifter(rows, true), rows.map(function (r) { return r.node; }), el("div", { className: "btns" }, btn("Serialga qo‘shish", function () {
      act(api("POST", "/api/series/" + sid + "/add", { videos: free.map(function (v) { return v.id; }).filter(function (x) { return picked[x]; }) }), "Qo‘shildi").then(function (r) { if (r.note) toast(r.note); openSeries(sid); }).catch(quiet);
    }, "main"), btn("Orqaga", function () { openSeries(sid); }))) : el("section", {}, el("p", {}, "Serialga qo‘shilmagan video yo‘q."), el("div", { className: "btns" }, btn("Orqaga", function () { openSeries(sid); })))]);
  }

  // ---- statistika -----------------------------------------------------------------------
  var T = null;                                               // /api/stats javobi
  function loadStats() { return api("GET", "/api/stats").then(function (d) { T = d; paintLive(); }); }
  function now(id) {
    if (!T || !T.live) return null;
    if (!id) return { n: T.live.viewers, bps: T.live.bps };
    var v = T.live.videos[id] || [0, 0];
    return { n: v[0], bps: v[1] };
  }
  function liveLine(id) { return el("span", { className: "small live", "data-live": id }); }
  function paintLive() {
    if (!T) return;
    document.querySelectorAll(".live[data-live]").forEach(function (n) {
      var id = n.dataset.live, a = now(id), d = T.day[id] || [0, 0, 0], v = T.views[id] || 0;
      var busy = a && !link.down && (a.n || a.bps >= 1e5);
      n.replaceChildren(busy ? el("b", {}, "Hozir " + a.n + " tomoshabin, " + speed(a.bps)) : "",
        v || d[0] ? el("span", {}, "24 soatda " + size(d[0]) + ", jami " + v.toLocaleString("ru") + " ko‘rish") : busy ? "" : "Hali ko‘rilmagan");
    });
    document.querySelectorAll(".figs[data-live]").forEach(function (n) { paintFigures(n); });
    var t = $("content"); if (t) paintContent(t);
  }
  function figures(id) {
    var n = el("div", { className: "figs" + (id ? " four" : ""), "data-live": id || "" });
    n.append(fig("Hozir ko‘ryapti", "n"), fig("Band kanal", "bps"));
    if (id) n.append(fig("24 soatda trafik", "day"), fig("Jami ko‘rishlar", "views"));
    paintFigures(n);
    return n;
  }
  function fig(name, key) { return el("div", { className: "fig " + key }, el("span", { className: "small mute" }, name), el("b", { "data-k": key }, "–"), el("span", { className: "small mute", "data-s": key })); }
  function paintFigures(n) {
    if (!T) return;
    var id = n.dataset.live, a = now(id), set = function (k, v, s) {
      var b = n.querySelector("[data-k=" + k + "]"); if (!b) return;
      b.textContent = v; n.querySelector("[data-s=" + k + "]").textContent = s || "";
    };
    set("n", a ? a.n.toLocaleString("ru") : "–", a ? "" : "Statistika xizmati javob bermayapti");
    set("bps", a ? speed(a.bps) : "–");
    if (id) { set("day", size((T.day[id] || [0])[0])); set("views", (T.views[id] || 0).toLocaleString("ru")); return; }
    var cap = T.capacity * 1e6, L = T.live, used = L && (T.nodes ? L.bps : Math.max(L.bps, L.tx || 0)), old = n.querySelector(".meter");
    if (cap && L) {
      set("bps", speed(L.bps), speed(cap) + (T.nodes ? " umumiy" : "") + " kanalning " + Math.round(used / cap * 100) + "% band");
      if (!old) { old = el("div", { className: "meter" }, el("i")); n.querySelector(".bps b").after(old); }
      old.firstChild.style.width = Math.min(100, used / cap * 100) + "%"; old.classList.toggle("hot", used / cap > 0.85);
    }
    var net = $("net"); if (net) net.textContent = L && L.tx !== null ? (T.nodes ? "Panel serverining o‘z tarmog‘i: chiqish " : "Serverning butun tarmog‘i: chiqish ") + speed(L.tx) + ", kirish " + speed(L.rx) + "." : "";
  }

  // Ikki o'lchov, ikki grafik: kanal va tomoshabinlar bitta vaqt o'qida
  function charts(id) {
    var range = id ? "24h" : "1h", data = null, step = 60, hover = -1, box = el("div", { className: "charts" });
    var bar = el("div", { className: "seg", role: "group", "aria-label": "Davr" }), a = plot("Band kanal", "video", 1, speed), b = plot("Tomoshabinlar", "audio", 2, function (v) { return v.toLocaleString("ru"); });
    var table = el("details", { className: "small", on: { toggle: rows } }, el("summary", {}, "Jadvalda ko‘rish"), el("div", { className: "scroll" }));
    [["1h", "1 soat"], ["24h", "24 soat"], ["7d", "7 kun"], ["30d", "30 kun"]].forEach(function (r) {
      if (id && r[0] === "1h") return;
      bar.append(btn(r[1], function () { range = r[0]; get(); }, "", { "data-r": r[0] }));
    });
    var note = el("p", { className: "small mute" });
    box.append(bar, a.node, b.node, note, table);
    function get() {
      bar.querySelectorAll("button").forEach(function (x) { x.setAttribute("aria-pressed", String(x.dataset.r === range)); });
      box.classList.add("wait");
      var asked = range;
      return api("GET", "/api/stats/history?range=" + range + (id ? "&id=" + encodeURIComponent(id) : "")).then(function (d) {
        if (asked !== range) return;
        data = d.points; step = d.step; hover = -1;
        note.textContent = "Har bir nuqta: " + { 60: "bir daqiqa", 900: "15 daqiqa", 3600: "bir soat", 7200: "2 soat", 21600: "6 soat" }[step] + " ichidagi o‘rtacha kanal va eng ko‘p tomoshabin.";
        box.classList.remove("wait"); a.draw(); b.draw(); rows();
      }).catch(function (e) { box.classList.remove("wait"); toast(e.message); });
    }
    function when(t, full) {
      var d = new Date(t * 1000), hm = ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2);
      var day = d.getDate() + "-" + ["yan", "fev", "mar", "apr", "may", "iyun", "iyul", "avg", "sen", "okt", "noy", "dek"][d.getMonth()];
      return range === "1h" || (range === "24h" && !full) ? hm : full ? day + " " + hm : day;
    }
    function rows() {
      if (!table.open || !data) return;
      table.lastChild.replaceChildren(el("table", {}, el("tr", {}, el("th", {}, "Vaqt"), el("th", {}, "Band kanal"), el("th", {}, "Tomoshabin"), el("th", {}, "Trafik")),
        data.slice().reverse().filter(function (p) { return p[1] || p[2]; }).map(function (p) { return el("tr", {}, el("td", {}, when(p[0], true)), el("td", {}, speed(p[1])), el("td", {}, String(p[2])), el("td", {}, p[3] ? size(p[3]) : "0")); })));
    }
    function plot(name, color, col, fmt) {
      var NS = "http://www.w3.org/2000/svg", head = el("span", { className: "read" }), holder = el("div", { className: "plot " + color, tabIndex: 0, role: "img" });
      var node = el("figure", {}, el("figcaption", {}, el("span", {}, name), head), holder), geo = null;
      function s(tag, at, text) { var n = document.createElementNS(NS, tag); for (var k in at) n.setAttribute(k, at[k]); if (text !== undefined) n.textContent = text; return n; }
      function top(max) {
        if (col === 2) { var m = Math.max(4, max), p = Math.pow(10, Math.floor(Math.log10(m))); return [2, 4, 6, 8, 10].map(function (x) { return x * p; }).filter(function (x) { return x >= m && x % 2 === 0; })[0] || 10 * p; }
        var q = Math.max(1e6, max), z = Math.pow(10, Math.floor(Math.log10(q)));
        return [1, 2, 4, 6, 8, 10].map(function (x) { return x * z; }).filter(function (x) { return x >= q; })[0];
      }
      function draw() {
        if (!data || !holder.clientWidth) return;
        var W = holder.clientWidth, H = 150, L = 0, R = W, T0 = 16, B = H - 20, vals = data.map(function (p) { return p[col]; }), peak = Math.max.apply(null, vals), M = top(peak);
        var x = function (i) { return L + (R - L) * (data.length < 2 ? 0.5 : i / (data.length - 1)); }, y = function (v) { return B - (B - T0) * v / M; };
        var svg = s("svg", { width: W, height: H, viewBox: "0 0 " + W + " " + H, "aria-hidden": "true" });
        [0, 0.5, 1].forEach(function (f) {
          svg.append(s("line", { class: "grid", x1: L, x2: R, y1: y(M * f), y2: y(M * f) }));
          if (f) svg.append(s("text", { x: L, y: y(M * f) - 4 }, fmt(M * f)));
        });
        var n = W < 460 ? 3 : 6;
        for (var k = 0; k < n; k++) {
          var i = Math.round((data.length - 1) * k / (n - 1));
          svg.append(s("text", { x: x(i), y: H - 4, "text-anchor": k === 0 ? "start" : k === n - 1 ? "end" : "middle" }, when(data[i][0])));
        }
        var d = vals.map(function (v, i) { return (i ? "L" : "M") + x(i).toFixed(1) + " " + y(v).toFixed(1); }).join("");
        svg.append(s("path", { class: "area", d: d + "L" + x(data.length - 1) + " " + B + "L" + x(0) + " " + B + "Z" }), s("path", { class: "line", d: d }));
        var cross = s("g", { visibility: "hidden" }), rule = s("line", { class: "rule", y1: T0, y2: B }), dot = s("circle", { r: 5 });
        cross.append(rule, dot); svg.append(cross);
        if (!peak) svg.append(s("text", { x: W / 2, y: (T0 + B) / 2 + 4, "text-anchor": "middle" }, "Bu davrda ko‘rilmagan"));
        holder.replaceChildren(svg);
        holder.setAttribute("aria-label", name + ", eng ko‘pi " + fmt(peak));
        geo = { x: x, y: y, cross: cross, rule: rule, dot: dot, vals: vals, peak: peak }; mark();
      }
      function mark() {
        if (!geo) return;
        var on = hover >= 0 && hover < geo.vals.length;
        geo.cross.setAttribute("visibility", on ? "visible" : "hidden");
        head.replaceChildren();
        if (on) {
          var X = geo.x(hover); geo.rule.setAttribute("x1", X); geo.rule.setAttribute("x2", X); geo.dot.setAttribute("cx", X); geo.dot.setAttribute("cy", geo.y(geo.vals[hover]));
          head.append(el("b", {}, fmt(geo.vals[hover])), " " + when(data[hover][0], true));
        } else head.append("eng ko‘pi ", el("b", {}, fmt(geo.peak)));
      }
      function at(i) { hover = i; a.mark(); b.mark(); }
      holder.addEventListener("pointermove", function (e) { if (!data) return; var r = holder.getBoundingClientRect(); at(Math.max(0, Math.min(data.length - 1, Math.round((e.clientX - r.left) / r.width * (data.length - 1))))); });
      holder.addEventListener("pointerdown", function (e) { holder.dispatchEvent(new PointerEvent("pointermove", e)); });
      holder.addEventListener("pointerleave", function (e) { if (e.pointerType === "mouse") at(-1); });
      holder.addEventListener("blur", function () { at(-1); });
      holder.addEventListener("keydown", function (e) {
        if (!data || (e.key !== "ArrowLeft" && e.key !== "ArrowRight")) return;
        e.preventDefault(); at(hover < 0 ? data.length - 1 : Math.max(0, Math.min(data.length - 1, hover + (e.key === "ArrowLeft" ? -1 : 1))));
      });
      return { node: node, draw: draw, mark: mark };
    }
    var ro = new ResizeObserver(function () { a.draw(); b.draw(); }); ro.observe(box);
    var timer = setInterval(function () { if (!box.isConnected) { clearInterval(timer); ro.disconnect(); return; } if (!document.hidden && hover < 0) get(); }, 60000);
    get();
    return box;
  }

  function pageStats() {
    return [el("div", { className: "top" }, el("h1", {}, "Statistika")), figures(null), el("p", { id: "net", className: "small mute" }),
      S.settings.channel_mbps || S.measured || N && N.nodes.length ? null : el("p", { className: "small mute" }, "Kanalning necha foizi bandligini ko‘rish uchun ", el("a", { href: "#sozlamalar" }, "kanal kengligini kiriting"), "."),
      charts(null), el("h2", { style: "margin:30px 0 8px" }, "Kontent bo‘yicha"),
      el("div", { id: "seekcontent", hidden: true }, seekBox("Kontent qidirish", conQ, function (q) { conQ = q; conN = STEP; paintContent($("content")); })), el("div", { id: "content", className: "rows" })];
  }
  var conQ = "", conN = STEP;
  function paintContent(box) {
    var inSeries = {}, list = [];
    S.series.forEach(function (s) { s.episodes.forEach(function (e) { inSeries[e.video_id] = 1; }); if (s.episodes.length) list.push({ id: "s:" + s.id, title: s.title, open: function () { openSeries(s.id); }, kind: "Serial, " + s.episodes.length + " qism" }); });
    S.videos.forEach(function (v) { if (v.playable && !inSeries[v.id]) list.push({ id: v.id, title: v.title, open: function () { openVideo(v.id); }, kind: "" }); });
    list.forEach(function (x) { var a = now(x.id) || { n: 0, bps: 0 }; x.n = a.n; x.bps = a.bps; x.day = (T.day[x.id] || [0])[0]; x.views = T.views[x.id] || 0; });
    list.sort(function (a, b) { return b.n - a.n || b.bps - a.bps || b.day - a.day || b.views - a.views || (a.title < b.title ? -1 : 1); });
    $("seekcontent").hidden = list.length < 9 && !conQ;
    var total = list.length, m = seek(conQ); if (conQ.trim()) list = list.filter(function (x) { return m(x.title); });
    var left = list.length - conN; list = list.slice(0, conN);
    var key = JSON.stringify([list, left, conQ]); if (box.dataset.key === key) return; box.dataset.key = key;
    if (!list.length) return box.replaceChildren(el("p", { className: "mute", style: "padding:14px 0" }, total ? "“" + conQ.trim() + "” bo‘yicha topilmadi." : "Hali tayyor video yo‘q."));
    box.replaceChildren.apply(box, list.map(function (x) {
      function cell(name, v, on) { return el("span", { className: on ? "on" : "" }, el("small", {}, name), v); }
      return el("button", { type: "button", className: "stat", on: { click: x.open } }, el("b", {}, x.title, x.kind ? el("small", { className: "mute" }, " " + x.kind) : null),
        cell("Hozir", String(x.n), x.n), cell("Kanal", x.bps ? speed(x.bps) : "0", x.bps), cell("24 soatda", x.day ? size(x.day) : "0"), cell("Ko‘rishlar", x.views.toLocaleString("ru")));
    }).concat(left > 0 ? el("div", { className: "btns more" }, btn("Yana ko‘rsatish (" + left + " ta qoldi)", function () { conN += STEP; paintContent(box); })) : []));
  }

  // ---- yangilash --------------------------------------------------------------------------
  var U = null, upd = { busy: false, error: "", text: "" };
  // Server bosqich foizini yuboradi, chiziq esa keyingi bosqichgacha sekin yurib turadi: panel qayta ishga tushayotganda ham qotmaydi
  var prog = null;
  function setProg(job) {
    var from = job.percent || 1, to = job.until || from;
    if (prog && prog.from === from && prog.back === !!job.back) return;
    prog = { from: from, to: to, at: Date.now(), text: job.message || "Yangilanyapti", back: !!job.back, last: prog && prog.back === !!job.back ? prog.last : 0 };
  }
  function progNow() {
    return prog.last = Math.max(prog.last, prog.from + (prog.to - prog.from) * (1 - Math.exp((prog.at - Date.now()) / 9000)));
  }
  function progBar() {
    var p = Math.floor(progNow()), i = el("i"); i.style.width = p + "%";
    return el("div", { id: "updbar", className: "updbar" + (prog.back ? " back" : p >= 100 ? " done" : "") },
      el("div", {}, el("span", { role: "status" }, prog.text), el("b", {}, p + "%")),
      el("div", { className: "track", role: "progressbar", "aria-label": "Yangilash", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": p }, i));
  }
  setInterval(function () {
    var box = $("updbar"); if (!box || !prog) return;
    var p = Math.floor(progNow());
    box.className = "updbar" + (prog.back ? " back" : p >= 100 ? " done" : "");
    if (box.querySelector("span").textContent !== prog.text) box.querySelector("span").textContent = prog.text;
    box.querySelector("b").textContent = p + "%"; box.querySelector("i").style.width = p + "%";
    box.querySelector(".track").setAttribute("aria-valuenow", p);
  }, 250);
  function loadUpdate(fresh) { return api("GET", "/api/update" + (fresh ? "?fresh=1" : "")).then(function (d) { U = d; if (d.job.state === "running" && !upd.busy) follow(0); draw(); return d; }); }
  function updateNote() {
    return U && U.newer ? el("div", { className: "note" }, el("span", {}, "Yangi versiya bor: " + U.latest), el("a", { href: "#sozlamalar" }, "Ko‘rish")) : null;
  }
  function versionBlock() {
    if (!U) return null;
    return el("div", { className: "field", id: "version" }, el("h2", {}, U.newer ? "Yangi versiya: " + U.latest : "Versiya"),
      el("p", { className: "small mute" }, "Sizda Tasma " + U.version + (U.newer ? " o‘rnatilgan." : U.error ? "." : ", bu eng yangisi.")),
      U.newer && U.notes.length ? el("ul", { className: "notes" }, U.notes.map(function (n) { return el("li", {}, n); })) : null,
      U.newer ? el("p", { className: "small mute" }, "Videolar, seriallar, domenlar va parol joyida qoladi. Avval zaxira nusxa olinadi, yangi versiya ishlamasa, avvalgisi o‘zi qaytadi.") : null,
      (upd.error || U.error) && el("p", { className: "err small", role: "alert" }, upd.error || U.error),
      upd.busy && prog ? [progBar(), el("p", { className: "small mute" }, "Bir-ikki daqiqa davom etadi. Ko‘rilayotgan videolar uzilmaydi.")] : el("div", { className: "btns" }, U.newer ? btn("Yangilash", startUpdate, "main")
        : btn("Yangi versiyani tekshirish", function () { loadUpdate(true).then(function (d) { if (!d.newer && !d.error) toast("Sizda eng yangi versiya"); draw(true); }).catch(function (e) { toast(e.message); }); })));
  }
  function startUpdate() {
    if (!confirm("Tasma " + U.latest + " versiyaga yangilansinmi? Panel bir necha soniya ochilmay turadi. Tayyorlanayotgan video uzilmaydi.")) return;
    var before = U.job.at || 0;
    api("POST", "/api/update").then(function () { follow(before); }).catch(function (e) { upd.error = e.message; draw(true); });
  }
  async function follow(before) {
    prog = null; setProg({ percent: 1, until: 3, message: "Yangilash boshlandi" });
    upd = { busy: true, error: "", text: "" }; draw(true);
    var end = Date.now() + 1200000, r, d;
    while (Date.now() < end) {
      await new Promise(function (ok) { setTimeout(ok, 1000); });
      try { r = await fetch("/api/update", { cache: "no-store" }); if (!r.ok) continue; d = await r.json(); } catch (e) { continue; }
      if (d.job.state === "running" && d.job.percent) setProg(d.job);
      if (d.job.state === "running" || !(d.job.at > before)) continue;
      if (d.job.state === "ok") { setProg({ percent: 100, until: 100, message: "Tayyor: Tasma " + d.version }); setTimeout(function () { location.reload(); }, 1500); return; }
      U = d; upd = { busy: false, text: "", error: d.job.message || "Yangilash tugamadi. Serverda “sudo tasma logs” sababini ko‘rsatadi." }; draw(true); return;
    }
    upd = { busy: false, text: "", error: "Yangilash juda uzoq davom etdi. Serverda “sudo tasma logs” sababini ko‘rsatadi." }; draw(true);
  }
  (function tock() {                                        // jonli raqamlar: sahifa ko'rinib turganda 3 soniyada bir
    var seen = !document.hidden && (!T || document.querySelector("[data-live]"));
    (seen ? loadStats().catch(quiet) : Promise.resolve()).then(function () { setTimeout(tock, 3000); });
  })();
  loadUpdate().catch(quiet); setInterval(function () { if (!upd.busy) loadUpdate().catch(quiet); }, 3600000);

  // ---- serverlar -----------------------------------------------------------------------------
  var N = null;                                               // /api/nodes javobi
  // Videolar qayerda turadi: bitta savol. Qolgan sozlamalar javobga qarab chiqadi, bir-biriga zid tanlov bo'lmaydi
  function paintStore() {
    var box = $("store"), D = N.store, all = N.nodes.filter(function (n) { return n.state !== "new"; }), k = all.length;
    var mode = N.copies < 0 ? "main" : N.main.role === "none" ? "away" : "both";
    if (!box) return;
    var key = JSON.stringify([mode, N.copies, N.main.role, k, D.away, Math.round(D.back / 1e8), Math.round(D.here / 1e8), Math.round(D.room / 1e9)]);
    var tight = D.back > D.room, wide = k > 1 ? "boshqa serverlar" : k && all[0].name, Wide = first(wide);
    paintGoing(mode, wide, tight);
    if (box.dataset.key === key || box.contains(document.activeElement) && document.activeElement.tagName === "SELECT") return;
    box.dataset.key = key;
    if (!k) return box.replaceChildren(el("h2", {}, "Videolar qayerda tursin?"), el("p", { className: "small mute" }, "Hozircha hammasi shu serverda. Boshqa server qo‘shsangiz, qayerda turishini shu yerda tanlaysiz."));
    function save(d) { delete box.dataset.key; return act(api("PATCH", "/api/settings", d), "Saqlandi").then(loadNodes, function () { loadNodes(); }); }
    function choose(to) {
      var ask = { main: D.away ? D.away + " ta video (" + size(D.back) + ") avval panel serveriga qaytariladi. Keyin " + wide + "dagi nusxalar o‘chiriladi." : Wide + "dagi doimiy nusxalar o‘chiriladi, bo‘laklar kerak bo‘lganda paneldan olinadi.",
        both: D.away ? D.away + " ta video (" + size(D.back) + ") panel serveriga ham qaytariladi." : "",
        away: "Panel serveridan " + size(D.here) + " atrofida joy bo‘shaydi. Har bir video " + wide + "da to‘liq tayyor bo‘lgandan keyingina paneldan o‘chiriladi." + (k < 2 ? " " + all[0].name + " ishlamay qolsa, videolar ochilmaydi." : "") }[to];
      if (ask && !confirm(ask + " Davom etilsinmi?")) { delete box.dataset.key; return paintStore(); }
      save({ copies: to === "main" ? -1 : N.copies < 0 ? 1 : N.copies, main_role: to === "away" ? "none" : N.main.role === "none" ? "backup" : N.main.role });
    }
    function way(to, title, text, stop) {
      return el("label", { className: "way" + (stop ? " off" : "") }, el("input", { type: "radio", name: "store", checked: mode === to, disabled: !!stop, on: { change: function () { choose(to); } } }),
        el("span", {}, el("b", {}, title), el("span", { className: "small mute" }, text), stop ? el("span", { className: "small err" }, stop) : null));
    }
    function pick(label, keyName, value, opts) {
      return el("label", {}, label, el("select", { on: { change: function () { var d = {}; d[keyName] = this.value; this.blur(); save(d); } } }, opts.map(function (o) { return el("option", { value: o[0], selected: String(o[0]) === String(value) }, o[1]); })));
    }
    var full = tight ? "Panel diskida joy yetmaydi: " + size(D.back) + " kerak, " + (D.room > 0 ? size(D.room) : "0 MB") + " bor." : "", many = [1, 2, 3].filter(function (x) { return x < k || x === N.copies; }).map(function (x) { return [x, x + " ta serverda, qolganlari kesh"]; });
    box.replaceChildren.apply(box, [el("h2", {}, "Videolar qayerda tursin?"),
      way("main", "Panel serverida", Wide + " kesh bo‘lib ishlaydi: ko‘rilayotgan bo‘lakni paneldan bir marta olib, hammaga o‘zi uzatadi.", mode !== "main" && full),
      way("both", "Panelda ham, " + wide + "da ham", "Biri ishlamay qolsa, video ikkinchisidan ochiladi.", mode === "away" && full),
      way("away", "Faqat " + wide + "da", "Panel diski bo‘shaydi, u faqat boshqaruv va tayyorlash bilan shug‘ullanadi."),
      mode !== "main" && k > 1 ? pick("Har bir video nechta serverda tursin", "copies", N.copies, many.concat([[0, "Hammasida"]])) : null,
      mode !== "away" ? pick("Panel serveri tomoshabinga uzatsinmi", "main_role", N.main.role, [["backup", "Faqat " + wide + " ishlamasa yoki to‘lib qolsa"], ["stream", mode === "main" ? "Ha, avval panel, u to‘lib borsa " + wide : "Ha, " + wide + " bilan teng"]]) : null,
      el("div", { id: "going" })].filter(Boolean));
    paintGoing(mode, wide, tight);
  }
  // Ko'chish borishi: panelga qaytayotgani, qolgani va boshqa serverlardan o'chadigan nusxalar
  function paintGoing(mode, wide, tight) {
    var box = $("going"), D = N.store, left = N.nodes.reduce(function (a, n) { return a + n.ready; }, 0); if (!box) return;
    var bar = el("i"); bar.style.width = (D.pull ? D.pull.part * 100 : 0) + "%";
    box.replaceChildren.apply(box, mode === "away" || !D.away && !(mode === "main" && left) ? [] : [
      D.pull ? el("div", { className: "copyrow" }, el("b", {}, "Panelga ko‘chirilyapti: " + D.pull.title), el("span", { className: "small mute" }, Math.floor(D.pull.part * 100) + "%"), el("div", { className: "lane" }, bar)) : null,
      D.away ? el("p", { className: "small " + (tight ? "err" : "mute") }, "Panelda hali yo‘q: " + D.away + " ta video, " + size(D.back) + ". " + (tight ? "Panel diskida joy yetmayapti, sig‘maganlari " + wide + "da qoladi." : "Bittalab ko‘chiriladi.")) : null,
      mode === "main" && left ? el("p", { className: "small mute" }, first(wide) + "da hali " + left + " ta nusxa bor. Har biri panelga to‘liq kelgandan keyin o‘chadi.") : null].filter(Boolean));
  }
  function first(w) { return w === "boshqa serverlar" ? "Boshqa serverlar" : w; }        // server nomi bosh harfga aylantirilmaydi
  function pageServers() {
    setTimeout(loadNodes, 0);
    return [el("div", { className: "top" }, el("h1", {}, "Serverlar"), el("div", {}, btn("Server qo‘shish", addNode, "main"))),
      el("p", { className: "small mute", style: "max-width:62ch;margin-bottom:16px" }, "Tomoshabin qaysi serverga borishi o‘zi hal bo‘ladi: birining kanali 60% dan oshsa yoki amalda yetishmay qolsa, boshqalari ham ulanadi. Haqiqiy tezlikni serverlar bir-biridan ikki soniya fayl olib o‘lchaydi: haftada bir marta va biror server sekinlashgandek ko‘ringanda. Server o‘chsa yoki sekinlashsa, player qotmasdan boshqasiga o‘tadi."),
      el("div", { id: "nodes", className: "rows" }),
      el("section", { id: "store", className: "field" })];
  }
  function loadNodes() { return api("GET", "/api/nodes").then(function (d) { N = d; paintNodes(); }).catch(quiet); }
  function gauge(name, part, text) {
    var i = el("i"); i.style.width = Math.min(100, Math.max(0, part * 100)) + "%";
    return el("span", { className: "gauge" }, el("small", { className: "mute" }, name), el("span", { className: "meter" + (part > 0.85 ? " hot" : "") }, i), el("span", {}, text));
  }
  // Protsessor va xotira. Server javob bermayotgan yoki hali yangilanmagan bo'lsa, chiziqcha turadi
  function diskText(d) {                                      // telefonda bir qatorga sig'sin: 61 GB bo'sh / 100 GB
    function short(b) { return b >= 1099511627776 ? num(b / 1099511627776, 1) + " TB" : b >= 10737418240 ? Math.round(b / 1073741824) + " GB" : size(b); }
    return short(d.free) + " bo‘sh / " + short(d.total);
  }
  function loadGauges(l) {
    l = l || {};
    return [gauge("CPU", (l.cpu || 0) / 100, l.cpu === undefined ? "–" : l.cpu + "% band, " + l.cores + " yadro"),
      gauge("RAM", l.total ? l.ram / l.total : 0, l.total ? size(l.ram) + " / " + size(l.total) : "–")];
  }
  // Kanal: yozilgan raqam sotuvchining va'dasi, boshqa server o'lchagani undan ustun. L – jonli ko'rsatkich, x – server yozuvi
  function channel(L, x) {
    var cap = x.real || 0, used = Math.max(L.bps, L.tx || 0);
    return gauge("Kanal", cap ? used / cap : 0, speed(used) + (x.capacity || x.limit || x.measured ? " / " + speed(cap) : ""));
  }
  function limitNote(x, more) {
    if (x.strain) return el("span", { className: "small err wide" }, "Server hozir yetishtira olmayapti: boshqa server undan fayl olib ko‘rdi, " + speed(x.speed) + " chiqdi. " + (more ? "Yangi tomoshabinlar boshqa serverlarga yuborilyapti." : "Yana bitta server ulasangiz, tomoshabinlar bo‘linadi."));
    if (x.far) return el("span", { className: "small mute wide" }, "Serverning o‘zi joyida, lekin oxirgi 5 daqiqada " + x.far + " ta tomoshabinga undan sekin yetib bordi. Yangilari boshqa serverlarga yuborilyapti.");
    if (x.limit && x.limit < (x.measured || 1e12) * 0.95) return el("span", { className: "small mute wide" }, "Yaqinda sekinlashgan edi, hozir joyida. Ehtiyot uchun bir muddat " + speed(x.limit) + " gacha yuklanadi.");
    return x.capacity && x.measured ? el("span", { className: "small mute wide" }, "Siz qo‘ygan cheklov: " + speed(x.capacity * 1e6) + ".") : null;
  }
  // Tezlikni hozir o'lchash: boshqa server undan ikki soniya fayl oladi
  function measureLine(x, id, who) {
    return el("div", { className: "measure" }, el("span", { className: "small mute" }, x.checking ? "O‘lchanyapti, 10–40 soniya oladi…" : x.missed ? "Oxirgi o‘lchash chiqmadi: server javob bermadi yoki band edi." :
      x.measured ? who + " undan " + speed(x.measured) + " tezlikda fayl oldi, " + (N.now - x.measured_at < 90 ? "hozirgina." : (N.now - x.measured_at > 172800 ? Math.floor((N.now - x.measured_at) / 86400) + " kun" : span(N.now - x.measured_at)) + " oldin.") : "Haqiqiy tezligi hali o‘lchanmagan."),
      el("button", { type: "button", className: "link small", disabled: !!x.checking, on: { click: function (e) {
        e.stopPropagation(); this.disabled = true;
        act(api("POST", "/api/nodes/" + id + "/measure"), "O‘lchash boshlandi").then(loadNodes, loadNodes);
      } } }, x.measured || x.missed ? "Qayta o‘lchash" : "Tezligini o‘lchash"));
  }
  function nodeState(n) {
    if (n.state === "new") return ["wait", "Ulanishi kutilyapti"];
    if (!n.heard) return ["bad", n.seen ? "Aloqa yo‘q, " + span(N.now - n.seen) + "dan beri" : "Aloqa yo‘q"];
    if (!n.https) return ["bad", "SSL yo‘q: " + n.domain + " DNS’da shu serverga yo‘naltirilganini tekshiring"];
    if (n.state === "drain") return ["wait", n.sole ? "Bo‘shatilyapti, " + n.sole + " ta video ko‘chishi qoldi" : "Bo‘shatildi, olib tashlash mumkin"];
    if (n.state === "paused") return ["wait", "To‘xtatib turilgan, yangi tomoshabin yuborilmaydi"];
    return ["good", "Ishlayapti"];
  }
  function paintNodes() {
    var box = $("nodes");
    if (N && sheet.open && sheet.dataset.node) paintNodeSheet();
    if (!box || !N) return;
    paintStore();
    var m = N.main, live = m.live || { viewers: 0, bps: 0 }, d = S.disk;
    box.replaceChildren.apply(box, N.nodes.map(function (n) {
      var st = nodeState(n), L = n.live || { viewers: 0, bps: 0 };
      return el("div", { className: "nodebox" }, el("button", { type: "button", className: "node", on: { click: function () { openNode(n.id); } } }, el("b", {}, n.name),
        el("span", { className: "state " + st[0] }, st[1]),
        n.state === "new" ? null : el("span", { className: "gauges" }, channel(L, n),
          gauge("Disk", n.disk.total ? 1 - n.disk.free / n.disk.total : 0, n.disk.total ? diskText(n.disk) : "–"), loadGauges(n.load)),
        n.online ? limitNote(n, true) : null,
        n.state === "new" ? null : el("span", { className: "small mute wide" }, L.viewers + " tomoshabin, " + n.ready + " ta doimiy nusxa" +
          (n.coming ? ", yana " + n.coming + " tasi ko‘chirilyapti (ustiga bosing)" : "") + (n.failed ? ", " + n.failed + " tasida xato: " + n.error : ""))),
        n.online ? measureLine(n, n.id, "Panel serveri") : null);
    }).concat(el("div", { className: "node" }, el("b", {}, "Panel serveri"),
      el("span", { className: "state " + (N.nodes.length && m.role !== "stream" ? "wait" : "good") }, !N.nodes.length || m.role === "stream" ? "Ishlayapti" : m.role === "none" ? "Faqat boshqaruv va tayyorlash" : N.copies < 0 ? "Fayllar shu yerda, uzatishda zaxira" : "Zaxirada"),
      el("span", { className: "gauges" }, channel(live, m),
        gauge("Disk", 1 - d.free / d.total, diskText(d)), loadGauges(m.load)), limitNote(m, N.nodes.some(function (n) { return n.online && n.state === "active"; })),
      m.load && m.load.cpu > 85 && S.videos.some(function (v) { return v.status === "processing"; }) ? el("span", { className: "small mute wide" }, "Video tayyorlanyapti, shuning uchun CPU band. Bu odatiy hol, ko‘rishga deyarli ta’sir qilmaydi.") : null,
      el("span", { className: "small mute wide" }, live.viewers + " tomoshabin, " + m.videos + " ta video"),
      m.alone || m.role === "none" ? null : measureLine(m, "main", "Boshqa server"))));
  }
  function addNode() {
    if (!N || !N.ready) return N ? toast("Avval “Domenlar” bo‘limida panel domenini ulang.") : loadNodes().then(addNode);
    var d = el("input", { placeholder: "n1.sayt.uz", inputMode: "url", autocapitalize: "none", autocomplete: "off", spellcheck: false, name: "domain" });
    show("Server qo‘shish", [el("form", { id: "addnode", className: "stack", on: { submit: function (e) {
      e.preventDefault();
      act(api("POST", "/api/nodes", { domain: d.value })).then(function (r) { return loadNodes().then(function () { openNode(r.id, r.command); }); }).catch(quiet);
    } } },
      el("p", {}, "Toza Ubuntu 22.04, 24.04 yoki 26.04 server oling va unga alohida domen yo‘naltiring: DNS’da A yozuvi, qiymati yangi serverning IP manzili."),
      el("label", {}, "Serverning domeni", d), el("div", {}, el("button", { className: "main" }, "Davom etish")))]);
  }
  function openNode(id, command) {
    var n = byId(N.nodes, id); if (!n) return;
    var name = el("input", { value: n.name, maxLength: 60 }), cap = el("input", { type: "number", min: 1, inputMode: "numeric", value: n.capacity || "", placeholder: "cheklovsiz" });
    function patch(d, done) { return act(api("PATCH", "/api/nodes/" + id, d), done).then(loadNodes).catch(quiet); }
    function drop(force) {
      api("DELETE", "/api/nodes/" + id + (force ? "?force=1" : "")).then(function () { toast("Server olib tashlandi"); sheet.close(); loadNodes(); }).catch(function (e) { toast(e.message); });
    }
    show(n.name, [el("section", { id: "nodestate" }), n.state === "new" ? null : el("section", { id: "nodevideos" }),
      command ? el("section", { id: "command" }, el("h2", {}, "Yangi serverda shu buyruqni ishga tushiring"),
        el("textarea", { readOnly: true, rows: 5, value: command, "aria-label": "O‘rnatish buyrug‘i", on: { focus: function () { this.select(); } } }),
        el("div", { className: "btns" }, btn("Nusxalash", function () { copy(command); }, "main")),
        el("p", { className: "small mute" }, "Buyruq bir marta ishlaydi va 24 soat amal qiladi. 3–5 daqiqada server o‘zi ulanadi va yuklamani bo‘lisha boshlaydi."))
        : el("div", {}, btn(n.state === "new" ? "O‘rnatish buyrug‘ini olish" : "Qayta o‘rnatish buyrug‘ini olish", function () {
          if (n.state !== "new" && !confirm("Bu server qaytadan o‘rnatilsa kerak bo‘ladi. Yangi buyruq ishga tushgach, eski o‘rnatish paneldan uziladi. Davom etilsinmi?")) return;
          api("POST", "/api/nodes/" + id + "/command").then(function (r) { openNode(id, r.command); }).catch(function (e) { toast(e.message); });
        })),
      n.state === "new" ? null : el("form", { className: "stack", on: { submit: function (e) { e.preventDefault(); patch({ name: name.value, capacity: cap.value }, "Saqlandi"); } } },
        el("label", {}, "Nomi", name), el("label", {}, "Cheklov, Mbit/s (ixtiyoriy)", cap), el("p", { className: "small mute" }, "Bo‘sh tursa, server o‘lchangan tezligigacha ishlatiladi. Tarifda trafik cheklangan bo‘lsa yoki kanalning bir qismi boshqa ishga kerak bo‘lsa, yozing: 1 Gbit/s = 1000."), el("div", {}, el("button", {}, "Saqlash"))),
      n.state === "new" ? el("div", {}, btn("Bekor qilish", function () { drop(true); }, "danger")) : el("section", {}, el("h2", {}, "Serverni to‘xtatish"),
        el("p", { className: "small mute" }, "Ta’mirlash uchun vaqtincha to‘xtating. Butunlay voz kechish uchun avval bo‘shating: faqat shu yerdagi videolar boshqa serverga ko‘chadi, keyin olib tashlaysiz."),
        el("div", { className: "btns" },
          n.state === "active" ? btn("Vaqtincha to‘xtatish", function () { patch({ state: "paused" }, "Yangi tomoshabin yuborilmaydi").then(function () { openNode(id); }); })
            : btn("Yana ishga qo‘shish", function () { patch({ state: "active" }, "Server yana ishlayapti").then(function () { openNode(id); }); }, "main"),
          n.state !== "drain" ? btn("Bo‘shatish", function () { patch({ state: "drain" }, "Videolar ko‘chirilyapti").then(function () { openNode(id); }); }) : null,
          btn("Olib tashlash", function () {
            var x = byId(N.nodes, id) || n;
            if (x.sole) { if (confirm(x.sole + " ta video FAQAT shu serverda turibdi va u bilan birga yo‘qoladi. Avval “Bo‘shatish”ni bosgan ma’qul. Baribir olib tashlansinmi?")) drop(true); }
            else if (confirm(n.name + " olib tashlansinmi? Undagi videolarning nusxasi boshqa serverlarda bor.")) drop(false);
          }, "danger")))], { id: "n:" + id, title: n.name, again: function () { openNode(id); } });
    sheet.dataset.node = id; paintNodeSheet();
  }
  // Serverdagi videolar: avval ketayotgani, keyin navbat, xato, to'xtatilgan, oxirida tayyorlari (yig'ilgan holda)
  function nodeVideos(id) {
    return api("GET", "/api/nodes/" + id + "/videos").then(function (d) {
      var box = $("nodevideos"), key = JSON.stringify(d.videos);
      if (!box || sheet.dataset.node !== id || box.dataset.key === key) return;
      box.dataset.key = key;
      var was = box.querySelector("details"), open = was && was.open, typed = box.querySelector("input[type=search]"), text = typed ? typed.value : "";
      if (typed && typed === document.activeElement) { delete box.dataset.key; return; }       // qidirilyapti: keyingi safar yangilanadi
      function of(f) { return d.videos.filter(f); }
      var move = of(function (v) { return v.state === "copy"; }), wait = of(function (v) { return v.state === "wait"; }), bad = of(function (v) { return v.state === "error"; }),
        held = of(function (v) { return v.hold && v.state !== "ready"; }), ready = of(function (v) { return v.state === "ready"; });
      function set(url, on, done) { act(api("POST", url, { hold: on }), done).then(function () { nodeVideos(id); }).catch(quiet); }
      function line(v, text, cls, more) {
        return el("div", { className: "copyrow" }, el("button", { type: "button", className: "link", on: { click: function () { openVideo(v.id); } } }, v.title), v.part ? el("span", { className: "small mute" }, v.part) : null,
          el("span", { className: "small " + (cls || "mute") }, text), more);
      }
      function stop(v) { return el("div", { className: "btns" }, btn("To‘xtatish", function () { set("/api/videos/" + v.id + "/copies", true, "Ko‘chirish to‘xtatildi"); }, "danger")); }
      function done() { var rows = ready.map(function (v) { return { text: v.title + " " + (v.part || ""), node: line(v, size(v.size)) }; }); return sifter(rows, false, text).concat(rows.map(function (r) { return r.node; })); }
      box.replaceChildren.apply(box, [el("h2", {}, "Bu serverdagi videolar"),
        !d.videos.length ? el("p", { className: "small mute" }, N && N.copies < 0 ? "To‘liq nusxa ko‘chirilmaydi, bu server faqat kesh orqali uzatadi." : "Hali video yo‘q. Yangi videolar tayyor bo‘lgach o‘zi ko‘chiriladi.") : null]
        .concat(move.map(function (v) { var bar = el("i"); bar.style.width = v.progress * 100 + "%"; return line(v, "Ko‘chirilyapti: " + Math.floor(v.progress * 100) + "%, " + size(v.size), "", [el("div", { className: "lane" }, bar), stop(v)]); }),
          wait.map(function (v) { return line(v, "Navbatda, " + size(v.size), "", stop(v)); }),
          bad.map(function (v) { return line(v, "Xato: " + v.error + " 10 daqiqada o‘zi qayta uriniladi.", "err", stop(v)); }),
          held.map(function (v) { return line(v, "Ko‘chirish to‘xtatilgan, kesh orqali uzatiladi", "", el("div", { className: "btns" }, btn("Yoqish", function () { set("/api/videos/" + v.id + "/copies", false, "Bir necha soniyada boshlanadi"); }))); }),
          move.length + wait.length + bad.length > 1 || held.length > 1 ? el("div", { className: "btns" },
            move.length + wait.length + bad.length > 1 ? btn("Hamma ko‘chirishni to‘xtatish", function () { if (confirm("Hamma serverga ko‘chirish to‘xtatilsinmi? Videolar ochilaveradi: serverlar ularni kesh orqali uzatadi.")) set("/api/copies", true, "To‘xtatildi"); }, "danger") : null,
            held.length > 1 ? btn("To‘xtatilganlarini yoqish", function () { set("/api/copies", false, "Bir necha soniyada boshlanadi"); }) : null) : null,
          ready.length ? el("details", { open: !!open || ready.length < 6 }, el("summary", {}, "Tayyor: " + ready.length + " ta, " + size(ready.reduce(function (a, v) { return a + v.size; }, 0))), done()) : null)
        .filter(Boolean));
    }).catch(quiet);
  }
  function paintNodeSheet() {
    var n = byId(N.nodes, sheet.dataset.node), box = $("nodestate"); if (!n || !box) return;
    var st = nodeState(n), L = n.live || { viewers: 0, bps: 0 };
    box.replaceChildren(el("p", { className: "state " + st[0] }, st[1]));
    if (n.state !== "new") box.append(channel(L, n), (n.strain || n.far || n.limit) && limitNote(n, true) || "", n.online ? measureLine(n, n.id, "Panel serveri") : "", gauge("Disk", n.disk.total ? 1 - n.disk.free / n.disk.total : 0, n.disk.total ? diskText(n.disk) : "–"), loadGauges(n.load)[0], loadGauges(n.load)[1],
      el("p", { className: "small mute" }, n.domain + ", Tasma " + (n.version || "?") + ". " + L.viewers + " tomoshabin, " + n.ready + " ta doimiy nusxa" + (n.coming ? ", " + n.coming + " tasi ko‘chirilyapti" : "") + "."));
    if (n.state !== "new") { var c = $("command"); if (c && n.online) c.remove(); nodeVideos(n.id); }
  }
  sheet.addEventListener("close", function () { delete sheet.dataset.node; });
  (function beat() { ($("nodes") || sheet.dataset.node) && !document.hidden ? loadNodes().then(again) : again(); function again() { setTimeout(beat, 3000); } })();
  function copiesBlock(id) {
    var box = el("section", { id: "vcopies" });
    function busy(d) { return d.copies.some(function (k) { return k.state !== "ready"; }); }
    function hold(on) {
      if (on && !confirm("To‘liq nusxani ko‘chirish to‘xtatilsinmi? Video ochilaveradi: boshqa serverlar uni kesh orqali uzatadi.")) return;
      api("POST", "/api/videos/" + id + "/copies", { hold: on }).then(function () { toast(on ? "Ko‘chirish to‘xtatildi" : "Bir necha soniyada boshlanadi"); get(); if (!on) setTimeout(get, 12000); }).catch(function (e) { toast(e.message); });
    }
    function get() {
      api("GET", "/api/videos/" + id + "/copies").then(function (d) {
        if (!d.nodes) return box.remove();
        var word = { ready: "tayyor", wait: "navbatda", copy: "ko‘chirilyapti", error: "xato" };
        box.replaceChildren(el("h2", {}, "Qaysi serverlarda"), el("ul", { className: "notes" }, d.copies.map(function (k) {
          return el("li", {}, k.name + ": " + word[k.state] + (k.state === "copy" ? " " + Math.floor(k.progress * 100) + "%" : "") + (k.error ? " (" + k.error + ")" : ""));
        }), d.local ? el("li", {}, "Panel serveri: tayyor") : null), el("p", { className: "small mute" }, d.hold ? "To‘liq nusxasi boshqa serverlarga ko‘chirilmaydi. Ular bu videoni kesh orqali uzataveradi: bo‘laklarini kerak bo‘lganda shu serverdan oladi." : "Bu doimiy nusxalar. Yuklama oshsa, boshqa serverlar ham bu videoni kesh orqali uzatadi."),
          el("div", { className: "btns" }, d.hold ? btn("Ko‘chirishni yoqish", function () { hold(false); }) : busy(d) ? btn("Ko‘chirishni to‘xtatish", function () { hold(true); }, "danger") : null));
        if (busy(d)) { clearTimeout(box.t); box.t = setTimeout(function () { if (box.isConnected) get(); }, 4000); }
      }).catch(quiet);
    }
    get();
    return box;
  }

  // ---- domenlar ----------------------------------------------------------------------
  // Panel domeni va tomoshabinlar uchun domen: har birining o'z formasi
  var srv = { panel: { domain: "", email: "", text: "", error: "" }, video: { domain: "", email: "", text: "", error: "" }, busy: "" };
  function pageDomains() {
    var i = el("input", { placeholder: "sayt.uz", inputMode: "url", autocapitalize: "none", autocomplete: "off", spellcheck: false, "aria-label": "Ruxsat beriladigan sayt" });
    return [el("div", { className: "top" }, el("h1", {}, "Domenlar")),
      el("section", { id: "sites", className: "block" }, el("h2", {}, "Video ochiladigan saytlar"),
        el("p", { className: "small mute" }, "Video faqat shu saytlarda ko‘rinadi. sayt.uz qo‘shilsa, www.sayt.uz va m.sayt.uz ham ishlaydi."),
        el("form", { className: "inline", on: { submit: function (e) { e.preventDefault(); act(api("POST", "/api/domains", { domain: i.value }), "Domen qo‘shildi").then(function () { i.value = ""; draw(true); }).catch(quiet); } } }, i, el("button", { className: "main" }, "Qo‘shish")),
        el("div", {}, S.domains.length ? S.domains.map(function (d) {
          return el("div", { className: "line" }, el("b", {}, d), btn("O‘chirish", function () {
            if (confirm(d + " olib tashlansinmi? U yerda videolar ochilmay qoladi.")) act(api("DELETE", "/api/domains/" + encodeURIComponent(d)), "Domen olib tashlandi").catch(quiet);
          }, "danger"));
        }) : el("p", { className: "mute" }, "Hali sayt yo‘q. Hozircha videolar faqat shu panelda ochiladi."))),
      serverBlock("panel"), serverBlock("video")];
  }

  function serverBlock(kind) {
    var s = S.server, v = srv[kind], video = kind === "video", live = video ? s.video_https : s.https, name = video ? s.video : s.domain, sample = video ? "video.sayt.uz" : "panel.sayt.uz";
    var d = el("input", { value: v.domain, placeholder: sample, inputMode: "url", autocapitalize: "none", autocomplete: "off", spellcheck: false, disabled: !!srv.busy, on: { input: function () { v.domain = this.value; } } }),
      m = el("input", { type: "email", value: v.email, placeholder: "email@sayt.uz", autocomplete: "email", disabled: !!srv.busy, on: { input: function () { v.email = this.value; } } });
    var form = el("form", { id: "server-" + kind, className: "stack", on: { submit: function (e) { e.preventDefault(); connect(kind, live); } } },
      el("ol", { className: "small mute" }, el("li", {}, "Domen sozlamalarida A yozuvini qo‘shing" + (s.ip ? ", qiymati: " + s.ip : " va uni shu serverning IP manziliga yo‘naltiring") + "."),
        el("li", {}, "Domenni shu yerga yozib, “Ulash”ni bosing. SSL sertifikat o‘zi olinadi.")),
      el("label", {}, "Domen", d), video ? null : el("label", {}, "Email, SSL xabarlari uchun (ixtiyoriy)", m),
      v.error && el("p", { className: "err", role: "alert" }, v.error), v.text && el("p", { role: "status" }, v.text),
      el("div", {}, el("button", { className: live ? "" : "main", disabled: !!srv.busy }, srv.busy === kind ? "Ulanyapti…" : "Ulash")));
    var about = video
      ? live ? "Saytga qo‘yiladigan havolalar shu domenda. Bu domenda panel ochilmaydi, faqat video."
        : s.https ? "Ixtiyoriy. Havolalar panel domenida emas, alohida domenda bo‘ladi (masalan video.sayt.uz yoki cdn.sayt.uz), tomoshabinlar panel manzilini ko‘rmaydi." : "Avval panel domenini ulang."
      : live ? "Panel shu manzilda ochiladi." : "Hozir HTTPS yo‘q, shuning uchun video HTTPS saytlarda ochilmaydi va parol himoyasiz uzatiladi.";
    return el("section", { className: "block" }, el("h2", {}, video ? "Video havolalari domeni" : "Panel domeni"),
      live ? el("p", {}, el("b", {}, name), " ulangan, HTTPS ishlayapti.") : null, el("p", { className: "small mute" }, about),
      video && !s.https ? null : live && srv.busy !== kind && !v.error ? el("details", {}, el("summary", {}, "Domenni almashtirish"), form) : form);
  }
  async function connect(kind, live) {
    var v = srv[kind], video = kind === "video", end = Date.now() + 300000, d, r, j;
    if (live && !confirm("Domen almashtirilsinmi? Eski domen DNS’da shu serverga yo‘naltirilgan bo‘lib tursa, unga qo‘yilgan player kodlari ishlayveradi.")) return;
    srv.busy = kind; v.error = ""; v.text = "Tekshirilyapti…"; draw(true);
    try {
      d = (await api("POST", "/api/server", { domain: v.domain, email: v.email, kind: kind })).domain;
      v.text = "SSL sertifikat olinyapti. Bu bir daqiqacha davom etadi, sahifani yopmang."; draw(true);
      while (Date.now() < end) {
        await new Promise(function (ok) { setTimeout(ok, 2500); });
        try {
          r = await fetch("/api/server", { cache: "no-store", redirect: "manual" });
          if (r.type === "opaqueredirect") return go(d);            // server HTTPS'ga o'tdi
          j = r.ok ? await r.json() : { job: { state: "running" } };
        } catch (e) {                                              // eski manzil yopildi, yangisi ochilganmi?
          if (video) continue;
          try { await fetch("https://" + d + "/static/panel.css", { mode: "no-cors", cache: "no-store" }); return go(d); } catch (x) { continue; }
        }
        if (j.job.state === "ok" && (video ? j.server.video === d && j.server.video_https : true)) {
          if (!video) return go(d);
          srv.busy = ""; v.text = v.domain = ""; toast("Video havolalari endi " + d + " domenida"); await load(); return draw(true);
        }
        if (j.job.state === "error") throw new Error(j.job.message);
      }
      throw new Error("Domen 5 daqiqada ulanmadi. Serverda “sudo tasma logs” buyrug‘i sababini ko‘rsatadi.");
    } catch (e) { srv.busy = ""; v.text = ""; v.error = e.message; draw(true); }
  }
  function go(d) { srv.panel.text = "Tayyor. Yangi manzil ochilyapti, parolni qayta kiriting: https://" + d; draw(true); setTimeout(function () { location.href = "https://" + d + "/"; }, 1500); }
  function embedHint(text) {
    return !S.server.https ? "Avval “Domenlar” bo‘limida panel domenini ulang: HTTPS saytlarda HTTP video ochilmaydi."
      : !S.domains.length ? "Avval “Domenlar” bo‘limida saytingizni qo‘shing, aks holda video ochilmaydi." : text || "";
  }

  // ---- reklama ---------------------------------------------------------------------------
  var adEdit = null;                                          // saqlanmagan yozuvlar sahifa yangilanganda yo'qolmasin
  function adsBlock() {
    var st = adEdit || S.settings.ads;
    function field(kind, key, name, hint, extra) {
      var id = "r-" + kind + "-" + key, val = st[kind][key];
      return el("label", { htmlFor: id, className: "rollf" }, name, hint && el("small", { className: "mute" }, hint),
        el("input", Object.assign({ id: id, value: val === 0 && key !== "category" ? "" : String(val), autocomplete: "off", spellcheck: false, on: { input: function () {
          adEdit = adEdit || JSON.parse(JSON.stringify(S.settings.ads)); adEdit[kind][key] = this.value.trim();
        } } }, extra)));
    }
    function save(kind, on, done) {
      var d = {}; d[kind] = Object.assign({}, (adEdit || S.settings.ads)[kind], { on: on });
      return act(api("PATCH", "/api/settings", { ads: d }), done).then(function () {
        if (adEdit) adEdit[kind] = JSON.parse(JSON.stringify(S.settings.ads[kind]));
        draw(true);
      });
    }
    function card(kind, title, text, fields) {
      var on = S.settings.ads[kind].on, name = kind === "vast" ? "VAST" : "Yandex";
      return el("div", { className: "rollcard", id: "roll-" + kind },
        el("label", { className: "check" }, el("input", { type: "checkbox", checked: on, on: { change: function () {
          var box = this; save(kind, box.checked, name + (box.checked ? " reklamasi yoqildi" : " reklamasi o‘chirildi")).catch(function () { box.checked = on; });
        } } }), el("h3", {}, title), el("span", { className: "small " + (on ? "on" : "mute") }, on ? "Yoqilgan" : "O‘chiq")),
        el("p", { className: "small mute" }, text), fields,
        el("div", { className: "btns" }, btn("Saqlash", function () { save(kind, on, "Saqlandi").catch(quiet); }, "main"),
          btn("Tekshirib ko‘rish", function () { save(kind, on).then(function () { adTry(kind); }).catch(quiet); })));
    }
    return el("div", { className: "field", id: "rolls" }, el("h2", {}, "Playerdagi reklama"),
      el("p", { className: "small mute" }, "Ikkalasi ham yoqilsa, film boshida ketma-ket chiqadi: avval Yandex, keyin VAST, “Reklama 1/3” deb sanab turadi. Reklama yuklanmasa, navbat keyingisiga yoki filmga o‘tadi. Panelning o‘zida reklama chiqmaydi, faqat saytingizda."),
      card("yandex", "Yandex (РСЯ) video reklamasi", "РСЯ kabinetidagi “Реклама в видео” bo‘limidan olinadi. “R-V-123456-1” ko‘rinishidagi to‘liq raqamni qo‘ysangiz ham bo‘ladi.", [
        field("yandex", "page", "Page ID (partnerId)", "“Видеоресурсы” ro‘yxatidagi raqam", { placeholder: "123456", inputMode: "text" }),
        field("yandex", "category", "Kategoriya (category)", "Yandex bermagan bo‘lsa, 0 qoldiring", { inputMode: "numeric" }),
        field("yandex", "pre", "Blok ID (impId)", "Bo‘sh qoldirsangiz, Yandex o‘zi tanlaydi", { placeholder: "1" }),
        field("yandex", "every", "Film orasida ham, har necha daqiqada", "Masalan 20. Bo‘sh bo‘lsa, reklama faqat boshida chiqadi", { type: "number", min: 0, max: 180, inputMode: "numeric" }),
        field("yandex", "mid", "Film orasidagi blok ID", "Kabinetda yaratilgan Mid-roll blok raqami. Bo‘sh bo‘lsa, yuqoridagi blok ishlatiladi", { placeholder: "2" })]),
      card("vast", "VAST reklama", "Reklama tarmog‘i bergan havola. VAST 2.0–4.x, oddiy video (MP4) reklamalar.", [
        field("vast", "url", "VAST havola", "https:// bilan boshlanadi", { type: "url", placeholder: "https://…", maxLength: 3000 }),
        field("vast", "pre", "Film boshida nechta", "Ketma-ket chiqadi, 4 tagacha. Yandex ham yoqilgan bo‘lsa, uning qoidasi bo‘yicha ikkalasi birga 4 tadan, 10 daqiqadan qisqa videoda 2 tadan oshmaydi", { type: "number", min: 0, max: 4, inputMode: "numeric" }),
        field("vast", "mid", "Film davomida yana necha marta", "Teng taqsimlanadi, orasi kamida 5 daqiqa. Bo‘sh bo‘lsa, faqat boshida chiqadi", { type: "number", min: 0, max: 10, inputMode: "numeric" })]),
      el("div", { className: "btns" }, btn("Ketma-ketlikni ko‘rish", function () { adTry("hammasi"); })));
  }
  function adTry(kind) {
    var all = kind === "hammasi", st = S.settings.ads[kind], v = S.videos.filter(function (x) { return x.playable && x.duration >= 120; })[0] || S.videos.filter(function (x) { return x.playable; })[0];
    if (all && !S.settings.ads.yandex.on && !S.settings.ads.vast.on) return toast("Avval Yandex yoki VAST reklamasini yoqing.");
    if (all) v = S.videos.filter(function (x) { return x.playable && x.duration > 600; })[0] || v;
    else if (kind === "yandex" ? !st.page : !st.url) return toast(kind === "yandex" ? "Avval Page ID ni yozing." : "Avval VAST havolasini yozing.");
    if (!v) return toast("Tekshirish uchun kamida bitta tayyor video kerak.");
    var out = el("p", { id: "rollresult", role: "status" }, "Playerdagi “Ko‘rish” tugmasini bosing. Natija shu yerda chiqadi.");
    var more = el("ol", { id: "rolltrail", className: "small mute", hidden: true });
    function hear(e) {
      var r = e.origin === location.origin && e.data && e.data.tasmaRoll; if (!r) return;
      if (all) { out.textContent = "Natijalar:"; more.hidden = false; return more.append(el("li", { className: r.ok ? "good" : "err" }, (r.kind === "vast" ? "VAST: " : "Yandex: ") + r.text)); }
      out.textContent = (r.ok ? "Ishlayapti: " : "Chiqmadi: ") + r.text; out.className = r.ok ? "good" : "err";
      more.replaceChildren.apply(more, (r.trail || []).map(function (t) { return el("li", {}, t); })); more.hidden = !(r.trail || []).length;
    }
    addEventListener("message", hear);
    sheet.addEventListener("close", function () { removeEventListener("message", hear); }, { once: true });
    show(all ? "Reklamalar ketma-ketligi" : (kind === "vast" ? "VAST" : "Yandex") + " reklamasini tekshirish", [
      el("iframe", { src: "/v/" + v.id + "?reklama=" + kind, allow: "autoplay; fullscreen", title: "Reklama sinovi" }), out, more,
      kind !== "vast" ? el("p", { className: "small mute" }, "Yandex reklamani faqat o‘zi tasdiqlagan domenlarda beradi. Shuning uchun panelda chiqmasa ham, saytingizda chiqishi mumkin: oxirgi tekshiruvni saytda qiling.") : null]);
  }

  // ---- sozlamalar ----------------------------------------------------------------------
  function moveSheet() {
    var ip = S.server.ip || "ESKI_SERVER_IP", names = [S.server.domain, S.server.video].concat(S.server.old).filter(Boolean);
    show("Yangi serverga ko‘chirish", [
      el("p", { className: "mute" }, "Hamma buyruq yangi serverda beriladi. U toza Ubuntu 22.04, 24.04 yoki 26.04 bo‘lsin, diskida kamida " + size((S.disk.total - S.disk.free) * 1.1) + " bo‘sh joy tursin."),
      codeBox("1. Tasma’ni o‘rnatish", "curl -fsSL https://raw.githubusercontent.com/okebrat/Tasma/main/install.sh | sudo bash", "Domen so‘ralganda bo‘sh qoldiring: u shu serverdan ko‘chib o‘tadi."),
      codeBox("2. Nusxa olish", "sudo tasma move " + ip, "Shu (eski) serverning root paroli bir marta so‘raladi: terminaldan kiradigan parol, panelniki emas. Yozayotganda ekranda ko‘rinmaydi. Parol o‘tmasa, buyruqning o‘zi parolsiz yo‘lini ko‘rsatadi. Nusxa orqa fonda olinadi, terminalni yopsangiz ham davom etadi, sayt esa odatdagidek ishlayveradi. Borishini ko‘rish: sudo tasma move"),
      codeBox("3. O‘tish", "sudo tasma move finish", "“Nusxa tayyor” yozuvi chiqqach bering. Sayt bir daqiqagacha to‘xtaydi: oxirgi o‘zgarishlar olinadi, fayllar solishtiriladi. Biror narsa xato bo‘lsa, shu server o‘z holicha ishlashda davom etadi."),
      el("section", {}, el("h2", {}, "4. DNS"), el("p", { className: "small mute" }, names.length ? "Shu domenlarning A yozuvini yangi server IP manziliga o‘zgartiring: " + names.join(", ") + ". Ungacha shu server kelgan so‘rovlarni yangisiga uzatib turadi, sayt to‘xtamaydi." : "Domen ulanmagan: panel yangi serverning IP manzilida ochiladi.")),
      codeBox("5. Yakunlash", "sudo tasma move clean", "DNS yangilangach, bir kundan keyin. Shundan so‘ng eski serverni o‘chirsangiz bo‘ladi. Undagi ma’lumotga Tasma tegmaydi.")]);
  }
  // ---- playerning ko'rinishi: ranglar saqlanmasdan turib namunada darhol ko'rinadi ------------
  var lookEdit = null, lookKind = "serial", LOOK_NAMES = [["asosiy", "Asosiy", "Boshqaruv pastda, o‘rtada yumaloq tugma"], ["lenta", "Lenta", "Qismlar vaqt chizig‘i ustida yurgizma qatorda"],
    ["tanlov", "Tepada tanlov", "Fasl, qism va ovoz tepada, ro‘yxatdan tanlanadi"], ["yon", "Yon oyna", "Ijro tugmasi chapda, qismlar o‘ngdagi oynada raqamlar bilan"], ["sokin", "Sokin", "Yumaloq suzuvchi panel, ortiqcha narsasiz"]];
  function lookBlock() {
    var now = Object.assign({}, lookEdit || S.settings.look), frame = el("iframe", { src: "/korinish/" + lookKind, title: "Player namunasi", className: "lookframe" }), inputs = {},
        hint = el("p", { className: "small mute" }), keep = btn("Saqlash", function () { act(api("PATCH", "/api/settings", { look: now }), "Saqlandi").then(function () { lookEdit = null; draw(true); }).catch(quiet); }, "main"),
        undo = btn("Bekor qilish", function () { lookEdit = null; draw(true); });
    function show() { if (frame.contentWindow) frame.contentWindow.postMessage({ look: now }, location.origin); }
    function same() { return Object.keys(now).every(function (k) { return now[k] === S.settings.look[k]; }); }
    function sync() {
      Object.keys(inputs).forEach(function (k) { var i = inputs[k]; if (i.type === "checkbox") i.checked = now[k]; else i.value = now[k]; if (i.out) i.out.textContent = now[k] + i.unit; });
      hint.textContent = LOOK_NAMES.filter(function (n) { return n[0] === now.skin; })[0][2] + ".";
      ways.childNodes.forEach(function (b) { b.setAttribute("aria-pressed", String(b.value === now.skin)); });
      keep.disabled = same(); undo.hidden = same();
    }
    function set(d) { Object.assign(now, d); lookEdit = same() ? null : now; sync(); show(); }
    function color(k, name) { inputs[k] = el("input", { type: "color", id: "l-" + k, on: { input: function () { var d = {}; d[k] = this.value; set(d); } } }); return el("label", { className: "lookrow", htmlFor: "l-" + k }, el("span", {}, name), inputs[k]); }
    function slide(k, name, max, unit) {
      var i = inputs[k] = el("input", { type: "range", id: "l-" + k, min: 0, max: max, on: { input: function () { var d = {}; d[k] = +this.value; set(d); } } });
      i.out = el("output", { className: "small mute" }); i.unit = unit;
      return el("label", { className: "lookrow", htmlFor: "l-" + k }, el("span", {}, name, " ", i.out), i);
    }
    function tick(k, name) { inputs[k] = el("input", { type: "checkbox", id: "l-" + k, on: { change: function () { var d = {}; d[k] = this.checked; set(d); } } }); return el("label", { className: "check" }, inputs[k], name); }
    var ways = el("div", { className: "looks", role: "group", "aria-label": "Ko‘rinish" }, LOOK_NAMES.map(function (n) {
      return btn(n[1], function () { set(Object.assign({ skin: n[0] }, n[0] === S.settings.look.skin ? S.settings.look : S.looks[n[0]], { title: now.title, arrows: now.arrows, next: now.next })); }, "", { value: n[0] });
    }));
    inputs.title = el("select", { id: "l-title", on: { change: function () { set({ title: this.value }); } } }, [["on", "Doim"], ["full", "Faqat to‘liq ekranda"], ["off", "Ko‘rinmasin"]].map(function (o) { return el("option", { value: o[0] }, o[1]); }));
    frame.addEventListener("load", show);
    sync();
    return el("div", { className: "field", id: "look" }, el("h2", {}, "Playerning ko‘rinishi"),
      el("p", { className: "small mute" }, "Hamma video va seriallarga birdan qo‘llanadi, saytdagi kodlar o‘zgarmaydi. iPhone’ning to‘liq ekranida Apple’ning o‘z playeri ochiladi, unga ta’sir qilmaydi."),
      ways, hint,
      el("div", { className: "seg", role: "group", "aria-label": "Namuna" }, [["serial", "Serial"], ["film", "Film"]].map(function (k) {
        return btn(k[1], function () { lookKind = k[0]; frame.src = "/korinish/" + lookKind; this.parentNode.childNodes.forEach(function (b) { b.setAttribute("aria-pressed", String(b === this)); }, this); }, "", { "aria-pressed": String(lookKind === k[0]) }); })),
      frame,
      el("div", { className: "lookset" }, color("accent", "Faol rang"), color("btn", "Tugmalar"), color("text", "Yozuvlar"), color("bg", "Fon"), slide("alpha", "Fonning zichligi", 100, "%"), slide("round", "Burchaklar yumaloqligi", 24, " px")),
      btn("Shu ko‘rinishning asl ranglari", function () { set(S.looks[now.skin]); }, "link"),
      el("label", { className: "lookrow", htmlFor: "l-title" }, el("span", {}, "Film yoki serial nomi"), inputs.title),
      tick("arrows", "Oldingi va keyingi qism tugmalari"), tick("next", "Qism tugagach, keyingisi o‘zi boshlansin"),
      el("div", { className: "btns" }, keep, undo));
  }
  function pageSettings() {
    var st = S.settings;
    function save(d) { return act(api("PATCH", "/api/settings", d), "Saqlandi").catch(quiet); }
    function select(key, opts) {
      return el("select", { id: "f-" + key, on: { change: function () { var d = {}; d[key] = this.value; save(d); } } }, opts.map(function (o) { return el("option", { value: o[0], selected: String(st[key]) === String(o[0]) }, o[1]); }));
    }
    var o1 = el("input", { type: "password", autocomplete: "current-password" }), o2 = el("input", { type: "password", autocomplete: "new-password", minLength: 10 });
    return [el("div", { className: "top" }, el("h1", {}, "Sozlamalar")), versionBlock(), lookBlock(), adsBlock(),
      el("div", { className: "field", id: "geo" }, el("h2", {}, "Qaysi davlatlarda ko‘rsatiladi"),
        el("p", { className: "small mute" }, "Hamma videoga ta’sir qiladi. Alohida video uchun boshqacha qilish kerak bo‘lsa, videoning o‘zini ochib belgilang. Davlat IP manzil bo‘yicha aniqlanadi: VPN ishlatgan tomoshabin cheklovni aylanib o‘tishi mumkin."),
        geoEditor(st.geo, null, function (r) { act(api("PATCH", "/api/settings", { geo: r }), "Saqlandi").then(function () { geoEdit = null; draw(true); }).catch(quiet); })),
      el("div", { className: "field" }, el("label", { className: "check" }, el("input", { type: "checkbox", id: "f-mark", checked: st.mark.on, on: { change: function () {
        save({ mark: { on: this.checked, text: st.mark.text } }); } } }), el("h2", {}, "Player burchagida sayt nomi")),
        el("p", { className: "small mute" }, "Player qaysi saytda ochilsa, o‘sha saytning nomi chiqadi: ekrandan yozib olingan nusxa qayerdan ekani bilinib turadi. Yozuv kichik va xira, ikki daqiqada bir boshqa burchakka o‘tadi. Reklama paytida va iPhone’ning to‘liq ekranida ko‘rinmaydi."),
        !st.mark.on ? null : el("input", { id: "f-marktext", value: st.mark.text, maxLength: 40, "aria-label": "Boshqa yozuv", placeholder: "Boshqa yozuv kerak bo‘lsa, shu yerga", on: { change: function () { save({ mark: { on: true, text: this.value } }); } } })),
      el("div", { className: "field" }, el("h2", {}, "Tayyorlanadigan sifatlar"),
        el("label", { className: "check" }, el("input", { type: "checkbox", id: "f-split", checked: st.split, on: { change: function () { save({ split: this.checked }); } } }), "Yangi videolar o‘zi sifatlarga bo‘linsin"),
        el("p", { className: "small mute" }, st.split ? "Video asl sifatida darhol ochiladi, belgilangan pastroq sifatlar keyin o‘zi qo‘shiladi. Eski videolarga ta’sir qilmaydi."
          : "O‘chiq: yangi videolar faqat asl sifatida tayyor bo‘ladi. Boshqa sifat kerak bo‘lsa, videoning o‘zini ochib tanlaysiz."),
        !st.split ? null : el("div", { className: "checks" }, LOWER.map(function (q) {
          return el("label", {}, el("input", { type: "checkbox", checked: st.qualities.indexOf(q) >= 0, on: { change: function () {
            save({ qualities: st.qualities.filter(function (x) { return x !== q; }).concat(this.checked ? q : []) }); } } }), q + "p");
        }))),
      el("div", { className: "field" }, el("label", { className: "check" }, el("input", { type: "checkbox", id: "f-hevc", checked: st.hevc, on: { change: function () { save({ hevc: this.checked }); } } }), el("h2", {}, "HEVC (H.265) fayllarni asl holicha ham uzatish")),
        el("p", { className: "small mute" }, "Faqat yuklagan faylingizning o‘zi HEVC bo‘lsa ishlaydi, HDR ham saqlanadi. Ocha olmaydigan qurilmalar uchun H.264 nusxa baribir tayyorlanadi, shuning uchun disk ko‘proq band bo‘ladi. Yangi videolarga ta’sir qiladi, eskisiga videoning o‘zini ochib yoqasiz.")),
      el("div", { className: "field" }, el("label", { htmlFor: "f-preset" }, el("h2", {}, "Tayyorlash tezligi")),
        select("preset", [["ultrafast", "Eng tez, sifati pastroq"], ["veryfast", "Tez (tavsiya etiladi)"], ["faster", "O‘rtacha"], ["medium", "Sekin, sifati yaxshiroq"]])),
      el("div", { className: "field" }, el("label", { htmlFor: "f-default_lang" }, el("h2", {}, "Boshida yoqiladigan ovoz")),
        select("default_lang", [["", "Fayldagi asosiy ovoz"], ["uz", "O‘zbekcha, bo‘lsa"], ["ru", "Ruscha, bo‘lsa"], ["en", "Inglizcha, bo‘lsa"], ["tr", "Turkcha, bo‘lsa"]])),
      el("div", { className: "field" }, el("label", { htmlFor: "f-link_hours" }, el("h2", {}, "Video havolasining muddati")),
        el("p", { className: "small mute" }, "Nusxalab olingan m3u8 manzil shu vaqtdan keyin o‘chadi. Tomoshabinga sezilmaydi: player o‘zi yangilaydi."),
        select("link_hours", [[2, "2 soat"], [6, "6 soat"], [12, "12 soat"], [24, "24 soat"]])),
      el("div", { className: "field" }, el("label", { className: "check" }, el("input", { type: "checkbox", checked: st.keep_source, on: { change: function () { save({ keep_source: this.checked }); } } }), el("h2", {}, "Asl faylni saqlab qolish")),
        el("p", { className: "small mute" }, "Odatda video tayyor bo‘lgach, yuklangan fayl o‘zi o‘chadi: tayyor nusxaning o‘zi yetadi, pastroq sifatlarni keyin ham qo‘shsa bo‘ladi. Faqat nimadir yo‘qoladigan bo‘lsa (rasmli subtitr, H.265 asl tasvir), fayl qoladi va videoning oynasida sababi yoziladi. Saqlansa, har bir video diskda ikki barobar joy oladi, lekin uni boshidan qayta tayyorlash mumkin bo‘ladi. Asl fayl o‘chgan bo‘lsa, “Qayta tayyorlash” faqat pastroq sifatlarni yangilaydi."),
        spareNote(true)),
      S.measured ? null : el("div", { className: "field" }, el("label", { htmlFor: "f-channel" }, el("h2", {}, "Server kanali kengligi, Mbit/s")),
        el("p", { className: "small mute" }, "Taxminiy raqam, hosting tarifida yozilgan bo‘ladi: 1 Gbit/s = 1000. Statistikada foizni ko‘rsatish uchun kerak. Boshqa server ulasangiz, haqiqiy tezlikni u o‘lchaydi va bu maydon kerak bo‘lmay qoladi. Bilmasangiz, bo‘sh qoldiring."),
        el("input", { id: "f-channel", type: "number", min: 0, inputMode: "numeric", value: st.channel_mbps || "", placeholder: "1000", on: { change: function () { save({ channel_mbps: this.value || 0 }); } } })),
      el("form", { className: "field", on: { submit: function (e) { e.preventDefault(); act(api("POST", "/api/password", { old: o1.value, new: o2.value }), "Parol almashtirildi").then(function () { o1.value = o2.value = ""; }).catch(quiet); } } },
        el("h2", {}, "Parolni almashtirish"), el("label", {}, "Hozirgi parol", o1), el("label", {}, "Yangi parol, kamida 10 belgi", o2), el("div", {}, el("button", {}, "Parolni almashtirish"))),
      el("div", { className: "field", id: "vault" }, el("h2", {}, "Bazaning kunlik zaxirasi"),
        el("p", { className: "small mute" }, "Nomlar, seriallar, subtitrlar, sozlamalar, parol va statistika kuniga bir marta boshqa serverlarga nusxalanadi. Videolarning o‘zi kirmaydi. Bitta nusxa turadi, yangisi eskisini almashtiradi."),
        el("p", { className: "small" + (S.vault.possible ? "" : " err") }, !S.vault.possible ? "Zaxira yo‘q: uni saqlaydigan boshqa server ulanmagan yoki hali yangilanmagan." : S.vault.asked ? "Olinyapti…" : !S.vault.at ? "Birinchi zaxira bir necha daqiqada olinadi."
          : "Oxirgisi " + new Date(S.vault.at * 1000).toLocaleString("ru", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) + ", " + size(S.vault.size) + ". " + (S.vault.nodes.length ? "Saqlangan joyi: " + S.vault.nodes.join(", ") + "." : "Serverga ko‘chirilyapti…")),
        S.vault.possible ? el("div", {}, btn("Hozir olish", function () { act(api("POST", "/api/vault"), "Zaxira olinyapti").catch(quiet); })) : null,
        el("p", { className: "small mute" }, "Panel serveri butunlay yo‘qolsa: yangi serverga Tasma o‘rnatib, unda sudo tasma restore NODE_IP buyrug‘ini bering. Fayli yo‘qolgan videolarni qayta yuklaysiz, saytdagi havolalar o‘zgarmaydi.")),
      el("div", { className: "field" }, el("h2", {}, "Yangi serverga ko‘chirish"),
        el("p", { className: "small mute" }, "Videolar, seriallar, subtitrlar, statistika, sozlamalar, domenlar, parol va node’lar yo‘qotishsiz ko‘chadi. Saytdagi player kodlari o‘zgarmaydi."),
        btn("Qanday ko‘chiriladi", moveSheet)),
      el("div", { className: "field", style: "border:0" }, el("div", {}, btn("Paneldan chiqish", function () { api("POST", "/logout").then(function () { location.reload(); }).catch(function (e) { toast(e.message); }); }))),
      el("p", { className: "small mute" }, "Diskda " + size(S.disk.free) + " bo‘sh joy bor, jami " + size(S.disk.total) + ".")];
  }

  // ---- chizish ----------------------------------------------------------------------------
  var PAGES = { statistika: pageStats, videolar: pageVideos, seriallar: pageSeries, serverlar: pageServers, domenlar: pageDomains, sozlamalar: pageSettings }, drawn = "";
  function draw(force) {
    if (!S || (sheet.open && force !== true)) return;
    var page = PAGES[location.hash.slice(1)] ? location.hash.slice(1)
      : S.videos.some(function (v) { return v.playable; }) ? "statistika" : "videolar";
    // Statistika sahifasi qayta chizilmaydi, raqamlari joyida yangilanadi
    var key = page + JSON.stringify(page === "statistika" ? [S.settings.channel_mbps, S.measured > 0, U && U.newer] : page === "serverlar" ? [U && U.newer] : page === "sozlamalar" ? [S.vault, S.settings, S.measured > 0, S.geo, S.disk, U, upd, spare().length] : [link.down, S, Object.keys(shelf), ups.map(function (u) { return [u.file.name, u.state, u.wait, u.error]; })]);
    // Maydon to'ldirilayotganda sahifa qayta chizilmaydi
    var a = document.activeElement, typing = drawn.indexOf(page) === 0 && a && main.contains(a) && /INPUT|SELECT|TEXTAREA/.test(a.tagName) && a.type !== "checkbox";
    // Qidiruvga yozilayotganda maydonga tegilmaydi, faqat ro'yxat yangilanadi
    if (force !== true && typing && a.id === "find") { if (key !== drawn) { drawn = page + "?"; relist(); } return; }
    if (force !== true && drawn && page === "sozlamalar" && lookEdit && drawn.indexOf(page) === 0) return;      // saqlanmagan ranglar tanlanyapti
    if (force !== true && (key === drawn || (typing && (a.value || page === "sozlamalar")))) return;
    drawn = key;
    var y = scrollY;
    main.replaceChildren.apply(main, [page === "sozlamalar" ? null : updateNote()].concat(PAGES[page]()).filter(Boolean));
    paintLive();
    scrollTo(0, y);
    document.querySelectorAll("#nav a").forEach(function (l) { l.hash === "#" + page ? l.setAttribute("aria-current", "page") : l.removeAttribute("aria-current"); });
    var used = 1 - S.disk.free / S.disk.total, bar = el("i"); bar.style.width = used * 100 + "%";
    $("disk").replaceChildren(el("div", { className: "meter" }, bar), el("span", { className: "small mute" }, diskText(S.disk)));
  }
  function load() {
    return api("GET", "/api/state", undefined, 15000).then(function (d) {
      if (!d.videos) throw new Error("Javob to‘liq kelmadi.");   // aloqa javob o'rtasida uzilgan
      d.disk.free = Math.round(d.disk.free / 1e8) * 1e8;       // mayda o'zgarishda qayta chizilmasin
      // Rasm manzilidagi muddat har safar yangilanadi. Rasmning o'zi almashmagan bo'lsa, eski manzil qoladi: qayta yuklanmaydi va miltillamaydi
      if (S) [[S.videos, d.videos], [S.series, d.series]].forEach(function (p) {
        p[1].forEach(function (v) { var o = byId(p[0], v.id); if (o && o.poster && v.poster && o.poster.split("?")[1] === v.poster.split("?")[1] && +o.poster.split("/")[3] > Date.now() / 1000 + 1800) v.poster = o.poster; });
      });
      delete d.live;                                          // jonli raqamlar /api/stats dan olinadi
      S = d; vids = {}; homes = {};
      S.videos.forEach(function (v) { vids[v.id] = v; });
      S.series.forEach(function (s) { s.episodes.forEach(function (e) { homes[e.video_id] = s; }); });
      linked(); sweepShelf(); draw(); freshSheet();
      if (!shelfSeen) { shelfSeen = true; takeShelf(); }
    }, function (e) { unlinked(e); throw e; }).finally(later);
  }
  // Ish ketayotganda har 3 soniyada yangilanadi. Tugma bosilgach ham kutib qolmaydi: oraliq shu zahoti qayta hisoblanadi
  var tickT, shelfSeen = false;
  function later() {
    clearTimeout(tickT);
    var hot = S && S.videos.some(function (v) { return v.moving.length || /processing|queued|fetching/.test(v.status + (v.swap ? v.swap.status : "")); });
    tickT = setTimeout(function () { load().catch(quiet); }, document.hidden ? 15000 : link.miss || link.down ? 2000 : hot || busy ? 3000 : 10000);
  }
  load().catch(quiet);
  addEventListener("hashchange", function () { if (!find.keep) find.q = ""; find.keep = false; find.state = ""; find.n = STEP; scrollTo(0, 0); draw(true); });
  main.addEventListener("dragover", function (e) { e.preventDefault(); main.classList.add("drop"); });
  main.addEventListener("dragleave", function () { main.classList.remove("drop"); });
  main.addEventListener("drop", function (e) { e.preventDefault(); main.classList.remove("drop"); if (e.dataTransfer.files.length) { location.hash = "#videolar"; addFiles(e.dataTransfer.files); } });
})();
