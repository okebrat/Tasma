// Execute the shipped switching functions and their 1-second callback.
// Simulate the clock, /play responses, HLS buffer and bandwidth measurements.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const src = fs.readFileSync(path.join(__dirname, "../app/static/player.js"), "utf8");
function section(first, end) {
  const a = src.indexOf("  " + first), b = src.indexOf("  " + end, a + 1);
  assert(a >= 0 && b > a, "player.js changed: " + first);
  return src.slice(a, b);
}
const code = section("function address(", "function hop(") +
  section("function settle(", "function sample(") +
  section("function seekFaster(", "function open(");
function route(node) {
  return {node, spare: node === "main", more: 1,
          base: "https://" + node + ".test/hls/key/123/user/film1.1"};
}
function player(initial = "node01") {
  const s = {
    now: 1000000, cur: 0, info: route(initial), target: "main", bad: [], who: "user",
    CFG: {items: [{id: "film1"}]}, Math: Object.create(Math),
    tv: {on: () => false}, document: {hidden: false}, started: false, hopping: false,
    wantPlay: true, bases: [], orig: null, abs: x => x, probe: d => d, calls: [],
    video: {paused: false, currentTime: 10, buffered: {length: 1, start: () => 0, end: () => 40}},
    hls: {levels: [{bitrate: 1000000}], loadLevel: 0}, rates: [],
    setInterval(fn) { s.tick = fn; },
    fetch: async url => {
      if (!url.includes("&slow=")) s.calls.push(url);
      return {ok: true, json: () => route(s.target)};
    },
    sample: async () => {
      assert(s.rates.length, "unexpected measurement");
      return s.rates.shift();
    },
  };
  s.Math.random = () => 0;
  s.Date = {now: () => s.now};
  vm.runInNewContext(code, s);
  return s;
}
const done = () => new Promise(resolve => setImmediate(resolve));
async function faster(s, ...rates) {
  s.rates = rates;
  s.seekFaster(400000);
  await done();
  assert.equal(s.trying, false);
  assert.equal(s.rates.length, 0);
}
async function tick(s, seconds) {
  s.now += seconds * 1000;
  s.tick();
  await done();
  assert.equal(s.trying, false);
}
async function run() {
  for (const rates of [[1199999], [1800000, 1800000, 1000000], [250000]]) {
    const s = player();
    await faster(s, ...rates);
    assert.equal(s.info.node, "node01");
  }
  const s = player();
  await faster(s, 1600000, 1600000, 400000);
  assert.equal(s.info.node, "main");
  assert.equal(s.stay, 270);
  s.target = "node01";
  await tick(s, 1);
  await tick(s, 269);
  assert.equal(s.calls.length, 1);
  s.video.buffered.end = () => 21;
  await tick(s, 1);
  assert.equal(s.calls.length, 1);
  s.video.buffered.end = () => 40;
  s.rates = [1499999];
  await tick(s, 1);
  assert.equal(s.info.node, "main");
  assert.equal(s.stay, 540);
  s.rates = [1600000];
  await tick(s, 270);
  assert.equal(s.info.node, "node01");
  assert.equal(s.video.currentTime, 10);
  for (let i = 0; i < 600; i++) await tick(s, 1);
  assert.equal(s.calls.length, 3);
  assert.equal(s.info.node, "node01");

  const cold = player("main");
  cold.info.more = 0;
  await tick(cold, 0);
  await tick(cold, 90); // No node available yet.
  assert.equal(cold.info.node, "main");
  cold.target = "node01";
  cold.rates = [2000000];
  await tick(cold, 29);
  assert.equal(cold.calls.length, 1);
  await tick(cold, 1);
  assert.equal(cold.info.node, "node01");

  const steady = player("node01");
  steady.target = "main";
  for (let i = 0; i < 120; i++) {
    steady.pace = [400000, 400000];
    steady.rates = [1000000];
    await tick(steady, 1);
    assert.equal(steady.info.node, "node01");
  }
  assert.equal(steady.calls.length, 2);  // probes at t=2 and t=42, next due at t=122
  const stale = player();
  stale.rates = [1800000, 1800000, 400000];
  stale.seekFaster(400000);
  stale.cur = 1;
  await done();
  assert.equal(stale.info.node, "node01");
  console.log("player.js: spare threshold, parallel recheck, cooldown, recovery and stale response OK");
}
run().catch(e => { console.error(e); process.exitCode = 1; });
