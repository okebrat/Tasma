// Only the network and media boundary are simulated. Use real player.js handlers.
// The top-level resume tests require this bookmark. A guest iframe may
// legitimately have no third-party storage. Keep its media fixture running.
try {
  localStorage.setItem("tasma:pos:v1", "120");
} catch (error) {
  if (window === window.top || error.name !== "SecurityError") throw error;
}
window.calls = 0;
window.pending = [];
window.loads = [];
window.clock = 100000;
Date.now = () => clock;
const interval = window.setInterval;
window.setInterval = (fn, ms) => {
  if (fn.name === "kick") window.tick = () => { clock += 3000; fn(); };
  else return interval(fn, ms);
};
let stopped = true, t = 0;
if (!window.clip) Object.defineProperties(HTMLMediaElement.prototype, {
  duration: {get: () => 1000},
  paused: {get: () => stopped},
  currentTime: {get: () => t, set: x => {t = x;}},
  play: {value() {
    calls++;
    if (window.denied) return Promise.reject(new DOMException("blocked", "NotAllowedError"));
    stopped = false;
    for (const event of ["play","playing"]) this.dispatchEvent(new Event(event));
    return Promise.resolve();
  }},
  pause: {value() {
    if (!stopped) { stopped = true; this.dispatchEvent(new Event("pause")); }
  }}
});
window.Hls = class {
  static Events = new Proxy({}, {get: (_, name) => name});
  static isSupported() { return true; }
  constructor(config) {
    window.h = this;
    this.config = config;
    this.events = {};
    this.levels = []; this.audioTracks = [];
  }
  on(name, f) { (this.events[name] ||= []).push(f); }
  fire(name) { this.events[name].forEach(f => f(name, {frag:{type:"main",sn:1}})); }
  ready() { this.fire("MEDIA_ATTACHED"); this.fire("MANIFEST_PARSED"); }
  attachMedia(video) {
    if (window.clip) {
      const bytes = Uint8Array.from(atob(window.clip), c => c.charCodeAt(0));
      video.src = URL.createObjectURL(new Blob([bytes], {type:"video/webm"}));
    } else { t = 0; stopped = true; }
  }
  loadSource(url) { this.url = url; }
  startLoad(pos) { loads.push(pos); }
  destroy() { this.events = {}; }
};
window.fetch = url => !url.startsWith("/play/") ? Promise.resolve(new Response("")) :
  new Promise(resolve => pending.push(status => {
    const id = url.split("?")[0].split("/").pop();
    resolve(Response.json({src:"/"+id+".m3u8", base:"/hls/"+id, levels:[{q:720,w:1280,avg:1000000}],
      node:"main", poster:"", audio:[], subs:[], skips:{}, ttl:3600, more:0}, {status}));
  }));
window.answer = (n, status=200) => pending[n](status);
