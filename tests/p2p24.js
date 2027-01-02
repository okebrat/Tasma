// p2p.js in virtual time: when it writes to the panel, how long it waits for the one it has called, and what it does with an answer. node tests/p2p24.js
"use strict";
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert").strict;
const code = fs.readFileSync(path.join(__dirname, "../app/static/p2p.js"), "utf8");
const flush = async () => { for (let i = 0; i < 40; i++) await Promise.resolve(); };

function viewer(reply) {
  let now = 0, n = 0, timers = [], posts = [], made = [];
  class RTC {
    constructor() { this.iceGatheringState = "complete"; this.connectionState = "new"; made.push(this); }
    createDataChannel() { return this.ch = { send() {}, readyState: "open" }; }
    async createOffer() { return { type: "offer", sdp: "v=0\r\na=candidate:1 1 udp 1 10.0.0.5 5000 typ host\r\na=candidate:2 1 udp 1 203.0.113.9 5000 typ srflx raddr 10.0.0.5 rport 5000\r\n" }; }
    async setLocalDescription(d) { this.localDescription = d; }
    async setRemoteDescription(d) { this.remote = d; this.ch.onopen(); }
    addEventListener() {}
    close() { this.closed = true; }
  }
  const s = {
    Math: Object.assign(Object.create(Math), { random: () => 0 }), Date: { now: () => now }, JSON, Promise, Object, Array, Uint8Array, String, parseInt, encodeURIComponent, console,
    crypto: { getRandomValues: a => a.fill(7), subtle: {} }, navigator: { sendBeacon() {} }, matchMedia: () => ({ matches: false }), RTCPeerConnection: RTC, addEventListener() {},
    setTimeout: (f, ms) => { timers.push({ id: ++n, at: now + (ms || 0), f }); return n; }, clearTimeout: id => { timers = timers.filter(t => t.id !== id); },
    fetch: async (url, o) => { const d = JSON.parse(o.body); posts.push({ at: now, d }); return { ok: true, status: 200, json: async () => reply(now, d) }; },
  };
  s.window = s;
  vm.runInNewContext(code, s);
  const peers = s.TasmaPeers({ room: "f.1-x", t: "t", stun: ["stun:x:1"], share: true, ahead: () => 60, level: () => "v720", at: () => 10 });
  return { peers, posts, made, async until(ms) {
    for (;;) {
      timers.sort((a, b) => a.at - b.at || a.id - b.id);
      if (!timers.length || timers[0].at > ms) { now = ms; return; }
      const t = timers.shift(); now = t.at; t.f(); await flush();
    }
  } };
}

(async () => {
  const B = "b".repeat(16);
  // the called one reads letters only in 40 seconds: until then the panel is not bothered, and the answer is still welcome
  let v = viewer((now, d) => ({ mail: now > 44000 && now < 50000 && d.known.includes(B) ? [[B, JSON.stringify({ r: "v=0\r\na=candidate:1 1 udp 1 192.168.0.7 1 typ host\r\n" })]] : [], peers: now < 6000 && !d.known.length ? [B] : [], next: 50, wait: 40 }));
  await v.until(6000);
  assert.equal(v.posts[0].d.at, 10);
  const letter = v.posts.find(p => p.d.send.length);
  assert(letter && letter.d.send[0][0] === B, "the call was not sent");
  assert(!letter.d.send[0][1].includes("10.0.0.5") && letter.d.send[0][1].includes("203.0.113.9"), "an address of the home network was sent");
  const early = v.posts.length;
  await v.until(43000);
  assert.equal(v.posts.length, early, "the panel was asked while there could be no answer: " + v.posts.map(p => p.at));
  await v.until(52000);
  assert.equal(v.peers.state().links, 1, "the late but expected answer was thrown away");
  assert(!v.made[0].remote.sdp.includes("192.168.0.7"), "a stranger's inner address was accepted");
  const linked = v.posts.length;
  await v.until(100000);
  assert(v.posts.length - linked <= 1, "too many letters after the link");

  // no answer at all: given up 20 seconds after it was due and not called again
  v = viewer((now, d) => ({ mail: [], peers: d.known.includes(B) ? [] : [B], next: 10, wait: 10 }));
  await v.until(34000);
  assert.equal(v.peers.state().known, 1);
  await v.until(40000);
  assert.deepEqual([v.peers.state().known, v.made[0].closed], [0, true]);
  await v.until(120000);
  assert.equal(v.made.length, 1, "the one who does not answer was called again");
  assert(v.posts.length < 24, "too many letters: " + v.posts.length);

  // a panel of an earlier version says no time at all, a broken one says a day: the call waits for one round and is not left hanging
  for (const wait of [{}, { wait: 86400 }, { wait: null }, { wait: -5 }]) {
    v = viewer((now, d) => ({ mail: [], peers: now < 6000 && !d.known.length ? [B] : [], next: 50, ...wait }));
    await v.until(70000);
    assert.equal(v.peers.state().known, 1, "given up too early: " + JSON.stringify(wait));
    assert(v.posts.length < 10, "the panel is asked too often: " + JSON.stringify(wait));
    await v.until(78000);
    assert.deepEqual([v.peers.state().known, v.made[0].closed], [0, true], "left hanging: " + JSON.stringify(wait));
    v = viewer((now, d) => ({ mail: now > 45000 && d.known.includes(B) ? [[B, JSON.stringify({ r: "v=0\r\n" })]] : [], peers: now < 6000 && !d.known.length ? [B] : [], next: 50, ...wait }));
    await v.until(60000);
    assert.equal(v.peers.state().links, 1, "the answer was not waited for: " + JSON.stringify(wait));
  }

  // a long evening: dozens did not answer. Those linked now must still be in the list, otherwise the panel offers them again and holds their places for nothing
  let id = 0;
  v = viewer((now, d) => ({ mail: now > 400000 && d.known.includes(B) ? [[B, JSON.stringify({ r: "v=0\r\n" })]] : [], next: 10, wait: 10,
    peers: now < 400000 ? Array.from({ length: d.want }, () => (++id).toString(16).padStart(16, "c")) : d.known.includes(B) ? [] : [B] }));
  await v.until(500000);
  assert.equal(v.peers.state().links, 1);
  const tail = v.posts[v.posts.length - 1].d.known;
  assert(id > 45 && tail.length === 40 && tail.includes(B), "the linked one is missing from the list");
  // who gives: a computer unless on mobile data, a phone only on Wi-Fi it is told about, never with Data Saver or a low battery
  const gives = (coarse, connection, battery) => {
    const s = { navigator: Object.assign({ sendBeacon() {} }, connection ? { connection } : {}, battery ? { getBattery: () => ({ then: f => { f(battery); return { catch() {} }; } }) } : {}),
      matchMedia: () => ({ matches: coarse }), addEventListener() {}, Math, Date, JSON, Promise, Object, Array, Uint8Array, String, parseInt };
    s.window = s;
    vm.runInNewContext(code, s);
    return s.TasmaPeers.gives();
  };
  const bat = (charging, level) => ({ charging, level, addEventListener() {} });
  assert.deepEqual([gives(false), gives(false, { type: "cellular" }), gives(true), gives(true, { type: "wifi" }), gives(true, { type: "cellular" }),
    gives(true, { type: "wifi", saveData: true }), gives(true, { type: "wifi" }, bat(false, 0.2)), gives(true, { type: "wifi" }, bat(true, 0.2)), gives(false, { type: "wifi", saveData: true })],
    [true, false, false, true, false, false, false, true, false], "who gives");
  // switched from Wi-Fi to mobile data: the pieces it kept for others are dropped at once
  {
    let net = true, change = null;
    const s = { navigator: { sendBeacon() {}, connection: { type: "wifi", addEventListener: (e, f) => { change = f; } } }, matchMedia: () => ({ matches: true }), addEventListener() {},
      crypto: { getRandomValues: a => a.fill(7), subtle: {} }, setTimeout: () => 0, clearTimeout() {}, Math, Date, JSON, Promise, Object, Array, Uint8Array, String, parseInt, encodeURIComponent };
    s.window = s;
    vm.runInNewContext(code, s);
    const p = s.TasmaPeers({ room: "f.L1", t: "t", stun: [], live: true, share: () => net, ahead: () => 20, level: () => "v0", at: () => 900000001 });
    p.keep("v0/900000000.ts", new Uint8Array(100).buffer);
    assert.equal(p.state().pieces, 1, "kept for others on Wi-Fi");
    net = false; change();
    assert.deepEqual([p.state().pieces, p.state().bytes], [0, 0], "still keeps pieces on mobile data");
    p.keep("v0/900000001.ts", new Uint8Array(100).buffer);
    assert.equal(p.state().pieces, 0, "keeps new pieces on mobile data");
  }
  // an old TV does not report its memory: it keeps little; a computer that does not report it either (Firefox, Safari) keeps the usual amount
  for (const [ua, mem, most] of [["Mozilla/5.0 (SMART-TV; Linux; Tizen 4.0) AppleWebKit/537.36", undefined, 25e6], ["Mozilla/5.0 (Web0S; Linux/SmartTV)", undefined, 25e6],
    ["Mozilla/5.0 (Macintosh) Firefox/140.0", undefined, 150e6], ["Mozilla/5.0 (Windows NT 10.0) Chrome/150", 2, 60e6], ["Mozilla/5.0 (Windows NT 10.0) Chrome/150", 8, 300e6]]) {
    const s = { navigator: { sendBeacon() {}, userAgent: ua, deviceMemory: mem }, matchMedia: () => ({ matches: false }), addEventListener() {},
      crypto: { getRandomValues: a => a.fill(7), subtle: {} }, setTimeout: () => 0, clearTimeout() {}, Math, Date, JSON, Promise, Object, Array, Uint8Array, String, parseInt, encodeURIComponent };
    s.window = s;
    vm.runInNewContext(code, s);
    const p = s.TasmaPeers({ room: "f.1-x", t: "t", stun: [], share: true, ahead: () => 60, level: () => "v720", at: () => 1 });
    for (let i = 0; i < 90; i++) p.keep("v720/" + String(i).padStart(5, "0") + ".ts", new Uint8Array(4e6).buffer);
    assert(p.state().bytes <= most && p.state().bytes > most - 4e6, ua + ": " + p.state().bytes);
  }
  // on air the checksums come with the playlist: a piece from another viewer is checked without asking the panel; an unknown one is asked about once
  {
    const web = require("crypto").webcrypto, sum = async x => Buffer.from(await web.subtle.digest("SHA-256", x)).subarray(0, 16);
    const urls = [], said = [], data = n => new Uint8Array(1000).fill(n).buffer;
    let first = 0, chan = null, mail = [];
    class RTC { constructor() { this.iceGatheringState = "complete"; } createDataChannel() { return chan = { send: x => said.push(JSON.parse(x)), readyState: "open" }; }
      async createOffer() { return { type: "offer", sdp: "v=0" }; } async setLocalDescription(d) { this.localDescription = d; } async setRemoteDescription() {} addEventListener() {} close() {} }
    const s = { navigator: { sendBeacon() {} }, matchMedia: () => ({ matches: false }), addEventListener() {}, RTCPeerConnection: RTC, crypto: { getRandomValues: a => a.fill(7), subtle: web.subtle }, atob,
      setTimeout: (f, ms) => { if (!first && ms >= 5000) { first = ms; f(); } return 0; }, clearTimeout() {}, Math, Date, JSON, Promise, Object, Array, Uint8Array, ArrayBuffer, String, parseInt, encodeURIComponent,
      fetch: async (url, o) => { urls.push([url, o && o.headers["Content-Type"]]); return url.startsWith("/play/sums") ? { ok: true, text: async () => "900000005:" + (await sum(data(5))).toString("base64") }
        : { ok: true, status: 200, json: async () => ({ mail, peers: [B], next: 50, wait: 5 }) }; } };
    s.window = s;
    vm.runInNewContext(code, s);
    const p = s.TasmaPeers({ room: "f.L1", t: "t", url: "https://n1.test/play/peers/0/f.L1?t=x", after: 400, stun: [], live: true, share: () => true, ahead: () => 20, level: () => "v0", at: () => 900000001 });
    await new Promise(ok => setImmediate(ok));
    assert(first >= 405000 && first <= 410000, "no room now: must ask later, not at once: " + first);
    assert.deepEqual(urls[0], ["https://n1.test/play/peers/0/f.L1?t=x", "text/plain"], "another server would need a preliminary request");
    chan.onopen();
    p.sums("v0", "900000001:" + Buffer.concat([await sum(data(1)), await sum(data(2))]).toString("base64"));
    p.sums("v0", "900000002:" + Buffer.concat([await sum(data(2)), await sum(data(3))]).toString("base64"));
    const get = async (n, d) => {
      chan.onmessage({ data: JSON.stringify({ a: "v0/90000000" + n + ".ts" }) });
      const t = p.take("v0/90000000" + n + ".ts"), q = said[said.length - 1];
      chan.onmessage({ data: JSON.stringify({ is: q.n, size: 1000 }) });
      chan.onmessage({ data: d });
      return t.data.then(x => new Uint8Array(x)[0], () => "no");
    };
    urls.length = 0;
    assert.deepEqual([await get(1, data(1)), await get(2, data(2)), await get(3, data(3))], [1, 2, 3]);
    assert.deepEqual(urls, [], "the panel was asked for what the playlist had said");
    assert.equal(await get(5, data(5)), 5);
    assert.equal(urls.length, 1);
    assert.equal(await get(3, data(4)), "no", "a forged piece was accepted");
  }
  console.log("p2p.js: waiting for an answer, late answer, no answer, addresses, who gives OK");
})().catch(e => { console.error(e); process.exit(1); });
