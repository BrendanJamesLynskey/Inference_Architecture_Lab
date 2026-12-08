/* Story animations: swaps the SVG fragment of the chosen step. Frames are computed by site/anim.py from the results JSON; this file
   draws nothing itself. Controls: previous, play/pause, next, scrub, speed, reset; arrow keys and space on the figure. Without scripts,
   or with reduced motion, the figure shows its still frame; with reduced motion there is no autoplay and no play button (step and scrub only).
   A figure marked data-auto="0" never starts by itself (the /many-chips figures open on their first step, paused); Replay goes back to the first step
   and stays paused. A figure inside a closed drawer opens the drawer when one of its controls is used. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var BASE_MS = 1100;
  function init(fig) {
    var node = $("script.anim-frames", fig), data;
    try { data = JSON.parse(node.textContent); } catch (err) { return; }
    var frames = data.frames, n = frames.length, i = data.still, playing = false, last = 0, acc = 0, played = false;
    var auto = fig.getAttribute("data-auto") !== "0", label = fig.getAttribute("data-play-label") || "";
    var dyn = $("g.dyn", fig), cap = $(".anim-cap", fig), ctl = $(".anim-ctl", fig), scrub = $(".a-scrub", fig), play = $(".a-play", fig), speed = $(".a-speed", fig);
    fig.classList.add("js"); ctl.hidden = false; fig.tabIndex = 0;
    if (reduce) play.hidden = true;
    function show(k) {
      i = Math.max(0, Math.min(n - 1, k));
      dyn.innerHTML = frames[i].s; cap.textContent = frames[i].c; scrub.value = i;
      scrub.setAttribute("aria-valuetext", frames[i].l + " (step " + (i + 1) + " of " + n + ")");
      fig.setAttribute("data-step", i);
    }
    function setPlaying(p) {
      playing = p; play.innerHTML = p ? "&#10074;&#10074;" + (label ? " Pause" : "") : "&#9654;" + (label ? " " + label : ""); play.setAttribute("aria-label", p ? "Pause" : "Play");
      cap.setAttribute("aria-live", p ? "off" : "polite");           // no running commentary while it plays
      if (p) { last = 0; acc = 0; requestAnimationFrame(tick); }
    }
    function tick(ts) {
      if (!playing) return;
      if (!last) last = ts;
      acc += (ts - last) * parseFloat(speed.value); last = ts;
      while (acc >= BASE_MS) { acc -= BASE_MS; if (i >= n - 1) { setPlaying(false); return; } show(i + 1); }
      requestAnimationFrame(tick);
    }
    function stop() { if (playing) setPlaying(false); }
    function reveal() { for (var d = fig.closest("details"); d; d = d.parentElement && d.parentElement.closest("details")) d.open = true; }
    $(".a-prev", fig).addEventListener("click", function () { reveal(); stop(); show(i - 1); });
    $(".a-next", fig).addEventListener("click", function () { reveal(); stop(); show(i + 1); });
    $(".a-reset", fig).addEventListener("click", function () { reveal(); stop(); show(0); });
    scrub.addEventListener("input", function () { reveal(); stop(); show(parseInt(scrub.value, 10)); });
    play.addEventListener("click", function () { reveal(); if (playing) return stop(); if (i >= n - 1) show(0); setPlaying(true); });
    fig.addEventListener("keydown", function (ev) {
      if (ev.target !== fig) return;
      if (ev.key === "ArrowRight") { stop(); show(i + 1); ev.preventDefault(); }
      else if (ev.key === "ArrowLeft") { stop(); show(i - 1); ev.preventDefault(); }
      else if (ev.key === " " && !reduce) { play.click(); ev.preventDefault(); }
    });
    if (!reduce && "IntersectionObserver" in window) {
      new IntersectionObserver(function (es) {
        es.forEach(function (en) {
          if (en.isIntersecting && en.intersectionRatio >= 0.5) { if (!played && auto) { played = true; show(0); setPlaying(true); } }
          else if (!en.isIntersecting) stop();                              // pause off-screen
        });
      }, { threshold: [0, 0.5] }).observe(fig);
    }
    fig.__anim = { show: show, count: n, index: function () { return i; }, frames: frames };
  }
  Array.prototype.forEach.call(document.querySelectorAll("figure.anim[data-anim]"), init);
})();
