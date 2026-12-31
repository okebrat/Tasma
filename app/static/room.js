// Vebinar xonasi (LiveKit): mehmon va studiya sahifalari uchun umumiy qism – tarjima, yordamchilar va ishtirokchilar to'ri
(function () {
  "use strict";
  var CFG = window.CFG, L = CFG.t || {};
  function tr(s) {
    var a = arguments;
    return (L[s] || s).replace(/::\d$/, "").replace(/\{(\d)\}/g, function (_, n) { return a[+n + 1]; });
  }
  function el(tag, props) {
    var n = document.createElement(tag);
    for (var k in props || {}) {
      if (k === "on") for (var e in props.on) n.addEventListener(e, props.on[e]);
      else if (props[k] !== null && props[k] !== undefined) n[k] = props[k];
    }
    for (var i = 2; i < arguments.length; i++) [].concat(arguments[i]).forEach(function (c) { if (c !== null && c !== undefined && c !== false) n.append(c.nodeType ? c : String(c)); });
    return n;
  }
  var LK = window.LivekitClient;
  // Xonadagi har bir tasvir uchun bitta katak. Ovoz alohida <audio> bilan eshittiriladi (o'zinikidan tashqari)
  function Grid(box, sounds) {
    var cells = {}, audios = {};
    function key(p, src) { return p.identity + "|" + src; }
    function list(room) {
      var out = [], all = [room.localParticipant].concat(Array.from(room.remoteParticipants.values()));
      all.forEach(function (p) {
        [LK.Track.Source.ScreenShare, LK.Track.Source.Camera].forEach(function (src) {
          var pub = p.getTrackPublication(src);
          out.push({ p: p, src: src, track: pub && !pub.isMuted && pub.track ? pub.track : null, local: p === room.localParticipant });
        });
      });
      return out.filter(function (x) { return x.track || x.src === LK.Track.Source.Camera; });       // kamerasiz odam ham ismi bilan ko'rinadi
    }
    function paint(room) {
      var now = list(room), seen = {};
      now.forEach(function (x) {
        var k = key(x.p, x.src), c = cells[k];
        seen[k] = true;
        if (!c) {
          c = cells[k] = { node: el("figure", { className: "cell" }), video: el("video", { autoplay: true, playsInline: true, muted: true }), label: el("figcaption") };
          c.node.append(c.video, c.label);
          box.append(c.node);
        }
        if (c.track !== x.track) {
          if (c.track) c.track.detach(c.video);
          c.track = x.track;
          if (x.track) x.track.attach(c.video);
        }
        c.p = x.p; c.src = x.src; c.local = x.local;
        c.node.classList.toggle("screen", x.src === LK.Track.Source.ScreenShare);
        c.node.classList.toggle("dark", !x.track);
        c.node.classList.toggle("mine", x.local && x.src === LK.Track.Source.Camera);
        c.node.classList.toggle("talk", !!x.p.isSpeaking);
        var mic = x.p.getTrackPublication(LK.Track.Source.Microphone);
        c.label.textContent = (x.p.name || x.p.identity) + (x.src === LK.Track.Source.ScreenShare ? " · " + tr("screen") : "") + (x.src === LK.Track.Source.Camera && (!mic || mic.isMuted) ? " · " + tr("microphone off") : "");
      });
      Object.keys(cells).forEach(function (k) { if (!seen[k]) { if (cells[k].track) cells[k].track.detach(cells[k].video); cells[k].node.remove(); delete cells[k]; } });
      box.dataset.n = String(Math.min(Object.keys(cells).length, 9));
      box.classList.toggle("withscreen", now.some(function (x) { return x.src === LK.Track.Source.ScreenShare && x.track; }));
      // eshitiladigan ovozlar
      var heard = {};
      room.remoteParticipants.forEach(function (p) {
        var pub = p.getTrackPublication(LK.Track.Source.Microphone);
        if (pub && pub.track) {
          heard[p.identity] = true;
          if (!audios[p.identity] || audios[p.identity].track !== pub.track) {
            if (audios[p.identity]) audios[p.identity].track.detach(audios[p.identity].node);
            audios[p.identity] = { track: pub.track, node: pub.track.attach() };
            sounds.append(audios[p.identity].node);
          }
        }
      });
      Object.keys(audios).forEach(function (k) { if (!heard[k]) { audios[k].track.detach(audios[k].node); audios[k].node.remove(); delete audios[k]; } });
    }
    return { paint: paint, cells: function () { return Object.keys(cells).map(function (k) { return cells[k]; }); } };
  }
  function watch(room, again) {                                  // xonada nima o'zgarsa, to'r qayta chiziladi
    var E = LK.RoomEvent;
    [E.TrackSubscribed, E.TrackUnsubscribed, E.TrackMuted, E.TrackUnmuted, E.LocalTrackPublished, E.LocalTrackUnpublished, E.ParticipantConnected,
      E.ParticipantDisconnected, E.ActiveSpeakersChanged, E.ParticipantNameChanged].forEach(function (e) { if (e) room.on(e, again); });
  }
  function why(e) {
    var n = e && e.name;
    return n === "NotAllowedError" || n === "SecurityError" ? tr("Access to the camera or microphone is closed. Allow it in the browser settings for this site and try again.")
      : n === "NotFoundError" ? tr("No camera was found on this device.") : n === "NotReadableError" ? tr("The camera is busy in another program. Close it and try again.") : "";
  }
  // Server LiveKit'ni sahifa ochilgandagina ishga tushiradi: birinchi urinishlar javobsiz qolishi mumkin, shuning uchun bir necha marta uriniladi
  function connect(room, url, token) {
    var n = 0;
    function go() {
      return room.connect(url, token).catch(function (e) {
        if (++n >= 12) throw e;
        return new Promise(function (ok) { setTimeout(ok, 2000); }).then(go);
      });
    }
    return go();
  }
  function alive(url) {                                          // sahifa ochiq turgan ekan, server LiveKit'ni o'chirmaydi
    setInterval(function () { fetch(url, { method: "POST", headers: { "Content-Type": "application/json", "X-Panel": "1" }, body: "{}", keepalive: true }).catch(function () {}); }, 5 * 60 * 1000);
  }
  window.TasmaRoom = { tr: tr, el: el, Grid: Grid, watch: watch, why: why, connect: connect, alive: alive, able: !!(LK && window.RTCPeerConnection && window.isSecureContext && navigator.mediaDevices) };
})();
