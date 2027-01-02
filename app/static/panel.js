(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var L = window.L || {}, LANG = window.LANG, LOCALE = { en: "en-GB", uz: "ru", kk: "ru", be: "be", uk: "uk", ru: "ru" }[LANG], COMMA = LANG === "en" ? "." : ",";
  try { if (!Intl.NumberFormat.supportedLocalesOf(LOCALE).length) LOCALE = "ru"; } catch (e) { /* eski brauzer */ }        // Chrome belaruscha son va sanani bilmaydi: inglizcha emas, ruscha yozuvi yaqin
  // Tarjima: kalit – inglizcha matnning o'zi, {0} o'rniga qiymat qo'yiladi. "::2" bir xil yozilib, boshqa ma'noli matnlarni ajratadi
  function tr(s) {
    var a = arguments;
    return (L[s] || s).replace(/::\d$/, "").replace(/\{(\d)\}/g, function (_, n) { return a[+n + 1]; });
  }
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
  // replaceChildren null va undefined'ni matn qilib yozadi ("null"): el() kabi ular tashlab ketiladi
  function fill(n) {
    var kids = [];
    for (var i = 1; i < arguments.length; i++) [].concat(arguments[i]).forEach(function (c) { if (c !== null && c !== undefined && c !== false) kids.push(c); });
    n.replaceChildren.apply(n, kids);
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
          if (r.status === 401) { location.reload(); throw new Error(tr("Sign in to the panel again.")); }
          if (!r.ok) throw Object.assign(new Error(d.error || tr("The server did not respond ({0}).", r.status)), { code: r.status, tight: !!d.tight, final: /^40[014]$/.test(r.status), received: d.received, need: d.need, differs: !!d.differs });
          return d;
        });
      }, function () { clearTimeout(watch); throw new Error(tr("No connection to the server. Check your internet.")); });
  }

  // ---- aloqa holati -------------------------------------------------------------------------
  // Aloqa uzilsa, ekranda oxirgi olingan raqamlar qoladi. Ular eski ekani va soati aytiladi, chiziqlar kulrang bo'ladi
  var link = { down: "", at: 0, alive: Date.now(), miss: 0 };
  function clock(t) {
    var d = new Date(t), two = function (x) { return (x < 10 ? "0" : "") + x; };
    return tr("{0}{1}:{2}", d.toDateString() === new Date().toDateString() ? "" : tr("{0}.{1}, ", two(d.getDate()), two(d.getMonth() + 1)), two(d.getHours()), two(d.getMinutes()));
  }
  function stale() { return link.down && link.at ? tr(" (as of {0})", clock(link.at)) : ""; }
  function linked() { link.at = link.alive = Date.now(); link.miss = 0; if (link.down) { setLink(""); toast(tr("Connection restored")); } }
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
    fill(box, el("b", {}, { off: tr("No internet. "), net: tr("No connection to the server. "), server: tr("The server is not responding. ") }[kind] || ""),
      (link.at ? tr("The screen shows the state as of {0}. ", clock(link.at)) : "") + (kind === "off" ? tr("Work on the server continues; this page will refresh once the internet is back.") : tr("It will refresh once the connection is back.")));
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

  function num(x, d) { return x.toFixed(d).replace(".", COMMA); }
  function whole(t) { return t.replace(/ /g, "\u00a0").replace("/", "/\u2060"); }        // son va birligi ikki qatorga bo'linmaydi
  function speed(b) {
    return whole(b >= 1e9 ? tr("{0} Gbit/s", num(b / 1e9, 2).replace(/[.,]?0+$/, "")) : b >= 1e7 ? tr("{0} Mbit/s", Math.round(b / 1e6)) : b >= 1e5 ? tr("{0} Mbit/s", num(b / 1e6, 1)) : tr("{0} Kbit/s", Math.round(b / 1e3)));
  }
  function size(b) { return whole(b >= 1099511627776 ? tr("{0} TB", num(b / 1099511627776, 2)) : b >= 1073741824 ? tr("{0} GB", num(b / 1073741824, 1)) : tr("{0} MB", Math.max(1, Math.round(b / 1048576)))); }
  function percent(p) { return p < 0.1 ? num(Math.floor(p * 1000) / 10, 1) + "%" : Math.floor(p * 100) + "%"; }       // uzoq ishda 1% ham ancha vaqt: boshida o'ndan biri ham ko'rinadi
  function span(s) {
    s = Math.round(s || 0); var h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60;
    return h ? tr("{0} h{1}", h, m ? tr(" {0} min", m) : "") : m ? tr("{0} min", m) : tr("{0} sec", s);
  }
  function copy(text) {
    var ok = function () { toast(tr("Copied")); };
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
          if (e.differs && !u.auto) { if (confirm(tr("{0} Upload from the beginning?", e.message))) addFiles([u.file], null, u.replace || u.id); }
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
        if (!confirm(tr("{0} Upload anyway?", e.message))) throw Object.assign(new Error(tr("Not uploaded: not enough disk space.")), { other: true });
        ask.anyway = true; return begin();
      });
    }
    async function go() {
      var r = await begin();
      if (r.samples && r.samples.length && !await alike(u.file, r.samples)) throw stranger(u);
      if (r.note) toast(r.note);
      if (u.gone) throw new Error(tr("Stopped"));
      u.id = r.id;
      // Bitta faylni ikki oyna birdaniga yuklamasin
      if (!navigator.locks) return pour(u, r.received);
      return navigator.locks.request("tasma-" + u.id, { ifAvailable: true }, function (own) {
        if (!own) throw Object.assign(new Error(tr("This file is being uploaded in another panel window.")), { other: true });
        return pour(u, r.received);
      });
    }
    return go().catch(function (e) {
      if (!e.differs || u.resume) throw e;
      ask.fresh = true; return go();                           // nomi va hajmi tasodifan bir xil: alohida yangi yuklash
    });
  }
  function stranger(u) { return Object.assign(new Error(tr("“{0}” is a different file: the size matches, but its content does not match the unfinished upload.", u.file.name)), { differs: true, other: true }); }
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
  // Namunalar tez javob beradi, lekin faylning ozgina joyini ko'radi. Shuning uchun davom ettirishdan oldin serverda bor qismning hammasi
  // 8 MB lik bo'laklarda solishtiriladi (SHA-256). Server mos kelganini tasdiqlab, isbot beradi, isbotsiz davomini olmaydi.
  // Shu sahifada yuklangan qismning isboti har javobda keladi: internet uzilib qaytsa, fayl boshidan o'qilmaydi
  async function prove(u, to) {
    var p = u.proof;
    if (!p || p.id !== u.id || p.at > to) p = u.proof = { id: u.id, at: 0, key: "" };
    try {
      while (p.at < to) {
        var end = Math.min(to, p.at + 32 * CHUNK), sums = [];
        for (var i = p.at; i < end; i += CHUNK) {
          if (u.state === "stop") throw Object.assign(new Error(tr("Stopped")), { final: true });
          u.check = i / to; meter(u);
          var part = u.file.slice(i, Math.min(end, i + CHUNK)), data = await part.arrayBuffer().catch(function () { return { byteLength: -1 }; });
          if (data.byteLength !== part.size) throw lostFile();
          sums.push(await sha256(data));
        }
        var r = await api("POST", "/api/videos/" + u.id + "/proof", { at: p.at, to: end, proof: p.key, sums: sums });
        p.at = end; p.key = r.proof;
      }
    } catch (e) { throw e.differs ? stranger(u) : e; }
    finally { u.check = null; }
  }
  async function sha256(data) {
    var out = window.crypto && crypto.subtle ? new Uint8Array(await crypto.subtle.digest("SHA-256", data)) : sha256js(new Uint8Array(data));
    return [].map.call(out, function (x) { return (x < 16 ? "0" : "") + x.toString(16); }).join("");
  }
  // Panel http:// orqali ochilganda (domen ulanmagan) brauzer crypto.subtle bermaydi
  function sha256js(data) {
    var K = sha256js.K, H = [], n, i, j;
    function cut(x) { return (x - Math.floor(x)) * 4294967296 | 0; }
    for (n = 2, K = K || (sha256js.K = new Int32Array(64)), i = 0; i < 64; n++) {        // birinchi 64 ta tub sonning kub, 8 tasining kvadrat ildizidan
      for (j = 2; j * j <= n && n % j; j++);
      if (j * j <= n) continue;
      if (i < 8) H.push(cut(Math.sqrt(n)));
      K[i++] = cut(Math.cbrt(n));
    }
    var tail = new Uint8Array((data.length % 64 < 56 ? 64 : 128)), whole = data.length - data.length % 64, view = new DataView(tail.buffer), w = new Int32Array(64);
    tail.set(data.subarray(whole)); tail[data.length - whole] = 128;
    view.setUint32(tail.length - 8, Math.floor(data.length / 536870912)); view.setUint32(tail.length - 4, data.length << 3 >>> 0);
    function eat(b, end) {
      for (var at = 0; at < end; at += 64) {
        var a = H[0], bb = H[1], c = H[2], d = H[3], e = H[4], f = H[5], g = H[6], h = H[7], t = 0, x, y;
        for (; t < 64; t++) {
          if (t < 16) w[t] = b[at + t * 4] << 24 | b[at + t * 4 + 1] << 16 | b[at + t * 4 + 2] << 8 | b[at + t * 4 + 3];
          else {
            x = w[t - 15]; y = w[t - 2];
            w[t] = w[t - 16] + w[t - 7] + ((x >>> 7 | x << 25) ^ (x >>> 18 | x << 14) ^ x >>> 3) + ((y >>> 17 | y << 15) ^ (y >>> 19 | y << 13) ^ y >>> 10) | 0;
          }
          x = h + ((e >>> 6 | e << 26) ^ (e >>> 11 | e << 21) ^ (e >>> 25 | e << 7)) + (e & f ^ ~e & g) + K[t] + w[t] | 0;
          y = ((a >>> 2 | a << 30) ^ (a >>> 13 | a << 19) ^ (a >>> 22 | a << 10)) + (a & bb ^ a & c ^ bb & c) | 0;
          h = g; g = f; f = e; e = d + x | 0; d = c; c = bb; bb = a; a = x + y | 0;
        }
        H[0] = H[0] + a | 0; H[1] = H[1] + bb | 0; H[2] = H[2] + c | 0; H[3] = H[3] + d | 0; H[4] = H[4] + e | 0; H[5] = H[5] + f | 0; H[6] = H[6] + g | 0; H[7] = H[7] + h | 0;
      }
    }
    eat(data, whole); eat(tail, tail.length);
    var out = new DataView(new ArrayBuffer(32));
    for (i = 0; i < 8; i++) out.setInt32(i * 4, H[i]);
    return new Uint8Array(out.buffer);
  }
  async function pour(u, at) {
    var tries = 0;
    if (!await legible(u, at)) throw lostFile();
    u.t0 = 0;
    load().catch(quiet);
    for (;;) {
      if (u.state === "stop") throw new Error(tr("Stopped"));
      try {
        await prove(u, at);
        if (at >= u.file.size) return;                         // oxirgi javob yo'qolgan yoki faylni boshqa qurilma yuklab bo'lgan: shu fayl ekani yuqorida solishtirildi
        if (!u.t0) {
          u.t0 = Date.now(); u.from = at;
          setTimeout(function () { if (ups.indexOf(u) >= 0) keepFile(u); }, 3000);
        }
        at = await put(u, at);
        tries = 0;
      } catch (e) {
        if (e.received !== undefined) { at = e.received; continue; }
        if (e.need) u.proof = null;                             // isbot o'tmadi: boshidan solishtiriladi
        if (e.final || e.lost || e.differs || ++tries > 60) throw e;          // internet uzilsa, 5 daqiqagacha kutadi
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
      if (at) x.setRequestHeader("X-Proof", u.proof.key);
      x.upload.onprogress = function (e) { if (e.loaded) { flows(u); link.alive = Date.now(); } u.sent = at + e.loaded; meter(u); stall(40000); };
      x.upload.onload = function () { stall(120000); };
      x.onload = function () {
        clearTimeout(watch);
        var d = {}; try { d = JSON.parse(x.responseText); } catch (e) {}
        flows(u);
        if (x.status === 200) {
          if (part >= PART) u.part = Math.round(Math.max(PART, Math.min(CHUNK, part / Math.max(Date.now() - t0, 1) * 10000)));
          u.proof = { id: u.id, at: d.received, key: d.proof };
          return ok(d.received);
        }
        var err = new Error(d.error || tr("The server did not respond ({0})", x.status));
        err.code = x.status;
        if (x.status === 409) { err.received = d.received; err.need = d.need; }
        err.final = x.status === 401 || x.status === 404 || x.status === 400;
        if (x.status === 404) err.message = tr("Upload cancelled");
        no(err);
      };
      x.onerror = x.onabort = function () { clearTimeout(watch); u.part = Math.max(PART, Math.round(part / 2)); no(new Error(tr("Internet connection lost"))); };
      stall(40000);
      x.send(u.file.slice(at, at + part));
    });
  }
  function meter(u, now) {
    // Bitta yuklash bir necha joyda ko'rinadi: ro'yxatda ham, ochiq oynada ham. Sahifadan ketganlari tashlab yuboriladi
    u.views = (u.views || []).filter(function (w) { return w.bar.isConnected || Date.now() - w.at < 5000; });
    if (u.check != null) return u.views.forEach(function (w) { w.bar.style.width = u.check * 100 + "%"; w.text.textContent = tr("Comparing with the uploaded part: {0}%", Math.floor(u.check * 100)); });
    if (!u.t0 || !now && !u.views.length) return;
    var p = u.sent / u.file.size, sec = (Date.now() - u.t0) / 1000, sp = (u.sent - u.from) / Math.max(sec, 1);
    var t = Math.floor(p * 100) + "%, " + size(sp) + "/s" + (sec > 5 && sp > 0 ? tr(", {0} left", span((u.file.size - u.sent) / sp)) : "");
    u.views.forEach(function (w) { w.bar.style.width = p * 100 + "%"; w.text.textContent = w.before + t; });
  }
  // Yuklash foizi va chizig'i: [matn, chiziq]. before – foizdan oldingi so'zlar
  function upLine(u, before) {
    var w = { bar: el("i"), text: el("span", { className: "small mute" }, before ? before.replace(/: $/, "") : tr("Uploading")), before: before || "", at: Date.now() };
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
      if (n) toast(n > 1 ? tr("Uploads resumed: {0}", n) : tr("The upload has resumed"));
      pump(); redraw();
    }).catch(quiet);
  }
  // Telefon tanlangan faylning o'zini o'chirib yuborgan bo'lishi mumkin: "internet uzildi" deb kutib o'tirmaydi
  function legible(u, at) { return u.file.slice(at, at + 1).arrayBuffer().then(function (b) { return b.byteLength > 0 || at >= u.file.size; }, function () { return false; }); }
  function lostFile() { return Object.assign(new Error(tr("The browser can no longer read this file. Choose it again and the upload will resume.")), { lost: true }); }
  addEventListener("beforeunload", function (e) { if (ups.some(function (u) { return /send|wait/.test(u.state) && !shelf[u.id]; })) { e.preventDefault(); e.returnValue = ""; } });
  function choose(series, replace, one) {                     // tugma ochiq oynada bo'lsa, fayl maydoni ham shu oynada turadi
    var i = el("input", { type: "file", hidden: true, multiple: !replace && !one, accept: ACCEPT, on: { change: function () { if (this.files.length) one ? one(this.files[0]) : addFiles(this.files, series, replace); this.remove(); } } });
    (sheet.open ? sheet : document.body).append(i); i.click();
  }

  function upBits(u) {
    var line = upLine(u);
    return [u.state === "fail" ? el("span", { className: "small err" }, u.error)
        : u.wait ? el("span", { className: "small err" }, tr("Internet connection lost. It will reconnect by itself."))
        : u.state === "wait" ? el("span", { className: "small mute" }, tr("Waiting to upload, {0}", size(u.file.size))) : line[0],
      u.state === "fail" ? el("div", { className: "btns" }, btn(tr("Resume"), function () { u.state = "wait"; pump(); redraw(); }),
        btn(tr("Remove from list"), function () {
          u.gone = true; ups = ups.filter(function (x) { return x !== u; });
          var one = shelf[u.id]; if (one) { one.hold = true; shelfDo("readwrite", function (s) { return s.put(one); }).catch(quiet); }       // o'zi qayta boshlanmasin, tugma bilan davom etadi
          redraw(); })) : line[1]];
  }
  function upRow(u) { return el("div", { className: "item" }, el("div", { className: "pic" }), el("b", {}, u.file.name), upBits(u)); }

  // ---- faylni almashtirish: yangisi tayyor bo'lguncha eskisi ko'rinadi ----------------
  function swapping(v) { var u = upOf(v.id); return v.swap || u && u.replace ? { u: u && u.replace ? u : null, n: v.swap } : null; }
  // Ro'yxatdagi satr uchun: [matn, chiziq]
  function swapLine(v) {
    var x = swapping(v), say = tr("New file: "), t;
    if (!x) return null;
    if (!x.u) {
      t = status(x.n).textContent;
      return [el("span", { className: "small " + (/error|uploading/.test(x.n.status) ? "err" : "mute") }, /error|uploading/.test(x.n.status) || x.n.error ? say + t : tr("New file: {0}{1}", t.charAt(0).toLowerCase(), t.slice(1))), laneOf(x.n)];
    }
    if (x.u.state === "send" && !x.u.wait) return upLine(x.u, tr("Uploading the new file: "));
    var bad = x.u.state === "fail" || x.u.wait;
    return [el("span", { className: "small " + (bad ? "err" : "mute") }, say + (x.u.wait ? tr("internet connection lost, it will reconnect by itself") : bad ? x.u.error : tr("waiting to upload, {0}", size(x.u.file.size)))), null];
  }
  // Faylning yo'li: yuklanadi, tayyorlanadi, ochiladi (yoki eskisining o'rniga o'tadi). Qaysi bosqichda turgani bir qarashda ko'rinadi.
  // n – serverdagi yozuv, u – shu brauzerdan ketayotgan yuklash
  function steps(n, u, swap) {
    var lost = n && n.status === "error" && !n.has_source, first = !!u || lost || /uploading|fetching/.test(n.status), bad = !first && n.status === "error", run = !first && n.status === "processing";
    function step(kind) { return el("li", { className: kind, "aria-current": kind === "now" ? "step" : null }, [].concat.apply([], [].slice.call(arguments, 1))); }
    function short() { var s = status(n), t = s.textContent, up = tr("Uploaded, processing").split(", ")[0] + ", ";      // "Yuklandi" tepadagi bosqichda aytilgan
      if (!t.indexOf(up)) s.textContent = t.charAt(up.length).toUpperCase() + t.slice(up.length + 1);
      return s; }
    return el("ol", { className: "steps" },
      first ? step(lost || n && n.status === "uploading" && !u || u && u.state === "fail" ? "bad" : "now", u ? upBits(u) : [status(n), laneOf(n)])
        : step("done", el("span", { className: "small" }, tr("The file is fully uploaded, {0}", size(n.size)))),
      first ? step("next", el("span", { className: "small mute" }, tr("Processing"))) : step(bad ? "bad" : "now", short(), laneOf(n),
        run ? el("span", { className: "small mute" }, tr("{0}This runs on the server: it will not stop if you close the page or lose your connection.", n.why ? tr("{0} That is why it is being fully re-encoded, which takes a long time. ", n.why) : "")) : null),
      step("next", el("span", { className: "small mute" }, swap ? tr("It will replace the old one when ready") : tr("The video will open by itself when ready"))));
  }
  function stateBits(v) {
    var x = swapping(v), out = v.status === "ready" || x && !v.playable ? [] : v.playable ? [status(v), laneOf(v)].filter(Boolean) : [steps(v, upOf(v.id), false)];
    if (canStop(v)) out.push(el("div", { className: "btns" }, stopBtn(v)));
    if (!x && pausedOf(v)) out.push(el("div", { className: "btns" }, resumeBtn(v)));
    var ai = v.playable && aiBrief(v);
    if (ai) out.push(el("div", { className: "aitop" }, ai, el("div", { className: "btns" }, v.ai.state === "ready" ? btn(tr("Check the text"), function () { openAiText(v.ai.id, v.id); }, "main") : null, btn(tr("To the subtitles"), toAi))));
    if (x) out.push(el("div", { className: "swap" }, el("b", {}, tr("New file: {0}", x.u ? x.u.file.name : x.n.filename)), steps(x.n, x.u, true),
      v.playable ? el("span", { className: "small mute" }, tr("The old video is shown until it is ready.")) : null,
      el("div", { className: "btns" }, resumeBtn(v),
        !x.u && canStop(x.n) ? stopBtn(x.n) : null,
        !x.u && x.n.status === "error" && (x.n.has_source || x.n.refetch) ? btn(tr("Try again"), function () { act(api("POST", "/api/videos/" + x.n.id + "/retry"), tr("Added to the queue")).catch(quiet); }) : null,
        x.u ? x.u.state === "fail" && btn(tr("Another file"), function () { replaceSheet(v); }) : /uploading|error/.test(x.n.status) && btn(tr("Another file"), function () { replaceSheet(v); }),
        btn(tr("Cancel replacement"), function () {
          var gone = x.n ? x.n.id : x.u && x.u.id;
          dropUps(v.id);
          act(gone ? api("DELETE", "/api/videos/" + gone) : Promise.resolve(), tr("Cancelled")).catch(quiet);
        }, "danger"))));
    return out;
  }
  // Asl fayli serverda bo'lsa, qayta tayyorlash mumkin; tayyor bo'lguncha eski nusxa ko'rsatilaveradi
  // Yarmida to'xtab qolgan yuklash (sahifa yopilgan yoki telefon uxlagan): brauzer faylni unutadi, uni yana ko'rsatish kerak
  function pausedOf(v) { var n = v.swap || v; return n.status === "uploading" && !upOf(v.id) ? n : null; }
  function resumeBtn(v) {
    var n = pausedOf(v), home = seriesOf(v.id), kept = n && shelf[n.id];
    function go(f) { addFiles([f], home && home.id, v.swap && v.id, n); }
    if (kept) return btn(tr("Resume"), function () { delete kept.hold; go(kept.file); }, "main");
    return n && btn(tr("Choose the file and resume"), function () {
      choose(null, null, function (f) {
        if (f.size === n.size) go(f);
        else if (confirm(tr("This is a different file: its size is {0}, the unfinished one was {1}. Upload “{2}” from the beginning?", size(f.size), size(n.size), f.name))) addFiles([f], null, v.id);
      });
    }, "main");
  }
  function canRedo(v) { return v.redo && !v.refetch && (v.status === "ready" || v.status === "error") && !swapping(v); }
  function redo(v) { return api("POST", "/api/videos/" + v.id + "/retry"); }
  // Navbatdagi yoki ketayotgan ishni to'xtatish
  function canStop(v) { return /queued|processing|fetching/.test(v.status) && !swapping(v); }
  function halt(v) { return api("POST", "/api/videos/" + v.id + "/stop"); }
  function stopBtn(v) {
    return btn(tr("Stop"), function () {
      if (confirm(v.playable ? tr("Stop it? The video will still be shown as it is now.") : v.status === "fetching" ? tr("Stop the upload? You can resume it later.") : tr("Stop processing? It will start over next time.")))
        act(halt(v), tr("Stopped")).catch(quiet);
    }, "danger");
  }
  function replaceSheet(v) {
    show(tr("Replace file"), [el("section", {},
      el("p", {}, tr("Choose the correct file to replace “{0}”.", v.title)),
      el("p", { className: "mute" }, tr("The link, title, picture, statistics and place in the series stay the same. {0}", v.playable ? tr("Viewers will see the old video until the new file is ready.") : "")),
      el("div", { className: "btns" }, btn(tr("Choose file"), function () { openVideo(v.id); choose(null, v.id); }, "main"),
        btn(tr("From a link"), function () { linkSheet(null, v.id); }), btn(tr("From the server"), function () { importSheet(null, v.id); }), btn(tr("Back"), function () { openVideo(v.id); })))]);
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
    if (v.status === "queued") return el("span", { className: "small mute" }, v.partial ? tr("Open, extra qualities are queued") : v.playable ? tr("Queued for reprocessing") : tr("Uploaded, queued for processing"));
    if (v.status === "fetching") return el("span", { className: "small " + (v.error ? "err" : "mute") }, v.error || (!v.received ? tr("Waiting to download from: {0}", v.host)
      : tr("Uploading to the server: {0}{1}", v.size ? Math.floor(v.received / v.size * 100) + "%, " + size(v.received) + " / " + size(v.size) : size(v.received), stale() || (v.eta ? tr(", about {0} left", span(v.eta)) : ""))));
    if (v.status === "uploading") return el("span", { className: "small err" }, tr("The upload stopped at {0}%. {1}", Math.floor(v.received / v.size * 100), shelf[v.id] ? tr("It can be resumed.") : tr("Choose the same file again and it will resume.")));
    return el("span", { className: "small mute" }, (v.partial ? tr("Open, extra qualities are being prepared") : v.playable ? tr("Reprocessing") : tr("Uploaded, processing")) + (v.tries > 1 ? tr(" (attempt {0})", v.tries) : "") + ": " + (v.progress ? percent(v.progress) : tr("checking the file")) + (stale() || (v.eta ? tr(", about {0} left", span(v.eta)) : "")));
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
      return el("div", { className: "moving" }, el("span", { className: "small " + (k.state === "error" ? "err" : "mute") }, k.name + (k.state === "copy" ? tr(": copying, {0}%", Math.floor(k.progress * 100))
        : k.state === "error" ? tr(": not copied. {0}", k.error) : tr(": queued for copying"))), k.state === "copy" ? el("div", { className: "lane thin" }, bar) : null);
    });
  }
  function row(v, file) {
    var pic = el("div", { className: "pic" });
    if (v.poster) pic.style.backgroundImage = "url('" + v.poster + "')";
    var sw = swapLine(v);
    return el("button", { type: "button", className: "item", on: { click: function () { openVideo(v.id); } } },
      pic, el("b", {}, v.title, file ? el("small", { className: "mute why" }, file) : null), sw ? sw[0] : status(v),
      el("div", {}, sw ? sw[1] : laneOf(v), v.playable && [tracks(v)].concat(movingLines(v), aiBrief(v) || [], liveLine(v.id))));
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
  var SORTS = { videolar: [["new", tr("Newest")], ["old", tr("Oldest")], ["name", tr("Title")], ["views", tr("Most viewed")], ["size", tr("Largest")]],
    seriallar: [["new", tr("Recently updated")], ["name", tr("Title")], ["views", tr("Most viewed")], ["count", tr("Most episodes")]],
    efir: [["new", tr("Newest")], ["name", tr("Title")], ["views", tr("Most viewed")]] };
  function sortOf(page) { var k = ""; try { k = localStorage.getItem("saralash-" + page); } catch (e) {} return SORTS[page].some(function (x) { return x[0] === k; }) ? k : "new"; }
  function views(id) { return T && T.views[id] || 0; }
  function byName(a, b) { return a.title.localeCompare(b.title, "uz", { numeric: true, sensitivity: "base" }); }
  function kindOf(v) {
    var u = upOf(v.id), x = v.swap || v;
    return u ? u.state === "fail" ? "bad" : "work" : /error|uploading/.test(x.status) ? "bad" : x.status !== "ready" || aiBusy(v.ai) ? "work" : v.ai && v.ai.state === "error" && !v.ai.stale ? "bad" : "";
  }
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
      x = btn("×", function () { i.value = ""; x.hidden = true; go(""); i.focus(); }, "", { "aria-label": tr("Clear"), hidden: !value });
    if (id) i.id = id;
    return el("div", { className: "seek" }, i, x);
  }
  function finder(page, label) {
    var pick = el("select", { "aria-label": tr("Order"), on: { change: function () { try { localStorage.setItem("saralash-" + page, this.value); } catch (e) {} find.n = STEP; this.blur(); relist(); } } },
      SORTS[page].map(function (x) { return el("option", { value: x[0] }, x[1]); }));
    pick.value = sortOf(page);
    return el("div", { className: "find" }, seekBox(label, find.q, function (q) { find.q = q; find.n = STEP; relist(true); }, "find"), pick);
  }
  function clearFind() { find.q = find.state = ""; find.n = STEP; draw(true); }
  var LISTS = { videolar: foundVideos, seriallar: foundSeries, efir: foundChannels };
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
    var n = { "": all.length, work: 0, bad: 0 }, on = !!(find.q.trim() || find.state), vids = page === "videolar";
    all.forEach(function (x) { var k = kinds(x); if (k.work) n.work++; if (k.bad) n.bad++; });
    var chips = n.work || n.bad || find.state ? el("div", { className: "chips", role: "group", "aria-label": tr("Status") }, [["", tr("All")], ["work", tr("In progress")], ["bad", tr("Error")]].map(function (c) {
      return c[0] && !n[c[0]] && find.state !== c[0] ? null : btn(c[1] + " " + n[c[0]], function () { find.state = c[0]; find.n = STEP; relist(); }, "", { "aria-pressed": String(find.state === c[0]) }); })) : null;
    var left = list.length - find.n, q = find.q.trim();
    return [chips, on && (list.length || first.length) ? el("p", { className: "small mute", role: "status" }, tr("Found: {0}{1}", list.length, first.length)) : null,
      list.length || first.length ? el("div", { className: "rows" }, first, list.slice(0, find.n).map(draw1)) : on ? el("div", { className: "none", role: "status" },
        el("p", {}, q ? (vids ? tr("No videos found for “{0}”.", q) : tr("No series found for “{0}”.", q)) : find.state === "bad" ? (vids ? tr("No videos with errors.") : tr("No series with errors.")) : vids ? tr("No videos in progress now.") : tr("No series in progress now.")), btn(tr("Show all"), clearFind)) : null,
      left > 0 ? el("div", { className: "btns more" }, btn(tr("Show more ({0} left)", left), function () { find.n += STEP; relist(); })) : null,
      q && other ? el("p", { className: "small" }, el("a", { href: page === "videolar" ? "#seriallar" : "#videolar", on: { click: function () { find.keep = true; } } },
        tr("Also found in “{0}”: {1}", page === "videolar" ? tr("Series") : tr("Videos"), other))) : null];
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
    var none = el("p", { className: "small mute", hidden: true }, tr("Nothing found.")), all = btn(tr("Select all"), function () {
      var on = !seen().every(function (r) { return r.node.querySelector("input").checked; });
      seen().forEach(function (r) { var i = r.node.querySelector("input"); if (i.checked !== on) { i.checked = on; i.dispatchEvent(new Event("change")); } });
      name();
    });
    function seen() { return rows.filter(function (r) { return !r.node.hidden; }); }
    function name() { var s = seen(); all.textContent = s.length && s.every(function (r) { return r.node.querySelector("input").checked; }) ? tr("Clear selection") : s.length < rows.length ? tr("Select found ({0})", s.length) : tr("Select all"); all.disabled = !s.length; }
    function go(q) { var m = seek(q); rows.forEach(function (r) { r.node.hidden = !!q.trim() && !m(r.text); }); none.hidden = seen().length > 0; if (many) name(); }
    if (many) rows.forEach(function (r) { r.node.addEventListener("change", name); });
    if (value) go(value);
    return [rows.length > 8 || value ? seekBox(tr("Search"), value, go) : null, many && rows.length > 1 ? el("div", { className: "btns" }, all) : null, none];
  }

  // Tayyor videolarning diskda qolgan asl fayllari
  function spare() { return S.videos.filter(function (v) { return v.has_source && v.status === "ready" && !v.partial && !v.swap && v.looked && !v.lost.length; }); }
  // Asl faylda bor, tayyor nusxaga o'tmagan narsalar
  function lost(v) {
    var pics = v.lost.filter(function (x) { return x !== "hevc"; });
    return (pics.length ? [tr("image subtitles ({0})", pics.join(", "))] : []).concat(v.lost.indexOf("hevc") >= 0 ? [tr("the original H.265 picture")] : []);
  }
  function spareNote(always) {
    var list = spare(), sum = list.reduce(function (a, v) { return a + v.size; }, 0);
    if (!list.length || !always && (S.settings.keep_source || sum < 1073741824)) return null;
    return el("div", { className: "spare" }, el("p", { className: "small mute" }, tr("Original files of finished videos still on disk: {0}, {1}.", list.length, size(sum))),
      el("div", { className: "btns" }, btn(tr("Delete original files"), function () {
        if (!confirm(tr("Delete original files ({0})? This frees {1}. The videos keep working and lower qualities can still be added later. To reprocess from scratch you would need to upload the file again.", list.length, size(sum)))) return;
        act(api("POST", "/api/sources/clean")).then(function (d) { toast(tr("{0} freed", size(d.freed))); draw(true); }).catch(quiet);
      })));
  }

  function pageVideos() {
    var own = ups.filter(function (u) { return !u.series && !u.replace; }), parts = Object.keys(homes).length, list = singles();
    var stuck = list.filter(isStuck);
    return [el("div", { className: "top" }, el("h1", {}, tr("Videos")),
        el("div", {}, btn(tr("From the server"), openImport), btn(tr("From a link"), function () { linkSheet(null); }), btn(tr("Upload video"), function () { choose(); }, "main"))),
      parts ? el("p", { className: "small mute" }, tr("Episodes are kept in "), el("a", { href: "#seriallar" }, tr("Series")), tr(": {0}.", parts)) : null,
      stuck.length ? el("div", { className: "btns stuck" }, btn(tr("Delete failed ones ({0})", stuck.length), function () { cleanSheet(stuck); }, "danger")) : null,
      spareNote(false),
      !list.length && !own.length
        ? el("div", { className: "empty" }, el("h2", {}, parts ? tr("No separate videos") : tr("Upload your first video")),
            el("p", { className: "mute" }, tr("MP4, MKV, AVI, MOV, TS and other formats work. Qualities and audio languages are picked out automatically.")))
        : null,
      list.length + own.length > 1 ? finder("videolar", tr("Search videos")) : null,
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
    fill($("sheetbody"), el("div", { className: "bar" }, to && btn(tr("‹ Back"), goBack, "goback", { title: to.title ? tr("Back to “{0}”", to.title) : "" }), el("h2", {}, title), btn(tr("Close"), function () { sheet.close(); })));
    $("sheetbody").append.apply($("sheetbody"), nodes.filter(Boolean));
    if (!sheet.open) { sheet.showModal(); placeLink(); history.pushState({ sheet: 1 }, ""); }
    sheet.scrollTop = 0;
  }
  if (history.state && history.state.sheet) history.replaceState(null, "");      // sahifa yangilangan, oyna esa yopiq
  addEventListener("popstate", function () {
    if (!sheet.open || history.state && history.state.sheet) return;
    if (goBack()) history.pushState({ sheet: 1 }, ""); else sheet.close();
  });
  sheet.addEventListener("close", function () { trail = []; if (history.state && history.state.sheet) history.back(); fill($("sheetbody")); document.body.append($("toast")); placeLink(); draw(); });
  sheet.addEventListener("click", function (e) { if (e.target === sheet) sheet.close(); });

  function codeBox(title, text, hint) {
    return el("section", {}, el("h2", {}, title), hint && (hint.nodeType ? hint : el("p", { className: "small mute" }, hint)),
      el("textarea", { readOnly: true, rows: text.length > 90 ? 4 : 2, value: text, "aria-label": title, on: { focus: function () { this.select(); } } }),
      el("div", { className: "btns" }, btn(tr("Copy"), function () { copy(text); }, "main")));
  }
  function publicUrl(path) { return (S.server.video_https ? "https://" + S.server.video : location.origin) + path; }
  function frame(path) {
    return '<iframe src="' + publicUrl(path) + '" style="width:100%;aspect-ratio:16/9;border:0" referrerpolicy="no-referrer-when-downgrade" allow="autoplay; fullscreen; picture-in-picture; encrypted-media"></iframe>';
  }
  // Qidiruv yoqilgan bo'lsa, pastda video haqidagi belgi qo'shilgan kod ham bor: saytga umumiy qatorni (page.js) qo'yib bo'lmaydiganlar uchun
  var embedAgain = null;
  function embedBox(kind, id, hint) {
    var plain = frame("/" + kind + "/" + id), box = codeBox(tr("Embed code"), plain, hint), last = "";
    embedAgain = null;
    if (!S.settings.search.on) return el("div", { id: "embed" }, box);
    var place = el("div", {}), more = el("details", { on: { toggle: function () { embedAgain(); } } }, el("summary", {}, tr("Code with the description for search engines")), place);
    embedAgain = function () {                                // nomi, tavsifi yoki rasmi o'zgarsa, ochiq turgan kod ham yangilanadi
      var x = byId(kind === "v" ? S.videos : S.series, id), key = x && JSON.stringify([x.title, x.about, x.geo, S.settings.geo, S.settings.search, (x.poster || "").split("?")[1], (x.episodes || []).length]);
      if (!x || !more.open || key === last || !place.isConnected) return;
      last = key;
      api("GET", "/api/search/" + kind + "/" + id).then(function (d) {
        var text = '<div itemscope itemtype="https://schema.org/VideoObject">\n' + d.html + "\n" + plain + "\n</div>";
        // Video turgan sahifa: administrator yozib qo'ysa, tashriflar uni almashtira olmaydi
        var pg = el("input", { type: "url", value: d.pinned || "", placeholder: d.page || "https://", maxLength: 1000, "aria-label": tr("Page of this video on your site") });
        var pageForm = el("form", { on: { submit: function (e) { e.preventDefault(); act(api("POST", "/api/search/" + kind + "/" + id, { page: pg.value }), tr("Saved")).then(function () { last = ""; embedAgain(); }).catch(quiet); } } },
          el("label", { className: "small" }, tr("Page of this video on your site")),
          el("div", { className: "inline" }, pg, el("button", {}, tr("Save"))),
          el("p", { className: "small mute" }, d.pinned ? tr("Search engines get this page. Leave it empty to choose it by visits again.")
            : d.page ? tr("Chosen by visits: the page where most viewers opened the video. Write the address to fix it.") : tr("No page yet. Write the address, or it is found as viewers open the video.")));
        if (place.isConnected) fill(place, pageForm);
        if (d.html && place.isConnected) place.append(el("p", { className: "small mute" }, tr("For a site where the line from the settings cannot be added. If you change the title, description, picture or countries, copy it again.")),
          el("textarea", { readOnly: true, rows: 4, value: text, "aria-label": tr("Code with the description for search engines"), on: { focus: function () { this.select(); } } }),
          el("div", { className: "btns" }, btn(tr("Copy"), function () { copy(text); })));
      }).catch(quiet);
    };
    return el("div", { id: "embed" }, box, more);
  }
  function aboutBlock(val, save) {
    if (!S.settings.search.on) return null;
    var i = el("textarea", { value: val, maxLength: 2000, rows: 4, id: "f-about", "aria-label": tr("Description for search engines") });
    return el("section", {}, el("h2", {}, tr("Description for search engines")), el("p", { className: "small mute" }, tr("Shown under the title in results. If it is empty, the title is used.")),
      el("form", { on: { submit: function (e) { e.preventDefault(); act(save(i.value), tr("Saved")).catch(quiet); } } }, i, el("div", { className: "btns" }, el("button", {}, tr("Save")))));
  }
  function titleForm(val, save) {
    var i = el("input", { value: val, maxLength: 200, "aria-label": tr("Title") });
    return el("form", { className: "inline", on: { submit: function (e) { e.preventDefault(); act(save(i.value), tr("Saved")).catch(quiet); } } }, i, el("button", {}, tr("Save")));
  }

  function openVideo(id, ai) {                                // ai: oyna AI subtitr joyidan ochiladi
    var v = byId(S.videos, id);
    if (!v) return;
    var ready = v.status === "ready", play = v.playable, up = v.status === "uploading", home = seriesOf(id), add = el("select", { "aria-label": tr("Series::2") }, S.series.map(function (s) { return el("option", { value: s.id }, s.title); }));
    function back() { home ? openSeries(home.id) : sheet.close(); }
    function beside(d) {                                    // shu serialdagi qo'shni qism
      var list = home.episodes, x = list[list.findIndex(function (e) { return e.video_id === id; }) + d];
      return x ? function () { openVideo(x.video_id); } : null;
    }
    var ep = home && home.episodes.filter(function (e) { return e.video_id === id; })[0], bits = stateBits(v);
    show(v.title, [
      play && el("iframe", { src: "/v/" + id, allow: "autoplay; fullscreen", title: v.title }),
      home ? el("div", { className: "btns home" }, btn("‹", beside(-1), "", { disabled: !beside(-1), "aria-label": tr("Previous episode") }), el("span", { className: "small" }, tr("Season {0}, episode {1}", ep.season, ep.episode)), btn("›", beside(1), "", { disabled: !beside(1), "aria-label": tr("Next episode") }),
        sheet.open && trail.length && trail[0].id !== "s:" + home.id && trail[0].id !== "e:" + home.id ? btn(tr("Series “{0}”", home.title), function () { openSeries(home.id); }) : null) : null,
      el("section", { id: "vstate", hidden: !bits.length }, bits),
      play && el("section", {}, el("h2", {}, tr("Statistics")), figures(id), charts(id)),
      up ? null : embedBox("v", id, (play ? "" : tr("You can add the code now: the video will open by itself when ready. ")) + (embedHint() || "")),
      el("section", {}, el("h2", {}, tr("Title")), titleForm(v.title, function (t) { return api("PATCH", "/api/videos/" + id, { title: t }); })),
      up ? null : aboutBlock(v.about, function (t) { return api("PATCH", "/api/videos/" + id, { about: t }); }),
      home || !S.series.length ? null : el("section", {}, el("h2", {}, tr("Add to a series")), el("div", { className: "inline" }, add, btn(tr("Add"), function () {
        act(api("POST", "/api/series/" + add.value + "/add", { videos: [id] }), tr("Added to the series")).then(function (r) { if (r.note) toast(r.note); openSeries(add.value); }).catch(quiet); }))),
      v.poster ? coverEditor(v) : null,
      play ? frameEditor(v) : null,
      levelEditor(v.swap || v),
      ready && v.audio.length ? audioEditor(v) : null,
      play ? subsEditor(v) : null,
      play && v.audio.length ? aiBox(v) : null,
      play ? introEditor(v, home) : null,
      up ? null : el("section", { id: "vgeo" }, el("h2", {}, tr("Countries where it is shown")), geoEditor(v.geo, S.settings.geo, function (r) {
        act(api("PATCH", "/api/videos/" + id, { geo: r }), tr("Saved")).catch(quiet);
      })),
      ready ? copiesBlock(id) : null,
      play ? codeBox(tr("m3u8 link"), publicUrl("/v/" + id + ".m3u8"), tr("For your own player. It also works only on allowed domains.")) : null,
      play ? codeBox(tr("Picture link"), publicUrl("/v/" + id + ".jpg"), tr("To show the picture on your site or in your own player. The link stays the same even if you change the picture.")) : null,
      el("section", {}, el("h2", {}, tr("File")),
        el("p", { className: "small mute" }, v.filename + (play ? tr(". Finished video {0}{1}", size(v.hls_size), v.has_source ? tr(", original file {0}", size(v.size)) : tr(", original file deleted")) : v.size ? ", " + size(v.size) : ""), v.host && tr(". Source: {0}", v.host)),
        !ready || !v.has_source || S.settings.keep_source ? null : v.lost.length ? el("p", { className: "small" }, tr("The original file is kept because it has something the finished copy does not: {0}.{1} If you do not need it, delete it yourself.", lost(v).join(tr(" and ")), v.lost.indexOf("hevc") >= 0 ? tr(" Turn on “serve H.265 as is” under “Qualities” to keep that too.") : ""))
          : v.looked < 0 ? el("p", { className: "small" }, tr("The file could not be inspected, so the original was not deleted automatically.")) : null,
        el("div", { className: "btns", id: "vfile" }, fileBtns(v)))
    ], { id: home ? "e:" + home.id : "v:" + id, title: v.title, again: function () { openVideo(id); }, up: home && { title: home.title, again: function () { openSeries(home.id); } } });
    sheet.dataset.extra = extraKey(v); sheet.dataset.video = id; sheet.dataset.seen = [v.status, v.playable, v.version].join("|"); sheet.dataset.own = ownKey(v); sheet.dataset.acts = actsKey(v);
    if (ai) { toAi(); var y = sheet.scrollTop; setTimeout(function () { if (sheet.scrollTop === y) toAi(); }, 700); }      // tepadagi grafiklar chizilgach, joyi surilgan bo'lishi mumkin
  }
  function actsKey(v) { return [!!swapping(v), v.refetch, canRedo(v), v.has_source, v.status].join("|"); }
  // Fayl almashtirilayotganda eskisiga tegishli tugmalar turmaydi: yangisi bilan ishlash yuqoridagi blokda
  function fileBtns(v) {
    var id = v.id, x = swapping(v), home = seriesOf(id);
    function back() { home ? openSeries(home.id) : sheet.close(); }
    return [x ? null : btn(tr("Replace file"), function () { replaceSheet(v); }),
          !x && v.refetch && btn(tr("Upload again"), function () { act(redo(v), tr("The upload continues")).then(back).catch(quiet); }, "main"),
          canRedo(v) && btn(tr("Reprocess"), function () { act(redo(v), v.has_source ? tr("Added to the queue") : tr("Lower qualities are being remade")).then(back).catch(quiet); }),
          !x && v.has_source && v.status === "ready" && btn(tr("Delete original file"), function () {
            if (confirm(tr("Delete the original file? This frees {0}. The video keeps working and lower qualities can still be added later: they are made from the finished copy.{1}", size(v.size), v.lost.length ? tr(" Warning: only this file has {0}; it will be lost.", lost(v).join(tr(" and "))) : "")))
              act(api("DELETE", "/api/videos/" + id + "/source"), tr("Original file deleted")).then(function () { openVideo(id); }).catch(quiet);
          }, "danger"),
          btn(tr("Delete video"), function () {
            if (confirm(tr("Delete “{0}” permanently? This cannot be undone.", v.title)))
              { dropUps(id); act(api("DELETE", "/api/videos/" + id), tr("Video deleted")).then(back).catch(quiet); }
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
    if (sheet.open && embedAgain) embedAgain();
    if (sheet.open && aiAgain) aiAgain();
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
      var img = new Image(), url = URL.createObjectURL(file), fail = function () { URL.revokeObjectURL(url); no(new Error(tr("This picture could not be opened. Choose a JPG or PNG."))); };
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
  function coverEditor(v, url, again) {                       // url, again: jonli kanalda o'ziniki
    var air = !!url;
    url = url || "/api/videos/" + v.id; again = again || function () { openVideo(v.id); };
    var pic = el("div", { className: "cover" }), input = el("input", { type: "file", accept: "image/*", hidden: true });
    pic.style.backgroundImage = "url('" + v.poster + "')";
    function save(p, text) { act(p, text).then(again).catch(quiet); }
    input.addEventListener("change", function () {
      if (input.files[0]) save(shrink(input.files[0]).then(function (b) { return api("PUT", url + "/cover", b); }), tr("Picture saved"));
    });
    return el("section", { id: "cover" }, el("h2", {}, tr("Picture")),
      el("p", { className: "small mute" }, v.cover ? tr("The picture you uploaded. It is shown until playback starts.") : air ? tr("A frame from the broadcast, renewed every minute. It is shown until playback starts.") : tr("A frame from the video. It is shown until playback starts.")), v.poster ? pic : null, input,
      el("div", { className: "btns" }, btn(tr("Upload picture"), function () { input.click(); }, "main"),
        v.cover && btn(air ? tr("Go back to the frame from the broadcast") : tr("Go back to the video frame"), function () { save(api("DELETE", url + "/cover"), air ? tr("Saved") : tr("The video frame is back")); })));
  }

  // ---- hudud cheklovi: umumiy sozlamada (parent yo'q) va har bir videoda ----------------------
  var geoEdit = null;                                         // saqlanmagan tanlov sahifa yangilanganda yo'qolmasin
  var NEAR = ["UZ", "KZ", "KG", "TJ", "TM", "RU", "AZ", "TR"], CIS = ["UZ", "KZ", "KG", "TJ", "TM", "RU", "BY", "AZ", "AM", "MD"];
  var lands = [];
  try { if (LANG !== "uz") lands = [LANG, "ru"].map(function (l) { return new Intl.DisplayNames([l], { type: "region" }); }); } catch (e) { /* eski brauzer: o'zbekcha nomlar */ }
  function land(x) {                                                                       // Chrome qozoqcha va belaruscha nomlarni bilmaydi va inglizchasini beradi: o'rniga ruschasi
    try { var n = lands[0].of(x); return LANG === "en" || !/[a-z]/i.test(n) ? n : lands[1].of(x); } catch (e) { return DAVLATLAR[x] || x; }
  }
  function geoText(r) {
    var names = r.list.slice(0, 4).map(land).join(", ") + (r.list.length > 4 ? tr(" and {0} more", r.list.length - 4) : "");
    return r.mode === "only" ? tr("open only in: {0}", names) : r.mode === "except" ? tr("closed in: {0}", names) : tr("open everywhere");
  }
  function geoEditor(rule, parent, save) {
    var now = rule ? { mode: rule.mode, list: rule.list.slice() } : { mode: parent ? "" : "off", list: [] }, box = el("div", { className: "geo" });
    if (!parent) now = geoEdit = geoEdit || now;
    var all = Object.keys(DAVLATLAR).sort(function (a, b) { return land(a).localeCompare(land(b), LANG); });
    function add(x) { if (x) (x === "CIS" ? CIS : [x]).forEach(function (k) { if (now.list.indexOf(k) < 0) now.list.push(k); }); paint(); }
    function option(x) { return now.list.indexOf(x) < 0 ? el("option", { value: x }, land(x)) : null; }
    function paint() {
      var me = S.geo.me, shut = now.mode === "only" ? now.list.length && now.list.indexOf(me) < 0 : now.mode === "except" && now.list.indexOf(me) >= 0;
      var modes = [["off", tr("Open everywhere")], ["only", tr("Open only in selected countries")], ["except", tr("Closed in selected countries")]];
      if (parent) modes.unshift(["", tr("As in the general settings")]);
      box.replaceChildren.apply(box, [
        el("select", { "aria-label": tr("Where it is shown"), on: { change: function () { now.mode = this.value; paint(); } } }, modes.map(function (m) { return el("option", { value: m[0], selected: m[0] === now.mode }, m[1]); })),
        parent && !now.mode ? el("p", { className: "small mute" }, tr("Now: {0}.", geoText(parent))) : null,
        now.mode === "only" || now.mode === "except" ? el("div", { className: "lands" }, now.list.map(function (x) {
          return el("button", { type: "button", "aria-label": tr("Remove {0}", land(x)), on: { click: function () { now.list.splice(now.list.indexOf(x), 1); paint(); } } }, land(x), el("span", { "aria-hidden": "true" }, "×"));
        }), el("select", { className: "add", "aria-label": tr("Add a country"), on: { change: function () { add(this.value); } } }, el("option", { value: "" }, tr("+ Add a country")), el("option", { value: "CIS" }, tr("CIS countries, all")),
          el("optgroup", { label: tr("Nearby countries") }, NEAR.map(option)), el("optgroup", { label: tr("All countries") }, all.map(option)))) : null,
        me && shut ? el("p", { className: "small err" }, tr("Warning: the country you are in now ({0}) will be closed too. You will still see videos in the panel.", land(me))) : null,
        !S.geo.ready && now.mode && now.mode !== "off" ? el("p", { className: "small mute" }, tr("The country database is loading; you can save in a minute or two.")) : null,
        el("div", { className: "btns" }, btn(tr("Save"), function () { save(now.mode ? now : null); }, "main"))].filter(Boolean));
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
      box.replaceChildren.apply(box, [el("h2", {}, tr("Qualities")),
        el("p", { className: "small mute" }, (top ? tr("The video opens in its original quality: {0}p{1}. ", top, v.sizes[top] ? " (" + size(v.sizes[top]) + ")" : "") : own ? tr("Original quality of the file: {0}p. ", own) : "") +
          (!own ? v.codec ? tr("The original quality of the file could not be determined.") : tr("Once the original quality is known, lower ones will appear here.") : can.length ? tr("If viewers with slow internet need lower qualities, tick them. Processing takes time and uses disk space.") : tr("No lower quality is needed."))),
        can.length ? el("div", { className: "checks" }, can.map(function (q) {
          return el("label", {}, el("input", { type: "checkbox", checked: on.indexOf(q) >= 0, on: { change: function () {
            on = on.filter(function (x) { return x !== q; }).concat(this.checked ? q : []); paint(); } } }), q + "p", have.indexOf(q) >= 0 && v.sizes[q] ? el("span", { className: "small mute" }, size(v.sizes[q])) : null);
        })) : null,
        !hevc ? null : el("div", { id: "vhevc" },
          el("label", { className: "check" }, el("input", { type: "checkbox", checked: keep, on: { change: function () { keep = this.checked; paint(); } } }), tr("Also serve HEVC (H.265) as is")),
          el("p", { className: "small mute" }, hd ? tr("Ready: {0}p{1}, {2}, {3} Mbit/s on average.", h.q, h.range ? " HDR" : "", size(h.size), (h.avg / 1e6).toFixed(1)) :
            tr("Your file is HEVC. The picture is not re-encoded, and HDR is kept if present. Devices that can open it get this copy, the others get H.264. It takes about {0} more on disk.", size(v.size))),
          h && h.error && keep ? el("p", { className: "small" }, tr("Not added: {0} The video is shown in the H.264 copy.", h.error)) : null),
        top && (add.length || gone.length) ? el("p", { className: "small" }, (add.length ? tr("Will be made: {0}. ", names(add)) : "") + (gone.length ? tr("Will be deleted: {0}.", names(gone)) : "")) : null,
        can.length || hevc ? el("div", { className: "btns" }, btn(tr("Save qualities"), function () {
          var drop = names(gone) + (hd && !keep ? tr("{0}the original HEVC copy", gone.length ? tr(" and ") : "") : "");
          if (top && drop && !confirm(tr("Delete {0}? {1}", drop, hd && !keep && !v.has_source ? tr("The original file is not on the server: to get HEVC back later you would need to upload the video again.") : tr("You can make it again later if needed.")))) return;
          act(api("PATCH", "/api/videos/" + v.id, hevc && (keep !== was || v.keep >= 0) ? { qualities: on, hevc: keep } : { qualities: on }), top && (add.length || keep && !hd && hevc) ? tr("Added to the queue") : tr("Saved")).then(function () { openVideo(v.id); }).catch(quiet);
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
          el("input", { type: "radio", name: "def", checked: a.default, title: tr("This audio is on at the start"), "aria-label": tr("Start with {0}", a.name), on: { change: function () { list.forEach(function (x) { x.default = x === a; }); } } }),
          el("input", { value: a.name, maxLength: 80, "aria-label": tr("Name of audio {0}", i + 1), on: { input: function () { a.name = this.value; } } }),
          btn("↑", function () { move(i, -1); }, "", { disabled: !i, "aria-label": tr("Up") }),
          btn("↓", function () { move(i, 1); }, "", { disabled: i === list.length - 1, "aria-label": tr("Down") }),
          el("label", { className: "check small hid" }, el("input", { type: "checkbox", checked: !a.hidden, on: { change: function () { a.hidden = !this.checked; } } }), tr("Show in the player")), a.ch === 6 ? el("span", { className: "small mute" }, a.wide ? "7.1" : "5.1") : null);
      }));
    }
    paint();
    return el("section", {}, el("h2", {}, tr("Audio languages")),
      el("p", { className: "small mute" }, tr("They appear in the player menu in this order. The marked one is on at the start.")), wrap,
      el("div", { className: "btns" }, btn(tr("Save audio"), function () {
        act(api("PATCH", "/api/videos/" + v.id, { audio: list }), tr("Audio saved")).then(function () { openVideo(v.id); }).catch(quiet);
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
      toast((done.length ? tr("Added: {0}. ", done.length > 4 ? tr("{0} subtitles", done.length) : done.join(", ")) : "") + (wrong.length ? wrong[0] + (wrong.length > 1 ? tr(" {0} more were not added.", wrong.length - 1) : "") : ""));
      load().then(function () { after(done.length); }).catch(quiet);
    } } });
  }
  function subsEditor(v) {
    var list = v.subs.map(function (s) { return Object.assign({}, s); }), text = list.filter(function (s) { return !s.pic || s.ready; }), pics = list.filter(function (s) { return s.pic && !s.ready; });
    var file = subsPicker("/api/videos/" + v.id + "/subs", function () { openVideo(v.id); });
    var wrap = el("div", {}, text.map(function (s) {
      return el("div", { className: "aud subt" },
        el("input", { type: "checkbox", checked: s.default, title: tr("On at the start"), "aria-label": tr("{0}: on at the start", s.name), on: { change: function () {
          var me = this; wrap.querySelectorAll(".subt>input[type=checkbox]").forEach(function (x) { if (x !== me) x.checked = false; });
          text.forEach(function (x) { x.default = x === s && me.checked; });
        } } }),
        el("input", { value: s.name, maxLength: 80, "aria-label": tr("Subtitle name"), on: { input: function () { s.name = this.value; } } }),
        el("label", { className: "small shift" }, tr("Shift, seconds"), el("input", { value: s.shift || 0, inputMode: "text", autocomplete: "off", "aria-label": tr("{0}: delay in seconds", s.name), on: { input: function () { s.shift = this.value.replace(",", ".").trim() || 0; } } })),
        el("label", { className: "check small hid" }, el("input", { type: "checkbox", checked: !s.hidden, on: { change: function () { s.hidden = !this.checked; } } }), tr("Show in the player{0}", s.pic ? tr(" (image)") : "")),
        btn(tr("Delete"), function () {
          if (confirm(tr("Delete “{0}”?{1}", s.name, s.own ? "" : tr(" It was taken from inside the file; to get it back you would have to upload it as .srt."))))
            act(api("DELETE", "/api/videos/" + v.id + "/subs/" + s.n), tr("Subtitle deleted")).then(function () { openVideo(v.id); }).catch(quiet);
        }, "danger", { "aria-label": tr("Delete subtitle {0}", s.name) }));
    }));
    return el("section", { id: "vsubs" }, el("h2", {}, tr("Subtitles")),
      el("p", { className: "small mute" }, text.length ? tr("Viewers choose them in the player or turn them off. The one marked on the left is on at the start. If the text comes too early or too late, shift it: 1.5 is later, -1.5 is earlier.")
        : !v.looked && v.has_source ? tr("Checking for subtitles inside the file.") : tr("There are no text subtitles inside the file. You can add SRT, ASS or WebVTT yourself.")),
      pics.length ? el("p", { className: "small" }, tr("The file has image subtitles: {0}. {1}", pics.map(function (s) { return s.name + " (" + s.pic + ")"; }).join(", "), pics.some(function (s) { return s.ready === undefined || s.ready === null; }) && v.has_source ? tr("Their images are being extracted.") : tr("They could not be read and will not appear in the player. Upload an .srt file instead."))) : null,
      text.some(function (s) { return s.pic; }) ? el("p", { className: "small mute" }, tr("Those marked “image” are shown as pictures, as on Blu-ray or DVD. They are not visible when casting to a TV or in iPhone full screen; upload an .srt if you need them there.")) : null,
      wrap, file,
      el("div", { className: "btns" }, text.length ? btn(tr("Save subtitles"), function () {
        act(api("PATCH", "/api/videos/" + v.id, { subs: text }), tr("Subtitles saved")).then(function () { openVideo(v.id); }).catch(quiet);
      }, "main") : null, btn(tr("Upload subtitles"), function () { file.click(); })));
  }

  // ---- AI subtitr: ovozdan matn ------------------------------------------------------------
  // Dastur o'rnatilmagan bo'lsa, avval nima o'rnatilishi aytiladi. Keyin ovozdan matn yaratiladi, egasi uni tekshiradi va playerga chiqaradi
  var aprog = null, A = null;                                 // A: /api/ai javobi
  function aiBusy(j) { return j && /queued|running/.test(j.state); }
  function aiWhy(j) {
    return { video: tr("Waiting: a video is being processed. This will go on by itself afterwards."), memory: tr("Waiting: there is not enough free memory on the server now. It will go on by itself."),
      disk: tr("Waiting: the disk is almost full. Free some space and it will go on by itself."), source: tr("Waiting: the server that stores this video does not answer now.") }[j.why] || tr("In the queue");
  }
  function aiLeft(j, secs) { return j.at > 60 && j.spent > 20 && secs > j.at ? tr(", about {0} left", span((secs - j.at) * j.spent / j.at)) : ""; }
  function aiState(j, secs) {
    if (j.state === "running") return tr("Listening: {0} of {1}{2}", toClock(j.at), toClock(secs), stale() || aiLeft(j, secs));
    if (j.state === "queued") return aiWhy(j) + (j.at > 1 ? tr(" Done so far: {0} of {1}.", toClock(j.at), toClock(secs)) : "");
    if (j.state === "stopped") return j.at > 1 ? tr("Stopped at {0} of {1}", toClock(j.at), toClock(secs)) : tr("Stopped");
    if (j.state === "error") return j.error;
    if (!j.lines) return tr("No speech was found in this audio.");
    return !j.shown ? tr("The text is ready: {0} lines. Check it, then show it in the player.", j.lines) : j.shown === j.rev ? tr("Shown in the player, {0} lines.", j.lines) : tr("Shown in the player. Your later changes are not there yet.");
  }
  function aiLane(j, secs) {
    var i = el("i"); i.style.width = Math.min(100, j.at / (secs || 1) * 100) + "%";
    return aiBusy(j) || j.state === "stopped" && j.at > 1 ? el("div", { className: "lane", role: "progressbar", "aria-label": tr("AI subtitles"), "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": Math.floor(j.at / (secs || 1) * 100) }, i) : null;
  }
  function aiPercent(j, secs) { return Math.min(99, Math.floor(j.at / (secs || 1) * 100)); }
  // Bitta qisqa qator: videolar ro'yxatida, serial qismlarida va video oynasining tepasida. Jarayon ham, tekshirilishi kerak bo'lgan natija ham ichkariga kirmasdan ko'rinadi
  function aiBrief(v) {
    var j = v.ai, lane;
    if (!j || j.stale || j.state === "ready" && !j.lines) return null;
    lane = aiLane(j, v.duration); if (lane) lane.classList.add("thin");
    return el("div", { className: "aibrief" }, el("span", { className: "small " + (j.state === "error" ? "err" : j.state === "ready" ? "good" : "mute") },
      j.state === "running" ? tr("AI subtitles are being made: {0}%{1}", aiPercent(j, v.duration), stale() || aiLeft(j, v.duration))
        : j.state === "queued" ? tr("AI subtitles are in the queue") + (j.at > 1 ? ", " + aiPercent(j, v.duration) + "%" : "")
        : j.state === "error" ? tr("AI subtitles were not made. {0}", j.error) : tr("AI subtitles are ready: check the text and show it in the player")), lane);
  }
  function toAi() { var b = $("aibox"); if (b) b.scrollIntoView({ block: "start" }); }
  function mainAudio(v) { return v.audio.filter(function (a) { return a.default; })[0] || v.audio[0] || {}; }
  function setAprog(job) { if (job && job.state === "running") aprog = slide(aprog, job.percent ? job : { percent: 1, until: 2, message: tr("Installation started") }, tr("Installing")); else aprog = null; }
  function langNames(list) { return list.map(function (x) { return A.names[x] || x; }).join(", "); }
  function aiOffer(after) {
    var o = A.offer, job = A.job, run = job.state === "running";
    setAprog(job);
    return el("div", { id: "aioffer", className: "stack" },
      el("p", {}, tr("The server listens to the audio of a video and writes subtitles with exact times. You check the text, correct it if needed and show it in the player.")),
      el("p", {}, tr("It is free and everything happens on your own server: the audio and the text are not sent anywhere.")),
      el("p", {}, tr("It is not installed now. To turn it on, the server will download the speech recognition program (sherpa-onnx) and the model {0}: about {1}. If the main source does not answer, a larger copy is taken from the spare one, up to {2} in total.", o.model, size(o.usual), size(o.size))),
      el("p", {}, tr("While it works it takes about {0} of memory. It works only when the server is not processing videos and gives way to everything else.", size(o.ram * 1048576))),
      el("p", {}, tr("Languages it knows: {0}.", langNames(A.langs))),
      el("p", { className: "small mute" }, tr("The program is downloaded from PyPI and GitHub, the model from Hugging Face, and the checksum of each file is checked. Licences: Apache 2.0 and MIT, commercial use is allowed.")),
      !o.fits ? el("p", { className: "err", role: "alert" }, tr("This server has {0} of memory, and at least 4 GB is needed.", size(o.memory * 1048576))) : null,
      job.state === "error" ? el("p", { className: "err", role: "alert" }, job.message) : null,
      run ? [progBar(aprog, "aibar", tr("Installing")), el("p", { className: "small mute" }, tr("You can close this window: the installation goes on by itself."))] : null,
      el("div", { className: "btns" }, btn(run ? tr("Installing…") : job.state === "error" ? tr("Try again") : tr("Install"), function () {
        this.disabled = true;
        api("POST", "/api/ai", { on: true }).then(function (d) { A = d; after(); load().catch(quiet); }).catch(function (e) { toast(e.message); after(); });
      }, "main", { disabled: run || !o.fits })));
  }
  // O'rnatish oynasi. O'rnatilgach, kelgan joyiga o'zi qaytadi: u yerda subtitr yaratish tugmasi tayyor turadi
  function openAi(up) {
    var box = el("section", { id: "aisetup" }, el("p", { className: "mute" }, tr("Loading…"))), seen = "";
    function get() {
      return api("GET", "/api/ai").then(function (d) {
        A = d;
        if (!box.isConnected) return;
        if (A.on) { toast(tr("AI subtitles are installed")); return up.again(); }
        var key = JSON.stringify([A.job, A.offer]);
        if (key !== seen) { seen = key; fill(box, aiOffer(get)); }
      }).catch(function (e) { if (!A) fill(box, el("p", { className: "err" }, e.message)); });
    }
    show(tr("AI subtitles"), [box], { id: "ai", title: tr("AI subtitles"), again: function () { openAi(up); }, up: up });
    sheetSync = get;
    get();
  }
  // Video oynasida, "Subtitrlar" ostida: yaratish, borishi, natija va uni playerga chiqarish shu yerning o'zida
  var aiAgain = null;
  function aiBox(v) {
    var id = v.id, box = el("section", { id: "aibox" }, el("h2", {}, tr("AI subtitles")), el("p", { className: "mute small" }, tr("Loading…"))), jobs = null, seen = "", n = mainAudio(v).n;
    function track(x) { return (v.audio.filter(function (a) { return a.n === x; })[0] || {}); }
    function get() {
      if (jobs && !box.isConnected) return Promise.resolve();
      return Promise.all([A && A.on && A.job.state !== "running" ? A : api("GET", "/api/ai"), api("GET", "/api/videos/" + id + "/ai")]).then(function (r) { A = r[0]; jobs = r[1].jobs; paint(); },
        function (e) { if (!jobs) fill(box, el("h2", {}, tr("AI subtitles")), el("p", { className: "err small" }, e.message)); });
    }
    function call(method, url, d, done) { return api(method, url, d).then(function (r) { if (done) toast(typeof done === "string" ? done : done(r)); get(); load().catch(quiet); return r; }, function (e) { A = null; toast(e.message); get(); }); }
    function begin(again) {
      var a = track(n), warn = a.lang && A.langs.indexOf(a.lang) < 0;
      if (warn && !confirm(tr("The audio is marked as “{0}”, and this language is not among those the model knows: the text will most likely be wrong. Start anyway?", a.name))) return;
      var fold = box.querySelector("details"); if (fold) fold.open = false;
      call("POST", "/api/videos/" + id + "/ai", { audio: n, again: !!again }, tr("Added to the queue"));
    }
    function card(j) {
      var ready = j.state === "ready" && j.lines, lane = aiLane(j, v.duration);
      return el("div", { className: "aijob", "data-id": j.id }, el("div", { className: "aihead" }, el("b", {}, tr("From the audio “{0}”", track(j.audio).name || "?")), lane ? el("b", { className: "pc" }, aiPercent(j, v.duration) + "%") : null), lane,
        el("span", { className: "small " + (j.state === "error" ? "err" : ready && j.shown !== j.rev ? "good" : "mute") }, aiState(j, v.duration)),
        j.stale ? el("span", { className: "small err" }, j.stale) : null,
        el("div", { className: "btns" },
          ready ? btn(j.shown ? tr("Edit the text") : tr("Check the text"), function () { openAiText(j.id, id); }, j.shown ? "" : "main") : null,
          ready && j.shown !== j.rev ? btn(j.shown ? tr("Update in the player") : tr("Show in the player"), function () {
            call("POST", "/api/ai/" + j.id + "/publish", { rev: j.rev, lang: j.lang }, function (d) { return tr("In the player now: {0}", d.name); });
          }, j.shown ? "main" : "") : null,
          aiBusy(j) ? btn(tr("Stop"), function () { call("POST", "/api/ai/" + j.id + "/stop"); }) : null,
          /stopped|error/.test(j.state) && !j.stale ? btn(j.at > 1 ? tr("Continue") : tr("Try again"), function () { call("POST", "/api/ai/" + j.id + "/resume"); }, "main") : null,
          aiBusy(j) ? null : btn(tr("Delete"), function () {
            if (confirm(j.shown ? tr("Delete this text? The subtitles already shown in the player will stay, but you will not be able to edit them here.") : tr("Delete this text? This cannot be undone."))) call("DELETE", "/api/ai/" + j.id, null, tr("Deleted"));
          }, "danger")));
    }
    function paint() {
      v = byId(S.videos, id) || v;
      var key = JSON.stringify([A, jobs, v.audio, v.duration]), a = document.activeElement;
      if (key === seen || a && a.tagName === "SELECT" && box.contains(a)) return;
      seen = key;
      var more = box.querySelector("details[open]"), busy = jobs.filter(function (j) { return aiBusy(j) && j.audio === n; })[0], had = jobs.filter(function (j) { return j.audio === n && !j.stale && j.state !== "error"; })[0];
      setAprog(A.job);
      if (!A.on) return fill(box, el("h2", {}, tr("AI subtitles")), jobs.filter(function (j) { return j.state === "ready"; }).map(card),        // dastur olib tashlangan bo'lsa ham tayyor matnlar ochiladi
        aprog ? progBar(aprog, "aibar", tr("Installing")) : el("p", { className: "small mute" }, tr("The server can listen to the film and write the subtitles itself. It is free, and nothing leaves your server.")),
        el("div", { className: "btns" }, btn(aprog ? tr("Details") : tr("Turn on AI subtitles"), function () { openAi({ title: v.title, again: function () { openVideo(id, true); } }); })));
      var make = el("div", { className: "stack", id: "ainew" },
        v.audio.length > 1 ? el("label", {}, tr("Which audio to listen to"), el("select", { id: "f-aiaudio", on: { change: function () { n = +this.value; seen = ""; this.blur(); paint(); } } }, v.audio.map(function (x) { return el("option", { value: x.n, selected: x.n === n }, x.name); }))) : null,
        el("p", { className: "small mute" }, had && had.state === "ready" && !busy ? tr("The new text is made separately, the existing one is not touched.") : tr("The subtitles will be in the language spoken in the audio. It is recognised automatically: {0}.", langNames(A.langs))),
        el("div", { className: "btns" }, btn(tr("Make subtitles"), function () { begin(!!had); }, jobs.length ? "" : "main", { disabled: !!busy })));
      fill(box, el("h2", {}, tr("AI subtitles")), jobs.length ? null : el("p", { className: "small mute" }, tr("The server listens to the audio of a video and writes subtitles with exact times. You check the text, correct it if needed and show it in the player.")),
        jobs.map(card), jobs.length ? el("details", { open: !!more }, el("summary", {}, tr("Make once more")), make) : make);
    }
    aiAgain = get;
    get();
    return box;
  }

  // Matnni tekshirish oynasi: yozuvlar, yonida video. O'zgarishlar o'zi saqlanadi, playerga esa faqat tugma bosilganda chiqadi
  var CUES = 40;
  function fine(t) { var d = Math.round(t * 10), s = Math.floor(d / 10); return toClock(s) + "." + d % 10; }
  function unclock(x) {
    var m = /^\s*(?:(?:(\d{1,2}):)?(\d{1,3}):)?(\d{1,5}(?:[.,]\d{1,3})?)\s*$/.exec(x);
    return m ? (+m[1] || 0) * 3600 + (+m[2] || 0) * 60 + +m[3].replace(",", ".") : NaN;
  }
  function openAiText(job, id) {
    var v = byId(S.videos, id), box = el("section", { id: "aitext" }, el("p", { className: "mute" }, tr("Loading…"))), cues = [], j = null, from = 0, lang = "", seems = [], tongue = el("div", { className: "stack", id: "aitongue" });
    var note = el("span", { className: "small mute", role: "status", id: "ainote" }), list = el("div", { id: "ailines" }), pager = el("div", { className: "btns aipager" }), bar = el("div", { className: "aibar" }, note), last = el("div", { className: "btns" }), dirty = false, saving = null, timer, lit = null;
    var player = el("iframe", { allow: "autoplay; fullscreen", title: v.title }), out = el("div", { className: "btns" });
    function says(t, bad) { note.textContent = t; note.className = "small " + (bad ? "err" : "mute"); }
    function touch() { dirty = true; says(tr("Not saved yet")); clearTimeout(timer); timer = setTimeout(function () { save().catch(quiet); }, 1200); }
    function save() {                                         // bir vaqtda bitta saqlash: navbatdagisi oldingisi tugagach ketadi
      if (saving) return saving.then(save, save);
      if (!dirty) return Promise.resolve();
      clearTimeout(timer); dirty = false; says(tr("Saving…"));
      saving = api("PUT", "/api/ai/" + job, { rev: j.rev, cues: cues }).then(function (d) { saving = null; j = d.job; if (!dirty) says(tr("All changes are saved")); buttons(); },
        function (e) { saving = null; dirty = true; says(e.message, true); if (!e.code) timer = setTimeout(function () { save().catch(quiet); }, 8000); throw e; });
      return saving;
    }
    function video() { try { return player.contentDocument.querySelector("video"); } catch (e) { return null; } }
    function play(t) {
      var x = video(), big = x && player.contentDocument.getElementById("big");
      if (!x) return;
      function go() { x.currentTime = t; var p = x.play(); if (p && p.catch) p.catch(quiet); }
      if (x.readyState) return go();
      x.addEventListener("loadedmetadata", go, { once: true });
      if (big && x.paused) big.click();
    }
    function row(c, k) {
      function when(i, name) {
        return el("input", { value: fine(c[i]), inputMode: "text", autocomplete: "off", maxLength: 12, "aria-label": name, on: { change: function () {
          var t = unclock(this.value);
          if (isNaN(t)) { toast(tr("Write the time like this: 1:02:03.5")); this.value = fine(c[i]); return; }
          c[i] = t; this.value = fine(t); touch();
          var was = cues.slice(); cues.sort(function (a, b) { return a[0] - b[0] || a[1] - b[1]; });
          if (was.some(function (x, n) { return x !== cues[n]; })) { from = Math.floor(cues.indexOf(c) / CUES) * CUES; paint(); }
        } } });
      }
      return el("div", { className: "cue", "data-k": k }, btn("▶", function () { play(Math.max(0, c[0] - 0.3)); }, "", { "aria-label": tr("Play from {0}", fine(c[0])) }),
        when(0, tr("Start of line {0}", k + 1)), when(1, tr("End of line {0}", k + 1)),
        btn("+", function () { var b = cues[k + 1], a = c[1] + 0.1; cues.splice(k + 1, 0, [a, b ? Math.max(a + 0.5, Math.min(a + 2, b[0] - 0.05)) : a + 2, ""]); paint(); list.querySelector('[data-k="' + (k + 1) + '"] textarea, #ailines .cue:last-child textarea').focus(); says(tr("Write the text of the new line")); }, "", { "aria-label": tr("Add a line after this one"), title: tr("Add a line after this one") }),
        btn("×", function () { cues.splice(k, 1); touch(); if (from >= cues.length) from = Math.max(0, from - CUES); paint(); }, "danger", { "aria-label": tr("Delete line {0}", k + 1), title: tr("Delete line {0}", k + 1) }),
        el("textarea", { value: c[2], rows: 2, maxLength: 500, "aria-label": tr("Text of line {0}", k + 1), on: { input: function () { c[2] = this.value; touch(); } } }));
    }
    function turn(to) { from = to; paint(); list.scrollIntoView({ block: "start" }); }
    function paint() {
      fill(list, cues.slice(from, from + CUES).map(function (c, k) { return row(c, from + k); }));
      lit = null;
      fill(pager, cues.length > CUES ? [btn("‹", function () { turn(Math.max(0, from - CUES)); }, "", { disabled: !from, "aria-label": tr("Previous lines") }),
        el("span", { className: "small" }, tr("{0}–{1} of {2}", from + 1, Math.min(cues.length, from + CUES), cues.length)),
        btn("›", function () { turn(from + CUES); }, "", { disabled: from + CUES >= cues.length, "aria-label": tr("Next lines") })] : null);
    }
    function current() {                                      // hozir aytilayotgan yozuv
      var x = video(), t = x && x.currentTime;
      if (!x || !x.readyState) return -1;
      for (var k = 0; k < cues.length && cues[k][0] <= t; k++) if (t < cues[k][1]) return k;
      return -1;
    }
    function publish() {                                      // ro'yxatning tepasida ham, oxirida ham turadi: tekshirib bo'lgan odam pastda bo'ladi
      return btn(j.shown ? tr("Update in the player") : tr("Show in the player"), function () {
        save().then(function () { return api("POST", "/api/ai/" + job + "/publish", { rev: j.rev, lang: lang }); }).then(function (d) {
          j = d.job; buttons(); toast(tr("In the player now: {0}", d.name)); load().catch(quiet); player.contentWindow.location.reload();
        }).catch(function (e) { says(e.message, true); toast(e.message); });
      }, "main", { disabled: !!j.shown && j.shown === j.rev && lang === j.lang });
    }
    // Matn qaysi tilda ekani. Bu tanlov tarjima qilmaydi, faqat playerdagi nomini belgilaydi: shuning uchun til oddiy yozuv bo'lib turadi
    function tell() {
      var odd = lang && seems.length && seems.indexOf(lang) < 0, near = seems[0], pick = el("select", { id: "f-ailang", "aria-label": tr("The language this text is written in"), on: { change: function () { lang = this.value; tell(); buttons(); } } },
        el("option", { value: "", selected: !lang }, tr("Not chosen")), A.langs.concat(Object.keys(A.names).filter(function (x) { return A.langs.indexOf(x) < 0; })).map(function (x) { return el("option", { value: x, selected: x === lang }, A.names[x]); }));
      fill(tongue, el("p", { className: "small" }, lang ? tr("The text is in this language: {0}. Viewers see this name in the player.", A.names[lang] || lang) : tr("The language of the text was not recognised. Choose it below: viewers see its name in the player.")),
        odd ? el("p", { className: "small err", role: "alert" }, tr("The text looks like {0}, but viewers would see the name “{1}”.", A.names[near], A.names[lang])) : null,
        odd ? el("div", { className: "btns" }, btn(tr("Set to {0}", A.names[near]), function () { lang = near; tell(); buttons(); }, "main")) : null,
        el("details", { open: !lang }, el("summary", {}, tr("The language is wrong")), el("div", { className: "stack" }, el("p", { className: "small mute" }, tr("Choose the language this text is really written in. This does not translate the text.")), pick)));
    }
    function buttons() {
      fill(last, publish());
      fill(out, publish(), ["srt", "vtt"].map(function (x) {
        return btn(tr("Download {0}", x.toUpperCase()), function () { save().then(function () { location.href = "/api/ai/" + job + "/file." + x; }).catch(function (e) { toast(e.message); }); });
      }));
    }
    show(tr("AI subtitles: the text"), [el("div", { className: "aiplayer" }, player, bar), box], { id: "at:" + job, title: tr("AI subtitles: the text"), again: function () { openAiText(job, id); }, up: { title: v.title, again: function () { openVideo(id, true); } } });
    Promise.all([api("GET", "/api/ai/" + job), A ? null : api("GET", "/api/ai").then(function (d) { A = d; })]).then(function (r) {
      j = r[0].job; cues = r[0].cues; lang = j.lang; seems = r[0].seems;
      player.src = "/v/" + id + "#audio=" + encodeURIComponent((v.audio.filter(function (a) { return a.n === j.audio; })[0] || {}).name || "");
      fill(box, el("p", { className: "small mute" }, tr("Press ▶ to hear a line. Names, numbers and places with loud music deserve a closer look. Changes are saved by themselves; viewers see them after you press the button below.")),
        j.stale ? el("p", { className: "small err" }, j.stale) : null,
        tongue,
        out, list, pager, last);
      bar.append(btn(tr("To the line being played"), function () {
        var k = current(); if (k < 0) return toast(tr("Nothing is being said at this moment of the video."));
        if (k < from || k >= from + CUES) { from = Math.floor(k / CUES) * CUES; paint(); }
        list.querySelector('[data-k="' + k + '"]').scrollIntoView({ block: "start" });
      }, "link"));
      says(tr("All changes are saved")); tell(); buttons(); paint();
    }).catch(function (e) { fill(box, el("p", { className: "err" }, e.message)); });
    var tick = setInterval(function () {
      if (!box.isConnected) { clearInterval(tick); clearTimeout(timer); removeEventListener("beforeunload", stay); if (dirty || saving) save().then(load).catch(function (e) { toast(tr("The last change was not saved: {0}", e.message)); }); return; }
      var k = current(), x = k < 0 ? null : list.querySelector('[data-k="' + k + '"]');
      if (x !== lit) { if (lit) lit.classList.remove("now"); if (x) x.classList.add("now"); lit = x; }
    }, 250);
    function stay(e) { if (dirty || saving) { e.preventDefault(); e.returnValue = ""; } }
    addEventListener("beforeunload", stay);
    sheetSync = function () {};                               // matn tahrirlanayotganda oyna qayta chizilmaydi
  }
  function aiBlock() {                                        // Sozlamalar: o'rnatilganmi, navbatda nima bor, olib tashlash
    var box = el("div", { className: "field", id: "aiset" }, el("h2", {}, tr("AI subtitles")));
    function paint() {
      if (!A.on) return fill(box, el("h2", {}, tr("AI subtitles")), aiOffer(get));
      fill(box, el("h2", {}, tr("AI subtitles")), el("p", {}, tr("Installed: {0}. To make subtitles, open a video: the button is under “Subtitles”.", A.offer.model)),
        el("p", { className: "small mute" }, tr("Languages it knows: {0}.", langNames(A.langs))),
        A.queue.map(function (j) { return el("div", { className: "aijob" }, btn(j.title, function () { openVideo(j.video_id, true); }, "link"), el("span", { className: "small mute" }, aiState(j, j.duration)), aiLane(j, j.duration)); }),
        el("div", {}, btn(tr("Remove AI subtitles"), function () {
          if (confirm(tr("Remove the program and the model? This frees about {0}. The subtitles and texts already made stay. Unfinished ones stop.", size(A.offer.taken)))) api("POST", "/api/ai", { on: false }).then(function (d) { A = d; toast(tr("It is being removed")); setTimeout(function () { load().then(get).catch(quiet); }, 4000); }).catch(function (e) { toast(e.message); });
        }, "danger")));
    }
    function get() { return api("GET", "/api/ai").then(function (d) { A = d; paint(); }).catch(quiet); }
    get();
    return box;
  }

  // ---- intro ------------------------------------------------------------------
  function toClock(t) { t = Math.round(t); var h = Math.floor(t / 3600), m = Math.floor(t / 60) % 60, s = t % 60; return (h ? h + ":" + (m < 10 ? "0" : "") : "") + m + ":" + (s < 10 ? "0" : "") + s; }
  function toSecs(x) {                                        // 1:25, 85 yoki 1:02:03
    var p = String(x).trim().split(":");
    if (!p[0] || p.length > 3 || p.some(function (y) { return !/^\d+([.,]\d+)?$/.test(y); })) return null;
    return p.reduce(function (a, y) { return a * 60 + parseFloat(y.replace(",", ".")); }, 0);
  }
  var BY = { auto: tr("Found automatically from the audio."), file: tr("Marked in the file itself."), hand: tr("Set by you.") };
  function introEditor(v, home) {
    var s = v.skips.intro || {}, mates = home ? home.episodes.filter(function (e) { return e.season === home.episodes.filter(function (x) { return x.video_id === v.id; })[0].season; }).length : 0;
    var a = el("input", { id: "in-a", value: s.b ? toClock(s.a) : "", placeholder: "0:45", autocomplete: "off" }), b = el("input", { id: "in-b", value: s.b ? toClock(s.b) : "", placeholder: "2:15", autocomplete: "off" });
    function send(value, season, done) { act(api("PATCH", "/api/videos/" + v.id, { intro: value, season: season }), done).then(function () { openVideo(v.id); }).catch(quiet); }
    function save(season) {
      var x = toSecs(a.value), y = toSecs(b.value);
      if (x === null || y === null) return toast(tr("Write the time like 1:25."));
      send([x, y], season, season ? tr("Applied to every episode of the season") : tr("Saved"));
    }
    return el("section", { id: "vintro" }, el("h2", {}, tr("Skip intro")),
      el("p", { className: "small mute" }, s.b ? tr("{0} During this time the player shows a “Skip intro” button.", BY[s.by]) : s.by === "none" ? tr("This episode is marked as having no intro.")
        : mates > 1 ? tr("Not found yet. Tasma compares the audio of a season’s episodes and finds the repeating part by itself. If it cannot, enter the time.")
        : home ? tr("Once the season has another episode, the intro is found automatically. For now you can enter the time by hand.") : tr("Enter the time and the player will show a “Skip intro” button.")),
      el("div", { className: "span2" }, el("label", { className: "small" }, tr("Start"), a), el("label", { className: "small" }, tr("End"), b)),
      el("div", { className: "btns" }, btn(tr("Save"), function () { save(false); }, "main"), mates > 1 ? btn(tr("For every episode of the season"), function () { save(true); }) : null,
        s.b ? btn(tr("No intro"), function () { send(null, false, tr("The button will no longer appear")); }) : null,
        mates > 1 && (s.by === "hand" || s.by === "none") ? btn(tr("Find it again automatically"), function () { send("auto", false, tr("Tasma will compare the episodes again")); }) : null));
  }

  function frameEditor(v) {
    var f = v.frame, high = f.length ? Math.round((1 - f[3]) * 100) : 0, side = f.length ? Math.round((1 - f[2]) * 100) : 0;
    if (!f.length) return null;
    return el("section", { id: "vframe" }, el("h2", {}, tr("Black bars")),
      el("p", { className: "small mute" }, tr("Black bars are burned into the file: {0}. The player moves them out of the frame and shows the picture larger. The video is not re-encoded.", [high ? tr("top and bottom {0}% in total", high) : "", side ? tr("sides {0}% in total", side) : ""].filter(Boolean).join(", "))),
      el("label", { className: "check" }, el("input", { type: "checkbox", checked: !v.whole, on: { change: function () { act(api("PATCH", "/api/videos/" + v.id, { whole: !this.checked }), tr("Saved")).then(function () { openVideo(v.id); }).catch(quiet); } } }), tr("Show without bars")));
  }
  function introNote(s) {
    var vs = s.episodes.map(function (e) { return byId(S.videos, e.video_id); }).filter(function (v) { return v && v.playable; }), n = vs.filter(function (v) { return v.skips.intro && v.skips.intro.b; }).length;
    return vs.length < 2 ? null : el("p", { className: "small mute" }, n ? tr("Episodes with an intro found: {1} of {0}. You can see and correct the time in the episode window.", vs.length, n) : tr("No intro found yet. You can enter the time in an episode window and apply it to the whole season."));
  }

  function linkSheet(series, replace) {
    function back() { replace ? openVideo(replace) : series ? openSeries(series) : sheet.close(); }
    var box = el("textarea", { rows: replace ? 2 : 5, spellcheck: false, placeholder: "https://…/film.mkv", "aria-label": tr("Links") });
    show(tr("Upload from a link"), [
      el("section", {}, el("p", { className: "mute" }, tr("The server downloads the file itself, not through your phone or computer. It continues even if you close the page.")), box,
        el("p", { className: "small mute" }, tr("{0}The link must lead to the file itself. Public sharing links from Yandex Disk, Google Drive and Dropbox work too.", replace ? "" : tr("If there are several, put each on a new line. "))),
        el("div", { className: "btns" }, btn(tr("Download"), function () {
          act(api("POST", "/api/videos/fetch", { urls: box.value, series_id: series, replace: replace }), tr("Download started")).then(function () { if (replace) dropUps(replace); back(); }).catch(quiet);
        }, "main"), series || replace ? btn(tr("Back"), back) : null))]);
    box.focus();
  }
  function openImport() { importSheet(null); }
  function importSheet(series, replace) {
    function back() { replace ? openVideo(replace) : series ? openSeries(series) : sheet.close(); }
    api("GET", "/api/import").then(function (d) {
      var picked = {}, rows = d.files.map(function (f) {
        return { text: f.name, node: el("label", { className: "pick" }, el("input", { type: replace ? "radio" : "checkbox", name: "imp", on: { change: function () { if (replace) picked = {}; picked[f.name] = this.checked; } } }), el("span", {}, f.name), el("span", { className: "small mute", style: "flex:none" }, size(f.size))) };
      });
      show(tr("Files on the server"), [
        el("p", { className: "mute" }, tr("Put large files into this folder over SFTP: {0}. Then add them here.", d.folder)),
        d.files.length ? el("section", {}, sifter(rows, !replace), rows.map(function (r) { return r.node; }), el("div", { className: "btns" }, btn(replace ? tr("Replace with this file") : tr("Add selected"), function () {
          var names = d.files.map(function (f) { return f.name; }).filter(function (n) { return picked[n]; });
          if (!names.length) return toast(tr("Select the files first."));
          act(api("POST", "/api/import", { names: names, series_id: series, replace: replace }), tr("Added to the queue::2")).then(function () { if (replace) dropUps(replace); back(); }).catch(quiet);
        }, "main"), series || replace ? btn(tr("Back"), back) : null)) : el("section", {}, el("p", {}, tr("The folder is empty now.")), series || replace ? el("div", { className: "btns" }, btn(tr("Back"), back)) : null)
      ]);
    }).catch(function (e) { toast(e.message); });
  }

  // ---- seriallar ------------------------------------------------------------------
  function seriesOf(vid) { return homes[vid]; }
  function seriesState(s) {                                   // ro'yxatda: qaysi qism yuklanyapti, tayyorlanyapti, nechtasi navbatda yoki xato
    var out = [], wait = 0, bad = 0, got = false;
    function name(e) { return tr("S{0} E{1} ", e.season, e.episode); }
    function add(text, lane) { out.push(el("span", { className: "small mute" }, text), lane); }
    ups.forEach(function (u) {
      var e = s.episodes.filter(function (x) { return x.video_id === (u.replace || u.id); })[0];
      if (u.series !== s.id && !(u.replace && e)) return;
      if (u.state === "fail") bad++; else if (u.state === "send") out = out.concat(upLine(u, tr("{0}uploading: ", e ? name(e) : "“" + u.file.name + "” "))); else wait++;
    });
    s.episodes.forEach(function (e) {
      var v = byId(S.videos, e.video_id), x = v && v.swap || v;
      if (!v || upOf(v.id) || x.status === "ready") return;
      if (x.status === "processing") add(tr("{0}processing: {1}", name(e), x.progress ? percent(x.progress) : tr("checking the file")) + stale(), laneOf(x));
      else if (x.status === "error" || x.status === "uploading") bad++;
      else if (x.status === "fetching" && x.received && !got) { got = true; add(tr("{0}downloading from a link", name(e)) + (x.size ? ": " + Math.floor(x.received / x.size * 100) + "%" : ""), laneOf(x)); }
      else wait++;
    });
    if (wait) out.push(el("span", { className: "small mute" }, tr("Episodes in the queue: {0}", wait)));
    if (bad) out.push(el("span", { className: "small err" }, tr("Episodes with errors: {0}", bad)));
    return [el("div", { className: "works" }, out)];
  }
  function pageSeries() {
    var i = el("input", { placeholder: tr("Series title"), maxLength: 200, "aria-label": tr("Series title") });
    return [el("div", { className: "top" }, el("h1", {}, tr("Series"))),
      el("form", { className: "inline", on: { submit: function (e) { e.preventDefault(); act(api("POST", "/api/series", { title: i.value }), tr("Series created")).then(function (d) { i.value = ""; openSeries(d.id); }).catch(quiet); } } }, i, el("button", { className: "main" }, tr("Create"))),
      S.series.length > 1 ? finder("seriallar", tr("Search series or episodes")) : null,
      el("div", { id: "found", "data-page": "seriallar", style: S.series.length > 1 ? "" : "margin-top:18px" }, S.series.length ? foundSeries() : null),
      !S.series.length && el("p", { className: "mute", style: "padding:14px 0" }, tr("Create a series and upload its episodes. They all open in one player at one link."))];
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
      if (f) save(shrink(f).then(function (b) { return api("PUT", "/api/series/" + id + "/cover", b); }), tr("Picture saved"));
      input.value = "";
    });
    function paint() {
      var s = byId(S.series, id), src = s && s.poster, pic = el("div", { className: "cover" });
      if (!s) return;
      if (src) pic.style.backgroundImage = "url('" + src + "')";
      fill(box, el("h2", {}, tr("Series picture")), el("div", { className: "sidepic" }, src ? pic : null, el("div", {},
        el("p", { className: "small mute" }, s.poster ? tr("This picture is shown in the player for every episode. Episodes with their own picture keep it.")
          : tr("If you upload a common picture, it is shown for every episode. Right now each episode shows its own.")),
        input, el("div", { className: "btns" }, btn(s.poster ? tr("Upload another picture") : tr("Upload picture"), function () { input.click(); }),
          s.poster && btn(tr("Remove picture"), function () { save(api("DELETE", "/api/series/" + id + "/cover"), tr("Picture removed")); })))));
    }
    paint();
    return box;
  }
  function seriesRow(s, hits, q) {
    var src = seriesPic(s), pic = el("div", { className: "pic" });
    if (src) pic.style.backgroundImage = "url('" + src + "')";
    var seasons = {}; s.episodes.forEach(function (e) { seasons[e.season] = 1; });
    var item = el("button", { type: "button", className: "item", on: { click: function () { openSeries(s.id, ""); } } }, pic, el("b", {}, s.title),
      el("span", { className: "small mute" }, s.episodes.length ? tr("Seasons: {0}, episodes: {1}", Object.keys(seasons).length, s.episodes.length) : tr("No episodes yet")),
      el("div", {}, seriesState(s).concat(s.episodes.length ? liveLine("s:" + s.id) : [])));
    return !hits.length ? item : el("div", { className: "withhits" }, item, el("div", { className: "hits" }, hits.slice(0, 5).map(function (e) {
      return el("button", { type: "button", className: "link", on: { click: function () { openVideo(e.video_id); } } }, tr("S{0} E{1}", e.season, e.episode), el("small", { className: "mute why" }, e.title || (byId(S.videos, e.video_id) || {}).filename)); }),
      hits.length > 5 ? btn(tr("{0} more episodes", hits.length - 5), function () { openSeries(s.id, q); }, "link") : null));
  }
  // Serial oynasidagi qidiruv, tanlangan fasl va turgan joyi: qismni ochib qaytganda yo'qolmaydi
  var part = {};
  sheet.addEventListener("close", function () { part = {}; });
  function openSeries(id, q) {
    var s = byId(S.series, id);
    if (!s) return;
    if (part.id !== id) part = { id: id, q: "", s: null, y: 0 };
    if (q !== undefined) part.q = q;
    var tools = el("div", { className: "parttools" }), nothing = el("p", { className: "small mute", role: "status", hidden: true }, tr("No such episode."));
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
        tools.replaceChildren.apply(tools, [key ? seekBox(tr("Episode number or title"), part.q, function (t) { part.q = t; sift(); }) : null, names.length > 1 && list.length > 8 ? el("div", { className: "chips", role: "group", "aria-label": tr("Season") }, [null].concat(names).map(function (x) {
          return btn(x === null ? tr("All seasons") : tr("Season {0}", x), function () { part.s = x; press(); sift(); }, "", { "data-s": x === null ? "" : x }); })) : null].filter(Boolean));
      }
      press();
      function press() { tools.querySelectorAll(".chips button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.s === (part.s === null ? "" : part.s))); }); }
    }
    var list = [], known = {}, gone = {}, dirty = false, had = s.episodes.length, wrap = el("div"), queue = el("div"),
      empty = el("p", { className: "mute" }, tr("No episodes yet. You can choose several files at once: the episode number is taken from the file name.")),
      head = el("div", { className: "ep th" }, el("span", {}, tr("Season")), el("span", {}, tr("Episode")), el("span", {}, tr("Title (optional)"))),
      save = el("div", { className: "btns" }, btn(tr("Save episodes"), function () { store(tr("Episodes saved")).then(function () { openSeries(id); }).catch(quiet); }, "main"));
    // Hammasini birdaniga: hozir band yoki qayta tayyorlanadigan narsasi yo'q qismlar o'tkazib yuboriladi
    function mine() { return list.map(function (e) { return byId(S.videos, e.video_id); }).filter(Boolean); }
    var none = el("div", { className: "btns" }, btn(tr("Stop all"), async function () {
      var vs = mine().filter(canStop), n = 0;
      if (!confirm(tr("Stop work on {0} episodes? Open episodes will still be shown as they are.", vs.length))) return;
      this.disabled = true;
      for (var i = 0; i < vs.length; i++) try { await halt(vs[i]); n++; } catch (e) {}
      this.disabled = false;
      toast(tr("Stopped in {0} episodes", n)); load().catch(quiet);
    }, "danger"));
    var srt = subsPicker("/api/series/" + id + "/subs", function (n) { if (n && !dirty) openSeries(id); });
    var all = el("div", { className: "btns" }, btn(tr("Reprocess all episodes"), async function () {
      var vs = mine(), can = vs.filter(canRedo), rest = vs.length - can.length;
      if (!confirm(tr("{0} episodes will be queued. The old copies are shown until the new ones are ready.{1}", can.length, rest ? tr(" The other {0} are skipped: busy now or have no quality to remake.", rest) : ""))) return;
      this.disabled = true;
      var n = 0, wrong = "";
      for (var i = 0; i < can.length; i++) try { await redo(can[i]); n++; } catch (e) { wrong = e.message; }
      this.disabled = false;
      toast(tr("{0} episodes queued{1}", n, wrong ? ". " + wrong : "")); load().catch(quiet);
    }));
    // Hali AI subtitri yo'q va ochilgan qismlar: hammasiga bitta tugma bilan, har birining asosiy ovozidan
    function deaf() { return mine().filter(function (v) { return v.playable && !swapping(v) && v.audio.length && !v.ai && !v.subs.some(function (x) { return x.ai; }); }); }
    var aiAll = btn(tr("AI subtitles for all episodes"), leave(async function () {
      var up = { title: s.title, again: function () { openSeries(id); } }, n = 0, wrong = "", can, rest;
      try { A = await api("GET", "/api/ai"); } catch (e) { return toast(e.message); }
      if (!A.on) return openAi(up);
      can = deaf().filter(function (v) { var a = mainAudio(v); return !a.lang || A.langs.indexOf(a.lang) >= 0; }); rest = mine().length - can.length;
      if (!can.length) return toast(tr("The language of these episodes is not among those the model knows."));
      if (!confirm(tr("Make AI subtitles for {0} episodes? They are made one after another from the main audio of each.{1}", can.length, rest ? tr(" The other {0} are skipped: they already have AI subtitles, are not ready or are in a language the model does not know.", rest) : ""))) return;
      aiAll.disabled = true;
      for (var i = 0; i < can.length; i++) try { if (!(await api("POST", "/api/videos/" + can[i].id + "/ai", { audio: mainAudio(can[i]).n })).old) n++; } catch (e) { wrong = e.message; }
      aiAll.disabled = false;
      toast(tr("{0} episodes queued{1}", n, wrong ? ". " + wrong : "")); load().catch(quiet);
    }));
    function store(done) { return act(api("PATCH", "/api/series/" + id, { episodes: list.map(function (e) { return { video_id: e.video_id, season: e.season, episode: e.episode, title: e.title }; }) }), done); }
    function num(e, key, lab) { return el("input", { type: "number", min: 0, value: e[key], inputMode: "numeric", "aria-label": lab, on: { input: function () { e[key] = this.value; dirty = true; } } }); }
    // Saqlanmagan raqam va nomlar boshqa oynaga o'tganda yo'qolmasin
    function leave(fn) { return function () { part.y = sheet.scrollTop; (dirty ? store(tr("Episodes saved")) : Promise.resolve()).then(fn).catch(quiet); }; }
    function make(e) {
      var info = el("div", { className: "file" }), last;
      e.node = el("div", { className: "ep" }, num(e, "season", tr("Season")), num(e, "episode", tr("Episode")),
        el("input", { value: e.title, maxLength: 200, "aria-label": tr("Episode title"), on: { input: function () { e.title = this.value; dirty = true; } } }),
        btn("×", function () { gone[e.video_id] = 1; dirty = true; sync(); }, "danger", { "aria-label": tr("Remove from the series"), title: tr("Remove from the series") }), info);
      e.paint = function () {
        var v = byId(S.videos, e.video_id), u = v && upOf(v.id), x = v && v.swap || v;
        if (!v) return;
        var key = JSON.stringify([link.down, v.filename, v.swap && v.swap.filename, x.status, x.error, x.received, x.eta, percent(x.progress), v.moving, v.ai, v.version, v.has_source, v.refetch, !!shelf[x.id], u && [u.state, u.wait, u.error, u.replace]]);
        if (key === last) return;
        last = key;
        info.replaceChildren.apply(info, [el("span", { className: "name" }, v.filename)].concat(
          swapping(v) ? [el("span", { className: "name" }, tr("New file: {0}", u ? u.file.name : v.swap.filename))].concat(u ? upBits(u) : [status(v.swap), laneOf(v.swap)]) : u ? upBits(u) : [status(v), laneOf(v)].concat(movingLines(v), aiBrief(v) || [], v.status === "ready" ? liveLine(v.id) : []),
          el("div", { className: "btns" }, btn(tr("Open"), leave(function () { openVideo(v.id); })), aiBrief(v) && v.ai.state === "ready" ? btn(tr("Check the text"), leave(function () { openAiText(v.ai.id, v.id); })) : null, swapping(v) ? null : btn(tr("Replace file"), leave(function () { replaceSheet(v); })),
            canStop(v) ? stopBtn(v) : null, resumeBtn(v),
            canRedo(v) ? btn(tr("Reprocess"), function () { act(redo(v), tr("Added to the queue")).catch(quiet); }) : null,
            v.refetch && !swapping(v) ? btn(tr("Upload again"), function () { act(redo(v), tr("The upload continues")).catch(quiet); }) : null)).filter(Boolean));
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
      all.hidden = mine().filter(canRedo).length < 2; none.hidden = mine().filter(canStop).length < 2; aiAll.hidden = !deaf().length;
      paintLive();
    }
    show(s.title, [
      s.episodes.length ? embedBox("s", id, embedHint(tr("All episodes are at this one link. Finished episodes are added by themselves."))) : null,
      seriesCover(id),
      el("section", {}, el("h2", {}, tr("Episodes")),
        el("div", { className: "btns" }, btn(tr("Upload episodes"), function () { choose(id); }, "main"),
          btn(tr("Choose from uploaded"), leave(function () { pickVideos(id); })), btn(tr("From the server"), leave(function () { importSheet(id); })), btn(tr("From a link"), leave(function () { linkSheet(id); }))),
        introNote(s), srt,
        empty, tools, head, wrap, nothing, queue, save, all, had ? el("div", { className: "btns" }, btn(tr("Upload subtitle files"), function () { srt.click(); }), aiAll) : null, none),
      had ? el("section", {}, el("h2", {}, tr("Statistics")), figures("s:" + id), charts("s:" + id)) : null,
      s.episodes.some(function (e) { return (byId(S.videos, e.video_id) || {}).playable; }) ? el("section", {}, el("h2", {}, tr("Preview")), el("iframe", { src: "/s/" + id, allow: "autoplay; fullscreen", title: s.title, loading: "lazy" })) : null,
      el("section", {}, el("h2", {}, tr("Title")), titleForm(s.title, function (t) { return api("PATCH", "/api/series/" + id, { title: t }); })),
      aboutBlock(s.about, function (t) { return api("PATCH", "/api/series/" + id, { about: t }); }),
      s.poster ? codeBox(tr("Picture link"), publicUrl("/s/" + id + ".jpg"), tr("To show the picture on your site. The link stays the same even if you change the picture.")) : null,
      el("div", { className: "btns" }, btn(tr("Delete series"), function () {
        if (confirm(tr("Delete the series “{0}”? The videos themselves stay under “Videos”.", s.title)))
          act(api("DELETE", "/api/series/" + id), tr("Series deleted")).then(function () { sheet.close(); }).catch(quiet);
      }, "danger"))
    ], { id: "s:" + id, title: s.title, root: true, again: function () { openSeries(id); } });
    sheetSync = sync; sync();
    if (part.y) { sheet.scrollTop = part.y; part.y = 0; } else if (q) tools.scrollIntoView();
  }
  // Hech qachon ochilmagan va xato bilan to'xtagan yozuvlar. Ishlayotgan yoki ochiq videolar bu yerga tushmaydi
  function isStuck(v) { return v.status === "error" && !v.playable && !swapping(v); }
  function cleanSheet(list) {
    var picked = {};
    list.forEach(function (v) { picked[v.id] = v.refetch && !v.stopped; });       // havolasi ishlamaganlari oldindan belgilanadi
    show(tr("Stopped with an error"), [el("section", {}, el("p", { className: "small mute" }, tr("Selected ones are removed for good, including unfinished files on the server. Open videos are not touched.")),
      list.map(function (v) {
        return el("label", { className: "pick" }, el("input", { type: "checkbox", checked: picked[v.id], on: { change: function () { picked[v.id] = this.checked; } } }),
          el("span", {}, v.title, el("small", { className: "err why" }, v.error || "")));
      }), el("div", { className: "btns" }, btn(tr("Delete selected"), async function () {
        var go = list.filter(function (v) { var x = byId(S.videos, v.id); return picked[v.id] && x && isStuck(x); }), n = 0, wrong = "";
        if (!go.length) return toast(tr("Nothing is selected."));
        if (!confirm(tr("Delete {0} entries? This cannot be undone.", go.length))) return;
        this.disabled = true;
        for (var i = 0; i < go.length; i++) try { await api("DELETE", "/api/videos/" + go[i].id); n++; } catch (e) { wrong = e.message; }
        toast(tr("Entries deleted: {0}{1}", n, wrong ? ". " + wrong : "")); sheet.close(); load().catch(quiet);
      }, "danger"), btn(tr("Cancel"), function () { sheet.close(); })))]);
  }
  function pickVideos(sid) {
    var picked = {}, bare = function (t) { return t.toLowerCase().replace(/[^a-z0-9а-яёўқғҳ]+/g, ""); }, name = bare(byId(S.series, sid).title);
    // Boshqa serialdagilar chiqmaydi, nomi shu serialga o'xshaganlari boshida turadi
    var free = S.videos.filter(function (v) { return !seriesOf(v.id); }).reverse().map(function (v) { return { v: v, like: name && bare(v.title + v.filename).indexOf(name) >= 0 ? 0 : 1 }; })
      .sort(function (a, b) { return a.like - b.like || a.v.title.localeCompare(b.v.title, "uz", { numeric: true }); }).map(function (x) { return x.v; });
    var rows = free.map(function (v) {
      return { text: v.title + " " + v.filename, node: el("label", { className: "pick" }, el("input", { type: "checkbox", on: { change: function () { picked[v.id] = this.checked; } } }), el("span", {}, v.title)) };
    });
    show(tr("Uploaded videos"), [free.length ? el("section", {}, sifter(rows, true), rows.map(function (r) { return r.node; }), el("div", { className: "btns" }, btn(tr("Add to a series"), function () {
      act(api("POST", "/api/series/" + sid + "/add", { videos: free.map(function (v) { return v.id; }).filter(function (x) { return picked[x]; }) }), tr("Added")).then(function (r) { if (r.note) toast(r.note); openSeries(sid); }).catch(quiet);
    }, "main"), btn(tr("Back"), function () { openSeries(sid); }))) : el("section", {}, el("p", {}, tr("There are no videos outside the series.")), el("div", { className: "btns" }, btn(tr("Back"), function () { openSeries(sid); })))]);
  }

  // ---- jonli efir -----------------------------------------------------------------------
  function airLine(x) {                                       // [belgi, matn]
    var l = x.levels[0];
    if (x.state === "off") return ["", tr("Turned off")];
    if (x.slow) return ["bad", tr("The processor cannot convert this channel in time: the picture will stutter. Choose fewer qualities.")];
    var ev = x.event || {}, soon = ev.on && ev.at * 1000 > Date.now();     // vebinar vaqtigacha tomoshabin sanoqni ko'radi
    if (x.on && x.state === "on") return ["on", tr("On air") + (l ? ": " + l.q + "p" + (l.fps >= 49 ? Math.round(l.fps) : "") + (l.avg ? ", " + speed(l.avg) : "") : "") + (x.source ? tr(". Now from spare source {0}", x.source) : "") + (soon ? tr(". Viewers see a countdown until {0}", clock(ev.at * 1000)) : "")];
    if (x.on) return ["bad", tr("The source was lost, reconnecting")];
    if (x.state === "bad") return ["bad", x.error + " " + tr("It is tried again automatically.")];
    if (S.air && x.list && x.list.items.length && ev.on && ev.at) return ["wait", soon ? tr("The webinar starts at {0}. Until then viewers see a countdown.", clock(ev.at * 1000)) : tr("The webinar is over: the programme was shown once. To show it again, set a new start time.")];
    if (S.air && x.list && x.sources[x.source] && x.sources[x.source].url === "list") return ["wait", x.list.items.length ? tr("The programme is being prepared") : tr("Add videos to the programme, and the channel starts by itself")];
    if (S.air && x.door && x.sources[x.source] && x.sources[x.source].url === "push") return ["wait", x.door.ready ? tr("Waiting for the broadcast from OBS, a camera or a phone") : tr("The program for receiving is not installed. Run on the server: sudo tasma live on")];
    return ["wait", S.air ? tr("Connecting to the source") : tr("The live service is not responding")];
  }
  function airNode(x) { var a = airLine(x); return el("span", { className: "small air " + a[0] }, el("i"), el("span", {}, a[1] + (x.on ? stale() : ""))); }
  function channelRow(x) {
    var pic = el("div", { className: "pic" });
    if (x.poster) pic.style.backgroundImage = "url('" + x.poster + "')";
    var ev = x.event || {};
    return el("button", { type: "button", className: "item", on: { click: function () { openChannel(x.id); } } }, pic, el("b", {}, x.title,
      ev.on ? el("span", { className: "tag" }, ev.at ? tr("Webinar, {0}", clock(ev.at * 1000)) : tr("Webinar")) : null), airNode(x), el("div", {}, liveLine(x.id)));
  }
  function foundChannels() {
    var q = find.q.trim(), m = seek(q), how = sortOf("efir"), list = S.channels.filter(function (x) { return !q || m(x.title); });
    if (how === "name") list.sort(byName); else if (how === "views") list.sort(function (a, b) { return views(b.id) - views(a.id); });
    var left = list.length - find.n;
    return [list.length ? el("div", { className: "rows" }, list.slice(0, find.n).map(channelRow))
        : el("div", { className: "none", role: "status" }, el("p", {}, tr("No channels found for “{0}”.", q)), btn(tr("Show all"), clearFind)),
      left > 0 ? el("div", { className: "btns more" }, btn(tr("Show more ({0} left)", left), function () { find.n += STEP; relist(); })) : null];
  }
  // Efir bo'limi yangi serverda o'chiq: nima o'rnatilishi, qancha joy olishi va qaysi portlar ochilishi aytiladi, rozilikdan keyin server o'zi o'rnatadi
  function liveOffer() {
    var job = S.live_job || {}, busy = job.state === "running";
    if (busy) setLprog(job.percent ? job : { percent: 1, until: 3, message: tr("Installation started") }); else lprog = null;
    return [el("div", { className: "top" }, el("h1", {}, tr("Live"))),
      el("section", { className: "block", id: "liveoffer" }, el("h2", {}, tr("Turn on live broadcasts")),
        el("p", {}, tr("Live channels by link, broadcasts from OBS, a camera or a phone with recording, 24/7 channels from your videos, sending to social networks and webinars.")),
        el("p", {}, tr("This section is off now, so nothing extra is installed or running on the server. To turn it on, the server will install:")),
        el("ul", {}, el("li", {}, tr("MediaMTX: receives broadcasts from OBS, cameras and phones and sends them to social networks. About 60 MB on disk.")),
          el("li", {}, tr("LiveKit: lets webinar guests speak from their browser. About 62 MB on disk, and its browser part about 0.7 MB. It runs only around a webinar with guests."))),
        el("p", {}, tr("These ports will be opened in the server firewall: 1935 (TCP), 8890 (UDP), 8189 (UDP and TCP), 7881 (TCP), 7882 (UDP). If your hosting has a firewall of its own, open them there too.")),
        el("p", { className: "small mute" }, tr("The programs are downloaded from GitHub and the browser part from npm, and the checksum of each is checked. Recordings take most of the space, not the programs.")),
        job.state === "error" ? el("p", { className: "err", role: "alert" }, job.message || tr("The live section was not turned on.")) : null,
        busy && lprog ? [progBar(lprog, "livebar", tr("Installing")), el("p", { className: "small mute" }, tr("It takes up to a minute, the page updates by itself."))] : null,
        el("div", { className: "btns" }, el("button", { type: "button", className: "main", disabled: busy, on: { click: function () {
          this.disabled = true;
          api("POST", "/api/live").then(function (d) { S.live_job = d.job; S.settings.live_on = d.on; draw(true); later(); }).catch(function (e) { toast(e.message); draw(true); });
        } } }, busy ? tr("Installing…") : job.state === "error" ? tr("Try again") : tr("Install and turn on"))))];
  }
  function pageLive() {
    if (!S.settings.live_on) return liveOffer();
    return [el("div", { className: "top" }, el("h1", {}, tr("Live")), el("div", {}, btn(tr("Add a channel"), newChannel, "main"))),
      S.channels.length && !S.air ? el("p", { className: "small err" }, tr("The live service is not responding. If this does not pass in a minute, run this on the server: sudo tasma restart")) : null,
      S.channels.length ? null : el("div", { className: "empty" }, el("h2", {}, tr("Add your first channel")),
        el("p", { className: "mute" }, tr("Press “Add a channel” and choose what it shows:")),
        el("ul", { className: "small mute" }, el("li", {}, tr("A TV channel, an IP camera or another stream by a link.")), el("li", {}, tr("Your own broadcast from OBS, a camera or a phone, with recording.")),
          el("li", {}, tr("Your uploaded videos around the clock, by a programme.")), el("li", {}, tr("A webinar: a page with a countdown, chat, questions and polls."))),
        el("p", { className: "small mute" }, tr("Any of them can also be sent to social networks."))),
      S.channels.length > 1 ? finder("efir", tr("Search channels")) : null,
      S.channels.length ? el("div", { id: "found", "data-page": "efir" }, foundChannels()) : null];
  }
  // Manbalar: birinchisi asosiy, qolganlari zaxira. checks: hozir ishlamayotganlarining sababi
  function sourcesBox(from, checks, links) {                // links: faqat havolalar (yangi kanalda turi alohida tanlanadi)
    var list = from.map(function (s) { return Object.assign({ url: "" }, s); }), wrap = el("div", { className: "srcs" });
    if (!list.length) list.push({ url: "" });
    function paint(focus) {
      wrap.replaceChildren.apply(wrap, list.map(function (s, i) {
        var said = el("p", { className: "small", role: "status", hidden: true }), more, name = i ? tr("Spare source {0}", i) : tr("Main source");
        if (s.url === "push" || s.url === "list") return el("div", { className: "src" }, el("b", { className: "small" }, name), el("p", {}, s.url === "list" ? tr("Your own videos, around the clock") : tr("OBS, a camera or a phone")),
          el("p", { className: "small mute" }, s.url === "list" ? tr("Videos follow one another and start again from the first. The order and times are set in the channel window, under “Programme”.") : tr("Tasma does not take the stream itself: it is sent here. The addresses for that are shown in the channel window.")),
          el("div", { className: "btns" }, i ? btn(tr("Make it the main one"), function () { list.splice(i, 1); list.unshift(s); checks = null; paint(); }) : null,
            btn(list.length > 1 ? tr("Remove") : tr("Use a link instead"), function () { list.splice(i, 1); if (!list.length) list.push({ url: "" }); checks = null; paint(); }, list.length > 1 ? "danger" : "")));
        function say(text, bad) { said.textContent = text; said.hidden = !text; said.className = "small" + (bad ? " err" : ""); }
        function field(key, label, hint) {
          return el("label", { className: "small" }, label, el("input", { value: s[key] || "", placeholder: hint, maxLength: 400, spellcheck: false, autocapitalize: "off", autocomplete: "off", on: { input: function () { s[key] = this.value.trim(); say(""); } } }));
        }
        function fits() { more.hidden = /^\s*(udp|rtp|srt):/i.test(s.url); }
        more = el("details", { open: !!(s.agent || s.referer) }, el("summary", { className: "small" }, tr("User-Agent and Referer")),
          el("p", { className: "small mute" }, tr("Fill in only if the source opens just for a certain program or site.")),
          field("agent", "User-Agent", tr("Chosen automatically")), field("referer", "Referer", "https://…"));
        if (checks && checks[i]) say(checks[i], true);
        var url = el("input", { value: s.url, maxLength: 2000, placeholder: "https://…/index.m3u8", inputMode: "url", spellcheck: false, autocapitalize: "off", autocomplete: "off", "aria-label": name, on: { input: function () { s.url = this.value.trim(); say(""); fits(); } } });
        if (focus === i) setTimeout(function () { url.focus(); });
        fits();
        return el("div", { className: "src" }, el("b", { className: "small" }, name), url, more, said, el("div", { className: "btns" },
          btn(tr("Check"), function () {
            var me = this;
            if (!s.url) return url.focus();
            me.disabled = true; say(tr("Opening the source. This can take up to 20 seconds."));
            api("POST", "/api/channels/check", s).then(function (d) {
              say(tr("It works: {0}.", [d.q + "p" + (d.fps >= 49 ? Math.round(d.fps) : ""), { h264: "H.264", hevc: "H.265", mpeg2video: "MPEG-2" }[d.codec] || String(d.codec).toUpperCase(), d.acodec ? { aac: "AAC", mp2: "MP2", mp3: "MP3", ac3: "AC-3", eac3: "E-AC-3" }[d.acodec] || String(d.acodec).toUpperCase() : tr("no sound")].join(", ")) +
                (d.copy ? "" : " " + tr("The picture will be converted to H.264, which loads the processor all the time.")));
            }, function (e) { say(e.message, true); }).finally(function () { me.disabled = false; });
          }),
          i ? btn(tr("Make it the main one"), function () { list.splice(i, 1); list.unshift(s); checks = null; paint(); }) : null,
          list.length > 1 ? btn(tr("Remove"), function () { list.splice(i, 1); checks = null; paint(); }, "danger") : null));
      }).concat(el("div", { className: "btns adds" }, list.length < 5 ? btn(tr("+ Add a spare source"), function () { list.push({ url: "" }); paint(list.length - 1); }, "link") : null,
        [["push", tr("+ Receive from OBS, a camera or a phone")], ["list", tr("+ Show your own videos, around the clock")]].map(function (k) {
          return !links && list.length < 5 && !list.some(function (s) { return s.url === k[0]; }) ? btn(k[1], function () {
            list = list.filter(function (s) { return s.url; }).concat({ url: k[0] }); checks = null; paint(); }, "link") : null; }))));
    }
    paint();
    return { node: wrap, get: function () { return list.filter(function (s) { return s.url; }); } };
  }
  var SPARE = function () { return tr("If the main source stops, the next one is used in a few seconds. When the main one is back, the channel returns to it by itself."); };
  // Yangi kanal: avval qayerdan olinishi tanlanadi. Havola faqat birinchi turda so'raladi
  function newChannel() {
    var name = el("input", { maxLength: 200, "aria-label": tr("Channel title"), placeholder: tr("Channel title") }), src = sourcesBox([], null, true), kind = "link", body = el("div");
    var kinds = [["link", tr("By a link"), tr("A TV channel, an IP camera or another stream on the internet: HTTP, HLS, UDP, RTP, RTMP, RTSP, SRT.")],
      ["push", tr("From OBS, a camera or a phone"), tr("You send the broadcast to Tasma yourself: from OBS Studio, an encoder, or the camera of a phone or computer straight in the browser.")],
      ["list", tr("Your own videos, around the clock"), tr("Videos and series you have uploaded, one after another by a programme.")],
      ["webinar", tr("Webinar"), tr("A page of its own with a countdown to the start, chat, questions, polls and raised hands. You go live from OBS, a camera or a phone, or show your videos.")]];
    var web = { at: "", about: "", way: "push", open: false };
    function webForm() {           // vebinar: vaqti, mavzusi, qanday efirga chiqiladi va sahifa havola bilan ham ochiladimi
      function radio(v, t, d) { return el("label", { className: "kind" }, el("input", { type: "radio", name: "way", value: v, checked: web.way === v, on: { change: function () { web.way = v; } } }), el("span", {}, el("b", {}, t), el("span", { className: "small mute" }, d))); }
      return el("div", {}, el("label", { className: "small" }, tr("Start time"), el("input", { type: "datetime-local", value: web.at, "aria-label": tr("Start time"), on: { input: function () { web.at = this.value; } } })),
        el("p", { className: "small mute" }, tr("Viewers see a countdown until this time. It can be left empty and set later.")),
        el("label", { className: "small" }, tr("About the webinar"), el("textarea", { rows: 3, maxLength: 2000, value: web.about, "aria-label": tr("About the webinar"), on: { input: function () { web.about = this.value; } } })),
        el("h3", {}, tr("How you go on air")), el("div", { className: "kinds", role: "radiogroup" },
          radio("push", tr("From OBS, a camera or a phone"), tr("After “Add”, the window shows the server and the key for OBS and the link for the camera of a phone or computer.")),
          radio("list", tr("Your uploaded videos"), tr("They are shown once, one after another from the first, starting at the set time. Choose them after “Add”, under “Programme”."))),
        el("label", { className: "check" }, el("input", { type: "checkbox", checked: web.open, on: { change: function () { web.open = this.checked; } } }), tr("It also opens by its link, not only on your site")),
        el("p", { className: "small mute" }, tr("Then anyone who has the link can open the page. Without it the page opens only inside your site, with the embed code. Do not turn it on for a closed event.")));
    }
    function paint() {
      if (kind === "webinar") return fill(body, webForm());
      fill(body, kind === "link" ? el("div", {}, el("p", { className: "small mute" }, tr("A link that starts with http, https, udp, rtp, rtmp, rtsp or srt.") + " " + SPARE()), src.node)
        : el("p", { className: "small mute" }, kind === "push" ? tr("No link is needed. When you press “Add”, the channel window shows the server and the key for OBS, the address for SRT and the link for the camera of a phone or computer.")
          : tr("No link is needed. When you press “Add”, choose the videos in the channel window, under “Programme”.")));
    }
    paint();
    show(tr("New channel"), [el("section", {}, el("h2", {}, tr("Title")), name),
      el("section", {}, el("h2", {}, tr("Channel type")), el("div", { className: "kinds", role: "radiogroup" }, kinds.map(function (k) {
        return el("label", { className: "kind" }, el("input", { type: "radio", name: "kind", value: k[0], checked: k[0] === kind, on: { change: function () { kind = this.value; paint(); } } }),
          el("span", {}, el("b", {}, k[1]), el("span", { className: "small mute" }, k[2])));
      })), body),
      el("div", { className: "btns" }, btn(tr("Add"), function () {
        var d = { title: name.value, sources: kind === "link" ? src.get() : [{ url: kind === "webinar" ? web.way : kind }] };
        if (kind === "webinar") d.event = { on: true, at: web.at ? Math.round(new Date(web.at).getTime() / 1000) : 0, about: web.about, public: web.open, chat: true, ask: true, hands: true };
        act(api("POST", "/api/channels", d), kind === "webinar" ? tr("The webinar is added") : tr("Channel added")).then(function (d) { openChannel(d.id); }).catch(quiet);
      }, "main"))]);
    name.focus();
  }
  function openChannel(id) {
    var x = byId(S.channels, id), was = "", own = 0, cover = channelCover(id);
    if (!x) return;
    function put(d, text) { return act(api("PATCH", "/api/channels/" + id, d), text || tr("Saved")).catch(quiet); }
    var door = x.door && el("section", { id: "door" }, doorNodes(x)), plan = x.list && programme(id, put);
    var view = el("iframe", { src: "/v/" + id, allow: "autoplay; fullscreen", title: x.title }), air = el("section", { className: "airnow" }), levels = el("section"), src = sourcesBox(x.sources, x.checks);
    var back = el("select", { "aria-label": tr("Rewinding"), on: { change: cost } }, [[0, tr("Off")], [30, tr("30 minutes")], [60, tr("1 hour")], [180, tr("3 hours")], [360, tr("6 hours")]].map(function (o) { return el("option", { value: o[0], selected: o[0] === x.back }, o[1]); })), price = el("p", { className: "small mute" });
    function cost() {
      var sum = x.levels.reduce(function (a, l) { return a + (l.avg || 0); }, 0) || 4e6;
      price.textContent = +back.value ? tr("Viewers can go back this far. The recording of this time takes about {0} on disk and is replaced continuously.", size(sum * back.value * 60 / 8)) : tr("Viewers see only the live moment. The disk is not used.");
    }
    function drawAir() {
      var on = x.active, key = JSON.stringify([airLine(x), on, x.record, x.rec, x.full]);
      if (key === was) return;
      was = key;
      fill(air, el("div", { className: "says" }, airNode(x), x.record && on ? el("span", { className: "small " + (x.full ? "err" : "mute") }, x.full ? tr("Not recording: there is too little free space on the disk.")
          : x.rec ? tr("Recording: {0}, {1}", toClock(x.rec.secs), size(x.rec.size)) : x.event && x.event.on && x.event.at * 1000 > Date.now() ? tr("Recording starts at {0}.", clock(x.event.at * 1000)) : tr("Recording starts with the broadcast.")) : null),
        el("div", { className: "btns" }, btn(x.record ? tr("Stop recording") : tr("Record"), function () {
          put({ record: !x.record }, x.record ? tr("The recording will appear under “Videos” in a minute") : tr("The broadcast is being recorded"));
        }), btn(on ? tr("Turn off") : tr("Turn on"), function () {
        if (on && x.on && !confirm(tr("Turn off “{0}”? The broadcast stops for everyone watching now.", x.title))) return;
        put({ active: !on }, on ? tr("The channel is off") : tr("The channel is on"));
      }, on ? "" : "main")));
    }
    function drawLevels() {
      var l = x.levels[0], lines = x.info && x.info.laced && x.info.codec === "h264", asis = x.asis, can = LOWER.filter(function (q) { return q < 1440 && (!l || q <= l.q * 0.87); }), on = x.qualities.slice();
      own = l ? l.q : 0;
      levels.replaceChildren.apply(levels, [el("h2", {}, tr("Qualities")),
        el("p", { className: "small mute" }, (l ? l.copy ? tr("The source is shown in its original quality, {0}p, without converting.", l.q) : tr("This source cannot be opened on all devices, so it is converted to H.264 ({0}p).", l.q) : tr("The channel is shown in the quality of the source.")) + " " +
          (can.length ? tr("If viewers with slow internet need lower qualities, tick them. They are converted all the time while the channel is on and load the processor.") : tr("No lower quality is needed."))),
        can.length ? el("div", { className: "checks" }, can.map(function (q) { return el("label", {}, el("input", { type: "checkbox", checked: on.indexOf(q) >= 0, on: { change: function () { on = on.filter(function (y) { return y !== q; }).concat(this.checked ? q : []); } } }), q + "p"); })) : null,
        lines ? el("label", { className: "check" }, el("input", { type: "checkbox", checked: asis, on: { change: function () { asis = this.checked; } } }), tr("Do not convert the interlaced picture")) : null,
        lines ? el("p", { className: "small mute" }, tr("The source is interlaced. Without converting the processor rests, but moving edges look jagged in browsers.")) : null,
        can.length || lines ? el("div", { className: "btns" }, btn(tr("Save qualities"), function () { put({ qualities: on, asis: asis }); }, "main")) : null].filter(Boolean));
    }
    drawAir(); drawLevels(); cost();
    var nets = networks(id, put), web = webinar(id, put);
    var first = x.event && x.event.on;                       // vebinar kanalida vebinar bo'limi tepada turadi
    // Saytga qo'yish kodi holatdan keyinoq: kanal qo'shgan odam keyin aynan shuni izlaydi. Vebinarda uning kodi vebinar bo'limida, bu yerdagisi faqat player
    var embed = codeBox(first ? tr("Embed code of the player only") : tr("Embed code"), frame("/v/" + id), first ? tr("Only the player, without the chat and questions. For the webinar page use the code in the webinar section above.")
      : embedHint(tr("When the channel is off, viewers see a note, and the broadcast opens by itself when it starts.")));
    show(x.title, [view, air, first ? web.node : embed, door, plan && plan.node, nets.node, first ? null : web.node,
      el("section", {}, el("h2", {}, tr("Statistics")), figures(id), charts(id)),
      first ? embed : null,
      el("section", {}, el("h2", {}, tr("Sources")), el("p", { className: "small mute" }, SPARE()), src.node, el("div", { className: "btns" }, btn(tr("Save sources"), function () {
        put({ sources: src.get() }).then(function (d) { if (d && (!d.door !== !x.door || !d.list !== !x.list)) openChannel(id); });      // qabul qilish qo'shildi yoki olib tashlandi: manzillari ham
      }, "main"))),
      levels,
      el("section", {}, el("h2", {}, tr("Rewinding")), back, price, el("div", { className: "btns" }, btn(tr("Save"), function () { put({ back: +back.value }); }, "main"))),
      el("section", {}, el("h2", {}, tr("Title")), titleForm(x.title, function (t) { return api("PATCH", "/api/channels/" + id, { title: t }); })),
      cover,
      el("section", {}, el("h2", {}, tr("Countries where it is shown")), geoEditor(x.geo, S.settings.geo, function (r) { put({ geo: r }); })),
      codeBox(tr("m3u8 link"), publicUrl("/v/" + id + ".m3u8"), tr("For your own player. It also works only on allowed domains.")),
      codeBox(tr("Picture link"), publicUrl("/v/" + id + ".jpg"), tr("To show the picture on your site or in your own player. It is taken from the broadcast every minute if you have not uploaded your own.")),
      el("div", { className: "btns" }, btn(tr("Delete channel"), function () {
        if (confirm(tr("Delete “{0}” permanently? This cannot be undone.", x.title))) act(api("DELETE", "/api/channels/" + id), tr("Channel deleted")).then(function () { sheet.close(); }).catch(quiet);
      }, "danger"))
    ], { id: "c:" + id, title: x.title, again: function () { openChannel(id); } });
    sheetSync = function () {                                 // holati yangilanib turadi, to'ldirilayotgan maydonlarga tegilmaydi
      var y = byId(S.channels, id), on = x.on;
      if (!y) return;
      if (door && y.door && JSON.stringify([y.inbox, y.door]) !== JSON.stringify([x.inbox, x.door])) door.replaceChildren.apply(door, doorNodes(y));
      x = y; drawAir(); cover.fresh(); nets.fresh(); web.fresh(); if (plan) plan.fresh();
      if (x.on && !on) view.src = view.src;                   // player o'zi ham ochadi, bu esa darhol
      if (((x.levels[0] || {}).q || 0) !== own) { drawLevels(); cost(); }
    };
  }
  // 24/7 kanal dasturi: videolar va seriallar tartibi, ayrimlariga aniq soat, pastda bugungi jadval
  function programme(id, put) {
    var x = byId(S.channels, id), list = x.list.items.map(function (i) { return Object.assign({}, i); }), rows = el("div", { className: "prog" }), table = el("div", { className: "prognow" }), add = el("div"), was = "";
    function named(i) {
      var v = i.v && byId(S.videos, i.v), s = i.s && byId(S.series, i.s);
      return v ? [v.title, v.playable ? span(v.duration) : tr("not ready yet, it is skipped")] : s ? [tr("Series “{0}”", s.title), tr("all episodes in order: {0}", s.episodes.length)] : null;
    }
    function move(k, d) { list.splice(k + d, 0, list.splice(k, 1)[0]); paint(); }
    // Soatlar kanal vaqt mintaqasida: admin boshqa mamlakatda bo'lsa ham dastur tomoshabinlar vaqtiga qo'yiladi
    var here = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC", tz = x.list.tz || here, zones = [];
    try { zones = Intl.supportedValuesOf("timeZone"); } catch (e) {}
    [here, "UTC", tz].forEach(function (z) { if (zones.indexOf(z) < 0) zones.unshift(z); });
    var zone = el("select", { "aria-label": tr("Time zone of the programme"), on: { change: function () { tz = this.value; was = ""; fresh(); } } }, zones.map(function (z) { return el("option", { value: z, selected: z === tz }, z.replace(/_/g, " ")); }));
    function hm(t) { try { return new Date(t * 1000).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: tz }); } catch (e) { var d = new Date(t * 1000); return ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2); } }
    function paint() {
      list = list.filter(named);
      rows.replaceChildren.apply(rows, list.length ? list.map(function (i, k) {
        var n = named(i);
        return el("div", { className: "progrow" }, el("span", { className: "small mute" }, String(k + 1)), el("div", {}, el("b", {}, n[0]), el("span", { className: "small mute" }, n[1]),
            i.v ? el("label", { className: "small" }, tr("Starts exactly at"), el("input", { type: "time", value: i.at || "", "aria-label": tr("{0}: start time", n[0]), on: { change: function () { if (this.value) i.at = this.value; else delete i.at; } } })) : null),
          el("div", { className: "btns" }, btn("↑", function () { move(k, -1); }, "", { disabled: !k, "aria-label": tr("Up") }), btn("↓", function () { move(k, 1); }, "", { disabled: k === list.length - 1, "aria-label": tr("Down") }),
            btn("×", function () { list.splice(k, 1); paint(); }, "danger", { "aria-label": tr("Remove “{0}”", n[0]) })));
      }) : [el("p", { className: "mute" }, tr("The programme is empty. Add videos or series."))]);
    }
    function choose(kind) {
      var picked = {}, all = kind === "s" ? S.series.filter(function (s) { return s.episodes.length; }) : S.videos.filter(function (v) { return v.playable; });
      var picks = all.map(function (a) { return { text: a.title + " " + (a.filename || ""), node: el("label", { className: "pick" }, el("input", { type: "checkbox", on: { change: function () { picked[a.id] = this.checked; } } }), el("span", {}, a.title)) }; });
      add.replaceChildren.apply(add, all.length ? [el("div", { className: "picker" }, sifter(picks, true).filter(Boolean), el("div", { className: "picklist" }, picks.map(function (r) { return r.node; }))),
        el("div", { className: "btns" }, btn(tr("Add to the programme"), function () { all.forEach(function (a) { if (picked[a.id]) { var o = {}; o[kind] = a.id; list.push(o); } }); fill(add); paint(); }, "main"), btn(tr("Cancel"), function () { fill(add); }))]
        : [el("p", { className: "small mute" }, kind === "s" ? tr("There are no series with episodes yet.") : tr("There are no finished videos yet."))]);
      add.scrollIntoView({ block: "nearest" });
    }
    function fresh() {
      var c = byId(S.channels, id), key = JSON.stringify([c.now, c.next]);
      if (key === was) return;
      was = key;
      table.replaceChildren.apply(table, c.now ? [el("p", {}, el("b", {}, tr("Now: {0}", c.now.title)), " ", el("span", { className: "small mute" }, tr("until {0}", hm(c.now.end)))),
        c.next.length ? el("details", {}, el("summary", {}, tr("What is next")), el("table", {}, c.next.map(function (n) { return el("tr", {}, el("td", {}, hm(n.at)), el("td", {}, n.title)); }))) : null].filter(Boolean) : []);
    }
    paint(); fresh();
    var node = el("section", { id: "programme" }, el("h2", {}, tr("Programme")), el("p", { className: "small mute" }, tr("Videos follow one another by the clock and start again from the first. A video with an exact time comes on at that time every day, interrupting the one before it.")),
      el("label", { className: "small" }, tr("Time zone of the programme"), zone), table, rows, el("div", { className: "btns" }, btn(tr("Add videos"), function () { choose("v"); }), btn(tr("Add series"), function () { choose("s"); }),
        btn(tr("Shuffle"), function () { for (var k = list.length - 1; k > 0; k--) { var j = Math.floor(Math.random() * (k + 1)), t = list[k]; list[k] = list[j]; list[j] = t; } paint(); })), add,
      el("div", { className: "btns" }, btn(tr("Save the programme"), function () { put({ list: { items: list, tz: tz } }); }, "main")));
    return { node: node, fresh: fresh };
  }
  // Vebinar sahifasi: kanal o'z sahifasida suhbat, savollar, so'rovnomalar va qo'l ko'tarish bilan. Pastda boshqaruv
  function webinar(id, put) {
    var x = byId(S.channels, id), ev = Object.assign({}, x.event), body = el("div"), talkBox = el("div", { id: "talkbox" }), last = 0, was = "", T = null;
    function local(t) { if (!t) return ""; var d = new Date(t * 1000 - new Date(t * 1000).getTimezoneOffset() * 60000); return d.toISOString().slice(0, 16); }
    function hm(t) { var d = new Date(t * 1000); return ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2); }
    function over() { return x.event.on && x.event.end && x.event.end >= x.event.at; }
    function state() {                                         // vebinar hozir qaysi holatda: boshlovchi bir qarashda bilsin
      if (!x.event.on) return null;
      if (over()) return ["", tr("The webinar is over. Viewers see that it has ended. To hold another one, set a new start time and save.")];
      if (x.event.at * 1000 > Date.now()) return ["wait", tr("Starts at {0}. Until then viewers see a countdown.", clock(x.event.at * 1000))];
      return x.on ? ["on", tr("The webinar is on. Viewers see the broadcast.")] : ["wait", tr("Viewers are waiting: start the broadcast. They see that the host has not started yet.")];
    }
    function paint() {
      var list = x.sources.some(function (s) { return s.url === "list"; });
      var when = el("input", { type: "datetime-local", value: local(ev.at), "aria-label": tr("Start time") }), about = el("textarea", { rows: 3, maxLength: 2000, value: ev.about || "", "aria-label": tr("About the webinar") });
      var timed = el("p", { className: "small mute" }, list ? tr("Viewers see a countdown until this time. Then the videos of the programme are shown one after another from the first, once, and the broadcast ends. The times set in the programme are not used.") : tr("Viewers see a countdown until this time. You can check the picture here beforehand. Recording and social networks start at this time.")),
        untimed = el("p", { className: "small mute" }, list ? tr("No start time: the videos of the programme go round the clock, as on an ordinary channel.") : tr("No start time: the page opens at once, and viewers see the broadcast as soon as you go live."));
      function timeHint() { timed.hidden = !when.value; untimed.hidden = !!when.value; }
      when.addEventListener("input", timeHint); timeHint();
      function flag(k, text) { return el("label", { className: "check" }, el("input", { type: "checkbox", checked: !!ev[k], on: { change: function () { ev[k] = this.checked; } } }), text); }
      var st = state(), link = publicUrl("/e/" + id);
      fill(body, el("label", { className: "check" }, el("input", { type: "checkbox", checked: !!ev.on, on: { change: function () { ev.on = this.checked; paint(); } } }), tr("Turn on the webinar page")),
        el("p", { className: "small mute" }, tr("The broadcast on a page of its own with a countdown to the start, chat, questions, polls and raised hands. Put it on your site with the code below.")),
        st ? el("p", { className: "small air " + st[0], id: "webstate" }, el("i"), el("span", {}, st[1])) : null,
        ev.on ? el("div", { className: "evform" }, el("label", { className: "small" }, tr("Start time"), when), timed, untimed,
          el("label", { className: "small" }, tr("About the webinar"), about),
          flag("chat", tr("Chat")), flag("ask", tr("Questions")), flag("hands", tr("Raising a hand")),
          flag("public", tr("It also opens by its link, not only on your site")), el("p", { className: "small mute" }, tr("Then anyone who has the link can open the page. Do not turn it on for a closed event.")),
          list ? null : flag("guests", tr("Guests speak from their browser")),
          list ? null : el("p", { className: "small mute" }, tr("You run the broadcast from the studio in the panel, and guests join by a link from any browser, without installing anything. Viewers see what is in the studio frame. A guest can also be called on air from the raised hands."))) : null,
        el("div", { className: "btns" }, btn(tr("Save"), function () {
          var at = when.value ? Math.round(new Date(when.value).getTime() / 1000) : 0, before = x.event;
          var used = T && (T.items.length || T.polls.length || T.hands.length), again = ev.on && at && at !== before.at && used && (over() || before.at && before.at * 1000 < Date.now());
          var clean = again && confirm(tr("Start the new webinar with an empty chat? The messages, questions, raised hands and polls of the previous one will be deleted for everyone. Press “Cancel” to keep them."));
          ev.at = at; ev.about = about.value;
          put({ event: { on: ev.on, at: ev.at, about: ev.about, chat: ev.chat, ask: ev.ask, hands: ev.hands, public: ev.public, guests: !list && !!ev.guests } }).then(function (d) {
            if (!d || !d.event) return;
            x.event = d.event; ev = Object.assign({}, d.event); paint();
            if (clean) act2({ do: "fresh" }, tr("The chat is empty for the new webinar"));
          });
        }, "main"), st && !over() && (x.on || x.event.at * 1000 <= Date.now()) ? btn(tr("Finish the webinar"), function () {
          if (!confirm(tr("Finish the webinar? Viewers will see that it has ended, writing in the chat stops, and so do recording and social networks."))) return;
          act2({ do: "finish" }, tr("The webinar is finished")).then(function () { x.event = Object.assign({}, x.event, { end: Math.round(Date.now() / 1000) }); ev.end = x.event.end; paint(); load(); });
        }, "danger") : null),
        x.event.on && x.event.guests && !list ? guestsBox() : null,
        x.event.on ? codeBox(tr("Page link"), link, x.event.public ? null : el("p", { className: "small err" }, tr("This link does not open yet: the page opens only inside your site, with the embed code. To open it by the link too, tick “{0}” above and save.", tr("It also opens by its link, not only on your site")))) : null,
        x.event.on ? codeBox(tr("Embed code"), '<iframe src="' + link + '" style="width:100%;height:760px;border:0" referrerpolicy="no-referrer-when-downgrade" allow="autoplay; fullscreen; picture-in-picture"></iframe>', embedHint()) : null,
        x.event.on ? talkBox : null);
      if (x.event.on) { was = ""; load(); }
    }
    function guestsBox() {                                     // mehmonlar: studiya, taklif havolasi va portlar
      var g = x.guests || {}, url = x.event.gkey ? publicUrl("/g/" + id + "-" + x.event.gkey) : "";
      return el("div", { className: "evform", id: "guestsbox" }, el("h3", {}, tr("Guests")),
        g.error ? el("p", { className: "small err" }, g.error) : null,
        el("p", { className: "small mute" }, x.active ? tr("Open the studio, check your camera and the guests, then press “Go live” there. Keep the studio open during the webinar.") : tr("The channel is turned off. Turn it on above, then open the studio.")),
        el("div", { className: "btns" }, btn(tr("Open the studio"), function () { window.open("/studio/" + id, "_blank", "noopener"); }, "main")),
        url ? codeBox(tr("Guest link"), url, el("p", { className: "small mute" }, tr("Send it only to the people who will speak. Anyone with this link can enter the studio."))) : null,
        url ? el("div", { className: "btns" }, btn(tr("Make a new guest link"), function () {
          if (!confirm(tr("Make a new guest link? The old one stops working, and guests who have not joined yet need the new one."))) return;
          put({ event: { newkey: true } }).then(function (d) { if (d && d.event) { x.event = d.event; ev = Object.assign({}, d.event); paint(); } });
        }, "link")) : null,
        el("p", { className: "small mute" }, tr("Guests connect on ports 7881 (TCP) and 7882 (UDP). Tasma opens them on the server itself. If your hosting has its own firewall in its control panel, open them there too.")));
    }
    function act2(d, text) { return act(api("POST", "/api/channels/" + id + "/talk", d), text).then(function (r) { T = r; draw(); }).catch(quiet); }
    function draw() {
      if (!T) return;
      var key = JSON.stringify(T), a = document.activeElement;
      if (key === was) return;
      if (a && talkBox.contains(a) && /INPUT|TEXTAREA/.test(a.tagName) && a.value) return;      // yozilayotgan javob yoki so'rovnoma o'chib ketmasin
      was = key;
      var shown = T.items.filter(function (m) { return m.state !== "hidden"; }), asks = shown.filter(function (m) { return m.kind === "ask" && m.state !== "answered"; });
      var question = el("input", { maxLength: 300, placeholder: tr("Question"), "aria-label": tr("Question") }), options = el("textarea", { rows: 3, placeholder: tr("Each answer on its own line"), "aria-label": tr("Answers") });
      var note = el("textarea", { rows: 2, maxLength: 500, placeholder: tr("A message or a link for everyone"), "aria-label": tr("Write to viewers") });
      function answerBox(m, btns) {                       // savolga yozib javob berish: tomoshabinlar uni savol ostida "Boshlovchining javobi" deb ko'radi
        var t = el("textarea", { rows: 2, maxLength: 500, value: m.answer || "", "aria-label": tr("Answer to “{0}”", m.text) });
        fill(btns, t, btn(tr("Send the answer"), function () { act2({ do: "answer", id: m.id, text: t.value }, tr("The answer is shown under the question")); }, "main"), btn(tr("Cancel"), function () { was = ""; draw(); }, "link"));
        t.focus();
      }
      function row(m) {
        var btns = el("div", { className: "btns" });
        return el("div", { className: "talkrow" + (m.state === "hidden" ? " gone" : "") + (m.host ? " host" : "") }, el("div", {}, el("b", {}, m.host ? tr("You (host)") : m.name), " ", el("span", { className: "small mute" }, hm(m.at) + (m.kind === "ask" ? " · " + tr("question") + (m.likes ? " · ▲" + m.likes : "") : "") + (m.state === "answered" ? " · " + tr("answered") : m.state === "hidden" ? " · " + tr("hidden") : "") + (m.banned ? " · " + tr("blocked") : "")),
            el("p", {}, m.text), m.answer ? el("p", { className: "small" }, el("b", {}, tr("Your answer:")), " ", m.answer) : null),
          fill(btns, m.kind === "ask" && m.state !== "hidden" ? btn(m.answer ? tr("Change the answer") : tr("Answer in writing"), function () { answerBox(m, btns); }, "link") : null,
            m.kind === "ask" && m.state !== "hidden" ? btn(m.state === "answered" ? tr("Not answered") : tr("Answered"), function () { act2({ do: "mark", id: m.id, state: m.state === "answered" ? "" : "answered" }); }, "link") : null,
            btn(m.state === "hidden" ? tr("Show") : tr("Hide"), function () { act2({ do: "mark", id: m.id, state: m.state === "hidden" ? "" : "hidden" }); }, "link"),
            m.banned || m.host ? null : btn(tr("Block"), function () { if (confirm(tr("Block “{0}”? They will not be able to write here, and their messages will be hidden.", m.name))) act2({ do: "ban", id: m.id }, tr("Blocked")); }, "link")));
      }
      fill(talkBox,
        over() ? null : el("h3", {}, tr("Write to viewers")), over() ? null : el("div", { className: "evform" }, note, el("p", { className: "small mute" }, tr("Viewers see it in the chat marked “Host”. A link in it can be clicked.")),
          el("div", { className: "btns" }, btn(tr("Send"), function () { act2({ do: "say", text: note.value }, tr("Sent to the chat")); }, "main"))),
        el("h3", {}, tr("Questions waiting for an answer: {0}", asks.length)), asks.length ? el("div", { className: "talklist" }, asks.sort(function (a, b) { return b.likes - a.likes; }).map(row)) : el("p", { className: "small mute" }, tr("None yet.")),
        T.hands.length ? el("h3", {}, tr("Raised hands: {0}", T.hands.length)) : null,
        T.hands.length ? el("div", { className: "talklist" }, T.hands.map(function (h) { return el("div", { className: "talkrow" }, el("div", {}, el("b", {}, h.name), " ", el("span", { className: "small mute" }, hm(h.at))), el("div", { className: "btns" },
          x.event.guests && !h.invited ? btn(tr("Call on air"), function () { act2({ do: "invite", who: h.who }, tr("“{0}” sees an invitation to join the broadcast", h.name)); }, "link") : h.invited ? el("span", { className: "small mute" }, tr("invited")) : null,
          btn(tr("Lower"), function () { act2({ do: "lower", who: h.who }); }, "link"))); })) : null,
        el("h3", {}, tr("Polls")),
        el("p", { className: "small mute" }, tr("Viewers vote without signing in: one vote per browser, and no more than 60 votes a minute from one internet address. For important decisions, count the results as an estimate.")),
        T.polls.length ? el("div", { className: "talklist" }, T.polls.slice().reverse().map(function (p) {
          var total = p.counts.reduce(function (a, b) { return a + b; }, 0);
          return el("div", { className: "talkrow" }, el("div", {}, el("b", {}, p.question), " ", el("span", { className: "small mute" }, (p.open ? tr("open") : tr("closed")) + " · " + tr("votes: {0}", total)),
              el("ul", { className: "small" }, p.options.map(function (o, i) { return el("li", {}, o + " — " + p.counts[i] + (total ? " (" + Math.round(p.counts[i] * 100 / total) + "%)" : "")); }))),
            el("div", { className: "btns" }, btn(p.open ? tr("Close the poll") : tr("Open again"), function () { act2({ do: "open", id: p.id, open: !p.open }); }, "link"),
              btn(tr("Delete"), function () { if (confirm(tr("Delete the poll “{0}”?", p.question))) act2({ do: "drop", id: p.id }); }, "link")));
        })) : null,
        el("div", { className: "evform" }, question, options, el("div", { className: "btns" }, btn(tr("Start a poll"), function () {
          act2({ do: "poll", question: question.value, options: options.value.split("\n") }, tr("The poll is shown to viewers"));
        }))),
        el("h3", {}, tr("All messages")), shown.length || T.items.length ? el("div", { className: "talklist all" }, T.items.slice(-200).reverse().map(row)) : el("p", { className: "small mute" }, tr("None yet.")),
        T.items.length ? el("div", { className: "btns" }, btn(tr("Clear the chat"), function () { if (confirm(tr("Hide all messages and questions for everyone?"))) act2({ do: "clear" }, tr("The chat is cleared")); }, "danger")) : null);
    }
    function load() {
      if (!x.event.on || Date.now() - last < 2500) return;
      last = Date.now();
      api("GET", "/api/channels/" + id + "/talk").then(function (d) { T = d; draw(); }).catch(function () {});
    }
    paint();
    return { node: el("section", { id: "webinar" }, el("h2", {}, tr("Webinar page")), body), fresh: function () { var y = byId(S.channels, id); if (y) x = y; load(); } };
  }
  // Ijtimoiy tarmoqlarga uzatish. server: manzili ma'lum bo'lganlari oldindan qo'yiladi, qolganlarida ikkalasini ham tarmoqning o'zi beradi
  var NETS = { telegram: ["Telegram"], youtube: ["YouTube", "rtmp://a.rtmp.youtube.com/live2"], vk: ["VK Video"], ok: ["OK"], instagram: ["Instagram"], tiktok: ["TikTok"], rutube: ["Rutube"], twitch: ["Twitch", "rtmp://live.twitch.tv/app"],
    facebook: ["Facebook", "rtmps://live-api-s.facebook.com:443/rtmp"], other: [""] };
  function netHelp(kind) {
    return { telegram: tr("In your channel or group: Live stream, “Start with…”. Telegram shows the server and the key. They stay the same."),
      youtube: tr("YouTube Studio, Create, Go live. Copy the stream key. It stays the same."),
      vk: tr("VK Video, create a live broadcast through a program. Copy the server address and the key."),
      ok: tr("In OK, open Video, Live broadcast, and choose a program for broadcasting. Copy the server address and the key."),
      instagram: tr("instagram.com on a computer, Create, Live video. Only for professional accounts. The key is new for every broadcast, so enter it again each time."),
      tiktok: tr("TikTok LIVE Studio or the LIVE Center on the site. TikTok gives a server and a key not to every account."),
      rutube: tr("Rutube Studio, create a live broadcast. Copy the server address and the key."),
      twitch: tr("Twitch, Creator Dashboard, Settings, Stream. Copy the primary stream key. It stays the same."),
      facebook: tr("facebook.com/live/producer, “Streaming software”. Turn on the persistent key so that it does not change."),
      other: tr("Any service that accepts RTMP. If the key is already in the address, leave the key empty.") }[kind];
  }
  function networks(id, put) {
    var list = el("div", { className: "nets" }), form = el("div"), was = "";
    function all() { return (byId(S.channels, id) || {}).pushes || []; }
    function named(p) { return p.name || NETS[p.kind][0] || p.url.split("/")[2]; }
    function send(rows, text) { return put({ pushes: rows }, text); }
    function plain(p) { return { id: p.id, kind: p.kind, name: p.name, url: p.url, on: p.on }; }
    function fresh() {
      var x = byId(S.channels, id), ev = x && x.event || {}, soon = ev.on && ev.at * 1000 > Date.now(), key = JSON.stringify([all(), x && x.on, soon, ev.at]);
      if (key === was) return;
      was = key;
      list.replaceChildren.apply(list, all().map(function (p) {
        var line = p.state === "on" ? ["on", tr("Broadcasting, {0}", speed(p.bps))] : p.state === "bad" ? ["bad", p.error + " " + tr("It is tried again automatically.")] : p.state === "off" ? ["", tr("Turned off")] : ["wait", soon ? tr("Starts at the webinar time, {0}", clock(ev.at * 1000)) : x.on ? tr("Connecting") : tr("Starts together with the channel")];
        return el("div", { className: "netrow" }, el("div", {}, el("b", {}, named(p)), el("span", { className: "small air " + line[0] }, el("i"), el("span", {}, line[1]))),
          el("div", { className: "btns" }, btn(p.on ? tr("Turn off") : tr("Turn on"), function () { send(all().map(function (q) { var o = plain(q); if (q.id === p.id) o.on = !p.on; return o; }), p.on ? tr("Broadcasting there has stopped") : tr("Broadcasting there is starting")); }, p.on ? "" : "main"),
            btn(tr("Edit"), function () { edit(p); })));
      }));
    }
    function edit(p) {
      var d = p ? plain(p) : { kind: "telegram", name: "", url: "", on: true }, key = el("input", { type: "password", autocomplete: "off", maxLength: 1000, placeholder: p && p.key ? p.key : "", "aria-label": tr("Stream key") });
      var url = el("input", { value: d.url, inputMode: "url", spellcheck: false, autocapitalize: "off", autocomplete: "off", placeholder: "rtmp://…" }), name = el("input", { value: d.name, maxLength: 80, placeholder: tr("For example, the name of the page") }), help = el("p", { className: "small mute" });
      var kind = el("select", { "aria-label": tr("Network"), on: { change: function () { d.kind = this.value; url.value = NETS[d.kind][1] || ""; help.textContent = netHelp(d.kind); } } }, Object.keys(NETS).map(function (k) { return el("option", { value: k, selected: k === d.kind }, NETS[k][0] || tr("Another service (RTMP)")); }));
      help.textContent = netHelp(d.kind);
      if (!p) url.value = NETS[d.kind][1] || "";
      fill(form, el("div", { className: "picker" }, el("label", { className: "small" }, tr("Network"), kind), help, el("label", { className: "small" }, tr("Server"), url), el("label", { className: "small" }, tr("Stream key"), key, p && p.key ? el("span", { className: "small mute" }, tr("The saved key is not shown. Leave it empty to keep it.")) : null),
        el("label", { className: "small" }, tr("Name, if there are several"), name),
        el("div", { className: "btns" }, btn(p ? tr("Save") : tr("Add"), function () {
          var one = Object.assign(d, { url: url.value.trim(), key: key.value.trim(), name: name.value.trim() });
          act(api("PATCH", "/api/channels/" + id, { pushes: p ? all().map(function (q) { return q.id === p.id ? one : plain(q); }) : all().map(plain).concat(one) }), tr("Saved")).then(function () { fill(form); }).catch(quiet);
        }, "main"), btn(tr("Cancel"), function () { fill(form); }), p ? btn(tr("Remove"), function () {
          if (confirm(tr("Remove “{0}”? Its key will be deleted.", named(p)))) send(all().filter(function (q) { return q.id !== p.id; }).map(plain)).then(function () { fill(form); });
        }, "danger") : null)));
      form.scrollIntoView({ block: "nearest" });
    }
    fresh();
    return { node: el("section", { id: "networks" }, el("h2", {}, tr("Social networks")), el("p", { className: "small mute" }, tr("The channel is broadcast to all of them at once while it is on air. If one breaks off, the others go on.")), list,
      el("div", { className: "btns" }, btn(tr("Add a network"), function () { edit(null); })), form), fresh: fresh };
  }
  // Efirga chiqish yo'llari: shu qurilma kamerasi (havola), OBS, SRT
  function doorNodes(x) {
    var d = x.door, link = publicUrl(d.link), key = el("input", { value: d.key, readOnly: true, type: "password", autocomplete: "off", "aria-label": tr("Stream key") });
    var covered = d.srt.split(d.key).join("••••••••"), srt = el("input", { value: covered, readOnly: true, autocomplete: "off", spellcheck: false, "aria-label": tr("SRT address") });     // manzil ko'rinadi, kaliti yopiq
    function line(label, input, text) { return el("label", { className: "small" }, label, el("span", { className: "inline" }, input, btn(tr("Copy"), function () { copy(text); }))); }
    var box = x.inbox || {}, when = box.refused && new Date(box.refused[0] * 1000);
    return [el("h2", {}, tr("Going live")),
      box.error ? el("p", { className: "small err", id: "doorstate" }, box.error + (box.said ? " " + box.said : "")) : null,
      !box.error && when ? el("p", { className: "small err", id: "doorstate" }, tr("At {0} someone tried to go live from {1} with a wrong key. Copy the key or the link again.", [("0" + when.getHours()).slice(-2) + ":" + ("0" + when.getMinutes()).slice(-2), box.refused[1]])) : null,
      el("div", { className: "way1" }, el("b", {}, tr("From a phone or a computer")), el("p", { className: "small mute" }, tr("Anyone with this link can go live in this channel from a browser: camera, microphone or screen. Send it to the person who will be filming.")),
        S.server.https ? null : el("p", { className: "small err" }, tr("First connect the panel domain under “Domains”: browsers open the camera only on https:// addresses.")),
        el("div", { className: "btns" }, el("a", { className: "button main", href: link, target: "_blank", rel: "noopener" }, tr("Open the camera")), btn(tr("Copy the link"), function () { copy(link); }))),
      el("details", { open: true }, el("summary", {}, tr("From OBS Studio or another program")), el("p", { className: "small mute" }, tr("In OBS: Settings, Stream, service “Custom”. Set the keyframe interval to 2 s in the output settings.")),
        line(tr("Server"), el("input", { value: d.server, readOnly: true }), d.server), line(tr("Stream key"), key, d.key), btn(tr("Show the key"), function () { var on = key.type === "password"; key.type = on ? "text" : "password"; this.textContent = on ? tr("Hide the key") : tr("Show the key"); }, "link")),
      el("details", { open: true }, el("summary", {}, tr("From a camera or a device over SRT")), line(tr("Address"), srt, d.srt),
        btn(tr("Show the key"), function () { var on = srt.value !== d.srt; srt.value = on ? d.srt : covered; this.textContent = on ? tr("Hide the key") : tr("Show the key"); }, "link")),
      el("p", { className: "small mute" }, tr("If the program does not connect, open the ports 1935 (TCP), 8890 (UDP) and 8189 (UDP and TCP) in the firewall of your hosting.")),
      el("div", { className: "btns" }, btn(tr("Change the key"), function () {
        if (!confirm(tr("Change the key? The old link, OBS and cameras with the old key will no longer be able to go live."))) return;
        act(api("POST", "/api/channels/" + x.id + "/key"), tr("The key has been changed")).then(function () { openChannel(x.id); }).catch(quiet);
      }))];
  }
  function channelCover(id) {
    var box = el("div", { className: "slot" });
    function paint() { var x = byId(S.channels, id); if (!x) return; shown = x.poster; fill(box, coverEditor(x, "/api/channels/" + id, paint)); }
    var shown = "";
    box.fresh = function () { var x = byId(S.channels, id); if (x && x.poster.split("?")[1] !== shown.split("?")[1]) paint(); };
    paint();
    return box;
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
      fill(n, busy ? el("b", {}, tr("Now {0} viewers, {1}", a.n, speed(a.bps))) : "",
        v || d[0] ? el("span", {}, tr("{0} in 24 hours, {1} views in total", size(d[0]), v.toLocaleString(LOCALE))) : busy ? "" : tr("Not watched yet"));
    });
    document.querySelectorAll(".figs[data-live]").forEach(function (n) { paintFigures(n); });
    var t = $("content"); if (t) paintContent(t);
  }
  function figures(id) {
    var n = el("div", { className: "figs" + (id ? " four" : ""), "data-live": id || "" });
    n.append(fig(tr("Watching now"), "n"), fig(tr("Bandwidth in use"), "bps"));
    if (id) n.append(fig(tr("Traffic in 24 hours"), "day"), fig(tr("Total views"), "views"));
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
    set("n", a ? a.n.toLocaleString(LOCALE) : "–", a ? "" : tr("The statistics service is not responding"));
    set("bps", a ? speed(a.bps) : "–");
    if (id) { set("day", size((T.day[id] || [0])[0])); set("views", (T.views[id] || 0).toLocaleString(LOCALE)); return; }
    var cap = T.capacity * 1e6, L = T.live, used = L && (T.nodes ? L.bps : Math.max(L.bps, L.tx || 0)), old = n.querySelector(".meter");
    if (cap && L) {
      set("bps", speed(L.bps), tr("{1}% of the {0} channel is in use", speed(cap) + (T.nodes ? tr(" total") : ""), Math.round(used / cap * 100)));
      if (!old) { old = el("div", { className: "meter" }, el("i")); n.querySelector(".bps b").after(old); }
      old.firstChild.style.width = Math.min(100, used / cap * 100) + "%"; old.classList.toggle("hot", used / cap > 0.85);
    }
    var net = $("net"); if (net) net.textContent = L && L.tx !== null ? tr("{0}, in {1}.", (T.nodes ? tr("The panel server’s own network: out ") : tr("The server’s whole network: out ")) + speed(L.tx), speed(L.rx)) : "";
  }

  // Ikki o'lchov, ikki grafik: kanal va tomoshabinlar bitta vaqt o'qida
  function charts(id) {
    var range = id ? "24h" : "1h", data = null, step = 60, hover = -1, box = el("div", { className: "charts" });
    var bar = el("div", { className: "seg", role: "group", "aria-label": tr("Period") }), a = plot(tr("Bandwidth in use"), "video", 1, speed), b = plot(tr("Viewers"), "audio", 2, function (v) { return v.toLocaleString(LOCALE); });
    var table = el("details", { className: "small", on: { toggle: rows } }, el("summary", {}, tr("Show as a table")), el("div", { className: "scroll" }));
    [["1h", tr("1 hour")], ["24h", tr("24 hours")], ["7d", tr("7 days")], ["30d", tr("30 days")]].forEach(function (r) {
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
        var over = { 900: tr("15 minutes"), 3600: tr("one hour"), 7200: tr("2 hours"), 21600: tr("6 hours") }[step];
        note.textContent = step === 60 ? tr("Each point: one minute.") : step === 3600 ? tr("Each point: average bandwidth and peak viewers over {0}.", over) : id ? tr("Each point: the busiest hour within {0}.", over) : tr("Each point: the busiest minute within {0}.", over);
        box.classList.remove("wait"); a.draw(); b.draw(); rows();
      }).catch(function (e) { box.classList.remove("wait"); toast(e.message); });
    }
    function when(t, full) {
      var d = new Date(t * 1000), hm = ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2);
      var day = LANG === "uz" ? d.getDate() + "-" + ["yan", "fev", "mar", "apr", "may", "iyun", "iyul", "avg", "sen", "okt", "noy", "dek"][d.getMonth()] : d.toLocaleDateString(LOCALE, { day: "numeric", month: "short" });
      return range === "1h" || (range === "24h" && !full) ? hm : full ? day + " " + hm : day;
    }
    function rows() {
      if (!table.open || !data) return;
      fill(table.lastChild, el("table", {}, el("tr", {}, el("th", {}, tr("Time")), el("th", {}, tr("Bandwidth in use")), el("th", {}, tr("Viewers::2")), el("th", {}, tr("Traffic"))),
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
        if (!peak) svg.append(s("text", { x: W / 2, y: (T0 + B) / 2 + 4, "text-anchor": "middle" }, tr("Not watched in this period")));
        fill(holder, svg);
        holder.setAttribute("aria-label", tr("{0}, peak {1}", name, fmt(peak)));
        geo = { x: x, y: y, cross: cross, rule: rule, dot: dot, vals: vals, peak: peak }; mark();
      }
      function mark() {
        if (!geo) return;
        var on = hover >= 0 && hover < geo.vals.length;
        geo.cross.setAttribute("visibility", on ? "visible" : "hidden");
        fill(head);
        if (on) {
          var X = geo.x(hover); geo.rule.setAttribute("x1", X); geo.rule.setAttribute("x2", X); geo.dot.setAttribute("cx", X); geo.dot.setAttribute("cy", geo.y(geo.vals[hover]));
          head.append(el("b", {}, fmt(geo.vals[hover])), " " + when(data[hover][0], true));
        } else head.append(tr("peak "), el("b", {}, fmt(geo.peak)));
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
    return [el("div", { className: "top" }, el("h1", {}, tr("Statistics"))), figures(null), el("p", { id: "net", className: "small mute" }),
      S.settings.channel_mbps || S.measured || N && N.nodes.length ? null : el("p", { className: "small mute" }, tr("To see what share of the channel is in use, "), el("a", { href: "#sozlamalar" }, tr("enter the channel width")), "."),
      charts(null), el("h2", { style: "margin:30px 0 8px" }, tr("By content")),
      el("div", { id: "seekcontent", hidden: true }, seekBox(tr("Search content"), conQ, function (q) { conQ = q; conN = STEP; paintContent($("content")); })), el("div", { id: "content", className: "rows" })];
  }
  var conQ = "", conN = STEP;
  function paintContent(box) {
    var inSeries = {}, list = [];
    S.series.forEach(function (s) { s.episodes.forEach(function (e) { inSeries[e.video_id] = 1; }); if (s.episodes.length) list.push({ id: "s:" + s.id, title: s.title, open: function () { openSeries(s.id); }, kind: tr("Series, episodes: {0}", s.episodes.length) }); });
    S.videos.forEach(function (v) { if (v.playable && !inSeries[v.id]) list.push({ id: v.id, title: v.title, open: function () { openVideo(v.id); }, kind: "" }); });
    S.channels.forEach(function (x) { list.push({ id: x.id, title: x.title, open: function () { openChannel(x.id); }, kind: tr("Live channel") }); });
    list.forEach(function (x) { var a = now(x.id) || { n: 0, bps: 0 }; x.n = a.n; x.bps = a.bps; x.day = (T.day[x.id] || [0])[0]; x.views = T.views[x.id] || 0; });
    list.sort(function (a, b) { return b.n - a.n || b.bps - a.bps || b.day - a.day || b.views - a.views || (a.title < b.title ? -1 : 1); });
    $("seekcontent").hidden = list.length < 9 && !conQ;
    var total = list.length, m = seek(conQ); if (conQ.trim()) list = list.filter(function (x) { return m(x.title); });
    var left = list.length - conN; list = list.slice(0, conN);
    var key = JSON.stringify([list, left, conQ]); if (box.dataset.key === key) return; box.dataset.key = key;
    if (!list.length) return fill(box, el("p", { className: "mute", style: "padding:14px 0" }, total ? tr("Nothing found for “{0}”.", conQ.trim()) : tr("No finished videos yet.")));
    box.replaceChildren.apply(box, list.map(function (x) {
      function cell(name, v, on) { return el("span", { className: on ? "on" : "" }, el("small", {}, name), v); }
      return el("button", { type: "button", className: "stat", on: { click: x.open } }, el("b", {}, x.title, x.kind ? el("small", { className: "mute" }, " " + x.kind) : null),
        cell(tr("Now"), String(x.n), x.n), cell(tr("Bandwidth"), x.bps ? speed(x.bps) : "0", x.bps), cell(tr("In 24 hours"), x.day ? size(x.day) : "0"), cell(tr("Views"), x.views.toLocaleString(LOCALE)));
    }).concat(left > 0 ? el("div", { className: "btns more" }, btn(tr("Show more ({0} left)", left), function () { conN += STEP; paintContent(box); })) : []));
  }

  // ---- yangilash --------------------------------------------------------------------------
  var U = null, upd = { busy: false, error: "", text: "" };
  // Server bosqich foizini yuboradi, chiziq esa keyingi bosqichgacha sekin yurib turadi: panel qayta ishga tushayotganda ham qotmaydi
  var prog = null;
  function setProg(job) {
    var from = job.percent || 1, to = job.until || from;
    if (prog && prog.from === from && prog.back === !!job.back) return;
    prog = { from: from, to: to, at: Date.now(), text: job.message || tr("Updating"), back: !!job.back, last: prog && prog.back === !!job.back ? prog.last : 0 };
  }
  function progNow(x) {
    x = x || prog;
    return x.last = Math.max(x.last, x.from + (x.to - x.from) * (1 - Math.exp((x.at - Date.now()) / 9000)));
  }
  function progBar(x, id, label) {
    x = x || prog;
    var p = Math.floor(progNow(x)), i = el("i"); i.style.width = p + "%";
    return el("div", { id: id || "updbar", className: "updbar" + (x.back ? " back" : p >= 100 ? " done" : "") },
      el("div", {}, el("span", { role: "status" }, x.text), el("b", {}, p + "%")),
      el("div", { className: "track", role: "progressbar", "aria-label": label || tr("Update"), "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": p }, i));
  }
  // Efir bo'limini o'rnatish ham xuddi shunday chiziq bilan: server bosqich foizini yozadi, chiziq keyingisigacha sekin yuradi
  var lprog = null;
  function slide(x, job, text) {
    var from = job.percent || 1, to = job.until || from;
    if (x && x.from === from && x.text === (job.message || x.text)) return x;
    return { from: from, to: to, at: Date.now(), text: job.message || text, back: false, last: x ? x.last : 0 };
  }
  function setLprog(job) { lprog = slide(lprog, job, tr("Installing")); }
  setInterval(function () {
    [["updbar", prog], ["livebar", lprog], ["aibar", aprog]].forEach(function (b) {
      var box = $(b[0]), x = b[1]; if (!box || !x) return;
      var p = Math.floor(progNow(x));
      box.className = "updbar" + (x.back ? " back" : p >= 100 ? " done" : "");
      if (box.querySelector("span").textContent !== x.text) box.querySelector("span").textContent = x.text;
      box.querySelector("b").textContent = p + "%"; box.querySelector("i").style.width = p + "%";
      box.querySelector(".track").setAttribute("aria-valuenow", p);
    });
  }, 250);
  function loadUpdate(fresh) { return api("GET", "/api/update" + (fresh ? "?fresh=1" : "")).then(function (d) { U = d; if (d.job.state === "running" && !upd.busy) follow(0); draw(); return d; }); }
  function passNote() {      // HTTPS ulanmasdan oldin parol ochiq yo'ldan yuborilgan: uni kimdir ko'rgan bo'lishi mumkin
    return S.settings.plain_login && S.server.https ? el("div", { className: "note warn", id: "passnote" }, el("span", {}, tr("The password was used before HTTPS was connected, so it could be seen on the way. Change it.")), el("a", { href: "#sozlamalar" }, tr("Change password"))) : null;
  }
  function updateNote() {
    return U && U.newer ? el("div", { className: "note" }, el("span", {}, tr("A new version is available: {0}", U.latest)), el("a", { href: "#sozlamalar" }, tr("Details"))) : null;
  }
  function versionBlock() {
    if (!U) return null;
    return el("div", { className: "field", id: "version" }, el("h2", {}, U.newer ? tr("New version: {0}", U.latest) : tr("Version")),
      el("p", { className: "small mute" }, U.newer || U.error ? tr("You have Tasma {0}.", U.version) : tr("You have Tasma {0}, the latest version.", U.version)),
      U.newer && U.notes.length ? el("ul", { className: "notes" }, U.notes.map(function (n) { return el("li", {}, n); })) : null,
      U.newer ? el("p", { className: "small mute" }, tr("Videos, series, domains and the password stay in place. A backup is made first; if the new version fails, the previous one comes back by itself.")) : null,
      (upd.error || U.error) && el("p", { className: "err small", role: "alert" }, upd.error || U.error),
      upd.busy && prog ? [progBar(), el("p", { className: "small mute" }, tr("It takes a minute or two. Videos being watched are not interrupted."))] : el("div", { className: "btns" }, U.newer ? btn(tr("Update"), startUpdate, "main")
        : btn(tr("Check for updates"), function () { loadUpdate(true).then(function (d) { if (!d.newer && !d.error) toast(tr("You have the latest version")); draw(true); }).catch(function (e) { toast(e.message); }); })));
  }
  function startUpdate() {
    if (!confirm(tr("Update Tasma to version {0}? The panel will be unavailable for a few seconds. Processing is not interrupted.", U.latest))) return;
    var before = U.job.at || 0;
    api("POST", "/api/update").then(function () { follow(before); }).catch(function (e) { upd.error = e.message; draw(true); });
  }
  async function follow(before) {
    prog = null; setProg({ percent: 1, until: 3, message: tr("Update started") });
    upd = { busy: true, error: "", text: "" }; draw(true);
    var end = Date.now() + 1200000, r, d;
    while (Date.now() < end) {
      await new Promise(function (ok) { setTimeout(ok, 1000); });
      try { r = await fetch("/api/update", { cache: "no-store" }); if (!r.ok) continue; d = await r.json(); } catch (e) { continue; }
      if (d.job.state === "running" && d.job.percent) setProg(d.job);
      if (d.job.state === "running" || !(d.job.at > before)) continue;
      if (d.job.state === "ok") { setProg({ percent: 100, until: 100, message: tr("Done: Tasma {0}", d.version) }); setTimeout(function () { location.reload(); }, 1500); return; }
      U = d; upd = { busy: false, text: "", error: d.job.message || tr("The update did not finish. On the server, “sudo tasma logs” shows why.") }; draw(true); return;
    }
    upd = { busy: false, text: "", error: tr("The update took too long. On the server, “sudo tasma logs” shows why.") }; draw(true);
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
    var tight = D.back > D.room, wide = k > 1 ? tr("other servers") : k && all[0].name, Wide = k > 1 ? tr("Other servers") : wide;
    paintGoing(mode, wide, Wide, tight);
    if (box.dataset.key === key || box.contains(document.activeElement) && document.activeElement.tagName === "SELECT") return;
    box.dataset.key = key;
    if (!k) return fill(box, el("h2", {}, tr("Where should the videos be kept?")), el("p", { className: "small mute" }, tr("Everything is on this server for now. Once you add another server, you can choose the place here.")));
    function save(d) { delete box.dataset.key; return act(api("PATCH", "/api/settings", d), tr("Saved")).then(loadNodes, function () { loadNodes(); }); }
    function choose(to) {
      var ask = { main: D.away ? tr("First {0} videos ({1}) are copied back to the panel server. Then the copies elsewhere ({2}) are deleted.", D.away, size(D.back), wide) : tr("{0}: permanent copies are deleted, pieces are fetched from the panel when needed.", Wide),
        both: D.away ? tr("{0} videos ({1}) are also copied back to the panel server.", D.away, size(D.back)) : "",
        away: tr("About {0} is freed on the panel server. A video is deleted from the panel only after a full copy exists here: {1}.{2}", size(D.here), wide, k < 2 ? tr(" If {0} goes down, videos will not open.", all[0].name) : "") }[to];
      if (ask && !confirm(tr("{0} Continue?", ask))) { delete box.dataset.key; return paintStore(); }
      save({ copies: to === "main" ? -1 : N.copies < 0 ? 1 : N.copies, main_role: to === "away" ? "none" : N.main.role === "none" ? "backup" : N.main.role });
    }
    function way(to, title, text, stop) {
      return el("label", { className: "way" + (stop ? " off" : "") }, el("input", { type: "radio", name: "store", checked: mode === to, disabled: !!stop, on: { change: function () { choose(to); } } }),
        el("span", {}, el("b", {}, title), el("span", { className: "small mute" }, text), stop ? el("span", { className: "small err" }, stop) : null));
    }
    function pick(label, keyName, value, opts) {
      return el("label", {}, label, el("select", { on: { change: function () { var d = {}; d[keyName] = this.value; this.blur(); save(d); } } }, opts.map(function (o) { return el("option", { value: o[0], selected: String(o[0]) === String(value) }, o[1]); })));
    }
    var full = tight ? tr("Not enough space on the panel disk: {0} needed, {1} available.", size(D.back), D.room > 0 ? size(D.room) : "0 MB") : "", many = [1, 2, 3].filter(function (x) { return x < k || x === N.copies; }).map(function (x) { return [x, tr("On {0} servers, the rest are cache", x)]; });
    box.replaceChildren.apply(box, [el("h2", {}, tr("Where should the videos be kept?")),
      way("main", tr("On the panel server"), tr("{0}: work as a cache. Each piece being watched is taken from the panel once and then served to everyone.", Wide), mode !== "main" && full),
      way("both", tr("Both on the panel and here: {0}", wide), tr("If one goes down, the video opens from the other."), mode === "away" && full),
      way("away", tr("Only here: {0}", wide), tr("The panel disk is freed; the panel only manages and processes.")),
      mode !== "main" && k > 1 ? pick(tr("How many servers keep each video"), "copies", N.copies, many.concat([[0, tr("On all")]])) : null,
      mode !== "away" ? pick(tr("Should the panel server stream to viewers"), "main_role", N.main.role, [["backup", tr("Only when these are down or full: {0}", wide)], ["stream", mode === "main" ? tr("Yes, the panel first; when it fills up: {0}", wide) : tr("Yes, equally with: {0}", wide)]]) : null,
      el("div", { id: "going" })].filter(Boolean));
    paintGoing(mode, wide, Wide, tight);
  }
  // Ko'chish borishi: panelga qaytayotgani, qolgani va boshqa serverlardan o'chadigan nusxalar
  function paintGoing(mode, wide, Wide, tight) {
    var box = $("going"), D = N.store, left = N.nodes.reduce(function (a, n) { return a + n.ready; }, 0); if (!box) return;
    var bar = el("i"); bar.style.width = (D.pull ? D.pull.part * 100 : 0) + "%";
    box.replaceChildren.apply(box, mode === "away" || !D.away && !(mode === "main" && left) ? [] : [
      D.pull ? el("div", { className: "copyrow" }, el("b", {}, tr("Copying to the panel: {0}", D.pull.title)), el("span", { className: "small mute" }, Math.floor(D.pull.part * 100) + "%"), el("div", { className: "lane" }, bar)) : null,
      D.away ? el("p", { className: "small " + (tight ? "err" : "mute") }, tr("Not on the panel yet: {0} videos, {1}. {2}", D.away, size(D.back), tight ? tr("There is not enough space on the panel disk; what does not fit stays here: {0}.", wide) : tr("They are copied one by one."))) : null,
      mode === "main" && left ? el("p", { className: "small mute" }, tr("{0}: {1} copies are still there. Each is deleted after it has fully arrived at the panel.", Wide, left)) : null].filter(Boolean));
  }
  function pageServers() {
    setTimeout(loadNodes, 0);
    return [el("div", { className: "top" }, el("h1", {}, tr("Servers")), el("div", {}, btn(tr("Add server"), addNode, "main"))),
      el("p", { className: "small mute", style: "max-width:62ch;margin-bottom:16px" }, tr("Which server a viewer goes to is decided automatically: when one channel is over 60% busy or really falls behind, the others join in. Servers measure real speed by fetching a file from each other for two seconds: once a week and whenever one seems slow. If a server goes down or slows, the player switches to another without freezing.")),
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
    function short(b) { return b >= 1099511627776 ? whole(tr("{0} TB", num(b / 1099511627776, 1))) : b >= 10737418240 ? whole(tr("{0} GB", Math.round(b / 1073741824))) : size(b); }
    return tr("{0} free / {1}", short(d.free), short(d.total));
  }
  function loadGauges(l) {
    l = l || {};
    return [gauge("CPU", (l.cpu || 0) / 100, l.cpu === undefined ? "–" : tr("{0}% busy, {1} cores", l.cpu, l.cores)),
      gauge("RAM", l.total ? l.ram / l.total : 0, l.total ? size(l.ram) + " / " + size(l.total) : "–")];
  }
  // Kanal: yozilgan raqam sotuvchining va'dasi, boshqa server o'lchagani undan ustun. L – jonli ko'rsatkich, x – server yozuvi
  function channel(L, x) {
    var cap = x.real || 0, used = Math.max(L.bps, L.tx || 0);
    return gauge(tr("Bandwidth"), cap ? used / cap : 0, speed(used) + (x.capacity || x.limit || x.measured ? " / " + speed(cap) : ""));
  }
  function limitNote(x, more) {
    if (x.strain) return el("span", { className: "small err wide" }, tr("The server is falling behind now: another server fetched a file from it at {0}. {1}", speed(x.speed), more ? tr("New viewers are being sent to other servers.") : tr("Add one more server and the viewers will be shared.")));
    if (x.far) return el("span", { className: "small mute wide" }, tr("The server itself is fine, but in the last 5 minutes it reached {0} viewers slowly. New ones are being sent to other servers.", x.far));
    if (x.limit && x.limit < (x.measured || 1e12) * 0.95) return el("span", { className: "small mute wide" }, tr("It slowed down recently and is fine now. To be safe it is loaded only up to {0} for a while.", speed(x.limit)));
    return x.capacity && x.measured ? el("span", { className: "small mute wide" }, tr("Your limit: {0}.", speed(x.capacity * 1e6))) : null;
  }
  // Tezlikni hozir o'lchash: boshqa server undan ikki soniya fayl oladi
  function measureLine(x, id, who) {
    return el("div", { className: "measure" }, el("span", { className: "small mute" }, x.checking ? tr("Measuring, 10–40 seconds…") : x.missed ? tr("The last measurement failed: the server did not respond or was busy.") :
      x.measured ? tr("{0} fetched a file from it at {1}, {2}", who, speed(x.measured), N.now - x.measured_at < 90 ? tr("just now.") : tr("{0} ago.", N.now - x.measured_at > 172800 ? tr("{0} d", Math.floor((N.now - x.measured_at) / 86400)) : span(N.now - x.measured_at))) : tr("The real speed has not been measured yet.")),
      el("button", { type: "button", className: "link small", disabled: !!x.checking, on: { click: function (e) {
        e.stopPropagation(); this.disabled = true;
        act(api("POST", "/api/nodes/" + id + "/measure"), tr("Measurement started")).then(loadNodes, loadNodes);
      } } }, x.measured || x.missed ? tr("Measure again") : tr("Measure the speed")));
  }
  function nodeState(n) {
    if (n.state === "new") return ["wait", tr("Waiting for it to connect")];
    if (!n.heard) return ["bad", n.seen ? tr("No connection for {0}", span(N.now - n.seen)) : tr("No connection")];
    if (!n.https) return ["bad", tr("No SSL: check that {0} points to this server in DNS", n.domain)];
    if (n.state === "drain") return ["wait", n.sole ? tr("Being emptied, videos left to move: {0}", n.sole) : tr("Emptied, it can be removed")];
    if (n.state === "paused") return ["wait", tr("Paused, new viewers are not sent here")];
    return ["good", tr("Working")];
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
          gauge(tr("Disk"), n.disk.total ? 1 - n.disk.free / n.disk.total : 0, n.disk.total ? diskText(n.disk) : "–"), loadGauges(n.load)),
        n.online ? limitNote(n, true) : null,
        n.state === "new" ? null : el("span", { className: "small mute wide" }, tr("Viewers: {0}, permanent copies: {1}{2}{3}", (L.viewers || 0).toLocaleString(LOCALE), n.ready, n.coming ? tr(", {0} more being copied (tap to see)", n.coming) : "", n.failed ? tr(", errors in {0}: {1}", n.failed, n.error) : ""))),
        n.online ? measureLine(n, n.id, tr("Panel server")) : null);
    }).concat(el("div", { className: "node" }, el("b", {}, tr("Panel server")),
      el("span", { className: "state " + (N.nodes.length && m.role !== "stream" ? "wait" : "good") }, !N.nodes.length || m.role === "stream" ? tr("Working") : m.role === "none" ? tr("Management and processing only") : N.copies < 0 ? tr("The files are here, streaming in reserve") : tr("In reserve")),
      el("span", { className: "gauges" }, channel(live, m),
        gauge(tr("Disk"), 1 - d.free / d.total, diskText(d)), loadGauges(m.load)), limitNote(m, N.nodes.some(function (n) { return n.online && n.state === "active"; })),
      m.load && m.load.cpu > 85 && S.videos.some(function (v) { return v.status === "processing"; }) ? el("span", { className: "small mute wide" }, tr("A video is being processed, so the CPU is busy. This is normal and hardly affects viewing.")) : null,
      el("span", { className: "small mute wide" }, tr("Viewers: {0}, videos: {1}", (live.viewers || 0).toLocaleString(LOCALE), m.videos)),
      m.alone || m.role === "none" ? null : measureLine(m, "main", tr("Another server")))));
  }
  function addNode() {
    if (!N || !N.ready) return N ? toast(tr("First connect the panel domain under “Domains”.")) : loadNodes().then(addNode);
    var d = el("input", { placeholder: "n1.example.com", inputMode: "url", autocapitalize: "none", autocomplete: "off", spellcheck: false, name: "domain" });
    show(tr("Add server"), [el("form", { id: "addnode", className: "stack", on: { submit: function (e) {
      e.preventDefault();
      act(api("POST", "/api/nodes", { domain: d.value })).then(function (r) { return loadNodes().then(function () { openNode(r.id, r.command); }); }).catch(quiet);
    } } },
      el("p", {}, tr("Get a clean Ubuntu 22.04, 24.04 or 26.04 server and point a separate domain to it: an A record in DNS with the new server’s IP address.")),
      el("label", {}, tr("Server domain"), d), el("div", {}, el("button", { className: "main" }, tr("Continue"))))]);
  }
  function openNode(id, command) {
    var n = byId(N.nodes, id); if (!n) return;
    var name = el("input", { value: n.name, maxLength: 60 }), cap = el("input", { type: "number", min: 1, inputMode: "numeric", value: n.capacity || "", placeholder: tr("no limit") });
    function patch(d, done) { return act(api("PATCH", "/api/nodes/" + id, d), done).then(loadNodes).catch(quiet); }
    function drop(force) {
      api("DELETE", "/api/nodes/" + id + (force ? "?force=1" : "")).then(function () { toast(tr("Server removed")); sheet.close(); loadNodes(); }).catch(function (e) { toast(e.message); });
    }
    show(n.name, [el("section", { id: "nodestate" }), n.state === "new" ? null : el("section", { id: "nodevideos" }),
      command ? el("section", { id: "command" }, el("h2", {}, tr("Run this command on the new server")),
        el("textarea", { readOnly: true, rows: 5, value: command, "aria-label": tr("Install command"), on: { focus: function () { this.select(); } } }),
        el("div", { className: "btns" }, btn(tr("Copy"), function () { copy(command); }, "main")),
        el("p", { className: "small mute" }, tr("The command works once and is valid for 24 hours. In 3–5 minutes the server connects by itself and starts sharing the load.")))
        : el("div", {}, btn(n.state === "new" ? tr("Get the install command") : tr("Get the reinstall command"), function () {
          if (n.state !== "new" && !confirm(tr("This is for reinstalling the server. Once the new command runs, the old installation is disconnected from the panel. Continue?"))) return;
          api("POST", "/api/nodes/" + id + "/command").then(function (r) { openNode(id, r.command); }).catch(function (e) { toast(e.message); });
        })),
      n.state === "new" ? null : el("form", { className: "stack", on: { submit: function (e) { e.preventDefault(); patch({ name: name.value, capacity: cap.value }, tr("Saved")); } } },
        el("label", {}, tr("Title"), name), el("label", {}, tr("Limit, Mbit/s (optional)"), cap), el("p", { className: "small mute" }, tr("If empty, the server is used up to its measured speed. Set it if your plan limits traffic or part of the channel is needed for something else: 1 Gbit/s = 1000.")), el("div", {}, el("button", {}, tr("Save")))),
      n.state === "new" ? el("div", {}, btn(tr("Cancel"), function () { drop(true); }, "danger")) : el("section", {}, el("h2", {}, tr("Stop the server")),
        el("p", { className: "small mute" }, tr("Pause it for maintenance. To give it up for good, empty it first: videos kept only here move to another server, then remove it.")),
        el("div", { className: "btns" },
          n.state === "active" ? btn(tr("Pause"), function () { patch({ state: "paused" }, tr("New viewers are not sent here")).then(function () { openNode(id); }); })
            : btn(tr("Put back to work"), function () { patch({ state: "active" }, tr("The server is working again")).then(function () { openNode(id); }); }, "main"),
          n.state !== "drain" ? btn(tr("Empty"), function () { patch({ state: "drain" }, tr("Videos are being moved")).then(function () { openNode(id); }); }) : null,
          btn(tr("Remove"), function () {
            var x = byId(N.nodes, id) || n;
            if (x.sole) { if (confirm(tr("{0} videos are ONLY on this server and will be lost with it. It is better to press “Empty” first. Remove it anyway?", x.sole))) drop(true); }
            else if (confirm(tr("Remove {0}? Copies of its videos exist on other servers.", n.name))) drop(false);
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
      function stop(v) { return el("div", { className: "btns" }, btn(tr("Stop"), function () { set("/api/videos/" + v.id + "/copies", true, tr("Copying stopped")); }, "danger")); }
      function done() { var rows = ready.map(function (v) { return { text: v.title + " " + (v.part || ""), node: line(v, size(v.size)) }; }); return sifter(rows, false, text).concat(rows.map(function (r) { return r.node; })); }
      box.replaceChildren.apply(box, [el("h2", {}, tr("Videos on this server")),
        !d.videos.length ? el("p", { className: "small mute" }, N && N.copies < 0 ? tr("Full copies are not kept here, this server streams only through its cache.") : tr("No videos yet. New ones are copied here by themselves when ready.")) : null]
        .concat(move.map(function (v) { var bar = el("i"); bar.style.width = v.progress * 100 + "%"; return line(v, tr("Copying: {0}%, {1}", Math.floor(v.progress * 100), size(v.size)), "", [el("div", { className: "lane" }, bar), stop(v)]); }),
          wait.map(function (v) { return line(v, tr("In the queue, {0}", size(v.size)), "", stop(v)); }),
          bad.map(function (v) { return line(v, tr("Error: {0} It will be retried in 10 minutes.", v.error), "err", stop(v)); }),
          held.map(function (v) { return line(v, tr("Copying is stopped, streamed through the cache"), "", el("div", { className: "btns" }, btn(tr("Turn on"), function () { set("/api/videos/" + v.id + "/copies", false, tr("It starts in a few seconds")); }))); }),
          move.length + wait.length + bad.length > 1 || held.length > 1 ? el("div", { className: "btns" },
            move.length + wait.length + bad.length > 1 ? btn(tr("Stop all copying"), function () { if (confirm(tr("Stop copying to all servers? Videos will keep opening: servers stream them through the cache."))) set("/api/copies", true, tr("Stopped")); }, "danger") : null,
            held.length > 1 ? btn(tr("Turn on the stopped ones"), function () { set("/api/copies", false, tr("It starts in a few seconds")); }) : null) : null,
          ready.length ? el("details", { open: !!open || ready.length < 6 }, el("summary", {}, tr("Ready: {0}, {1}", ready.length, size(ready.reduce(function (a, v) { return a + v.size; }, 0)))), done()) : null)
        .filter(Boolean));
    }).catch(quiet);
  }
  function paintNodeSheet() {
    var n = byId(N.nodes, sheet.dataset.node), box = $("nodestate"); if (!n || !box) return;
    var st = nodeState(n), L = n.live || { viewers: 0, bps: 0 };
    fill(box, el("p", { className: "state " + st[0] }, st[1]));
    if (n.state !== "new") box.append(channel(L, n), (n.strain || n.far || n.limit) && limitNote(n, true) || "", n.online ? measureLine(n, n.id, tr("Panel server")) : "", gauge(tr("Disk"), n.disk.total ? 1 - n.disk.free / n.disk.total : 0, n.disk.total ? diskText(n.disk) : "–"), loadGauges(n.load)[0], loadGauges(n.load)[1],
      el("p", { className: "small mute" }, tr("{0}, Tasma {1}. Viewers: {2}, permanent copies: {3}{4}.", n.domain, n.version || "?", (L.viewers || 0).toLocaleString(LOCALE), n.ready, n.coming ? tr(", being copied: {0}", n.coming) : "")));
    if (n.state !== "new") { var c = $("command"); if (c && n.online) c.remove(); nodeVideos(n.id); }
  }
  sheet.addEventListener("close", function () { delete sheet.dataset.node; });
  (function beat() { ($("nodes") || sheet.dataset.node) && !document.hidden ? loadNodes().then(again) : again(); function again() { setTimeout(beat, 3000); } })();
  function copiesBlock(id) {
    var box = el("section", { id: "vcopies" });
    function busy(d) { return d.copies.some(function (k) { return k.state !== "ready"; }); }
    function hold(on) {
      if (on && !confirm(tr("Stop making the full copy? The video will keep opening: other servers stream it through the cache."))) return;
      api("POST", "/api/videos/" + id + "/copies", { hold: on }).then(function () { toast(on ? tr("Copying stopped") : tr("It starts in a few seconds")); get(); if (!on) setTimeout(get, 12000); }).catch(function (e) { toast(e.message); });
    }
    function get() {
      api("GET", "/api/videos/" + id + "/copies").then(function (d) {
        if (!d.nodes) return box.remove();
        var word = { ready: tr("ready"), wait: tr("queued"), copy: tr("copying"), error: tr("error") };
        fill(box, el("h2", {}, tr("On which servers")), el("ul", { className: "notes" }, d.copies.map(function (k) {
          return el("li", {}, k.name + ": " + word[k.state] + (k.state === "copy" ? " " + Math.floor(k.progress * 100) + "%" : "") + (k.error ? " (" + k.error + ")" : ""));
        }), d.local ? el("li", {}, tr("Panel server: ready")) : null), el("p", { className: "small mute" }, d.hold ? tr("No full copy is made on other servers. They still stream this video through the cache, taking pieces from this server when needed.") : tr("These are permanent copies. Under heavy load other servers also stream this video through the cache.")),
          el("div", { className: "btns" }, d.hold ? btn(tr("Turn copying on"), function () { hold(false); }) : busy(d) ? btn(tr("Stop copying"), function () { hold(true); }, "danger") : null));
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
    var i = el("input", { placeholder: "example.com", inputMode: "url", autocapitalize: "none", autocomplete: "off", spellcheck: false, "aria-label": tr("Site to allow") });
    return [el("div", { className: "top" }, el("h1", {}, tr("Domains"))),
      el("section", { id: "sites", className: "block" }, el("h2", {}, tr("Sites where videos open")),
        el("p", { className: "small mute" }, tr("Videos are visible only on these sites. Adding example.com also covers www.example.com and m.example.com.")),
        el("form", { className: "inline", on: { submit: function (e) { e.preventDefault(); act(api("POST", "/api/domains", { domain: i.value }), tr("Domain added")).then(function () { i.value = ""; draw(true); }).catch(quiet); } } }, i, el("button", { className: "main" }, tr("Add"))),
        el("div", {}, S.domains.length ? S.domains.map(function (d) {
          return el("div", { className: "line" }, el("b", {}, d), btn(tr("Delete"), function () {
            if (confirm(tr("Remove {0}? Videos will stop opening there.", d))) act(api("DELETE", "/api/domains/" + encodeURIComponent(d)), tr("Domain removed")).catch(quiet);
          }, "danger"));
        }) : el("p", { className: "mute" }, tr("No sites yet. For now videos open only in this panel.")))),
      serverBlock("panel"), serverBlock("video")];
  }

  function serverBlock(kind) {
    var s = S.server, v = srv[kind], video = kind === "video", live = video ? s.video_https : s.https, name = video ? s.video : s.domain, sample = video ? "video.example.com" : "panel.example.com";
    var d = el("input", { value: v.domain, placeholder: sample, inputMode: "url", autocapitalize: "none", autocomplete: "off", spellcheck: false, disabled: !!srv.busy, on: { input: function () { v.domain = this.value; } } }),
      m = el("input", { type: "email", value: v.email, placeholder: tr("email@example.com"), autocomplete: "email", disabled: !!srv.busy, on: { input: function () { v.email = this.value; } } });
    var form = el("form", { id: "server-" + kind, className: "stack", on: { submit: function (e) { e.preventDefault(); connect(kind, live); } } },
      el("ol", { className: "small mute" }, el("li", {}, tr("Add an A record in the domain settings{0}.", s.ip ? tr(", value: {0}", s.ip) : tr(" pointing to this server’s IP address"))),
        el("li", {}, tr("Type the domain here and press “Connect”. The SSL certificate is issued automatically."))),
      el("label", {}, tr("Domain"), d), video ? null : el("label", {}, tr("Email for SSL notices (optional)"), m),
      v.error && el("p", { className: "err", role: "alert" }, v.error), v.text && el("p", { role: "status" }, v.text),
      el("div", {}, el("button", { className: live ? "" : "main", disabled: !!srv.busy }, srv.busy === kind ? tr("Connecting…") : tr("Connect"))));
    var about = video
      ? live ? tr("Links for your site use this domain. The panel does not open here, only videos.")
        : s.https ? tr("Optional. Links use a separate domain instead of the panel’s (for example video.example.com or cdn.example.com), so viewers do not see the panel address.") : tr("First connect the panel domain.")
      : live ? tr("The panel opens at this address.") : tr("There is no HTTPS now, so videos will not open on HTTPS sites and the password is sent unprotected.");
    return el("section", { className: "block" }, el("h2", {}, video ? tr("Domain for video links") : tr("Panel domain")),
      live ? el("p", {}, el("b", {}, name), tr(" is connected, HTTPS works.")) : null, el("p", { className: "small mute" }, about),
      video && !s.https ? null : live && srv.busy !== kind && !v.error ? el("details", {}, el("summary", {}, tr("Change domain")), form) : form);
  }
  async function connect(kind, live) {
    var v = srv[kind], video = kind === "video", end = Date.now() + 300000, d, r, j;
    if (live && !confirm(tr("Change the domain? If the old domain keeps pointing to this server in DNS, player codes that use it keep working."))) return;
    srv.busy = kind; v.error = ""; v.text = tr("Checking…"); draw(true);
    try {
      d = (await api("POST", "/api/server", { domain: v.domain, email: v.email, kind: kind })).domain;
      v.text = tr("Getting the SSL certificate. It takes up to a minute, do not close the page."); draw(true);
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
          srv.busy = ""; v.text = v.domain = ""; toast(tr("Video links now use {0}", d)); await load(); return draw(true);
        }
        if (j.job.state === "error") throw new Error(j.job.message);
      }
      throw new Error(tr("The domain did not connect in 5 minutes. On the server, “sudo tasma logs” shows why."));
    } catch (e) { srv.busy = ""; v.text = ""; v.error = e.message; draw(true); }
  }
  function go(d) { srv.panel.text = tr("Done. The new address is opening, enter your password again: https://") + d; draw(true); setTimeout(function () { location.href = "https://" + d + "/"; }, 1500); }
  function embedHint(text) {
    return !S.server.https ? tr("First connect the panel domain under “Domains”: HTTP videos do not open on HTTPS sites.")
      : !S.domains.length ? tr("First add your site under “Domains”, otherwise the video will not open.") : text || "";
  }

  // ---- qidiruv tizimlari -----------------------------------------------------------------
  function searchBlock(st, save) {
    var s = st.search, maps = el("div", { id: "maps" }), line = el("div", { id: "line" });
    function strip(name, text) {
      return [el("input", { readOnly: true, value: text, "aria-label": name, on: { focus: function () { this.select(); } } }), btn(tr("Copy"), function () { copy(text); })];
    }
    function box(key, text) {
      return el("label", { className: "check" }, el("input", { type: "checkbox", id: "f-search-" + key, checked: s[key], on: { change: function () { var d = {}; d[key] = this.checked; save({ search: d }); } } }), text);
    }
    if (s.on) api("GET", "/api/search").then(function (d) {
      maps.replaceChildren.apply(maps, [!d.https ? el("p", { className: "err small" }, tr("First connect a domain with HTTPS under “Domains”: search engines need a permanent address."))
        : !d.sites.length ? el("p", { className: "err small" }, tr("First add your site under “Domains”, otherwise the video will not open.")) : null].concat(!d.https ? [] : d.sites.map(function (x) {
        return el("div", { className: "map" }, el("b", {}, x.site), strip(x.site, "Sitemap: " + x.map),
          el("span", { className: "small mute" }, x.pages ? tr("Pages with videos found: {0}", x.pages) : tr("No pages found yet: they appear here as viewers open videos on the site.")));
      })).filter(Boolean));
      var works = d.sites.filter(function (x) { return x.asked; }).map(function (x) { return x.site; });
      if (d.https) fill(line, el("div", { className: "map" }, strip("Yandex", '<script src="' + d.script + '" async></' + "script>"),
        el("span", { className: "small " + (works.length ? "good" : "mute") }, works.length ? tr("The line works on: {0}", works.join(", ")) : tr("The line is not on the site yet. After adding it, open a page with a video."))));
    }).catch(quiet);
    return el("div", { className: "field", id: "search" }, box("on", el("h2", {}, tr("Show videos in search engines"))),
      el("p", { className: "small mute" }, tr("Google and Yandex can show the page of your site with the picture and length of the video. The player opens for their real robots even where a country is closed; nothing changes for viewers. Pictures of videos become open to everyone. There is no guarantee: search engines decide themselves what to show.")),
      !s.on ? null : el("div", { className: "steps" },
        el("p", {}, tr("Google: add this line to the robots.txt file of the site.")), maps,
        el("p", { className: "small mute" }, tr("In Search Console nothing needs to be added: Google finds the list by this line. The address of the list can be added there only in a property of the “Domain” type, and only when the video domain belongs to the same site. Otherwise it answers that the address is invalid, this does no harm.")),
        el("p", {}, tr("Yandex: add this line to the page template of the site once, before </body>. The panel then describes its videos on every page by itself, players from other sources are not touched. This helps Google too.")), line,
        el("p", { className: "small mute" }, tr("Yandex decides itself whether to run scripts on the site. It can be turned on in Yandex Webmaster: Индексирование → Рендеринг страниц JavaScript.")),
        box("family", tr("There are no 18+ videos")), box("yandex", tr("Play videos right in Yandex results")),
        el("p", { className: "small mute" }, tr("Without this Yandex may not show the video. The viewer watches there and may not come to your site. In Yandex the next episode does not start by itself, and at most one ad is shown before the film and one in the middle."))));
  }

  // ---- videokarta: tanlov faqat karta tekshiruvdan o'tgan bo'lsa ko'rinadi, bo'lmasa sababi ------
  function gpuBlock(st, select) {
    var box = el("div", { className: "field", id: "gpu" });
    function draw(d) {
      fill(box, d.kind ? el("label", { htmlFor: "f-encoder" }, el("h2", {}, tr("Where videos are processed"))) : el("h2", {}, tr("Where videos are processed")),
        d.kind ? select("encoder", [["auto", tr("Graphics card (GPU): {0}", d.card)], ["cpu", tr("Processor (CPU)")]]) : "",
        el("p", { className: "small mute" }, d.kind ? tr("The graphics card is several times faster and leaves the processor free. If it fails during the work, the video is finished on the processor.")
          : d.card ? tr("On the processor. A graphics card was found ({0}), but it cannot be used yet: {1}", d.card, d.error) : tr("On the processor: this server has no graphics card for video.")),
        d.card && !d.kind && /NVIDIA/.test(d.card) ? el("p", { className: "small mute" }, tr("Install the driver on the server with this command and restart the server: {0}", "sudo ubuntu-drivers install")) : "",
        d.card && !d.kind ? el("div", { className: "btns" }, btn(d.busy ? tr("Checking…") : tr("Check again"), check, "", { disabled: d.busy })) : "");
      if (d.busy && box.isConnected) setTimeout(function () { api("GET", "/api/gpu").then(draw).catch(quiet); }, 3000);
    }
    function check() { api("POST", "/api/gpu").then(draw).catch(quiet); }
    api("GET", "/api/gpu").then(draw).catch(quiet);
    return box;
  }

  // ---- P2P: tomoshabinlar bo'laklarni bir-biriga uzatadi ------------------------------------
  function round2(n) { var k = Math.pow(10, Math.max(0, String(Math.floor(n)).length - 2)); return Math.floor(n / k) * k; }      // 83 417 -> 83 000
  function peersBlock(st, save) {
    var now = el("div", { id: "peers-now" });
    if (st.p2p.on) api("GET", "/api/p2p").then(function (d) {
      fill(now, d.ready < d.all ? el("p", { className: "small mute" }, tr("Preparing the videos for this: {0} of {1}. Until then they are streamed as usual.", d.ready, d.all)) : "",
        el("p", { className: "small " + (d.linked ? "good" : "mute") }, d.linked ? tr("Exchanging now: {0} viewers. In the last 10 minutes {1}% of the video came from other viewers.", d.linked, d.share) : tr("Nobody is exchanging now: it starts when several people watch the same film or broadcast at nearly the same place.")),
        d.room ? el("p", { className: "small mute", id: "peers-room" }, tr("Room now: about {0} viewers at once, {1} are in. It is counted from the free power and memory of your servers and grows by itself with each added server. Those who do not fit simply watch from the server.", round2(d.room).toLocaleString(LOCALE), d.people.toLocaleString(LOCALE)) + (d.servers > 1 ? " " + tr("Servers doing this work: {0}.", d.servers) : "")) : "",
        d.saved > 1e8 ? el("p", { className: "small mute" }, tr("Saved server traffic in 24 hours: {0} ({1}%)", size(d.saved), d.day)) : "");
    }).catch(quiet);
    return el("div", { className: "field", id: "peers" },
      el("label", { className: "check" }, el("input", { type: "checkbox", id: "f-p2p", checked: st.p2p.on, on: { change: function () { save({ p2p: { on: this.checked } }); } } }), el("h2", {}, tr("Viewers pass the video to each other (P2P)"))),
      el("p", { className: "small mute" }, tr("Those who watch the same film or broadcast at the same time pass ready pieces to each other, so less traffic leaves your servers. The effect is noticeable when many people watch one at once. If a piece does not come in time, it is taken from the server as usual, the video does not stop.")),
      el("p", { className: "small mute" }, tr("The player shows nobody’s IP address, but a person who knows how can find in the browser the addresses of those they are exchanging with. A phone or tablet also passes pieces on only when its browser says it is on Wi-Fi (Android does) and the battery is charging or above 30%. iPhones and iPads, devices on mobile data and those with data saving turned on only receive, so mobile traffic is not spent on others.")),
      el("p", { className: "small mute" }, tr("Works on sites that open over https://: on others browsers do not allow it. Viewers find each other through UDP port 3478 of your servers: if the hosting has its own firewall, open the port there. If the video domain is behind a proxy (Cloudflare, Niqob), the port is needed on the other servers: a proxy does not pass it.")),
      el("p", { className: "small mute" }, tr("It does not work in the own player of iPhones with iOS older than 17.1 or when the video is cast to a TV: these viewers get everything from the server as usual.")), now);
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
          var box = this; save(kind, box.checked, tr(box.checked ? "{0} ads turned on" : "{0} ads turned off", name)).catch(function () { box.checked = on; });
        } } }), el("h3", {}, title), el("span", { className: "small " + (on ? "on" : "mute") }, on ? tr("On") : tr("Off"))),
        el("p", { className: "small mute" }, text), fields,
        el("div", { className: "btns" }, btn(tr("Save"), function () { save(kind, on, tr("Saved")).catch(quiet); }, "main"),
          btn(tr("Test it"), function () { save(kind, on).then(function () { adTry(kind); }).catch(quiet); })));
    }
    return el("div", { className: "field", id: "rolls" }, el("h2", {}, tr("Ads in the player")),
      el("p", { className: "small mute" }, tr("With both on, they play one after another before the film: Yandex first, then VAST, counted as “Ad 1/3”. If an ad does not load, the next one or the film starts. Ads do not play in the panel itself, only on your site.")),
      card("yandex", tr("Yandex (РСЯ) video ads"), tr("Taken from “Реклама в видео” in the РСЯ account. You can also paste the full number like “R-V-123456-1”."), [
        field("yandex", "page", tr("Page ID (partnerId)"), tr("The number in the “Видеоресурсы” list"), { placeholder: "123456", inputMode: "text" }),
        field("yandex", "category", tr("Category (category)"), tr("If Yandex did not give one, leave 0"), { inputMode: "numeric" }),
        field("yandex", "pre", tr("Block ID (impId)"), tr("Leave empty and Yandex chooses by itself"), { placeholder: "1" }),
        field("yandex", "every", tr("Also during the film, every how many minutes"), tr("For example 20. If empty, ads play only at the start"), { type: "number", min: 0, max: 180, inputMode: "numeric" }),
        field("yandex", "mid", tr("Block ID for ads during the film"), tr("The number of the Mid-roll block created in your account. If empty, the block above is used"), { placeholder: "2" })]),
      card("vast", tr("VAST ads"), tr("A link from your ad network. VAST 2.0–4.x, plain video (MP4) ads."), [
        field("vast", "url", tr("VAST link"), tr("Starts with https://"), { type: "url", placeholder: "https://…", maxLength: 3000 }),
        field("vast", "pre", tr("How many before the film"), tr("They play in a row, up to 4. With Yandex on too, its rules allow no more than 4 in total, or 2 for videos under 10 minutes"), { type: "number", min: 0, max: 4, inputMode: "numeric" }),
        field("vast", "mid", tr("How many more during the film"), tr("Spread evenly, at least 5 minutes apart. If empty, ads play only at the start"), { type: "number", min: 0, max: 10, inputMode: "numeric" })]),
      el("div", { className: "btns" }, btn(tr("Watch the sequence"), function () { adTry("hammasi"); })));
  }
  function adTry(kind) {
    var all = kind === "hammasi", st = S.settings.ads[kind], v = S.videos.filter(function (x) { return x.playable && x.duration >= 120; })[0] || S.videos.filter(function (x) { return x.playable; })[0];
    if (all && !S.settings.ads.yandex.on && !S.settings.ads.vast.on) return toast(tr("First turn on Yandex or VAST ads."));
    if (all) v = S.videos.filter(function (x) { return x.playable && x.duration > 600; })[0] || v;
    else if (kind === "yandex" ? !st.page : !st.url) return toast(kind === "yandex" ? tr("First enter the Page ID.") : tr("First enter the VAST link."));
    if (!v) return toast(tr("At least one finished video is needed for the test."));
    var out = el("p", { id: "rollresult", role: "status" }, tr("Press “Play” in the player. The result appears here."));
    var more = el("ol", { id: "rolltrail", className: "small mute", hidden: true });
    function hear(e) {
      var r = e.origin === location.origin && e.data && e.data.tasmaRoll; if (!r) return;
      if (all) { out.textContent = tr("Results:"); more.hidden = false; return more.append(el("li", { className: r.ok ? "good" : "err" }, (r.kind === "vast" ? "VAST: " : "Yandex: ") + r.text)); }
      out.textContent = (r.ok ? tr("Works: ") : tr("Did not play: ")) + r.text; out.className = r.ok ? "good" : "err";
      more.replaceChildren.apply(more, (r.trail || []).map(function (t) { return el("li", {}, t); })); more.hidden = !(r.trail || []).length;
    }
    addEventListener("message", hear);
    sheet.addEventListener("close", function () { removeEventListener("message", hear); }, { once: true });
    show(all ? tr("Ad sequence") : tr("Testing {0} ads", kind === "vast" ? "VAST" : "Yandex"), [
      el("iframe", { src: "/v/" + v.id + "?reklama=" + kind, allow: "autoplay; fullscreen", title: tr("Ad test") }), out, more,
      kind !== "vast" ? el("p", { className: "small mute" }, tr("Yandex serves ads only on domains it has approved. So even if nothing plays in the panel, it may play on your site: do the final check there.")) : null]);
  }

  // ---- sozlamalar ----------------------------------------------------------------------
  function moveSheet() {
    var ip = S.server.ip || "OLD_SERVER_IP", names = [S.server.domain, S.server.video].concat(S.server.old).filter(Boolean);
    show(tr("Move to a new server"), [
      el("p", { className: "mute" }, tr("Every command is run on the new server. It should be a clean Ubuntu 22.04, 24.04 or 26.04 with at least {0} free on its disk.", size((S.disk.total - S.disk.free) * 1.1))),
      codeBox(tr("1. Install Tasma"), "curl -fsSL https://raw.githubusercontent.com/okebrat/Tasma/main/install.sh | sudo bash", tr("Leave the domain empty when asked: it moves over from this server.")),
      codeBox(tr("2. Copy"), "sudo tasma move " + ip, tr("You are asked once for the root password of this (old) server: the terminal password, not the panel’s. It is not shown while you type. If it is not accepted, the command shows a way without a password. Copying runs in the background and continues if you close the terminal, and the site keeps working. To see progress: sudo tasma move")),
      codeBox(tr("3. Switch over"), "sudo tasma move finish", tr("Run it once “copy ready” appears. The site stops for up to a minute: the last changes are taken and files compared. If anything goes wrong, this server keeps working as before.")),
      el("section", {}, el("h2", {}, tr("4. DNS")), el("p", { className: "small mute" }, names.length ? tr("Change the A record of these domains to the new server’s IP address: {0}. Until then this server forwards requests to the new one and the site does not stop.", names.join(", ")) : tr("No domain is connected: the panel opens at the new server’s IP address."))),
      codeBox(tr("5. Finish"), "sudo tasma move clean", tr("A day after the DNS has updated. Then you can switch off the old server. Tasma does not touch the data on it."))]);
  }
  // ---- playerning ko'rinishi: ranglar saqlanmasdan turib namunada darhol ko'rinadi ------------
  var lookEdit = null, lookKind = "serial", LOOK_NAMES = [["asosiy", tr("Standard"), tr("Controls at the bottom, a round button in the middle")], ["lenta", tr("Strip"), tr("Episodes in a scrolling row above the timeline")],
    ["tanlov", tr("Top menus"), tr("Season, episode and audio are chosen from lists at the top")], ["yon", tr("Side panel"), tr("Play button on the left, episodes as numbers in a side panel")], ["sokin", tr("Calm"), tr("A rounded floating bar with nothing extra")]];
  function lookBlock() {
    var now = Object.assign({}, lookEdit || S.settings.look), frame = el("iframe", { src: "/korinish/" + lookKind, title: tr("Player preview"), className: "lookframe" }), inputs = {},
        hint = el("p", { className: "small mute" }), keep = btn(tr("Save"), function () { act(api("PATCH", "/api/settings", { look: now }), tr("Saved")).then(function () { lookEdit = null; draw(true); }).catch(quiet); }, "main"),
        undo = btn(tr("Cancel"), function () { lookEdit = null; draw(true); });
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
    var ways = el("div", { className: "looks", role: "group", "aria-label": tr("Style") }, LOOK_NAMES.map(function (n) {
      return btn(n[1], function () { set(Object.assign({ skin: n[0] }, n[0] === S.settings.look.skin ? S.settings.look : S.looks[n[0]], { title: now.title, arrows: now.arrows, next: now.next })); }, "", { value: n[0] });
    }));
    inputs.title = el("select", { id: "l-title", on: { change: function () { set({ title: this.value }); } } }, [["on", tr("Always")], ["full", tr("Only in full screen")], ["off", tr("Hidden")]].map(function (o) { return el("option", { value: o[0] }, o[1]); }));
    frame.addEventListener("load", show);
    var box = el("div", { className: "field", id: "look" }, el("h2", {}, tr("Player style")),
      el("p", { className: "small mute" }, tr("Applies to all videos and series at once; the codes on your site do not change. iPhone full screen uses Apple’s own player, which is not affected.")),
      ways, hint,
      el("div", { className: "seg", role: "group", "aria-label": tr("Preview::2") }, [["serial", tr("Series::2")], ["film", tr("Film")]].map(function (k) {
        return btn(k[1], function () { lookKind = k[0]; frame.src = "/korinish/" + lookKind; this.parentNode.childNodes.forEach(function (b) { b.setAttribute("aria-pressed", String(b === this)); }, this); }, "", { "aria-pressed": String(lookKind === k[0]) }); })),
      frame,
      el("div", { className: "lookset" }, color("accent", tr("Accent colour")), color("btn", tr("Buttons")), color("text", tr("Text")), color("bg", tr("Background")), slide("alpha", tr("Background opacity"), 100, "%"), slide("round", tr("Corner rounding"), 24, " px")),
      btn(tr("Original colours of this style"), function () { set(S.looks[now.skin]); }, "link"),
      el("label", { className: "lookrow", htmlFor: "l-title" }, el("span", {}, tr("Film or series title")), inputs.title),
      tick("arrows", tr("Previous and next episode buttons")), tick("next", tr("Start the next episode automatically")),
      el("div", { className: "btns" }, keep, undo));
    sync();                                                 // hamma maydon chizilgandan keyin: qiymatlari shu yerda qo'yiladi
    return box;
  }
  function pageSettings() {
    var st = S.settings;
    function save(d) { return act(api("PATCH", "/api/settings", d), tr("Saved")).catch(quiet); }
    function select(key, opts) {
      return el("select", { id: "f-" + key, on: { change: function () { var d = {}; d[key] = this.value; save(d); } } }, opts.map(function (o) { return el("option", { value: o[0], selected: String(st[key]) === String(o[0]) }, o[1]); }));
    }
    var o1 = el("input", { type: "password", autocomplete: "current-password" }), o2 = el("input", { type: "password", autocomplete: "new-password", minLength: 10 });
    return [el("div", { className: "top" }, el("h1", {}, tr("Settings"))), versionBlock(), langBlock(st), lookBlock(), adsBlock(),
      el("div", { className: "field", id: "geo" }, el("h2", {}, tr("Countries where it is shown")),
        el("p", { className: "small mute" }, tr("Applies to every video. To make an exception, open the video and set it there. The country is detected by IP address: a viewer using a VPN can get around the limit.")),
        geoEditor(st.geo, null, function (r) { act(api("PATCH", "/api/settings", { geo: r }), tr("Saved")).then(function () { geoEdit = null; draw(true); }).catch(quiet); })),
      searchBlock(st, save),
      peersBlock(st, save),
      aiBlock(),
      el("div", { className: "field" }, el("label", { className: "check" }, el("input", { type: "checkbox", id: "f-mark", checked: st.mark.on, on: { change: function () {
        save({ mark: { on: this.checked, text: st.mark.text } }); } } }), el("h2", {}, tr("Site name in the player corner"))),
        el("p", { className: "small mute" }, tr("Shows the name of the site where the player is opened, so a screen recording reveals where it came from. The text is small and faint and moves to another corner every two minutes. It is not shown during ads, in iPhone full screen and in the panel.")),
        !st.mark.on ? null : el("input", { id: "f-marktext", value: st.mark.text, maxLength: 40, "aria-label": tr("Other text"), placeholder: tr("Type here if you want different text"), on: { change: function () { save({ mark: { on: true, text: this.value } }); } } })),
      el("div", { className: "field" }, el("label", { className: "check" }, el("input", { type: "checkbox", id: "f-tech", checked: st.tech, on: { change: function () { save({ tech: this.checked }); } } }), el("h2", {}, tr("Technical information in the player"))),
        el("p", { className: "small mute" }, tr("Adds a line to the quality menu: codec, bitrate, the viewer’s internet speed and the server the video comes from. All viewers see it, so turn it on while you are looking for the cause of a problem. When you open a video in the panel, it is always there."))),
      el("div", { className: "field" }, el("h2", {}, tr("Qualities to make")),
        el("label", { className: "check" }, el("input", { type: "checkbox", id: "f-split", checked: st.split, on: { change: function () { save({ split: this.checked }); } } }), tr("Make lower qualities for new videos automatically")),
        el("p", { className: "small mute" }, st.split ? tr("A video opens at once in its original quality, then the ticked lower ones are added. Old videos are not affected.")
          : tr("Off: new videos are made only in their original quality. If you need another, open the video and choose it.")),
        !st.split ? null : el("div", { className: "checks" }, LOWER.map(function (q) {
          return el("label", {}, el("input", { type: "checkbox", checked: st.qualities.indexOf(q) >= 0, on: { change: function () {
            save({ qualities: st.qualities.filter(function (x) { return x !== q; }).concat(this.checked ? q : []) }); } } }), q + "p");
        }))),
      el("div", { className: "field" }, el("label", { className: "check" }, el("input", { type: "checkbox", id: "f-hevc", checked: st.hevc, on: { change: function () { save({ hevc: this.checked }); } } }), el("h2", {}, tr("Also serve HEVC (H.265) files as is"))),
        el("p", { className: "small mute" }, tr("Works only if your file is already HEVC; HDR is kept too. An H.264 copy is still made for devices that cannot open it, so more disk is used. It applies to new videos; for old ones turn it on in the video itself."))),
      el("div", { className: "field" }, el("label", { htmlFor: "f-preset" }, el("h2", {}, tr("Processing speed"))),
        select("preset", [["ultrafast", tr("Fastest, lower quality")], ["veryfast", tr("Fast (recommended)")], ["faster", tr("Medium")], ["medium", tr("Slow, better quality")]])),
      gpuBlock(st, select),
      el("div", { className: "field" }, el("label", { htmlFor: "f-default_lang" }, el("h2", {}, tr("Audio that is on at the start"))),
        select("default_lang", [["", tr("The file’s main audio")], ["uz", tr("Uzbek, if present")], ["ru", tr("Russian, if present")], ["en", tr("English, if present")], ["tr", tr("Turkish, if present")]])),
      el("div", { className: "field" }, el("label", { htmlFor: "f-link_hours" }, el("h2", {}, tr("How long video links live"))),
        el("p", { className: "small mute" }, tr("A copied m3u8 address stops working after this time. Viewers do not notice: the player renews it.")),
        select("link_hours", [[2, tr("2 hours")], [6, tr("6 hours")], [12, tr("12 hours")], [24, tr("24 hours")]])),
      el("div", { className: "field" }, el("label", { className: "check" }, el("input", { type: "checkbox", checked: st.keep_source, on: { change: function () { save({ keep_source: this.checked }); } } }), el("h2", {}, tr("Keep the original file"))),
        el("p", { className: "small mute" }, tr("Normally the uploaded file is deleted once the video is ready: the finished copy is enough, and lower qualities can be added later. The file stays only if something would be lost (image subtitles, the original H.265 picture), and the reason is shown in the video window. If kept, each video takes twice the disk space but can be reprocessed from scratch. Without the original, “Reprocess” only remakes the lower qualities.")),
        spareNote(true)),
      S.measured ? null : el("div", { className: "field" }, el("label", { htmlFor: "f-channel" }, el("h2", {}, tr("Server channel width, Mbit/s"))),
        el("p", { className: "small mute" }, tr("An approximate number from your hosting plan: 1 Gbit/s = 1000. It is used to show a percentage in the statistics. If you connect another server, it measures the real speed and this field is no longer needed. Leave empty if you do not know.")),
        el("input", { id: "f-channel", type: "number", min: 0, inputMode: "numeric", value: st.channel_mbps || "", placeholder: "1000", on: { change: function () { save({ channel_mbps: this.value || 0 }); } } })),
      el("form", { className: "field", on: { submit: function (e) { e.preventDefault(); act(api("POST", "/api/password", { old: o1.value, new: o2.value }), tr("Password changed")).then(function () { o1.value = o2.value = ""; }).catch(quiet); } } },
        el("h2", {}, tr("Change password")), el("label", {}, tr("Current password"), o1), el("label", {}, tr("New password, at least 10 characters"), o2), el("div", {}, el("button", {}, tr("Change password")))),
      el("div", { className: "field", id: "vault" }, el("h2", {}, tr("Daily database backup")),
        el("p", { className: "small mute" }, tr("Titles, series, subtitles, settings, the password and statistics are copied to the other servers once a day. The videos themselves are not included. One copy is kept, a new one replaces the old.")),
        el("p", { className: "small" + (S.vault.possible ? "" : " err") }, !S.vault.possible ? tr("No backup: no other server is connected to keep it, or it is not updated yet.") : S.vault.asked ? tr("In progress…") : !S.vault.at ? tr("The first backup is made within a few minutes.")
          : tr("Latest: {0}, {1}. {2}", new Date(S.vault.at * 1000).toLocaleString(LOCALE, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }), size(S.vault.size), S.vault.nodes.length ? tr("Kept on: {0}.", S.vault.nodes.join(", ")) : tr("Copying to the server…"))),
        S.vault.possible ? el("div", {}, btn(tr("Make one now"), function () { act(api("POST", "/api/vault"), tr("The backup is being made")).catch(quiet); })) : null,
        el("p", { className: "small mute" }, tr("If the panel server is lost completely: install Tasma on a new server and run sudo tasma restore NODE_IP there. Upload again the videos whose files are gone; the links on your site do not change."))),
      el("div", { className: "field" }, el("h2", {}, tr("Move to a new server")),
        el("p", { className: "small mute" }, tr("Videos, series, subtitles, statistics, settings, domains, the password and nodes move without loss. Player codes on your site do not change.")),
        btn(tr("How to move"), moveSheet)),
      el("div", { className: "field", style: "border:0" }, el("div", {}, btn(tr("Sign out"), function () { api("POST", "/logout").then(function () { location.reload(); }).catch(function (e) { toast(e.message); }); }))),
      el("p", { className: "small mute" }, tr("{0} free on disk, {1} in total.", size(S.disk.free), size(S.disk.total)))];
  }

  // ---- til va mavzu -------------------------------------------------------------------------
  var root = document.documentElement, night = matchMedia("(prefers-color-scheme: dark)");
  function theme() { return root.getAttribute("data-theme") || ""; }                       // "" – qurilmadagidek
  function dark() { return theme() ? theme() === "dark" : night.matches; }
  function setTheme(t) {
    t ? root.setAttribute("data-theme", t) : root.removeAttribute("data-theme");
    try { t ? localStorage.setItem("tasma:theme", t) : localStorage.removeItem("tasma:theme"); } catch (e) { /* xotira yopiq */ }
    themeButton();
  }
  function themeButton() {
    var b = $("theme"), text = dark() ? tr("Switch to the light theme") : tr("Switch to the dark theme");
    b.innerHTML = dark() ? '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M18.4 5.6 17 7M7 17l-1.4 1.4"/></svg>'
      : '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/></svg>';
    b.title = text; b.setAttribute("aria-label", text);
    var f = $("f-theme"); if (f) f.value = theme();
  }
  $("theme").addEventListener("click", function () { setTheme(dark() ? "light" : "dark"); });
  if (night.addEventListener) night.addEventListener("change", themeButton);
  themeButton();
  function langBlock(st) {
    var names = Object.keys(LANGS).map(function (k) { return [k, LANGS[k]]; });
    function pick(id, list, now, fn) {
      return el("select", { id: id, on: { change: function () { fn(this.value); } } }, list.map(function (o) { return el("option", { value: o[0], selected: o[0] === now }, o[1]); }));
    }
    return el("div", { className: "field", id: "tongue" }, el("h2", {}, tr("Language and theme")), el("div", { className: "three" },
      el("label", {}, tr("Panel language"), pick("f-lang", names, LANG, function (v) {
        act(api("PATCH", "/api/settings", { lang: v })).then(function () { location.reload(); }).catch(quiet); })),
      el("label", {}, tr("Player language"), pick("f-player_lang", [["auto", tr("Same as the viewer’s browser")]].concat(names), st.player_lang, function (v) {
        act(api("PATCH", "/api/settings", { player_lang: v }), tr("Saved")).catch(quiet); }),
        el("span", { className: "small mute" }, tr("Viewers see the player’s buttons and messages in this language."))),
      el("label", {}, tr("Theme"), pick("f-theme", [["", tr("As on the device")], ["light", tr("Light")], ["dark", tr("Dark")]], theme(), setTheme))));
  }

  // ---- chizish ----------------------------------------------------------------------------
  var PAGES = { statistika: pageStats, videolar: pageVideos, seriallar: pageSeries, efir: pageLive, serverlar: pageServers, domenlar: pageDomains, sozlamalar: pageSettings }, drawn = "";
  function draw(force) {
    if (!S || (sheet.open && force !== true)) return;
    var page = PAGES[location.hash.slice(1)] ? location.hash.slice(1)
      : S.videos.some(function (v) { return v.playable; }) || S.channels.length ? "statistika" : "videolar";
    // Statistika sahifasi qayta chizilmaydi, raqamlari joyida yangilanadi
    var key = page + JSON.stringify(page === "statistika" ? [S.settings.channel_mbps, S.measured > 0, U && U.newer] : page === "serverlar" ? [U && U.newer] : page === "sozlamalar" ? [S.ai_job, S.vault, S.settings, S.measured > 0, S.geo, S.disk, U, upd, spare().length] : [link.down, S, Object.keys(shelf), ups.map(function (u) { return [u.file.name, u.state, u.wait, u.error]; })]);
    // Maydon to'ldirilayotganda sahifa qayta chizilmaydi
    var a = document.activeElement, typing = drawn.indexOf(page) === 0 && a && main.contains(a) && /INPUT|SELECT|TEXTAREA/.test(a.tagName) && a.type !== "checkbox";
    // Qidiruvga yozilayotganda maydonga tegilmaydi, faqat ro'yxat yangilanadi
    if (force !== true && typing && a.id === "find") { if (key !== drawn) { drawn = page + "?"; relist(); } return; }
    if (force !== true && drawn && page === "sozlamalar" && lookEdit && drawn.indexOf(page) === 0) return;      // saqlanmagan ranglar tanlanyapti
    if (force !== true && (key === drawn || (typing && (a.value || page === "sozlamalar")))) return;
    drawn = key;
    var y = scrollY;
    main.replaceChildren.apply(main, [passNote(), page === "sozlamalar" ? null : updateNote()].concat(PAGES[page]()).filter(Boolean));
    paintLive();
    scrollTo(0, y);
    document.querySelectorAll("#nav a").forEach(function (l) {
      if (l.hash !== "#" + page) return l.removeAttribute("aria-current");
      l.setAttribute("aria-current", "page");
      var n = $("nav");                                      // tor ekranda menyu surilgan bo'lsa, ochilgan bo'lim ko'rinib tursin
      if (n.scrollWidth > n.clientWidth && !l.classList.contains("gear")) n.scrollLeft = Math.max(0, l.offsetLeft - (n.clientWidth - l.offsetWidth) / 2);
    });
    var used = 1 - S.disk.free / S.disk.total, bar = el("i"); bar.style.width = used * 100 + "%";
    fill($("disk"), el("div", { className: "meter" }, bar), el("span", { className: "small mute" }, diskText(S.disk)));
  }
  function load() {
    return api("GET", "/api/state", undefined, 15000).then(function (d) {
      if (!d.videos) throw new Error(tr("The response did not arrive in full."));   // aloqa javob o'rtasida uzilgan
      d.disk.free = Math.round(d.disk.free / 1e8) * 1e8;       // mayda o'zgarishda qayta chizilmasin
      // Rasm manzilidagi muddat har safar yangilanadi. Rasmning o'zi almashmagan bo'lsa, eski manzil qoladi: qayta yuklanmaydi va miltillamaydi
      if (S) [[S.videos, d.videos], [S.series, d.series], [S.channels, d.channels]].forEach(function (p) {
        p[1].forEach(function (v) { var o = byId(p[0], v.id); if (o && o.poster && v.poster && o.poster.split("?")[1] === v.poster.split("?")[1] && +o.poster.split("/")[3] > Date.now() / 1000 + 1800) v.poster = o.poster; });
      });
      if (S) d.videos.forEach(function (v) { var o = byId(S.videos, v.id); if (o && aiBusy(o.ai) && v.ai && v.ai.state === "ready" && v.ai.lines) toast(tr("AI subtitles are ready: “{0}”", v.title)); });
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
    var hot = S && S.videos.some(function (v) { return v.moving.length || /processing|queued|fetching/.test(v.status + (v.swap ? v.swap.status : "")); }) || S && S.channels.some(function (x) { return x.active && !x.on; }) || S && [S.live_job, S.ai_job].some(function (x) { return x && x.state === "running"; }) || S && S.videos.some(function (v) { return aiBusy(v.ai); });
    tickT = setTimeout(function () { load().catch(quiet); }, document.hidden ? 15000 : link.miss || link.down ? 2000 : hot || busy ? 3000 : 10000);
  }
  load().catch(quiet);
  addEventListener("hashchange", function () { if (!find.keep) find.q = ""; find.keep = false; find.state = ""; find.n = STEP; scrollTo(0, 0); draw(true); });
  main.addEventListener("dragover", function (e) { e.preventDefault(); main.classList.add("drop"); });
  main.addEventListener("dragleave", function () { main.classList.remove("drop"); });
  main.addEventListener("drop", function (e) { e.preventDefault(); main.classList.remove("drop"); if (e.dataTransfer.files.length) { location.hash = "#videolar"; addFiles(e.dataTransfer.files); } });
})();
