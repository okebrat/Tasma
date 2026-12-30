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
const code = section("function address(", "// ---- server yetishtirolmasa") +
  section("function settle(", "function sample(") +
  section("function seekFaster(", "function open(");
function route(node) {
  return {node, spare: node === "main", more: 1,
          base: "https://" + node + ".test/hls/key/123/user/film1.1"};
}
function player(initial = "node01") {
  const s = {
    now: 1000000, cur: 0, info: route(initial), target: "main", bad: [], who: "user",
    CFG: {items: [{id: "film1"}]}, LIVE: false, Math: Object.create(Math),
    tv: {on: () => false}, document: {hidden: false}, started: false, hopping: false, trouble: 0, excused: 0, fled: 0,
    note: () => { s.told = true; }, tr: x => x, moved: (from, to, why) => { s.trace = [from.node, to.node, why]; }, spot: () => s.video.currentTime,
    wantPlay: true, bases: [], orig: null, abs: x => x, probe: d => d, calls: [],
    video: {paused: false, currentTime: 10, buffered: {length: 1, start: () => 0, end: () => 40}},
    hls: {levels: [{bitrate: 1000000}], loadLevel: 0, starts: 0, startLoad() { this.starts++; }, stopLoad() {}}, rates: [],
    setInterval(fn) { s.tick = fn; },
    fetch: async url => {
      if (!url.includes("&slow=")) s.calls.push(url);
      return {ok: true, json: () => route(s.target)};
    },
    asked: 0,
    sample: async () => {
      s.asked++;
      assert(s.rates.length, "unexpected measurement");
      const v = s.rates.shift();
      if (v === null) throw new Error("no answer");
      return v;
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
  // The panel is the spare: one comparison may be a coincidence, two in a row are not
  const s = player();
  await faster(s, 1600000, 1600000, 400000);
  assert.equal(s.info.node, "node01");
  assert.equal(s.gap, 20);
  await faster(s, 1600000, 1600000, 400000);
  assert.equal(s.info.node, "main");
  assert.equal(s.stay, 270);
  s.target = "node01";
  await tick(s, 1);
  await tick(s, 269);
  assert.equal(s.calls.length, 2);
  s.video.buffered.end = () => 21;
  await tick(s, 1);
  assert.equal(s.calls.length, 2);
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
  assert.equal(s.calls.length, 4);
  assert.equal(s.info.node, "node01");

  const once = player();
  await faster(once, 1600000, 1600000, 400000);
  once.now += 121000;                                  // too long ago to count
  await faster(once, 1600000, 1600000, 400000);
  assert.equal(once.info.node, "node01");
  const dry = player();
  dry.video.buffered.end = () => 15;                   // 5 seconds left: no time for a second look
  await faster(dry, 1600000, 1600000, 400000);
  assert.equal(dry.info.node, "main");

  // The viewer's own connection is slower than the best quality. The node is as fast as the panel: go back, do not stay for the whole film
  for (const [home, node] of [[3e6, "node01"], [1.9e6, "node01"], [1.7e6, "main"], [0.5e6, "main"]]) {
    const slow = player("main");
    slow.target = "node01";
    slow.hls.levels = [{bitrate: 4e6}];
    await tick(slow, 0);
    slow.pace = [3e6, 3e6, 3e6];
    slow.rates = [home];
    await tick(slow, 30);
    assert.equal(slow.info.node, node, "home " + home);
    assert.equal(slow.stay, node === "main" ? 60 : 30);
  }
  const resting = player("main");
  resting.target = "node01";
  resting.video.paused = true;
  resting.wantPlay = false;
  await tick(resting, 0);
  resting.rates = [2e6];
  await tick(resting, 30);
  assert.equal(resting.info.node, "node01");           // on pause too
  for (let i = 0; i < 300; i++) await tick(resting, 1);
  assert.equal(resting.calls.length, 1);               // and then it is quiet

  // An error is often the viewer's own internet: the node is asked first
  async function error(s, fatal, ...rates) {
    s.target = "main";
    const want = rates.length;
    s.rates = rates;
    s.asked = 0;
    s.hop(fatal);
    await done();
    assert.equal(s.hopping, false);
    assert.equal(s.asked, want);
  }
  const blink = player();
  blink.trouble = 2;
  await error(blink, false, 5e5);
  assert.deepEqual([blink.info.node, blink.trouble, blink.bad.length, blink.hls.starts], ["node01", 0, 0, 0]);
  blink.now += 30000;
  await error(blink, false);                           // the second error within a minute: no more questions
  assert.deepEqual([blink.info.node, blink.stay], ["main", 30]);
  blink.target = "node01";
  await tick(blink, 0);
  blink.rates = [2e6];
  await tick(blink, 30);                               // back in half a minute, although the node had an error lately
  assert.deepEqual([blink.info.node, blink.bad.length], ["node01", 0]);
  assert.deepEqual(blink.trace, ["main", "node01", "back from the spare server"]);
  assert(!blink.calls[blink.calls.length - 1].includes("not="));
  blink.now += 60000;
  await error(blink, true, null);
  assert.deepEqual([blink.info.node, blink.stay], ["main", 60]);      // again and again: the visits get rarer
  const stopped = player();
  await error(stopped, true, 5e5);
  assert.deepEqual([stopped.info.node, stopped.hls.starts], ["node01", 1]);       // loading goes on after a fatal error
  const dead = player();
  await error(dead, true, null);
  assert.equal(dead.info.node, "main");
  const hungry = player();
  hungry.video.buffered.end = () => 14;
  await error(hungry, true);
  assert.equal(hungry.info.node, "main");
  const two = player();                                // another node is not the spare: straight there
  two.target = "node02";
  two.hop(true);
  await done();
  assert.equal(two.info.node, "node02");
  assert(two.calls[0].includes("not=node01"));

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
  const fresh = player();                              // the video was made anew meanwhile: other pieces, not the same playlist
  assert.equal(fresh.alike(route("node02")), true);
  assert.equal(fresh.alike({base: "https://node02.test/hls/key/123/user/film1.2"}), false);
  console.log("player.js: spare threshold, second look, own slow internet, errors, pause, recovery and stale response OK");
}
run().catch(e => { console.error(e); process.exitCode = 1; });
