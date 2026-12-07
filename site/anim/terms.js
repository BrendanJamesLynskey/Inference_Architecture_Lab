/* Term pop-ups: the first use of each glossary term in <main> gets a dotted underline and a one-line definition on hover, focus or tap.
   Definitions are in glossary.json (made from site/glossary.yaml by site/anim.py). A term is a real button, so the keyboard reaches it;
   Escape closes the pop-up. Skips links, buttons, headings, code, SVG and drawers' summaries. */
(function () {
  "use strict";
  var main = document.getElementById("main") || document.querySelector("main");
  if (!main) return;
  var base = (document.currentScript && document.currentScript.src || "").replace(/terms\.js.*$/, "");
  var tip = document.createElement("div"); tip.id = "term-tip"; tip.setAttribute("role", "tooltip"); tip.hidden = true; document.body.appendChild(tip);
  var cur = null;
  function hide() { tip.hidden = true; if (cur) cur.removeAttribute("aria-describedby"); cur = null; }
  function showFor(b, def) {
    cur = b; tip.textContent = def; b.setAttribute("aria-describedby", "term-tip"); tip.hidden = false;
    var r = b.getBoundingClientRect(), x = r.left + window.scrollX, y = r.bottom + window.scrollY + 6;
    tip.style.left = Math.max(8, Math.min(x, window.scrollX + document.documentElement.clientWidth - tip.offsetWidth - 8)) + "px"; tip.style.top = y + "px";
  }
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") hide(); });
  document.addEventListener("click", function (e) { if (!e.target.closest || !e.target.closest("button.term")) hide(); });
  function esc(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }
  fetch(base + "glossary.json").then(function (r) { return r.json(); }).then(function (terms) {
    var skip = { A: 1, BUTTON: 1, H1: 1, H2: 1, H3: 1, H4: 1, CODE: 1, PRE: 1, SVG: 1, SUMMARY: 1, SCRIPT: 1, STYLE: 1, FIGCAPTION: 1, TEXTAREA: 1, SELECT: 1 };
    var done = {};
    var walker = document.createTreeWalker(main, NodeFilter.SHOW_TEXT, { acceptNode: function (nd) {
      for (var p = nd.parentNode; p && p !== main; p = p.parentNode) if (skip[p.nodeName.toUpperCase()] || (p.classList && p.classList.contains("term"))) return NodeFilter.FILTER_REJECT;
      return nd.nodeValue.trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT; } });
    var nodes = []; while (walker.nextNode()) nodes.push(walker.currentNode);
    terms.forEach(function (t) {
      if (done[t.id]) return;
      t.names.some(function (name) {
        var re = new RegExp("(^|[^A-Za-z0-9-])(" + esc(name) + ")(?![A-Za-z0-9-])", name === name.toUpperCase() ? "" : "i");
        for (var k = 0; k < nodes.length; k++) {
          var nd = nodes[k], m = re.exec(nd.nodeValue); if (!m || !nd.parentNode) continue;
          var at = m.index + m[1].length, b = document.createElement("button");
          b.type = "button"; b.className = "term"; b.textContent = m[2];
          var after = nd.splitText(at); after.nodeValue = after.nodeValue.slice(m[2].length);
          nd.parentNode.insertBefore(b, after); nodes[k] = after; nodes.splice(k, 0, nd); // keep both halves searchable
          b.addEventListener("mouseenter", function () { showFor(b, t.def); }); b.addEventListener("mouseleave", hide);
          b.addEventListener("focus", function () { showFor(b, t.def); }); b.addEventListener("blur", hide);
          b.addEventListener("click", function (ev) { ev.stopPropagation(); showFor(b, t.def); });
          done[t.id] = true; return true;
        }
        return false;
      });
    });
  }).catch(function () { /* no glossary: the page reads as before */ });
})();
