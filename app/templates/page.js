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

  function tell(id) {
    var x = new XMLHttpRequest();
    x.open("GET", base + "/sitemap/" + id + ".json");
    x.onload = function () {
      var own = document.querySelector("link[rel=canonical]"), box = document.createElement("div");
      if (x.status !== 200 || document.querySelector('[itemprop="embedUrl"][href="' + base + "/" + id + '"]')) return;      // already described in the page itself
      box.setAttribute("itemscope", "");
      box.setAttribute("itemtype", "https://schema.org/VideoObject");
      box.style.position = "absolute";                      // invisible anyway, and this way it cannot move anything on the page
      box.innerHTML = JSON.parse(x.responseText).html;
      box.querySelector('[itemprop="url"]').setAttribute("href", own && own.href || location.href.split("#")[0]);
      document.body.appendChild(box);
    };
    x.send();
  }

  function look() {
    var all = document.querySelectorAll("iframe"), i, id;
    for (i = 0; i < all.length; i++) {
      id = mine(all[i].getAttribute("src") || "") || mine(all[i].getAttribute("data-src") || "");
      if (id && !done[id]) { done[id] = true; tell(id); }
    }
  }
  look();
  // The player may appear at any time: a tab, a slow script, the next page of a site that does not reload. Many changes in a row are looked at once
  var soon = 0;
  new MutationObserver(function () {
    if (!soon) soon = setTimeout(function () { soon = 0; look(); }, 300);
  }).observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ["src", "data-src"] });
})();
