(function () {
  "use strict";
  var CFG = window.CFG, $ = function (id) { return document.getElementById(id); };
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
      who = (Math.random().toString(36) + Math.random().toString(36)).replace(/[^a-z0-9]/g, "").slice(1, 15);

  // Boshqa sayt ichida brauzer xotirasi yopiq bo'lishi mumkin
  function mem(key, val) {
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
  function epName(it) { return it.season + "-fasl, " + it.episode + "-qism"; }

  // ---- televizor (tv.js): AirPlay va Chromecast. Uzatilayotganda pastdagi tugmalar televizorni boshqaradi ----
  var lastT = 0, tv = window.TasmaTv ? TasmaTv({
    video: video, btn: $("tv"), time: function () { return video.currentTime || resumeAt; },
    plays: function () { return !!(hls && info); },
    air: function (on) {                                    // AirPlay ulandi yoki uzildi: ijro shu joyidan davom etadi
      var play = !video.paused || wantPlay;
      resumeAt = video.currentTime || lastT || resumeAt;
      if (info && (on ? hls : !box.classList.contains("fresh"))) start(info.src, play, true);
    },
    start: function (at) { if (ads && ads.on()) return; video.pause(); closeMenu(); box.classList.remove("fresh", "cover"); open(cur, at, true); tvDraw(); },
    stop: function (at) { $("tvbox").hidden = true; box.classList.add("cover"); open(cur, at, false).then(function () { state(); paint(); }); },
    join: function (id, at) {
      var i = -1; CFG.items.forEach(function (x, n) { if (x.id === id) i = n; });
      if (i < 0) return false;
      box.classList.remove("fresh", "cover"); open(i, at, false); tvDraw(); return true;
    },
    fail: function (at) { $("tvbox").hidden = true; resumeAt = at; note("Televizor bu videoni ocha olmadi. Shu yerda davom ettirish mumkin."); },
    changed: function () { tvDraw(); state(); paint(); sound(); drawButtons(); }, ended: over
  }) : { on: function () { return false; }, plain: function () {}, renew: function () {}, look: function () {} };
  function tvDraw() {
    $("tvbox").hidden = !tv.on();
    if (tv.on()) $("tvbox").textContent = "“" + tv.name() + "” " + (tv.busy() ? "ulanyapti…" : "ekranida ko‘rsatilyapti");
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
    video.pause();
    ads.run(b, function () { if (tv.on()) return tv.again(); wantPlay = true; if (hls && !started) { started = true; hls.startLoad(resumeAt || -1); } var p = video.play(); if (p && p.catch) p.catch(function () {}); wake(); });
    return true;
  }

  // ---- server ishlamay qolsa, boshqasiga o'tish -------------------------------
  var bad = [], trouble = 0, hopping = false;
  function address(i) {
    var it = CFG.items[i];
    bad = bad.filter(function (b) { return Date.now() - b.at < 120000; });
    return "/play/" + (CFG.series ? "s/" + CFG.series : "v/" + it.id) + "/" + it.id + "?w=" + who +
      (bad.length ? "&not=" + bad.map(function (b) { return b.id; }).join(",") : "") + "&t=" + encodeURIComponent(CFG.token);
  }
  function hop(fatal) {
    if (hopping || !info) return;
    hopping = true; bad.push({ id: info.node, at: Date.now() });
    var i = cur, again = !video.paused || wantPlay;
    fetch(address(i)).then(function (r) { if (!r.ok) throw r; return r.json(); }).then(probe).then(function (d) {
      hopping = false; trouble = 0;
      if (cur !== i) return;
      info = d; loadedAt = Date.now(); resumeAt = video.currentTime || resumeAt;
      start(d.src, again);
    }).catch(function () {                                   // o'z interneti uzilgan bo'lishi mumkin: bufer tugaguncha kutiladi
      hopping = false; trouble = 0; bad.pop();
      if (fatal) note("Internet uzildi. Ulanishni tekshirib, qayta urining.");
    });
  }

  // ---- manbani yuklash -------------------------------------------------------
  function open(i, at, autoplay) {
    cur = i;
    var it = CFG.items[i];
    $("title").textContent = CFG.title;
    $("sub").textContent = CFG.series ? epName(it) + (it.title ? " – " + it.title : "") : "";
    $("nextbig").hidden = true;
    drawEps();
    hideNote();
    resumeAt = lastT = at;
    if (tv.on() && autoplay) tv.wait(at);
    if (i !== shown) tv.renew();
    coming = null; clearTimeout(askT);
    if (ads && i !== shown) { ads.plan(it.duration || 0); fromStart = true; }
    if (box.classList.contains("fresh") || i !== shown) { $("cover").style.backgroundImage = ""; box.classList.add("cover"); }
    shown = i;
    return fetch(address(i)).then(function (r) {
      if (r.status === 403) throw new Error("Sahifa eskirdi. Uni yangilang.");
      if (r.status === 404) throw new Error("Bu video o‘chirilgan.");
      if (r.status === 451) throw new Error((CFG.series ? "Bu qism" : "Bu video") + " sizning hududingizda ko‘rsatilmaydi. VPN yoqilgan bo‘lsa, uni o‘chirib ko‘ring.");
      if (r.status === 503) throw new Error("Video turgan server vaqtincha ishlamayapti. Birozdan keyin qayta urining.");
      if (!r.ok) throw new Error("Server javob bermadi. Internetni tekshirib, qayta urining.");
      return r.json();
    }).then(probe).then(function (d) {
      if (cur !== i) return;
      info = d; loadedAt = Date.now();
      if (box.classList.contains("cover")) $("cover").style.backgroundImage = "url('" + d.poster + "')";
      start(d.src, autoplay);
      if (autoplay) { adBreak(at, fromStart); fromStart = false; }   // keyingi qism o'zi ochilganda ham avval reklama
      ask();
      drawList();
      if (CFG.series) mem("last:" + CFG.series, it.id);
    }).catch(function (e) {
      note(e instanceof TypeError ? "Server javob bermadi. Internetni tekshirib, qayta urining." : e.message);
    });
  }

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
    var on = !video.paused || wantPlay;
    resumeAt = video.currentTime || resumeAt;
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
    if (hls) { hls.destroy(); hls = null; }
    if (tv.on()) {                                          // film televizorda: bu yerda yuklanmaydi
      var it = CFG.items[cur], full = function (u) { return new URL(u, location.href).href; };
      wantPlay = false;
      if (autoplay) tv.load({ id: it.id, url: full(src), at: resumeAt, title: CFG.title, sub: CFG.series ? epName(it) + (it.title ? " – " + it.title : "") : "", poster: full(info.poster), audio: mem("audio") });
      return drawButtons();
    }
    wantPlay = !!autoplay;
    orig = wantOrig(); dry = dryAll = 0;
    if (orig) src = orig.src;
    var go = function () {
      if (wantPlay) { var p = video.play(); if (p && p.catch) p.catch(function () {}); }
    };
    if (!tv.air && window.Hls && Hls.isSupported()) {
      // Tomoshabin "Ko'rish"ni bosmaguncha video yuklanmaydi: trafik tejaladi
      started = !!(autoplay || load);
      var retry = { default: { maxTimeToFirstByteMs: 8000, maxLoadTimeMs: 60000,
        timeoutRetry: { maxNumRetry: 2, retryDelayMs: 0, maxRetryDelayMs: 0 }, errorRetry: { maxNumRetry: 4, retryDelayMs: 1000, maxRetryDelayMs: 6000 } } };
      hls = new Hls({ fragLoadPolicy: retry, playlistLoadPolicy: retry, manifestLoadPolicy: retry, autoStartLoad: started, capLevelToPlayerSize: true, maxBufferLength: 30, maxMaxBufferLength: 60, backBufferLength: 30, startPosition: resumeAt || -1 });
      hls.on(Hls.Events.MANIFEST_PARSED, function () { applyQuality(); drawButtons(); go(); });
      hls.on(Hls.Events.AUDIO_TRACKS_UPDATED, function () { applyAudio(); drawButtons(); });
      hls.on(Hls.Events.AUDIO_TRACK_SWITCHED, drawButtons);
      hls.on(Hls.Events.LEVEL_SWITCHED, drawButtons);
      hls.on(Hls.Events.FRAG_BUFFERED, function () { refreshes = trouble = 0; });
      hls.on(Hls.Events.ERROR, onError);
      hls.loadSource(src);
      hls.attachMedia(video);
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
      note("Bu brauzer videoni ocha olmaydi. Uni yangilang yoki boshqa brauzerdan kiring.");
    }
  }

  function onError(_, d) {
    var code = d.response && d.response.code;
    var down = d.type === Hls.ErrorTypes.NETWORK_ERROR && (!code || code >= 500 || code === 404) && info && info.more > 0;
    if (!d.fatal) { if (down && ++trouble >= 2) hop(false); return; }
    if (orig && d.type !== Hls.ErrorTypes.NETWORK_ERROR) { broken = true; return again(); }   // ocha olaman degan, lekin ocholmadi
    if (down && bad.length < 4) return hop(true);
    if (d.type === Hls.ErrorTypes.NETWORK_ERROR && (code === 403 || code === 410 || code === 404) && refreshes < 3) {
      refreshes++; return refresh(!video.paused);          // havola muddati tugagan yoki video fayli almashtirilgan
    }
    if (d.type === Hls.ErrorTypes.MEDIA_ERROR && mediaFix < 3) {
      mediaFix++; return hls.recoverMediaError();
    }
    note(d.type === Hls.ErrorTypes.NETWORK_ERROR ? "Internet uzildi. Ulanishni tekshirib, qayta urining."
      : "Video ijro etilmadi. Qayta urinib ko‘ring.");
  }
  function refresh(play) { return open(cur, video.currentTime || resumeAt, play); }

  // ---- ovoz va sifat ---------------------------------------------------------
  function tracks() {
    if (tv.on()) return tv.tracks();
    if (hls) return (hls.audioTracks || []).map(function (t) { return { name: t.name, lang: t.lang, on: t.id === hls.audioTrack, id: t.id }; });
    var out = [], at = video.audioTracks;
    for (var i = 0; at && i < at.length; i++)
      out.push({ name: at[i].label || (info.audio[i] || {}).name || (i + 1) + "-ovoz", lang: at[i].language, on: at[i].enabled, id: i });
    return out;
  }
  function setTrack(id) {
    if (tv.on()) return tv.track(id);
    if (hls) { if (hls.audioTrack !== id) hls.audioTrack = id; return; }
    for (var i = 0; i < video.audioTracks.length; i++) video.audioTracks[i].enabled = i === id;
  }
  function applyAudio() {                                   // oldin tanlangan til keyingi videoda ham qoladi
    var want = mem("audio"), list = tracks();
    if (!want || list.length < 2) return;
    var hit = list.filter(function (t) { return t.name === want.name; })[0] ||
              list.filter(function (t) { return want.lang && t.lang === want.lang; })[0];
    if (hit && !hit.on) setTrack(hit.id);
  }
  function label(level) {
    var l = ((info && info.levels) || []).filter(function (x) { return x.w === level.width; })[0];
    return (l ? l.q : level.height) + "p";
  }
  // Kadr tezligi yuqori bo'lsa, u ham yoziladi: 1080p60. Tanlov esa "1080p" deb eslab qolinadi va boshqa videolarga ham mos keladi
  function named(q, fps) { return q + (fps >= 59 ? Math.round(fps) : ""); }          // 50 kadr yozilmaydi, faqat 60 va undan yuqorisi
  function shownAs(name) {
    var d = coming || info || {}, l;
    if (name === ORIG) return d.hevc ? origName(d.hevc) : "Avto";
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
  function autoName() { var l = level(); if (orig && !picked) return "Avto (" + origName(orig) + ")"; return "Avto" + (!picked && l ? " (" + shownAs(label(l)) + ")" : ""); }   // qavsda hozirgi sifat

  // Ko'p kanalli ovoz yonida "5.1" belgisi turadi
  function surround(name) { return (info && info.audio || []).some(function (a) { return a.name === name && a.ch === 6; }); }
  function voice(b, name, full) { b.textContent = name; if (full) b.dataset.tag = "5.1"; else delete b.dataset.tag; }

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
    voice($("aud"), list.length < 2 ? "" : on ? on.name : "Ovoz", full);
    $("aud").setAttribute("aria-label", "Ovoz tili: " + (on ? on.name : "") + (full ? ", 5.1 ovoz" : ""));
    var many = !tv.on() && hls && hls.levels && choices().length > 1;
    $("qual").hidden = !many;
    if (many) {
      if (menuFor === $("qual")) mark($("menu").firstChild, autoName());               // menyu ochiq turganda sifat almashsa
      mark($("qual"), picked ? shownAs(picked) : autoName());
      $("qual").setAttribute("aria-label", "Sifat: " + $("qual").textContent);
    }
  }

  var menuFor = null;
  function menu(btn, items) {
    var m = $("menu");
    if (menuFor === btn) return closeMenu();
    $("list").hidden = true;
    m.textContent = "";
    items.forEach(function (it) {
      var b = document.createElement("button");
      b.type = "button"; b.setAttribute("role", "menuitemradio");
      b.setAttribute("aria-checked", String(!!it.on)); if (btn === $("qual")) mark(b, it.name); else voice(b, it.name, surround(it.name));
      b.onclick = function () { it.pick(); closeMenu(); drawButtons(); };
      m.appendChild(b);
    });
    var x = document.createElement("button");
    x.type = "button"; x.className = "x"; x.textContent = "Yopish"; x.onclick = closeMenu; m.appendChild(x);
    m.hidden = false; menuFor = btn; wake();
    (m.querySelector("[aria-checked=true]") || m.firstChild).focus({ preventScroll: true });
  }
  function closeMenu() { $("menu").hidden = true; menuFor = null; }

  $("aud").onclick = function () {
    menu(this, tracks().map(function (t) {
      return { name: t.name, on: t.on, pick: function () { mem("audio", { name: t.name, lang: t.lang }); setTrack(t.id); } };
    }));
  };
  $("qual").onclick = function () {
    menu(this, [{ id: null, name: autoName() }].concat(choices()).map(function (x) {
      return { name: x.name, on: x.id === (picked || null), pick: function () {
        picked = x.id; mem("quality", picked);
        if (coming) return swap(picked);
        if (!!wantOrig() !== !!orig) return again();
        if (orig) return;
        hls.nextLevel = -1;
        if (picked) applyQuality();
      } };
    }));
  };
  // Menyudagi sifatlar, yuqorisidan boshlab: H.264 darajalari va (qurilma ocha olsa) asl HEVC
  function choices() {
    var d = coming || info || {}, h = d.hevc, there = !coming && !orig && hls && hls.levels.map(label);
    var out = (d.levels || []).filter(function (l) { return !there || there.indexOf(l.q + "p") >= 0; })
      .map(function (l) { return { id: l.q + "p", name: named(l.q + "p", l.fps), h: l.q }; });
    if (h && h.ok && !broken) out.push({ id: ORIG, name: origName(h), h: h.q + 0.5 });
    return out.sort(function (a, b) { return b.h - a.h; });
  }

  // ---- qismlar ---------------------------------------------------------------
  var season = null;
  function drawList() {
    if (!CFG.series) return;
    var all = [];
    CFG.items.forEach(function (x) { if (all.indexOf(x.season) < 0) all.push(x.season); });
    if (season === null) season = CFG.items[cur].season;
    $("seasons").textContent = "";
    all.forEach(function (s) {
      var b = document.createElement("button");
      b.type = "button"; b.textContent = s + "-fasl"; b.setAttribute("aria-pressed", String(s === season));
      b.onclick = function () { season = s; drawList(); };
      $("seasons").appendChild(b);
    });
    $("items").textContent = "";
    CFG.items.forEach(function (x, i) {
      if (x.season !== season) return;
      var li = document.createElement("li"), b = document.createElement("button"),
          n = document.createElement("span"), t = document.createElement("small");
      b.type = "button"; n.textContent = x.episode + "-qism" + (x.title ? ". " + x.title : ""); t.textContent = clock(x.duration);
      b.setAttribute("aria-current", String(i === cur));
      b.appendChild(n); b.appendChild(t);
      b.onclick = function () { $("list").hidden = true; jump(i); };
      li.appendChild(b); $("items").appendChild(li);
    });
  }
  function jump(i) {
    if (i < 0 || i >= CFG.items.length) return;
    savePos();
    video.pause(); box.classList.remove("fresh");
    season = CFG.items[i].season;
    open(i, savedPos(i), true);
  }
  $("eps").hidden = $("epsbig").hidden = !CFG.series || CFG.items.length < 2;
  $("eps").onclick = $("epsbig").onclick = $("other").onclick = function () { closeMenu(); season = CFG.items[cur].season; drawList(); $("list").hidden = !$("list").hidden;
    var on = $("items").querySelector("[aria-current=true]"); if (on && !$("list").hidden) on.scrollIntoView({ block: "center" }); };
  $("listx").onclick = function () { $("list").hidden = true; };
  $("nextbig").onclick = $("next").onclick = $("cnext").onclick = function () { jump(cur + 1); };
  $("prev").onclick = $("cprev").onclick = function () { jump(cur - 1); };
  function drawEps() {                                       // birinchi va oxirgi qismda tegishli tugma xira turadi
    ["prev", "cprev", "next", "cnext"].forEach(function (id, n) {
      var it = CFG.items[cur + (n < 2 ? -1 : 1)], b = $(id);
      b.hidden = $("eps").hidden; b.disabled = !it; b.title = it ? epName(it) : "";
    });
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
    if (!info || !d) return;
    mem("pos:" + CFG.items[cur].id, t > d - 30 || t < 5 ? 0 : Math.floor(t));
  }
  function savedPos(i) { return mem("pos:" + CFG.items[i].id) || 0; }
  setInterval(function () { if (tv.on() ? !tv.paused() : !video.paused) savePos(); }, 5000);
  addEventListener("pagehide", savePos);

  // ---- boshqaruv -------------------------------------------------------------
  function toggle() {
    if (tv.on()) return tv.toggle();
    if (ads && ads.on()) return ads.toggle();
    if (!info) return;
    wantPlay = false;
    if (!video.paused) return video.pause();
    // Uzoq pauzadan keyin havola eskirgan bo'lsa, avval yangilanadi
    if (Date.now() - loadedAt > info.ttl * 900) { box.classList.remove("fresh"); return refresh(true); }
    box.classList.remove("fresh");
    if (hls && !started) { started = true; hls.startLoad(resumeAt || -1); }
    if (ads) ads.unlock();
    var p = video.play(); if (p && p.catch) p.catch(function () {});
    adBreak(video.currentTime || resumeAt, fromStart); fromStart = false;
  }
  function skip(d) { if (ads && ads.on()) return; if (tv.on()) return tv.seek(tv.time() + d); video.currentTime = Math.min(Math.max(0, video.currentTime + d), (video.duration || 1) - 0.5); wake(); }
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
  $("play").onclick = $("big").onclick = toggle;
  $("back").onclick = $("cback").onclick = function () { skip(-10); };
  $("fwd").onclick = $("cfwd").onclick = function () { skip(10); };
  $("mute").onclick = mute;
  $("full").onclick = full;
  vol.oninput = function () { if (tv.on()) return tv.volume(+vol.value); video.volume = +vol.value; video.muted = !+vol.value; };

  function paint() {
    var far = tv.on(), d = (far ? tv.length() : video.duration) || CFG.items[cur].duration || 0, t = dragging ? seek.value / 1000 * d : far ? tv.time() : video.currentTime, b = 0;
    if (video.currentTime) lastT = video.currentTime;
    if (!far && (!info || (!video.currentTime && resumeAt))) t = dragging ? t : resumeAt;
    for (var i = 0; !far && i < video.buffered.length; i++)
      if (video.buffered.start(i) <= video.currentTime + 0.5) b = Math.max(b, video.buffered.end(i));
    if (!dragging) seek.value = d ? t / d * 1000 : 0;
    seek.style.setProperty("--p", (d ? t / d * 100 : 0) + "%");
    seek.style.setProperty("--b", (d ? Math.max(b, t) / d * 100 : 0) + "%");
    seek.setAttribute("aria-valuetext", clock(t));
    $("time").textContent = clock(t) + " / " + clock(d);
    if (CFG.series && cur < CFG.items.length - 1) $("nextbig").hidden = !(d > 120 && (far ? t : video.currentTime) > d - 25);
  }
  seek.oninput = function () { dragging = true; paint(); wake(); };
  seek.onchange = function () { dragging = false; if (tv.on()) return tv.seek(seek.value / 1000 * (tv.length() || CFG.items[cur].duration || 0)); resumeAt = 0; if (video.duration) video.currentTime = seek.value / 1000 * video.duration; paint(); };

  function state() {
    var p = tv.on() ? tv.paused() : video.paused;
    box.classList.toggle("paused", p);
    $("play").innerHTML = p ? ICON.play : ICON.pause;
    $("play").setAttribute("aria-label", p ? "Ko‘rish" : "Pauza");
    $("big").innerHTML = $("play").innerHTML;             // telefonda o'rtadagi katta tugma ham pauza qiladi
    $("big").setAttribute("aria-label", p ? "Ko‘rish" : "Pauza");
    wake();
  }
  function sound() {
    var far = tv.on(), size = far ? tv.level() : video.volume, off = (far ? tv.muted() : video.muted) || !size;
    $("mute").innerHTML = off ? ICON.off : ICON.on;
    $("mute").setAttribute("aria-label", off ? "Ovozni yoqish" : "Ovozni o‘chirish");
    vol.value = off ? 0 : size; vol.style.setProperty("--p", vol.value * 100 + "%"); vol.style.setProperty("--b", "0%");
  }
  ["play", "pause"].forEach(function (e) { video.addEventListener(e, state); });
  ["timeupdate", "progress", "durationchange", "seeking"].forEach(function (e) { video.addEventListener(e, paint); });
  if (ads) video.addEventListener("timeupdate", function () {
    if (!video.paused && !video.seeking && video.duration - video.currentTime > 30) adBreak(video.currentTime);
  });
  video.addEventListener("volumechange", sound);
  video.addEventListener("waiting", function () { $("spin").hidden = false; if (coming && hls && !video.paused && video.currentTime > 1) swap(); });
  ["playing", "canplay", "seeked", "pause"].forEach(function (e) { video.addEventListener(e, function () { $("spin").hidden = true; }); });
  video.addEventListener("canplay", function () { if (wantPlay && video.paused) video.play().catch(function () {}); });
  video.addEventListener("playing", function () { wantPlay = false; hideNote(); box.classList.remove("fresh", "cover"); tv.look(); });
  video.addEventListener("seeked", function () { if (!box.classList.contains("fresh")) box.classList.remove("cover"); });
  video.addEventListener("resize", drawButtons);

  // ---- tasvir burchagidagi sayt nomi: ikki daqiqada bir boshqa burchakka o'tadi ----
  var stamp = $("mark"), corner = Math.floor(Math.random() * 4);
  function place() {                                         // qora hoshiyada emas, tasvirning o'zida tursin
    var W = box.clientWidth, H = box.clientHeight, w = video.videoWidth, h = video.videoHeight, k = w ? Math.min(W / w, H / h) : 0, gap = Math.max(8, W * 0.018);
    var x = (k ? (W - w * k) / 2 : 0) + gap + "px", y = (k ? (H - h * k) / 2 : 0) + gap + "px", right = corner % 2, low = corner > 1;
    stamp.style.left = right ? "auto" : x; stamp.style.right = right ? x : "auto";
    stamp.style.top = low ? "auto" : y; stamp.style.bottom = low ? y : "auto";
  }
  if (stamp) {
    place(); addEventListener("resize", place); video.addEventListener("resize", place);
    setInterval(function () {
      stamp.classList.add("off");
      setTimeout(function () { corner = (corner + 1 + Math.floor(Math.random() * 3)) % 4; place(); stamp.classList.remove("off"); }, 1100);
    }, 120000);
  }
  video.addEventListener("error", function () {
    if (!hls && info && refreshes < 3) { refreshes++; if (info.more > 0) bad.push({ id: info.node, at: Date.now() }); refresh(true); } else if (!hls) note("Video ijro etilmadi. Qayta urinib ko‘ring.");
  });
  function over() {
    mem("pos:" + CFG.items[cur].id, 0);
    if (CFG.series && cur < CFG.items.length - 1) jump(cur + 1);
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
    if (k === "Escape") { closeMenu(); $("list").hidden = true; }
    else if ((k === " " && !inBtn) || k === "k") toggle();
    else if (k === "ArrowLeft" && !inRange) skip(-10);
    else if (k === "ArrowRight" && !inRange) skip(10);
    else if (k === "f") full();
    else if (k === "m") mute();
    else return;
    if (k !== "Escape") e.preventDefault();
  });

  function note(text) { $("spin").hidden = true; $("note").querySelector("p").textContent = text; $("other").hidden = $("eps").hidden; $("note").hidden = false; }
  function hideNote() { $("note").hidden = true; }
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
  box.classList.add("fresh");
  box.classList.toggle("touch", touch);
  state(); sound();
  open(first, savedPos(first), false).then(paint);
})();
