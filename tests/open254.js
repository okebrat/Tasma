// Called by rollback254.py. Keep one player alive while each panel version opens the same DB.
"use strict";
const [python, dir, client] = process.argv.slice(2);
const fs = require("node:fs"), path = require("node:path"), vm = require("node:vm");
const assert = require("node:assert/strict"), {execFileSync} = require("node:child_process");
const fixture = fs.readFileSync(path.join(__dirname, "p2p24.js"), "utf8");
const start = fixture.indexOf("const flush"), end = fixture.indexOf("\n(async () =>");
assert(start > 0 && end > start);
const code = fs.readFileSync(client === "old" ? path.join(dir,"old/p2p.js") :
  path.join(__dirname, "../app/static/p2p.js"), "utf8");
const viewer = vm.runInNewContext(fixture.slice(start,end) + "\nviewer", {vm, code, console});

(async () => {
  let phase = "start", sent = false, missing = false, back = false;
  const v = viewer((now,d) => {
    const x = JSON.parse(execFileSync(python,[path.join(__dirname,"rollback254.py"),dir,phase],
      {input: JSON.stringify([now,d]), encoding:"utf8"}));
    if (phase === "start") {
      assert.equal(x.peers.length,1);
      phase = "old";
    } else if (phase === "old") {
      missing = !("wait" in x);
      if (d.send.length) sent = true;
      if (x.mail.length) phase = "back";
    } else back = x.wait >= 2 && d.links === 1;
    return x;
  });
  await v.until(39000);
  assert(sent && missing && back);
  assert.equal(v.peers.state().links,1);
  assert.equal(v.made.length,1);
  console.log(client, "player survived both transitions", v.posts.map(p => p.at));
})().catch(e => { console.error(e); process.exitCode = 1; });
