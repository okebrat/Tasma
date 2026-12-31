/* Playerdagi reklama: Yandex Video Ads SDK (РСЯ) va VAST 2.0–4.x havolasi.
   Faqat paneldan yoqilganda yuklanadi. Reklama chiqmasa yoki xato bo'lsa, film kutdirmasdan davom etadi. */
window.TasmaRoll = function (o) {
  "use strict";
  var cfg = o.cfg, box = o.box, $ = function (id) { return document.getElementById(id); };
  var layer = $("roll"), v = $("rollv"), link = $("rolllink"), slot = $("rollslot"), label = $("rolltext"), skipB = $("rollskip"), counter = $("rollcount"), sound = $("rollsound"), big = $("rollplay");
  var SDK = "https://yandex.ru/ads/system/adsdk.js";
  var on = false, now = null, shownAt = 0, askedAt = 0, keep = [], sent = {};
  var steps = [], num = 0, cur = 0, limit = 99, mids = 0;      // shu tanaffusda: navbatdagilar, chiqqanlari, hozirgisi, eng ko'pi; mids – film davomida chiqqan VAST

  // ---- qachon ko'rsatiladi ------------------------------------------------------
  // Boshida ketma-ket: avval Yandex, keyin VAST'lar. Film davomidagi tanaffusda bittasi: Yandex, unda bo'lmasa VAST
  var breaks = [];
  function plan(duration) {
    var i, n;
    breaks = []; mids = 0;
    function add(at, key, val) {
      var near = breaks.filter(function (b) { return Math.abs(b.at - at) < 60 && (b.at > 0) === (at > 0); })[0];
      if (!near) breaks.push(near = { at: at });
      near[key] = val;
    }
    if (cfg.yandex) {
      add(0, "yandex", cfg.yandex.pre || 0);
      if (cfg.yandex.every) for (i = 1; i <= 7 && i * cfg.yandex.every * 60 < duration - 60; i++) add(i * cfg.yandex.every * 60, "yandex", cfg.yandex.mid || cfg.yandex.pre || 0);
    }
    if (cfg.vast) {
      if (cfg.vast.pre) add(0, "vast", cfg.vast.pre);
      n = Math.min(cfg.vast.mid + 1, Math.floor(duration / (cfg.gap || 300)));
      for (i = 1; i < n; i++) add(i * duration / n, "vast", 1);
    }
    breaks.sort(function (a, b) { return a.at - b.at; });
    // Yandex qidiruvi ichida: boshida bitta va o'rtasiga eng yaqin bitta tanaffus qoladi
    if (cfg.few) {
      var mid = breaks.filter(function (b) { return b.at; }).sort(function (a, b) { return Math.abs(a.at - duration / 2) - Math.abs(b.at - duration / 2); })[0];
      breaks = breaks.filter(function (b) { return !b.at || duration > 1200 && b === mid; });
    }
  }
  // t soniyagacha kelgan tanaffuslardan faqat oxirgisi olinadi: oldinga surilganda reklamalar ustma-ust chiqmaydi
  // first: video endi boshlanyapti, yarmidan davom etsa ham boshidagi (pre-roll) reklama olinadi
  function due(t, first) {
    var hit = null;
    if (on || (document.hidden && !first)) return null;
    breaks.forEach(function (b) { if (!b.done && b.at <= t + 0.2) { b.done = true; hit = first && hit ? hit : b; } });
    if (hit && !o.test && Date.now() - shownAt < Math.min(60, cfg.gap || 60) * 1000) return null;   // qismlar tez almashtirilsa
    return hit;
  }

  // ---- umumiy -------------------------------------------------------------------
  function report(kind, ok, text) { if (o.test) o.test({ kind: kind, ok: ok, text: text, trail: kind === "vast" ? trail : [] }); }
  function clock(s) { s = Math.max(0, Math.ceil(s)); return Math.floor(s / 60) + ":" + (s % 60 < 10 ? "0" : "") + s % 60; }
  function pageUrl() { return document.referrer && document.referrer.indexOf(location.origin) ? document.referrer : (location.ancestorOrigins || [])[0] || location.href; }
  function clean() {
    [link, label, skipB, sound, big, counter].forEach(function (n) { n.hidden = true; });
    slot.textContent = ""; layer.classList.remove("wait");
    v.pause(); v.removeAttribute("src"); v.load();
  }
  function run(b, done) {
    var start = !b.at, y = cfg.yandex && b.yandex !== undefined, n = !cfg.vast ? 0 : start ? cfg.few ? Math.min(1, b.vast || 0) : b.vast || 0 : +(mids < cfg.vast.mid), one = !start || cfg.few;
    on = true; forced = false; v.volume = o.video.volume; v.muted = o.video.muted; layer.hidden = false; layer.classList.add("wait"); box.classList.add("rolling");
    steps = []; num = cur = 0; trail = []; limit = 99;
    if (y) { steps.push({ go: function (cb) { yandex(b.yandex, cb); } }); if (start) limit = o.duration() > 600 ? 4 : 2; }   // Yandex qoidasi: 10 daqiqadan uzun videoda 4 tagacha, qisqasida 2 tagacha
    while (n--) steps.push({ vast: true, go: vast });
    count();
    seen(function () { if (start) ask(); next(); });
    function next() {
      var step = steps.shift();
      if (!step) return end();
      clean(); layer.classList.add("wait");
      cur = num + 1; count(); counter.hidden = !which();
      step.go(function (ok) {
        now = null;
        if (ok) shownAt = Date.now();
        if (ok && one) { if (step.vast && !start) mids++; steps = []; }
        next();
      }, step);
    }
    function end() { clean(); on = false; layer.hidden = true; box.classList.remove("rolling"); done(); }
  }
  // Bosish boshqa oynani ochib yuborgan bo'lsa (saytdagi boshqa reklama), tomoshabin qaytguncha kutiladi
  function seen(f) {
    if (!document.hidden) return f();
    document.addEventListener("visibilitychange", function g() { if (!document.hidden) { document.removeEventListener("visibilitychange", g); f(); } });
  }
  // Boshidagi VAST'lar oldindan, birin-ketin so'raladi: orada kutish bo'lmaydi va jami nechtaligi ma'lum turadi.
  // Tarmoq biriga "yo'q" desa, keyingilari so'ralmaydi va hisobdan chiqadi
  function ask() {
    var prev = null;
    steps.forEach(function (s) {
      if (!s.vast) return;
      s.ad = prev = prev ? prev.then(load) : load();
      s.ad.catch(function (e) { var i = steps.indexOf(s); if (i >= 0) { steps.splice(i, 1); tell(e); count(); } });
    });
  }
  function load() { return find(cfg.vast.url, 0, { imp: [], err: [], clicks: [], track: [] }); }
  function tell(e) { if (!e.told) { e.told = true; report("vast", false, e.message); } }
  function count() {
    while (steps.length && cur + steps.length > limit) steps.pop();
    counter.textContent = tr("Ad{0}", which());
  }
  function which() { var all = cfg.few ? 1 : cur + steps.length; return all > 1 ? " " + cur + "/" + all : ""; }
  function begin() { cur = ++num; count(); counter.hidden = true; }
  // Ovoz bilan boshlashga brauzer ruxsat bermasa, ovozsiz boshlanadi va tugmada "Ovozni yoqish" deb yoziladi
  function start() {
    var p = v.play();
    if (p && p.catch) p.catch(function (e) {
      if (e.name !== "NotAllowedError") return;
      v.muted = forced = true; paintSound();
      var q = v.play(); if (q && q.catch) q.catch(function () { big.hidden = false; layer.classList.remove("wait"); });
    });
  }
  // Ovoz tugmasi: tanlov shu tanaffusdagi keyingi reklamalarga ham o'tadi, filmning ovoziga tegmaydi
  var forced = false;
  function quiet() { return v.muted || !v.volume; }
  function paintSound() {
    var off = quiet(), name = off ? tr("Turn sound on") : tr("Turn sound off");
    sound.innerHTML = off ? o.icon.off : o.icon.on;
    if (off && forced) sound.appendChild(document.createTextNode(name));
    sound.setAttribute("aria-label", name);
  }
  sound.onclick = function () { if (quiet()) { v.muted = forced = false; if (!v.volume) v.volume = 0.7; } else v.muted = true; paintSound(); };
  v.addEventListener("volumechange", paintSound);
  big.onclick = function () { toggle(); };
  layer.onclick = function (e) { if (e.target === layer || e.target === v) toggle(); };
  function toggle() { if (now && now.toggle) now.toggle(); }

  // ---- Yandex -------------------------------------------------------------------
  var sdk = null;
  function loadSdk() {
    return sdk || (sdk = new Promise(function (ok, no) {
      var s = document.createElement("script");
      s.src = SDK; s.async = true; s.charset = "utf-8";
      s.onload = function () { window.ya && ya.videoAd ? ok() : no(new Error(tr("The SDK loaded but did not work"))); };
      s.onerror = function () { sdk = null; no(new Error(tr("The Yandex library did not load: the internet or an ad blocker (AdBlock) may be the reason"))); };
      document.head.appendChild(s);
    }));
  }
  function yandex(imp, cb) {
    var y = cfg.yandex, ctrl = null, over = false, shown = false, was = num, r = box.getBoundingClientRect(), len = o.duration();
    function finish(ok, text) {
      if (over) return;
      over = true; clearTimeout(slow); clearTimeout(cap); v.removeEventListener("timeupdate", tick);
      if (!ok) num = was;
      report("yandex", ok, text); cb(ok);
    }
    function quit(text) { var c = ctrl; finish(shown, text); if (c) try { c.stopAd(); } catch (e) {} }
    // Ba'zan Yandex reklamasi tugamay, qayta-qayta boshlanadi va AdStopped kelmaydi. Shuning uchun boshlanishlar sanaladi (yangi reklama yoki o'sha
    // videoning boshiga qaytishi): ruxsat etilganidan oshsa, reklama to'xtatiladi va film (yoki navbatdagi VAST) boshlanadi. Umumiy vaqt ham cheklangan
    var most = Math.max(1, Math.min(limit, 4)), rounds = 0, startedAt = 0, lastT = 0;
    function round() { if (++rounds > most) quit(tr("The ad was shown")); }
    function tick() { var t = v.currentTime; if (begun && t + 3 < lastT && Date.now() - startedAt > 1500) round(); lastT = t; }
    var begun = 0, slow = setTimeout(function () { if (!shown && !begun) quit(tr("Yandex did not respond in 12 seconds")); }, 12000), cap = setTimeout(function () { quit(tr("The ad was shown")); }, 75000 * most);
    // Yandex qoidalari: player kamida 320x180, video kamida 2 daqiqa, so'rovlar orasi kamida 30 soniya
    var tall = r.height > r.width, small = tall ? r.width < 180 || r.height < 320 : r.width < 320 || r.height < 180;
    if (small) return finish(false, tr("The player is too small: Yandex needs at least 320×180"));
    if (len && len < 120) return finish(false, tr("The video is shorter than 2 minutes: Yandex shows no ads in such videos"));
    if (Date.now() - askedAt < 30000) return finish(false, tr("Less than 30 seconds since the last request, try again a little later"));
    askedAt = Date.now();
    loadSdk().then(function () { return ya.videoAd.loadModule("AdLoader"); }).then(function (m) {
      var c = { partnerId: y.page, category: y.category, videoContentUrl: location.origin + location.pathname, targetRef: pageUrl(), preferableAdSize: { width: Math.round(r.width), height: Math.round(r.height) } };
      if (len) c.videoContentDuration = Math.round(len);
      if (imp) c.impId = imp;
      return m.AdLoader.create(c);
    }).then(function (loader) { return loader.loadAd(); }).then(function (store) {
      if (over) return;
      counter.hidden = true;                                   // Yandex qoidasi: reklama ustida begona yozuv bo'lmasin
      ctrl = store.createPlaybackController(v, slot);
      ["AdStarted", "AdPodStarted", "AdPodImpression"].forEach(function (e) {
        ctrl.subscribe(e, function () { if (over) return; if (e === "AdStarted") { begun = begun || Date.now(); startedAt = Date.now(); lastT = 0; round(); } else shown = true; if (e === "AdPodStarted") begin(); layer.classList.remove("wait"); });
      });
      v.addEventListener("timeupdate", tick);
      ctrl.subscribe("AdStopped", function () { shown = shown || (begun && Date.now() - begun > 3000); finish(shown, shown ? tr("The ad was shown") : tr("Yandex gave no ad")); });
      now = { toggle: function () { v.paused ? ctrl.resumeAd() : ctrl.pauseAd(); } };
      clearTimeout(slow); slow = setTimeout(function () { if (!shown) quit(tr("The Yandex ad did not load in 10 seconds")); }, 10000);
      ctrl.playAd();
    }).catch(function (e) {
      finish(false, e && e.code === "NO_AD_SECTION" ? tr("Yandex responded, but has no ad for this viewer now") : tr("Yandex gave no ad: {0}", e && (e.code || e.message) || e));
    });
  }

  // ---- VAST ---------------------------------------------------------------------
  function all(n, name) { return Array.prototype.filter.call(n.getElementsByTagName("*"), function (x) { return x.localName === name; }); }
  function kids(n, name) { return Array.prototype.filter.call(n.children, function (x) { return x.localName === name; }); }
  function text(n) { return n ? n.textContent.trim() : ""; }
  function secs(s, total) {
    var m = /^(\d+):(\d\d):(\d\d(?:\.\d+)?)$/.exec(s || "");
    return m ? m[1] * 3600 + m[2] * 60 + +m[3] : /^\d+(\.\d+)?%$/.test(s || "") ? parseFloat(s) / 100 * total : null;
  }
  function macros(url, more) {
    var r = box.getBoundingClientRect(), rnd = String(Math.floor(1e8 + Math.random() * 9e8)), m = {
      CACHEBUSTING: rnd, CACHEBUSTER: rnd, CB: rnd, RANDOM: rnd, RND: rnd, TIMESTAMP: new Date().toISOString(), PAGEURL: pageUrl(), REFERRER: pageUrl(), REFERER: pageUrl(), URL: pageUrl(),
      DOMAIN: pageUrl().split("/")[2] || "", WIDTH: Math.round(r.width), HEIGHT: Math.round(r.height), PLAYERSIZE: Math.round(r.width) + "," + Math.round(r.height),
      DURATION: Math.round(o.duration() || 0), CONTENTPLAYHEAD: stamp(o.video.currentTime), MEDIAPLAYHEAD: stamp(o.video.currentTime), ADPLAYHEAD: stamp(v.currentTime), ASSETURI: v.currentSrc || ""
    }, k;
    for (k in more) m[k] = more[k];
    return url.replace(/(?:\[|%5B)([A-Za-z_]+)(?:\]|%5D)|(?:\{|%7B)([A-Za-z_]+)(?:\}|%7D)/g, function (s, a, b) {
      var key = (a || b).toUpperCase(); return key in m ? encodeURIComponent(m[key]) : s;
    });
  }
  function stamp(t) { t = t || 0; var p = function (n) { return (n < 10 ? "0" : "") + n; }; return p(Math.floor(t / 3600)) + ":" + p(Math.floor(t / 60) % 60) + ":" + p(Math.floor(t % 60)) + ".000"; }
  function secure(u) { return location.protocol === "https:" ? u.replace(/^http:/, "https:").replace(/^\/\//, "https://") : u; }
  function beacon(list, more) {
    (list || []).forEach(function (u) {
      if (!u) return;
      u = secure(macros(u, more));
      // Bir xil reklama ikkinchi marta chiqsa, brauzer o'sha manzildagi rasmni xotiradan oladi va ko'rish hisoblanmay qoladi
      if (sent[u] && window.fetch) return fetch(u, { mode: "no-cors", credentials: "include", cache: "no-store", keepalive: true }).catch(function () {});
      sent[u] = true;
      var i = new Image(); keep.push(i); if (keep.length > 60) keep.shift(); i.src = u;
    });
  }

  // So'rov faqat bir marta yuboriladi. Cookie bilan so'ralsa, ko'p tarmoqlar javobini brauzer to'sadi va qayta so'rashga
  // to'g'ri keladi, tarmoq esa bir kishining ikkinchi so'roviga ko'pincha "reklama yo'q" deydi
  var trail = [];                                              // tekshirish uchun: qaysi server nima dedi
  function get(url) {
    var host = url.split("/")[2], stop = window.AbortController ? new AbortController() : null, t = setTimeout(function () { if (stop) stop.abort(); }, 8000);
    return fetch(url, { credentials: "omit", signal: stop ? stop.signal : undefined }).then(function (r) {
      if (!r.ok) { trail.push(host + ": HTTP " + r.status); throw fail(301, tr("The ad server returned error {0}", r.status)); }
      return r.text();
    }).catch(function (e) {
      if (e.vast) throw e;
      trail.push(tr("{0}: the response could not be read ({1})", host, e.name));
      throw fail(301, e.name === "AbortError" ? tr("The ad server did not respond in 8 seconds") : tr("Could not reach the ad server: the link is wrong, there is an ad blocker (AdBlock), or the network has not allowed your site (CORS)"));
    }).finally(function () { clearTimeout(t); });
  }
  function fail(code, msg) { var e = new Error(msg); e.vast = code; return e; }

  // Havoladan boshlab, o'ramlar (Wrapper) ichidagi haqiqiy reklamagacha boradi va yo'l-yo'lakay hisoblagichlarni yig'adi
  function find(url, depth, up) {
    if (depth > 5) return Promise.reject(fail(302, tr("Too many wrappers")));
    url = secure(macros(url));
    return get(url).then(function (xml) {
      var m = /<VAST[^>]*version="([^"]*)"/i.exec(xml), n = (xml.match(/<Ad[ >]/g) || []).length;
      trail.push(url.split("/")[2] + ": " + (m ? tr("VAST {0}, ", m[1]) : "") + (/<Wrapper/.test(xml) ? tr("redirected to another server") : n ? tr("ads: {0}", n) : tr("no ads")) +
        (/<MediaFile/.test(xml) ? tr(", format: {0}", (xml.match(/<MediaFile[^>]*?type="([^"]*)"/g) || []).map(function (x) { return /type="([^"]*)"/.exec(x)[1]; }).filter(function (x, i, a) { return a.indexOf(x) === i; }).join(", ")) : ""));
      return read(xml, depth, up);
    });
  }
  function read(xml, depth, up) {
    if (!xml.trim()) return Promise.reject(fail(303, tr("No ad right now (empty response)")));
    var doc = new DOMParser().parseFromString(xml.trim(), "text/xml"), root = doc.documentElement;
    if (!root || doc.getElementsByTagName("parsererror").length) return Promise.reject(fail(100, tr("The response is not in VAST format")));
    if (root.localName === "VMAP") {
      var tag = all(root, "AdTagURI")[0], inner = all(root, "VAST")[0];
      if (inner) root = inner; else return tag ? find(text(tag), depth + 1, up) : Promise.reject(fail(303, tr("No ad right now (empty VMAP)")));
    }
    if (root.localName !== "VAST") return Promise.reject(fail(100, tr("The response is not in VAST format")));
    var ads = kids(root, "Ad"), last = fail(303, tr("No ad right now (empty VAST)"));
    if (!ads.length) { beacon(kids(root, "Error").map(text).concat(up.err), { ERRORCODE: 303 }); return Promise.reject(last); }
    return ads.reduce(function (p, ad) {
      return p.catch(function (e) { last = e || last; return one(ad, depth, up).catch(function (e2) { last = e2; throw e2; }); });
    }, Promise.reject(null)).catch(function () { throw last; });
  }
  function one(ad, depth, up) {
    var body = kids(ad, "InLine")[0] || kids(ad, "Wrapper")[0];
    if (!body) return Promise.reject(fail(101, tr("Empty ad")));
    var got = { imp: up.imp.concat(kids(body, "Impression").map(text)), err: up.err.concat(kids(body, "Error").map(text)), clicks: up.clicks.slice(), track: up.track.slice() };
    all(body, "Linear").forEach(function (l) {
      all(l, "Tracking").forEach(function (t) { got.track.push({ event: t.getAttribute("event"), offset: t.getAttribute("offset"), url: text(t) }); });
      all(l, "ClickTracking").forEach(function (c) { got.clicks.push(text(c)); });
    });
    if (body.localName === "Wrapper") return find(text(kids(body, "VASTAdTagURI")[0]), depth + 1, got);
    var lin = all(body, "Linear")[0], files = lin ? all(lin, "MediaFile") : [], vpaid = false, w = box.clientWidth * Math.min(2, window.devicePixelRatio || 1);
    files = files.map(function (f) {
      if (/vpaid/i.test(f.getAttribute("apiFramework") || "") || /javascript/i.test(f.getAttribute("type") || "")) { vpaid = true; return null; }
      var type = f.getAttribute("type") || "video/mp4", ok = v.canPlayType(/mp4$/i.test(type) ? "video/mp4" : type);
      return ok ? { url: secure(text(f)), type: type, w: +f.getAttribute("width") || 0, rate: +f.getAttribute("bitrate") || 0 } : null;
    }).filter(function (f) { return f && /^(https?:)?\/\//.test(f.url); });
    if (!files.length) {
      beacon(got.err, { ERRORCODE: 403 });
      return Promise.reject(fail(403, vpaid ? tr("The ad is VPAID; this player shows only plain video (MP4) ads") : tr("The ad has no suitable video file")));
    }
    // Player o'lchamiga eng yaqini, juda og'iri emas
    files.sort(function (a, b) { return cost(a) - cost(b); });
    function cost(f) { return (f.w && f.w < w * 0.7 ? 2000 + w - f.w : Math.abs((f.w || w) - w)) + Math.max(0, f.rate - 2500); }
    got.files = files; got.skip = lin.getAttribute("skipoffset"); got.click = text(all(lin, "ClickThrough")[0]); got.dur = secs(text(all(lin, "Duration")[0])) || 0;
    return Promise.resolve(got);
  }

  function vast(cb, step) {
    var over = false;
    (step.ad || load()).then(function (ad) { play(ad, 0); }, function (e) { over = true; tell(e); cb(false); });
    function finish(ok, msg) { if (over) return; over = true; report("vast", ok, msg); cb(ok); }

    function play(ad, n) {
      var shown = false, still = 0, last = -1, fired = {}, gone = false, holds = [];
      function listen(e, f) { v.addEventListener(e, f); holds.push([e, f]); }
      function drop() { gone = true; clearInterval(beat); holds.forEach(function (h) { v.removeEventListener(h[0], h[1]); }); }
      function hit(name) { ad.track.forEach(function (t) { if (t.event === name) beacon([t.url]); }); }
      function once(name) { if (!fired[name]) { fired[name] = 1; hit(name); } }
      function quit(ok, code, msg) {
        if (gone) return;
        drop();
        if (!shown && ad.files[n + 1]) { v.pause(); return play(ad, n + 1); }
        if (code) beacon(ad.err, { ERRORCODE: code });
        finish(shown || ok, msg);
      }
      function len() { return v.duration && isFinite(v.duration) ? v.duration : ad.dur; }
      function skipAt() { return ad.skip ? secs(ad.skip, len()) : null; }
      function paint() {
        var d = len(), t = v.currentTime, s = skipAt();
        label.textContent = tr("Ad{0}{1}", which(), d ? (which() ? ", " : " ") + clock(d - t) : "");
        if (s !== null && s < d) {
          skipB.hidden = false; skipB.disabled = t < s;
          skipB.textContent = t < s ? tr("Skip: {0}", Math.ceil(s - t)) : tr("Skip");
        }
      }
      listen("playing", function () {
        layer.classList.remove("wait"); big.hidden = true; label.hidden = sound.hidden = false; paintSound();
        if (!shown) { shown = true; begin(); beacon(ad.imp); once("creativeView"); once("start"); if (v.muted) hit("mute"); } else hit("resume");
        if (ad.click) { link.href = macros(ad.click); link.hidden = false; }
        paint();
      });
      listen("timeupdate", function () {
        var d = len(), t = v.currentTime;
        if (!shown || !d) return;
        if (t >= d * 0.25) once("firstQuartile");
        if (t >= d * 0.5) once("midpoint");
        if (t >= d * 0.75) once("thirdQuartile");
        ad.track.forEach(function (x, i) { if (x.event === "progress" && !fired["p" + i] && t >= (secs(x.offset, d) || 0)) { fired["p" + i] = 1; beacon([x.url]); } });
        paint();
      });
      listen("pause", function () { if (shown && !v.ended && !gone) { hit("pause"); big.hidden = false; } });
      listen("volumechange", function () { if (shown && !!fired.quiet !== v.muted) { fired.quiet = v.muted; hit(v.muted ? "mute" : "unmute"); } });
      listen("ended", function () { once("complete"); quit(true, 0, tr("The ad was shown in full")); });
      listen("error", function () { quit(false, 405, tr("The ad video did not open")); });
      skipB.onclick = function () { hit("skip"); quit(true, 0, tr("The ad was shown and skipped")); };
      link.onclick = function () { beacon(ad.clicks); setTimeout(function () { v.pause(); }, 0); };
      // Reklama qotib qolsa, film kutib turmaydi
      var beat = setInterval(function () {
        if (document.hidden || (shown && v.paused)) { still = 0; return; }
        still = v.currentTime === last ? still + 1 : 0; last = v.currentTime;
        if (still >= (shown ? 12 : 8)) quit(shown, 402, tr("The ad video did not load"));
      }, 1000);
      fired.quiet = v.muted;
      now = { toggle: function () { if (v.paused) { big.hidden = true; v.play().catch(function () { big.hidden = false; }); } else v.pause(); } };
      v.src = ad.files[n].url; start();
    }
  }

  return {
    plan: plan, due: due, run: run, toggle: toggle, mute: function () { if (!sound.hidden) sound.onclick(); }, on: function () { return on; },
    // iPhone ovozli videoni faqat bosilganda ochadi: shu bosishning o'zida reklama elementiga ham ruxsat olinadi
    unlock: function () { if (!on && !v.getAttribute("src")) v.load(); }
  };
};
