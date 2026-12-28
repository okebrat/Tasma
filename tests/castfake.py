"""Chromecast'ning soxta kutubxonasi: e2e.py shu bilan televizorni o'ynaydi. window.__tv – televizorning holati."""
JS = r"""(function () {
  var T = window.__tv = { state: "NOT_CONNECTED", loads: [], calls: [], session: null, fail: false, t: 0 };
  var C = window.chrome = window.chrome || {}, on = {}, ctlOn = [], player = null;
  function cls(names) { return function () { for (var i = 0; i < names.length; i++) this[names[i]] = arguments[i]; }; }
  C.cast = { AutoJoinPolicy: { TAB_AND_ORIGIN_SCOPED: "x" }, Image: cls(["url"]), media: { DEFAULT_MEDIA_RECEIVER_APP_ID: "CC1AD845", StreamType: { BUFFERED: "BUFFERED" },
    HlsSegmentFormat: { TS_AAC: "ts_aac" }, HlsVideoSegmentFormat: { MPEG2_TS: "mpeg2_ts" }, PlayerState: { IDLE: "IDLE", PLAYING: "PLAYING" }, IdleReason: { FINISHED: "FINISHED" }, TrackType: { AUDIO: "AUDIO" },
    MediaInfo: cls(["contentId", "contentType"]), LoadRequest: cls(["media"]), GenericMediaMetadata: cls([]), EditTracksInfoRequest: cls(["activeTrackIds"]) } };
  function change() { ctlOn.forEach(function (f) { f({}); }); }
  function media(q) {
    var ear = null, m = { media: q.media, playerState: "PLAYING", activeTrackIds: [1], getEstimatedTime: function () { return T.t; }, addUpdateListener: function (f) { ear = f; },
      editTracksInfo: function (r, ok) { T.calls.push("ovoz " + r.activeTrackIds); m.activeTrackIds = r.activeTrackIds; ok(); } };
    m.media.tracks = [{ trackId: 1, type: "AUDIO", name: "O‘zbekcha", language: "uz" }, { trackId: 2, type: "AUDIO", name: "Ruscha", language: "ru" }];
    T.end = function () { m.playerState = "IDLE"; m.idleReason = "FINISHED"; player.isMediaLoaded = false; ear(true); };
    return m;
  }
  function Session() { var m = null; return { getCastDevice: function () { return { friendlyName: "Zal televizori" }; }, getMediaSession: function () { return m; },
    loadMedia: function (q) { T.loads.push({ url: q.media.contentId, at: q.currentTime, title: q.media.metadata.title, sub: q.media.metadata.subtitle, video: q.media.hlsVideoSegmentFormat, poster: q.media.metadata.images[0].url });
      if (T.fail) return Promise.reject("xato");
      m = media(q); player.isMediaLoaded = true; player.isPaused = false; player.duration = 300; player.currentTime = T.t = q.currentTime; return Promise.resolve().then(change); } }; }
  function fire(k, s) { (on[k] || []).forEach(function (f) { f(s); }); }
  T.tick = function (t) { player.currentTime = T.t = t; change(); };
  T.stop = function () { T.session = null; player.isMediaLoaded = false; T.state = "NOT_CONNECTED"; fire("cast", {}); fire("ses", { sessionState: "SESSION_ENDED" }); };
  window.cast = { framework: { CastState: { NO_DEVICES_AVAILABLE: "NO", CONNECTED: "CONNECTED" }, SessionState: { SESSION_STARTED: "SESSION_STARTED", SESSION_RESUMED: "SESSION_RESUMED", SESSION_ENDED: "SESSION_ENDED" },
    CastContextEventType: { CAST_STATE_CHANGED: "cast", SESSION_STATE_CHANGED: "ses" }, RemotePlayerEventType: { ANY_CHANGE: "any" },
    RemotePlayer: function () { player = this; this.volumeLevel = 0.6; this.isMuted = false; this.isMediaLoaded = false; },
    RemotePlayerController: function () { return { addEventListener: function (e, f) { ctlOn.push(f); }, playOrPause: function () { player.isPaused = !player.isPaused; T.calls.push("pauza"); change(); }, seek: function () { T.t = player.currentTime; T.calls.push("vaqt " + Math.round(T.t)); },
      muteOrUnmute: function () { player.isMuted = !player.isMuted; T.calls.push("ovozsiz"); change(); }, setVolumeLevel: function () { T.calls.push("balandlik"); } }; },
    CastContext: { getInstance: function () { return { setOptions: function () {}, getCastState: function () { return T.state; }, addEventListener: function (e, f) { (on[e] = on[e] || []).push(f); }, getCurrentSession: function () { return T.session; },
      requestSession: function () { T.session = Session(); T.state = "CONNECTED"; fire("cast", {}); fire("ses", { sessionState: "SESSION_STARTED" }); return Promise.resolve(); }, endCurrentSession: function () { T.stop(); } }; } } } };
  T.state = window.__tvstate || T.state;
  window.__onGCastApiAvailable(true);
})();"""


def fake(ctx):
    # Sinov sayti HTTP'da, Chrome esa bu imkoniyatni faqat HTTPS saytda ochadi
    ctx.add_init_script("window.PresentationRequest = window.PresentationRequest || function () {};")
    ctx.route("https://www.gstatic.com/**", lambda r: r.fulfill(content_type="application/javascript", body=JS))
