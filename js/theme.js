/* THE HOUSE LIGHTS (the Janitor, 2026-10-03: "Dark, with a toggle"; then "Make the light/dark mode default to
   the user's system setting"; 2026-10-05: "House up/down/auto takes a lot of real estate" -> one icon button).
   Loaded in <head> before the stylesheet paints anything, so no visitor sees a flash of the wrong theme. Until a
   visitor chooses, the lights follow their device ("auto": style.css carries the light tokens under
   prefers-color-scheme); "down" (dark) and "up" (light) are their own choices, remembered in this browser only
   (localStorage). A browser that refuses storage simply follows its device every time.
   The switch is ONE square button in the masthead's corner. Its icon shows the lights as they are set (a moon for
   down, a sun for up, a half-lit disc for auto); each press moves to the next setting, auto -> down -> up -> auto.
   Its accessible name says the current setting and what a press does. */
(function () {
  var KEY = "museum-house-lights";
  var MODES = ["auto", "down", "up"];
  var NAMES = { down: "down (dark)", up: "up (light)", auto: "auto (follows this device)" };
  var SVG = "http://www.w3.org/2000/svg";
  var ICONS = {
    down: [["path", { d: "M12.5 9.6A5 5 0 0 1 6.4 3.5a5 5 0 1 0 6.1 6.1z" }]],
    up: [["circle", { cx: "8", cy: "8", r: "2.75" }],
         ["path", { d: "M8 1.5v1.5M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1.06 1.06M11.54 11.54l1.06 1.06M3.4 12.6l1.06-1.06M11.54 4.46l1.06-1.06" }]],
    auto: [["circle", { cx: "8", cy: "8", r: "5.5" }],
           ["path", { d: "M8 2.5a5.5 5.5 0 0 0 0 11z", "class": "fill" }]]
  };
  var root = document.documentElement;

  function saved() {
    try {
      var v = window.localStorage.getItem(KEY);
      return MODES.indexOf(v) >= 0 ? v : "auto";
    } catch (e) {
      return "auto";
    }
  }
  function apply(mode) { root.setAttribute("data-theme", mode); }
  function remember(mode) {
    try { window.localStorage.setItem(KEY, mode); } catch (e) { /* storage refused: the choice lasts this page only */ }
  }
  function next(mode) { return MODES[(MODES.indexOf(mode) + 1) % MODES.length]; }

  apply(saved());

  function icon(mode) {
    var svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("viewBox", "0 0 16 16");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    ICONS[mode].forEach(function (part) {
      var el = document.createElementNS(SVG, part[0]);
      for (var k in part[1]) el.setAttribute(k, part[1][k]);
      svg.appendChild(el);
    });
    return svg;
  }

  function mount() {
    var inner = document.querySelector("header.masthead .inner");
    if (!inner || inner.querySelector(".house-lights")) return;
    var b = document.createElement("button");
    b.type = "button";
    b.className = "house-lights";
    function sync() {
      var current = root.getAttribute("data-theme") || "auto";
      var label = "House lights: " + NAMES[current] + ". Press for " + NAMES[next(current)] + ".";
      b.setAttribute("aria-label", label);
      b.title = label;
      b.setAttribute("data-mode", current);
      while (b.firstChild) b.removeChild(b.firstChild);
      b.appendChild(icon(current));
    }
    b.addEventListener("click", function () {
      var mode = next(root.getAttribute("data-theme") || "auto");
      apply(mode);
      remember(mode);
      sync();
    });
    sync();
    inner.appendChild(b);
  }

  /* THE CURRENT PAGE IN THE NAV (hook c78): on a phone the gallery nav scrolls sideways, so the stamped current link
     (aria-current, set by scripts/stamp-chrome.mjs) is brought to the middle of the strip. Sideways only: the page never
     moves. A nav that does not overflow (desktop) is left alone. */
  function showHere() {
    var nav = document.querySelector("nav.gallery");
    var cur = nav && nav.querySelector("a[aria-current]");
    if (!cur || nav.scrollWidth <= nav.clientWidth) return;
    var x = cur.getBoundingClientRect().left - nav.getBoundingClientRect().left + nav.scrollLeft;
    nav.scrollLeft = Math.max(0, x - (nav.clientWidth - cur.offsetWidth) / 2);
  }
  function ready() { mount(); showHere(); }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", ready);
  else ready();
})();

/* The Janitor, 2026-10-09 (hook c211): for those who know the code. Nothing loads until it is entered. */
(function () {
  var SRC = "/js/r/b42f59.mp4", LIST = "/js/r/egg-videos.json", K = { ArrowUp: "U", ArrowDown: "D", ArrowLeft: "L", ArrowRight: "R", b: "B", B: "B", a: "A", A: "A" };
  var buf = "", box = null, sx = 0, sy = 0, last = null, busy = false;
  if (/^\/(memorials(\/|$)|in-memoriam(\.html|\/)?$)/.test(location.pathname)) return; /* hook c212: never on the memorial pages */
  function feed(c, e) {
    buf = (buf + c).slice(-10);
    if (buf === "UUDDLRLRBA" || buf === "UUDDLRLRTT") { buf = ""; if (e && e.cancelable) e.preventDefault(); pick(); }
  }
  /* hook c212: THE PLAYLIST. /js/r/egg-videos.json lists the served videos ({"videos": ["/js/r/<name>.mp4", ...]}); it is
     fetched only now, when the code is complete, and one entry is picked at random. Any failure, or no answer within
     1.5 s (a page still busy loading), plays SRC at once, so the video starts while the gesture still counts. */
  function pick() {
    if (box || busy) return;
    busy = true;
    var wait = setTimeout(function () { go(null); }, 1500);
    function go(list) {
      if (!busy) return;
      busy = false; clearTimeout(wait);
      var ok = [], i;
      for (i = 0; list && i < list.length; i++) if (typeof list[i] === "string" && /^\/js\/r\/[A-Za-z0-9_-][A-Za-z0-9._-]*\.mp4$/.test(list[i])) ok.push(list[i]);
      show(ok.length ? ok[Math.floor(Math.random() * ok.length)] : SRC);
    }
    if (!window.fetch) return go(null);
    fetch(LIST, { cache: "no-cache", credentials: "same-origin", priority: "high" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) { go(j && j.videos); }, function () { go(null); });
  }
  function close() {
    if (!box) return;
    var v = box.querySelector("video");
    v.pause(); v.removeAttribute("src"); v.load();
    box.parentNode.removeChild(box); box = null;
    if (last && last.focus) last.focus();
  }
  function show(src) {
    if (box) return;
    last = document.activeElement;
    var calm = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
    box = document.createElement("div");
    box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true"); box.setAttribute("aria-label", "Video");
    box.style.cssText = "position:fixed;inset:0;z-index:2147483647;background:rgba(0,0,0,.94);display:flex;align-items:center;justify-content:center;" +
      (calm ? "" : "opacity:0;transition:opacity .25s");
    var v = document.createElement("video");
    v.playsInline = true; v.setAttribute("playsinline", ""); v.controls = true; v.tabIndex = -1;
    v.style.cssText = "max-width:100%;max-height:100%;outline:0";
    v.addEventListener("ended", close);
    v.src = src || SRC;
    box.appendChild(v);
    var at = Date.now();
    box.addEventListener("click", function (e) { if (e.target === box && Date.now() - at > 400) close(); });
    document.body.appendChild(box);
    v.focus();
    if (!calm) requestAnimationFrame(function () { requestAnimationFrame(function () { if (box) box.style.opacity = "1"; }); });
    var p = v.play();
    if (p && p.catch) p.catch(function () {
      if (!box) return;
      v.muted = true;
      var q = v.play(); if (q && q.catch) q.catch(function () {});
      var b = document.createElement("button");
      b.type = "button"; b.textContent = "Sound on";
      b.style.cssText = "position:absolute;top:16px;right:16px;padding:10px 16px;font:600 14px/1 system-ui,sans-serif;color:#141210;background:#c8a24b;border:0;border-radius:4px;cursor:pointer";
      b.addEventListener("click", function () { v.muted = false; b.parentNode && b.parentNode.removeChild(b); });
      box.appendChild(b);
    });
  }
  document.addEventListener("keydown", function (e) {
    if (box) { if (e.key === "Escape") close(); return; }
    var t = e.target, n = t && t.nodeName;
    if (e.repeat || e.key === "Shift" || e.ctrlKey || e.metaKey || e.altKey || n === "INPUT" || n === "TEXTAREA" || n === "SELECT" || (t && t.isContentEditable)) return;
    feed(K[e.key] || "x", e);
  });
  document.addEventListener("touchstart", function (e) {
    if (box || e.touches.length !== 1) return;
    sx = e.touches[0].clientX; sy = e.touches[0].clientY;
  }, { passive: true });
  document.addEventListener("touchend", function (e) {
    if (box || e.changedTouches.length !== 1) return;
    var dx = e.changedTouches[0].clientX - sx, dy = e.changedTouches[0].clientY - sy, ax = Math.abs(dx), ay = Math.abs(dy);
    feed(ax < 12 && ay < 12 ? "T" : ax < 40 && ay < 40 ? "x" : ax > ay ? (dx > 0 ? "R" : "L") : (dy > 0 ? "D" : "U"), e);
  });
})();

/* The Janitor, 2026-10-09 (hook c212): the small eggs. "kayfabe" typed on a page puts it in its 1998 costume (again, or a
   reload, takes it off); three quick clicks on the wordmark ring the bell; the 404 page announces a fresh angle; the
   console has a note. None of it runs on the memorial pages (/in-memoriam, /memorials/); everywhere else, the front door
   included, it all works (the Janitor, 2026-10-10, hook c242). Nothing is fetched; the bell is synthesised here, the
   costume drawn here. */
(function () {
  var path = location.pathname;
  if (/^\/(memorials(\/|$)|in-memoriam(\.html|\/)?$)/.test(path)) return;
  var root = document.documentElement;
  function calm() { return !!(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches); }

  try {
    console.log([
      " _________________________________________________",
      "/                                                 \\",
      "|  .---.  .-----------------------------.  .---.  |",
      "| / EWM \\ | UNDISPUTED CONSOLE CHAMPION | / EWM \\ |",
      "| | (*) | |  OF THE E-WRESTLING MUSEUM  | | (*) | |",
      "| \\ '98 / |           *  *  *           | \\ '98 / |",
      "|  '---'  '-----------------------------'  '---'  |",
      "\\_________________________________________________/",
      "",
      "The museum is always accepting applications.",
      "Apply in the forum: https://forum.ewmuseum.org  (how it works: https://ewmuseum.org/about.html)"
    ].join("\n"));
  } catch (e) { /* no console */ }

  var LINES = [
    "This page no-showed. Management is reviewing its contract.",
    "This page was released from its contract. We wish it well in its future endeavors.",
    "This page has been injured in a backstage altercation and is not medically cleared to compete.",
    "This page missed its flight and will not be at tonight's show.",
    "This page missed the roleplay deadline and forfeits its match.",
    "This page has jumped ship to a rival fed.",
    "This page was stripped of its title for failing to defend it within thirty days.",
    "This page has been suspended indefinitely pending a review by the commissioner.",
    "This page is under contract, but creative has nothing for it.",
    "This page's handler stopped answering e-mail. Its match has been cancelled."
  ];

  var TILE = "data:image/svg+xml," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect width="64" height="64" fill="#000033"/><g fill="#fff"><rect x="7" y="9" width="1" height="1"/><rect x="40" y="5" width="2" height="2"/><rect x="22" y="30" width="1" height="1"/><rect x="55" y="38" width="1" height="1"/><rect x="12" y="51" width="2" height="2"/><rect x="47" y="58" width="1" height="1"/><rect x="31" y="47" width="1" height="1"/></g></svg>');
  var CONSTR = "data:image/svg+xml," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="176" height="40" viewBox="0 0 176 40"><defs><pattern id="s" width="16" height="16" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="8" height="16" fill="#000"/><rect x="8" width="8" height="16" fill="#fc0"/></pattern></defs><rect width="176" height="40" fill="url(#s)"/><rect x="6" y="9" width="164" height="22" fill="#fc0" stroke="#000" stroke-width="2"/><text x="88" y="25" font-family="Times New Roman,Times,serif" font-size="13" font-weight="bold" text-anchor="middle" fill="#000">UNDER CONSTRUCTION</text></svg>');
  var CSS =
    "html.kayfabe[data-theme]{--bg:#000033;--bg-2:#000055;--bg-3:#00005e;--ink:#fff;--ink-soft:#ccf;--ink-bright:#ff0;--muted:#9cf;--line:#33a;--line-2:#66c;--brass:#ff0;--brass-bright:#0ff;--brass-dim:#fc0;--rust:#f66;--spot:transparent;--wash-mast:transparent}" +
    "html.kayfabe body{background:#000033 url(\"" + TILE + "\") repeat;color:#fff}" +
    "html.kayfabe body::before{display:none}" +
    "html.kayfabe body,html.kayfabe body *:not(svg):not(svg *):not(code):not(pre){font-family:\"Times New Roman\",Times,serif!important;letter-spacing:normal}" +
    "html.kayfabe a:visited{color:#f6f}" +
    ".kf-x{text-align:center;margin:12px 0}" +
    ".kf-tick{display:block;background:#000;color:#0f0;border:2px ridge #999;padding:4px 0;font-weight:bold}" +
    ".kf-uc{display:block;margin:0 auto;animation:kf-blink 1s steps(2,start) infinite}" +
    "@keyframes kf-blink{to{visibility:hidden}}" +
    ".kf-ring{border:3px ridge #999;background:#c0c0c0;color:#000;padding:6px;font-size:14px}" +
    ".kf-ring b{color:#000080}" +
    "html.kayfabe body .kf-x .kf-count{display:inline-block;background:#000;color:#0f0;font-family:\"Courier New\",monospace!important;padding:2px 6px;border:2px inset #999;letter-spacing:3px}" +
    "@media (prefers-reduced-motion: reduce){.kf-uc{animation:none}}";

  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; }
  function kayfabe() {
    var main = document.querySelector("main") || document.body;
    if (!main) return;
    if (root.classList.contains("kayfabe")) {
      root.classList.remove("kayfabe");
      var old = document.querySelectorAll(".kf-x");
      for (var i = 0; i < old.length; i++) old[i].parentNode.removeChild(old[i]);
      return;
    }
    if (!document.getElementById("kf-css")) { var s = el("style"); s.id = "kf-css"; s.textContent = CSS; document.head.appendChild(s); }
    root.classList.add("kayfabe");
    var news = "+++ NEWS UPDATE +++ Best viewed in Netscape Navigator at 800x600 +++ Roleplay deadline is Friday at midnight EST +++ " +
      "Results from last night's show are UP +++ Sign the guestbook! +++ This site is kayfabe compliant +++";
    var top = el("div", "kf-x"); top.setAttribute("aria-hidden", "true");
    var tick;
    if (calm()) tick = el("p", "kf-tick", news);
    else { tick = el("marquee", "kf-tick", news); tick.setAttribute("scrollamount", "5"); }
    var uc = el("img", "kf-uc"); uc.src = CONSTR; uc.alt = ""; uc.width = 176; uc.height = 40;
    top.appendChild(tick); top.appendChild(uc);
    main.insertBefore(top, main.firstChild);
    var bot = el("div", "kf-x"); bot.setAttribute("aria-hidden", "true");
    var ring = el("div", "kf-ring");
    ring.appendChild(el("span", "", "[ << Prev ] [ ")); ring.appendChild(el("b", "", "The E-Fed Webring")); ring.appendChild(el("span", "", " ] [ Random ] [ Next >> ]"));
    var n = 1998; for (var j = 0; j < path.length; j++) n = (n * 31 + path.charCodeAt(j)) % 900000;
    var cnt = el("p", "", "You are visitor number "); cnt.appendChild(el("span", "kf-count", String(100000 + n)));
    bot.appendChild(ring); bot.appendChild(cnt);
    var foot = main.querySelector("footer");
    if (foot && foot.parentNode === main) main.insertBefore(bot, foot); else main.appendChild(bot);
  }

  var word = "";
  document.addEventListener("keydown", function (e) {
    var t = e.target, n = t && t.nodeName;
    if (e.repeat || e.ctrlKey || e.metaKey || e.altKey || n === "INPUT" || n === "TEXTAREA" || n === "SELECT" || (t && t.isContentEditable)) return;
    if (!e.key || e.key.length !== 1) return;
    word = (word + e.key.toLowerCase()).slice(-7);
    if (word === "kayfabe") { word = ""; kayfabe(); }
  });

  var ac = null, clicks = 0, timer = 0;
  function ding() {
    var C = window.AudioContext || window.webkitAudioContext;
    if (!C) return;
    try {
      if (!ac) ac = new C();
      if (ac.state === "suspended" && ac.resume) ac.resume();
      var t0 = ac.currentTime + 0.02, out = ac.createGain();
      out.gain.value = 0.25; out.connect(ac.destination);
      for (var k = 0; k < 3; k++) {
        var at = t0 + k * 0.42, P = [[1, 1], [2.32, 0.5], [4.25, 0.3], [6.63, 0.16]];
        for (var q = 0; q < P.length; q++) {
          var o = ac.createOscillator(), g = ac.createGain();
          o.type = "sine"; o.frequency.value = 1180 * P[q][0];
          g.gain.setValueAtTime(0.0001, at);
          g.gain.exponentialRampToValueAtTime(P[q][1], at + 0.004);
          g.gain.exponentialRampToValueAtTime(0.0001, at + 1.4 / (1 + q));
          o.connect(g); g.connect(out); o.start(at); o.stop(at + 1.5);
        }
      }
    } catch (err) { /* no sound: the bell stays quiet */ }
  }
  document.addEventListener("click", function (e) {
    var a = e.target && e.target.closest && e.target.closest("header.masthead a.wordmark");
    if (!a || e.button !== 0 || !e.detail || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    clearTimeout(timer);
    if (++clicks >= 3) { clicks = 0; ding(); return; }
    var href = a.href;
    timer = setTimeout(function () { clicks = 0; location.href = href; }, 380);
  });

  function angle() {
    var spot = document.getElementById("angle-404");
    if (spot) spot.textContent = LINES[Math.floor(Math.random() * LINES.length)];
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", angle);
  else angle();
})();

/* The Janitor, 2026-10-09 (hook c216): THE COMMUNITY ASK. data/community-ask.json holds the current ask and
   scripts/stamp-community-ask.mjs builds it into the page (the home page and that person's memorial only), so it reads
   without this script. Here: a small dismiss button, remembered in this browser for that ask's id only (localStorage,
   "museum-ask-dismissed"; a browser that refuses storage just shows the ask again next time), and a panel whose
   data-ask-ends date has passed is taken down between builds. A dismissed ask is hidden from the head, before it paints. */
(function () {
  var KEY = "museum-ask-dismissed", OK = /^[a-z0-9][a-z0-9-]*$/;
  function gone() {
    try { return (window.localStorage.getItem(KEY) || "").split(" ").filter(function (x) { return OK.test(x); }); }
    catch (e) { return []; }
  }
  var off = gone();
  if (off.length) {
    try {
      var s = document.createElement("style");
      s.textContent = off.map(function (x) { return '.community-ask[data-ask-id="' + x + '"]'; }).join(",") + "{display:none}";
      (document.head || document.documentElement).appendChild(s);
    } catch (e) { /* the panel is taken out below instead */ }
  }
  function today() {
    var d = new Date(), m = d.getMonth() + 1, day = d.getDate();
    return d.getFullYear() + "-" + (m < 10 ? "0" : "") + m + "-" + (day < 10 ? "0" : "") + day;
  }
  function drop(el) { if (el.parentNode) el.parentNode.removeChild(el); }
  function ready() {
    var all = document.querySelectorAll(".community-ask[data-ask-id]");
    for (var i = 0; i < all.length; i++) (function (el) {
      var id = el.getAttribute("data-ask-id"), ends = el.getAttribute("data-ask-ends");
      if (off.indexOf(id) >= 0 || (ends && today() > ends)) { drop(el); return; }
      if (el.querySelector(".ask-dismiss")) return;
      var b = document.createElement("button");
      b.type = "button";
      b.className = "ask-dismiss";
      b.textContent = "×";
      b.setAttribute("aria-label", "Dismiss this request");
      b.title = "Dismiss this request";
      b.style.cssText = "float:right;margin:-0.5rem -0.75rem 0 0.75rem;padding:0.25rem 0.5rem;background:none;border:0;" +
        "color:var(--muted);font:inherit;font-size:1.25rem;line-height:1;cursor:pointer";
      b.addEventListener("click", function () {
        var now = gone();
        if (now.indexOf(id) < 0) now.push(id);
        try { window.localStorage.setItem(KEY, now.join(" ")); } catch (e) { /* storage refused: hidden for this page only */ }
        off = now;
        var to = document.getElementById("main-content");
        drop(el);
        if (to && to.focus) to.focus();
      });
      el.insertBefore(b, el.firstChild);
    })(all[i]);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", ready);
  else ready();
})();
/* SPACE BETWEEN THE LINES (lane WALLS2, 2026-12-27; the Janitor, D1090: "there needs to be
   spacing ... it's still a wall of text, just one with breaks").
   STAGED IN THE LANE FOLDER. NOTHING IS INSTALLED. If it is taken, it is a third IIFE at the
   foot of museum/js/theme.js, which every served page already loads; no page changes.

   What it does: in a served document block it finds the ends of lines the writer ended and
   puts an EMPTY element there, which raises that line's box by three quarters of a line.
   It adds no text: no text node is touched, so what a reader copies out of the page is the
   same text, sign for sign, and the page is whole with the script turned off.
   It never spaces a wrap: the element sits at the end of the logical line, so the gap falls
   where the source itself broke, never where a long line merely ran out of room.
   It never spaces a hard-wrapped posting, a card, a results page, a list or a table: a block
   sorted C or D is left exactly as it stands.

   The stylesheet gains one rule — the height is the line ITSELF plus three quarters of one,
   because an inline-block aligned to the top of a line box grows it only by what stands
   above that line's own height (0.75em alone showed no space at all; the coordinator
   rendered it, 2026-12-27 22:09):
     .document .g { display:inline-block; width:0; height:calc(1.75 * 1.75em); vertical-align:top }

   THE ONE-STEP SWITCH OFF: WALLS2_ON below, true -> false. Nothing else, no page touched.
*/
(function () {
  var WALLS2_ON = true;
  var ENDS = '.!?…"”’\'»)]}*~_-—:;';
  var OPENS = '"“«([{*—-•>|#…›';
  var SPEAKER = /^\s{0,4}[\[\(]?[A-Z0-9][^:\n]{0,34}[\]\)]?\s*:\s/;
  var LABEL = /^\s{0,4}[\[\(]?[^:\n]{1,35}:/;
  var BULLET = /^\s*([-*•·o>|#=+]|\(?\d{1,3}[.)]|[a-z][.)])\s/;
  /* M6 a line that is nothing but signs is a rule under (or over) a heading: no gap either
     side of it. M7 a full stop that ends no sentence: an abbreviation or an initial. */
  var RULE_LINE = /^[\s=\-_*~#+<>|.:^\\/—–'"]{3,}$/;
  var INITIALS = /^([a-z]\.)+$/;
  var ABBR = {};
  ('mr mrs ms dr prof st jr sr vs v no nos etc inc ltd co corp ave rd blvd dept est approx ' +
   'min max sec ft lb lbs oz aka am pm us uk fig vol ch pp jan feb mar apr jun jul aug sep ' +
   'sept oct nov dec mon tue tues wed thu thur thurs fri sat sun ed eds rev gen col sgt capt ' +
   'lt cmdr hon pres sen gov msgr fr sra feat ie eg cf al ep pt').split(' ')
    .forEach(function (w) { ABBR[w] = 1; });
  var COLS = /\S {3,}\S/;

  function cols(line) {
    var m = LABEL.exec(line);
    return COLS.test(m ? line.slice(m[0].length) : line);
  }
  function median(a) {
    var b = a.slice().sort(function (x, y) { return x - y; });
    return b.length % 2 ? b[(b.length - 1) / 2] : (b[b.length / 2 - 1] + b[b.length / 2]) / 2;
  }
  function gappable(a, b) {
    a = a.replace(/\s+$/, ''); b = b.replace(/^\s+/, '');
    if (!a || !b) return false;
    if (RULE_LINE.test(a) || RULE_LINE.test(b)) return false;        // M6
    if (/[^.]\.$/.test(a)) {                                         // M7
      var tok = a.split(/\s+/).pop()
                 .replace(/^["“”‘’'(\[{<*]+/, '')
                 .replace(/["”’')\]}>*]+$/, '').toLowerCase();
      if (INITIALS.test(tok) || ABBR[tok.slice(0, -1)]) return false;
    }
    /* M10 the next line is one short word and ends nothing: the line above, carried on. */
    if (b.indexOf(' ') < 0 && b.length <= 20 && '[(«"“'.indexOf(b[0]) < 0 &&
        '.!?:'.indexOf(b[b.length - 1]) < 0) return false;
    if (/\.\.$/.test(a)) return SPEAKER.test(b) || b[0] === '[' || b[0] === '(';
    var opens = (b[0] !== b[0].toLowerCase() && b[0] === b[0].toUpperCase()) || OPENS.indexOf(b[0]) >= 0;
    var last = a[a.length - 1];
    if (ENDS.indexOf(last) < 0) {
      if (a.length <= 55 && SPEAKER.test(b)) return true;   // M5 a title line before a speaker
      return a.length <= 55 && opens && last >= '0' && last <= '9';   // M9 a byline's own year
    }
    return opens || (b[0] >= '0' && b[0] <= '9');
  }
  /* M8 which line ends inside one run take a gap. Where most of a run's lines start hard
     against the margin, a line that starts with a space or a tab is the line above carried
     on, and no gap goes in front of it. */
  function runMarks(lines) {
    var n = lines.length, i, ind = 0, out = {};
    for (i = 0; i < n; i++) if (lines[i][0] === ' ' || lines[i][0] === '\t') ind++;
    var indented = ind / Math.max(1, n) >= 0.5;
    for (i = 0; i < n - 1; i++) {
      if (!indented && (lines[i + 1][0] === ' ' || lines[i + 1][0] === '\t')) continue;
      if (gappable(lines[i], lines[i + 1])) out[i] = 1;
    }
    return out;
  }
  function runkind(lines) {
    var n = lines.length, i, lens = [], marks = 0, alnum = 0, tot = 0;
    for (i = 0; i < n; i++) {
      var L = lines[i].replace(/\s+$/, '');
      lens.push(L.length);
      if (BULLET.test(lines[i]) || cols(lines[i])) marks++;
      tot += lines[i].length;
      alnum += (lines[i].match(/[0-9A-Za-zÀ-ɏ]/g) || []).length;
    }
    var med = median(lens);
    if (med < 42 || marks / n >= 0.5 || alnum / Math.max(1, tot) < 0.5) return 'D';
    var g = Object.keys(runMarks(lines)).length, inwin = 0, short = 0;
    for (i = 0; i < n; i++) { if (lens[i] >= 48 && lens[i] <= 86) inwin++; if (lens[i] < 45) short++; }
    var gf = g / Math.max(1, n - 1);
    if (gf < 0.35 || (n >= 4 && inwin / n >= 0.6 && gf < 0.6)) return 'C';
    if (med < 95 && short / n >= 0.45 && marks / n >= 0.3) return 'D';
    return 'B';
  }
  function runs(lines) {
    var out = [], i = 0, j;
    while (i < lines.length) {
      if (!lines[i].trim()) { i++; continue; }
      j = i;
      while (j < lines.length && lines[j].trim()) j++;
      out.push([i, j, j - i > 1 ? runkind(lines.slice(i, j)) : 'one']);
      i = j;
    }
    return out;
  }
  /* Two thirds of served blocks carry markup inside them (links the cross-referencer wrote,
     withheld markers, <b>, <br>). Nothing here replaces the block's contents: the spacer is
     inserted BETWEEN existing nodes, by splitting one text node at a newline. Every element
     inside the block stands exactly where it stood. */
  function insertAt(block, offsets) {
    var walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT, null, false);
    var nodes = [], starts = [], at = 0, n;
    while ((n = walker.nextNode())) { nodes.push(n); starts.push(at); at += n.nodeValue.length; }
    var i, j;
    for (i = offsets.length - 1; i >= 0; i--) {       // last first, so offsets stay true
      var off = offsets[i];
      for (j = nodes.length - 1; j >= 0; j--) if (starts[j] <= off) break;
      if (j < 0) continue;
      var node = nodes[j], k = off - starts[j];
      if (k > node.nodeValue.length) continue;
      var tail = (k === node.nodeValue.length) ? null : node.splitText(k);
      var s = document.createElement('span');
      s.className = 'g';
      node.parentNode.insertBefore(s, tail || node.nextSibling);
    }
  }
  /* which line ends take a gap, and what kind the block is. */
  function marksFor(text) {
    var lines = text.split('\n');
    var rs = runs(lines), i, k, weight = { A: 0, B: 0, C: 0, D: 0 }, marks = {};
    for (i = 0; i < rs.length; i++) {
      var a = rs[i][0], b = rs[i][1], kind = rs[i][2], chars = 0;
      for (k = a; k < b; k++) chars += lines[k].length + 1;
      weight[kind === 'one' ? 'A' : kind] += chars;
      if (kind === 'B') {
        var rm = runMarks(lines.slice(a, b));
        for (k in rm) marks[a + Number(k)] = 1;
      }
    }
    var tot = weight.A + weight.B + weight.C + weight.D, top = 'A';
    for (k in weight) if (weight[k] > weight[top]) top = k;
    // a hard-wrapped posting, a card, a results page, a list: nothing is added anywhere in it
    /* the block's own kind, by the same rule as the sort: the kind that holds 70% of its
       signs, else E; a block that is one single line is A. */
    var nb = 0;
    for (i = 0; i < lines.length; i++) if (lines[i].trim()) nb++;
    marksFor.kind = (tot && weight[top] / tot >= 0.70) ? top : 'E';
    if (nb === 1) marksFor.kind = 'A';
    if (!tot || ((top === 'C' || top === 'D') && weight[top] / tot >= 0.70)) return {};
    return marks;
  }
  function space(block) {
    if (block.querySelector('.g')) return;             // already done
    var text = block.textContent;
    var lines = text.split('\n');
    var marks = marksFor(text), i;
    /* the font this document may take: one class, and the stylesheet does the rest */
    block.classList.add(fontKind(text, marksFor.kind));
    if (!Object.keys(marks).length) return;
    /* The spacer goes at the END of the marked line's own text, BEFORE its newline, so it
       stands on that line's last row and pushes the next line down. Put after the newline
       it would stand on the FIRST row of the next line and split that paragraph's own rows
       instead — which is what a picture of the rendered page showed it doing. */
    var offsets = [], pos = 0;
    for (i = 0; i < lines.length; i++) {
      if (marks[i]) offsets.push(pos + lines[i].length);
      pos += lines[i].length + 1;                      // the '\n' itself stands at the end
    }
    /* AN ERROR HALFWAY MUST LEAVE NOTHING BEHIND. If anything throws part way through, or
       the block's own text is not what it was, every spacer this pass put in is taken out
       again and the text nodes are joined, so the block is the served block. */
    try {
      insertAt(block, offsets);
      if (block.textContent !== text) throw new Error('text moved');
    } catch (e) {
      unspace(block);
      throw e;
    }
  }
  function unspace(block) {
    var gs = block.querySelectorAll('.g'), i;
    for (i = gs.length - 1; i >= 0; i--) gs[i].parentNode.removeChild(gs[i]);
    if (block.normalize) block.normalize();            // the split text nodes join again
    block.classList.remove('prose');                   // and the font goes back to today's
    block.classList.remove('aligned');
  }
  /* PROSE or ALIGNED (the Janitor's D1094). ALIGNED: the block lines things up in columns or
     draws with letters, is ruled off again and again, is indented throughout, or is hard
     wrapped / a card / a list (kind C or D). It keeps the typewriter font. PROSE: the rest,
     which may take a reading font. The stylesheet takes each font from ONE token, so the
     choice is one word in one line. With this script off, no class is set and the page is
     exactly today's page. */
  function fontKind(text, kind) {
    var nb = text.split('\n').filter(function (l) { return l.trim(); });
    if (!nb.length) return 'prose';
    var rules = 0, lead = 0, drawn = 0, run = 0, at = {}, columns = 0, i, m, re2;
    for (i = 0; i < nb.length; i++) {
      var l = nb[i];
      if (RULE_LINE.test(l)) rules++;
      if (l[0] === ' ' || l[0] === '\t') lead++;
      var alnum = (l.match(/[0-9A-Za-zÀ-ɏ]/g) || []).length;
      if (l.trim().length > 8 && alnum / Math.max(1, l.length) < 0.45) {
        run++; if (run > drawn) drawn = run;
      } else run = 0;
      re2 = / {3,}(?=\S)/g;
      while ((m = re2.exec(l)) !== null) {
        var k = m.index + m[0].length;
        at[k] = (at[k] || 0) + 1;
        if (at[k] > columns) columns = at[k];
      }
    }
    if ((rules >= 3 && rules >= 0.02 * nb.length) || drawn >= 3) return 'aligned';
    if (columns >= 3) return 'aligned';
    if (lead >= 0.5 * nb.length && nb.length >= 4) return 'aligned';
    if (kind === 'C' || kind === 'D') return 'aligned';
    return 'prose';
  }
  function go() {
    if (!WALLS2_ON) return;
    var blocks = document.querySelectorAll('.document');
    for (var i = 0; i < blocks.length; i++) {
      /* a page is never broken by this: the block is put back as served and left alone */
      try { space(blocks[i]); } catch (e) { try { unspace(blocks[i]); } catch (e2) {} }
    }
  }
  /* for the lane's own test only: node loads this file and compares its decisions with the
     python sort's, page by page. In a browser `module` is undefined and this does nothing. */
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = { gappable: gappable, runkind: runkind, runs: runs, runMarks: runMarks,
                       fontKind: fontKind,
                       marksFor: marksFor };
  }
  if (typeof document === 'undefined') return;
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', go);
  else go();
})();
/* THE DOCUMENT FONT (lane WALLS2, hook c999; the Janitor's D1094: the typewriter font the
   served documents are set in is very hard on the eyes; the fifth order, 2026-12-27 22:55).
   A FOURTH IIFE at the foot of museum/js/theme.js, after hook c998's spacing pass, which it
   leaves entirely alone. NO PAGE CHANGES: every served page already loads theme.js.

   THE ONE QUESTION for each document: does it LOSE ITS MEANING in a reading font? Only two
   things do — columns that line up (a table, a roster, standings) and a drawing made of
   letters (a banner, a box of pipes, a title centred with spaces inside one). Cards,
   results, lists, rules of signs, indented pages and hard-wrapped postings do not: they go
   a little ragged, which is no harm.
     - most of the block is such a thing  -> class "aligned": the whole block keeps the
       typewriter, at 16px in the full ink.
     - only a part of it is              -> class "prose", and that part alone is wrapped in
       <span class="mono">, which keeps the typewriter for those lines.
     - a long rule of signs is wrapped in <span class="rule">, which the stylesheet holds to
       its own one line in the bigger font.
   NOT ONE SIGN OF THE TEXT CHANGES: the wrappers hold the same text nodes, nothing is added
   or removed, and the block's own text is checked afterwards. If a stretch cannot be wrapped
   without moving a word (it crosses a link or a withheld marker), nothing is marked and the
   whole block keeps the typewriter instead — the safe way round. With this script off, or
   with hook c999's stylesheet absent, the page is exactly as hook c998 leaves it.

   THE ONE-STEP SWITCH OFF: WALLS2_FONT below, true -> false; or, for the font alone,
   --doc-prose-family: var(--font-mono) in style.css. */
(function () {
  var WALLS2_FONT = true;
  var RULE_LINE = /^[\s=\-_*~#+<>|.:^\\/—–'"]{3,}$/;
  /* A LONG RULE ACROSS THE PAGE, whatever it is drawn with (the eighth order): the signs
     above, or a line typed from no more than two different marks -- "ZZZZZZZZZZZZ",
     "ŻŻŻŻŻŻŻŻŻŻŻŻ", "-=-=-=-=-=-=". Twelve signs or more, so no word is taken for one. */
  var WORD_RUN = /[A-Za-zÀ-ÖØ-öø-ÿ]{3,}/g;
  /* Does the line hold no PLAIN WORD? (the ninth order) A plain word is a run of three
     letters or more with at least two different letters in it, so "888", "d88P", "Y88b",
     "WWWWW" are none, while "EXPLOSION" and "Jack" are. A blank line holds none either. */
  function wordless(l) {
    var m, seen, q, re = new RegExp(WORD_RUN.source, 'g');
    while ((m = re.exec(l)) !== null) {
      seen = {};
      for (q = 0; q < m[0].length; q++) seen[m[0].charAt(q).toLowerCase()] = 1;
      if (Object.keys(seen).length >= 2) return false;
    }
    return true;
  }
  function isRuleLine(l) {
    var t = l.trim(), seen = {}, n = 0, q, ch;
    if (t.length < 12) return false;
    if (RULE_LINE.test(l)) return true;
    for (q = 0; q < t.length; q++) {
      ch = t.charAt(q);
      if (ch === ' ') continue;
      if (!seen[ch]) { seen[ch] = 1; n++; if (n > 2) return false; }
    }
    return true;
  }
  /* THE SIXTH ORDER. Hook c998 gives no space to a block its sort calls C or D (a hard
     wrap, a card, a list). Some of those are really TALK — speakers stacked line on line —
     or prose paragraphs, and they want the space after all. This script gives it to them;
     a real card, list, table or drawing still gets nothing. The pieces below are the same
     rule hook c998 uses for the ordinary case, carried here so that c998 is never touched. */
  var ENDS = '.!?…"”’\'»)]}*~_-—:;';
  var OPENS = '"“«([{*—-•>|#…›';
  var SPEAKER = /^\s{0,4}[\[\(]?[A-Z0-9][^:\n]{0,34}[\]\)]?\s*:\s/;
  var INITIALS = /^([a-z]\.)+$/;
  var FIELD_WORDS = {};
  ('winner winners time times result results highlight highlights date location venue ' +
   'attendance overall notes note rating grade record records stipulation stips referee ' +
   'duration length finish order card lineup line-up next previous champion champions ' +
   'height weight hometown birthday nickname nicknames alias theme music finisher moves ' +
   'quality logic creativity character win loss draw').split(' ')
    .forEach(function (w) { FIELD_WORDS[w] = 1; });
  var ABBR = {};
  ('mr mrs ms dr prof st jr sr vs v no nos etc inc ltd co corp ave rd blvd dept est approx ' +
   'min max sec ft lb lbs oz aka am pm us uk fig vol ch pp jan feb mar apr jun jul aug sep ' +
   'sept oct nov dec mon tue tues wed thu thur thurs fri sat sun ed eds rev gen col sgt capt ' +
   'lt cmdr hon pres sen gov msgr fr sra feat ie eg cf al ep pt').split(' ')
    .forEach(function (w) { ABBR[w] = 1; });

  function gappable(a, b) {
    a = a.replace(/\s+$/, ''); b = b.replace(/^\s+/, '');
    if (!a || !b) return false;
    if (RULE_LINE.test(a) || RULE_LINE.test(b)) return false;
    if (/[^.]\.$/.test(a)) {
      var tok = a.split(/\s+/).pop()
                 .replace(/^["“”‘’'(\[{<*]+/, '')
                 .replace(/["”’')\]}>*]+$/, '').toLowerCase();
      if (INITIALS.test(tok) || ABBR[tok.slice(0, -1)]) return false;
    }
    if (b.indexOf(' ') < 0 && b.length <= 20 && '[(«"“'.indexOf(b[0]) < 0 &&
        '.!?:'.indexOf(b[b.length - 1]) < 0) return false;
    if (/\.\.$/.test(a)) return SPEAKER.test(b) || b[0] === '[' || b[0] === '(';
    var opens = (b[0] !== b[0].toLowerCase() && b[0] === b[0].toUpperCase()) ||
                OPENS.indexOf(b[0]) >= 0;
    var last = a[a.length - 1];
    if (ENDS.indexOf(last) < 0) {
      if (a.length <= 55 && SPEAKER.test(b)) return true;
      return a.length <= 55 && opens && last >= '0' && last <= '9';
    }
    return opens || (b[0] >= '0' && b[0] <= '9');
  }
  function runMarks(lines) {
    var n = lines.length, i, ind = 0, out = {};
    for (i = 0; i < n; i++) if (lines[i][0] === ' ' || lines[i][0] === '\t') ind++;
    var indented = ind / Math.max(1, n) >= 0.5;
    for (i = 0; i < n - 1; i++) {
      if (!indented && (lines[i + 1][0] === ' ' || lines[i + 1][0] === '\t')) continue;
      if (gappable(lines[i], lines[i + 1])) out[i] = 1;
    }
    return out;
  }
  function median(a) {
    var b = a.slice().sort(function (x, y) { return x - y; });
    return b.length % 2 ? b[(b.length - 1) / 2] : (b[b.length / 2 - 1] + b[b.length / 2]) / 2;
  }
  /* which line ends of a C/D block take a gap after all, or null for a real card or list */
  function talkMarks(text, mono) {
    var lines = text.split('\n'), nb = [], i, k;
    for (i = 0; i < lines.length; i++) if (lines[i].trim()) nb.push(lines[i]);
    if (nb.length < 4) return null;
    var held = 0;
    for (i = 0; i < lines.length; i++) if (lines[i].trim() && mono[i]) held++;
    if (held >= 0.2 * nb.length) return null;
    var lens = [];
    for (i = 0; i < nb.length; i++) lens.push(nb[i].replace(/\s+$/, '').length);
    var med = median(lens);
    if (med < 38) return null;
    var marks = {}, ends = 0, nmarks = 0, j, inter = [], w;
    i = 0;
    while (i < lines.length) {
      if (!lines[i].trim()) { i++; continue; }
      j = i;
      while (j < lines.length && lines[j].trim()) j++;
      if (j - i > 1) {
        ends += (j - i - 1);
        for (w = i; w < j - 1; w++) inter.push(lines[w].replace(/\s+$/, '').length);
        var rm = runMarks(lines.slice(i, j));
        for (k in rm) {
          var at = i + Number(k);
          if (!mono[at] && !mono[at + 1]) { marks[at] = 1; nmarks++; }
        }
      }
      i = j;
    }
    if (!ends || !nmarks) return null;
    /* A HARD-WRAPPED POSTING IS NOT SPACED LIKE TALK (the seventh order). Its lines were cut
       by the sender's program, not by the writer, so inside one paragraph a line can end
       with a full stop while the line under it carries the same paragraph on: a gap there
       tears the posting into pieces. Two measures over the INTERIOR line ends (a line with
       another straight under it) tell it apart: the right margin — 60 in a hundred or more
       of those ends sit in the same narrow band, 48..86 signs, where a mail or news program
       wraps — AND the ends themselves — fewer than 35 in a hundred end anything. Talk fails
       the first or passes the second; a wrapped posting does neither. In one of those the
       only gap left standing is the one before a line that opens with a speaker's name and
       a colon (a wrap never makes one) AND under a line that is itself finished — a wrap
       often leaves the speaker's own name dangling above his words ("Chavo" /
       "Guerrero Jr.: Guys...."), and a gap between those two tears the name in half.
       If no gap is left, the block is not touched at all. */
    var inwin = 0;
    for (i = 0; i < inter.length; i++) if (inter[i] >= 48 && inter[i] <= 86) inwin++;
    inwin = inwin / Math.max(1, inter.length);
    if (inwin >= 0.6 && nmarks / ends < 0.35) {
      var keep = {}, nkeep = 0, above;
      for (k in marks) {
        above = (lines[Number(k)] || '').replace(/\s+$/, '');
        if (SPEAKER.test(lines[Number(k) + 1] || '') && above &&
            ENDS.indexOf(above.charAt(above.length - 1)) >= 0) { keep[k] = 1; nkeep++; }
      }
      if (!nkeep) return null;
      marks = keep; nmarks = nkeep;
    }
    /* a numbered list or a form — "[1] Your name:", "3. Best Brawler" — is a list, not talk */
    var numbered = 0;
    for (i = 0; i < nb.length; i++) {
      if (/^\s*[\[(]?\d{1,3}([\]).:]|[-/.]\d)/.test(nb[i])) numbered++;
    }
    if (numbered >= 0.5 * nb.length) return null;
    var labels = [], m;
    for (i = 0; i < nb.length; i++) {
      m = SPEAKER.exec(nb[i]);
      if (m) labels.push(m[0].replace(/\s+$/, '').replace(/:$/, '').trim().toLowerCase());
    }
    var spk = labels.length / nb.length;
    /* A CARD'S LABELS ARE FIELD NAMES, not people: Winner, Time, Highlights, "... Match". */
    var fields = 0;
    for (i = 0; i < labels.length; i++) {
      if (FIELD_WORDS[labels[i]] || /\smatch$/.test(labels[i])) fields++;
    }
    if (labels.length && fields >= 0.3 * labels.length) return null;
    /* A CARD'S ROWS repeat the same field names in the same order — Winner, Time,
       Highlights, Winner, Time, Highlights. That is a card, not talk: it stays close. */
    var periods = [2, 3, 4, 5], pi, p, cycle;
    for (pi = 0; pi < periods.length; pi++) {
      p = periods[pi];
      if (labels.length < 2 * p) continue;
      cycle = true;
      for (i = 0; i < labels.length; i++) if (labels[i] !== labels[i % p]) { cycle = false; break; }
      if (cycle) return null;
    }
    if (spk < 0.10 && !(med >= 90 && nmarks / ends >= 0.45)) return null;
    return marks;
  }

  function monoLines(text) {
    var lines = text.split('\n'), out = {}, at = {}, where = {}, i, m, re2, k;
    for (i = 0; i < lines.length; i++) {
      if (!lines[i].trim()) continue;
      re2 = / {3,}(?=\S)/g;
      while ((m = re2.exec(lines[i])) !== null) {
        /* AN INDENT IS NOT A COLUMN (the eighth order): spaces at the START of a line only
           push it in, and talk or a stage direction the writer indented reads perfectly
           well. A column is a gap INSIDE a line, with words on both sides of it. */
        if (!lines[i].slice(0, m.index).trim()) continue;
        /* nor is the space after a speaker's colon a column: "Mark:   Well, at the present
           time..." is a speech a typist spaced out, not a table. */
        if (/:$/.test(lines[i].slice(0, m.index).replace(/\s+$/, ''))) continue;
        k = m.index + m[0].length;
        at[k] = (at[k] || 0) + 1;
        (where[k] = where[k] || []).push(i);
      }
    }
    for (k in at) if (at[k] >= 3) where[k].forEach(function (x) { out[x] = 1; });
    var run = [];
    for (i = 0; i < lines.length; i++) {
      var alnum = (lines[i].match(/[0-9A-Za-zÀ-ɏ]/g) || []).length;
      if (lines[i].trim().length > 8 && alnum / Math.max(1, lines[i].length) < 0.45) run.push(i);
      else { if (run.length >= 3) run.forEach(function (x) { out[x] = 1; }); run = []; }
    }
    if (run.length >= 3) run.forEach(function (x) { out[x] = 1; });
    /* a page built of banner lines — "~~~~~ I ~~~~~ W ~~~~~ L ~~~~~" with letters standing
       between them — has no run of three: when a quarter of the block is sign-heavy, every
       such line is a drawing. */
    var heavy = [], nbc = 0;
    for (i = 0; i < lines.length; i++) {
      if (lines[i].trim()) nbc++;
      var an = (lines[i].match(/[0-9A-Za-zÀ-ɏ]/g) || []).length;
      if (lines[i].trim().length > 3 && an / Math.max(1, lines[i].length) < 0.3) heavy.push(i);
    }
    if (heavy.length >= 3 && heavy.length >= 0.25 * Math.max(1, nbc)) {
      heavy.forEach(function (x) { out[x] = 1; });
    }
    var tabbed = [];
    for (i = 0; i < lines.length; i++) if (/\S\t/.test(lines[i])) tabbed.push(i);
    if (tabbed.length >= 3) tabbed.forEach(function (x) { out[x] = 1; });
    /* a drawing whose lines still carry words — "| (_ | _/ '_/ _ \   AGITO NAKAJIMA" —
       is not caught by the letter count: five drawing signs and a sixth of the line, two
       such lines running. */
    var arty = {};
    for (i = 0; i < lines.length; i++) {
      var sg = (lines[i].match(/[/\\|_]/g) || []).length;
      if (sg >= 5 && sg >= 0.15 * lines[i].trim().length) arty[i] = 1;
    }
    for (i in arty) {
      i = Number(i);
      if (arty[i - 1] || arty[i + 1]) out[i] = 1;
    }
    var boxed = {};
    for (i = 0; i < lines.length; i++) {
      var t = lines[i].trim();
      if (t.length >= 8 && /^[|/+\\]/.test(t) && /[|/+\\]$/.test(t)) boxed[i] = 1;
    }
    for (i in boxed) {
      i = Number(i);
      if (boxed[i - 1] || boxed[i + 1]) out[i] = 1;
    }
    for (i = 0; i < lines.length; i++) {
      if (out[i] || !lines[i].trim()) continue;
      var lead = (lines[i].match(/^[ \t]+/) || [''])[0];
      var ind = lead.replace(/\t/g, '        ').length;
      if (ind >= 8 && lines[i].trim().length <= 40 &&
          (out[i - 1] || out[i + 1] || out[i - 2] || out[i + 2])) out[i] = 1;
    }
    /* A RULE OF SIGNS STANDING BY ITSELF IS A RULE, NOT A DRAWING (the eighth order): held
       as a drawing it keeps the typewriter but still wraps on a phone; let go, .rule holds
       it to its own one line. A rule that is the side or the lid of a box -- a neighbour of
       a real drawn line -- stays with its drawing. */
    var isrule = {}, held = {};
    for (i = 0; i < lines.length; i++) {
      if (isRuleLine(lines[i])) isrule[i] = 1;
    }
    /* a drawing is made of sign lines too, so the question cannot be asked of the line
       alone: a RULE STANDS BY ITSELF, ordinary text above it and below it, while every
       line of a drawing has another held line against it. */
    for (k in out) held[k] = 1;
    for (k in isrule) {
      i = Number(k);
      if (out[i] && !held[i - 1] && !held[i + 1]) delete out[i];
    }
    /* A DRAWING IS ONE THING FROM ITS FIRST LINE TO ITS LAST (the eighth order): a bracket,
       a banner or a box whose middle lines are not sign-heavy came apart, half in each
       font. Where no more than two plain lines lie between two drawn stretches, those lines
       belong to the drawing -- the name in a bracket, the title inside the box. */
    var marked = [], j2, between;
    for (k in out) marked.push(Number(k));
    marked.sort(function (x, y) { return x - y; });
    for (i = 0; i + 1 < marked.length; i++) {
      between = 0;
      for (j2 = marked[i] + 1; j2 < marked[i + 1]; j2++) if (lines[j2].trim()) between++;
      if (between > 0 && between <= 2) {
        for (j2 = marked[i] + 1; j2 < marked[i + 1]; j2++) out[j2] = 1;
      }
    }
    /* AND IT KEEPS ITS FIRST LINE AND ITS LAST. A banner written in letters -- "A  WWWWW
       W  OOOOO" -- is all letters, so the sign count never catches its topmost line and the
       drawing lost its head. A line drawn from no more than four different signs, letters
       counted, and standing against a line already held, belongs to the drawing. */
    function drawnLine(l) {
      var t = l.trim(), seen = {}, n = 0, q, ch;
      if (t.length < 8) return false;
      for (q = 0; q < t.length; q++) {
        ch = t.charAt(q);
        if (ch === ' ') continue;
        if (!seen[ch]) { seen[ch] = 1; n++; if (n > 4) return false; }
      }
      return true;
    }
    var changed = true, w;
    while (changed) {
      changed = false;
      marked = [];
      for (k in out) marked.push(Number(k));
      for (i = 0; i < marked.length; i++) {
        for (w = -1; w <= 1; w += 2) {
          j2 = marked[i] + w;
          if (j2 >= 0 && j2 < lines.length && !out[j2] && drawnLine(lines[j2])) {
            out[j2] = 1; changed = true;
          }
        }
      }
    }
    /* A DRAWING GROWS UP AND DOWN UNTIL A LINE WITH PLAIN WORDS STANDS (the ninth order:
       AWMC's EXPLOSION banner still stood in two fonts, three rows above and four below in
       the reading font). A line holds a plain word when it carries a run of three letters
       or more with at least two different letters in it: "888", "d88P", "Y88b", "WWWWW"
       are none, "EXPLOSION" is. Blank lines are passed over on the way. */
    changed = true;
    while (changed) {
      changed = false;
      marked = [];
      for (k in out) marked.push(Number(k));
      for (i = 0; i < marked.length; i++) {
        for (w = -1; w <= 1; w += 2) {
          j2 = marked[i] + w;
          if (j2 >= 0 && j2 < lines.length && !out[j2] && wordless(lines[j2])) {
            out[j2] = 1; changed = true;
          }
        }
      }
    }
    /* a blank line at either end of a stretch belongs to nothing: give it back */
    marked = [];
    for (k in out) marked.push(Number(k));
    marked.sort(function (x, y) { return x - y; });
    while (marked.length && !lines[marked[marked.length - 1]].trim()) {
      delete out[marked.pop()];
    }
    while (marked.length && !lines[marked[0]].trim()) {
      delete out[marked.shift()];
    }
    return out;
  }

  function wrapRange(block, from, to, cls) {
    var walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT, null, false);
    var nodes = [], starts = [], at = 0, n;
    while ((n = walker.nextNode())) { nodes.push(n); starts.push(at); at += n.nodeValue.length; }
    var a = -1, b = -1, i;
    for (i = 0; i < nodes.length; i++) {
      if (starts[i] <= from && from <= starts[i] + nodes[i].nodeValue.length) a = i;
      if (b < 0 && starts[i] <= to && to <= starts[i] + nodes[i].nodeValue.length) b = i;
    }
    if (a < 0 || b < 0) return false;
    var r = document.createRange();
    r.setStart(nodes[a], from - starts[a]);
    r.setEnd(nodes[b], to - starts[b]);
    var s = document.createElement('span');
    s.className = cls;
    try { r.surroundContents(s); } catch (e) { return false; }   // it crosses markup
    return true;
  }

  /* true while the block in hand has gaps of OUR making in it (see spaceTalk) */
  var SPACED = false;
  function unspace(block) {
    var gs = block.querySelectorAll('span.g'), j;
    for (j = gs.length - 1; j >= 0; j--) gs[j].parentNode.removeChild(gs[j]);
    if (block.normalize) block.normalize();
  }
  function unwrap(block) {
    var ws = block.querySelectorAll('span.mono, span.rule'), j;
    for (j = ws.length - 1; j >= 0; j--) {
      var par = ws[j].parentNode;
      while (ws[j].firstChild) par.insertBefore(ws[j].firstChild, ws[j]);
      par.removeChild(ws[j]);
    }
    if (block.normalize) block.normalize();
  }

  /* the space, for a block hook c998 left without any: an EMPTY element at the end of a
     line the writer ended, exactly as c998 does it, and nothing else. */
  function spaceTalk(block, text, mono) {
    if (block.querySelector('span.g')) return;      // c998 has already spaced this one
    var marks = talkMarks(text, mono);
    if (!marks) return;
    /* from here on this block holds NO gap but ours, so if anything throws halfway the
       catch below can take every one of them out again and leave the page as it found it. */
    SPACED = true;
    var lines = text.split('\n'), offsets = [], pos = 0, i;
    for (i = 0; i < lines.length; i++) {
      if (marks[i]) offsets.push(pos + lines[i].length);
      pos += lines[i].length + 1;
    }
    var walker, nodes, starts, at, n, j;
    for (i = offsets.length - 1; i >= 0; i--) {
      walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT, null, false);
      nodes = []; starts = []; at = 0;
      while ((n = walker.nextNode())) { nodes.push(n); starts.push(at); at += n.nodeValue.length; }
      for (j = nodes.length - 1; j >= 0; j--) if (starts[j] <= offsets[i]) break;
      if (j < 0) continue;
      var node = nodes[j], k = offsets[i] - starts[j];
      if (k > node.nodeValue.length) continue;
      var tail = (k === node.nodeValue.length) ? null : node.splitText(k);
      var s = document.createElement('span');
      s.className = 'g';
      node.parentNode.insertBefore(s, tail || node.nextSibling);
    }
    if (block.textContent !== text) {               // the words never change
      unspace(block);
      SPACED = false;
    }
  }
  function dress(block) {
    var text = block.textContent, lines = text.split('\n'), i;
    SPACED = false;
    var mono = monoLines(text), nb = 0, held = 0;
    spaceTalk(block, text, mono);
    for (i = 0; i < lines.length; i++) {
      if (!lines[i].trim()) continue;
      nb++;
      if (mono[i]) held++;
    }
    if (!nb) return;
    block.classList.remove('prose');
    block.classList.remove('aligned');
    if (held / nb >= 0.6) { block.classList.add('aligned'); deGap(block); return; }
    // the stretches of table or drawing, from the back so the offsets stay true
    var stretches = [], pos = 0, from = -1, last = 0;
    for (i = 0; i < lines.length; i++) {
      if (mono[i]) { if (from < 0) from = pos; last = pos + lines[i].length; }
      else if (from >= 0) { stretches.push([from, last]); from = -1; }
      pos += lines[i].length + 1;
    }
    if (from >= 0) stretches.push([from, last]);
    var ok = true;
    for (i = stretches.length - 1; i >= 0 && ok; i--) {
      ok = wrapRange(block, stretches[i][0], stretches[i][1], 'mono');
    }
    if (!ok) { unwrap(block); block.classList.add('aligned'); return; }
    for (i = lines.length - 1; i >= 0; i--) {
      if (mono[i] || !isRuleLine(lines[i])) continue;
      var o = 0, q;
      for (q = 0; q < i; q++) o += lines[q].length + 1;
      wrapRange(block, o, o + lines[i].length, 'rule');
    }
    block.classList.add('prose');
    if (block.textContent !== text) {      // the words never change: proved, then kept
      unwrap(block);
      block.classList.remove('prose');
      block.classList.add('aligned');
    }
    deGap(block);
  }

  /* THE TENTH ORDER. Hook c998 puts its space at the end of a line its own sort reads as
     the end of a paragraph, and now and then that line is a row of a DRAWING or a TABLE --
     one gap opened the middle of AWMC's EXPLOSION banner in two. Wherever c999 holds a
     stretch, it takes those spaces out of THAT STRETCH ONLY: c998's file is untouched, its
     spaces everywhere else stand, and the words do not change (the spacers are empty).
     Last of all, so that nothing before it can be left half done. */
  function deGap(block) {
    try {
      var parts = block.classList.contains('aligned')
        ? [block] : block.querySelectorAll('span.mono');
      var pi, gs, gj;
      for (pi = 0; pi < parts.length; pi++) {
        gs = parts[pi].querySelectorAll('span.g');
        for (gj = gs.length - 1; gj >= 0; gj--) gs[gj].parentNode.removeChild(gs[gj]);
      }
      if (block.normalize) block.normalize();
    } catch (e) {}
  }

  function go() {
    if (!WALLS2_FONT) return;
    var blocks = document.querySelectorAll('.document');
    for (var i = 0; i < blocks.length; i++) {
      try { dress(blocks[i]); } catch (e) {
        /* HALFWAY THROUGH IS THE DANGEROUS STATE: the wrappers come out, and so do the gaps
           this script itself put in (SPACED says they are ours, never hook c998's), and the
           block is left exactly as it was found. */
        try {
          unwrap(blocks[i]);
          if (SPACED) unspace(blocks[i]);
          blocks[i].classList.remove('prose');
          blocks[i].classList.remove('aligned');
        } catch (e2) {}
      }
      SPACED = false;
    }
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = { monoLines: monoLines, talkMarks: talkMarks, gappable: gappable };
  }
  if (typeof document === 'undefined') return;
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', go);
  else go();
})();
/* >>>>> hook c1004 BEGIN -- the page as a reader meets it >>>>> */
/* THE PAGE AS A READER MEETS IT -- hook c1004, 2026-12-28.
   The Janitor's desk send of 28 December 2026:
     D1098 "a: both, as in the sample" -- one short line in place of the long content notice,
           and the museum's bookkeeping folded one tap down under "About this page".
     D1104 "a: everything" -- the small typewriter lettering goes to Georgia. That half is
           the stylesheet alone; nothing in this file does it.

   This is the fourth pass at the foot of js/theme.js, after c998 and c999. Every served page
   already loads that file from its <head>. NO SERVED PAGE IS REWRITTEN: the short line and
   the fold are built in the reader's browser from the page's own provenance block, and the
   bytes on disk keep the long notice and the whole block exactly as they are.

   WHY AT THE PAGE'S OPENING AND NOT IN THE GENERATOR:
     1. The served bytes are unchanged, so every law that reads them keeps passing with no
        line changed -- validate.mjs's provenance rule, privacy-check.mjs's disclosure count,
        validate-documents.mjs's Source-link rules, land-check.py.
     2. The cycle re-authors both of these every run: the provenance block at preflight
        (fixers/ORDER.txt) and the notice at the window (ops/window.sh). A notice rewritten in
        the bytes is written straight back unless both fixers and both templates move together.
     3. A page with no scripts still shows the notice and the bookkeeping whole, because the
        bytes are whole. That fallback needs no code and cannot rot.
     4. The switch off is one word, and it gives back exactly today's page.

   NO FLASH, NO JUMP (the fault LOOKBUILD1V measured: CLS 0.069-0.1025 on a phone, because
   the long notice painted and then swapped at DOMContentLoaded).
     a. theme.js is a plain <script> in <head>: it runs BEFORE one byte of the body is parsed
        and before the first paint. So the marker class below goes on the <html> element at
        that moment, and the stylesheet holds the notice's place from the very first paint --
        hidden, at the height the short line will take. Nothing of the long notice is ever
        painted where scripts run.
     b. The swap itself does not wait for DOMContentLoaded. A MutationObserver, armed in the
        head before the body exists, acts the moment the provenance block has finished being
        parsed. On nearly every page that is still before the first paint, so there is
        nothing to shift.
     c. The marker is set BY THIS CODE. With scripts off, or if theme.js never runs, the
        class is never set, no rule matches, and the page is today's page. That is why the
        hold is hung on a class and not on a scripting media query, which would hide the
        notice even when this pass is switched off.

   THE ONE-STEP SWITCH OFF: LOOK_ON below, true -> false, and the stylesheet block comes out
   with it (the hook's --off does both, and the About sentence, in one step).
*/
(function () {
  var LOOK_ON = true;

  var CURATION = '/curation';
  var PRIVACY = '/privacy';
  /* The museum's own voice is English on every page, and the chrome around these two is
     served with lang="en" even on a Portuguese or Japanese document. Without this a screen
     reader on such a page reads the short line and the fold in that page's language
     (LOOKBUILD1V heard it on a Portuguese page). */
  var LANG = 'en';
  /* where a served document lives. The hold is armed only on these paths, so a page that
     carries a notice but no provenance block -- curation.html, which is the content-rules
     page the short line points at -- is never held and never flickers. */
  var DOC_PATH = /\/promotions\/[^/]+\/(archive|rp|news|shows)\/|\/essays\//;

  function countWithheld(dd) {
    var m = /carries\s+(\d+)\s+redaction/i.exec(dd);
    return m ? parseInt(m[1], 10) : 0;
  }
  function phrase(n) {
    return n === 1 ? 'One detail is' : n + ' details are';
  }
  /* The Janitor, 28 December 2026, on seeing the pictures: "more than one detail withheld
     reads 'marked where they stood'." The D1098 sample built the plural from the singular
     and left the pronoun at "it"; its own rendered pages only ever showed the singular, so
     nobody had seen the plural until this lane shot a page with 22 of them. */
  function stood(n) {
    return n === 1 ? 'marked where it stood' : 'marked where they stood';
  }
  function link(href, words) {
    var a = document.createElement('a');
    a.setAttribute('href', href);
    a.appendChild(document.createTextNode(words));
    return a;
  }

  /* read the served <dl> into {label: {text, dd}} without touching it */
  function rows(dl) {
    var out = {}, kids = dl.childNodes, i, key = null;
    for (i = 0; i < kids.length; i++) {
      var el = kids[i];
      if (!el.tagName) continue;
      var tag = el.tagName.toLowerCase();
      if (tag === 'dt') key = (el.textContent || '').trim();
      else if (tag === 'dd' && key) {
        if (!out[key]) out[key] = { text: (el.textContent || '').trim(), dd: el };
        key = null;
      }
    }
    return out;
  }

  /* THE SHORT LINE. The words sit in an inner block so that the brass rule hugs the text:
     the outer <p> carries the height the stylesheet held from the first paint, and any slack
     under a one-line sentence is plain background rather than a rule with nothing beside it. */
  function shortLine(withheld) {
    var p = document.createElement('p');
    p.className = 'visit-line';
    p.setAttribute('lang', LANG);
    var i = document.createElement('span');
    i.className = 'visit-line-i';
    if (withheld) {
      i.appendChild(document.createTextNode(
        'A page from its time. ' + phrase(withheld) + ' withheld, ' + stood(withheld) + '. '));
    } else {
      i.appendChild(document.createTextNode(
        'A page from its time, shown as it was written. '));
    }
    i.appendChild(link(CURATION, 'About our content rules'));
    p.appendChild(i);
    return p;
  }

  /* "ABOUT THIS PAGE": the served rows, COPIED in and relabelled.
     COPIED, not moved, and that is the whole safety of this pass. An earlier cut moved the
     served <dd> nodes into the fold; if anything threw while the fold was still detached,
     those rows were gone from the page and no unfold could bring them back. Cloning cannot
     lose a row whatever happens: the served <dl> keeps every node it was served with and is
     merely held out of sight. Only the <dt> labels below are the sample's own. */
  function foldFor(dl, r, withheld) {
    var det = document.createElement('details');
    det.className = 'about';
    det.setAttribute('lang', LANG);
    var sum = document.createElement('summary');
    sum.appendChild(document.createTextNode('About this page'));
    det.appendChild(sum);
    var out = document.createElement('dl');

    function row(label, build) {
      var dt = document.createElement('dt');
      dt.appendChild(document.createTextNode(label));
      var dd = document.createElement('dd');
      build(dd);
      out.appendChild(dt);
      out.appendChild(dd);
    }

    var when = r['Document date'] ? r['Document date'].text : '';
    var since = r['Served since'] ? r['Served since'].text : '';
    if (when || since) {
      row('When', function (dd) {
        var s = '';
        if (when) s += 'Written ' + when.replace(/\.$/, '') + '. ';
        if (since) s += 'On the museum since ' + since.replace(/\.$/, '') + '.';
        dd.appendChild(document.createTextNode(s.replace(/\s+$/, '')));
      });
    }
    if (r.Source) row('Where from', function (dd) { copyInto(r.Source.dd, dd); });
    if (r.Collection) row('Collection', function (dd) { copyInto(r.Collection.dd, dd); });
    /* every other row the page carries is kept under its own label: nothing is dropped, even
       a row this lane has never seen (Parts, Names, First published all turned up in the
       proof). Redactions is spoken for by the line below. */
    var k;
    for (k in r) {
      if (k === 'Document date' || k === 'Served since' || k === 'Source' ||
          k === 'Collection' || k === 'Redactions') continue;
      (function (key) { row(key, function (dd) { copyInto(r[key].dd, dd); }); })(k);
    }
    row('What was withheld', function (dd) {
      if (withheld) {
        dd.appendChild(document.createTextNode(
          phrase(withheld) + ' withheld and marked in the text. '));
        dd.appendChild(link(PRIVACY, 'The privacy rule'));
      } else {
        dd.appendChild(document.createTextNode('Nothing is withheld.'));
      }
    });
    det.appendChild(out);
    return det;
  }

  /* every child of the served <dd>, deep-copied into the fold's <dd>. The served one keeps
     its own nodes; an id inside a copy is dropped, so no id is ever twice in the page. */
  function copyInto(from, to) {
    var kids = from.childNodes, i, c;
    for (i = 0; i < kids.length; i++) {
      c = kids[i].cloneNode(true);
      if (c.querySelectorAll) {
        var withId = c.querySelectorAll('[id]'), j;
        for (j = 0; j < withId.length; j++) withId[j].removeAttribute('id');
        if (c.removeAttribute && c.id) c.removeAttribute('id');
      }
      to.appendChild(c);
    }
  }

  /* ---- the hold, set in the <head> before the body exists ---- */
  var HOLD = 'visit-hold';
  function hold() {
    var e = document.documentElement;
    if (e && e.className.indexOf(HOLD) < 0) e.className += (e.className ? ' ' : '') + HOLD;
  }
  function release() {
    var e = document.documentElement;
    if (e) e.className = e.className.replace(/\s*\bvisit-hold\b/g, '');
  }

  function doPage() {
    var dl = document.querySelector('dl.provenance');
    var notice = document.querySelector('.archival-notice');
    if (!dl && !notice) return;
    if (document.querySelector('details.about')) return;          /* already done */

    /* THE SHAPE GUARD. Only the CURRENT provenance shape, the <dl> the provenance fixer
       writes. The older free-prose <p class="muted small provenance"> is left exactly as it
       stands: its rows are prose, not labelled fields, and folding prose would be a guess.
       It is a real page kind: the served documents under memorials/<person>/ carry that
       shape and no content notice at all. They keep their own form, which is what D1098 asks
       for memorial pages. */
    if (!dl) return;

    /* A READER'S OWN # LINK MUST STILL LAND. The served notice and the served block are held
       out of sight, and a browser will not scroll to a target inside a hidden block. No
       served provenance block carries an id today, but 115,643 documents is too many to
       swear to: if either block holds one, this page is left exactly as served. */
    if ((dl.querySelector && dl.querySelector('[id]')) ||
        (notice && notice.querySelector && notice.querySelector('[id]'))) return;

    var before = document.body ? document.body.textContent.length : 0;
    var r = rows(dl);
    var withheld = r.Redactions ? countWithheld(r.Redactions.text) : 0;
    var det = null, parent = dl.parentNode, mark = dl.nextSibling;

    try {
      det = foldFor(dl, r, withheld);
      parent.insertBefore(det, mark);
      if (notice) {
        notice.parentNode.insertBefore(shortLine(withheld), notice);
        notice.setAttribute('data-visit-folded', '1');
      }
      dl.setAttribute('data-visit-held', '1');
      /* the two held blocks are hidden by the stylesheet, on these attributes, so that the
         page's own look does not depend on inline styles this pass wrote. */
      document.documentElement.classList.add('visit-look');
      /* NOTHING IS LOST: both served blocks stay in the page, held out of sight, and the
         fold holds copies of the rows. The page's text can therefore only have grown. */
      if (document.body.textContent.length < before) throw new Error('text lost');
    } catch (e) {
      try { unfold(); } catch (e2) {}
      throw e;
    }
  }

  /* Put the page back exactly as served. Because the fold holds COPIES, this is only: take
     the fold away and let the two held blocks show again. Nothing to pour back, nothing that
     can half-succeed. */
  function unfold() {
    var det = document.querySelector('details.about');
    if (det) det.parentNode.removeChild(det);
    var dl = document.querySelector('dl.provenance[data-visit-held]');
    if (dl) dl.removeAttribute('data-visit-held');
    var line = document.querySelector('p.visit-line');
    if (line) line.parentNode.removeChild(line);
    var notice = document.querySelector('.archival-notice[data-visit-folded]');
    if (notice) notice.removeAttribute('data-visit-folded');
    document.documentElement.classList.remove('visit-look');
  }

  var done = false;
  function go() {
    if (done || !LOOK_ON) return;
    done = true;
    try {
      doPage();
    } catch (e) {
      try { unfold(); } catch (e2) {}
      if (typeof console !== 'undefined' && console.debug) {
        console.debug('visit-look (c1004) left this page as served:', (e && e.message) || e);
      }
    }
    /* whatever happened, the hold comes off: either the short line now stands in the held
       notice's place, or the page goes back to showing the notice itself. The hold is never
       left on a page that this pass did not change. */
    release();
  }

  /* Act the moment the provenance block has FINISHED being parsed -- not when it first
     appears, which is before its own <dt>/<dd> rows exist, and not at DOMContentLoaded,
     which on a long page is after the first paint. "Finished" is: something after it has
     been parsed, so it has a next sibling. Only added nodes are examined, never the whole
     document, so this costs the same on a 6 KB page and a 600 KB one. */
  function watch() {
    if (typeof MutationObserver === 'undefined') return null;
    var dl = null;
    var obs = new MutationObserver(function (recs) {
      var i, j;
      if (!dl) {
        for (i = 0; i < recs.length && !dl; i++) {
          var added = recs[i].addedNodes;
          for (j = 0; j < added.length; j++) {
            var n = added[j];
            if (n.nodeType === 1 && n.matches && n.matches('dl.provenance')) { dl = n; break; }
          }
        }
      }
      if (dl && dl.nextSibling) { obs.disconnect(); go(); }
    });
    obs.observe(document.documentElement, { childList: true, subtree: true });
    return obs;
  }

  /* for the lane's own test only: node loads this file and drives it over a real page.
     In a browser `module` is undefined and this does nothing. */
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = { go: go, unfold: unfold, phrase: phrase, stood: stood,
                       countWithheld: countWithheld };
  }
  if (typeof document === 'undefined') return;

  if (LOOK_ON && DOC_PATH.test(location.pathname)) hold();
  watch();
  /* the backstop, for a page whose block never completes, and for a browser with no
     MutationObserver: the pass still runs, just later, as it used to. */
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', go);
  else go();
})();
/* <<<<< hook c1004 END <<<<< */
