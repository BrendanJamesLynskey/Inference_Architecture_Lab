/* Browser checks for site/public (every page): axe (serious/critical), no horizontal scroll at 375 and 1280 with
   drawers closed and open, 44px targets, no console errors, light and dark; drawers, expand/collapse, theme toggle,
   deep links across pages, print, reduced motion. Lever pages: every animation plays, steps, scrubs and resets, and
   its frames match the Python model (site/tests/expected.json) at several key frames; every calculator matches the
   Python model at three or more points; with reduced motion nothing plays by itself.
   Usage: NODE_PATH=<dir with puppeteer> AXE=<axe.min.js> node site/check.js [--links]
   Screenshots go to $SHOTS (default /tmp/dae-shots), never into the repo. External requests are blocked. */
const http = require("http"), fs = require("fs"), path = require("path");
const puppeteer = require("puppeteer");
const PUB = path.join(__dirname, "public"), SHOTS = process.env.SHOTS || "/tmp/dae-shots";
const AXE = process.env.AXE || "/home/brendan/Claude_sandbox/HW_System_Design_Explorer/node_modules/axe-core/axe.min.js";
const EXP = JSON.parse(fs.readFileSync(path.join(__dirname, "tests", "expected.json"), "utf8"));
const MIME = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png" };
fs.mkdirSync(SHOTS, { recursive: true });
const srv = http.createServer((q, r) => {
  let p = decodeURIComponent(q.url.split("?")[0].split("#")[0]); if (p === "/") p = "/index.html";
  let f = path.join(PUB, p);
  if (f.startsWith(PUB) && (!fs.existsSync(f) || fs.statSync(f).isDirectory()) && fs.existsSync(f + ".html")) f += ".html";     // cleanUrls, as on Vercel (/levers is a page and a folder)
  if (!f.startsWith(PUB) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); return r.end(); }
  r.writeHead(200, { "content-type": MIME[path.extname(f)] || "application/octet-stream" }); fs.createReadStream(f).pipe(r);
});
const LEVERS = fs.readdirSync(path.join(PUB, "levers")).map((f) => "/levers/" + f.replace(/\.html$/, ""));
const FULL = ["/levers/prefix-reuse", "/levers/park-resume", "/levers/token-mask"];
const MAIN = ["/", "/method", "/instrument", "/decisions", "/what-pays", "/gpu-check", "/hardware", "/architect", "/levers", "/approaches", "/proposals", "/techniques", "/questions", "/references", "/pitfalls", "/power", "/before-tape-out", "/hardware-or-software", "/links", "/many-chips"].concat(FULL);
let fails = 0;
const bad = (m) => { fails++; console.log("FAIL", m); };
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const close = (a, b) => Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(b));
const tagOf = (u) => (u === "/" ? "home" : u.slice(1).replace(/\//g, "_"));
(async () => {
  await new Promise((ok) => srv.listen(0, "127.0.0.1", ok));
  const base = "http://127.0.0.1:" + srv.address().port;
  const browser = await puppeteer.launch({ executablePath: process.env.CHROME || "/usr/bin/google-chrome", headless: "new", args: ["--no-sandbox", "--font-render-hinting=none"] });
  const hook = (page, tag) => {
    page.on("console", (m) => { if (m.type() === "error") bad(tag + " console: " + m.text()); });
    page.on("pageerror", (e) => bad(tag + " page error: " + e.message));
    return page.setRequestInterception(true).then(() => page.on("request", (rq) => rq.url().startsWith(base) || rq.url().startsWith("data:") ? rq.continue() : (bad(tag + " external request blocked: " + rq.url()), rq.abort())));
  };
  const matrix = [];
  for (const u of MAIN) for (const scheme of ["light", "dark"]) for (const w of [375, 1280]) matrix.push([u, scheme, w]);
  for (const u of LEVERS.filter((x) => !FULL.includes(x))) { matrix.push([u, "light", 375]); matrix.push([u, "dark", 1280]); }
  for (const [u, scheme, w] of matrix) {
    const tag = `${tagOf(u)}-${scheme}-${w}`;
    const page = await browser.newPage(); await page.setViewport({ width: w, height: w < 500 ? 812 : 900 });
    await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: scheme }]);
    await hook(page, tag);
    const resp = await page.goto(base + u, { waitUntil: "load" });
    if (!resp.ok()) { bad(`${tag} HTTP ${resp.status()}`); await page.close(); continue; }
    await wait(150);
    await page.screenshot({ path: `${SHOTS}/${tag}-top.png` });
    if (u === "/") { const hh = await page.evaluate(() => document.documentElement.scrollHeight), lim = w >= 1000 ? 4700 : 8000; if (hh > lim) bad(`${tag} home is ${hh}px tall, limit ${lim}px (site-11; 4450 at 1280 (4200 since the hero intro, 5 Dec; +250 for the four-step story strip, SITE-CLARITY 8 Dec; 4450 -> 4700 for the visible Go further strip that replaces the bottom drawer, APPEAL-FIX-4 8 Dec); 8000 at 375: full answers on phones, planner 5 Dec after site-13g)`); }
    const closed = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    if (closed[0] > closed[1] + 1) bad(`${tag} horizontal scroll (drawers closed) ${closed[0]} > ${closed[1]}`);
    await page.evaluate(() => document.querySelectorAll("details").forEach((d) => { d.open = true; }));
    await wait(250);
    const sw = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    if (sw[0] > sw[1] + 1) bad(`${tag} horizontal scroll (all drawers open) ${sw[0]} > ${sw[1]}`);
    await page.addScriptTag({ content: fs.readFileSync(AXE, "utf8") });
    const ax = await page.evaluate(async () => (await axe.run(document, { resultTypes: ["violations"] })).violations.map((v) => ({ id: v.id, impact: v.impact, n: v.nodes.length, first: v.nodes[0].target.join(" ") })));
    ax.forEach((v) => { console.log(`  axe ${tag}: ${v.id} (${v.impact}) x${v.n} e.g. ${v.first}`); if (v.impact === "serious" || v.impact === "critical") bad(`${tag} axe ${v.id} e.g. ${v.first}`); });
    // 44px targets: buttons, nav links, summaries, sliders and selects (links inside running text are exempt)
    const small = await page.evaluate((w) => [...document.querySelectorAll("button,summary,nav a,input[type=range],select")].filter((e) => { const b = e.getBoundingClientRect(); return b.width > 0 && (b.height < 43.5 || b.width < 43.5) && !(e.closest("nav") && w <= 760 && getComputedStyle(e.closest("nav")).display === "none"); }).map((e) => (e.id || e.tagName) + ":" + Math.round(e.getBoundingClientRect().width) + "x" + Math.round(e.getBoundingClientRect().height)), w);
    if (small.length) bad(`${tag} targets under 44px: ${small.slice(0, 6).join(", ")}`);
    const empty = await page.$$eval("svg.chart,svg.diagram", (a) => a.filter((s) => { const b = s.getBoundingClientRect(); return s.closest(".only-wide,.only-narrow") && getComputedStyle(s.closest(".only-wide,.only-narrow")).display === "none" ? false : (b.width < 50 || b.height < 30); }).length);
    if (empty) bad(`${tag} ${empty} chart(s) or diagram(s) have no size`);
    try { await page.screenshot({ path: `${SHOTS}/${tag}-open-full.png`, fullPage: true }); }
    catch (e) { await page.screenshot({ path: `${SHOTS}/${tag}-open-full.png`, clip: { x: 0, y: 0, width: w, height: 16000 }, captureBeyondViewport: true }); }
    await page.close();
  }
  console.log(`  layout, axe and targets: ${matrix.length} page loads`);
  {
    const page = await browser.newPage(); await page.setViewport({ width: 1280, height: 900 }); await hook(page, "controls");
    await page.goto(base + "/instrument", { waitUntil: "load" });
    const nd = await page.$$eval("details.drawer", (d) => d.length);
    const ndec = await (async () => { const p2 = await browser.newPage(); await p2.goto(base + "/decisions", { waitUntil: "load" }); const n = await p2.$$eval("details.drawer", (d) => d.length); await p2.close(); return n; })();
    console.log(`  ${nd} drawers on /instrument, ${ndec} on /decisions`);
    if (nd + ndec < 40) bad(`expected at least 40 drawers, found ${nd + ndec}`);
    await page.click('button[data-open="#verification"]');
    if ((await page.$$eval("#verification details", (d) => d.filter((x) => !x.open).length)) !== 0) bad("Expand all left a drawer closed");
    await page.click('button[data-close="#verification"]');
    if ((await page.$$eval("#verification details", (d) => d.filter((x) => x.open).length)) !== 0) bad("Collapse all left a drawer open");
    await page.click("#theme");
    if (!(await page.evaluate(() => document.documentElement.getAttribute("data-theme")))) bad("theme toggle did nothing");
    for (const [u, hash] of [["/instrument", "REQ-FUN-5"], ["/decisions", "DEC-06"], ["/instrument", "bug-D11"], ["/instrument", "change-record"], ["/glossary", "g-ttft"], ["/instrument", "inv01-table"]]) {
      const p2 = await browser.newPage(); await p2.setViewport({ width: 375, height: 812 }); p2.on("pageerror", (e) => bad("deep link: " + e.message));
      await p2.goto(base + u + "#" + hash, { waitUntil: "load" }); await wait(700);
      const r = await p2.evaluate((id) => { const t = document.getElementById(id); if (!t) return null; let closed = 0; for (let n = t; n; n = n.parentElement) if (n.tagName === "DETAILS" && !n.open) closed++; return { closed }; }, hash);
      if (!r) bad(`deep link ${u}#${hash}: no such id`); else if (r.closed) bad(`deep link ${u}#${hash}: ${r.closed} ancestor drawer(s) closed`);
      await p2.close();
    }
    // ---- REF-PAGES: glossary terms open their drawer and scroll to the term; references and glossary filters; test-engine page text ----
    const inView = (pg, id) => pg.evaluate((id) => { const t = document.getElementById(id); if (!t) return null; let closed = 0; for (let n = t; n; n = n.parentElement) if (n.tagName === "DETAILS" && !n.open) closed++; const r = t.getBoundingClientRect(); return { closed, top: r.top, h: window.innerHeight }; }, id);
    for (const w of [375, 1280]) for (const id of ["g-token", "g-kv-cache", "g-ttft", "g-rack-swing", "g-v-star"]) {
      const p2 = await browser.newPage(); await p2.setViewport({ width: w, height: 812 }); p2.on("pageerror", (e) => bad("glossary deep link: " + e.message));
      await p2.goto(base + "/glossary#" + id, { waitUntil: "load" }); await wait(1800);
      const r = await inView(p2, id);
      if (!r) bad(`glossary#${id}: no such term`); else if (r.closed) bad(`glossary#${id} at ${w}px: its group drawer stayed closed`); else if (r.top < -2 || r.top > r.h - 20) bad(`glossary#${id} at ${w}px: the term is not scrolled into view (top ${Math.round(r.top)} of ${r.h})`);
      await p2.close();
    }
    {   // a click on a term link on another page lands on the open term
      const p2 = await browser.newPage(); await p2.setViewport({ width: 1280, height: 900 }); await hook(p2, "term click");
      await p2.goto(base + "/levers/prefix-reuse", { waitUntil: "load" });
      const href = await p2.evaluate(() => { document.querySelectorAll("details").forEach((d) => { d.open = true; }); const a = document.querySelector('a[href^="/glossary#g-"]'); return a ? a.getAttribute("href") : null; });
      if (!href) bad("prefix-reuse: no link to a glossary term"); else {
        await Promise.all([p2.waitForNavigation({ waitUntil: "load" }), p2.evaluate((h) => document.querySelector('a[href="' + h + '"]').click(), href)]); await wait(1800);
        const r = await inView(p2, href.split("#")[1]);
        if (!r || r.closed || r.top < -2 || r.top > r.h - 20) bad(`click to ${href}: drawer ${r ? "closed " + r.closed : "missing"}, top ${r && Math.round(r.top)}`);
      }
      await p2.close();
    }
    {
      const p2 = await browser.newPage(); await p2.setViewport({ width: 1280, height: 900 }); await hook(p2, "glossary page");
      await p2.goto(base + "/glossary", { waitUntil: "load" });
      const g = await p2.evaluate(() => ({ groups: document.querySelectorAll("details.glgrp").length, open: document.querySelectorAll("details.glgrp[open]").length, start: document.querySelectorAll("ul.starthere li").length, box: !document.getElementById("glfilter").hidden }));
      if (g.groups !== 8 || g.open || g.start !== 6 || !g.box) bad("glossary: expected 8 closed group drawers, six start-here terms and a search box, got " + JSON.stringify(g));
      await p2.type("#glq", "tool wait");
      const q = await p2.evaluate(() => ({ shown: document.querySelectorAll("dt:not([hidden])").length, opened: document.querySelectorAll("details.glgrp[open]").length, hiddenGroups: document.querySelectorAll("details.glgrp[hidden]").length }));
      if (!q.shown || q.shown > 12 || !q.opened || !q.hiddenGroups) bad("glossary search 'tool wait': " + JSON.stringify(q));
      await p2.close();
    }
    {
      const p2 = await browser.newPage(); await p2.setViewport({ width: 1280, height: 900 }); await hook(p2, "references page");
      await p2.goto(base + "/references", { waitUntil: "load" });
      const g = await p2.evaluate(() => ({ groups: document.querySelectorAll("details.refgrp").length, open: document.querySelectorAll("details.refgrp[open]").length, chips: document.querySelectorAll(".kchip").length, box: !document.getElementById("reffilter").hidden, items: document.querySelectorAll(".reflist li[data-kind]").length }));
      if (g.groups !== 13 || g.open || g.chips < 8 || !g.box || g.items < 90) bad("references: expected 13 closed drawers, kind chips and a filter box, got " + JSON.stringify(g));
      await p2.type("#refq", "disaggregat");
      const a = await p2.evaluate(() => ({ shown: document.querySelectorAll(".reflist li[data-kind]:not([hidden])").length, opened: document.querySelectorAll("details.refgrp[open]").length, hiddenGroups: document.querySelectorAll("details.refgrp[hidden]").length }));
      if (!a.shown || a.shown > 30 || !a.opened || !a.hiddenGroups) bad("references filter 'disaggregat': " + JSON.stringify(a));
      await p2.$eval("#refq", (e) => { e.value = ""; e.dispatchEvent(new Event("input", { bubbles: true })); });
      await p2.click('.kchip[data-kind="dataset"]');
      const b = await p2.evaluate(() => [...document.querySelectorAll(".reflist li[data-kind]:not([hidden])")].map((l) => l.getAttribute("data-kind")));
      if (!b.length || b.some((k) => k !== "dataset")) bad("references kind chip 'dataset': " + JSON.stringify(b.slice(0, 5)));
      await p2.click('.kchip[data-kind="dataset"]');
      if ((await p2.evaluate(() => document.querySelectorAll(".reflist li[data-kind][hidden]").length)) !== 0) bad("references: clearing the kind chip left entries hidden");
      await p2.goto(base + "/references#ref-tracelab", { waitUntil: "load" }); await wait(400);
      const r = await inView(p2, "ref-tracelab");
      if (!r || r.closed) bad("references#ref-tracelab: the topic drawer stayed closed");
      await p2.close();
    }
    {
      const p2 = await browser.newPage(); await p2.setViewport({ width: 375, height: 812 }); await hook(p2, "instrument text");
      await p2.goto(base + "/instrument", { waitUntil: "load" });
      const t = await p2.evaluate(() => {
        const out = { ids: [], slash: false, subnav: document.querySelector(".subnav").getBoundingClientRect().height, shorts: 0, secs: 0, titles: [] };
        const w = document.createTreeWalker(document.querySelector("main"), NodeFilter.SHOW_TEXT);
        for (let n = w.nextNode(); n; n = w.nextNode()) {
          const el = n.parentElement; if (!el || el.closest("script,style")) continue;
          let hid = false; for (let d = el.closest("details"); d; d = d.parentElement && d.parentElement.closest("details")) { const sm = el.closest("summary"); if (!d.open && !(sm && sm.parentElement === d)) hid = true; }
          if (hid) continue;
          if (/\b(INV|DEC|REQ)-[A-Z0-9]/.test(n.nodeValue)) out.ids.push(n.nodeValue.trim().slice(0, 60));
          if (/\\'/.test(n.nodeValue)) out.slash = true;
        }
        document.querySelectorAll("section.qsec").forEach((s) => { out.secs++; if (s.querySelector(":scope > .wrap > p.inshort")) out.shorts++; const sm = s.querySelector(":scope > .wrap > details > summary"); if (sm) out.titles.push(sm.textContent.trim()); });
        return out;
      });
      if (t.ids.length) bad("instrument: internal identifiers in visible text: " + JSON.stringify(t.ids.slice(0, 5)));
      if (t.slash) bad("instrument: a stray backslash in visible text");
      if (t.subnav > 70) bad(`instrument: the anchor bar is ${Math.round(t.subnav)} px tall at 375 px (it must scroll in one row)`);
      if (!t.secs || t.shorts !== t.secs) bad(`instrument: ${t.shorts} of ${t.secs} sections have an In short line above their drawer`);
      if (t.titles.some((x) => /^More\b/i.test(x))) bad("instrument: a drawer title starts with 'More'");
      await p2.close();
    }
    await page.evaluate(() => { window.dispatchEvent(new Event("beforeprint")); });
    if ((await page.$$eval("details", (d) => d.filter((x) => !x.open).length)) !== 0) bad("beforeprint left a drawer closed");
    await page.evaluate(() => { window.dispatchEvent(new Event("afterprint")); });
    await page.close();
  }
  // ---- animations and calculators against the Python model ----------------------------------------------------
  const setRange = (page, sel, v) => page.evaluate((sel, v) => { const i = document.querySelector(sel); i.value = String(v); i.dispatchEvent(new Event(i.tagName === "SELECT" ? "change" : "input", { bubbles: true })); }, sel, v);
  const attr = (page, sel, a) => page.$eval(sel, (e, a) => e.getAttribute(a), a);
  let frameChecks = 0, calcChecks = 0;
  // ---- /approaches: the map reveals class by class, the task chart sweeps; with reduced motion nothing plays by itself --------
  {
    let n = 0;
    for (const reduced of [false, true]) for (const scheme of ["light", "dark"]) for (const w of [1280, 390]) {
      const tag = `approaches-${reduced ? "reduced-" : ""}${scheme}-${w}`;
      const page = await browser.newPage(); await page.setViewport({ width: w, height: 900 });
      await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: scheme }, { name: "prefers-reduced-motion", value: reduced ? "reduce" : "no-preference" }]);
      await hook(page, tag);
      await page.goto(base + "/approaches", { waitUntil: "load" });
      await page.evaluate(() => document.querySelectorAll("details").forEach((d) => { d.open = true; }));   // the map and task chart sit in the closed detail drawer
      const count = () => page.$eval("#ap-count", (e) => e.textContent);
      const shownMarks = () => page.$$eval("#ap-map [data-class]", (a) => a.filter((e) => !e.classList.contains("rv-off")).map((e) => +e.getAttribute("data-class")));
      const clipW = () => page.$eval("#ap-tl-clip-r", (e) => +e.getAttribute("width"));
      await page.$eval("#ap-map", (e) => e.scrollIntoView({ block: "center" })); await wait(1200);
      await page.waitForFunction(() => new Promise((r) => { const y = scrollY; setTimeout(() => r(scrollY === y), 250); }), { timeout: 10000 });
      if (reduced) {
        if ((await count()) !== "6 of 6 classes shown") bad(`${tag}: reduced motion: the map did not start fully shown (${await count()})`);
        if ((await page.$eval("#ap-play", (b) => b.getAttribute("aria-pressed"))) !== "false") bad(`${tag}: reduced motion: the map started playing`);
        if ((await page.$eval("#ap-tl-out", (e) => e.textContent)) !== "300 s") bad(`${tag}: reduced motion: the task chart did not start fully shown`);
      } else if ((await page.$eval("#ap-play", (b) => b.getAttribute("aria-pressed"))) !== "true" && (await count()) === "6 of 6 classes shown") bad(`${tag}: the map did not start playing when scrolled into view`);
      await page.click("#ap-all");
      if ((await count()) !== "6 of 6 classes shown" || (await shownMarks()).length === 0 || Math.min(...(await shownMarks())) < 1) bad(`${tag}: Show all`);
      const total = (await shownMarks()).length;
      await page.click("#ap-step");
      if ((await count()) !== "1 of 6 classes shown" || Math.max(...(await shownMarks())) !== 1) bad(`${tag}: Step did not show class 1 only (${await count()})`);
      await page.click("#ap-step"); await page.click("#ap-step");
      if ((await count()) !== "3 of 6 classes shown" || Math.max(...(await shownMarks())) !== 3) bad(`${tag}: three steps did not show classes 1 to 3`);
      await page.click("#ap-all");
      if ((await shownMarks()).length !== total) bad(`${tag}: Show all after steps lost markers`);
      const x0 = +(await attr(page, "#ap-tl", "data-x0")), x1 = +(await attr(page, "#ap-tl", "data-x1")), mx = +(await attr(page, "#ap-tl", "data-max"));
      for (const [v, secs] of [[0, 0], [500, mx / 2], [1000, mx]]) {
        await setRange(page, "#ap-tl-t", v);
        if (Math.abs((await clipW()) - (x0 + (x1 - x0) * v / 1000)) > 0.01 || (await page.$eval("#ap-tl-out", (e) => e.textContent)) !== Math.round(secs) + " s") bad(`${tag}: task chart at ${v}/1000 gives width ${await clipW()}`);
      }
      await page.click("#ap-tl-play"); await wait(500);
      if ((await page.$eval("#ap-tl-play", (b) => b.getAttribute("aria-pressed"))) !== "true") bad(`${tag}: the task chart's Play did not play`);
      await wait(300); await page.click("#ap-tl-play");
      if ((await page.$eval("#ap-tl-play", (b) => b.getAttribute("aria-pressed"))) !== "false") bad(`${tag}: the task chart's Pause did not pause`);
      await page.click("#ap-tl-reset");
      if ((await page.$eval("#ap-tl-out", (e) => e.textContent)) !== Math.round(mx) + " s") bad(`${tag}: Show all on the task chart`);
      n++; await page.close();
    }
    console.log(`  /approaches: ${n} reveal and sweep runs`);
  }
  // ---- /proposals: each diagram starts when scrolled to, replays, and with reduced motion shows one still state and no Replay button ------
  {
    let n = 0;
    for (const reduced of [false, true]) for (const scheme of ["light", "dark"]) for (const w of [1280, 390]) {
      const tag = `proposals-${reduced ? "reduced-" : ""}${scheme}-${w}`;
      const page = await browser.newPage(); await page.setViewport({ width: w, height: 900 });
      await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: scheme }, { name: "prefers-reduced-motion", value: reduced ? "reduce" : "no-preference" }]);
      await hook(page, tag);
      await page.goto(base + "/proposals", { waitUntil: "load" });
      await page.evaluate(() => document.querySelectorAll("details.detail").forEach((d) => { d.open = true; }));   // the diagrams sit in the closed detail drawer
      const ids = await page.$$eval(".pdiag", (a) => a.map((e) => e.id));
      if (ids.length !== 5) bad(`${tag}: ${ids.length} diagrams, expected 5`);
      for (const id of ids) {
        await page.$eval("#" + id, (e) => e.scrollIntoView({ block: "center", behavior: "instant" })); await wait(900);
        const st = await page.$eval("#" + id, (e) => ({ run: e.classList.contains("pa-run"), btn: !e.querySelector(".preplay").hidden && getComputedStyle(e.querySelector(".preplay")).display !== "none", anim: e.getAnimations({ subtree: true }).length }));
        if (reduced) {
          if (st.run || st.btn || st.anim) bad(`${tag}: ${id}: reduced motion: animations ${st.anim}, run ${st.run}, Replay shown ${st.btn}`);
        } else {
          if (!st.run || !st.anim) bad(`${tag}: ${id}: did not start when scrolled to (run ${st.run}, animations ${st.anim})`);
          await page.click("#" + id + " .preplay"); await wait(200);
          const again = await page.$eval("#" + id, (e) => e.getAnimations({ subtree: true }).filter((x) => x.playState === "running").length);
          if (!again) bad(`${tag}: ${id}: Replay did not start an animation`);
          const w2 = await page.$eval("#" + id + " .preplay", (b) => b.getBoundingClientRect().height);
          if (w2 < 43.5) bad(`${tag}: ${id}: the Replay button is ${w2}px tall`);
        }
        n++;
      }
      await page.close();
    }
    console.log(`  /proposals: ${n} diagram runs`);
  }
  for (const [u, lever, aid, cid] of [["/levers/prefix-reuse", "prefix-reuse", "anim-prefix", "calc-prefix"], ["/levers/park-resume", "park-resume", "anim-park", "calc-park"], ["/levers/token-mask", "token-mask", "anim-mask", "calc-mask"]]) {
    for (const scheme of ["light", "dark"]) for (const w of [1280, 390]) {
      const tag = `anim-${lever}-${scheme}-${w}`;
      const page = await browser.newPage(); await page.setViewport({ width: w, height: 900 });
      await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: scheme }]);
      await hook(page, tag);
      await page.goto(base + u, { waitUntil: "load" });
      await page.evaluate(() => document.querySelectorAll("details.detail").forEach((d) => { d.open = true; }));   // the animation and calculator sit in the closed detail drawer
      const A = "#" + aid;
      await page.$eval(A, (e) => e.scrollIntoView({ block: "center" })); await wait(900);
      await page.waitForFunction(() => new Promise((r) => { const y = scrollY; setTimeout(() => r(scrollY === y), 250); }), { timeout: 10000 }); await wait(300);  // smooth scroll settled, so a late in-view event cannot restart play after Reset
      if (lever === "token-mask") { if ((await attr(page, A, "data-playing")) !== "1") bad(`${tag}: did not start playing when scrolled into view`); }
      else {   // brief ANIM-C: park-resume and prefix-reuse open on step 0, paused, and wait for Play
        if ((await attr(page, A, "data-playing")) === "1" || (await attr(page, A, "data-frame")) !== "0") bad(`${tag}: did not wait on step 0 for Play`);
        await page.click(A + " .controls .play"); await wait(500);
        if ((await attr(page, A, "data-playing")) !== "1") bad(`${tag}: Play did not start the animation`);
      }
      await page.click(A + " .controls button:last-of-type");                                   // Reset
      if ((await attr(page, A, "data-frame")) !== "0" || (await attr(page, A, "data-playing")) === "1") bad(`${tag}: reset did not go to frame 0 and pause`);
      const btn = async (label) => page.$eval(`${A} button[aria-label="${label}"]`, (b) => b.click());
      await btn("Step forward"); await btn("Step forward");
      if ((await attr(page, A, "data-frame")) !== "2") bad(`${tag}: two steps forward gave frame ${await attr(page, A, "data-frame")}`);
      await btn("Step back");
      if ((await attr(page, A, "data-frame")) !== "1") bad(`${tag}: step back gave frame ${await attr(page, A, "data-frame")}`);
      await page.focus(A); await page.keyboard.press("ArrowRight");
      if ((await attr(page, A, "data-frame")) !== "2") bad(`${tag}: ArrowRight did not step`);
      await page.keyboard.press("Space"); await wait(800);
      if ((await attr(page, A, "data-playing")) !== "1" || +(await attr(page, A, "data-frame")) < 2) bad(`${tag}: Space did not play`);
      await page.keyboard.press("Space");
      if ((await attr(page, A, "data-playing")) !== "0") bad(`${tag}: Space did not pause`);
      const cap = await page.$eval(A + " .caption", (c) => c.textContent);
      if (!cap || cap.length < 20) bad(`${tag}: empty caption`);
      // key frames against the Python model, reached through the scrub bar
      if (lever === "token-mask") {
        for (const f of EXP[lever].frames) {
          await setRange(page, A + ' input[type=range]', f.frame);
          const got = { lm: +(await attr(page, A, "data-lm-cycles")), rows: +(await attr(page, A, "data-rows")), allowed: +(await attr(page, A, "data-allowed")) };
          if (got.lm !== f.lm_cycles || got.rows !== f.rows || got.allowed !== f.allowed) bad(`${tag}: frame ${f.frame} ${JSON.stringify(got)} against Python ${JSON.stringify(f)}`); else frameChecks++;
        }
      } else {
        for (const f of EXP[lever].frames) {
          const idx = await page.evaluate((aid, l, s) => window.LAB.anims[aid].stepEndFrame(l, s), aid, f.lane, f.step);
          if (idx < 0) { bad(`${tag}: no frame at the end of ${f.lane} step ${f.step}`); continue; }
          await setRange(page, A + ' input[type=range]', idx);
          const got = await page.$eval(`${A} text[data-lane="${f.lane}"]`, (t) => ({ c: +t.getAttribute("data-cycles"), e: +t.getAttribute("data-energy") }));
          const t = +(await attr(page, A, "data-t"));
          if (got.c !== f.cycles || !close(got.e, f.energy_j) || !close(t, f.wall_s)) bad(`${tag}: ${f.lane} end of call ${f.step + 1}: ${JSON.stringify(got)} t=${t} against Python cycles ${f.cycles} energy ${f.energy_j} t ${f.wall_s}`); else frameChecks++;
        }
      }
      const mid = Math.floor(+(await page.$eval(A + ' input[type=range]', (i) => i.max)) / 2);
      await setRange(page, A + ' input[type=range]', mid);
      const el = await page.$(A); await el.screenshot({ path: `${SHOTS}/${tag}-mid.png` });
      // calculator at every reference point
      const C = "#" + cid;
      for (const pt of EXP[lever].calc) {
        for (const [k, v] of Object.entries(pt.params)) await setRange(page, `${C} [name="${k}"]`, v);
        if (lever === "token-mask") {
          const m = +(await page.$eval(`${C} [data-out="masked-cycles"]`, (e) => e.getAttribute("data-v")));
          const um = +(await page.$eval(`${C} [data-out="unmasked-cycles"]`, (e) => e.getAttribute("data-v")));
          if (m !== pt.results.masked || um !== pt.results.unmasked) bad(`${tag}: calculator ${JSON.stringify(pt.params)} gave ${m}/${um} against Python ${pt.results.masked}/${pt.results.unmasked}`); else calcChecks++;
        } else {
          for (const [opt, want] of Object.entries(pt.results)) {
            const e = +(await page.$eval(`${C} [data-out="${opt}-energy"]`, (x) => x.getAttribute("data-v")));
            const wl = +(await page.$eval(`${C} [data-out="${opt}-wall"]`, (x) => x.getAttribute("data-v")));
            const cy = +(await page.$eval(`${C} [data-out="${opt}-engine"]`, (x) => x.getAttribute("data-cycles")));
            if (!close(e, want.energy_j) || !close(wl, want.wall_s) || cy !== want.cycles) bad(`${tag}: calculator ${JSON.stringify(pt.params)} ${opt}: ${e} J ${wl} s ${cy} cyc against Python ${want.energy_j} ${want.wall_s} ${want.cycles}`); else calcChecks++;
          }
        }
      }
      const cel = await page.$(C); await cel.screenshot({ path: `${SHOTS}/${tag}-calc.png` });
      const sw = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
      if (sw[0] > sw[1] + 1) bad(`${tag} horizontal scroll after the calculator ran ${sw[0]} > ${sw[1]}`);
      await page.close();
    }
    // reduced motion: nothing plays by itself
    const page = await browser.newPage(); await page.setViewport({ width: 1280, height: 900 });
    await page.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: "reduce" }]);
    await hook(page, "reduced-" + lever);
    await page.goto(base + u, { waitUntil: "load" });
    await page.evaluate(() => document.querySelectorAll("details.detail").forEach((d) => { d.open = true; }));
    await page.$eval("#" + aid, (e) => e.scrollIntoView({ block: "center" })); await wait(1500);
    if ((await attr(page, "#" + aid, "data-playing")) === "1" || (await attr(page, "#" + aid, "data-frame")) !== "0") bad(`reduced motion: ${lever} animation played by itself`);
    if ((await page.evaluate(() => getComputedStyle(document.documentElement).scrollBehavior)) !== "auto") bad("reduced motion: smooth scrolling still on");
    await page.close();
  }
  // /many-chips: the splitting figure shows its still frame without scripts, steps, scrubs and resets with them (frames equal the model's, embedded beside the figure), and plays nothing by itself with reduced motion
  for (const reduce of [false, true]) {
    const page = await browser.newPage(); await page.setViewport({ width: 375, height: 800 });
    await page.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: reduce ? "reduce" : "no-preference" }]);
    await hook(page, "many-chips-anim" + (reduce ? "-reduced" : ""));
    await page.goto(base + "/many-chips", { waitUntil: "load" });
    const fig = "#anim-splitting";
    await page.$eval(fig, (e) => e.scrollIntoView({ block: "center" })); await wait(300);
    const info = await page.evaluate((s) => { const f = document.querySelector(s), d = JSON.parse(f.querySelector("script.anim-frames").textContent); return { n: d.frames.length, still: d.still, frames: d.frames.map((x) => x.c), step: f.getAttribute("data-step") }; }, fig);
    if (info.n < 3) bad("many-chips: the splitting figure has " + info.n + " frames");
    if (reduce && info.step !== null) bad("many-chips: reduced motion started the splitting figure by itself");
    if (!reduce) await page.evaluate((s) => { const f = document.querySelector(s); if (f.querySelector(".a-play").getAttribute("aria-label") === "Pause") f.querySelector(".a-play").click(); }, fig);
    for (const k of [0, Math.floor(info.n / 2), info.n - 1]) {
      await page.evaluate((s, k) => { const sc = document.querySelector(s + " .a-scrub"); sc.value = k; sc.dispatchEvent(new Event("input", { bubbles: true })); }, fig, k);
      const cap = await page.$eval(fig + " .anim-cap", (e) => e.textContent);
      if (cap !== info.frames[k]) bad(`many-chips: splitting figure frame ${k}: caption differs from the model's`); else frameChecks++;
    }
    await page.click(fig + " .a-next").catch(() => {}); await page.click(fig + " .a-reset").catch(() => {});
    const after = await page.$eval(fig + " .anim-cap", (e) => e.textContent);
    if (after !== info.frames[0]) bad("many-chips: Reset did not return the splitting figure to its first frame");
    const sw = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    if (sw[0] > sw[1] + 1) bad(`many-chips: horizontal scroll after the animation ran ${sw[0]} > ${sw[1]}`);
    await page.close();
  }
  console.log(`  ${frameChecks} key frames and ${calcChecks} calculator results matched the Python model`);

  // ---- the design selector on /proposals: step through every option and compare the panel with the result files ----
  {
    const REPO = path.join(__dirname, "..");
    const jcache = {};
    const jf = (p) => (jcache[p] = jcache[p] || JSON.parse(fs.readFileSync(path.join(REPO, p), "utf8")));
    const walk = (node, p) => { let out = [node]; for (const k of p) { const nx = []; for (const x of out) { if (x && typeof x === "object" && !Array.isArray(x)) { if (k === "*") nx.push(...Object.values(x)); else if (k in x) nx.push(x[k]); } else if (Array.isArray(x) && Number.isInteger(k) && k < x.length) nx.push(x[k]); } out = nx; } return out; };
    const resolve = (files, pv) => { if (pv.a === "one") return 1; const v = walk(jf(files[pv.f].path), pv.p); if (pv.a === "len") return Object.keys(v[0]).length; if (pv.a === "val") return typeof v[0] === "number" ? v[0] : null; const xs = v.filter((x) => typeof x === "number" && x > 0); return xs.length ? Math.exp(xs.reduce((a, b) => a + Math.log(b), 0) / xs.length) : null; };
    const dec = (t) => (t.split(".")[1] || "").length;
    const within = (shown, want, unit = 1) => Math.abs(parseFloat(shown.replace(/,/g, "")) - want * unit) <= 0.5 * Math.pow(10, -dec(shown)) + 1e-12;
    const page = await browser.newPage(); await page.setViewport({ width: 1280, height: 900 }); await hook(page, "selector");
    await page.goto(base + "/proposals", { waitUntil: "load" });
    await page.evaluate(() => document.querySelectorAll("details").forEach((d) => { if (!d.closest("nav")) d.open = true; }));
    const D = await page.evaluate(() => JSON.parse(document.getElementById("ps-data").textContent));
    if (await page.evaluate(() => document.querySelectorAll("nav details.ng[open]").length)) bad("selector: a nav group menu is open on load");
    if (await page.$eval("#ps-d", (e) => e.form.hidden)) bad("selector: controls still hidden with scripts on");
    let steps = 0, greyed = 0, fails_seen = 0;
    const setv = async (id, v) => { await page.select("#" + id, v); };
    const read = () => page.evaluate(() => { const g = (f) => document.querySelector(`#ps-panel [data-f="${f}"]`).textContent; return { chips: g("chips"), cost: g("cost"), tok: g("tok"), ttft: g("ttft"), sess: g("sess"), energy: g("energy"), verdict: g("verdict"), badge: g("badge"), why: g("why"), binding: g("binding"), knee: g("knee"), prec: g("prec"), ref16: g("ref16"), alone: g("alone"), rowvis: Object.fromEntries(["ref16", "alone"].map((f) => [f, !document.querySelector(`#ps-panel [data-row="${f}"]`).hidden])), val: [...document.querySelectorAll("#ps-panel svg.chart text.val")].map((t) => t.textContent), bars: [...document.querySelectorAll("#ps-panel svg.chart rect.bar")].map((r) => +r.getAttribute("width")) }; });
    for (const dsg of D.designs) {
      await setv("ps-d", dsg.id);
      for (const wl of D.workloads) {
        const wOpt = await page.$eval(`#ps-w option[value="${wl.id}"]`, (o) => ({ dis: o.disabled, t: o.textContent }));
        const anyRun = D.links.some((l) => D.recs[`${dsg.id}|${wl.id}|${l.id}`]);
        if (wOpt.dis === anyRun) bad(`selector: ${dsg.id} / ${wl.id}: workload option disabled=${wOpt.dis} but runs exist=${anyRun}`);
        if (!anyRun) { greyed++; if (!/not run/.test(wOpt.t)) bad(`selector: ${dsg.id}/${wl.id} greyed without "not run"`); continue; }
        await setv("ps-w", wl.id);
        for (const lk of D.links) {
          const key = `${dsg.id}|${wl.id}|${lk.id}`, rec = D.recs[key];
          const lOpt = await page.$eval(`#ps-l option[value="${lk.id}"]`, (o) => ({ dis: o.disabled, t: o.textContent }));
          if (lOpt.dis === !!rec) bad(`selector ${key}: link option disabled=${lOpt.dis} but run=${!!rec}`);
          if (!rec) { greyed++; if (!/not run/.test(lOpt.t)) bad(`selector ${key}: greyed without "not run"`); continue; }
          await setv("ps-l", lk.id); steps++;
          const got = await read();
          const failing = rec.fail != null;
          for (const f of (failing ? ["verdict", "badge"] : ["chips", "cost", "tok", "ttft", "sess", "energy", "verdict", "badge", "why", "binding", "knee", "prec", "ref16", "alone"])) if (rec.s[f] === undefined ? (failing === false && got[f] !== undefined && got[f] !== null && got.rowvis[f]) : got[f] !== rec.s[f]) bad(`selector ${key}: ${f} shows "${got[f]}", the data says "${rec.s[f]}"`);
          const vis = await page.evaluate(() => ({ full: !document.querySelector('#ps-panel [data-sec="full"]').hidden, fail: !document.querySelector('#ps-panel [data-sec="fail"]').hidden, near: (document.querySelector("#ps-panel button[data-near]") || {}).textContent || "" }));
          if (vis.full === failing || vis.fail !== failing) bad(`selector ${key}: sections full=${vis.full} fail=${vis.fail} for a ${failing ? "missed" : "met"} target`);
          if (failing) { const want = rec.near ? "Nearest design that met it: " + D.designs.filter((x) => x.id === rec.near)[0].label : ""; if (vis.near !== want) bad(`selector ${key}: nearest-design button "${vis.near}", expected "${want}"`); fails_seen++; continue; }
          // numbers against the result files, resolved here by this script's own reader
          const me = {}, rf = {};
          for (const [k, pv] of Object.entries(rec.prov.me)) me[k] = resolve(D.files, pv);
          for (const [k, pv] of Object.entries(rec.prov.ref)) rf[k] = resolve(D.files, pv);
          const two = (t) => { const m = t.match(/\d[\d,]*\.?\d*/g); return [m[0], m[m.length - 1]]; };
          const chk = (name, shown, want, unit) => { if (!within(shown, want, unit)) bad(`selector ${key}: ${name} shows ${shown}, result file gives ${want}`); };
          let n = two(got.cost); chk("cost", n[0], me.cost); chk("ref cost", n[1], rf.cost);
          n = two(got.tok); chk("tok", n[0], me.tok); chk("ref tok", n[1], rf.tok);
          n = two(got.sess); chk("sessions", n[0], me.sess); chk("ref sessions", n[1], rf.sess);
          n = two(got.chips); chk("chips", n[0], me.chips); chk("ref chips", n[1], rf.chips);
          if (me.energy) { n = two(got.energy); chk("energy", n[0], me.energy); chk("ref energy", n[1], rf.energy); }
          const tm = [...got.ttft.matchAll(/(\d[\d.]*) (ms|s)/g)]; if (tm.length !== 2) bad(`selector ${key}: first token text ${got.ttft}`); else { chk("ttft", tm[0][1], me.ttft, tm[0][2] === "ms" ? 1000 : 1); chk("ref ttft", tm[1][1], rf.ttft, tm[1][2] === "ms" ? 1000 : 1); }
          if (dsg.id !== "capacity") { const rr = got.verdict.match(/\(([\d.]+)x the cost/); if (!rr || !within(rr[1], me.ratio)) bad(`selector ${key}: ratio ${rr && rr[1]} against ${me.ratio}`); }
          // the bars: text and proportion
          if (got.val.length !== 6) bad(`selector ${key}: ${got.val.length} bar labels, expected 6`);
          else for (let i = 0; i < 3; i++) { const mv = [me.cost, me.tok, me.sess][i], rv = [rf.cost, rf.tok, rf.sess][i]; const w1 = got.bars[2 * i], w2 = got.bars[2 * i + 1]; { const vm = Math.max(mv, rv); for (const [w_, v_] of [[w1, mv], [w2, rv]]) { const ex = 220 * v_ / vm; if (ex > 2.01 && Math.abs(w_ - ex) > 0.06) bad(`selector ${key}: bar ${i} width ${w_} against ${ex.toFixed(2)} for value ${v_}`); } } }
        }
      }
    }
    // the static table lists every simulated combination
    const rows = await page.$$eval("#ps-table tbody tr", (r) => r.length);
    if (rows !== Object.keys(D.recs).length) bad(`selector: table has ${rows} rows for ${Object.keys(D.recs).length} combinations`);
    // no scripts: the default panel and the table are in the HTML
    const nj = await browser.newPage(); await nj.setJavaScriptEnabled(false); await nj.setViewport({ width: 375, height: 812 });
    await nj.goto(base + "/proposals", { waitUntil: "load" });
    const nojs = await nj.evaluate(() => { const f = document.querySelector("#ps-d").form; return { hidden: getComputedStyle(f).display === "none", cost: document.querySelector('#ps-panel [data-f="cost"]').textContent, rows: document.querySelectorAll("#ps-table tbody tr").length }; });
    if (!nojs.hidden || !/a task/.test(nojs.cost) || nojs.rows !== rows) bad("selector without scripts: " + JSON.stringify(nojs));
    await nj.close();
    // narrow screen and dark: no sideways scroll with the panel showing a failed-to-reach-target option, targets at least 44px
    for (const [w, scheme] of [[375, "light"], [375, "dark"], [1280, "dark"]]) {
      const p2 = await browser.newPage(); await p2.setViewport({ width: w, height: 900 }); await p2.emulateMediaFeatures([{ name: "prefers-color-scheme", value: scheme }]); await hook(p2, "selector-" + w);
      await p2.goto(base + "/proposals", { waitUntil: "load" });
      await p2.evaluate(() => document.querySelectorAll("details").forEach((d) => { if (d.id !== "ps-table" && !d.closest("nav")) d.open = true; }));
      await p2.select("#ps-d", "lp4-n4"); await wait(100);
      const sw2 = await p2.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
      if (sw2[0] > sw2[1] + 1) bad(`selector ${w} ${scheme}: horizontal scroll ${sw2[0]} > ${sw2[1]}`);
      const el = await p2.$("#psel"); await el.screenshot({ path: `${SHOTS}/selector-${w}-${scheme}.png` });
      await p2.close();
    }
    // nav group menus close on Escape, on an outside click and on scroll; the sticky header never covers the selector's heading
    {
      const p3 = await browser.newPage(); await p3.setViewport({ width: 1280, height: 900 }); await hook(p3, "selector-nav");
      await p3.goto(base + "/proposals", { waitUntil: "load" });
      const open = async () => { await p3.evaluate(() => { document.querySelector("nav details.ng > summary").click(); }); return p3.evaluate(() => document.querySelectorAll("nav details.ng[open]").length); };
      if ((await open()) !== 1) bad("nav: a group did not open");
      await p3.keyboard.press("Escape"); if (await p3.evaluate(() => document.querySelectorAll("nav details.ng[open]").length)) bad("nav: Escape left a group open");
      await open(); await p3.mouse.click(5, 600); if (await p3.evaluate(() => document.querySelectorAll("nav details.ng[open]").length)) bad("nav: an outside click left a group open");
      await open(); await p3.evaluate(() => window.scrollBy(0, 400)); await wait(200); if (await p3.evaluate(() => document.querySelectorAll("nav details.ng[open]").length)) bad("nav: scrolling left a group open");
      await p3.goto(base + "/proposals#psel", { waitUntil: "load" }); await wait(900);
      const g = await p3.evaluate(() => ({ h: document.querySelector("header.top").getBoundingClientRect().bottom, t: document.querySelector("#psel .pselh").getBoundingClientRect().top, open: document.querySelectorAll("nav details.ng[open]").length }));
      if (g.t < g.h - 1) bad(`selector heading at ${g.t}px sits under the sticky header (${g.h}px)`);
      if (g.open) bad("nav: a group is open after jumping to the selector");
      await p3.close();
    }
    await page.close();
    console.log(`  selector: ${steps} options stepped through and matched the result files, ${greyed} unrun combinations greyed "not run", ${fails_seen} missed-target panels compact`);
  }
  if (process.argv.includes("--links")) {
    const urls = new Set();
    for (const f of fs.readdirSync(PUB, { recursive: true }).filter((f) => f.endsWith(".html"))) for (const m of fs.readFileSync(path.join(PUB, f), "utf8").matchAll(/href="(https:[^"]+)"/g)) urls.add(m[1].replace(/#.*/, ""));
    for (const u of urls) { try { const r = await fetch(u, { method: "HEAD", redirect: "follow" }); if (!r.ok) console.log(`  note: link ${u} -> ${r.status}`); } catch (e) { console.log(`  note: link ${u}: ${e.message}`); } }
    console.log("looked at", urls.size, "links");
  }
  await browser.close(); srv.close();
  console.log(fails ? `${fails} failure(s)` : "all checks passed"); process.exit(fails ? 1 : 0);
})();
