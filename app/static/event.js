// Vebinar sahifasi: player, boshlanishigacha qolgan vaqt, suhbat, savollar, so'rovnomalar va qo'l ko'tarish
(function () {
  "use strict";
  var CFG = window.CFG, L = CFG.t || {}, $ = function (id) { return document.getElementById(id); };
  function tr(s) {
    var a = arguments;
    return (L[s] || s).replace(/::\d$/, "").replace(/\{(\d)\}/g, function (_, n) { return a[+n + 1]; });
  }
  function el(tag, props) {
    var n = document.createElement(tag);
    for (var k in props || {}) {
      if (k === "on") for (var e in props.on) n.addEventListener(e, props.on[e]);
      else if (props[k] !== null && props[k] !== undefined) n[k] = props[k];
    }
    for (var i = 2; i < arguments.length; i++) [].concat(arguments[i]).forEach(function (c) { if (c !== null && c !== undefined && c !== false) n.append(c.nodeType ? c : String(c)); });
    return n;
  }
  function mem(key, val) {
    try {
      if (val === undefined) return localStorage.getItem("tasma:" + key);
      localStorage.setItem("tasma:" + key, val);
    } catch (e) { return null; }
  }
  var who = mem("who");
  if (!who || !/^[a-z0-9]{8,24}$/.test(who)) { who = (Math.random().toString(36) + Math.random().toString(36)).replace(/[^a-z0-9]/g, "").slice(0, 16); mem("who", who); }
  var items = {}, rev = 0, liked = {}, polls = [], hand = false, join = "", tab = CFG.chat ? "chat" : CFG.ask ? "ask" : "polls", seen = { chat: 0, ask: 0 }, busy = false;

  // ---- vaqt -----------------------------------------------------------------------
  function two(n) { return ("0" + n).slice(-2); }
  function clock(t, day) {                                    // brauzerlar hamma tilda oy nomini to'g'ri yozmaydi: raqamlar bilan
    var d = new Date(t * 1000), hm = two(d.getHours()) + ":" + two(d.getMinutes());
    return day ? two(d.getDate()) + "." + two(d.getMonth() + 1) + "." + d.getFullYear() + ", " + hm : hm;
  }
  // Boshlanishigacha qolgan vaqtni playerning o'zi ko'rsatadi va vaqti kelganda o'zi ochadi: bu yerda faqat sana
  function head() {
    $("when").textContent = CFG.at ? tr("Starts: {0}", clock(CFG.at, true)) : "";
    $("about").textContent = CFG.about || ""; $("about").hidden = !CFG.about;
  }
  head();
  $("over").textContent = tr("The webinar is over. Thank you for taking part!");

  // ---- bo'limlar ------------------------------------------------------------------
  function tabs() {
    var TABS = [["chat", tr("Chat"), CFG.chat], ["ask", tr("Questions"), CFG.ask], ["polls", tr("Polls"), true]];
    $("tabs").replaceChildren.apply($("tabs"), TABS.filter(function (t) { return t[2] && (t[0] !== "polls" || polls.length); }).map(function (t) {
      var n = t[0] === "polls" ? polls.filter(function (p) { return p.open && p.mine === null; }).length : count(t[0]) - (tab === t[0] ? count(t[0]) : seen[t[0]]);
      return el("button", { type: "button", role: "tab", ariaSelected: String(tab === t[0]), on: { click: function () { tab = t[0]; paint(); } } }, t[1], n > 0 ? el("span", { className: "n" }, "(" + n + ")") : null);
    }));
    $("side").hidden = !$("tabs").children.length && !CFG.hands;
  }
  function count(kind) { return Object.keys(items).filter(function (k) { return items[k].kind === kind; }).length; }
  function list(kind) {
    return Object.keys(items).map(function (k) { return items[k]; }).filter(function (m) { return m.kind === kind; });
  }
  function paint() {
    var stick = $("list").scrollHeight - $("list").scrollTop - $("list").clientHeight < 40;
    if (tab !== "polls") seen[tab] = count(tab);
    tabs();
    $("list").hidden = tab === "polls"; $("poll").hidden = tab !== "polls";
    $("write").hidden = tab === "polls";
    $("text").placeholder = tab === "ask" ? tr("Your question") : tr("Message");
    $("send").textContent = tab === "ask" ? tr("Ask") : tr("Send");
    if (tab === "chat") {
      var chat = list("chat").sort(function (a, b) { return a.id - b.id; });
      $("list").replaceChildren.apply($("list"), chat.length ? chat.map(function (m) {
        return el("div", { className: "msg" + (m.mine ? " mine" : "") + (m.host ? " host" : "") }, m.host ? el("b", { className: "badge" }, tr("Host")) : el("b", {}, m.name), el("time", {}, clock(m.at)), el("p", {}, m.host ? linked(m.text) : m.text));
      }) : [el("p", { className: "empty" }, tr("No messages yet. Write the first one."))]);
      if (stick) $("list").scrollTop = $("list").scrollHeight;
    } else if (tab === "ask") {
      var qs = list("ask").sort(function (a, b) { return (a.state === "answered") - (b.state === "answered") || b.likes - a.likes || a.id - b.id; });
      $("list").replaceChildren.apply($("list"), qs.length ? qs.map(function (m) {
        return el("div", { className: "ask" + (m.state === "answered" ? " answered" : "") },
          el("div", { className: "msg" + (m.mine ? " mine" : "") }, el("b", {}, m.name), m.state === "answered" ? el("span", { className: "done" }, tr("Answered")) : null, el("p", {}, m.text),
            m.answer ? el("div", { className: "msg host reply" }, el("b", { className: "badge" }, tr("Host's answer")), el("p", {}, linked(m.answer))) : null),
          el("button", { type: "button", className: "like", ariaPressed: String(!!liked[m.id]), ariaLabel: tr("I want to know this too"), disabled: !!liked[m.id] || m.mine, on: { click: function () { send({ do: "like", id: m.id }).then(function () { liked[m.id] = true; paint(); }); } } }, "▲ " + m.likes));
      }) : [el("p", { className: "empty" }, tr("No questions yet. Ask yours."))]);
    } else {
      $("poll").replaceChildren.apply($("poll"), polls.slice().reverse().map(function (p) {
        var total = p.counts.reduce(function (a, b) { return a + b; }, 0), show = p.mine !== null || !p.open;
        return el("div", { className: "card" }, el("h3", {}, p.question), p.options.map(function (o, i) {
          var share = total ? Math.round(p.counts[i] * 100 / total) : 0;
          return el("button", { type: "button", className: "opt", ariaPressed: String(p.mine === i), disabled: !p.open, on: { click: function () { send({ do: "vote", id: p.id, choice: i }).then(function () { p.mine = i; pull(); }); } } },
            show ? el("i", { style: "width:" + share + "%" }) : null, el("span", {}, o), show ? el("em", {}, share + "%") : null);
        }), el("p", { className: "note" }, p.open ? (p.mine === null ? tr("Choose an answer.") : tr("Your answer is counted. You can change it while the poll is open.")) : tr("The poll is closed. Votes: {0}", total)));
      }));
    }
    $("hand").hidden = !CFG.hands || !!CFG.end;                 // vebinar tugagach qo'l ko'tarishning ma'nosi yo'q
    $("hand").setAttribute("aria-pressed", String(hand));
    $("hand").textContent = hand ? tr("Lower my hand") : tr("Raise my hand");
    $("invite").hidden = !join;                                  // boshlovchi efirga chaqirdi: mehmon sahifasi yangi varaqda ochiladi
    if (join) {
      $("invite").firstChild.textContent = tr("The host invites you to speak on air. You will need a camera and a microphone.");
      $("go").textContent = tr("Join the broadcast");
      $("go").href = join + "?n=" + encodeURIComponent(mem("name") || "");
    }
  }

  // Faqat boshlovchining xabaridagi havola bosiladigan bo'ladi: tomoshabinlar yozgani oddiy matn qoladi
  function linked(text) {
    var out = [], last = 0, re = /https?:\/\/[^\s<>"']+/g, m;
    while ((m = re.exec(text))) {
      var url = m[0].replace(/[.,;:!?)]+$/, "");
      out.push(text.slice(last, m.index), el("a", { href: url, target: "_blank", rel: "noopener noreferrer nofollow" }, url));
      last = m.index + url.length;
    }
    out.push(text.slice(last));
    return out;
  }
  // Boshlovchi vebinarni tugatgan: yozish yopiladi
  function over() {
    var done = !!CFG.end;
    $("over").hidden = !done;
    $("write").classList.toggle("closed", done);
    $("text").disabled = $("send").disabled = $("name").disabled = done;
    if (done) say("");
  }

  // ---- server bilan ---------------------------------------------------------------
  function say(text, bad) { $("said").textContent = text || ""; $("said").className = "note" + (bad ? " err" : ""); }
  function send(d) {
    d.t = CFG.token; d.w = who;
    return fetch("/e/" + CFG.id + "/do", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) })
      .then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j.error || tr("Something went wrong. Try again.")); return j; }); })
      .catch(function (e) { say(e.message === "Failed to fetch" ? tr("No connection. Try again.") : e.message, true); throw e; });
  }
  function pull() {
    if (busy) return;
    busy = true;
    fetch("/e/" + CFG.id + "/feed?t=" + encodeURIComponent(CFG.token) + "&w=" + who + "&since=" + rev, { cache: "no-store" }).then(function (r) {
      if (r.status === 404) { location.reload(); throw new Error(); }
      return r.json();
    }).then(function (d) {
      d.items.forEach(function (m) { if (m.gone) delete items[m.id]; else items[m.id] = m; });
      rev = d.rev; polls = d.polls; hand = d.hand; join = d.join || "";
      if (d.ev && JSON.stringify(d.ev) !== JSON.stringify({ at: CFG.at, about: CFG.about, chat: CFG.chat, ask: CFG.ask, hands: CFG.hands, end: CFG.end })) {      // boshlovchi sozlamani o'zgartirdi
        Object.assign(CFG, d.ev); head(); over();
        if (tab === "chat" && !CFG.chat || tab === "ask" && !CFG.ask) tab = CFG.chat ? "chat" : CFG.ask ? "ask" : "polls";
      }
      d.liked.forEach(function (id) { liked[id] = true; });
      paint();
      if (d.more) setTimeout(pull, 50);
    }).catch(function () {}).finally(function () { busy = false; });
  }
  setInterval(function () { if (!document.hidden) pull(); }, 2500);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) pull(); });

  // ---- yozish ---------------------------------------------------------------------
  $("name").placeholder = tr("Your name"); $("name").value = mem("name") || "";
  $("name").setAttribute("aria-label", tr("Your name")); $("text").setAttribute("aria-label", tr("Message"));
  function named() {
    var n = $("name").value.trim();
    if (!n) { say(tr("Write your name."), true); $("name").focus(); return ""; }
    mem("name", n);
    return n;
  }
  $("text").addEventListener("input", function () { this.style.height = "auto"; this.style.height = Math.min(this.scrollHeight, 120) + "px"; });
  $("text").addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("write").requestSubmit ? $("write").requestSubmit() : $("send").click(); } });
  $("write").addEventListener("submit", function (e) {
    e.preventDefault();
    var name = named(), text = $("text").value.trim();
    if (!name || !text) return;
    $("send").disabled = true;
    send({ do: tab, name: name, text: text }).then(function () { $("text").value = ""; $("text").style.height = "auto"; say(tab === "ask" ? tr("Your question has been sent.") : ""); pull(); })
      .catch(function () {}).finally(function () { $("send").disabled = false; });
  });
  $("hand").addEventListener("click", function () {
    var up = !hand, name = up ? named() : "";
    if (up && !name) { if (tab === "polls") { tab = CFG.chat ? "chat" : "ask"; paint(); $("name").focus(); } return; }
    send({ do: "hand", up: up, name: name }).then(function () { hand = up; paint(); say(up ? tr("The host sees that you raised your hand.") : ""); });
  });
  paint();
  over();
  pull();
})();
