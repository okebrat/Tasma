(function () {
  "use strict";
  var CFG = window.CFG, L = CFG.t || {}, $ = function (id) { return document.getElementById(id); };
  // Tarjima: kalit – inglizcha matnning o'zi, {0} o'rniga qiymat qo'yiladi. "::2" bir xil yozilib, boshqa ma'noli matnlarni ajratadi
  function tr(s) {
    var a = arguments;
    return (L[s] || s).replace(/::\d$/, "").replace(/\{(\d)\}/g, function (_, n) { return a[+n + 1]; });
  }
  window.tr = tr;
  var box = $("player"), video = $("video"), seek = $("seek"), vol = $("vol");
  var ICON = {
    play: '<svg viewBox="0 0 24 24"><path d="M7 4.5v15l12.5-7.5z"/></svg>',
    pause: '<svg viewBox="0 0 24 24"><path d="M6 5h4v14H6zM14 5h4v14h-4z"/></svg>',
    on: '<svg viewBox="0 0 24 24"><path d="M3 9.5v5h4l5 4v-13l-5 4z"/><path class="l" d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.6 7.6 0 0 1 0 11"/></svg>',
    off: '<svg viewBox="0 0 24 24"><path d="M3 9.5v5h4l5 4v-13l-5 4z"/><path class="l" d="M16 9.5l5 5M21 9.5l-5 5"/></svg>'
  };
  var touch = matchMedia("(hover: none)").matches;
  var hls = null, cur = 0, info = null, loadedAt = 0, resumeAt = 0, dragging = false, wantPlay = false, idleT, mediaFix = 0, refreshes = 0,
      started = false, shown = -1, fromStart = true, picked = mem("quality"), pinged = 0,
      LIVE = !!CFG.live,                                    // jonli efir: vaqt chizig'i o'rnida "LIVE", orqaga qaytarish yoqilgan bo'lsa (info.back), oxirgi daqiqalar chizig'i
      who = (Math.random().toString(36) + Math.random().toString(36)).replace(/[^a-z0-9]/g, "").slice(1, 15);

  // Boshqa sayt ichida brauzer xotirasi yopiq bo'lishi mumkin
  function mem(key, val) {
    if (CFG.demo || LIVE && key.indexOf("pos:") === 0) return null;                               // paneldagi namuna hech narsani eslab qolmaydi
    try {
      if (val === undefined) return JSON.parse(localStorage.getItem("tasma:" + key));
      localStorage.setItem("tasma:" + key, JSON.stringify(val));
    } catch (e) { return null; }
  }
  function clock(s) {
    s = Math.max(0, Math.floor(s || 0));
    var h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, x = s % 60;
    return (h ? h + ":" + (m < 10 ? "0" : "") : "") + m + ":" + (x < 10 ? "0" : "") + x;
  }
  function epName(it) { return tr("Season {0}, episode {1}", it.season, it.episode); }

  // ---- televizor (tv.js): AirPlay va Chromecast. Uzatilayotganda pastdagi tugmalar televizorni boshqaradi ----
  var lastT = 0, tv = window.TasmaTv ? TasmaTv({
    video: video, btn: $("tv"), time: function () { return spot(); },
    plays: function () { return !!(hls && info); },
    air: function (on) {                                    // AirPlay ulandi yoki uzildi: ijro shu joyidan davom etadi
      var play = !video.paused || wantPlay;
      if (!turning) resumeAt = video.currentTime || lastT || resumeAt;
      if (info && !turning && (on ? hls : !box.classList.contains("fresh"))) start(info.src, play, true);
    },
    start: function (at) { if (ads && ads.on()) return; video.pause(); closeMenu(); box.classList.remove("fresh", "cover"); open(cur, at, true); tvDraw(); },
    stop: function (at) { $("tvbox").hidden = true; box.classList.add("cover"); open(cur, at, false).then(function () { state(); paint(); }); },
    join: function (id, at) {
      var i = -1; CFG.items.forEach(function (x, n) { if (x.id === id) i = n; });
      if (i < 0) return false;
      box.classList.remove("fresh", "cover"); open(i, at, false); tvDraw(); return true;
    },
    fail: function (at) { $("tvbox").hidden = true; resumeAt = at; note(tr("The TV could not open this video. You can continue here.")); },
    changed: function () { tvDraw(); state(); paint(); sound(); drawButtons(); }, ended: over
  }) : { on: function () { return false; }, plain: function () {}, renew: function () {}, look: function () {} };
  function tvDraw() {
    $("tvbox").hidden = !tv.on();
    if (tv.on()) $("tvbox").textContent = "“" + tv.name() + "” " + (tv.busy() ? tr("connecting…") : tr("is showing the video"));
  }

  // ---- reklama (roll.js faqat paneldan yoqilganda yuklanadi) --------------------
  var ads = CFG.roll && window.TasmaRoll ? TasmaRoll({ cfg: CFG.roll, box: box, video: video, icon: ICON, duration: function () { return (CFG.items[cur] || {}).duration || video.duration || 0; },
    test: CFG.test ? function (r) { parent.postMessage({ tasmaRoll: r }, location.origin); } : null }) : null;
  // Shu joyda ko'rsatiladigan reklama bo'lsa, film uning orqasida yuklanib turadi va tugagach o'zi boshlanadi
  function adBreak(at, first) {
    var b = ads && info && !tv.on() && ads.due(at, first);
    if (!b) return false;
    wantPlay = false; closeMenu(); $("list").hidden = true; box.classList.remove("fresh");
    if (video.webkitDisplayingFullscreen && video.webkitExitFullscreen) video.webkitExitFullscreen();   // iPhone'ning to'liq ekranida reklama ko'rinmaydi
    video.pause(); tellPage("adShown", { count: 1, ads: [] });
    ads.run(b, function () { tellPage("adEnd"); if (tv.on()) return tv.again(); wantPlay = true; if (hls && !started) { started = true; hls.startLoad(resumeAt || -1); } var p = video.play(); if (p && p.catch) p.catch(function () {}); wake(); });
    return true;
  }

  // ---- server ishlamay qolsa, boshqasiga o'tish -------------------------------
  var bad = [], trouble = 0, hopping = false, excused = 0, fled = 0;
  function address(i, more, any) {                           // more: shu serverdan boshqasi kerak. any: yaqinda xato bergani ham bo'laveradi
    var it = CFG.items[i], ids;
    bad = bad.filter(function (b) { return Date.now() - b.at < 120000; });
    ids = any ? [] : bad.map(function (b) { return b.id; });
    if (more && ids.indexOf(more) < 0) ids.push(more);
    return "/play/" + (CFG.series ? "s/" + CFG.series : "v/" + it.id) + "/" + it.id + "?w=" + who +
      (ids.length ? "&not=" + ids.join(",") : "") + "&t=" + encodeURIComponent(CFG.token);
  }
  // Zaxiradagi panel serveriga faqat asosiysi rostdan javob bermasa o'tiladi. Xatolarning ko'pi tomoshabinning o'z internetidan bo'ladi:
  // avval o'sha serverdan bo'lak so'rab ko'riladi. Kela boshlasa, o'sha yerda qolinadi. Bir daqiqada yana xato bo'lsa yoki bufer tugayotgan bo'lsa, tekshirib o'tirilmaydi
  function hop(fatal) {
    if (hopping || !info) return;
    hopping = true; bad.push({ id: info.node, at: Date.now() });
    var i = cur, old = info, again = !video.paused || wantPlay;
    fetch(address(i)).then(function (r) { if (!r.ok) throw r; return r.json(); }).then(probe).then(function (d) {
      if (!d.spare || old.spare || !hls || ahead() < 5 || Date.now() - excused < 60000) return d;
      return sample(old.base, 3000, true, true).then(function () { return null; }, function () { return d; });
    }).then(function (d) {
      hopping = false; trouble = 0;
      if (cur !== i || info !== old) return;
      if (!d) {
        excused = Date.now(); bad = bad.filter(function (b) { return b.id !== old.node; });
        if (fatal) hls.startLoad();
        return;
      }
      moved(old, d, tr("the server did not answer"));
      if (d.spare) { stay = Date.now() - fled < 900000 ? Math.min(300, stay * 2) : 30; fled = Date.now(); }     // xato vaqtinchalik edi: tez qaytib ko'riladi
      if (alike(d)) return move(d, true);
      info = d; loadedAt = Date.now(); resumeAt = spot();
      start(d.src, again);
    }).catch(function (e) {                                  // o'z interneti uzilgan bo'lishi mumkin: bufer tugaguncha kutiladi
      hopping = false; trouble = 0; bad.pop();
      if (LIVE && e && e.status === 503) return off(again);
      var t = fatal && hls && lost().track, lose = function () { note(tr("Internet connection lost. Check it and try again.")); };
      if (t) return plain(t, false, lose);
      if (fatal) lose();
    });
  }

  // ---- server yetishtirolmasa, qotmasdan boshqasiga o'tish ----------------------
  // Hamma serverda bo'laklar bir xil. Shuning uchun ijro va bufer tegilmay qoladi, faqat keyingi bo'laklar boshqa serverdan olinadi.
  var bases = [], here = "";
  function abs(u) { return new URL(u, location.href).href; }
  function there(u) {
    for (var k = 0; k < bases.length; k++) if (bases[k] !== here && u.indexOf(bases[k] + "/") === 0) return here + u.slice(bases[k].length);
    return u;
  }
  // Bo'lak 0.3 soniyada kela boshlamasa, xuddi shu bo'lak ikkinchi serverdan ham so'raladi va qaysi biri oldin kelsa, o'sha olinadi.
  // Server bir lahza qotib qolsa ham tomoshabin buni sezmaydi. Zaxira ko'p bo'lsa so'ralmaydi: ortiqcha trafik bo'lmasin
  var HEDGE = 300, helped = 0;
  function hedge(one, load, cfg, ctx, a, b) {
    var alt = info && info.alt && abs(info.alt), rel = ctx.url.indexOf(here + "/") === 0 ? ctx.url.slice(here.length) : "", two = null, c2 = null, done = false, failed = null, timer;
    if (!alt || alt === here || !rel || tv.on()) return load.call(one, ctx, a, b);
    function finish() { done = true; clearTimeout(timer); one.cancel = null; }
    function stop(x) { if (x && x.abortInternal) x.abortInternal(); }
    one.cancel = function () { finish(); if (two) { stop(two); two.destroy(); } };      // hls.js bo'lakni tashlasa, ikkinchi so'rov ham tashlanadi
    function side(mine) {
      var c = {};
      for (var k in b) c[k] = b[k];
      if (mine !== one) c.onProgress = undefined;
      c.onSuccess = function (r, st, cx, nd) {
        if (done) return;
        finish();
        if (mine !== one) {                                  // ikkinchi server yutdi: birinchisi tashlanadi, o'lchovlar ikkinchisinikidan olinadi
          stop(one);
          for (var k in two.stats) if (k !== "loading" && k !== "parsing" && k !== "buffering") one.stats[k] = two.stats[k];
          for (var j in two.stats.loading) one.stats.loading[j] = two.stats.loading[j];
          one.stats.aborted = false;
          helped++;
          setTimeout(function () { two.destroy(); }, 0);
        } else if (two) { stop(two); setTimeout(function () { two.destroy(); }, 0); }
        b.onSuccess(r, one.stats, ctx, nd);
      };
      function fail(kind) {
        return function () {
          if (done) return;
          var other = mine === one ? two : one;
          if (other && failed === null) { failed = mine; return; }            // ikkinchisi hali kelyapti: o'shani kutamiz
          if (!other && mine === one) { finish(); return b[kind].apply(this, arguments); }
          finish();
          if (two && mine === two) { stop(one); one.stats.aborted = false; }
          b[kind].apply(this, [].slice.call(arguments).map(function (x) { return x === two.stats ? one.stats : x === c2 ? ctx : x; }));
        };
      }
      c.onError = fail("onError");
      c.onTimeout = fail("onTimeout");
      return c;
    }
    timer = setTimeout(function () {
      if (done || failed || one.stats.loading.first > 0 || ahead() > 12) return;
      two = new Hls.DefaultConfig.loader(cfg);
      c2 = {};
      for (var k in ctx) c2[k] = ctx[k];
      c2.url = alt + rel;
      two.load(c2, a, side(two));
    }, HEDGE);
    load.call(one, ctx, a, side(one));
  }
  function Detour(cfg) {                                     // hls.js yuklovchisi, manzili hozirgi serverga burilgan
    var one = new Hls.DefaultConfig.loader(cfg), load = one.load, ask = null, left = false, gone = null;
    one.load = function (ctx, a, b) {
      ctx.url = fuller(there(ctx.url));
      var f = ctx.frag, main = f && (f.type === "main" || f.type === "audio") && f.sn !== "initSegment" && !ctx.rangeEnd, key = peers && main ? piece(ctx.url) : "", mine = peers, stats = one.stats;
      if (!key) return f && (f.type === "main" || f.type === "audio") && !ctx.rangeEnd ? hedge(one, load, cfg, ctx, a, b) : load.call(one, ctx, a, b);      // ovoz alohida bo'lsa, u ham kechikmasin
      // Avval boshqa tomoshabinlardan, bo'lmasa odatdagidek serverdan. Tezlik hisobiga bu bo'lak kirmaydi: u server tezligini ko'rsatmaydi
      gone = function () { if (b.onAbort) b.onAbort(stats, ctx, null); };
      ask = mine.take(key); f.peer = true; stats.loading.start = performance.now();
      ask.data.then(function (data) {
        if (left) return;
        var end = performance.now(), took = data.byteLength * 8000 / (hls && hls.bandwidthEstimate || 5e6);
        ask = null; stats.loaded = stats.total = data.byteLength;
        stats.loading.start = end - took; stats.loading.first = end - took * 0.9; stats.loading.end = end;
        b.onSuccess({ url: ctx.url, data: data, code: 200 }, stats, ctx, null);
      }, function () {
        if (left) return;
        ask = null; f.peer = false; stats.loading.start = 0;
        var then = b.onSuccess, more = {};
        for (var k in b) more[k] = b[k];
        more.onSuccess = function (r) { mine.keep(key, r.data); then.apply(this, arguments); };
        load.call(one, ctx, a, more);
      });
    };
    function stats0(name) { one.stats.loading.start = 0; if (name === "abort") { one.stats.aborted = true; gone(); } }
    ["abort", "destroy"].forEach(function (name) {
      var was = one[name];
      one[name] = function () { left = true; if (one.cancel) one.cancel(); if (ask) { ask.stop(); ask = null; stats0(name); } return was.apply(one, arguments); };
    });
    return one;
  }
  // ---- P2P (p2p.js faqat paneldan yoqilganda yuklanadi) ----
  var peers = null;
  function piece(u) { var m = /\/([va]\d+\/\d{5,12}\.(?:ts|m4s))(?:\?|$)/.exec(u); return m && m[1]; }      // filmda 00012.ts, efirda vaqtdan olingan raqam
  function mingle() {                                        // shu filmning davrasiga qo'shiladi, avvalgisidan chiqadi
    var p = info && info.peers, on = p && hls && !tv.on() && window.TasmaPeers && TasmaPeers.able();
    if (peers && (!on || peers.room !== p.room)) { peers.close(); peers = null; }
    if (on && !peers) peers = TasmaPeers({ room: p.room, t: p.t, url: abs(p.url), after: p.after, stun: p.stun, live: !!p.live, share: TasmaPeers.gives, ahead: ahead,
      level: function () { var f = cargo || prior, m = f && piece(f.url); return m ? m.split("/")[0] : ""; },
      at: function () { var f = cargo || prior; return f ? f.sn + (cargo ? 0 : 1) : 0; } });
  }
  // 7.1 nusxasi bor ovoz: 8 kanalli tizim ulangan qurilmada o'sha papkadan olinadi, qolganlarda odatdagi 5.1
  var eight = null;
  function roomy() {
    if (eight === null) try { var A = window.AudioContext || window.webkitAudioContext, x = new A(); eight = x.destination.maxChannelCount >= 8; x.close(); } catch (e) { eight = false; }
    return eight;
  }
  function fuller(u) {
    (info && info.audio || []).forEach(function (a) { if (a.wide && u.indexOf("/" + a.dir + "/") > 0 && roomy()) u = u.replace("/" + a.dir + "/", "/" + a.wide + "/"); });
    return u;
  }
  function settle(d) { here = abs(d.base); if (bases.indexOf(here) < 0) bases.push(here); }
  function alike(d) { var v = function (x) { return x.base.split("/").pop(); }; return hls && !tv.on() && hls.levels && hls.levels.length && v(d) === v(info); }
  function move(d, drop) {
    info = d; loadedAt = Date.now(); settle(d);
    if (orig) orig = d.hevc || orig;
    pace = []; cargo = null;
    if (drop) { hls.stopLoad(); hls.startLoad(); }           // yarmida turgan sekin so'rov tashlanadi, bufer qoladi
  }

  // Bo'laklar tezligi o'lchab boriladi. Tanlangan sifatga yetmay qolsa, boshqa server sinab ko'riladi: u ancha tez bo'lsagina o'tiladi.
  // U ham shunday sekin bo'lsa, gap tomoshabinning internetida: server emas, sifat moslashadi.
  var pace = [], cargo = null, prior = null, tryAt = 0, gap = 0, trying = false, stuck = 0;
  function clocked(ms, bytes) { return bytes * 8000 / Math.max(ms, 1); }
  function speedNow() {
    var v = pace.length ? pace.length / pace.reduce(function (a, b) { return a + 1 / b; }, 0) : 0, s = cargo && !cargo.peer && cargo.stats, ms = s && s.loading && s.loading.start ? performance.now() - s.loading.start : 0;
    if (ms > 2500 && !(s.loading.end > 0)) { var now = clocked(ms, s.loaded || 0); v = v ? Math.min(v, now) : now; }
    else if (!v) return null;
    return { v: v, ms: ms };
  }
  function ahead() {
    var b = video.buffered, t = video.currentTime;
    for (var k = 0; k < b.length; k++) if (b.start(k) <= t + 0.5 && b.end(k) > t) return b.end(k) - t;
    return 0;
  }
  function needed() {                                        // ko'rsatilishi kerak bo'lgan sifatning bitreyti
    if (orig) return orig.avg;
    var L = hls.levels, l = L[hls.autoLevelEnabled ? hls.maxAutoLevel : hls.loadLevel] || L[L.length - 1];
    return l ? l.averageBitrate || l.bitrate : 0;
  }
  function sample(base, ms, anew, brief) {                   // shu serverdan keyingi bo'lakni olib ko'radi: { v: bit/s }. brief: javob bersa bas, trafik ketkazilmaydi
    var part = "v" + info.levels[0].q + "/" + ("0000" + Math.floor(video.currentTime / 6)).slice(-5) + ".ts", f = cargo || prior, list, n;
    if (hls && f && f.url) {
      list = (hls.levels[f.level] || {}).details; list = list ? list.fragments : [];
      n = cargo ? f : list.filter(function (x) { return x.sn === f.sn + 1; })[0] || f;
      for (var k = 0; k < bases.length; k++) if (n.url.indexOf(bases[k] + "/") === 0) part = n.url.slice(bases[k].length + 1);
    }
    var stop = window.AbortController ? new AbortController() : null, t0 = performance.now(), got = 0;
    var done = function () { clearTimeout(timer); return clocked(performance.now() - t0, got); };
    var timer = setTimeout(function () { if (stop) stop.abort(); }, ms);
    var how = anew ? { cache: "no-store" } : {};             // anew: hozirgina olingan bo'lak brauzer keshidan chiqib, tezlikni soxta ko'rsatmasin
    if (stop) how.signal = stop.signal;
    return fetch(abs(base) + "/" + part, how).then(function (r) {
      if (!r.ok) throw r;
      if (!r.body || !r.body.getReader) return r.arrayBuffer().then(function (b) { got = b.byteLength; return done(); });
      var rd = r.body.getReader();
      return (function more() { return rd.read().then(function (x) { if (x.done) return done(); got += x.value.length; if (brief) { if (stop) stop.abort(); return done(); } return more(); }); })();
    }).catch(function (e) { if (got) return done(); throw e; });
  }
  function seekFaster(mine) {
    var i = cur, old = info;
    trying = true; tryAt = Date.now();
    fetch(address(i, old.node) + "&try=" + old.node).then(function (r) { if (!r.ok) throw r; return r.json(); }).then(probe).then(function (d) {
      if (d.node === old.node) throw d;
      // Zaxira server boshqalarga ham kerak: unga faqat farq juda katta bo'lsa o'tiladi
      var gain = d.spare ? 3 : 1.5, both = function (anew, ms) { return Promise.all([sample(d.base, ms, anew), sample(old.base, ms, anew).catch(function () { return 0; })]); };
      return (mine === null ? both(false, 6000) : sample(d.base, 6000).then(function (v) {
        // mine – oldinroq o'lchangan. Shu orada tomoshabinning interneti tiklangan bo'lishi mumkin: hukmdan oldin ikkalasi bir vaqtda o'lchanadi
        return v < Math.min(mine, (speedNow() || { v: mine }).v) * gain || v < 3e5 ? [v, v] : both(true, 4000);
      })).then(function (v) {
        trying = false;
        if (cur !== i || info !== old) return;
        var now = v[1];
        if (v[0] < now * gain || v[0] < 3e5) return later(true);
        if (d.spare) {
          // Bitta o'lchov tasodif bo'lishi mumkin: bufer yetsa, 20 soniyadan keyin yana solishtiriladi va ikkalasida ham farq katta bo'lsagina o'tiladi
          if (ahead() > 8 && Date.now() - sure > 120000) { sure = Date.now(); gap = 20; tryAt = Date.now(); return; }
          sure = 0; stay = Math.min(1200, Math.max(90, stay) * 3);     // yo'li rostdan yomon tomoshabin tez-tez borib kelavermaydi
        }
        moved(old, d, tr("the other one is faster"));
        bad.push({ id: old.node, at: Date.now() });
        if (v[0] > now * 2) fetch(address(i) + "&slow=" + old.node, { keepalive: true }).catch(function () {});   // panel tekshirib ko'rsin. Kichik farq mobil internetda o'zi ham bo'lib turadi
        later(false);
        if (alike(d)) {
          move(d, !!cargo);
          try { hls.bandwidthEstimate = v[0]; } catch (e) {}
        } else { info = d; loadedAt = Date.now(); resumeAt = spot(); start(d.src, !video.paused || wantPlay); }
      });
    }).catch(function () { trying = false; later(true); });
  }
  // Zaxira serverga o'tgan tomoshabin asosiysi tiklangach qaytadi: bufer va ijro tegilmaydi. Pauzada ham qaytaveradi
  var stay = 30, homeAt = 0, spared = null, sure = 0;
  function goHome() {
    if (!info.spare) { spared = null; return false; }
    if (spared !== info.node) { spared = info.node; homeAt = Date.now() + stay * (1 + Math.random()) * 1000; }
    if (Date.now() < homeAt || !hls || !hls.levels || !hls.levels.length || ahead() < (LIVE ? 4 : 12)) return false;
    var i = cur, old = info;
    trying = true; homeAt = Date.now() + stay * (1 + Math.random()) * 1000;
    fetch(address(i, "", true)).then(function (r) { if (!r.ok) throw r; return r.json(); }).then(probe).then(function (d) {
      if (d.spare || !alike(d)) throw d;
      return sample(d.base, 6000).then(function (v) {
        trying = false;
        if (cur !== i || info !== old) return;
        // Eng yuqori sifatga yetsa, qaytiladi. Yetmasa, gap tomoshabinning o'z internetida bo'lishi mumkin: node zaxiradan ancha sekin bo'lmasa bas
        var now = speedNow();
        if (v < needed() * 1.5 && !(now && v >= now.v * 0.6)) { stay = Math.min(1200, stay * 2); return; }
        bad = bad.filter(function (b) { return b.id !== d.node; });
        moved(old, d, tr("back from the spare server"));
        move(d, false); tryAt = Date.now();
      });
    }).catch(function () { trying = false; homeAt = Date.now() + 30000 * (1 + Math.random()); });      // hali yonib ulgurmagan: tezroq qayta so'raladi
    return true;
  }
  function later(same) { gap = same ? Math.min(300, gap ? gap * 2 : 40) : 30; tryAt = Date.now(); }
  // Ehtiyot chorasi: zaxira tugab boryapti, lekin hech narsa so'ralmayapti. Avval yuklash turtib qo'yiladi, bo'lmasa shu joyidan qayta ochiladi
  var alive = 0, nudged = 0;
  function revive(left) {
    var idle = Date.now() - alive;
    if (!alive || idle < (cargo ? 65000 : 9000) || Date.now() - loadedAt < 9000) return;
    if (left > 5 || nudged < alive) { if (nudged < alive) { nudged = Date.now(); hls.startLoad(); } return; }
    if (Date.now() - nudged > 6000) { alive = Date.now(); resumeAt = video.currentTime; again(); }
  }
  setInterval(function () {
    if (!info || !(info.more > 0 || info.spare) || trying || hopping || turning || tv.on() || video.paused && !wantPlay && !info.spare || document.hidden) return;
    if (goHome() || video.paused && !wantPlay || !(info.more > 0)) return;
    var wait = tryAt + gap * 1000 - Date.now(), s, left;
    if (!hls) {                                              // eski iPhone'ning o'z playeri: tezligi bilinmaydi, qotib qolsa solishtiriladi
      stuck = video.readyState < 3 ? stuck + 1 : 0;
      if (stuck >= 4 && wait <= 0) { stuck = 0; seekFaster(null); }
      return;
    }
    s = speedNow(); left = ahead();
    if (!LIVE && left < 20 && started && video.currentTime + left < (video.duration || 0) - 3) revive(left);
    if (!s || !hls.levels || !hls.levels.length || s.v >= needed() * 1.3 || pace.length < 2 && s.ms < 4000) { stuck = 0; return; }
    stuck++;
    // Zaxira ko'p bo'lsa, hamma tomoshabin bir soniyada ko'chib, ikkinchi serverni ham to'ldirib qo'ymasin
    if (wait > 0 && !(left < 8 && wait < gap * 500) || left > 15 && stuck < 2 + Math.floor(Math.random() * 6)) return;
    stuck = 0; seekFaster(s.v);
  }, 1000);

  // ---- manbani yuklash -------------------------------------------------------
  // turning: keyingi qism so'ralgan, lekin videoda hali avvalgisi turibdi. Uning vaqti, xatosi va ijrosi yangi qismga tegishli emas.
  // placed: videodagi vaqt rostdan shu qismniki (ulanayotgan paytda u bir lahza 0 bo'ladi). ready: hls.js ro'yxatni ham, videoni ham ulab bo'ldi
  var turning = false, placed = false, ready = false, requests = 0, asking = false;
  function spot() { return LIVE ? 0 : !turning && video.currentTime || resumeAt; }
  function open(i, at, autoplay) {
    cur = i;
    var it = CFG.items[i];
    if (CFG.demo) return sample0(it);
    $("title").textContent = CFG.title;
    $("sub").textContent = $("sub").title = CFG.series ? epName(it) + (it.title ? " – " + it.title : "") : "";
    halfway(at > 60 && box.classList.contains("fresh"));      // film oldin yarmida qolgan
    $("goon").textContent = tr("Continue {0}", clock(at));
    $("nextbig").hidden = $("leap").hidden = true; leapt = "";
    if (i !== shown) { text.set(null); }
    drawEps();
    hideNote();
    resumeAt = lastT = at;
    if (tv.on() && autoplay) tv.wait(at);
    if (i !== shown) tv.renew();
    coming = null; clearTimeout(askT);
    if (ads && i !== shown) { ads.plan(it.duration || 0); fromStart = true; }
    if (box.classList.contains("fresh") || i !== shown) { $("cover").style.backgroundImage = ""; box.classList.add("cover"); }
    if (i !== shown) turning = true;
    shown = i; asking = true;
    var mine = ++requests;                                    // tez-tez almashtirilsa, faqat oxirgi so'rovning javobi (xatosi ham) hisobga olinadi
    return fetch(address(i)).then(function (r) {
      if (r.status === 403) throw new Error(tr("This page is out of date. Refresh it."));
      if (r.status === 404) throw new Error(tr("This video has been deleted."));
      if (r.status === 451) throw new Error(tr("{0} is not available in your region. If a VPN is on, try turning it off.", CFG.series ? tr("This episode") : tr("This video")));
      if (r.status === 503 && LIVE) return r.json().catch(function () { return {}; }).then(function (d) { throw { off: true, soon: d.soon, why: d }; });
      if (r.status === 503) throw new Error(tr("The server with this video is temporarily down. Try again a little later."));
      if (!r.ok) throw new Error(tr("The server did not respond. Check your internet and try again."));
      return r.json();
    }).then(probe).then(function (d) {
      if (mine !== requests) return;
      asking = false; info = d; loadedAt = Date.now();
      if (box.classList.contains("cover")) $("cover").style.backgroundImage = "url('" + d.poster + "')";
      start(d.src, autoplay);
      applySub(); frame();
      if (autoplay) { adBreak(at, fromStart); fromStart = false; }   // keyingi qism o'zi ochilganda ham avval reklama
      ask();
      drawList();
      if (CFG.series) mem("last:" + CFG.series, it.id);
    }).catch(function (e) {
      if (mine !== requests) return;
      asking = false;
      if (e.off) return off(autoplay, e.soon, e.why);
      note(e instanceof TypeError ? tr("The server did not respond. Check your internet and try again.") : e.message);
    });
  }

  // Efir hozir yo'q: yozuv turadi va har 8-14 soniyada so'raladi, boshlangach o'zi ochiladi. play – tomoshabin ko'rayotgan edi
  var offT, soonT;
  // Efir yo'q. soon: vebinarning boshlanish vaqti – unda qolgan vaqt sanaladi va o'sha lahzada o'zi ochiladi
  function off(play, soon, why) {      // why: server javobi – vebinar tugagan (ended) yoki boshlovchi hali chiqmagan (host)
    if (hls) { hls.destroy(); hls = null; }
    clearTimeout(offT); clearInterval(soonT); turning = false; wantPlay = false; info = null; $("spin").hidden = true;
    var wait = 8000 + Math.random() * 6000;
    if (soon && soon * 1000 > Date.now()) {
      var paint = function () {
        var s = Math.max(0, Math.round(soon - Date.now() / 1000)), d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60), x = s % 60;
        var hms = ("0" + h).slice(-2) + ":" + ("0" + m).slice(-2) + ":" + ("0" + x).slice(-2);
        note(tr("Starts in {0}", d ? tr("{0} d {1}", d, hms) : hms));
      };
      paint(); soonT = setInterval(paint, 1000);
      wait = Math.max(1000, Math.min(60000, soon * 1000 - Date.now() + 500 + Math.random() * 2500));     // hamma bir lahzada so'ramasin; vaqt surilsa, bir daqiqada bilinadi
    } else if (why && why.ended) { note(tr("The webinar is over. Thank you for watching!")); wait = 60000 + Math.random() * 30000; }
    else if (why && why.host) note(tr("The host has not started yet. The broadcast opens here by itself."));
    else if ($("note").hidden) note(tr("The broadcast is off now. It will open here by itself when it starts."));
    $("note").classList.add("quiet");
    offT = setTimeout(function () {
      if (document.hidden && !soon) return off(play);
      fetch(address(cur)).then(function (r) {
        if (r.ok) { clearInterval(soonT); return open(cur, 0, play || !!soon); }      // vebinar vaqti keldi: o'zi boshlanadi (brauzer ruxsat bermasa, katta tugma chiqadi)
        return r.json().catch(function () { return {}; }).then(function (d) { off(play || !!soon, d.soon, d); });
      }, function () { off(play, soon); });
    }, Math.min(wait, 2147483000));
  }
  // Efirning oxirgi nuqtasi va undan qancha orqada ekani. back: orqaga qaytarsa bo'ladigan soniyalar
  function dvr() { return LIVE && info && info.back > 0; }
  function range() {
    var L = hls && hls.levels, d = L && (L[hls.currentLevel] || L[hls.loadLevel] || {}).details, f = d && d.fragments, s = video.seekable, n = s.length;
    var a = f && f.length ? f[0].start : n ? s.start(0) : 0, b = f && f.length ? hls.liveSyncPosition || d.edge - 12 : n ? s.end(n - 1) - 12 : 0;
    return { a: a, b: Math.max(a, b) };
  }
  function lag() { return started || !hls ? Math.max(0, range().b - video.currentTime) : 0; }
  function toEdge() { var r = range(); if (r.b) video.currentTime = r.b; wake(); }
  function paintLive() {
    var r = range(), d = r.b - r.a, t = dragging ? seek.value / 1000 * d : Math.min(d, video.currentTime - r.a), late = dragging ? d - t : lag(), p = d > 0 ? Math.max(0, t / d * 100) : 100;
    var far = !box.classList.contains("fresh") && (late > 10 || video.paused && !wantPlay);
    box.classList.toggle("dvr", !!dvr()); box.classList.toggle("late", far);
    if (!dragging) seek.value = p * 10;
    seek.style.setProperty("--p", p + "%"); seek.style.setProperty("--b", p + "%");
    $("time").textContent = dvr() && late > 10 ? "−" + clock(late) : "";
    seek.setAttribute("aria-valuetext", $("time").textContent || tr("LIVE"));
  }
  var thirst = 0;
  // 24/7 kanalda sarlavha ostida hozir nima ketayotgani va keyingisi. Tomoshabin efirni biroz kechikib ko'radi, shuning uchun vaqt 15 soniya orqaga olinadi
  function paintNow() {
    if (!info || !info.now) return;
    var all = [info.now].concat(info.next || []), t = Date.now() / 1000 - 15, k = 0, n;
    while (k + 1 < all.length && all[k + 1].at <= t) k++;
    n = all[k + 1];
    var d = n && new Date(n.at * 1000), text = tr("Now: {0}", all[k].title) + (n ? " · " + tr("Next at {0}: {1}", ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2), n.title) : "");
    if ($("sub").textContent !== text) $("sub").textContent = $("sub").title = text;
  }
  if (LIVE) setInterval(paintNow, 5000);
  if (LIVE) setInterval(function () {                       // tasvir tugab qoldi: efir uzilganmi yoki internetmi
    if (!info || turning || video.paused && !wantPlay || document.hidden || ads && ads.on() || tv.on() || ahead() > 0.5) { thirst = 0; return; }
    if (++thirst % 8) return;
    if (thirst === 24 && info.more > 0) return hop(false);    // efir bor, bo'laklar esa kelmayapti: server manbasi bilan bog'lana olmayapti
    fetch(address(cur)).then(function (r) { if (r.status === 503) off(true); }).catch(function () {});
  }, 1000);

  function halfway(on) { $("resume").hidden = !on; box.classList.toggle("halfway", on); }      // "Davom etish" chiqsa, kichik oynada katta tugma unga joy beradi
  // Paneldagi namuna: tugmalar, menyular va qismlar haqiqiy, faqat video yo'q
  function sample0(it) {
    var name = function (n, on) { return { name: n, lang: "", on: on, id: n }; };
    info = { levels: [{ q: 1080 }, { q: 720 }, { q: 480 }], audio: [], subs: [], more: 0 };
    demo = demo || [name(tr("Uzbek"), true), name(tr("Russian"), false)];
    $("title").textContent = CFG.title; $("sub").textContent = CFG.series ? epName(it) + (it.title ? " – " + it.title : "") : "";
    resumeAt = it.duration * 0.36; halfway(box.classList.contains("fresh")); $("goon").textContent = tr("Continue {0}", clock(resumeAt)); drawEps(); drawList(); drawButtons(); paint();
    return Promise.resolve();
  }
  var demo = null;

  // ---- video hali asl sifatida: qolgan sifatlar tayyor bo'lgach, tanlovga o'zi qo'shiladi ---------
  var coming = null, askT;
  function ask() {
    clearTimeout(askT);
    if (!info || !info.partial) return;
    var i = cur;
    askT = setTimeout(function () {
      if (document.hidden) return ask();
      fetch(address(i)).then(function (r) { return r.ok ? r.json().then(probe) : null; }).then(function (d) {
        if (cur !== i || coming) return;
        if (!d || d.partial) return ask();
        askT = setTimeout(function () {                      // node'lardagi ro'yxat keshi 10 soniyada yangilanadi
          if (cur !== i) return;
          d.at = Date.now() - 12000; coming = d;
          if (box.classList.contains("fresh")) swap(); else drawButtons();
        }, 12000);
      }).catch(ask);
    }, 15000);
  }
  // Almashtirishda bufer yangilanadi, shuning uchun u tomoshabin sifat tanlaganda yoki video o'zi to'xtab qolganda qilinadi
  function swap(want) {
    info = coming; coming = null; loadedAt = info.at;
    picked = want === undefined ? mem("quality") : want;
    again();
  }
  function again() {                                         // shu joydan, boshqa manba bilan
    if (turning) return;
    var on = !video.paused || wantPlay;
    resumeAt = spot();
    start(info.src, on, !box.classList.contains("fresh"));
  }

  // ---- asl HEVC (H.265) nusxa ------------------------------------------------
  // Qurilma ocha olsa, "Avto" shuni ko'rsatadi; ocholmasa yoki internet yetmasa, hamma joyda ochiladigan H.264 ga o'tadi.
  // HDR faqat HDR ekranda o'zi tanlanadi: oddiy ekranda H.264 nusxaning ranglari to'g'riroq chiqadi.
  var ORIG = "asl", orig = null, broken = false, slow = false, dry = 0, dryAll = 0;
  function probe(d) {
    var h = d.hevc, MS = window.ManagedMediaSource || window.MediaSource || window.WebKitMediaSource;
    if (!h || !(window.Hls && Hls.isSupported() && MS)) return d;                     // eski iPhone'ning o'z playeri: faqat H.264
    var type = 'video/mp4; codecs="' + h.codec + '"', caps = navigator.mediaCapabilities;
    h.ok = MS.isTypeSupported(type);
    if (!h.ok) return d;
    var bright = !h.range || matchMedia("(dynamic-range: high)").matches || matchMedia("(video-dynamic-range: high)").matches;
    h.auto = bright;
    if (!caps || !caps.decodingInfo) return d;
    return Promise.race([
      caps.decodingInfo({ type: "media-source", video: { contentType: type, width: h.w, height: h.h, bitrate: h.avg, framerate: h.fps } }),
      new Promise(function (r) { setTimeout(r, 1500); })
    ]).then(function (r) { if (r) { h.ok = r.supported; h.auto = r.supported && r.smooth && bright; } return d; }, function () { return d; });
  }
  function wantOrig() {
    var h = info && info.hevc;
    return h && h.ok && !broken && !tv.on() && !tv.air && (picked === ORIG || !picked && h.auto && !slow) ? h : null;
  }
  function origName(h) { return named(h.q + "p", h.fps) + (h.range ? " HDR" : " HEVC"); }
  setInterval(function () {                                  // "Avto"da internet HEVC'ga yetmayaptimi?
    if (!orig || picked || video.paused || document.hidden) { dry = 0; return; }
    if (video.readyState > 2) { dry = 0; dryAll = Math.max(0, dryAll - 0.05); return; }
    dry++; dryAll++;
    if ((dry >= 6 || dryAll >= 9) && info.levels.some(function (l) { return l.avg < orig.avg * 0.8; })) { slow = true; again(); }
  }, 1000);

  function start(src, autoplay, load) {
    if (!turning) savePos();                                 // manba almashadi: shu qismning vaqti yo'qolmasin
    turning = placed = false; ready = true;
    if (hls) { hls.destroy(); hls = null; }
    if (!info.peers || tv.on()) mingle();
    if (tv.on()) {                                          // film televizorda: bu yerda yuklanmaydi
      var it = CFG.items[cur], full = function (u) { return new URL(u, location.href).href; };
      wantPlay = false;
      if (autoplay) tv.load({ live: LIVE, id: it.id, url: full(src), at: resumeAt, title: CFG.title, sub: CFG.series ? epName(it) + (it.title ? " – " + it.title : "") : "", poster: full(info.poster), audio: mem("audio"),
        subs: texts().map(function (s) { return { url: s.pics ? null : full(s.url), name: s.name, lang: s.lang, on: s === wantSub() }; }) });
      return drawButtons();
    }
    wantPlay = !!autoplay;
    orig = wantOrig(); dry = dryAll = 0;
    bases = []; settle(info); pace = []; cargo = prior = null;
    if (orig) src = orig.src;
    var go = function () {
      if (wantPlay) { var p = video.play(); if (p && p.catch) p.catch(function () {}); }
    };
    if (!tv.air && window.Hls && Hls.isSupported()) {
      // Tomoshabin "Ko'rish"ni bosmaguncha video yuklanmaydi: trafik tejaladi
      started = !!(autoplay || load);
      var retry = { default: { maxTimeToFirstByteMs: 8000, maxLoadTimeMs: 60000,
        timeoutRetry: { maxNumRetry: 2, retryDelayMs: 0, maxRetryDelayMs: 0 }, errorRetry: { maxNumRetry: 4, retryDelayMs: 1000, maxRetryDelayMs: 6000 } } };
      hls = new Hls({ loader: Detour, fragLoadPolicy: retry, playlistLoadPolicy: retry, manifestLoadPolicy: retry, autoStartLoad: started, capLevelToPlayerSize: true, maxBufferLength: 30, maxMaxBufferLength: 60, backBufferLength: 30,
        liveSyncDurationCount: 3, liveMaxLatencyDurationCount: dvr() ? Infinity : 12, liveDurationInfinity: LIVE, startPosition: resumeAt || -1 });
      // Ijro buyrug'i ikkalasi ham tayyor bo'lgach beriladi. Ro'yxat keshdan tez kelib, video hali ulanmagan bo'lsa, brauzer buyruqni jimgina bekor qiladi
      ready = false;
      var parsed = false, joined = false, once = function () { if (parsed && joined && go) { ready = true; go(); go = null; } };
      hls.on(Hls.Events.MEDIA_ATTACHED, function () { joined = true; once(); });
      hls.on(Hls.Events.MANIFEST_PARSED, function () { applyQuality(); drawButtons(); parsed = true; once(); });
      hls.on(Hls.Events.AUDIO_TRACKS_UPDATED, function () { applyAudio(); drawButtons(); });
      hls.on(Hls.Events.AUDIO_TRACK_SWITCHED, drawButtons);
      hls.on(Hls.Events.LEVEL_SWITCHED, drawButtons);
      hls.on(Hls.Events.LEVEL_LOADED, function (_, x) {            // efir: bo'laklarning yig'indilari ro'yxatning o'zida keladi
        var d = peers && LIVE && x.details, m = d && d.fragments[0] && /#EXT-X-TASMA-SUMS:(\d+:[A-Za-z0-9+\/=]+)/.exec(d.m3u8 || ""), key = m && piece(d.fragments[0].url);
        if (key) peers.sums(key.split("/")[0], m[1]);
      });
      hls.on(Hls.Events.FRAG_BUFFERED, function () { refreshes = trouble = 0; });
      ["FRAG_LOADING", "FRAG_LOADED", "FRAG_BUFFERED"].forEach(function (e) { hls.on(Hls.Events[e], function () { alive = Date.now(); }); });
      hls.on(Hls.Events.FRAG_LOADING, function (_, x) { if (x.frag.type === "main" && x.frag.sn !== "initSegment") cargo = x.frag; });
      hls.on(Hls.Events.FRAG_LOADED, function (_, x) {
        var f = x.frag, s = f.stats;
        if (f.type !== "main" || f.sn === "initSegment") return;
        cargo = null; prior = f;
        if (!f.peer && s && s.total > 60000 && s.loading.end > s.loading.start) { pace.push(clocked(s.loading.end - s.loading.start, s.total)); pace = pace.slice(-3); }
      });
      hls.on(Hls.Events.ERROR, onError);
      hls.loadSource(src);
      hls.attachMedia(video);
      mingle();
    } else if (video.canPlayType("application/vnd.apple.mpegurl")) {
      tv.plain();
      video.src = src;
      video.addEventListener("loadedmetadata", function () {
        if (resumeAt) video.currentTime = resumeAt;
        applyAudio(); drawButtons(); go();
      }, { once: true });
      if (video.audioTracks && video.audioTracks.addEventListener)
        video.audioTracks.addEventListener("addtrack", function () { applyAudio(); drawButtons(); });
    } else {
      note(tr("This browser cannot open the video. Update it or use another browser."));
    }
  }

  // ---- tanlangan ovoz ochilmasa, asosiysiga o'tish -------------------------------
  // Boshqa tildagi ovozning fayli serverda yo'q yoki buzuq bo'lsa ham film to'xtamaydi: avval boshqa server sinaladi, keyin o'sha joydan asosiy ovoz yoqiladi.
  // Tomoshabin tanlagan til eslab qolingan holida turadi: keyingi qismda yana o'sha so'raladi
  var lame = { names: [] }, sayT;
  function lost() {                                          // shu qismda ochilmagan ovozlar
    var id = (CFG.items[cur] || {}).id;
    if (lame.of !== id) lame = { of: id, names: [], tries: 0, track: null, busy: false };
    return lame;
  }
  function dubbed(d) {                                       // xato asosiysidan boshqa ovozniki bo'lsa, o'sha yo'lak
    var sound = d.context && d.context.type === "audioTrack" || d.frag && d.frag.type === "audio" || d.parent === "audio" || d.sourceBufferName === "audio", t = sound && hls && hls.audioTracks[hls.audioTrack];
    return t && !t.default && mainSound() ? t : null;
  }
  function mainSound() { return hls.audioTracks.filter(function (t) { return t.default; })[0]; }
  // Asosiy ovoz ochilishi avval tekshiriladi: u ham javob bermasa, gap ovozda emas (internet uzilgan yoki video almashtirilgan)
  function plain(t, rebuild, or) {
    var l = lost(), one = hls, to = mainSound(), part = to && hls.audioTracks[to.id].url;
    if (l.busy) return;
    l.busy = true;
    Promise.race([fetch(there(part)).then(function (r) { return r.ok; }), new Promise(function (r) { setTimeout(r, 8000); })]).catch(function () { return false; }).then(function (ok) {
      l.busy = false;
      if (hls !== one || lost() !== l) return;
      if (!ok) return or();
      l.names.push(t.name); l.track = null;
      if (rebuild) again();
      else { hls.audioTrack = to.id; hls.startLoad(spot() || -1); }
      var text = tr("The audio “{0}” did not open. “{1}” is on.", t.name, to.name);
      happened(text); say(text);
    });
  }
  function say(text) { $("say").textContent = text; $("say").hidden = false; clearTimeout(sayT); sayT = setTimeout(function () { $("say").hidden = true; }, 8000); }

  function onError(_, d, known) {
    if (turning) return;
    if (d.details === "aborted") return;                     // server almashganda player o'zi tashlagan so'rov: bu server aybi emas
    if (d.fatal && known !== true) happened(tr("Error") + ": " + d.details);
    var code = d.response && d.response.code;
    var down = d.type === Hls.ErrorTypes.NETWORK_ERROR && (!code || code >= 500 || code === 404) && info && info.more > 0;
    var dub = known !== true && dubbed(d), l = lost();
    if (!d.fatal && !(dub && !LIVE && (code === 404 || d.details === "fragParsingError"))) { if (down && ++trouble >= 2) hop(false); return; }
    if (dub && !((code === 403 || code === 410) && refreshes < 3)) {      // filmda fayl yo'q yoki ichi buzuq bo'lsa, qayta so'rash befoyda. Efirda bitta bo'lakning xatosi o'tkinchi
      if (hopping) return;
      if (down && l.tries < 2 && bad.length < 4) { l.tries++; l.track = dub; return hop(true); }
      return plain(dub, d.fatal && d.type !== Hls.ErrorTypes.NETWORK_ERROR, function () { onError(_, d, true); });
    }
    if (orig && d.type !== Hls.ErrorTypes.NETWORK_ERROR) { broken = true; return again(); }   // ocha olaman degan, lekin ocholmadi
    if (down && bad.length < 4) return hop(true);
    if (d.type === Hls.ErrorTypes.NETWORK_ERROR && (code === 403 || code === 410 || code === 404) && refreshes < 3) {
      refreshes++; return refresh(!video.paused);          // havola muddati tugagan yoki video fayli almashtirilgan
    }
    if (d.type === Hls.ErrorTypes.MEDIA_ERROR && mediaFix < 3) {
      mediaFix++; return hls.recoverMediaError();
    }
    note(d.type === Hls.ErrorTypes.NETWORK_ERROR ? tr("Internet connection lost. Check it and try again.")
      : tr("The video did not play. Try again."));
  }
  function refresh(play) { return open(cur, spot(), play); }
  $("live").hidden = !LIVE; $("live").onclick = function () { if (!info) return; toEdge(); if (video.paused) toggle(); };
  box.classList.toggle("live", LIVE);

  // ---- ovoz va sifat ---------------------------------------------------------
  function tracks() {
    if (tv.on()) return tv.tracks();
    if (demo) return demo;
    if (hls) return (hls.audioTracks || []).map(function (t) { return { name: t.name, lang: t.lang, on: t.id === hls.audioTrack, id: t.id }; });
    var out = [], at = video.audioTracks;
    for (var i = 0; at && i < at.length; i++)
      out.push({ name: at[i].label || (info.audio[i] || {}).name || tr("Audio {0}", i + 1), lang: at[i].language, on: at[i].enabled, id: i });
    return out;
  }
  function setTrack(id) {
    if (tv.on()) return tv.track(id);
    if (demo) return demo.forEach(function (t) { t.on = t.id === id; });
    if (hls) { if (hls.audioTrack !== id) hls.audioTrack = id; return; }
    for (var i = 0; i < video.audioTracks.length; i++) video.audioTracks[i].enabled = i === id;
  }
  function applyAudio() {                                   // oldin tanlangan til keyingi videoda ham qoladi
    var asked = /[#&]audio=([^&]+)/.exec(location.hash), want = mem("audio"), list = tracks();
    try { if (asked) want = { name: decodeURIComponent(asked[1]) }; } catch (e) { /* buzuq havola */ }      // paneldagi AI subtitr oynasi: aynan tekshirilayotgan ovoz
    if (!want || list.length < 2) return;
    var hit = list.filter(function (t) { return t.name === want.name; })[0] ||
              list.filter(function (t) { return want.lang && t.lang === want.lang; })[0];
    if (hit && !hit.on && lost().names.indexOf(hit.name) < 0) setTrack(hit.id);
  }
  function label(level) {
    var l = ((info && info.levels) || []).filter(function (x) { return x.w === level.width; })[0];
    return (l ? l.q : level.height) + "p";
  }
  // Kadr tezligi yuqori bo'lsa, u ham yoziladi: 1080p60. Tanlov esa "1080p" deb eslab qolinadi va boshqa videolarga ham mos keladi
  function named(q, fps) { return q + (fps >= 59 ? Math.round(fps) : ""); }          // 50 kadr yozilmaydi, faqat 60 va undan yuqorisi
  function shownAs(name) {
    var d = coming || info || {}, l;
    if (name === ORIG) return d.hevc ? origName(d.hevc) : tr("Auto");
    l = (d.levels || []).filter(function (x) { return x.q + "p" === name; })[0];
    return named(name, l && l.fps);
  }
  function applyQuality() {
    var hit = -1;
    if (orig) return;
    hls.levels.forEach(function (l, i) { if (picked && label(l) === picked) hit = i; });
    if (hit >= 0) hls.nextLevel = hit; else picked = null;
  }

  function level() { return hls && hls.levels && hls.levels[hls.currentLevel < 0 ? hls.loadLevel : hls.currentLevel]; }
  function autoName() { var l = level(); if (orig && !picked) return tr("Auto ({0})", origName(orig)); return tr("Auto{0}", !picked && l ? " (" + shownAs(label(l)) + ")" : ""); }   // qavsda hozirgi sifat

  // Ko'p kanalli ovoz yonida "5.1" yoki "7.1" belgisi turadi
  function surround(name) {
    var a = (info && info.audio || []).filter(function (a) { return a.name === name && a.ch === 6; })[0];
    return !a ? "" : a.wide && hls && !tv.on() && roomy() ? "7.1" : "5.1";
  }
  function voice(b, name, tag) { b.textContent = name; if (tag) b.dataset.tag = tag; else delete b.dataset.tag; }

  // ---- subtitr: tanlov eslab qolinadi, keyingi qismda ham o'sha til yoqiladi ------
  var text = TasmaText({ video: video, out: $("subs"), box: box, view: view }), sub = null;
  function texts() { return info && info.subs || []; }
  function wantSub() {
    var want = mem("subs"), list = texts();
    if (!want) return list.filter(function (s) { return s.default; })[0] || null;
    if (!want.on) return null;
    return list.filter(function (s) { return s.name === want.name; })[0] || list.filter(function (s) { return want.lang && s.lang === want.lang; })[0] || null;
  }
  function applySub() { sub = wantSub(); text.set(sub && sub.url, sub && sub.pics); drawButtons(); }
  function setSub(s) {
    var last = sub || mem("subs") || {};
    mem("subs", s ? { on: true, name: s.name, lang: s.lang } : { on: false, name: last.name, lang: last.lang });
    applySub();
    if (tv.on()) tv.text(texts().indexOf(sub));
  }
  function flipSub() {                                        // C tugmasi: o'chiradi yoki oxirgi tanlangan tilni qaytaradi
    var list = texts(), want = mem("subs") || {};
    if (list.length) setSub(sub ? null : list.filter(function (s) { return s.name === want.name; })[0] || list[0]);
  }

  // Sifat yozuvi va yonidagi rangli belgi: 720p – HD, 1080p – FHD, 1440p – 2K, 2160p – 4K
  function mark(b, text) {
    var q = +(/(\d+)p/.exec(text) || [])[1] || 0, tag = q >= 2160 ? "4K" : q >= 1440 ? "2K" : q >= 1080 ? "FHD" : q >= 720 ? "HD" : "";
    b.textContent = text;
    if (tag) b.dataset.tag = tag; else delete b.dataset.tag;
  }

  function drawButtons() {
    var list = tracks(), on = list.filter(function (t) { return t.on; })[0];
    var full = on && surround(on.name);                       // bitta ovoz bo'lsa ham, 5.1 ekani ko'rinib tursin
    $("aud").hidden = list.length < 2 && !full;
    $("aud").disabled = list.length < 2;
    voice($("aud"), list.length < 2 ? "" : on ? on.name : tr("Audio"), full);
    $("aud").setAttribute("aria-label", tr("Audio language: {0}{1}", on ? on.name : "", full ? tr(", {0} sound", full) : ""));
    $("cc").hidden = !texts().length || !!tv.air;
    $("cc").classList.toggle("on", !!sub);
    $("cc").setAttribute("aria-label", tr("Subtitles: {0}", sub ? sub.name : tr("off")));
    // Sifat bitta bo'lsa ham yozib qo'yiladi, menyusi esa texnik ma'lumot yoqilgan bo'lsagina ochiladi. Eski iPhone'ning o'z playerida (hls.js'siz) bir nechtasidan tanlab bo'lmaydi
    var d = coming || info || {}, one = (d.levels || []).length === 1 && !(d.hevc && d.hevc.ok);
    if (tv.on()) techOff();
    var set = tv.on() ? [] : hls ? hls.levels && hls.levels.length ? choices() : [] : demo ? choices() : one ? [{ name: shownAs(d.levels[0].q + "p") }] : [], many = set.length > 1;
    $("qual").hidden = !set.length; $("qual").disabled = !CFG.tech && !many;
    if (many && menuFor === $("qual")) mark($("menu").querySelector("button"), autoName());         // menyu ochiq turganda sifat almashsa
    if (set.length) {
      mark($("qual"), !many ? set[0].name : picked ? shownAs(picked) : autoName());
      $("qual").setAttribute("aria-label", tr("Quality: {0}", $("qual").textContent));
    }
  }

  var menuFor = null;
  function menu(btn, items, extra) {                         // extra: pastda alohida turadigan yoqish-o'chirishlar
    var m = $("menu");
    if (menuFor === btn) return closeMenu();
    $("list").hidden = true;
    m.textContent = "";
    var rows = document.createElement("div"); rows.className = "rows"; rows.setAttribute("role", "none"); m.appendChild(rows);
    items.forEach(function (it) {
      var b = document.createElement("button");
      b.type = "button"; b.setAttribute("role", "menuitemradio");
      b.setAttribute("aria-checked", String(!!it.on)); if (btn === $("qual")) mark(b, it.name); else voice(b, it.name, btn === $("aud") && surround(it.name));
      b.onclick = function () { it.pick(); closeMenu(); drawButtons(); };
      rows.appendChild(b);
    });
    // Pastki qator ro'yxat bilan birga surilmaydi: telefonda sifatlar menyuga sig'maydi, ostidagi tugma borligini esa hech kim bilmasdi
    var foot = document.createElement("div"); foot.className = extra && extra.length ? "foot" : "foot bare"; foot.setAttribute("role", "none");
    (extra || []).forEach(function (it) {
      var s = document.createElement("button");
      s.type = "button"; s.className = "extra"; s.setAttribute("role", "menuitemcheckbox"); s.setAttribute("aria-checked", String(!!it.on)); s.textContent = it.name;
      s.onclick = function () { it.pick(); closeMenu(); }; foot.appendChild(s);
    });
    var x = document.createElement("button");
    x.type = "button"; x.className = "x"; x.textContent = tr("Close"); x.onclick = closeMenu; foot.appendChild(x); m.appendChild(foot);
    m.classList.toggle("down", $("picks").contains(btn));     // tepadagi tugmaning menyusi uning ostida ochiladi
    m.hidden = false; menuFor = btn; wake();
    (m.querySelector("[aria-checked=true]") || m.querySelector("button")).focus({ preventScroll: true });
  }
  function closeMenu() { $("menu").hidden = true; menuFor = null; }

  $("aud").onclick = function () {
    menu(this, tracks().map(function (t) {
      return { name: t.name, on: t.on, pick: function () { mem("audio", { name: t.name, lang: t.lang }); lame = { names: [] }; setTrack(t.id); } };
    }));
  };
  $("cc").onclick = function () {
    menu(this, [{ name: tr("No subtitles"), on: !sub, pick: function () { setSub(null); } }].concat(texts().map(function (s) {
      return { name: s.name, on: s === sub, pick: function () { setSub(s); } };
    })));
  };
  $("qual").onclick = function () {
    var list = choices();
    menu(this, (list.length > 1 ? [{ id: null, name: autoName() }] : []).concat(list).map(function (x) {
      return { name: x.name, on: list.length < 2 || x.id === (picked || null), pick: function () {
        if (list.length < 2) return;
        picked = x.id; mem("quality", picked);
        if (demo) return;
        if (coming) return swap(picked);
        if (!!wantOrig() !== !!orig) return again();
        if (orig) return;
        hls.nextLevel = -1;
        if (picked) applyQuality();
      } };
    }), CFG.tech ? [{ name: tr("Technical information"), on: !$("tech").hidden, pick: techFlip }] : []);
  };
  // Menyudagi sifatlar, yuqorisidan boshlab: H.264 darajalari va (qurilma ocha olsa) asl HEVC
  function choices() {
    var d = coming || info || {}, h = d.hevc, there = !coming && !orig && hls && hls.levels.map(label);
    var out = (d.levels || []).filter(function (l) { return !there || there.indexOf(l.q + "p") >= 0; })
      .map(function (l) { return { id: l.q + "p", name: named(l.q + "p", l.fps), h: l.q }; });
    if (h && h.ok && !broken) out.push({ id: ORIG, name: origName(h), h: h.q + 0.5 });
    return out.sort(function (a, b) { return b.h - a.h; });
  }

  // ---- texnik ma'lumot: nima, qayerdan va qanday tezlikda kelyapti ------------------------
  var last = null, techT = 0;
  function hostAt(d) { return new URL(d.base, location.href).host; }
  function moved(from, to, why) { last = { from: hostAt(from), to: hostAt(to), why: why, at: Date.now() }; happened(tr("Server change") + ": " + last.from + " → " + last.to); }
  // Tomoshabin shikoyat qilganda sababi tez topilsin: bosilgandan necha soniyada boshlangani va oxirgi hodisalar (qotish, server almashishi, xato)
  var techAsked = 0, techTook = null, techStall = 0, techEvents = [];
  function happened(text) { techEvents.push({ at: Date.now(), text: text }); if (techEvents.length > 5) techEvents.shift(); }
  function rate(b) { return !b ? "–" : b >= 1e6 ? tr("{0} Mbit/s", (b / 1e6).toFixed(1)) : tr("{0} Kbit/s", Math.round(b / 1000)); }
  function techRows() {
    var l = level() || {}, q = video.getVideoPlaybackQuality ? video.getVideoPlaybackQuality() : null, d = info || {}, p = peers && peers.state(), sum = p && p.got + p.servers;
    var a = tracks().filter(function (t) { return t.on; })[0], codec = orig ? d.hevc.codec : l.videoCodec || "", lv = (d.levels || []).filter(function (x) { return x.q + "p" === label(l); })[0] || (d.levels || [])[0] || {};
    return [
      [tr("Frame size"), video.videoWidth ? video.videoWidth + "×" + video.videoHeight + (lv.fps ? ", " + tr("{0} frames/s", Math.round(lv.fps)) : "") : "–"],
      [tr("Codec"), [codec, l.audioCodec].filter(Boolean).join(", ") || "–"],
      [tr("Quality"), tv.on() || !hls ? "–" : picked ? shownAs(picked) : autoName()],
      [tr("Video bitrate"), rate(orig ? orig.avg : l.averageBitrate || l.bitrate || lv.avg)],
      [tr("Audio"), a ? a.name : "–"],
      [tr("Your internet"), hls ? rate(hls.bandwidthEstimate) : "–"],
      [tr("Loaded ahead"), tr("{0} s", Math.round(ahead()))],
      [tr("Dropped frames"), q ? q.droppedVideoFrames + " / " + q.totalVideoFrames : "–"],
      [tr("Server"), d.base ? hostAt(d) + (d.spare ? ", " + tr("spare") : "") : "–"],
      last ? [tr("Server change"), tr("{0} min ago", Math.round((Date.now() - last.at) / 60000)) + ": " + last.from + " → " + last.to + ", " + last.why] : null,
      d.peers ? [tr("From other viewers"), !p || p.ended ? tr("off") : tr("{0}%, connected: {1}", sum ? Math.round(100 * p.got / sum) : 0, p.links)] : null,
      info && info.alt && !LIVE ? [tr("From the second server"), tr("{0} pieces", helped)] : null,
      [tr("Started in"), techTook === null ? "–" : tr("{0} s", techTook.toFixed(1))],
      techEvents.length ? [tr("Recent events"), techEvents.slice().reverse().map(function (e) { var d = new Date(e.at); return ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2) + ":" + ("0" + d.getSeconds()).slice(-2) + " " + e.text; }).join("\n")] : null,
      [tr("Player"), "Tasma" + (hls && Hls.version ? ", hls.js " + Hls.version : "")]
    ].filter(Boolean);
  }
  function techDraw() {
    var box = $("tech").querySelector("dl"); box.textContent = "";
    techRows().forEach(function (r) { ["dt", "dd"].forEach(function (n, i) { var x = document.createElement(n); x.textContent = r[i]; box.appendChild(x); }); });
  }
  function techOff() { clearInterval(techT); $("tech").hidden = true; }
  function techFlip() {
    if (!$("tech").hidden) return techOff();
    $("tech").hidden = false; techDraw(); techT = setInterval(techDraw, 1000);
  }
  $("techx").onclick = techOff;

  // ---- qismlar ---------------------------------------------------------------
  var season = null;
  function drawList() {
    if (!CFG.series) return;
    var all = [];
    CFG.items.forEach(function (x) { if (all.indexOf(x.season) < 0) all.push(x.season); });
    if (season === null) season = CFG.items[cur].season;
    $("seasons").textContent = "";
    if (skin("yon")) return drawTiles(all);
    all.forEach(function (s) {
      var b = document.createElement("button");
      b.type = "button"; b.textContent = tr("Season {0}", s); b.setAttribute("aria-pressed", String(s === season));
      b.onclick = function () { season = s; drawList(); };
      $("seasons").appendChild(b);
    });
    $("items").textContent = "";
    CFG.items.forEach(function (x, i) {
      if (x.season !== season) return;
      var li = document.createElement("li"); li.appendChild(row(x, i)); $("items").appendChild(li);
    });
  }
  function row(x, i) {                                       // ro'yxatdagi bitta qism: rasmi, raqami, nomi va davomiyligi
    var b = make("button", "", "", function () { $("list").hidden = true; jump(i); }), n = make("span", tr("Episode {0}", x.episode));
    if (x.poster) { b.appendChild(picture(x)); }
    if (x.title) { n.appendChild(make("em", x.title)); b.title = x.title; }
    b.setAttribute("aria-current", String(i === cur));
    b.appendChild(n); b.appendChild(make("small", clock(x.duration)));
    return b;
  }
  function picture(x) {                                      // havola eskirgan yoki rasm yo'q bo'lsa, joyi bo'sh qolmaydi
    var m = document.createElement("img"); m.loading = "lazy"; m.alt = ""; m.onerror = function () { m.remove(); }; m.src = x.poster; return m;
  }
  function make(tag, text, cls, click) {
    var b = document.createElement(tag); b.textContent = text; if (cls) b.className = cls;
    if (tag === "button") { b.type = "button"; b.onclick = click; }
    return b;
  }
  // ---- ko'rinishlar: tugmalar hammasida bitta, faqat joylashuvi va qism tanlash usuli har xil ------
  function skin(name) { return box.classList.contains("skin-" + name); }
  function seasons() { var all = []; CFG.items.forEach(function (x) { if (all.indexOf(x.season) < 0) all.push(x.season); }); return all; }
  var tiles = null;
  function middle() {                                        // hozirgi qism qatorning o'rtasida tursin
    var on = tiles && tiles.querySelector("[aria-current=true]"), W = tiles ? tiles.clientWidth : 0, n = tiles ? tiles.childNodes.length : 0;
    // Hammasi sig'sa, qatorga teng yoyiladi. Sig'masa, chetdagisi yarim ko'rinadi: davomi borligi bilinib turadi
    if (W) tiles.style.setProperty("--tile", (n * 42 <= W ? Math.min(64, (W - 4 * (n - 1)) / n) : W / (Math.floor(W / 48 - 0.5) + 0.5) - 4) + "px");
    if (on) tiles.scrollLeft = on.offsetLeft - (tiles.clientWidth - on.offsetWidth) / 2;
  }
  function sideways(s) {                                     // sichqoncha g'ildiragi ham yonga suradi, chetiga yetsa, ro'yxatning o'zi suriladi
    s.addEventListener("wheel", function (e) {
      var to = Math.max(0, Math.min(s.scrollWidth - s.clientWidth, s.scrollLeft + e.deltaY));
      if (!e.deltaX && Math.abs(to - s.scrollLeft) >= 1) { s.scrollLeft = to; e.preventDefault(); }
    }, { passive: false });
  }
  function drawTiles(all) {                                  // "Yon oyna": fasllar ustma-ust, ochilganida qismlar raqam bilan
    $("seasons").appendChild(make("b", tr("Episodes"))); $("items").textContent = "";
    all.forEach(function (s) {
      var li = document.createElement("li"), open_ = s === season, b = make("button", tr("Season {0}", s), "fold", function () { season = open_ ? -1 : s; drawList(); });
      b.setAttribute("aria-expanded", String(open_)); li.appendChild(b);
      if (open_) {
        var grid = document.createElement("div"); grid.className = "tiles";      // bitta qator, sig'magani yonga suriladi
        CFG.items.forEach(function (x, i) {
          if (x.season !== s) return;
          var t = make("button", x.episode, "", function () { $("list").hidden = true; jump(i); });
          t.title = epName(x) + (x.title ? " – " + x.title : ""); t.setAttribute("aria-label", t.title); t.setAttribute("aria-current", String(i === cur)); grid.appendChild(t);
        });
        li.appendChild(grid); sideways(grid); tiles = grid;
      }
      $("items").appendChild(li);
    });
    middle();
  }
  var lane = null;                                           // "Lenta": qaysi fasl ko'rinib turibdi, 0 – fasllar ro'yxati
  function drawStrip() {
    var s = $("strip"), all = seasons(), on;
    s.hidden = !skin("lenta") || $("eps").hidden;
    if (s.hidden) return;
    s.textContent = "";
    if (lane === null) lane = CFG.items[cur].season;
    if (!lane && lane !== CFG.items[cur].season) all.forEach(function (n) {
      var b = make("button", tr("Season {0}", n), "", function () { lane = n; drawStrip(); }); b.setAttribute("aria-current", String(n === CFG.items[cur].season)); s.appendChild(b);
    });
    else {
      var name = s.appendChild(make("button", tr("Season {0}", lane), "back", function () { lane = 0; drawStrip(); }));
      if (all.length > 1) name.setAttribute("aria-label", tr("Season {0}. Choose another season", lane)); else name.disabled = true;      // fasl bitta: yozuvi turadi, tanlash yo'q
      CFG.items.forEach(function (x, i) {
        if (x.season !== lane) return;
        var b = make("button", tr("Episode {0}", x.episode), "", function () { jump(i); }); b.title = x.title || "";
        b.appendChild(make("small", x.title || clock(x.duration))); b.setAttribute("aria-current", String(i === cur)); s.appendChild(b);
      });
    }
    on = s.querySelector("[aria-current=true]");
    // Fasl tugmasi chapda qotib turadi: qatorning boshi yarim yopilgan qism bilan emas, butunidan boshlansin
    var fixed = s.querySelector(".back"), left = fixed ? fixed.offsetWidth + 16 : 10, want = on ? on.offsetLeft - (s.clientWidth - on.offsetWidth) / 2 : 0, to = 0;
    s.style.setProperty("--stay", left + "px");
    s.querySelectorAll("button:not(.back)").forEach(function (b) { if (b.offsetLeft - left <= want) to = b.offsetLeft - left; });
    s.scrollLeft = Math.max(0, to);
  }
  sideways($("strip"));
  $("strip").addEventListener("scroll", wake);
  function drawPicks() {                                     // "Tepada tanlov": fasl, qism va ovoz tepadagi ro'yxatlarda
    var on = skin("tanlov"), it = CFG.items[cur], many = on && !$("eps").hidden;
    if (on) $("picks").appendChild($("aud")); else $("cc").parentNode.insertBefore($("aud"), $("cc"));
    $("pseason").hidden = $("pep").hidden = !many; $("pseason").disabled = seasons().length < 2;
    if (many) { $("pseason").textContent = tr("Season {0}", it.season); $("pep").textContent = tr("Episode {0}", it.episode); }
  }
  function pickEpisode(s) {
    menu($("pep"), CFG.items.map(function (x, i) { return { s: x.season, name: tr("Episode {0}{1}", x.episode, x.title ? ". " + x.title : ""), on: i === cur, pick: function () { jump(i); } }; }).filter(function (x) { return x.s === s; }));
  }
  $("pep").onclick = function () { pickEpisode(CFG.items[cur].season); };
  $("pseason").onclick = function () {
    menu(this, seasons().map(function (s) { return { name: tr("Season {0}", s), on: s === CFG.items[cur].season, pick: function () { setTimeout(function () { pickEpisode(s); }); } }; }));   // fasldan keyin uning qismlari ochiladi
  };
  function jump(i) {
    if (i < 0 || i >= CFG.items.length) return;
    savePos();
    video.pause(); box.classList.remove("fresh");
    season = CFG.items[i].season;
    tellPage("videoChanged", { id: CFG.items[i].id, title: epName(CFG.items[i]) });
    open(i, savedPos(i), true);
  }
  $("eps").hidden = $("epsbig").hidden = !CFG.series || CFG.items.length < 2;
  $("eps").onclick = $("epsbig").onclick = $("other").onclick = function () { closeMenu(); season = CFG.items[cur].season; drawList(); $("list").hidden = !$("list").hidden;
    var on = $("items").querySelector("[aria-current=true]"); if (on && !$("list").hidden) on.scrollIntoView({ block: "center" }); if (!$("list").hidden) middle(); };
  $("listx").onclick = function () { $("list").hidden = true; };
  $("nextbig").onclick = $("next").onclick = $("cnext").onclick = function () { jump(cur + 1); };
  $("prev").onclick = $("cprev").onclick = function () { jump(cur - 1); };
  function drawEps() {                                       // birinchi va oxirgi qismda tegishli tugma xira turadi
    ["prev", "cprev", "next", "cnext"].forEach(function (id, n) {
      var it = CFG.items[cur + (n < 2 ? -1 : 1)], b = $(id);
      b.hidden = $("eps").hidden; b.disabled = !it; b.title = it ? epName(it) : "";
    });
    lane = null; drawStrip(); drawPicks();
    var nx = CFG.items[cur + 1], im = $("nextbig").querySelector("img");
    if (nx && CFG.series) {
      im.hidden = !nx.poster; im.loading = "lazy"; im.onerror = function () { im.hidden = true; }; if (nx.poster) im.src = nx.poster;
      $("nextbig").querySelector("small").textContent = (nx.season === CFG.items[cur].season ? tr("Episode {0}", nx.episode) : epName(nx)) + (nx.title ? " – " + nx.title : "");
    }
  }
  box.classList.toggle("series", !$("eps").hidden);

  // ---- statistika: "shu video hozir ko'rilyapti" belgisi, shaxsiy ma'lumotsiz ------
  function ping() {
    if (!info || video.paused || Date.now() - pinged < 5000) return;
    pinged = Date.now();
    fetch(info.base + "/ping", { cache: "no-store" }).catch(function () {});
  }
  function bye() {
    if (!info || !pinged) return;
    pinged = 0;
    if (navigator.sendBeacon) navigator.sendBeacon(info.base + "/bye");
  }
  setInterval(ping, 20000);
  video.addEventListener("playing", ping);
  video.addEventListener("pause", bye);
  addEventListener("pagehide", bye);

  // ---- qolgan joyidan davom ettirish -----------------------------------------
  function savePos() {
    var t = tv.on() ? tv.time() : video.currentTime, d = tv.on() ? tv.length() : video.duration;
    if (!info || !d || turning || !placed && !tv.on()) return;
    mem("pos:" + CFG.items[cur].id, t > d - 30 || t < 5 ? 0 : Math.floor(t));
  }
  function savedPos(i) { return mem("pos:" + CFG.items[i].id) || 0; }
  setInterval(function () { if (tv.on() ? !tv.paused() : !video.paused) savePos(); }, 5000);
  addEventListener("pagehide", savePos);

  // ---- boshqaruv -------------------------------------------------------------
  function toggle() {
    if (demo) { played = !played && !box.classList.contains("fresh") || box.classList.contains("fresh"); box.classList.remove("fresh"); return state(); }
    if (tv.on()) return tv.toggle();
    if (ads && ads.on()) return ads.toggle();
    if (!info) return;
    if (turning) { if (!asking) refresh(true); return; }      // qism hali ochilmagan: avvalgisi ijro etilib ketmasin
    wantPlay = false;
    if (!video.paused) { stopped = Date.now(); return video.pause(); }
    // Pauzadan keyin orqaga qaytarish yoqilgan bo'lsa, o'sha joyidan, bo'lmasa hozirgi efirdan davom etadi
    if (LIVE && stopped && (!dvr() ? Date.now() - stopped > 8000 : video.currentTime < range().a + 2)) toEdge();
    // Uzoq pauzadan keyin havola eskirgan bo'lsa, avval yangilanadi
    if (Date.now() - loadedAt > info.ttl * 900) { box.classList.remove("fresh"); return refresh(true); }
    box.classList.remove("fresh");
    if (hls && !started) { started = true; hls.startLoad(resumeAt || -1); }
    if (ads) ads.unlock();
    var p = video.play(); if (p && p.catch) p.catch(function () {});
    adBreak(spot(), fromStart); fromStart = false;
  }
  var played = false, stopped = 0;
  function skip(d) { if (demo) return wake(); if (ads && ads.on()) return; if (LIVE) { var r = range(); if (dvr()) video.currentTime = Math.min(Math.max(r.a + 1, video.currentTime + d), r.b); return wake(); } if (tv.on()) return tv.seek(tv.time() + d); video.currentTime = Math.min(Math.max(0, video.currentTime + d), (video.duration || 1) - 0.5); wake(); }
  function mute() { if (ads && ads.on()) return ads.mute(); if (tv.on()) return tv.mute(); video.muted = !video.muted; if (!video.muted && !video.volume) video.volume = 0.5; }
  function full() {
    var el = document.fullscreenElement || document.webkitFullscreenElement;
    if (el) return (document.exitFullscreen || document.webkitExitFullscreen).call(document);
    var f = box.requestFullscreen || box.webkitRequestFullscreen;
    if (f) {
      var p = f.call(box);
      if (p && p.then) p.then(function () { return screen.orientation && screen.orientation.lock && video.videoWidth > video.videoHeight && screen.orientation.lock("landscape"); }).catch(function () {});
    } else if (video.webkitEnterFullscreen) video.webkitEnterFullscreen();   // iPhone
  }
  $("play").onclick = $("big").onclick = $("goon").onclick = toggle;
  $("anew").onclick = function () { resumeAt = lastT = 0.01; mem("pos:" + CFG.items[cur].id, 0); if (video.currentTime) video.currentTime = 0; halfway(false); paint(); toggle(); };
  $("back").onclick = $("cback").onclick = function () { skip(-10); };
  $("fwd").onclick = $("cfwd").onclick = function () { skip(10); };
  $("mute").onclick = mute;
  $("full").onclick = full;
  vol.oninput = function () { if (tv.on()) return tv.volume(+vol.value); video.volume = +vol.value; video.muted = !+vol.value; };

  function paint() {
    if (LIVE) return paintLive();
    var far = tv.on(), d = (far ? tv.length() : video.duration) || CFG.items[cur].duration || 0, t = dragging ? seek.value / 1000 * d : far ? tv.time() : video.currentTime, b = 0;
    if (video.currentTime) lastT = video.currentTime;
    if (!far && (!info || turning || (!video.currentTime && resumeAt))) t = dragging ? t : resumeAt;
    for (var i = 0; !far && i < video.buffered.length; i++)
      if (video.buffered.start(i) <= video.currentTime + 0.5) b = Math.max(b, video.buffered.end(i));
    if (!dragging) seek.value = d ? t / d * 1000 : 0;
    seek.style.setProperty("--p", (d ? t / d * 100 : 0) + "%");
    seek.style.setProperty("--b", (d ? Math.max(b, t) / d * 100 : 0) + "%");
    seek.setAttribute("aria-valuetext", clock(t));
    $("time").textContent = clock(t) + " / " + clock(d);
    var now = far ? t : video.currentTime, end = marks("outro");
    if (CFG.series && cur < CFG.items.length - 1) $("nextbig").hidden = !(d > 120 && now > (end && end[0] > d * 0.6 ? Math.min(end[0], d - 25) : d - 25));
    leap(now);
  }

  // ---- introni o'tkazish --------------------------------------------------------
  // leapt: "" – hali emas, "seen" – tugma chiqqan
  var leapt = "", leapT;
  // Kichik oynada bu tugmalar o'rtadagi "+10" va "keyingi" o'rnida chiqadi, ustma-ust tushmasin
  var watch = new MutationObserver(function () { box.classList.toggle("leaping", !$("leap").hidden || !$("nextbig").hidden); });
  ["leap", "nextbig"].forEach(function (id) { watch.observe($(id), { attributes: true, attributeFilter: ["hidden"] }); });
  function marks(kind) { return info && info.skips && info.skips[kind]; }
  function leap(t) {
    var s = marks("intro"), b = $("leap");
    if (!s || dragging || t < s[0] || t >= s[1] - 2) { b.hidden = true; leapt = ""; return; }
    if (leapt === "seen" || !(tv.on() ? !tv.paused() : !video.paused)) return;
    leapt = "seen"; b.hidden = false;
    b.classList.remove("old"); clearTimeout(leapT); leapT = setTimeout(function () { b.classList.add("old"); }, 8000);
  }
  $("leapgo").onclick = function () {
    var s = marks("intro"); if (!s) return;
    if (tv.on()) tv.seek(s[1]); else video.currentTime = s[1];
    $("leap").hidden = true;
  };
  seek.oninput = function () { dragging = true; paint(); wake(); };
  seek.onchange = function () { dragging = false; if (LIVE) { var r = range(); video.currentTime = seek.value > 990 ? r.b : r.a + 1 + seek.value / 1000 * (r.b - r.a - 1); return paint(); } if (demo) { resumeAt = seek.value / 1000 * CFG.items[cur].duration; return paint(); } if (tv.on()) return tv.seek(seek.value / 1000 * (tv.length() || CFG.items[cur].duration || 0)); resumeAt = 0; if (video.duration) video.currentTime = seek.value / 1000 * video.duration; paint(); };

  function state() {
    var p = tv.on() ? tv.paused() : demo ? !played : video.paused;
    box.classList.toggle("paused", p);
    $("play").innerHTML = p ? ICON.play : ICON.pause;
    $("play").setAttribute("aria-label", p ? tr("Play") : tr("Pause::2"));
    $("big").innerHTML = $("play").innerHTML;             // telefonda o'rtadagi katta tugma ham pauza qiladi
    $("big").setAttribute("aria-label", p ? tr("Play") : tr("Pause::2"));
    wake();
  }
  // Tugma ijro ketayotganini ko'rsatsa, film rostdan yurishi kerak. Yurmay qolsa, avval o'zi turtib ko'radi, bo'lmasa tugma haqiqiy holatga qaytadi
  var still = { t: -1, at: 0, n: 0 };
  function kick() {
    var now = Date.now(), t = video.currentTime, idle, p;
    if (!info || turning || !ready || demo || tv.on() || ads && ads.on() || video.seeking || dragging || video.ended || document.hidden) { still.at = now; return; }
    if (box.classList.contains("paused") !== video.paused && !(wantPlay && now - still.at < 2000)) state();      // manba almashganda "pause" xabari kelmaydi
    if (video.paused ? !wantPlay : t !== still.t) { still = { t: t, at: now, n: 0 }; return; }
    idle = now - still.at;
    if (idle < 2000 || still.n > 2) return;
    if (LIVE && ahead() <= 0.5) return;                    // yangi bo'lak hali yozilmagan
    if (ahead() <= 0.5 && (!hls || !started || cargo || now - alive < 2500)) return;      // internet sekin, bo'lak kelyapti: kutiladi
    still.at = now; still.n++;
    if (hls && ahead() < 0.5) hls.startLoad(t || resumeAt || -1);
    if (still.n === 2 && ahead() > 1) video.currentTime = t + 0.1;
    if (still.n === 3) return again();
    if (!video.paused) video.pause();
    wantPlay = true; p = video.play();
    if (p && p.catch) p.catch(function (e) { if (e && e.name === "NotAllowedError") { wantPlay = false; state(); } });      // brauzer bosishni talab qilyapti
  }
  setInterval(kick, 500);
  function sound() {
    var far = tv.on(), size = far ? tv.level() : video.volume, off = (far ? tv.muted() : video.muted) || !size;
    $("mute").innerHTML = off ? ICON.off : ICON.on;
    $("mute").setAttribute("aria-label", off ? tr("Turn sound on") : tr("Turn sound off"));
    vol.value = off ? 0 : size; vol.style.setProperty("--p", vol.value * 100 + "%"); vol.style.setProperty("--b", "0%");
  }
  ["play", "pause"].forEach(function (e) { video.addEventListener(e, state); });
  ["timeupdate", "progress", "durationchange", "seeking"].forEach(function (e) { video.addEventListener(e, paint); });
  if (ads) video.addEventListener("timeupdate", function () {
    if (!video.paused && !video.seeking && video.duration - video.currentTime > 30) adBreak(video.currentTime);
  });
  video.addEventListener("volumechange", sound);
  video.addEventListener("waiting", function () { $("spin").hidden = false; if (coming && hls && !video.paused && video.currentTime > 1) swap(); });
  ["playing", "seeked"].forEach(function (e) { video.addEventListener(e, function () { placed = !turning; }); });
  ["playing", "canplay", "seeked", "pause"].forEach(function (e) { video.addEventListener(e, function () { $("spin").hidden = true; }); });
  video.addEventListener("canplay", function () { if (wantPlay && video.paused) video.play().catch(function () {}); });
  video.addEventListener("playing", function () { wantPlay = false; hideNote(); box.classList.remove("fresh", "cover"); tv.look(); });
  video.addEventListener("play", function () { if (!techAsked) techAsked = Date.now(); });
  video.addEventListener("playing", function () {
    if (techTook === null && techAsked) techTook = (Date.now() - techAsked) / 1000;
    if (techStall) { var s = (Date.now() - techStall) / 1000; if (s >= 0.5) happened(tr("stalled for {0} s", s.toFixed(1))); techStall = 0; }
  });
  video.addEventListener("waiting", function () { if (techTook !== null && !video.paused && !techStall) techStall = Date.now(); });
  video.addEventListener("seeked", function () { if (!box.classList.contains("fresh")) box.classList.remove("cover"); });
  video.addEventListener("resize", drawButtons);

  // ---- tasvir burchagidagi sayt nomi: ikki daqiqada bir boshqa burchakka o'tadi ----
  // Faylning o'ziga yozilgan qora hoshiya oynadan tashqariga chiqariladi: oynaga hoshiyali kadr emas, tasvirning o'zi moslanadi
  function view() {                                          // video kadri oynaning qayerida turibdi: { x, y, w, h }, px
    var f = info && info.frame || [0, 0, 1, 1], w = video.videoWidth || 16, h = video.videoHeight || 9, W = box.clientWidth, H = box.clientHeight, k = Math.min(W / (w * f[2]), H / (h * f[3]));
    return { x: W / 2 - (f[0] + f[2] / 2) * w * k, y: H / 2 - (f[1] + f[3] / 2) * h * k, w: w * k, h: h * k };
  }
  function frame() {
    var f = info && info.frame, w = video.videoWidth, h = video.videoHeight, W = box.clientWidth, H = box.clientHeight, s, k;
    text.fit();
    if (!f || !w || !W) { video.style.transform = ""; return place(); }
    s = Math.min(W / w, H / h); k = Math.min(W / (w * f[2]), H / (h * f[3]));
    video.style.transform = "translate(" + ((0.5 - f[0] - f[2] / 2) * w * k).toFixed(1) + "px," + ((0.5 - f[1] - f[3] / 2) * h * k).toFixed(1) + "px) scale(" + (k / s).toFixed(4) + ")";
    place();
  }
  addEventListener("resize", frame); ["resize", "loadedmetadata"].forEach(function (e) { video.addEventListener(e, frame); });
  ["fullscreenchange", "webkitfullscreenchange"].forEach(function (e) { document.addEventListener(e, function () {
    box.classList.toggle("fs", !!(document.fullscreenElement || document.webkitFullscreenElement)); setTimeout(frame, 60); }); });
  var stamp = $("mark"), corner = Math.floor(Math.random() * 4);
  function place() {                                         // qora hoshiyada emas, tasvirning o'zida tursin
    if (!stamp) return;
    var f = info && info.frame || [0, 0, 1, 1], W = box.clientWidth, H = box.clientHeight, w = video.videoWidth * f[2], h = video.videoHeight * f[3], k = w ? Math.min(W / w, H / h) : 0, gap = Math.max(8, W * 0.018);
    var x = (k ? (W - w * k) / 2 : 0) + gap + "px", y = (k ? (H - h * k) / 2 : 0) + gap + "px", right = corner % 2, low = corner > 1;
    stamp.style.left = right ? "auto" : x; stamp.style.right = right ? x : "auto";
    stamp.style.top = low ? "auto" : y; stamp.style.bottom = low ? y : "auto";
  }
  if (stamp) {
    setInterval(function () {
      stamp.classList.add("off");
      setTimeout(function () { corner = (corner + 1 + Math.floor(Math.random() * 3)) % 4; place(); stamp.classList.remove("off"); }, 1100);
    }, 120000);
  }
  video.addEventListener("error", function () {
    if (!hls && info && refreshes < 3) { refreshes++; if (info.more > 0) bad.push({ id: info.node, at: Date.now() }); refresh(true); } else if (!hls) note(tr("The video did not play. Try again."));
  });
  function over() {
    mem("pos:" + CFG.items[cur].id, 0);
    if (CFG.series && cur < CFG.items.length - 1 && !(CFG.look && CFG.look.next === false)) jump(cur + 1);
  }
  video.addEventListener("ended", over);

  function wake() {
    box.classList.remove("idle"); clearTimeout(idleT);
    idleT = setTimeout(function () {
      if (!video.paused && $("menu").hidden && $("list").hidden && !dragging) box.classList.add("idle");
    }, 3000);
  }
  // Barmoq tekkanda ham pointermove keladi: u hisobga olinsa, tugmalar chiqib shu zahoti yana yashirinib qolardi
  box.addEventListener("pointermove", function (e) { if (e.pointerType !== "touch") wake(); });
  box.addEventListener("focusin", wake);
  video.addEventListener("click", function () {
    if (!$("menu").hidden || !$("list").hidden) { closeMenu(); $("list").hidden = true; return; }
    if (!touch || box.classList.contains("fresh")) return toggle();
    if (box.classList.contains("idle")) wake(); else { clearTimeout(idleT); if (!video.paused) box.classList.add("idle"); }
  });
  video.addEventListener("dblclick", function (e) {
    if (!touch) return full();
    var x = e.offsetX / video.clientWidth; if (x < 0.35) skip(-10); else if (x > 0.65) skip(10);
  });
  document.addEventListener("keydown", function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    var k = e.key, inBtn = e.target.tagName === "BUTTON", inRange = e.target.type === "range";
    if (k === "Escape") { closeMenu(); $("list").hidden = true; techOff(); }
    else if (k === "i" && CFG.tech && info && !tv.on()) techFlip();
    else if ((k === " " && !inBtn) || k === "k") toggle();
    else if (k === "ArrowLeft" && !inRange) skip(-10);
    else if (k === "ArrowRight" && !inRange) skip(10);
    else if (k === "f") full();
    else if (k === "m") mute();
    else if (k === "c") flipSub();
    else if (k === "s" && !$("leap").hidden && !$("leapgo").hidden) $("leapgo").click();
    else return;
    if (k !== "Escape") e.preventDefault();
  });

  function note(text) { tellPage("error", { code: 100, message: text }); $("spin").hidden = true; $("note").querySelector("p").textContent = text; $("other").hidden = $("eps").hidden; $("note").hidden = false; }
  // ---- Yandex qidiruvi ichida: natijalar sahifasi player holatini shu xabarlardan biladi va o'z tugmalaridan boshqaradi ----
  function tellPage(event, more) {
    if (!CFG.guest) return;
    var m = { event: event, time: video.currentTime || 0 }, k;
    for (k in more) m[k] = more[k];
    try { parent.postMessage(m, "*"); } catch (e) { /* sahifa yopilyapti */ }
  }
  if (CFG.guest) (function () {
    var begun = -1, shown = -1;
    function state() { return { duration: video.duration || CFG.items[cur].duration || 0, muted: video.muted ? 1 : 0, quality: "auto" }; }
    video.addEventListener("playing", function () {
      tellPage(begun === cur ? "resumed" : "started", state()); begun = cur;
      if (shown !== cur) { shown = cur; tellPage("contentImpression"); }
    });
    video.addEventListener("pause", function () { if (!video.ended && !turning) tellPage("paused"); });
    video.addEventListener("ended", function () { tellPage("ended"); });
    video.addEventListener("seeked", function () { tellPage("rewound"); });
    video.addEventListener("timeupdate", function () { tellPage("timeupdate", { duration: video.duration || 0 }); });
    video.addEventListener("volumechange", function () { tellPage("volumechange", { volume: video.volume, muted: video.muted ? 1 : 0 }); });
    addEventListener("message", function (e) {
      var d = e.data || {}, play = d.method === "play";
      if (e.source !== parent || !/^https:\/\/([\w-]+\.)*(ya\.ru|yastatic\.net|yandex\.(ru|com|by|kz|uz))$/.test(e.origin)) return;
      if (play || d.method === "pause") { if (!(ads && ads.on()) && play === video.paused) toggle(); }
      else if (d.method === "seek" && isFinite(d.time)) skip(d.time - video.currentTime);
      else if (d.method === "setVolume" && d.volume >= 0 && d.volume <= 1) video.volume = d.volume;
      else if (d.method === "mute" || d.method === "unmute") video.muted = d.method === "mute";
    });
    tellPage("inited");
  })();
  function hideNote() { $("note").hidden = true; $("note").classList.remove("quiet"); clearTimeout(offT); clearInterval(soonT); }
  $("note").querySelector("button").onclick = function () { mediaFix = refreshes = 0; box.classList.remove("fresh"); refresh(true); };

  // ---- boshlash ---------------------------------------------------------------
  var first = 0;
  if (CFG.series) {
    var last = mem("last:" + CFG.series), st = CFG.start || {}, asked = -1;
    CFG.items.forEach(function (x, i) {
      if (x.id === last) first = i;
      if (asked < 0 && ((st.episode != null && x.episode === st.episode && (st.season == null || x.season === st.season)) ||
          (st.episode == null && st.season != null && x.season === st.season))) asked = i;
    });
    if (asked >= 0) first = asked;
  }
  if (CFG.demo) box.classList.add("demo");
  if (CFG.demo) addEventListener("message", function (e) {   // paneldagi ranglar saqlanmasdan turib shu yerda ko'rinadi
    if (e.origin !== location.origin || !e.data || !e.data.look) return;
    CFG.look = e.data.look; window.dress(CFG.look); closeMenu(); $("list").hidden = true; season = CFG.items[cur].season; drawEps(); drawList(); wake();
  });
  box.classList.add("fresh");
  box.classList.toggle("touch", touch);
  state(); sound();
  open(first, savedPos(first), false).then(paint);
})();
