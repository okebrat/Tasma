// Run node --test tests/wait252.js. Reuse the existing offline RTC and clock.
"use strict";
const fs = require("node:fs"), path = require("node:path"), vm = require("node:vm");
const test = require("node:test"), assert = require("node:assert/strict");
const fixture = fs.readFileSync(path.join(__dirname, "p2p24.js"), "utf8");
const end = fixture.indexOf("\n(async () =>");
assert(end > 0);
const viewer = vm.runInNewContext(fixture.slice(0, end) + "\nviewer", { require, __dirname, console });
const B = "b".repeat(16);

function start(extra, answer = false) {
  return viewer((now, d) => ({
    peers: now < 6000 && !d.known.length ? [B] : [],
    mail: answer && now >= 45000 && now < 105000 ? [[B, JSON.stringify({r:"v=0\r\n"})]] : [],
    next: 50, ...extra
  }));
}

for (const extra of [{wait: 52}, {}, {wait: 86400}]) {
  test("unanswered " + JSON.stringify(extra), async () => {
    const v = start(extra);
    await v.until(6000);
    assert.equal(v.peers.state().known, 1);
    await v.until(78000); // first request at 5s, maximum panel wait 52s + 20s grace
    console.log(extra, v.posts.map(p => p.at), v.peers.state().known);
    assert.equal(v.peers.state().known, 0);
    assert.equal(v.made[0].closed, true);
  });
}
for (const extra of [{wait: 42}, {}]) {
  test("answer ready after 40s " + JSON.stringify(extra), async () => {
    const v = start(extra, true);
    await v.until(60000);
    console.log(extra, v.posts.map(p => p.at), v.peers.state().links);
    assert.equal(v.peers.state().links, 1);
  });
}
