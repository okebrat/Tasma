// Vebinar studiyasi: boshlovchi va mehmonlar LiveKit xonasida. Xonadagilar shu yerda bitta tasvirga yig'iladi,
// ovozlari aralashtiriladi va kanalga oddiy efir bo'lib (WHIP) beriladi: tomoshabinlar, yozib olish va tarmoqlar o'sha efirdan oladi.
(function () {
  "use strict";
  var CFG = window.CFG, R = window.TasmaRoom, tr = R.tr, el = R.el, $ = function (id) { return document.getElementById(id); };
  var LK = window.LivekitClient, room = null, grid = null, canvas = $("frame"), g2 = canvas.getContext("2d"), W = 1280, H = 720;
  var audio = null, dest = null, fed = {}, pc = null, place = "", want = false, since = 0, tries = 0, again = 0, turn = 0;
  var QUIET = 15 * 60 * 1000, GRACE = 120, voice = Date.now(), asking = 0, until = CFG.until || 0;
  function state(text) { $("state").textContent = text || ""; }
  function tell(text) { $("told").textContent = text; $("hello").hidden = false; }
  function two(x) { return (x < 10 ? "0" : "") + x; }
  function hm(t) { var d = new Date(t * 1000); return two(d.getHours()) + ":" + two(d.getMinutes()); }
  function api(d) {
    return fetch("/api/channels/" + CFG.id + "/guests", { method: "POST", headers: { "Content-Type": "application/json", "X-Panel": "1" }, body: JSON.stringify(d) })
      .then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j.error || ""); return j; }); });
  }

  // ---- tasvirni yig'ish ---------------------------------------------------------------
  function fit(v, x, y, w, h) {                                  // kadrni katakka sig'diradi, ortiqchasi qora
    var vw = v.videoWidth, vh = v.videoHeight;
    if (!vw || !vh) return false;
    var s = Math.min(w / vw, h / vh), dw = vw * s, dh = vh * s;
    g2.drawImage(v, x + (w - dw) / 2, y + (h - dh) / 2, dw, dh);
    return true;
  }
  function label(text, x, y, h, talk) {
    g2.font = "600 " + Math.max(14, Math.round(h / 22)) + "px system-ui, sans-serif";
    var w = g2.measureText(text).width + 16, lh = Math.max(22, Math.round(h / 14));
    g2.fillStyle = talk ? "rgba(59,91,219,.85)" : "rgba(0,0,0,.6)"; g2.fillRect(x + 8, y + h - lh - 8, w, lh);
    g2.fillStyle = "#fff"; g2.fillText(text, x + 16, y + h - 8 - lh * 0.3);
  }
  function tile(c, x, y, w, h) {
    g2.fillStyle = "#16181c"; g2.fillRect(x, y, w, h);
    var shown = c.track && c.video.readyState >= 2 && fit(c.video, x, y, w, h);
    if (!shown) {
      g2.fillStyle = "#2b3037"; var r = Math.min(w, h) / 5;
      g2.beginPath(); g2.arc(x + w / 2, y + h / 2, r, 0, 7); g2.fill();
      g2.fillStyle = "#fff"; g2.font = "600 " + Math.round(r) + "px system-ui, sans-serif"; g2.textAlign = "center"; g2.textBaseline = "middle";
      g2.fillText(((c.p.name || c.p.identity || "?").trim()[0] || "?").toUpperCase(), x + w / 2, y + h / 2); g2.textAlign = "start"; g2.textBaseline = "alphabetic";
    }
    if (c.src !== LK.Track.Source.ScreenShare) label(c.p.name || c.p.identity, x, y, h, c.p.isSpeaking);
  }
  function draw() {
    if (!grid) return;
    var cells = grid.cells(), screens = cells.filter(function (c) { return c.src === LK.Track.Source.ScreenShare && c.track; }), cams = cells.filter(function (c) { return c.src !== LK.Track.Source.ScreenShare; });
    g2.fillStyle = "#000"; g2.fillRect(0, 0, W, H);
    var gap = 8;
    if (screens.length) {                                        // ekran katta, kameralar o'ngda ustun bo'lib
      var side = cams.length ? Math.round(W * 0.22) : 0, sw = W - side - (side ? gap : 0);
      tile(screens[0], 0, 0, sw, H);
      var n = Math.min(cams.length, 4), ch = n ? (H - gap * (n - 1)) / n : 0;
      cams.slice(0, n).forEach(function (c, i) { tile(c, sw + gap, i * (ch + gap), side, ch); });
      return;
    }
    var k = Math.max(1, Math.min(cams.length, 9)), cols = Math.ceil(Math.sqrt(k)), rows = Math.ceil(k / cols);
    var cw = (W - gap * (cols - 1)) / cols, rh = (H - gap * (rows - 1)) / rows;
    cams.slice(0, 9).forEach(function (c, i) {
      var r = Math.floor(i / cols), inRow = r === rows - 1 ? k - r * cols : cols, off = (W - inRow * cw - (inRow - 1) * gap) / 2;   // oxirgi qator o'rtada
      tile(c, off + (i - r * cols) * (cw + gap), r * (rh + gap), cw, rh);
    });
  }
  // Fon varag'ida brauzer taymerlarni sekinlashtiradi: kadrlar alohida ishchidan (Worker) keladigan signal bilan chiziladi
  (function () {
    try {
      var w = new Worker(URL.createObjectURL(new Blob(["setInterval(function(){postMessage(0)},33)"], { type: "text/javascript" })));
      w.onmessage = draw;
    } catch (e) { setInterval(draw, 33); }
  })();

  // ---- ovozlarni aralashtirish --------------------------------------------------------
  function mix() {
    if (!audio || !room) return;
    var want_ = {};
    var me = room.localParticipant.getTrackPublication(LK.Track.Source.Microphone);
    var all = [me && me.track && !me.isMuted ? me.track : null];
    room.remoteParticipants.forEach(function (p) { var pub = p.getTrackPublication(LK.Track.Source.Microphone); if (pub && pub.track) all.push(pub.track); });
    all.forEach(function (t) {
      if (!t || !t.mediaStreamTrack) return;
      var id = t.mediaStreamTrack.id;
      want_[id] = true;
      if (!fed[id]) { var s = audio.createMediaStreamSource(new MediaStream([t.mediaStreamTrack])); s.connect(dest); fed[id] = s; }
    });
    Object.keys(fed).forEach(function (id) { if (!want_[id]) { fed[id].disconnect(); delete fed[id]; } });
  }

  // ---- xona -------------------------------------------------------------------------
  function people() {
    var box = $("people"), rows = [];
    room.remoteParticipants.forEach(function (p) {
      var mic = p.getTrackPublication(LK.Track.Source.Microphone), cam = p.getTrackPublication(LK.Track.Source.Camera);
      rows.push(el("div", { className: "who" }, el("b", {}, p.name || p.identity),
        el("span", { className: "small" }, mic && !mic.isMuted ? tr("speaks") : tr("microphone off")),
        el("div", { className: "btns" },
          mic && !mic.isMuted ? el("button", { type: "button", on: { click: function () { api({ do: "mute", identity: p.identity, track: mic.trackSid }).catch(function (e) { state(e.message); }); } } }, tr("Turn off the microphone")) : null,
          cam && !cam.isMuted ? el("button", { type: "button", on: { click: function () { api({ do: "mute", identity: p.identity, track: cam.trackSid }).catch(function (e) { state(e.message); }); } } }, tr("Turn off the camera")) : null,
          el("button", { type: "button", className: "danger", on: { click: function () { if (confirm(tr("Remove “{0}” from the broadcast?", p.name || p.identity))) api({ do: "kick", identity: p.identity }).catch(function (e) { state(e.message); }); } } }, tr("Remove")))));
    });
    box.replaceChildren.apply(box, rows.length ? rows : [el("p", { className: "small" }, tr("No guests yet. Send them the link above."))]);
  }
  function paint() {
    if (!room) return;
    grid.paint(room); mix(); people();
    var me = room.localParticipant;
    $("mic").setAttribute("aria-pressed", String(me.isMicrophoneEnabled)); $("mic").textContent = me.isMicrophoneEnabled ? tr("Microphone") : tr("Microphone off");
    $("cam").setAttribute("aria-pressed", String(me.isCameraEnabled)); $("cam").textContent = me.isCameraEnabled ? tr("Camera") : tr("Camera off");
    $("screen").setAttribute("aria-pressed", String(me.isScreenShareEnabled));
  }
  function open() {
    $("open").disabled = true; state(tr("Connecting"));
    audio = new (window.AudioContext || window.webkitAudioContext)(); dest = audio.createMediaStreamDestination();
    room = new LK.Room({ adaptiveStream: false, dynacast: true, videoCaptureDefaults: { resolution: LK.VideoPresets.h720.resolution } });
    grid = R.Grid($("grid"), $("sounds"));
    R.watch(room, paint);
    room.on(LK.RoomEvent.ActiveSpeakersChanged, function (s) { if (s.length) voice = Date.now(); });
    R.connect(room, CFG.rtc, CFG.token).then(function () {
      room.on(LK.RoomEvent.Disconnected, function () {            // ulanish urinishlari paytida emas, faqat kirgandan keyin
        room = null; $("desk").hidden = true; $("open").disabled = false; tell(tr("The studio connection was lost. Press the button to come back.")); state("");
      });
      $("hello").hidden = true; $("desk").hidden = false; state(tr("In the studio, not on air"));
      return room.localParticipant.enableCameraAndMicrophone().catch(function (e) { state(R.why(e) || tr("The camera or microphone did not turn on.")); });
    }).then(paint).catch(function () { $("open").disabled = false; tell(tr("Could not enter the studio. If guests cannot connect either, open the ports 7881 (TCP) and 7882 (UDP) in the firewall of your hosting.")); state(""); });
  }
  function flip(what) {
    var me = room && room.localParticipant;
    if (!me) return;
    var on = what === "mic" ? !me.isMicrophoneEnabled : what === "cam" ? !me.isCameraEnabled : !me.isScreenShareEnabled;
    (what === "mic" ? me.setMicrophoneEnabled(on) : what === "cam" ? me.setCameraEnabled(on) : me.setScreenShareEnabled(on, { audio: false })).then(paint, function (e) { state(R.why(e)); });
  }

  // ---- efirga berish (WHIP, kamera sahifasidagidek) -----------------------------------
  function hang() {
    var p = pc, at = place;
    pc = null; place = ""; clearTimeout(again);
    if (p) { p.onconnectionstatechange = null; p.close(); }
    if (at) fetch(at, { method: "DELETE", keepalive: true }).catch(function () {});
  }
  function lost() { if (!want) return; hang(); tries++; state(tr("Connection lost, reconnecting")); again = setTimeout(call, Math.min(8000, 700 * tries)); }
  function call() {
    hang();
    var me = ++turn, p = pc = new RTCPeerConnection(), slow, v = canvas.captureStream(30).getVideoTracks()[0], a = dest.stream.getAudioTracks()[0];
    p.addTransceiver(v, { direction: "sendonly", sendEncodings: [{ maxBitrate: 4000000 }] });
    p.addTransceiver(a, { direction: "sendonly", sendEncodings: [{ maxBitrate: 128000 }] });
    p.onconnectionstatechange = function () {
      if (p !== pc) return;
      clearTimeout(slow);
      if (p.connectionState === "connected") { tries = 0; if (!since) since = Date.now(); state(tr("On air")); $("go").textContent = tr("Stop the broadcast"); }
      else if (p.connectionState === "failed") lost();
      else if (p.connectionState === "disconnected") slow = setTimeout(function () { if (p === pc) lost(); }, 4000);
    };
    p.createOffer().then(function (o) { return p.setLocalDescription(o); }).then(function () {
      return new Promise(function (ok) {
        if (p.iceGatheringState === "complete") return ok();
        p.addEventListener("icegatheringstatechange", function () { if (p.iceGatheringState === "complete") ok(); });
        setTimeout(ok, 1500);
      });
    }).then(function () {
      if (p !== pc) throw 0;
      return fetch(CFG.whip + "/whip", { method: "POST", headers: { "Content-Type": "application/sdp" }, body: p.localDescription.sdp });
    }).then(function (r) {
      if (r.status === 401 || r.status === 403) throw { shut: true };
      if (!r.ok) throw { code: r.status };
      if (me === turn && r.headers.get("Location")) place = new URL(r.headers.get("Location"), location.origin + CFG.whip + "/").href;
      return r.text();
    }).then(function (sdp) {
      if (p !== pc) throw 0;
      return p.setRemoteDescription({ type: "answer", sdp: sdp });
    }).catch(function (e) {
      if (!e || p !== pc) return;
      if (e.shut) { stop(tr("The channel is turned off. Turn it on in the panel and try again.")); return; }
      lost();
    });
  }
  function start() {
    if (audio.state === "suspended") audio.resume();
    want = true; tries = 0; since = 0; voice = Date.now(); state(tr("Connecting")); call();
  }
  function stop(why) {
    want = false; hang(); since = 0; asking = 0; $("ask").open && $("ask").close();
    $("go").textContent = tr("Go live"); $("clock").textContent = ""; state(why || tr("In the studio, not on air"));
  }

  // ---- o'zi tugashi: hech kim gapirmasa yoki belgilangan vaqt kelsa ----------------------
  function ends() {
    var box = $("end");
    box.replaceChildren.apply(box, [el("span", { className: "small" }, until ? tr("The broadcast ends by itself at {0}.", hm(until)) : tr("No end time is set."))].concat(
      [15, 30, 60].map(function (m) {
        return el("button", { type: "button", on: { click: function () {
          var base = Math.max(until || 0, Date.now() / 1000);
          api({ do: "until", until: Math.round(base + m * 60) }).then(function (d) { until = d.until; ends(); }, function (e) { state(e.message); });
        } } }, "+" + m + " " + tr("min"));
      }),
      until ? [el("button", { type: "button", on: { click: function () { api({ do: "until", until: 0 }).then(function () { until = 0; ends(); }); } } }, tr("No end time"))] : []));
  }
  setInterval(function () {
    if (room && room.localParticipant.isSpeaking) voice = Date.now();
    if (!want || !since) return;
    var s = Math.floor((Date.now() - since) / 1000), h = Math.floor(s / 3600);
    $("clock").textContent = (h ? h + ":" + two(Math.floor(s / 60) % 60) : Math.floor(s / 60)) + ":" + two(s % 60);
    if (until && Date.now() / 1000 >= until) return end(tr("The webinar ended at the set time."));
    if (!asking && Date.now() - voice > QUIET) { asking = Date.now(); $("ask").showModal(); }
    if (asking) {
      var left = GRACE - Math.floor((Date.now() - asking) / 1000);
      $("asktext").textContent = tr("Nobody has spoken for 15 minutes. Is the broadcast still going? It ends by itself in {0} s.", Math.max(0, left));
      if (left <= 0) end(tr("The webinar ended because nobody spoke for 15 minutes."));
    }
  }, 1000);
  function end(why) {                                            // o'zi tugadi: tomoshabinlar "Vebinar tugadi" ni ko'radi, yozib olish va tarmoqlar to'xtaydi
    stop(why); $("go").disabled = true;
    fetch("/api/channels/" + CFG.id + "/talk", { method: "POST", headers: { "Content-Type": "application/json", "X-Panel": "1" }, body: JSON.stringify({ do: "finish" }) }).catch(function () {});
  }
  $("stay").onclick = function () { voice = Date.now(); asking = 0; $("ask").close(); };

  // ---- tugmalar ---------------------------------------------------------------------
  $("open").onclick = open;
  $("go").onclick = function () { if (!want) return start(); if (confirm(tr("Stop the broadcast?"))) stop(); };
  $("mic").onclick = function () { flip("mic"); };
  $("cam").onclick = function () { flip("cam"); };
  $("screen").onclick = function () { flip("screen"); };
  $("link").value = CFG.guest;
  $("copy").onclick = function () { $("link").select(); (navigator.clipboard ? navigator.clipboard.writeText(CFG.guest) : Promise.reject()).catch(function () { document.execCommand("copy"); }); state(tr("Copied")); };
  $("screen").hidden = !(navigator.mediaDevices && navigator.mediaDevices.getDisplayMedia);
  addEventListener("beforeunload", function (e) { if (want) { e.preventDefault(); e.returnValue = ""; } });
  addEventListener("pagehide", function () { if (want) hang(); });
  ends();
  R.alive("/api/channels/" + CFG.id + "/guests/alive");
  if (!CFG.ready) { tell(tr("The program for webinar guests is not installed on the server yet. Run on the server: sudo tasma live on")); $("open").hidden = true; }
  else if (!R.able) { tell(tr("The studio works only on an https:// address and in an up-to-date browser. Connect the panel domain first.")); $("open").hidden = true; }
  else if (!CFG.on) { tell(tr("The channel is turned off now. Turn it on in the panel and refresh this page.")); $("open").hidden = true; }
})();
