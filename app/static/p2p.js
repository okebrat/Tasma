// P2P: shu filmni ko'rayotgan boshqa tomoshabinlardan tayyor bo'laklarni olish va ularga berish (WebRTC). Kutubxonasiz.
// Asosiy qoida: P2P hech qachon ijroni kutdirmaydi. Bufer yetarli bo'lsagina so'raladi, kechiksa bo'lak odatdagidek serverdan olinadi.
// Olingan har bir bo'lak panel bergan nazorat yig'indisi bilan solishtiriladi: mos kelmasa, tashlanadi va o'sha odam bilan aloqa uziladi.
window.TasmaPeers = function (o) {
  "use strict";
  // o: room, t, stun, share (boshqalarga ham uzatadimi), ahead() – buferdagi soniyalar, level() – "v720", at() – keyin kerak bo'ladigan bo'lak raqami
  var SLICE = 16384, HIGH = 1 << 20, LOW = 1 << 18, MAX = 8, OUT = 4;
  function hex(n) { return Array.prototype.map.call(crypto.getRandomValues(new Uint8Array(n)), function (b) { return ("0" + b.toString(16)).slice(-2); }).join(""); }
  var me = hex(8), secret = hex(16), links = Object.create(null), foes = Object.create(null), box = [], ended = false, timer = 0, due = 0, busy = false, uploads = 0, got = 0, plain = 0, seq = 0, allGot = 0, allPlain = 0, allGave = 0;
  var url = "/play/peers/" + o.room + "?t=" + encodeURIComponent(o.t);

  // ---- o'zidagi bo'laklar: faqat uzatadigan qurilmada saqlanadi, xotirada, eskisi birinchi o'chadi ----
  var store = Object.create(null), order = [], size = 0, room = (navigator.deviceMemory || 8) < 4 ? 60e6 : 150e6;
  function keep(key, data) {
    plain += data.byteLength; allPlain += data.byteLength;
    if (o.share) put(key, data);
  }
  function put(key, data) {
    if (store[key] || ended) return;
    store[key] = data.slice(0); order.push(key); size += data.byteLength;       // nusxa: hls.js o'zinikini boshqa oqimga berib yuboradi
    tell({ a: key });
    while (size > room && order.length > 1) { var old = order.shift(); size -= store[old].byteLength; delete store[old]; tell({ d: old }); }
  }
  function tell(m) { for (var id in links) if (links[id].on) say(links[id], m); }
  function say(l, m) { try { l.ch.send(JSON.stringify(m)); } catch (e) { drop(l.id); } }

  // ---- nazorat yig'indisi ----
  var sums = Object.create(null);
  function sumOf(key) {
    var level = key.split("/")[0], n = parseInt(key.split("/")[1], 10);
    sums[level] = sums[level] || fetch("/play/sums/" + o.room + "/" + level + "?t=" + encodeURIComponent(o.t)).then(function (r) { if (!r.ok) throw r; return r.text(); })
      .then(function (t) { return Uint8Array.from(atob(t), function (x) { return x.charCodeAt(0); }); });
    return sums[level].then(function (all) { if (all.length < n * 16 + 16) throw 0; return all.subarray(n * 16, n * 16 + 16); });
  }
  function genuine(key, data) {
    return Promise.all([sumOf(key), crypto.subtle.digest("SHA-256", data)]).then(function (v) {
      var a = v[0], b = new Uint8Array(v[1]);
      for (var i = 0; i < 16; i++) if (a[i] !== b[i]) return false;
      return true;
    });
  }

  // ---- ulanish ----
  function count(f) { var n = 0; for (var id in links) if (!f || f(links[id])) n++; return n; }
  function drop(id, foe) {
    var l = links[id];
    if (foe) foes[id] = true;
    if (!l) return;
    delete links[id]; clearTimeout(l.late);
    if (l.ask) l.ask.fail();
    l.gone = true;
    try { l.pc.close(); } catch (e) {}
  }
  function link(id, mine, secs) {
    var l = links[id] = { id: id, mine: mine, has: Object.create(null), on: false, ask: null, queue: [], sending: false, pc: new RTCPeerConnection({ iceServers: [{ urls: o.stun }] }) };
    l.late = setTimeout(function () { if (!l.on) drop(id, true); }, (secs || 30) * 1000);
    l.pc.onconnectionstatechange = function () { if (l.pc.connectionState === "failed" || l.pc.connectionState === "closed") if (links[id] === l) drop(id); };
    if (mine) wire(l, l.pc.createDataChannel("t")); else l.pc.ondatachannel = function (e) { wire(l, e.channel); };
    return l;
  }
  function wire(l, ch) {
    l.ch = ch; ch.binaryType = "arraybuffer"; ch.bufferedAmountLowThreshold = LOW;
    ch.onopen = function () { l.on = true; clearTimeout(l.late); say(l, { h: order }); };
    ch.onclose = function () { if (links[l.id] === l) drop(l.id); };
    ch.onmessage = function (e) { try { hear(l, e.data); } catch (x) { drop(l.id, true); } };
  }
  // Manzillar bitta xatda ketadi: ular yig'ilishi kutiladi, lekin 2 soniyadan ko'p emas
  function gathered(pc) {
    return new Promise(function (ok) {
      if (pc.iceGatheringState === "complete") return ok();
      var t = setTimeout(ok, 2000);
      pc.addEventListener("icegatheringstatechange", function () { if (pc.iceGatheringState === "complete") { clearTimeout(t); ok(); } });
    }).then(function () { return open_(pc.localDescription.sdp); });
  }
  // Faqat internetdagi (tashqi) manzillar yuboriladi va qabul qilinadi. Ichki tarmoq manzili tomoshabinda "mahalliy tarmoqqa ruxsat" so'rovini
  // chiqarardi, begona esa u orqali odamning uyidagi qurilmalariga so'rov yubortirishi mumkin edi
  function open_(sdp) {
    return sdp.split(/\r?\n/).filter(function (x) {
      var a = /^a=candidate:(?:\S+ ){4}(\S+) (\d+) typ /.exec(x);
      return !a || TasmaPeers.outside(a[1]);
    }).join("\r\n").replace(/ raddr \S+ rport \d+/g, " raddr 0.0.0.0 rport 0");      // tashqi manzil yonida ichkisi ham yozilgan bo'ladi
  }
  function call(id, secs) {
    var l = link(id, true, secs);
    l.pc.createOffer().then(function (d) { return l.pc.setLocalDescription(d); }).then(function () { return gathered(l.pc); })
      .then(function (sdp) { post(id, { o: sdp }); }).catch(function () { drop(id); });
  }
  function letter(id, m) {
    if (foes[id]) return;
    if (m.o && links[id] && links[id].mine && !links[id].on && me < id) drop(id);      // ikkalasi bir paytda chaqirdi: bittasi qoladi
    if (m.o && !links[id] && o.share && count() < MAX) {
      var l = link(id, false);
      l.pc.setRemoteDescription({ type: "offer", sdp: open_(String(m.o)) }).then(function () { return l.pc.createAnswer(); }).then(function (d) { return l.pc.setLocalDescription(d); })
        .then(function () { return gathered(l.pc); }).then(function (sdp) { post(id, { r: sdp }); }).catch(function () { drop(id); });
    } else if (m.r && links[id] && links[id].mine && !links[id].on) {
      links[id].pc.setRemoteDescription({ type: "answer", sdp: open_(String(m.r)) }).catch(function () { drop(id); });
    }
  }
  function post(id, m) { box.push([id, JSON.stringify(m)]); soon(0); }

  // ---- panel bilan yozishuv: kim bor va xatlar ----
  function report(more) {
    var level = o.level(), mine = order.filter(function (k) { return k.indexOf(level + "/") === 0; }).map(function (k) { return parseInt(k.split("/")[1], 10); }).sort(function (a, b) { return a - b; });
    var first = mine.length ? mine.length - 1 : 0;
    while (first > 0 && mine[first - 1] === mine[first] - 1) first--;                                  // oxirgi uzluksiz qismi
    var d = { id: me, secret: secret, level: level, at: o.at(), first: mine.length ? mine[first] : 0, last: mine.length ? mine[mine.length - 1] : 0, free: o.share ? Math.max(0, MAX - count()) : 0,
      links: count(function (l) { return l.on; }), known: Object.keys(foes).concat(Object.keys(links)).slice(-40), want: Math.max(0, Math.min(MAX - count(), OUT - count(function (l) { return l.mine; }))), send: box.splice(0, 8), peers: got, servers: plain };
    got = plain = 0;
    for (var k in more) d[k] = more[k];
    return d;
  }
  function soon(ms) { if (ended) return; clearTimeout(timer); timer = setTimeout(turn, ms); }
  function turn() {
    if (ended || busy) return;
    if (!o.level()) return soon(3000);
    busy = true;
    var d = report();
    fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) }).then(function (r) {
      if (r.status === 403 || r.status === 404 || r.status === 400) { close(); throw 0; }                // video almashdi yoki P2P o'chirildi
      if (!r.ok) throw 0;
      return r.json();
    }).then(function (x) {
      busy = false;
      x.mail.forEach(function (m) { var v; try { v = JSON.parse(m[1]); } catch (e) { return; } letter(m[0], v); });
      // Chaqirilgan odam xatini o'zining navbatdagi so'rovida oladi. U qachonligini panel aytadi (wait): shungacha qayta-qayta so'rab turishdan foyda yo'q
      // U aytilmagan yoki juda katta bo'lsa (avvalgi versiyadagi panel), odatdagi davr olinadi: chaqiruv na erta uziladi, na joyni band qilib yotadi
      var wait = Math.min(x.wait > 0 ? x.wait : Infinity, x.next + 2);
      x.peers.forEach(function (id) { if (!links[id] && !foes[id] && count() < MAX) { call(id, wait + 20); due = Date.now() + wait * 1000; } });
      var waiting = count(function (l) { return l.mine && !l.on; }), left = due - Date.now();
      soon(box.length ? 200 : waiting ? Math.min(x.next * 1000, left > 0 ? left : 4000) : x.next * 1000);
    }).catch(function () { busy = false; got += d.peers; plain += d.servers; soon(20000 + Math.random() * 20000); });
  }

  // ---- suhbat ----
  function hear(l, x) {
    if (typeof x !== "string") return l.ask && l.ask.part(x);
    var m = JSON.parse(x), k;
    if (m.h) m.h.slice(0, 5000).forEach(function (y) { l.has[y] = true; });
    if (m.a) l.has[m.a] = true;
    if (m.d) delete l.has[m.d];
    if (m.q) { k = store[m.q]; if (!k || uploads >= 2 || l.sending || o.ahead() < 10) return say(l, { no: m.n }); give(l, m.n, k); }
    if (m.x) l.stop = m.x;
    if (l.ask && m.no === l.ask.n) l.ask.fail();
    if (l.ask && m.is === l.ask.n) l.ask.begin(m.size);
  }
  // Uzatish: navbat to'lib ketmasin, tomoshabinning o'z videosi birinchi
  function give(l, n, data) {
    var at = 0;
    l.sending = true; uploads++;
    say(l, { is: n, size: data.byteLength });
    function end() { if (!l.sending) return; l.sending = false; uploads--; l.ch.onbufferedamountlow = null; }
    (function more() {
      try {
        while (at < data.byteLength) {
          if (l.gone || l.stop === n || l.ch.readyState !== "open") return end();
          if (l.ch.bufferedAmount > HIGH) { l.ch.onbufferedamountlow = more; return; }
          var bit = data.slice(at, at + SLICE);
          l.ch.send(bit); at += bit.byteLength; allGave += bit.byteLength;
        }
      } catch (e) { end(); return drop(l.id); }
      end();
    })();
    setTimeout(end, 30000);
  }
  // Bo'lakni tomoshabinlardan so'rash. Topilmasa, kechiksa yoki buzuq bo'lsa, rad javobi qaytadi va player serverdan oladi
  function take(key) {
    var spare = o.ahead(), able = [];
    if (spare < 12 || ended) return { data: Promise.reject(0), stop: function () {} };
    for (var id in links) if (links[id].on && !links[id].ask && links[id].has[key]) able.push(links[id]);
    if (!able.length) return { data: Promise.reject(0), stop: function () {} };
    var l = able[Math.floor(Math.random() * able.length)], n = ++seq, buf = null, at = 0, over = false, settle;
    var data = new Promise(function (ok, no) { settle = { ok: ok, no: no }; });
    function done(good) { if (over) return; over = true; clearTimeout(late); if (l.ask === ask) l.ask = null; if (!good) { say(l, { x: n }); settle.no(0); } }
    var late = setTimeout(function () { l.slow = (l.slow || 0) + 1; done(false); if (l.slow > 2) drop(l.id); }, Math.min(8000, (spare - 7) * 700));
    var ask = l.ask = {
      n: n, fail: function () { if (over) return; over = true; clearTimeout(late); if (l.ask === ask) l.ask = null; settle.no(0); },
      begin: function (size) { if (!(size > 0 && size < 64e6)) return drop(l.id, true); buf = new Uint8Array(size); },
      part: function (x) {
        if (!buf) return;                                      // to'xtatilgan oldingi bo'lakning qoldig'i
        if (at + x.byteLength > buf.length) return drop(l.id, true);
        buf.set(new Uint8Array(x), at); at += x.byteLength;
        if (at < buf.length) return;
        var whole = buf.buffer;
        done(true);
        genuine(key, whole).then(function (good) {
          if (!good) { drop(l.id, true); return settle.no(0); }
          l.slow = 0; got += whole.byteLength; allGot += whole.byteLength;
          if (o.share) put(key, whole);
          settle.ok(whole);
        }).catch(settle.no);
      }
    };
    say(l, { q: key, n: n });
    return { data: data, stop: function () { done(false); } };
  }
  function close() {
    if (ended) return;
    ended = true; clearTimeout(timer);
    for (var id in links) drop(id);
    store = Object.create(null); order = [];
    try { navigator.sendBeacon(url, JSON.stringify(report({ bye: 1, level: o.level() || "v0000" }))); } catch (e) {}
  }
  addEventListener("pagehide", close);
  soon(5000 + Math.random() * 5000);                          // avval film o'zi boshlanib olsin
  return { take: take, keep: keep, close: close, room: o.room,
    state: function () { return { links: count(function (l) { return l.on; }), known: count(), pieces: order.length, bytes: size, ended: ended, got: allGot, servers: allPlain, gave: allGave }; } };
};
window.TasmaPeers.able = function () { return !!(window.RTCPeerConnection && window.crypto && crypto.subtle && window.Promise && !(navigator.connection && navigator.connection.saveData)); };
// Internetdagi manzilmi? Ichki tarmoqlar, shu qurilmaning o'zi va .local nomlari emas
window.TasmaPeers.outside = function (a) {
  if (/^\d+\.\d+\.\d+\.\d+$/.test(a)) return !/^(0|10|127|169\.254|192\.168|172\.(1[6-9]|2\d|3[01])|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])|198\.1[89]|22[4-9]|2[3-5]\d)\./.test(a);
  return /^[23][0-9a-f]{3}:[0-9a-f:]+$/i.test(a);
};
// Telefon va planshet faqat oladi: mobil trafik boshqalar uchun sarflanmasin
window.TasmaPeers.gives = function () { return !matchMedia("(pointer: coarse)").matches && !(navigator.connection && navigator.connection.type === "cellular"); };
