(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var S = null, main = $("main"), sheet = $("sheet"), CHUNK = 8 * 1024 * 1024;

  function el(tag, props) {
    var n = document.createElement(tag), k;
    for (k in props || {}) {
      if (k === "on") for (var e in props.on) n.addEventListener(e, props.on[e]);
      else if (k in n && k !== "style" && k !== "list") n[k] = props[k];
      else n.setAttribute(k, props[k]);
    }
    for (var i = 2; i < arguments.length; i++) [].concat(arguments[i]).forEach(function (c) {
      if (c !== null && c !== undefined && c !== false) n.append(c);
    });
    return n;
  }
  function btn(text, fn, cls, extra) { return el("button", Object.assign({ type: "button", className: cls || "", on: { click: fn } }, extra), text); }
  function toast(t) { $("toast").textContent = t; $("toast").hidden = false; clearTimeout(toast.t); toast.t = setTimeout(function () { $("toast").hidden = true; }, 4200); (sheet.open ? sheet : document.body).append($("toast")); }

  function api(method, url, data) {
    return fetch(url, { method: method, headers: { "X-Panel": "1", "Content-Type": "application/json" }, body: data ? JSON.stringify(data) : undefined })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (d) {
          if (r.status === 401) { location.reload(); throw new Error("Panelga qaytadan kiring."); }
          if (!r.ok) throw new Error(d.error || "Server javob bermadi (" + r.status + ").");
          return d;
        });
      }, function () { throw new Error("Server bilan aloqa yo‘q. Internetni tekshiring."); });
  }
  function act(p, done) { return p.then(function (d) { if (done) toast(done); return load().then(function () { return d; }); }).catch(function (e) { toast(e.message); throw e; }); }
  var quiet = function () {};

  function size(b) { return b >= 1073741824 ? (b / 1073741824).toFixed(1).replace(".", ",") + " GB" : Math.max(1, Math.round(b / 1048576)) + " MB"; }
  function span(s) {
    s = Math.round(s || 0); var h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60;
    return h ? h + " soat " + m + " daqiqa" : m ? m + " daqiqa" : s + " soniya";
  }
  function copy(text) {
    var ok = function () { toast("Nusxalandi"); };
    if (navigator.clipboard && isSecureContext) return navigator.clipboard.writeText(text).then(ok, function () { old(); });
    old();
    function old() { var t = el("textarea", { value: text }); (sheet.open ? sheet : document.body).append(t); t.select(); document.execCommand("copy"); t.remove(); ok(); }
  }
  function byId(list, id) { return list.filter(function (x) { return x.id === id; })[0]; }

  // ---- yuklash ------------------------------------------------------------------
  var ups = [], busy = false, lock = null;
  function addFiles(files, series) {
    [].forEach.call(files, function (f) { ups.push({ file: f, series: series, sent: 0, state: "wait" }); });
    pump(); draw();
  }
  async function pump() {
    if (busy) return;
    busy = true;
    try { lock = navigator.wakeLock && await navigator.wakeLock.request("screen"); } catch (e) {}
    var u;
    while ((u = ups.filter(function (x) { return x.state === "wait"; })[0])) {
      u.state = "send";
      try { await send(u); u.state = "done"; ups.splice(ups.indexOf(u), 1); }
      catch (e) { u.state = "fail"; u.error = e.message; }
      await load();
    }
    busy = false;
    if (lock) { lock.release().catch(quiet); lock = null; }
  }
  async function send(u) {
    var r = await api("POST", "/api/videos", { filename: u.file.name, size: u.file.size, series_id: u.series });
    var at = r.received, tries = 0;
    u.id = r.id; u.t0 = Date.now(); u.from = at;
    while (at < u.file.size) {
      if (u.state === "stop") throw new Error("To‘xtatildi");
      try {
        at = await put(u, at);
        tries = 0;
      } catch (e) {
        if (e.received !== undefined) { at = e.received; continue; }
        if (e.final || ++tries > 60) throw e;          // internet uzilsa, 5 daqiqagacha kutadi
        u.wait = true; draw();
        await new Promise(function (ok) { setTimeout(ok, 5000); });
      }
      u.wait = false;
    }
  }
  function put(u, at) {
    return new Promise(function (ok, no) {
      var x = new XMLHttpRequest();
      x.open("PUT", "/api/videos/" + u.id + "/data?offset=" + at);
      x.setRequestHeader("X-Panel", "1");
      x.upload.onprogress = function (e) { u.sent = at + e.loaded; meter(u); };
      x.onload = function () {
        var d = {}; try { d = JSON.parse(x.responseText); } catch (e) {}
        if (x.status === 200) return ok(d.received);
        var err = new Error(d.error || "Server javob bermadi (" + x.status + ")");
        if (x.status === 409) err.received = d.received;
        err.final = x.status === 401 || x.status === 404 || x.status === 400;
        if (x.status === 404) err.message = "Yuklash bekor qilindi";
        no(err);
      };
      x.onerror = x.ontimeout = function () { no(new Error("Internet uzildi")); };
      x.timeout = 180000;
      x.send(u.file.slice(at, at + CHUNK));
    });
  }
  function meter(u) {
    if (!u.bar || !u.bar.isConnected) return;
    var p = u.sent / u.file.size, sec = (Date.now() - u.t0) / 1000, sp = (u.sent - u.from) / Math.max(sec, 1);
    u.bar.style.width = p * 100 + "%";
    u.text.textContent = Math.floor(p * 100) + "%, " + size(sp) + "/s" + (sec > 5 ? ", " + span((u.file.size - u.sent) / sp) + " qoldi" : "");
  }
  addEventListener("beforeunload", function (e) { if (busy) { e.preventDefault(); e.returnValue = ""; } });
  function choose(series) { $("pick").onchange = function () { addFiles(this.files, series); this.value = ""; }; $("pick").click(); }

  function upRow(u) {
    u.bar = el("i"); u.text = el("span", { className: "small mute" });
    var r = el("div", { className: "item" }, el("div", { className: "pic" }), el("b", {}, u.file.name),
      u.state === "fail" ? el("span", { className: "small err" }, u.error)
        : u.wait ? el("span", { className: "small err" }, "Internet uzildi. O‘zi qayta ulanadi.")
        : u.state === "wait" ? el("span", { className: "small mute" }, "Yuklash navbatida, " + size(u.file.size)) : u.text,
      u.state === "fail" ? el("div", { className: "btns" }, btn("Davom ettirish", function () { u.state = "wait"; pump(); draw(); }),
        btn("Ro‘yxatdan olish", function () { ups.splice(ups.indexOf(u), 1); draw(); })) : el("div", { className: "lane up" }, u.bar));
    if (u.state === "send") meter(u);
    return r;
  }

  // ---- videolar -----------------------------------------------------------------
  function tracks(v) {
    return el("div", { className: "tracks" },
      el("div", { className: "v" }, v.levels.map(function (q) { return el("i", {}, q + "p"); })),
      v.audio.length ? el("div", { className: "a" }, v.audio.filter(function (a) { return !a.hidden; }).map(function (a) { return el("i", {}, a.name); })) : null);
  }
  function status(v) {
    if (v.status === "ready") return el("span", { className: "small mute" }, span(v.duration) + ", " + size(v.hls_size + (v.has_source ? v.size : 0)));
    if (v.status === "error") return el("span", { className: "small err" }, v.error);
    if (v.status === "queued") return el("span", { className: "small mute" }, "Tayyorlash navbatida");
    if (v.status === "uploading") return el("span", { className: "small err" }, "Yuklash " + Math.floor(v.received / v.size * 100) + "% da to‘xtagan. Shu faylni yana tanlang, qolgan joyidan davom etadi.");
    return el("span", { className: "small mute" }, "Tayyorlanyapti: " + Math.floor(v.progress * 100) + "%" + (v.eta ? ", taxminan " + span(v.eta) + " qoldi" : ""));
  }
  function row(v) {
    var pic = el("div", { className: "pic" });
    if (v.poster) pic.style.backgroundImage = "url('" + v.poster + "')";
    var bar = el("i"); bar.style.width = v.progress * 100 + "%";
    return el("button", { type: "button", className: "item", on: { click: function () { openVideo(v.id); } } },
      pic, el("b", {}, v.title), status(v),
      v.status === "processing" ? el("div", { className: "lane" }, bar) : v.status === "ready" ? tracks(v) : null);
  }
  function pageVideos() {
    var live = ups.map(function (u) { return u.id; });
    var list = S.videos.filter(function (v) { return !(v.status === "uploading" && live.indexOf(v.id) >= 0); });
    return [el("div", { className: "top" }, el("h1", {}, "Videolar"),
        el("div", {}, btn("Serverdagi fayllar", openImport), btn("Video yuklash", function () { choose(); }, "main"))),
      !list.length && !ups.length
        ? el("div", { className: "empty" }, el("h2", {}, "Birinchi videoni yuklang"),
            el("p", { className: "mute" }, "MP4, MKV, AVI, MOV, TS va boshqa formatlar bo‘ladi. Sifatlar va ovoz tillari o‘zi ajratiladi."))
        : el("div", { className: "rows" }, ups.map(upRow), list.map(row))];
  }

  function show(title, nodes) {
    $("sheetbody").replaceChildren(el("div", { className: "bar" }, el("h2", {}, title), btn("Yopish", function () { sheet.close(); })));
    $("sheetbody").append.apply($("sheetbody"), nodes.filter(Boolean));
    if (!sheet.open) sheet.showModal();
    sheet.scrollTop = 0;
  }
  sheet.addEventListener("close", function () { $("sheetbody").replaceChildren(); document.body.append($("toast")); draw(); });
  sheet.addEventListener("click", function (e) { if (e.target === sheet) sheet.close(); });

  function codeBox(title, text, hint) {
    return el("section", {}, el("h2", {}, title), hint && el("p", { className: "small mute" }, hint),
      el("textarea", { readOnly: true, rows: text.length > 90 ? 4 : 2, value: text, "aria-label": title, on: { focus: function () { this.select(); } } }),
      el("div", { className: "btns" }, btn("Nusxalash", function () { copy(text); }, "main")));
  }
  function frame(path) {
    return '<iframe src="' + location.origin + path + '" style="width:100%;aspect-ratio:16/9;border:0" allow="autoplay; fullscreen; picture-in-picture; encrypted-media"></iframe>';
  }
  function titleForm(val, save) {
    var i = el("input", { value: val, maxLength: 200, "aria-label": "Nomi" });
    return el("form", { className: "inline", on: { submit: function (e) { e.preventDefault(); act(save(i.value), "Saqlandi").catch(quiet); } } }, i, el("button", {}, "Saqlash"));
  }

  function openVideo(id) {
    var v = byId(S.videos, id);
    if (!v) return;
    var ready = v.status === "ready";
    show(v.title, [
      ready ? el("iframe", { src: "/v/" + id, allow: "autoplay; fullscreen", title: v.title }) : el("section", {}, status(v)),
      !ready ? null : codeBox("Saytga qo‘yish kodi", frame("/v/" + id), embedHint()),
      el("section", {}, el("h2", {}, "Nomi"), titleForm(v.title, function (t) { return api("PATCH", "/api/videos/" + id, { title: t }); })),
      ready && v.audio.length ? audioEditor(v) : null,
      ready ? codeBox("m3u8 havola", location.origin + "/v/" + id + ".m3u8", "O‘z playeringiz bo‘lsa kerak bo‘ladi. Bu ham faqat ruxsat berilgan domenlarda ishlaydi.") : null,
      el("section", {}, el("h2", {}, "Fayl"),
        el("p", { className: "small mute" }, v.filename + (ready ? ". Tayyor video " + size(v.hls_size) + (v.has_source ? ", asl fayl " + size(v.size) : ", asl fayl o‘chirilgan") : ", " + size(v.size))),
        el("div", { className: "btns" },
          v.has_source && (ready || v.status === "error") && btn("Qayta tayyorlash", function () { act(api("POST", "/api/videos/" + id + "/retry"), "Navbatga qo‘yildi").then(function () { sheet.close(); }).catch(quiet); }),
          v.has_source && ready && btn("Asl faylni o‘chirish", function () {
            if (confirm("Asl fayl o‘chirilsinmi? Video ishlayveradi, lekin uni boshqa sifatlarda qayta tayyorlab bo‘lmaydi."))
              act(api("DELETE", "/api/videos/" + id + "/source"), "Asl fayl o‘chirildi").then(function () { openVideo(id); }).catch(quiet);
          }, "danger"),
          btn("Videoni o‘chirish", function () {
            if (confirm("“" + v.title + "” butunlay o‘chirilsinmi? Uni qaytarib bo‘lmaydi."))
              act(api("DELETE", "/api/videos/" + id), "Video o‘chirildi").then(function () { sheet.close(); }).catch(quiet);
          }, "danger")))
    ]);
  }

  function audioEditor(v) {
    var list = v.audio.map(function (a) { return Object.assign({}, a); }), wrap = el("div");
    function move(i, d) { var x = list.splice(i, 1)[0]; list.splice(i + d, 0, x); paint(); }
    function paint() {
      wrap.replaceChildren.apply(wrap, list.map(function (a, i) {
        return el("div", { className: "aud" },
          el("input", { type: "radio", name: "def", checked: a.default, title: "Boshida shu ovoz yoqiladi", "aria-label": a.name + " boshida yoqilsin", on: { change: function () { list.forEach(function (x) { x.default = x === a; }); } } }),
          el("input", { value: a.name, maxLength: 80, "aria-label": i + 1 + "-ovoz nomi", on: { input: function () { a.name = this.value; } } }),
          btn("↑", function () { move(i, -1); }, "", { disabled: !i, "aria-label": "Yuqoriga" }),
          btn("↓", function () { move(i, 1); }, "", { disabled: i === list.length - 1, "aria-label": "Pastga" }),
          el("label", { className: "check small hid" }, el("input", { type: "checkbox", checked: !a.hidden, on: { change: function () { a.hidden = !this.checked; } } }), "Playerda ko‘rinsin"));
      }));
    }
    paint();
    return el("section", {}, el("h2", {}, "Ovoz tillari"),
      el("p", { className: "small mute" }, "Player menyusida shu tartibda chiqadi. Belgilangani boshida yoqiladi."), wrap,
      el("div", { className: "btns" }, btn("Ovozlarni saqlash", function () {
        act(api("PATCH", "/api/videos/" + v.id, { audio: list }), "Ovozlar saqlandi").then(function () { openVideo(v.id); }).catch(quiet);
      }, "main")));
  }

  function openImport() { importSheet(null); }
  function importSheet(series) {
    api("GET", "/api/import").then(function (d) {
      var picked = {};
      show("Serverdagi fayllar", [
        el("p", { className: "mute" }, "Katta fayllarni SFTP orqali shu papkaga tashlang: " + d.folder + ". Keyin ularni shu yerdan qo‘shing."),
        d.files.length ? el("section", {}, d.files.map(function (f) {
          return el("label", { className: "pick" }, el("input", { type: "checkbox", on: { change: function () { picked[f.name] = this.checked; } } }), el("span", {}, f.name), el("span", { className: "small mute", style: "flex:none" }, size(f.size)));
        }), el("div", { className: "btns" }, btn("Tanlanganlarni qo‘shish", function () {
          var names = d.files.map(function (f) { return f.name; }).filter(function (n) { return picked[n]; });
          if (!names.length) return toast("Avval fayllarni belgilang.");
          act(api("POST", "/api/import", { names: names, series_id: series }), "Navbatga qo‘shildi").then(function () { series ? openSeries(series) : sheet.close(); }).catch(quiet);
        }, "main"))) : el("p", {}, "Hozir papka bo‘sh.")
      ]);
    }).catch(function (e) { toast(e.message); });
  }

  // ---- seriallar ------------------------------------------------------------------
  function pageSeries() {
    var i = el("input", { placeholder: "Serial nomi", maxLength: 200, "aria-label": "Serial nomi" });
    return [el("div", { className: "top" }, el("h1", {}, "Seriallar")),
      el("form", { className: "inline", on: { submit: function (e) { e.preventDefault(); act(api("POST", "/api/series", { title: i.value }), "Serial yaratildi").then(function (d) { i.value = ""; openSeries(d.id); }).catch(quiet); } } }, i, el("button", { className: "main" }, "Yaratish")),
      el("div", { className: "rows", style: "margin-top:18px" }, S.series.map(function (s) {
        var first = s.episodes.map(function (e) { return byId(S.videos, e.video_id); }).filter(function (v) { return v && v.poster; })[0], pic = el("div", { className: "pic" });
        if (first) pic.style.backgroundImage = "url('" + first.poster + "')";
        var seasons = {}; s.episodes.forEach(function (e) { seasons[e.season] = 1; });
        return el("button", { type: "button", className: "item", on: { click: function () { openSeries(s.id); } } }, pic, el("b", {}, s.title),
          el("span", { className: "small mute" }, s.episodes.length ? Object.keys(seasons).length + " fasl, " + s.episodes.length + " qism" : "Hali qism yo‘q"));
      })),
      !S.series.length && el("p", { className: "mute", style: "padding:14px 0" }, "Serial yarating va qismlarini yuklang. Hammasi bitta havolada, bitta playerda ochiladi.")];
  }
  function openSeries(id) {
    var s = byId(S.series, id);
    if (!s) return;
    var list = s.episodes.map(function (e) { return Object.assign({}, e); }), wrap = el("div");
    function num(e, key, lab) { return el("input", { type: "number", min: 0, value: e[key], inputMode: "numeric", "aria-label": lab, on: { input: function () { e[key] = this.value; } } }); }
    function paint() {
      wrap.replaceChildren();
      if (!list.length) return wrap.append(el("p", { className: "mute" }, "Hali qism yo‘q. Fayllarni birdaniga tanlash mumkin: qism raqami fayl nomidan olinadi."));
      wrap.append(el("div", { className: "ep th" }, el("span", {}, "Fasl"), el("span", {}, "Qism"), el("span", {}, "Nomi (ixtiyoriy)")));
      list.forEach(function (e, i) {
        var v = byId(S.videos, e.video_id) || {};
        wrap.append(el("div", { className: "ep" }, num(e, "season", "Fasl"), num(e, "episode", "Qism"),
          el("input", { value: e.title, maxLength: 200, "aria-label": "Qism nomi", on: { input: function () { e.title = this.value; } } }),
          btn("×", function () { list.splice(i, 1); paint(); }, "danger", { "aria-label": "Serialdan olish" }),
          el("span", { className: "file" }, v.filename + (v.status === "ready" ? "" : v.status === "error" ? " (xato: tayyorlanmadi)" : v.status === "uploading" ? " (yuklanyapti)" : " (tayyorlanyapti)"))));
      });
    }
    paint();
    show(s.title, [
      s.episodes.length ? codeBox("Saytga qo‘yish kodi", frame("/s/" + id), embedHint("Barcha qismlar shu bitta havolada. Tayyor bo‘lgan qismlar o‘zi qo‘shiladi.")) : null,
      el("section", {}, el("h2", {}, "Qismlar"),
        el("div", { className: "btns" }, btn("Qismlarni yuklash", function () { sheet.close(); location.hash = "#videolar"; choose(id); }, "main"),
          btn("Yuklanganlardan tanlash", function () { pickVideos(id); }), btn("Serverdagi fayllar", function () { importSheet(id); })),
        wrap, list.length ? el("div", { className: "btns" }, btn("Qismlarni saqlash", function () {
          act(api("PATCH", "/api/series/" + id, { episodes: list }), "Qismlar saqlandi").then(function () { openSeries(id); }).catch(quiet);
        }, "main")) : null),
      list.some(function (e) { return (byId(S.videos, e.video_id) || {}).status === "ready"; }) ? el("section", {}, el("h2", {}, "Ko‘rib chiqish"), el("iframe", { src: "/s/" + id, allow: "autoplay; fullscreen", title: s.title, loading: "lazy" })) : null,
      el("section", {}, el("h2", {}, "Nomi"), titleForm(s.title, function (t) { return api("PATCH", "/api/series/" + id, { title: t }); })),
      el("div", { className: "btns" }, btn("Serialni o‘chirish", function () {
        if (confirm("“" + s.title + "” seriali o‘chirilsinmi? Videolarning o‘zi “Videolar” bo‘limida qoladi."))
          act(api("DELETE", "/api/series/" + id), "Serial o‘chirildi").then(function () { sheet.close(); }).catch(quiet);
      }, "danger"))
    ]);
  }
  function pickVideos(sid) {
    var used = {}, picked = {};
    byId(S.series, sid).episodes.forEach(function (e) { used[e.video_id] = 1; });
    var free = S.videos.filter(function (v) { return !used[v.id]; }).reverse();
    show("Yuklangan videolar", [free.length ? el("section", {}, free.map(function (v) {
      return el("label", { className: "pick" }, el("input", { type: "checkbox", on: { change: function () { picked[v.id] = this.checked; } } }), el("span", {}, v.title));
    }), el("div", { className: "btns" }, btn("Serialga qo‘shish", function () {
      act(api("POST", "/api/series/" + sid + "/add", { videos: free.map(function (v) { return v.id; }).filter(function (x) { return picked[x]; }) }), "Qo‘shildi").then(function () { openSeries(sid); }).catch(quiet);
    }, "main"), btn("Orqaga", function () { openSeries(sid); }))) : el("section", {}, el("p", {}, "Boshqa video yo‘q."), el("div", { className: "btns" }, btn("Orqaga", function () { openSeries(sid); })))]);
  }

  // ---- domenlar ----------------------------------------------------------------------
  var srv = { domain: "", email: "", text: "", error: "", busy: false };
  function pageDomains() {
    var i = el("input", { placeholder: "sayt.uz", inputMode: "url", autocapitalize: "none", autocomplete: "off", spellcheck: false, "aria-label": "Ruxsat beriladigan sayt" });
    return [el("div", { className: "top" }, el("h1", {}, "Domenlar")),
      el("section", { id: "sites", className: "block" }, el("h2", {}, "Video ochiladigan saytlar"),
        el("p", { className: "small mute" }, "Video faqat shu saytlarda ko‘rinadi. sayt.uz qo‘shilsa, www.sayt.uz va m.sayt.uz ham ishlaydi."),
        el("form", { className: "inline", on: { submit: function (e) { e.preventDefault(); act(api("POST", "/api/domains", { domain: i.value }), "Domen qo‘shildi").then(function () { i.value = ""; draw(true); }).catch(quiet); } } }, i, el("button", { className: "main" }, "Qo‘shish")),
        el("div", {}, S.domains.length ? S.domains.map(function (d) {
          return el("div", { className: "line" }, el("b", {}, d), btn("O‘chirish", function () {
            if (confirm(d + " olib tashlansinmi? U yerda videolar ochilmay qoladi.")) act(api("DELETE", "/api/domains/" + encodeURIComponent(d)), "Domen olib tashlandi").catch(quiet);
          }, "danger"));
        }) : el("p", { className: "mute" }, "Hali sayt yo‘q. Hozircha videolar faqat shu panelda ochiladi."))),
      serverBlock()];
  }

  // Serverning o'z domeni: panel va player shu manzilda turadi
  function serverBlock() {
    var s = S.server, live = s.https, d = el("input", { value: srv.domain, placeholder: "video.sayt.uz", inputMode: "url", autocapitalize: "none", autocomplete: "off", spellcheck: false, disabled: srv.busy, on: { input: function () { srv.domain = this.value; } } }),
      m = el("input", { type: "email", value: srv.email, placeholder: "email@sayt.uz", autocomplete: "email", disabled: srv.busy, on: { input: function () { srv.email = this.value; } } });
    var form = el("form", { id: "server", className: "stack", on: { submit: function (e) { e.preventDefault(); connect(live); } } },
      el("ol", { className: "small mute" }, el("li", {}, "Domen sozlamalarida A yozuvini qo‘shing" + (s.ip ? ", qiymati: " + s.ip : " va uni shu serverning IP manziliga yo‘naltiring") + "."),
        el("li", {}, "Domenni shu yerga yozib, “Ulash”ni bosing. SSL sertifikat o‘zi olinadi.")),
      el("label", {}, "Domen", d), el("label", {}, "Email, SSL xabarlari uchun (ixtiyoriy)", m),
      srv.error && el("p", { className: "err", role: "alert" }, srv.error),
      srv.text && el("p", { role: "status" }, srv.text),
      el("div", {}, el("button", { className: live ? "" : "main", disabled: srv.busy }, srv.busy ? "Ulanyapti…" : "Ulash")));
    return el("section", { className: "block" }, el("h2", {}, "Serverning o‘z domeni"),
      live ? el("p", {}, el("b", {}, s.domain), " ulangan, HTTPS ishlayapti.")
        : el("p", { className: "small mute" }, "Panel va player shu manzilda turadi. Hozir HTTPS yo‘q, shuning uchun video HTTPS saytlarda ochilmaydi va parol himoyasiz uzatiladi."),
      live && !srv.busy && !srv.error ? el("details", {}, el("summary", {}, "Domenni almashtirish"), form) : form);
  }
  async function connect(live) {
    if (live && !confirm("Domen almashsa, saytlarga oldin qo‘yilgan player kodlari ishlamay qoladi va ularni yangilash kerak bo‘ladi. Davom etilsinmi?")) return;
    var end = Date.now() + 300000, d, r, j;
    srv.busy = true; srv.error = ""; srv.text = "Tekshirilyapti…"; draw(true);
    try {
      d = (await api("POST", "/api/server", { domain: srv.domain, email: srv.email })).domain;
      srv.text = "SSL sertifikat olinyapti. Bu bir daqiqacha davom etadi, sahifani yopmang."; draw(true);
      while (Date.now() < end) {
        await new Promise(function (ok) { setTimeout(ok, 2500); });
        try {
          r = await fetch("/api/server", { cache: "no-store", redirect: "manual" });
          if (r.type === "opaqueredirect") return go(d);            // server HTTPS'ga o'tdi
          j = r.ok ? (await r.json()).job : { state: "running" };
        } catch (e) {                                              // eski manzil yopildi, yangisi ochilganmi?
          try { await fetch("https://" + d + "/static/panel.css", { mode: "no-cors", cache: "no-store" }); return go(d); } catch (x) { continue; }
        }
        if (j.state === "ok") return go(d);
        if (j.state === "error") throw new Error(j.message);
      }
      throw new Error("Domen 5 daqiqada ulanmadi. Serverda “sudo tasma logs” buyrug‘i sababini ko‘rsatadi.");
    } catch (e) { srv.busy = false; srv.text = ""; srv.error = e.message; draw(true); }
  }
  function go(d) { srv.text = "Tayyor. Yangi manzil ochilyapti, parolni qayta kiriting: https://" + d; draw(true); setTimeout(function () { location.href = "https://" + d + "/"; }, 1500); }
  function embedHint(text) {
    return !S.server.https ? "Avval “Domenlar” bo‘limida serverning o‘z domenini ulang: HTTPS saytlarda HTTP video ochilmaydi."
      : !S.domains.length ? "Avval “Domenlar” bo‘limida saytingizni qo‘shing, aks holda video ochilmaydi." : text || "";
  }

  // ---- sozlamalar ----------------------------------------------------------------------
  function pageSettings() {
    var st = S.settings;
    function save(d) { return act(api("PATCH", "/api/settings", d), "Saqlandi").catch(quiet); }
    function select(key, opts) {
      return el("select", { id: "f-" + key, on: { change: function () { var d = {}; d[key] = this.value; save(d); } } }, opts.map(function (o) { return el("option", { value: o[0], selected: String(st[key]) === String(o[0]) }, o[1]); }));
    }
    var o1 = el("input", { type: "password", autocomplete: "current-password" }), o2 = el("input", { type: "password", autocomplete: "new-password", minLength: 10 });
    return [el("div", { className: "top" }, el("h1", {}, "Sozlamalar")),
      el("div", { className: "field" }, el("h2", {}, "Tayyorlanadigan sifatlar"),
        el("p", { className: "small mute" }, "Videoning o‘z sifati doim qoladi. Undan pastdagilardan qaysilari kerakligini belgilang. Yangi yuklangan videolarga ta’sir qiladi."),
        el("div", { className: "checks" }, [1440, 1080, 720, 480, 360, 240].map(function (q) {
          return el("label", {}, el("input", { type: "checkbox", checked: st.qualities.indexOf(q) >= 0, on: { change: function () {
            save({ qualities: st.qualities.filter(function (x) { return x !== q; }).concat(this.checked ? q : []) }); } } }), q + "p");
        }))),
      el("div", { className: "field" }, el("label", { htmlFor: "f-preset" }, el("h2", {}, "Tayyorlash tezligi")),
        select("preset", [["ultrafast", "Eng tez, sifati pastroq"], ["veryfast", "Tez (tavsiya etiladi)"], ["faster", "O‘rtacha"], ["medium", "Sekin, sifati yaxshiroq"]])),
      el("div", { className: "field" }, el("label", { htmlFor: "f-default_lang" }, el("h2", {}, "Boshida yoqiladigan ovoz")),
        select("default_lang", [["", "Fayldagi asosiy ovoz"], ["uz", "O‘zbekcha, bo‘lsa"], ["ru", "Ruscha, bo‘lsa"], ["en", "Inglizcha, bo‘lsa"], ["tr", "Turkcha, bo‘lsa"]])),
      el("div", { className: "field" }, el("label", { htmlFor: "f-link_hours" }, el("h2", {}, "Video havolasining muddati")),
        el("p", { className: "small mute" }, "Nusxalab olingan m3u8 manzil shu vaqtdan keyin o‘chadi. Tomoshabinga sezilmaydi: player o‘zi yangilaydi."),
        select("link_hours", [[2, "2 soat"], [6, "6 soat"], [12, "12 soat"], [24, "24 soat"]])),
      el("div", { className: "field" }, el("label", { className: "check" }, el("input", { type: "checkbox", checked: st.keep_source, on: { change: function () { save({ keep_source: this.checked }); } } }), el("h2", {}, "Asl faylni saqlab qolish")),
        el("p", { className: "small mute" }, "O‘chirib qo‘ysangiz, video tayyor bo‘lgach yuklangan fayl o‘chadi va diskda joy tejaladi, lekin uni qayta tayyorlab bo‘lmaydi.")),
      el("form", { className: "field", on: { submit: function (e) { e.preventDefault(); act(api("POST", "/api/password", { old: o1.value, new: o2.value }), "Parol almashtirildi").then(function () { o1.value = o2.value = ""; }).catch(quiet); } } },
        el("h2", {}, "Parolni almashtirish"), el("label", {}, "Hozirgi parol", o1), el("label", {}, "Yangi parol, kamida 10 belgi", o2), el("div", {}, el("button", {}, "Parolni almashtirish"))),
      el("div", { className: "field", style: "border:0" }, el("div", {}, btn("Paneldan chiqish", function () { api("POST", "/logout").then(function () { location.reload(); }).catch(function (e) { toast(e.message); }); }))),
      el("p", { className: "small mute" }, "Diskda " + size(S.disk.free) + " bo‘sh joy bor.")];
  }

  // ---- chizish ----------------------------------------------------------------------------
  var PAGES = { videolar: pageVideos, seriallar: pageSeries, domenlar: pageDomains, sozlamalar: pageSettings }, drawn = "";
  function draw(force) {
    if (!S || (sheet.open && force !== true)) return;
    var page = PAGES[location.hash.slice(1)] ? location.hash.slice(1) : "videolar";
    var key = page + JSON.stringify([S, ups.map(function (u) { return [u.file.name, u.state, u.wait, u.error]; })]);
    // Maydon to'ldirilayotganda sahifa qayta chizilmaydi
    var a = document.activeElement, typing = drawn.indexOf(page) === 0 && a && main.contains(a) && /INPUT|SELECT/.test(a.tagName) && a.type !== "checkbox";
    if (force !== true && (key === drawn || (typing && a.value))) return;
    drawn = key;
    var y = scrollY;
    main.replaceChildren.apply(main, PAGES[page]().filter(Boolean));
    scrollTo(0, y);
    document.querySelectorAll("#nav a").forEach(function (l) { l.hash === "#" + page ? l.setAttribute("aria-current", "page") : l.removeAttribute("aria-current"); });
    var used = 1 - S.disk.free / S.disk.total, bar = el("i"); bar.style.width = used * 100 + "%";
    $("disk").replaceChildren(el("div", { className: "meter" }, bar), el("span", { className: "small mute" }, size(S.disk.free) + " bo‘sh"));
  }
  function load() {
    return api("GET", "/api/state").then(function (d) {
      d.disk.free = Math.round(d.disk.free / 1e8) * 1e8;       // mayda o'zgarishda qayta chizilmasin
      if (S) d.videos.forEach(function (v) { var o = byId(S.videos, v.id); if (o && o.poster && v.poster && o.poster.split("/")[4] === v.poster.split("/")[4] && o.poster.split("?")[1] === v.poster.split("?")[1] && +o.poster.split("/")[3] > Date.now() / 1000 + 1800) v.poster = o.poster; });
      S = d; draw();
    });
  }
  (function tick() {
    load().catch(quiet).then(function () {
      var hot = S && S.videos.some(function (v) { return v.status === "processing" || v.status === "queued"; });
      setTimeout(tick, document.hidden ? 15000 : hot || busy ? 3000 : 10000);
    });
  })();
  addEventListener("hashchange", function () { scrollTo(0, 0); draw(true); });
  main.addEventListener("dragover", function (e) { e.preventDefault(); main.classList.add("drop"); });
  main.addEventListener("dragleave", function () { main.classList.remove("drop"); });
  main.addEventListener("drop", function (e) { e.preventDefault(); main.classList.remove("drop"); if (e.dataTransfer.files.length) { location.hash = "#videolar"; addFiles(e.dataTransfer.files); } });
})();
