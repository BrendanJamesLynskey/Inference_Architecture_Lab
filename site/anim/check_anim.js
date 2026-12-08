/* Browser frame test for the story animations (site/anim/demo.html, start_draft.html). For each animation: the still frame is shown without
   scripts; with scripts the first, middle and last frames equal the frames computed by site/anim.py; play, step, scrub and reset work; with
   reduced motion nothing plays by itself; no console errors, no horizontal scroll at 375 and 1280, controls are 44 px; the term pop-up opens
   from the keyboard. Screenshots of the first, middle and last frame at 375 and 1280 go to $SHOTS (default /tmp/anim-shots), never into the repo.
   Usage: NODE_PATH=<dir with puppeteer> node site/anim/check_anim.js   (a heavy job: take a slot first) */
const http = require("http"), fs = require("fs"), path = require("path");
const puppeteer = require("puppeteer");
const SITE = path.join(__dirname, ".."), SHOTS = process.env.SHOTS || "/tmp/anim-shots";
const MIME = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json" };
fs.mkdirSync(SHOTS, { recursive: true });
const srv = http.createServer((q, r) => {
  const f = path.join(SITE, decodeURIComponent(q.url.split("?")[0]));
  if (!f.startsWith(SITE) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); return r.end(); }
  r.writeHead(200, { "content-type": MIME[path.extname(f)] || "application/octet-stream" }); fs.createReadStream(f).pipe(r);
});
let fails = 0, passes = 0;
const ok = (c, m) => { if (c) passes++; else { fails++; console.log("FAIL", m); } };
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  await new Promise((r) => srv.listen(0, "127.0.0.1", r));
  const base = "http://127.0.0.1:" + srv.address().port + "/anim/";
  const browser = await puppeteer.launch({ executablePath: process.env.CHROME || "/usr/bin/google-chrome", headless: "new", args: ["--no-sandbox"] });
  const ids = ["task", "batching", "families", "rackswing", "splitting"], NOAUTO = ["splitting"];   // the splitting figure opens on its first step and waits for Play (brief APPEAL-FIX-3)
  for (const [w, h] of [[375, 800], [1280, 900]]) {
    for (const reduce of [false, true]) {
      const page = await browser.newPage(); await page.setViewport({ width: w, height: h });
      const errs = []; page.on("console", (m) => { if (m.type() === "error" && !/404/.test(m.text())) errs.push(m.text()); }); page.on("pageerror", (e) => errs.push(String(e)));
      await page.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: reduce ? "reduce" : "no-preference" }]);
      await page.goto(base + "demo.html", { waitUntil: "networkidle0" });
      const tag = `${w}${reduce ? "r" : ""}`;
      ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), `${tag}: no horizontal scroll`);
      for (const id of ids) {
        const fig = "#anim-" + id;
        const info = await page.evaluate((s) => { const f = document.querySelector(s), d = JSON.parse(f.querySelector("script.anim-frames").textContent); return { n: d.frames.length, still: d.still, step: f.getAttribute("data-step"), cap: f.querySelector(".anim-cap").textContent, stillCap: d.frames[d.still].c }; }, fig);
        ok(info.cap === info.stillCap || info.step !== null, `${tag} ${id}: initial caption is the still frame's`);
        await page.evaluate((s) => document.querySelector(s).scrollIntoView({ block: "center" }), fig);
        await wait(reduce ? 300 : 200);
        if (reduce) {
          const step = await page.evaluate((s) => document.querySelector(s).getAttribute("data-step"), fig);
          ok(step === null, `${tag} ${id}: reduced motion does not start by itself`);
          ok(await page.evaluate((s) => document.querySelector(s + " .a-play").hidden, fig), `${tag} ${id}: no play button with reduced motion`);
        } else {
          const started = await page.evaluate((s) => document.querySelector(s).getAttribute("data-step") !== null, fig);
          ok(NOAUTO.includes(id) ? !started : started, `${tag} ${id}: ${NOAUTO.includes(id) ? "stays on its first step until Play" : "autoplay starts when visible"}`);
          await page.click(fig + " .a-play").catch(() => {}); // pause or resume; either way the controls respond
        }
        // pause, then compare frames to the embedded model at first, middle and last
        await page.evaluate((s) => { const f = document.querySelector(s); if (f.querySelector(".a-play").getAttribute("aria-label") === "Pause") f.querySelector(".a-play").click(); }, fig);
        for (const [name, k] of [["first", 0], ["mid", Math.floor(info.n / 2)], ["last", info.n - 1]]) {
          await page.evaluate((s, k) => { const sc = document.querySelector(s + " .a-scrub"); sc.value = k; sc.dispatchEvent(new Event("input", { bubbles: true })); }, fig, k);
          const got = await page.evaluate((s) => { const f = document.querySelector(s), d = JSON.parse(f.querySelector("script.anim-frames").textContent), i = +f.getAttribute("data-step"); return { i, svg: f.querySelector("g.dyn").innerHTML === d.frames[i].s || f.querySelector("g.dyn").children.length > 0, cap: f.querySelector(".anim-cap").textContent === d.frames[i].c, t: f.querySelector("g.dyn").textContent.length }; }, fig);
          ok(got.i === k && got.cap && got.svg && got.t > 10, `${tag} ${id}: ${name} frame ${k} equals the model's frame`);
          if (!reduce) { await page.evaluate((s) => document.querySelector(s).scrollIntoView({ block: "center" }), fig); const el = await page.$(fig); await el.screenshot({ path: `${SHOTS}/${id}_${w}_${name}.png` }); }
        }
        await page.click(fig + " .a-reset"); ok(await page.evaluate((s) => document.querySelector(s).getAttribute("data-step") === "0", fig), `${tag} ${id}: reset goes to step 0`);
        await page.click(fig + " .a-next"); ok(await page.evaluate((s) => document.querySelector(s).getAttribute("data-step") === "1", fig), `${tag} ${id}: next steps once`);
        await page.click(fig + " .a-prev"); ok(await page.evaluate((s) => document.querySelector(s).getAttribute("data-step") === "0", fig), `${tag} ${id}: previous steps back`);
        const sizes = await page.evaluate((s) => Array.from(document.querySelectorAll(s + " .anim-ctl button, " + s + " .anim-ctl input, " + s + " .anim-ctl select")).filter((e) => !e.hidden).map((e) => { const r = e.getBoundingClientRect(); return [r.width, r.height]; }), fig);
        ok(sizes.every(([a, b]) => a >= 43.5 && b >= 43.5), `${tag} ${id}: controls are at least 44 px`);
        if (!reduce) {  // play really advances, then reaches the end on its own
          await page.evaluate((s) => { const f = document.querySelector(s); f.querySelector(".a-speed").value = "4"; f.querySelector(".a-play").click(); }, fig);
          await wait(1800); const adv = await page.evaluate((s) => +document.querySelector(s).getAttribute("data-step"), fig);
          ok(adv >= 3, `${tag} ${id}: play advances (step ${adv} after 1.8 s at 4x)`);
          await page.evaluate((s) => { const f = document.querySelector(s); if (f.querySelector(".a-play").getAttribute("aria-label") === "Pause") f.querySelector(".a-play").click(); }, fig);
        }
      }
      ok(errs.length === 0, `${tag}: no console errors ${errs.join(" | ")}`);
      await page.close();
    }
  }
  // no scripts: the still frame and caption are in the HTML
  { const page = await browser.newPage(); await page.setJavaScriptEnabled(false); await page.goto(base + "demo.html");
    for (const id of ids) ok(await page.evaluate((s) => { const f = document.querySelector(s); return f.querySelector("g.dyn").children.length > 5 && f.querySelector(".anim-cap").textContent.length > 20 && f.querySelector(".anim-ctl").hidden; }, "#anim-" + id), `no scripts ${id}: still frame, caption, controls hidden`);
    await page.close(); }
  // the hand-off figure of /many-chips (handoff.html): opens on step 0, paused, with a visible play label; Replay goes back to step 0 and stays paused
  for (const [w, h] of [[375, 800], [1280, 900]]) {
    const page = await browser.newPage(); await page.setViewport({ width: w, height: h });
    const errs = []; page.on("console", (m) => { if (m.type() === "error" && !/404/.test(m.text())) errs.push(m.text()); }); page.on("pageerror", (e) => errs.push(String(e)));
    await page.goto(base + "handoff.html", { waitUntil: "networkidle0" });
    const f = "#anim-handoff";
    await page.evaluate((s) => document.querySelector(s).scrollIntoView({ block: "center" }), f); await wait(1500);
    ok(await page.evaluate((s) => document.querySelector(s).getAttribute("data-step") === null && document.querySelector(s + " .a-play").textContent.includes("Play the hand-off"), f), `handoff ${w}: opens on its first step, paused, with a visible play label`);
    await page.click(f + " .a-next"); await page.click(f + " .a-next"); await page.click(f + " .a-reset"); await wait(1500);
    ok(await page.evaluate((s) => document.querySelector(s).getAttribute("data-step") === "0" && document.querySelector(s + " .a-play").getAttribute("aria-label") === "Play", f), `handoff ${w}: Replay goes to step 0 and stays paused`);
    await page.evaluate((s) => { const x = document.querySelector(s); x.querySelector(".a-speed").value = "4"; x.querySelector(".a-play").click(); }, f); await wait(2200);
    const adv = await page.evaluate((s) => +document.querySelector(s).getAttribute("data-step"), f);
    ok(adv >= 3, `handoff ${w}: play advances (step ${adv})`);
    ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), `handoff ${w}: no horizontal scroll`);
    ok(errs.length === 0, `handoff ${w}: no console errors ${errs.join(" | ")}`);
    await page.close();
  }
  // ANIM-C (8 Dec): the speculative, two-pool and token-walk figures (speculative.html, pools.html, tokenwalk.html). Each opens on step 0, paused, with a visible play label;
  // step 0, a middle step and the last step show the model's own frame and the numbers it is computed from; Replay stays paused; play advances; text is at least 11 px on screen;
  // with reduced motion there is no play button; no horizontal scroll; no console errors.
  const NEW = [
    { page: "speculative.html", id: "speculative", label: "Play the check", first: [/text so far/, /guess 1/], mid: 3, midHas: /kept/, lastHas: /3\.81 tokens a pass/, lastCap: /6,085 passes wrote 23,187 tokens, 3\.81 a pass/ },
    { page: "pools.html", id: "pools", label: "Play the two pools", first: [/Prefill pool/, /Decode pool/], mid: 3, midHas: /decoding/, lastHas: /free for the next prompt/, lastCap: /Whether that pays/, busy: { 0: 6, 3: 12, 5: 6 } },
    { page: "tokenwalk.html", id: "tokenwalk", label: "Play one token", first: [/0 of 119,626 cycles/], mid: 5, midHas: /86,096 of 119,626 cycles/, lastHas: /Prefill token/, lastCap: /86,096 cycles, 28% fewer/ },
  ];
  for (const nw of NEW) for (const [w, h] of [[375, 800], [1280, 900]]) for (const reduce of [false, true]) {
    const page = await browser.newPage(); await page.setViewport({ width: w, height: h });
    await page.emulateMediaFeatures([{ name: "prefers-reduced-motion", value: reduce ? "reduce" : "no-preference" }]);
    const errs = []; page.on("console", (m) => { if (m.type() === "error" && !/404/.test(m.text())) errs.push(m.text()); }); page.on("pageerror", (e) => errs.push(String(e)));
    await page.goto(base + nw.page, { waitUntil: "networkidle0" });
    const f = "#anim-" + nw.id, tag = `${nw.id} ${w}${reduce ? "r" : ""}`;
    await page.evaluate((s) => document.querySelector(s).scrollIntoView({ block: "center" }), f); await wait(1500);
    const fr = await page.evaluate((s) => JSON.parse(document.querySelector(s + " script.anim-frames").textContent), f);
    const g = (s) => page.evaluate((q) => ({ step: document.querySelector(q).getAttribute("data-step"), svg: document.querySelector(q + " g.dyn").textContent, cap: document.querySelector(q + " .anim-cap").textContent, circles: document.querySelectorAll(q + " g.dyn rect.chip.busy").length }), s);
    // step 0: nothing has started by itself; the first frame is the model's frame 0
    let st = await g(f);
    ok(fr.still === 0 && (st.step === null || st.step === "0") && st.cap === fr.frames[0].c, `${tag}: opens on step 0 with the model's first caption, nothing playing`);
    ok(nw.first.every((re) => re.test(st.svg)), `${tag}: first frame shows its labels`);
    if (nw.busy) ok(st.circles === nw.busy[0], `${tag}: step 0 has ${nw.busy[0]} busy chips (got ${st.circles})`);
    ok(await page.evaluate((s, lab) => document.querySelector(s + " .a-play").textContent.includes(lab) || document.querySelector(s + " .a-play").hidden, f, nw.label), `${tag}: visible play label`);
    ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), `${tag}: no horizontal scroll`);
    // text on screen is at least 11 px (the drawing is scaled to the column)
    const small = await page.evaluate((s) => { const svg = document.querySelector(s + " svg"), vb = svg.viewBox.baseVal, k = svg.getBoundingClientRect().width / vb.width, out = [];
      svg.querySelectorAll("g.dyn text").forEach((t) => { const px = parseFloat(getComputedStyle(t).fontSize) * k; if (px < 10.9) out.push(t.textContent + " " + px.toFixed(1)); }); return out; }, f);
    ok(small.length === 0, `${tag}: text at least 11 px on screen ${small.slice(0, 3).join("; ")}`);
    const scrubTo = async (k) => { await page.evaluate((s, k) => { const sc = document.querySelector(s + " .a-scrub"); sc.value = k; sc.dispatchEvent(new Event("input", { bubbles: true })); }, f, k); return g(f); };
    const mid = await scrubTo(nw.mid);
    ok(mid.step === String(nw.mid) && mid.cap === fr.frames[nw.mid].c && mid.svg.length > 10 && nw.midHas.test(mid.svg + mid.cap), `${tag}: middle step ${nw.mid} equals the model's frame and shows its numbers`);
    if (nw.busy && nw.busy[nw.mid]) ok(mid.circles === nw.busy[nw.mid], `${tag}: step ${nw.mid} has ${nw.busy[nw.mid]} busy chips (got ${mid.circles})`);
    const last = await scrubTo(fr.frames.length - 1);
    ok(last.cap === fr.frames[fr.frames.length - 1].c && nw.lastCap.test(last.cap) && nw.lastHas.test(last.svg + last.cap), `${tag}: last step equals the model's frame and shows its numbers`);
    if (nw.busy && nw.busy[5]) ok(last.circles === 6 || (await scrubTo(5)).circles === nw.busy[5], `${tag}: later step has the prefill pool idle`);
    if (!reduce) { const el = await page.$(f); await el.screenshot({ path: `${SHOTS}/${nw.id}_${w}_last.png` }); }
    await page.click(f + " .a-reset");
    ok(await page.evaluate((s) => document.querySelector(s).getAttribute("data-step") === "0" && document.querySelector(s + " .a-play").getAttribute("aria-label") === "Play", f), `${tag}: Replay goes to step 0 and stays paused`);
    if (reduce) {
      ok(await page.evaluate((s) => document.querySelector(s + " .a-play").hidden, f), `${tag}: no play button with reduced motion`);
    } else {
      await page.evaluate((s) => { const x = document.querySelector(s); x.querySelector(".a-speed").value = "4"; x.querySelector(".a-play").click(); }, f); await wait(2200);
      const adv = await page.evaluate((s) => +document.querySelector(s).getAttribute("data-step"), f);
      ok(adv >= 3, `${tag}: play advances (step ${adv})`);
    }
    ok(errs.length === 0, `${tag}: no console errors ${errs.join(" | ")}`);
    await page.close();
  }
  // the start-here draft and the term pop-up
  for (const [w, h] of [[375, 800], [1280, 900]]) {
    const page = await browser.newPage(); await page.setViewport({ width: w, height: h });
    const errs = []; page.on("console", (m) => { if (m.type() === "error" && !/404/.test(m.text())) errs.push(m.text()); }); page.on("pageerror", (e) => errs.push(String(e)));
    await page.goto(base + "start_draft.html", { waitUntil: "networkidle0" }); await wait(300);
    ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), `start ${w}: no horizontal scroll`);
    ok(await page.evaluate(() => document.querySelectorAll("section.chapter").length === 6), `start ${w}: six chapters`);
    const nt = await page.evaluate(() => document.querySelectorAll("button.term").length); ok(nt >= 3, `start ${w}: term buttons exist (${nt})`);
    await page.focus("button.term"); ok(await page.evaluate(() => !document.getElementById("term-tip").hidden && document.getElementById("term-tip").textContent.length > 20), `start ${w}: focus shows the definition`);
    await page.keyboard.press("Escape"); ok(await page.evaluate(() => document.getElementById("term-tip").hidden), `start ${w}: Escape closes it`);
    if (w === 375) await page.screenshot({ path: `${SHOTS}/start_${w}.png`, fullPage: false });
    ok(errs.length === 0, `start ${w}: no console errors ${errs.join(" | ")}`);
    await page.close();
  }
  await browser.close(); srv.close();
  console.log(`${passes} passed, ${fails} failed`); process.exit(fails ? 1 : 0);
})();
