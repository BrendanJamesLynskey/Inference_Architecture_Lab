/* Proposals (site-13e): starts and replays the animations the page already draws. Everything is in the HTML and CSS; this file only
   adds the class that starts an animation. With reduced motion, or without scripts, each diagram shows one still state, nothing
   moves and the Replay buttons are hidden. */
(function () {
  "use strict";
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  $$(".pdiag").forEach(function (d) {
    var btn = d.querySelector(".preplay");
    if (reduce) { if (btn) btn.hidden = true; return; }
    var run = function () { d.classList.remove("pa-run"); void d.getBoundingClientRect(); d.classList.add("pa-run"); };
    if (btn) btn.addEventListener("click", run);
    if ("IntersectionObserver" in window) {
      var io = new IntersectionObserver(function (es) {
        es.forEach(function (e) { if (e.isIntersecting) { run(); io.disconnect(); } });
      }, { threshold: 0.6 });
      io.observe(d);
    }
  });
})();

/* Design selector (propsel.py): the page embeds every simulated combination as JSON; this reads it, offers only the combinations that were
   run (the rest are greyed "not run"), and writes the chosen one's strings and bars into the panel. Without scripts the server-rendered default
   panel and the table of every combination stay. Nothing is computed here: every string comes from the build. */
(function () {
  "use strict";
  var el = document.getElementById("ps-data");
  if (!el) return;
  var D = JSON.parse(el.textContent), R = D.recs;
  var sd = document.getElementById("ps-d"), sw = document.getElementById("ps-w"), sl = document.getElementById("ps-l"), panel = document.getElementById("ps-panel");
  if (!sd || !sw || !sl || !panel) return;
  sd.form.hidden = false;
  var has = function (d, w, l) { return R[d + "|" + w + "|" + l]; };
  var anyL = function (d, w) { return D.links.some(function (l) { return has(d, w, l.id); }); };
  var esc = function (t) { return String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); };
  function bars(rows, vmax, label) {          // the same layout as site/charts.py hbar(width=400, left=100)
    var width = 400, left = 100, right = 80, bh = 26, gap = 12, top = 8, h = top + rows.length * (bh + gap) + 6, inner = width - left - right;
    var x = function (v) { return left + inner * v / vmax; };
    var s = '<svg class="chart narrow" viewBox="0 0 ' + width + " " + h + '" role="img" aria-label="' + esc(label) + '">';
    rows.forEach(function (r, n) {
      var y = top + n * (bh + gap);
      s += '<text x="' + (left - 8) + '" y="' + (y + bh / 2 + 5) + '" text-anchor="end" class="lab">' + esc(r[0]) + "</text>";
      s += '<rect x="' + left + '" y="' + y + '" width="' + Math.max(2, x(r[1]) - left).toFixed(1) + '" height="' + bh + '" rx="3" class="bar ' + r[3] + '"/>';
      s += '<text x="' + (x(r[1]) + 8).toFixed(1) + '" y="' + (y + bh / 2 + 5) + '" class="val">' + esc(r[2]) + "</text>";
    });
    return s + "</svg>";
  }
  function charts(rec) {
    return rec.cs.map(function (c) {
      var lab = c[0], vmax = Math.max(c[3], c[4]), label = lab + ": this design " + c[1] + ", capacity-first " + c[2];
      return '<figure class="psfig"><figcaption>' + esc(lab) + ' <span class="ps">(' + esc(c[5]) + ')</span></figcaption><div class="tw chartwrap" tabindex="0" role="region" aria-label="' + esc(label) + ', scrolls sideways on a narrow screen">' +
        bars([["This design", c[3], c[1], "c1"], ["Capacity-first", c[4], c[2], "c2"]], vmax, label) + "</div></figure>";
    }).join("");
  }
  function render(rec) {
    var fail = rec.fail != null;
    var set = function (f, t) { var n = panel.querySelector('[data-f="' + f + '"]'); if (n) n.textContent = t; };
    ["badge", "verdict"].forEach(function (f) { set(f, rec.s[f]); });
    var b = panel.querySelector('[data-f="badge"]'); b.className = "psbadge psb-" + rec.s.state;
    panel.querySelector('[data-sec="fail"]').hidden = !fail;
    panel.querySelector('[data-sec="full"]').hidden = fail;
    if (fail) {
      var fb = panel.querySelector('[data-f="failbind"]'); fb.textContent = rec.s.failbind || ""; fb.hidden = !rec.s.failbind;
      var wrap = panel.querySelector("[data-near-wrap]");
      if (rec.near) {
        var d = D.designs.filter(function (x) { return x.id === rec.near; })[0];
        wrap.innerHTML = '<button type="button" class="psnearb" data-near="' + rec.near + '">Nearest design that met it: ' + esc(d.label) + "</button>";
      } else { wrap.textContent = "No design of this family with more chips met the target in this workload and link step."; }
      wrap.hidden = false;
      return;
    }
    Object.keys(rec.s).forEach(function (f) { if (f !== "state" && f !== "badge" && f !== "verdict" && f !== "failbind") set(f, rec.s[f]); });
    panel.querySelectorAll("[data-row]").forEach(function (r) { r.hidden = rec.s[r.getAttribute("data-row")] == null; });
    panel.querySelectorAll("a[data-s]").forEach(function (a) {
      var f = rec.sf[a.getAttribute("data-s")], file = f && D.files[f];
      if (file) { a.hidden = false; a.href = file.url; a.textContent = file.name; a.parentNode.hidden = false; } else { a.hidden = true; a.parentNode.hidden = true; }
    });
    panel.querySelector('[data-f="charts"]').innerHTML = charts(rec);
  }
  function opts(sel, items, ok, cur) {
    sel.innerHTML = items.map(function (it) {
      var good = ok(it.id);
      return '<option value="' + it.id + '"' + (it.id === cur ? " selected" : "") + (good ? "" : " disabled") + ">" + esc(it.label + (good ? "" : " (not run)")) + "</option>";
    }).join("");
  }
  function update() {
    var d = sd.value, w = sw.value, l = sl.value, dw = D.default[1], dl = D.default[2];
    if (!anyL(d, w)) {                       // this workload was not run for the design: take the default's, else the first that was
      var ws = D.workloads.filter(function (x) { return anyL(d, x.id); });
      w = (ws.filter(function (x) { return x.id === dw; })[0] || ws[0]).id;
    }
    if (!has(d, w, l)) {
      var ls = D.links.filter(function (x) { return has(d, w, x.id); });
      l = (ls.filter(function (x) { return x.id === dl; })[0] || ls[0]).id;
    }
    opts(sw, D.workloads, function (id) { return anyL(d, id); }, w);
    opts(sl, D.links, function (id) { return has(d, w, id); }, l);
    D.designs.forEach(function (x) {                // mark the designs that missed the latency target for this workload and link step
      var o = sd.querySelector('option[value="' + x.id + '"]'), r = has(x.id, w, l);
      if (o) o.textContent = x.label + (r && r.fail != null ? " (misses target)" : "");
    });
    render(R[d + "|" + w + "|" + l]);
  }
  [sd, sw, sl].forEach(function (s) { s.addEventListener("change", update); });
  panel.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("button[data-near]");
    if (b && b.getAttribute("data-near")) { sd.value = b.getAttribute("data-near"); update(); sd.focus(); }
  });
  update();
})();
