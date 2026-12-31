// Telefon yoki kompyuterdan efirga chiqish: kamera, mikrofon va ekran WebRTC (WHIP) orqali serverga uzatiladi
(function () {
  "use strict";
  var CFG = window.CFG, L = CFG.t || {}, $ = function (id) { return document.getElementById(id); };
  function tr(s) {
    var a = arguments;
    return (L[s] || s).replace(/::\d$/, "").replace(/\{(\d)\}/g, function (_, n) { return a[+n + 1]; });
  }
  var stage = $("stage"), view = $("view"), media = navigator.mediaDevices, touch = matchMedia("(hover: none)").matches;
  var cam = null, mic = null, shown = null, front = true, camId = "", micId = "", muted = false;      // cam, mic, shown (ekran) – yo'laklar
  var pc = null, place = "", since = 0, want = false, again = 0, tries = 0, sent = null, lock = null, turn = 0;

  function mood(name, text) {
    stage.classList.remove("live", "busy", "lost"); if (name) stage.classList.add(name);
    $("state").textContent = text;
    $("go").setAttribute("aria-label", want ? tr("Stop the broadcast") : tr("Go live"));
  }
  function tell(text, button) {                               // katta yozuv: kamera ochilmagan yoki efirga chiqib bo'lmadi
    $("told").textContent = text; $("wake").textContent = button || tr("Try again");
    $("hello").hidden = false;
  }

  // ---- kamera, mikrofon, ekran ----------------------------------------------------
  function why(e) {
    var n = e && e.name;
    return n === "NotAllowedError" || n === "SecurityError" ? tr("Access to the camera or microphone is closed. Allow it in the browser settings for this site and try again.")
      : n === "NotFoundError" || n === "OverconstrainedError" ? tr("No camera was found on this device.")
      : n === "NotReadableError" || n === "AbortError" ? tr("The camera is busy in another program. Close it and try again.") : tr("The camera did not turn on. Try again.");
  }
  function videoWish() {
    var v = { width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30, max: 30 } };
    if (camId) v.deviceId = { exact: camId }; else v.facingMode = front ? "user" : "environment";
    return v;
  }
  function audioWish() { var a = { echoCancellation: true, noiseSuppression: true }; if (micId) a.deviceId = { exact: micId }; return a; }
  function drop(t) { if (t) { t.onended = null; t.stop(); } }
  function show() {
    var t = shown || cam, list = [t].filter(Boolean);
    view.srcObject = new MediaStream(list);
    view.classList.toggle("mine", !shown && !!cam && (cam.getSettings().facingMode ? cam.getSettings().facingMode === "user" : touch ? front : true));
    if (view.play) { var p = view.play(); if (p && p.catch) p.catch(function () {}); }
  }
  function give(kind, track) {                                 // efir uzilmasdan yo'lak almashadi
    if (!pc) return;
    pc.getSenders().forEach(function (s) { if (s.kind_ === kind) s.replaceTrack(track).catch(function () {}); });
  }
  function takeCam() {
    drop(cam);                                                 // telefonda ikkita kamera bir paytda ochilmaydi
    return media.getUserMedia({ video: videoWish() }).then(function (s) { cam = s.getVideoTracks()[0]; cam.onended = function () { if (cam) takeCam().then(put, function () {}); }; });
  }
  function takeMic() {
    return media.getUserMedia({ audio: audioWish() }).then(function (s) { drop(mic); mic = s.getAudioTracks()[0]; mic.enabled = !muted; });
  }
  function put() { show(); give("video", shown || cam); give("audio", mic); }
  function open() {
    $("wake").disabled = true;
    // Ikkalasi bitta so'rovda: telefon ruxsatni bir marta so'raydi. Mikrofon bo'lmasa, tasvirning o'zi ham bo'laveradi
    return media.getUserMedia({ video: videoWish(), audio: audioWish() }).then(function (s) {
      cam = s.getVideoTracks()[0]; mic = s.getAudioTracks()[0] || null;
    }).catch(function (e) {
      if (e.name !== "NotFoundError") throw e;
      return takeCam();
    }).then(function () { $("wake").disabled = false; awake(); }, function (e) { $("wake").disabled = false; tell(why(e)); throw e; });
  }
  function awake() {
    stage.classList.remove("asleep"); $("hello").hidden = true; put(); mood("", tr("Ready"));
    media.enumerateDevices().then(function (d) {
      var cams = d.filter(function (x) { return x.kind === "videoinput"; }), mics = d.filter(function (x) { return x.kind === "audioinput"; });
      function fill(box, list, now, name) {
        box.replaceChildren.apply(box, list.map(function (x, i) { var o = document.createElement("option"); o.value = x.deviceId; o.textContent = x.label || name + " " + (i + 1); o.selected = x.deviceId === now; return o; }));
        box.disabled = list.length < 2;
      }
      fill($("cams"), cams, cam && cam.getSettings().deviceId, tr("Camera")); fill($("mics"), mics, mic && mic.getSettings().deviceId, tr("Microphone"));
      $("flip").hidden = !touch || cams.length < 2; $("mic").disabled = !mic;
      $("more").hidden = cams.length < 2 && mics.length < 2;
    });
    $("screen").hidden = !media.getDisplayMedia || touch;
  }
  function screen(on) {
    if (!on) { drop(shown); shown = null; $("screen").setAttribute("aria-pressed", "false"); if (!cam) return takeCam().then(put, function () {}); return put(); }
    return media.getDisplayMedia({ video: { frameRate: { ideal: 30, max: 30 } }, audio: false }).then(function (s) {
      shown = s.getVideoTracks()[0]; if ("contentHint" in shown) shown.contentHint = "detail";
      shown.onended = function () { screen(false); };
      $("screen").setAttribute("aria-pressed", "true"); put();
    });
  }

  // ---- serverga ulanish -------------------------------------------------------------
  function hang() {
    var p = pc, at = place;
    pc = null; place = ""; sent = null; clearTimeout(again);
    if (p) { p.onconnectionstatechange = null; p.close(); }
    if (at) fetch(at, { method: "DELETE", keepalive: true }).catch(function () {});
  }
  function lost(text) {                                       // uzilsa, o'zi qayta ulanadi
    if (!want) return;
    hang(); tries++;
    mood("lost", text || tr("Connection lost, reconnecting")); $("net").textContent = "";
    again = setTimeout(call, Math.min(8000, 700 * tries));
  }
  function call() {
    hang();
    var me = ++turn, p = pc = new RTCPeerConnection(), slow;
    [["video", shown || cam, 3500000], ["audio", mic, 96000]].forEach(function (x) {
      if (x[0] === "audio" && !x[1]) return;
      var tc = p.addTransceiver(x[1] || x[0], { direction: "sendonly", sendEncodings: [{ maxBitrate: x[2] }] });
      tc.sender.kind_ = x[0];
      if (x[0] === "video" && tc.setCodecPreferences && RTCRtpSender.getCapabilities) {          // H.264 telefonning o'zida siqiladi: batareya kam ketadi
        var all = RTCRtpSender.getCapabilities("video").codecs, h = all.filter(function (c) { return /h264/i.test(c.mimeType); });
        if (h.length) try { tc.setCodecPreferences(h.concat(all.filter(function (c) { return h.indexOf(c) < 0; }))); } catch (e) { /* eski brauzer */ }
      }
    });
    p.onconnectionstatechange = function () {
      if (p !== pc) return;
      clearTimeout(slow);
      if (p.connectionState === "connected") { tries = 0; if (!since) since = Date.now(); mood("live", tr("On air")); tick(); }
      else if (p.connectionState === "failed") lost();
      else if (p.connectionState === "disconnected") slow = setTimeout(function () { if (p === pc) lost(); }, 4000);
    };
    p.createOffer().then(function (o) { return p.setLocalDescription(o); }).then(function () {
      return new Promise(function (ok) {                      // manzillar yig'ilguncha, lekin ko'pi bilan 1,5 soniya
        if (p.iceGatheringState === "complete") return ok();
        p.addEventListener("icegatheringstatechange", function () { if (p.iceGatheringState === "complete") ok(); });
        setTimeout(ok, 1500);
      });
    }).then(function () {
      if (p !== pc) throw 0;
      return fetch(CFG.path + "/whip", { method: "POST", headers: { "Content-Type": "application/sdp" }, body: p.localDescription.sdp });
    }).then(function (r) {
      if (r.status === 401 || r.status === 403) throw { shut: true };
      if (!r.ok) throw { code: r.status };
      if (me === turn && r.headers.get("Location")) place = new URL(r.headers.get("Location"), location.origin + CFG.path + "/").href;
      return r.text();
    }).then(function (sdp) {
      if (p !== pc) throw 0;
      return p.setRemoteDescription({ type: "answer", sdp: sdp });
    }).then(function () {
      setTimeout(function () { if (p === pc && p.connectionState !== "connected") lost(tr("The server is not reached yet, trying again")); }, 12000);
    }).catch(function (e) {
      if (!e || p !== pc) return;
      if (e.shut) { stop(); return tell(tr("The channel is turned off or this link has been replaced. Ask the owner of the channel."), tr("Close")); }
      lost(e.code ? tr("The server is not reached yet, trying again") : "");
    });
  }
  function start() {
    want = true; tries = 0; since = 0; mood("busy", tr("Connecting"));
    if (navigator.wakeLock) navigator.wakeLock.request("screen").then(function (l) { lock = l; }, function () {});
    call();
  }
  function stop() {
    want = false; hang(); since = 0; $("clock").textContent = $("net").textContent = ""; mood("", tr("Ready"));
    if (lock) { lock.release().catch(function () {}); lock = null; }
  }

  function two(x) { return (x < 10 ? "0" : "") + x; }
  function tick() {
    if (!since) return;
    var s = Math.floor((Date.now() - since) / 1000), h = Math.floor(s / 3600);
    $("clock").textContent = (h ? h + ":" + two(Math.floor(s / 60) % 60) : Math.floor(s / 60)) + ":" + two(s % 60);
  }
  setInterval(function () {
    tick();
    var p = pc;
    if (!p || p.connectionState !== "connected") return;
    p.getStats().then(function (r) {
      var bytes = 0, w = 0, hgt = 0;
      r.forEach(function (x) { if (x.type === "outbound-rtp") { bytes += x.bytesSent || 0; if (x.frameWidth) { w = x.frameWidth; hgt = x.frameHeight; } } });
      if (p !== pc) return;
      var now = performance.now();
      if (sent && now > sent[1]) {
        var bps = (bytes - sent[0]) * 8000 / (now - sent[1]);
        $("net").textContent = (w ? Math.min(w, hgt) + "p, " : "") + (bps / 1e6).toFixed(1).replace(".", document.documentElement.lang === "en" ? "." : ",") + " " + tr("Mbit/s");
      }
      sent = [bytes, now];
    });
  }, 1000);

  // ---- tugmalar ---------------------------------------------------------------------
  $("wake").onclick = function () { if (!stage.classList.contains("asleep")) { $("hello").hidden = true; return; } open().catch(function () {}); };
  $("wakescreen").onclick = function () { screen(true).then(function () { return takeMic().catch(function () {}); }).then(awake).catch(function () {}); };
  $("go").onclick = function () {
    if (!want) return start();
    if (!since || confirm(tr("Stop the broadcast?"))) stop();
  };
  $("mic").onclick = function () { muted = !muted; if (mic) mic.enabled = !muted; this.setAttribute("aria-pressed", String(!muted)); };
  $("screen").onclick = function () { screen(!shown).catch(function () {}); };
  $("flip").onclick = function () {
    var me = this; front = !front; camId = ""; me.disabled = true;
    takeCam().catch(function () { front = !front; return takeCam(); }).then(put).catch(function (e) { tell(why(e)); }).then(function () { me.disabled = false; });
  };
  $("more").onclick = function () { $("pick").hidden = !$("pick").hidden; this.setAttribute("aria-expanded", String(!$("pick").hidden)); };
  $("cams").onchange = function () { camId = this.value; takeCam().then(put, function (e) { tell(why(e)); }); };
  $("mics").onchange = function () { micId = this.value; takeMic().then(put, function (e) { tell(why(e)); }); };
  document.addEventListener("visibilitychange", function () {     // telefon ekrani qayta yonganda
    if (document.hidden || !want) return;
    if (navigator.wakeLock) navigator.wakeLock.request("screen").then(function (l) { lock = l; }, function () {});
    if (!shown && cam && cam.readyState === "ended") takeCam().then(put, function () {});
  });
  addEventListener("online", function () { if (want && (!pc || pc.connectionState !== "connected")) { tries = 0; lost(); } });
  addEventListener("pagehide", function () { if (want) hang(); });
  addEventListener("beforeunload", function (e) { if (since) { e.preventDefault(); e.returnValue = ""; } });

  mood("", tr("Not on air"));
  if (!window.isSecureContext || !media || !window.RTCPeerConnection) { tell(tr("The camera opens only on an https:// address and in an up-to-date browser. Connect the panel domain first.")); $("wake").hidden = true; }
  else if (!CFG.on) { tell(tr("The channel is turned off now. Turn it on in the panel and refresh this page."), tr("Refresh")); $("wake").onclick = function () { location.reload(); }; }
  else if (media.getDisplayMedia && !touch) $("wakescreen").hidden = false;
})();
