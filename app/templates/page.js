/* Tasma: tells search engines about the videos of the panel on this page.
   Players from other places are skipped: nothing is read from them and nothing is sent. */
(function () {
  "use strict";
  if (window.tasmaPage) return;
  window.tasmaPage = true;
  var base = "{{base}}", ours = {{hosts}}, done = {};

  // The address of our player -> "v/…" or "s/…". Any other address -> "". Only the address of the frame is looked at, never its content
  function mine(url) {
    var a, i, h = 2166136261, m;
    try { a = new URL(url, location.href); } catch (e) { return ""; }
    m = /^\/([vs]\/[a-z0-9]+)$/.exec(a.pathname);
    for (i = 0; i < a.hostname.length; i++) h = Math.imul(h ^ a.hostname.charCodeAt(i), 16777619) >>> 0;
    return m && ours.indexOf(h) >= 0 ? m[1] : "";
  }

  // Which of our players a frame shows. A frame that is waiting to be loaded keeps the address in data-src: that counts only until another player is put in it
  function shown(f) {
    var src = f.getAttribute("src") || "", id = mine(src), host = "";
    try { host = new URL(src, location.href).hostname; } catch (e) { /* not an address */ }
    return id || (host && host !== location.hostname ? "" : mine(f.getAttribute("data-src") || ""));
  }

  function address() {
    var own = document.querySelector("link[rel=canonical]");
    return own && own.href || location.href.split("#")[0];
  }

  // The words about one video: on the page while a player with this video is there. Only what this script itself has added is ever changed or removed
  function put(id) {
    var box = done[id].box, url = box && box.querySelector('[itemprop="url"]');
    if (!box) return;
    if (url.getAttribute("href") !== address()) url.setAttribute("href", address());
    if (document.documentElement.contains(box)) return;
    if (document.querySelector('[itemprop="embedUrl"][href="' + base + "/" + id + '"]')) return;      // already described in the page itself
    document.body.appendChild(box);
  }

  function tell(id) {
    var x = new XMLHttpRequest();
    // No answer, or the server is busy for a moment: asked once more when the player is put on the page again. 404 means there is nothing to say
    x.onerror = function () { done[id].failed = true; look(); };
    x.open("GET", base + "/sitemap/" + id + ".json");
    x.onload = function () {
      var box = document.createElement("div");
      if (x.status !== 200) { if (x.status !== 404) x.onerror(); return; }
      box.setAttribute("itemscope", "");
      box.setAttribute("itemtype", "https://schema.org/VideoObject");
      box.style.position = "absolute";                      // invisible anyway, and this way it cannot move anything on the page
      box.innerHTML = JSON.parse(x.responseText).html;
      done[id].box = box;
      look();                                               // the player may have been changed while the answer was on its way
    };
    x.send();
  }

  function look() {
    var all = document.querySelectorAll("iframe"), now = {}, i, id, box;
    for (i = 0; i < all.length; i++) if ((id = shown(all[i]))) now[id] = true;
    for (id in done) {
      box = done[id].box;
      if (!now[id] && box && box.parentNode) box.parentNode.removeChild(box);
      if (!now[id] && done[id].failed) delete done[id];
    }
    for (id in now) {
      if (done[id]) put(id);
      else { done[id] = {}; tell(id); }
    }
  }
  look();
  // The player may appear, change or go away at any time: a tab, a slow script, the next page of a site that does not reload. Many changes in a row are looked at once
  var soon = 0;
  new MutationObserver(function () {
    if (!soon) soon = setTimeout(function () { soon = 0; look(); }, 300);
  }).observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ["src", "data-src"] });
})();
