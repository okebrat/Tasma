/* Televizorga uzatish: Safari'da AirPlay, Chrome'da Chromecast. Televizor videoni serverdan o'zi oladi, telefon yoki
   kompyuter esa pult bo'lib qoladi. Shu fayl yuklanmasa ham, player odatdagidek ishlayveradi. */
window.TasmaTv = function (o) {
  "use strict";
  var video = o.video, btn = o.btn, safari = !!video.webkitShowPlaybackTargetPicker;
  var SDK = "https://www.gstatic.com/cv/js/sender/v1/cast_sender.js?loadCastFramework=1";
  var ICON = {
    air: '<svg viewBox="0 0 24 24"><path class="l" d="M6 17H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-1"/><path d="M12 14.5l5.5 6.5h-11z"/></svg>',
    cast: '<svg viewBox="0 0 24 24"><path class="l" d="M3 8V6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-5M3 12a8 8 0 0 1 8 8M3 16a4 4 0 0 1 4 4"/><circle cx="3.5" cy="19.5" r="1.5"/></svg>'
  };
  var TEXT = 9000, api = { air: false, on: function () { return active; } };

  // ---- AirPlay ------------------------------------------------------------------
  // hls.js ijro etayotgan videoni televizor ololmaydi. Tugma bosilganda player oddiy HLS manzilga o'tadi (air) va televizor
  // uzilguncha yoki boshqa qism ochilguncha shunda qoladi. Tugma bosilmasa, hech narsa o'zgarmaydi
  api.plain = function () { if (safari) video.disableRemotePlayback = false; };
  api.renew = function () { if (safari && !video.webkitCurrentPlaybackTargetIsWireless) api.air = false; };
  if (safari) {
    btn.innerHTML = ICON.air; btn.hidden = false;
    var phone = /iPhone|iPad|iPod/.test(navigator.userAgent) || navigator.maxTouchPoints > 1;
    var pick = function () { video.webkitShowPlaybackTargetPicker(); };
    btn.onclick = function () {
      if (api.air || !o.plays()) return pick();
      api.air = true; o.air(true);
      if (phone) pick(); else setTimeout(pick, 900);           // Mac'da ro'yxat video ochilgandan keyingina chiqadi
    };
    video.addEventListener("webkitcurrentplaybacktargetiswirelesschanged", function () {
      var now = !!video.webkitCurrentPlaybackTargetIsWireless;
      btn.classList.toggle("on", now);
      if (now === api.air) return;
      api.air = now; o.air(now);
    });
  }

  // ---- Chromecast ---------------------------------------------------------------
  var F, ctx, player, ctl, media = null, active = false, busy = false, asked = false, id = null, last = 0, want = null;
  // Google kutubxonasi faqat film boshlangach va faqat Chrome'da yuklanadi. Tugma yaqin atrofda qurilma topilsagina chiqadi
  api.look = function () {
    if (asked || safari || !window.chrome || !window.PresentationRequest) return;
    asked = true;
    window.__onGCastApiAvailable = function (ok) { if (ok && !ctx) try { setup(); } catch (e) { ctx = null; btn.hidden = true; } };
    var s = document.createElement("script"); s.src = SDK; s.async = true; document.head.appendChild(s);
  };
  function setup() {
    F = cast.framework; ctx = F.CastContext.getInstance();
    ctx.setOptions({ receiverApplicationId: chrome.cast.media.DEFAULT_MEDIA_RECEIVER_APP_ID, autoJoinPolicy: chrome.cast.AutoJoinPolicy.TAB_AND_ORIGIN_SCOPED });
    player = new F.RemotePlayer(); ctl = new F.RemotePlayerController(player);
    btn.innerHTML = ICON.cast;
    btn.onclick = function () { if (ctx.getCurrentSession() && !active) return begin(); var p = ctx.requestSession(); if (p && p.catch) p.catch(function () {}); };
    ctx.addEventListener(F.CastContextEventType.CAST_STATE_CHANGED, show);
    ctx.addEventListener(F.CastContextEventType.SESSION_STATE_CHANGED, function (e) {
      if (e.sessionState === F.SessionState.SESSION_STARTED) begin();
      else if (e.sessionState === F.SessionState.SESSION_RESUMED) join();
      else if (e.sessionState === F.SessionState.SESSION_ENDED) leave();
    });
    ctl.addEventListener(F.RemotePlayerEventType.ANY_CHANGE, function () {
      if (!active) return;
      if (!busy && player.isMediaLoaded && player.currentTime > 0) last = player.currentTime;
      o.changed();
    });
    show();
  }
  function show() {
    var s = ctx.getCastState();
    btn.hidden = s === F.CastState.NO_DEVICES_AVAILABLE; btn.classList.toggle("on", s === F.CastState.CONNECTED);
  }
  function begin() { active = busy = true; last = o.time(); o.start(last); }
  // Sahifa yangilangan, televizorda esa shu film ketyapti: pult qayta ulanadi. Boshqa film bo'lsa, unga tegilmaydi
  function join() {
    var m = ctx.getCurrentSession().getMediaSession(), v = m && m.media && m.media.customData && m.media.customData.tasma;
    if (active || !v) return;
    active = true; busy = false; id = v; last = m.getEstimatedTime ? m.getEstimatedTime() : 0;
    if (!o.join(v, last)) { active = false; id = null; return; }
    watch(m); o.changed();
  }
  function leave() {
    if (!active) return;
    active = busy = false; media = null; id = null;
    o.stop(last);
  }

  // d: { id, url, at, title, sub, poster, audio, subs }
  api.load = function (d) {
    var s = ctx.getCurrentSession(), M = chrome.cast.media, i, g, q;
    if (!s) return leave();
    id = d.id; last = d.at || 0; busy = true; want = d.audio || null; media = null;
    i = new M.MediaInfo(d.url, "application/x-mpegURL");
    i.streamType = d.live ? M.StreamType.LIVE : M.StreamType.BUFFERED; i.customData = { tasma: d.id };
    if (M.HlsSegmentFormat) i.hlsSegmentFormat = M.HlsSegmentFormat.TS_AAC;
    if (M.HlsVideoSegmentFormat) i.hlsVideoSegmentFormat = M.HlsVideoSegmentFormat.MPEG2_TS;
    g = i.metadata = new M.GenericMediaMetadata();
    g.title = d.title; g.subtitle = d.sub || ""; g.images = [new chrome.cast.Image(d.poster)];
    q = new M.LoadRequest(i); q.currentTime = last; q.autoplay = true;
    if (d.subs && d.subs.length) {
      i.tracks = d.subs.map(function (s, n) {
        if (!s.url) return null;                             // rasmli subtitrni televizor ko'rsata olmaydi
        var t = new M.Track(TEXT + n, M.TrackType.TEXT);
        t.trackContentId = s.url; t.trackContentType = "text/vtt"; t.subtype = M.TextTrackType.SUBTITLES; t.name = s.name; t.language = s.lang || "und";
        if (s.on) q.activeTrackIds = [TEXT + n];
        return t;
      }).filter(Boolean);
      i.textTrackStyle = new M.TextTrackStyle();
    }
    s.loadMedia(q).then(function () {
      if (!active || id !== d.id) return;
      busy = false; watch(s.getMediaSession()); o.changed();
    }, function () {
      if (!active || id !== d.id) return;
      active = busy = false; media = null; ctx.endCurrentSession(true);
      o.fail(last);
    });
    o.changed();
  };
  function watch(m) {
    var over = false;
    media = m; if (!m) return;
    m.addUpdateListener(function () {
      if (media !== m || over) return;
      if (m.playerState === chrome.cast.media.PlayerState.IDLE && m.idleReason === chrome.cast.media.IdleReason.FINISHED) { over = true; last = 0; return o.ended(); }
      tune(); o.changed();
    });
    tune();
  }
  // Tomoshabin telefonda tanlagan til televizorda ham yoqiladi
  function tune() {
    var list = api.tracks(), hit;
    if (!want || list.length < 2) return;
    hit = list.filter(function (t) { return t.name === want.name; })[0] || list.filter(function (t) { return want.lang && t.lang && t.lang.slice(0, 2) === want.lang.slice(0, 2); })[0];
    want = null;
    if (hit && !hit.on) api.track(hit.id);
  }
  api.tracks = function () {
    var A = window.chrome && chrome.cast && chrome.cast.media.TrackType.AUDIO, run = media && media.activeTrackIds || [];
    var list = (media && media.media && media.media.tracks || []).filter(function (t) { return t.type === A; });
    var any = list.some(function (t) { return run.indexOf(t.trackId) >= 0; });
    return list.map(function (t, n) { return { id: t.trackId, name: t.name || t.language || tr("Audio {0}", n + 1), lang: t.language, on: any ? run.indexOf(t.trackId) >= 0 : n === 0 }; });
  };
  api.track = function (n) {
    var sound = api.tracks().map(function (t) { return t.id; }), rest = (media.activeTrackIds || []).filter(function (x) { return sound.indexOf(x) < 0; });
    media.editTracksInfo(new chrome.cast.media.EditTracksInfoRequest(rest.concat(n)), function () { o.changed(); }, function () {});
  };

  api.text = function (n) {                                    // televizordagi subtitr: ro'yxatdagi o'rni, -1 – o'chirilgan
    if (!media) return;
    var rest = (media.activeTrackIds || []).filter(function (x) { return x < TEXT; });
    media.editTracksInfo(new chrome.cast.media.EditTracksInfoRequest(n < 0 ? rest : rest.concat(TEXT + n)), function () {}, function () {});
  };

  // ---- pult ---------------------------------------------------------------------
  api.name = function () { var s = ctx && ctx.getCurrentSession(); return s && s.getCastDevice().friendlyName || tr("TV"); };
  api.wait = function (at) { last = at; busy = true; media = null; };   // boshqa qism so'ralyapti: eski vaqt unga yozilmasin
  api.again = function () { begin(); };                      // reklama paytida ulangan edi, u tugadi
  api.busy = function () { return busy; };
  api.time = function () { return last; };
  api.length = function () { return !busy && player.isMediaLoaded && player.duration || 0; };
  api.paused = function () { return !busy && (!player.isMediaLoaded || player.isPaused); };
  api.toggle = function () { if (busy) return; if (!player.isMediaLoaded) { busy = true; return o.start(last); } ctl.playOrPause(); };
  api.seek = function (t) { if (busy || !player.isMediaLoaded) return; last = player.currentTime = Math.max(0, Math.min(t, (player.duration || t + 1) - 1)); ctl.seek(); o.changed(); };
  api.muted = function () { return player.isMuted; };
  api.level = function () { return player.volumeLevel; };
  api.mute = function () { ctl.muteOrUnmute(); };
  api.volume = function (x) { player.volumeLevel = x; ctl.setVolumeLevel(); if (player.isMuted && x) ctl.muteOrUnmute(); };
  return api;
};
