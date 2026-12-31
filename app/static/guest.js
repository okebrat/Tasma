// Vebinar mehmoni: ism yozadi, kamera va mikrofon bilan xonaga kiradi, xohlasa ekranini ko'rsatadi
(function () {
  "use strict";
  var CFG = window.CFG, R = window.TasmaRoom, tr = R.tr, $ = function (id) { return document.getElementById(id); };
  var LK = window.LivekitClient, room = null, grid = null, left = false;
  function state(text) { $("state").textContent = text || ""; }
  function tell(text) { $("told").textContent = text; $("hello").hidden = false; }
  function paint() { if (room) { grid.paint(room); buttons(); } }
  function buttons() {
    var me = room.localParticipant;
    $("mic").setAttribute("aria-pressed", String(me.isMicrophoneEnabled));
    $("cam").setAttribute("aria-pressed", String(me.isCameraEnabled));
    $("screen").setAttribute("aria-pressed", String(me.isScreenShareEnabled));
    $("mic").textContent = me.isMicrophoneEnabled ? tr("Microphone") : tr("Microphone off");
    $("cam").textContent = me.isCameraEnabled ? tr("Camera") : tr("Camera off");
  }
  function join() {
    var name = $("name").value.trim();
    if (!name) { $("name").focus(); return; }
    try { localStorage.setItem("tasma:name", name); } catch (e) { /* xotira yopiq */ }
    $("join").disabled = true; state(tr("Connecting"));
    fetch(CFG.token, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: name }) })
      .then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(d.error || ""); return d; }); })
      .then(function (d) {
        room = new LK.Room({ adaptiveStream: true, dynacast: true, videoCaptureDefaults: { resolution: LK.VideoPresets.h720.resolution } });
        grid = R.Grid($("grid"), $("sounds"));
        R.watch(room, paint);
        room.on(LK.RoomEvent.TrackMuted, function (pub, p) {
          if (p === room.localParticipant && pub.source === LK.Track.Source.Microphone) state(tr("The host turned off your microphone"));
        });
        return R.connect(room, d.rtc, d.token);
      })
      .then(function () {
        room.on(LK.RoomEvent.Disconnected, function (why) {          // ulanish urinishlari paytida emas, faqat kirgandan keyin
          room = null; $("grid").hidden = $("bar").hidden = true; $("join").disabled = false;
          if (left) return tell(tr("You have left the broadcast."));
          tell(why === LK.DisconnectReason.PARTICIPANT_REMOVED ? tr("The host removed you from the broadcast.") : tr("The connection was lost. Press “Join” to come back."));
          state("");
        });
        $("hello").hidden = true; $("grid").hidden = $("bar").hidden = false; state(tr("You are in the broadcast"));
        return room.localParticipant.enableCameraAndMicrophone().catch(function (e) { state(R.why(e) || tr("The camera or microphone did not turn on.")); });
      })
      .then(paint)
      .catch(function (e) { $("join").disabled = false; state(""); tell(e && e.message ? e.message : tr("Could not connect. Ask the host to check that guests are on, and try again.")); });
  }
  function flip(what) {
    var me = room && room.localParticipant;
    if (!me) return;
    var on = what === "mic" ? !me.isMicrophoneEnabled : what === "cam" ? !me.isCameraEnabled : !me.isScreenShareEnabled;
    (what === "mic" ? me.setMicrophoneEnabled(on) : what === "cam" ? me.setCameraEnabled(on) : me.setScreenShareEnabled(on, { audio: false }))
      .then(paint, function (e) { state(R.why(e)); });
  }
  $("name").value = CFG.name || (function () { try { return localStorage.getItem("tasma:name") || ""; } catch (e) { return ""; } })();
  $("join").onclick = join;
  $("name").onkeydown = function (e) { if (e.key === "Enter") join(); };
  $("mic").onclick = function () { flip("mic"); };
  $("cam").onclick = function () { flip("cam"); };
  $("screen").onclick = function () { flip("screen"); };
  $("leave").onclick = function () { left = true; if (room) room.disconnect(); };
  $("screen").hidden = !(navigator.mediaDevices && navigator.mediaDevices.getDisplayMedia) || matchMedia("(hover: none)").matches;
  addEventListener("beforeunload", function (e) { if (room) { e.preventDefault(); e.returnValue = ""; } });
  R.alive(CFG.token.replace(/token$/, "alive"));
  if (!CFG.ready) { tell(tr("The program for guests is not installed on this server yet. Ask the owner of the channel.")); $("join").hidden = true; }
  else if (!R.able) { tell(tr("Joining works only on an https:// address and in an up-to-date browser.")); $("join").hidden = true; }
})();
