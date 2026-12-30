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
  console.log("p2p.js: waiting for an answer, late answer, no answer, addresses OK");
})().catch(e => { console.error(e); process.exit(1); });
