#!/usr/bin/env python3
"""Story animations for the Inference Architecture Lab site (brief VIS, Part A). New files only; nothing here is wired into build.py yet.

  python3 site/anim.py            write site/anim/*.html (one fragment per animation), site/anim/glossary.json,
                                  site/anim/demo.html (the five animations in story order) and site/anim/start_draft.html
                                  (the six-chapter "Start here" draft)
  python3 site/anim.py --check    exit 1 if the files on disk differ from what the model produces now

Every animation is a list of frames. A frame is a pure function of the lab's results JSON (no hand-keyframed drawing): the
Python below reads the numbers, computes each state and writes the frame as an SVG fragment plus a one-line caption.
site/anim/anim.js only swaps the fragment for the chosen step (play, step, scrub, speed, reset). The still frame, shown with no
scripts or with reduced motion, is the last (summary) step. scripts/test_site_anim.py checks the frames against the JSON.

Sources (read at build time, cited in each figure):
  1 results/investigation/inv03_trace_stats.json (class "interactive") and inv16_model_churn.json (KV bytes per token)
  2 results/investigation/inv47_latency_at_concurrency.json (Llama-3-70B, interactive turns, capacity-first chip)
  3 inv47_latency_at_concurrency.json, inv46_speed_rack_mitigation.json (chips per instance, idle power), inv03 and inv16
  4 results/investigation/inv46_speed_rack_mitigation.json
  5 lab arithmetic only: Llama-3-70B shape (80 layers, hidden 8192; 80 x 8 x 128 x 2 x 2 bytes = the INV-16 KV bytes per
    token), the INV-47 tensor split and INV-18/INV-46 stage count, the 30 ms per-token target

Python standard library and PyYAML only.
"""
import html
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "anim")
INV = "results/investigation"
J03, J16, J46, J47 = (f"{INV}/{n}.json" for n in ("inv03_trace_stats", "inv16_model_churn", "inv46_speed_rack_mitigation", "inv47_latency_at_concurrency"))
W, H = 420, 300                       # every animation draws in this box; the page scales it


# ------------------------------------------------------------------------------------------------ small SVG helpers


def J(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return json.load(f)


def e(s):
    return html.escape(str(s), quote=True)


def T(x, y, s, cls="ink", anchor="start", size=None):
    st = f' style="font-size:{round(size * (1.1 if size < 13 else 1) * 2) / 2:g}px"' if size else ""
    return f'<text x="{x:g}" y="{y:g}" class="{cls}" text-anchor="{anchor}"{st}>{e(s)}</text>'


def R(x, y, w, h, cls="box", rx=3):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w, 0):.1f}" height="{h:.1f}" rx="{rx}" class="{cls}"/>'


def L(x1, y1, x2, y2, cls="ln"):
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" class="{cls}"/>'


def PL(pts, cls="ln"):
    return f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" class="{cls}" fill="none"/>'


def num(x, d=0):
    return f"{x:,.{d}f}"


# ------------------------------------------------------------------------------------------------ shared numbers


def shared():
    t = J(J03)["classes"]["interactive"]
    return dict(
        model_s=t["model_time_s"]["mean"], wait_s=t["tool_wait_s"]["mean"], wait_over_model=t["tool_wait_vs_model_time"]["total_wait_over_total_model"],
        first_in=t["first_step_total_input"]["p50"], new_in=t["new_input_tokens_per_step"]["mean"], out_tok=t["output_tokens_per_step"]["mean"],
        kv_b=J(J16)["scale_ladder"]["rows"][0]["kv_bytes_per_token_bf16"], v47=J(J47), v46=J(J46))


S = shared()


def kv_gb(tokens):
    return tokens * S["kv_b"] / 1e9


# ------------------------------------------------------------------------------------------------ 1. one agent task


def anim1():
    """A five-call task. Times and token counts are the trace means of the interactive class; the KV bytes per token are Llama-3-70B's."""
    m, w = S["model_s"], S["wait_s"]
    steps = 5
    per = m + w
    total = per * steps
    share = S["wait_over_model"] / (1 + S["wait_over_model"])
    x0, x1 = 20, 400
    sc = (x1 - x0) / total
    ctx = [S["first_in"] + i * (S["new_in"] + S["out_tok"]) for i in range(steps)]    # context during the prefill of call i+1
    kv_max = kv_gb(ctx[-1] + S["out_tok"])

    def frame(done_s, step, phase, cap, label):
        o = [T(x0, 16, "One task, five calls (trace means)", "mut", "start", 12)]
        for i in range(steps):
            a = x0 + i * per * sc
            for kind, dur, cls in (("m", m, "seg-m"), ("w", w, "seg-w")):
                s0 = i * per + (0 if kind == "m" else m)
                part = max(0.0, min(done_s - s0, dur))
                ax = a + (0 if kind == "m" else m * sc)
                o.append(R(ax, 28, dur * sc, 22, "seg-none", 2))
                if part > 0:
                    o.append(R(ax, 28, part * sc, 22, cls, 2))
            o.append(T(a + per * sc / 2, 64, f"call {i + 1}", "mut", "middle", 11))
        if phase != "start":
            o.append(L(x0 + done_s * sc, 24, x0 + done_s * sc, 54, "marker"))
        chip = {"start": "no work yet", "prefill": "chip: prefill (reads the new input)", "decode": "chip: decode (one token at a time)",
                "wait": "chip: this session waits; it serves other sessions", "end": "chip: free for other sessions"}[phase]
        o.append(R(20, 84, 380, 40, "box"))
        if phase in ("prefill", "decode"):
            o.append(R(20, 84, 380, 40, "busy", 3))
        elif phase == "wait":
            o.append(R(20, 84, 380, 40, "waitfill", 3))
        o.append(T(210, 109, chip, "onacc" if phase in ("prefill", "decode") else "ink", "middle", 13))
        if phase == "prefill":
            n = S["first_in"] if step == 1 else S["new_in"]
            tl = f"reads {num(n)} tokens" + (" (the whole prompt)" if step == 1 else " (the tool's result, on average)")
        elif phase == "decode":
            tl = f"writes about {num(S['out_tok'])} tokens, then asks for a tool"
        elif phase == "wait":
            tl = f"tool runs: {w:.1f} s on average (model time {m:.1f} s)"
        else:
            tl = ""
        o.append(T(210, 142, tl, "mut", "middle", 12))
        if phase == "start":
            cur = 0
        elif phase == "prefill":
            cur = ctx[step - 1]
        elif phase in ("decode", "wait"):
            cur = ctx[step - 1] + S["out_tok"]
        else:
            cur = ctx[-1] + S["out_tok"]
        cur_gb = kv_gb(cur)
        o.append(T(20, 172, "This session's KV cache (working memory), Llama-3-70B", "mut", "start", 12))
        o.append(R(20, 180, 380, 22, "box"))
        o.append(R(20, 180, 380 * cur_gb / kv_max, 22, "kvfill", 2))
        o.append(T(20, 220, f"{cur_gb:.1f} GB held" + (" while it waits: the memory does not go away" if phase == "wait" else ""), "ink", "start", 13))
        if phase == "end":
            o.append(T(210, 252, f"Waiting on tools: {share * 100:.0f}% of the task's time", "ink", "middle", 15))
            o.append(R(20, 262, 380 * (1 - share), 18, "seg-m", 2))
            o.append(R(20 + 380 * (1 - share), 262, 380 * share, 18, "seg-w", 2))
            o.append(T(20, 294, f"model working {100 * (1 - share):.0f}%", "mut", "start", 12))
            o.append(T(400, 294, f"tool wait {100 * share:.0f}%", "mut", "end", 12))
        return {"s": "".join(o), "c": cap, "l": label}

    frames = [frame(0, 0, "start", "A prompt arrives: a person asks an agent to do a job.", "start")]
    for i in range(1, steps + 1):
        t0 = (i - 1) * per
        n_in = S["first_in"] if i == 1 else S["new_in"]
        cap1 = (f"Call {i}: prefill. The chip reads the {num(n_in)}-token prompt and fills the KV cache." if i == 1
                else f"Call {i}: prefill. The tool's result ({num(n_in)} tokens on average) is read and added to the KV cache.")
        frames.append(frame(t0 + m * 0.25, i, "prefill", cap1, f"call {i} prefill"))
        frames.append(frame(t0 + m * 0.75, i, "decode", f"Call {i}: decode. The model writes about {num(S['out_tok'])} tokens, one at a time, ending in a tool call.", f"call {i} decode"))
        frames.append(frame(t0 + m + w * 0.5, i, "wait", f"Call {i}: the tool runs for {w:.1f} s on average. The session waits, and its KV cache ({kv_gb(ctx[i - 1] + S['out_tok']):.0f} GB) stays in memory.", f"call {i} wait"))
    frames.append(frame(total, steps, "end", f"Over the task, {share * 100:.0f}% of the time is the agent waiting on tools, not the model working (measured traces).", "summary"))
    return dict(id="task", title="One agent task, start to finish", frames=frames, still=len(frames) - 1,
                alt=f"Timeline of a five-call agent task: model working and tool waits alternate; tool waits are {share * 100:.0f}% of the time; the KV cache grows from {kv_gb(ctx[0]):.0f} GB to {kv_max:.0f} GB.",
                sources=[J03, J16], facts=dict(share=share, model_s=m, wait_s=w, kv_first_gb=kv_gb(ctx[0]), kv_last_gb=kv_max, steps=steps))


# ------------------------------------------------------------------------------------------------ 2. why decode is memory-bound


def anim2():
    c = S["v47"]["cells"]["70b|AGS-1I|capacity"]
    curve = c["curve"]
    knee, miss = c["knee_n"][0], c["first_miss_n"][0]
    wt_gb = 70.0                                  # Llama-3-70B at FP8: one byte a weight
    ymax = 110.0
    xs = [r["sessions"] for r in curve]
    xmax = max(xs)
    totals = [r["sessions"] * r["tok_s_user"] for r in curve]
    tmax = max(totals)
    gx0, gx1, gy0, gy1 = 52, 400, 226, 96
    kx = [r["sessions"] for r in curve if r["n"] == knee][0]

    def sx(v):
        return gx0 + (gx1 - gx0) * v / xmax

    def sy(v):
        return gy0 - (gy0 - gy1) * v / ymax

    frames = []
    for k, r in enumerate(curve):
        n, s, u = r["n"], r["sessions"], r["tok_s_user"]
        o = [T(20, 16, "Each new token needs every weight read from memory", "mut", "start", 12),
             R(20, 22, 380, 18, "weights"), T(210, 35, "70 GB of weights (Llama-3-70B, FP8), read once per step", "onacc", "middle", 12),
             T(20, 58, f"{s:.0f} session{'' if round(s) == 1 else 's'}: at most {wt_gb / max(s, 1.0):.1f} GB of each read per session", "ink", "start", 12)]
        o.append(L(gx0, gy0, gx1, gy0, "axis"))
        o.append(L(gx0, gy0, gx0, gy1 - 6, "axis"))
        for yv in (0, 50, 100):
            o.append(L(gx0 - 3, sy(yv), gx0, sy(yv), "axis"))
            o.append(T(gx0 - 6, sy(yv) + 4, str(yv), "mut", "end", 10))
        o.append(T(gx0 + 4, gy1 + 2, "tokens/s per user", "mut", "start", 10))
        for j in range(k + 1):
            bh = (gy0 - gy1) * totals[j] / tmax * 0.5
            o.append(R(sx(xs[j]) - 4, gy0 - bh, 8, bh, "totbar cur" if j == k else "totbar", 1))
        pts = [(sx(xs[j]), sy(curve[j]["tok_s_user"])) for j in range(k + 1)]
        if len(pts) > 1:
            o.append(PL(pts, "line-acc"))
        o.append(f'<circle cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="4.5" class="dot"/>')
        o.append(L(sx(kx), gy1 - 2, sx(kx), gy0, "knee"))
        o.append(T(sx(kx), gy1 - 6, f"knee: {c['at_knee']['sessions']:.0f}", "mut", "middle", 10))
        o.append(T(gx0, gy0 + 15, "0", "mut", "start", 10))
        o.append(T(gx1, gy0 + 15, f"{xmax:.0f} sessions in flight", "mut", "end", 10))
        o.append(T(20, 262, f"per user: {u:.0f} tokens/s", "ink", "start", 14))
        o.append(T(400, 262, f"sessions x speed: {s * u:.0f}", "ink", "end", 14))
        o.append(T(20, 284, "line: speed each user sees. bars: sessions x speed.", "mut", "start", 11))
        if n == 1:
            cap = f"One session alone: every read of the weights is its own. {u:.0f} tokens a second."
        elif n < knee:
            cap = f"{s:.0f} sessions in flight share each read of the weights: each user slows to {u:.0f} tokens a second, but sessions x speed rises to {s * u:.0f}."
        elif n == knee:
            cap = f"The knee: {s:.0f} sessions in flight is the most this chip serves on target at 70B (three simulated seeds). Each user gets {u:.0f} tokens a second."
        else:
            cap = f"{s:.0f} sessions in flight: each user down to {u:.0f} tokens a second, and the target (90% of calls on time) is missed."
        frames.append({"s": "".join(o), "c": cap, "l": f"{s:.0f} in flight"})
    still = [q["n"] for q in curve].index(knee)
    return dict(id="batching", title="Why decode is memory-bound", frames=frames, still=still,
                alt=f"Chart: as sessions in flight rise from 1 to {xmax:.0f}, tokens per second per user fall from {curve[0]['tok_s_user']:.0f} to {curve[-1]['tok_s_user']:.0f} while sessions x speed rises; the knee is at {c['at_knee']['sessions']:.0f} sessions.",
                sources=[J47], facts=dict(knee_n=knee, miss_n=miss, curve=[(q["n"], q["sessions"], q["tok_s_user"]) for q in curve], knee_sessions=c["at_knee"]["sessions"]))


# ------------------------------------------------------------------------------------------------ 3. capacity-first against speed-first


def anim3():
    v = S["v47"]["cells"]
    cap_k, spd_k = v["70b|AGS-1I|capacity"]["at_knee"], v["70b|AGS-1I|speed"]["at_knee"]
    chips_cap = S["v47"]["meta"]["designs"]["70b"]["capacity"]["tp_force"]       # 3 chips per copy of the model
    chips_spd = S["v46"]["sizing"]["70b"]["chips_per_instance"]                  # 280
    idle_w = 53                                                                  # INV-46 assumption P2 (from INV-27b)
    kv_s = kv_gb(S["first_in"])                                                  # GB of KV for one session at the median first-call prompt
    nc, ns = cap_k["sessions"], spd_k["sessions"]
    dc, ds = int(cap_k["devices"]), int(spd_k["devices"])
    wait_share = S["wait_over_model"] / (1 + S["wait_over_model"])

    def side(x, title, sub, sess, full, nchips, ncols, spread, wait):
        o = [R(x, 22, 190, 240, "box"), T(x + 95, 40, title, "ink", "middle", 13), T(x + 95, 55, sub, "mut", "middle", 11), T(x + 8, 78, "weights", "mut", "start", 11)]
        if not spread:
            o += [R(x + 8, 84, 174, 16, "weights"), T(x + 95, 96, "70 GB in HBM beside the KV", "onacc", "middle", 10)]
        else:
            o += [R(x + 8 + i * 8.7, 84, 7, 16, "weights", 1) for i in range(20)]
            o.append(T(x + 95, 114, f"70 GB over {chips_spd} SRAM chips", "mut", "middle", 10))
        o.append(T(x + 8, 136, f"KV: {sess:.0f} sessions x {kv_s:.0f} GB", "mut", "start", 11))
        o += [R(x + 8, 142, 174, 16, "box"), R(x + 8, 142, 174 * min(sess / full, 1), 16, "kvfill", 1)]
        o.append(T(x + 95, 176, f"{sess * kv_s / 1000:.2f} TB in HBM" if sess else "empty", "ink", "middle", 13))
        o.append(T(x + 8, 198, f"{ds if spread else dc} chips" + (" (a square is 8)" if spread else ""), "mut", "start", 11))
        for i in range(nchips):
            cx, cy = x + 8 + (i % ncols) * (174 / ncols), 204 + (i // ncols) * 12
            o.append(R(cx, cy, 174 / ncols - 2, 9, "chip waitfill" if (wait and sess) else ("chip busy" if sess else "chip"), 1))
        if wait and sess:
            o.append(T(x + 95, 250, f"{ds} chips idle: {ds * idle_w / 1000:.1f} kW floor" if spread else "chips idle; KV stays put", "ink", "middle", 11))
        return o

    def frame(cs, ss, wait, cap, label, extra=()):
        o = side(10, "Capacity-first", f"HBM chips, {chips_cap} per copy", cs, nc, 6, 6, False, wait) + side(220, "Speed-first", f"SRAM chips, {chips_spd} per copy", ss, ns, 28, 14, True, wait)
        return {"s": "".join(o) + "".join(extra), "c": cap, "l": label}

    frames = [frame(0, 0, False, f"Two ways to hold a 70B model. Left: weights and KV in HBM on {chips_cap} chips. Right: weights in SRAM spread over {chips_spd} chips, KV in HBM beside them.", "weights placed")]
    for f in (0.25, 0.5, 1.0):
        frames.append(frame(nc * f, ns * f, False, f"Sessions arrive. Each holds about {kv_s:.0f} GB of KV cache (a {num(S['first_in'])}-token context, nothing shared): {nc * f:.0f} sessions on the left, {ns * f:.0f} on the right.", f"{int(f * 100)}% of knee"))
    frames.append(frame(nc, ns, True, f"Tool waits are {wait_share * 100:.0f}% of a task's time. A waiting session makes no tokens, yet its {kv_s:.0f} GB of KV cache must live somewhere; on the right the weight chips sit idle too.", "tool wait"))
    ex = [T(10, 280, f"${cap_k['usd_per_task']:.4f} per finished task", "ink", "start", 12), T(220, 280, f"${spd_k['usd_per_task']:.4f} per finished task", "ink", "start", 12),
          T(10, 295, f"{cap_k['tok_s_user']:.0f} tokens/s per user", "mut", "start", 10), T(220, 295, f"{spd_k['tok_s_user']:.0f} tokens/s per user", "mut", "start", 10)]
    frames.append(frame(nc, ns, False, f"At each chip's knee (70B, interactive turns): ${cap_k['usd_per_task']:.4f} a finished task on capacity-first against ${spd_k['usd_per_task']:.4f}; speed-first holds {ns:.0f} sessions on {ds} chips against {nc:.0f} on {dc}, and its first token comes sooner.", "result", ex))
    return dict(id="families", title="Capacity-first and speed-first, side by side", frames=frames, still=len(frames) - 1,
                alt=f"Two chips: capacity-first holds {nc:.0f} sessions on {dc} chips at ${cap_k['usd_per_task']:.4f} a task; speed-first holds {ns:.0f} on {ds} chips at ${spd_k['usd_per_task']:.4f}.",
                sources=[J47, J46, J03, J16], facts=dict(cap_sessions=nc, spd_sessions=ns, cap_usd=cap_k["usd_per_task"], spd_usd=spd_k["usd_per_task"], cap_chips=dc, spd_chips=ds, kv_gb=kv_s, chips_inst_spd=chips_spd, idle_kw=ds * idle_w / 1000))


# ------------------------------------------------------------------------------------------------ 4. tool waits and the rack's power swing


def lcg(seed):
    s = seed
    while True:
        s = (s * 1103515245 + 12345) % (2 ** 31)
        yield (s + 0.5) / 2 ** 31


def rack_series():
    """Twelve sessions alternate model time and tool wait, durations exponential with the interactive-class means (seed 1, 0.5 s samples
    over 60 s). Rack power steps by the INV-46 baseline swing (a dozen sessions in progress: 11.8% of 32.5 kW) as sessions go idle; the store
    is the INV-46 low-pass time constant. Illustrative: the size of the swing is the simulator's, the timing is drawn here."""
    d = S["v46"]
    rack_kw = d["rack_kw"]
    case = d["cases"]["70b"]["desync, about a dozen sessions in progress"]
    swing_pct = case["baseline_swing_pct_rack"]["mean"]
    tau = case["targets"]["2.2"]["lowpass_tau_s"]["mean"]
    store_j = case["targets"]["2.2"]["store_joules_lowpass"]["mean"]
    store_pct = case["targets"]["2.2"]["store_swing_pct_rack"]["mean"]
    n, dt, tmax = 12, 0.5, 60.0
    rnd = lcg(1)
    mean_m, mean_w = S["model_s"], S["wait_s"]
    ev = []
    for _ in range(n):
        t, busy, rows = 0.0, (next(rnd) < mean_m / (mean_m + mean_w)), []
        while t < tmax + 1:
            dur = -math.log(next(rnd)) * (mean_m if busy else mean_w)
            rows.append((t, t + dur, busy))
            t += dur
            busy = not busy
        ev.append(rows)
    ts = [i * dt for i in range(int(tmax / dt) + 1)]
    states = [[next((bz for a, b, bz in rows if a <= t < b), False) for rows in ev] for t in ts]
    act = [sum(s) for s in states]
    amp = swing_pct / 100 * rack_kw
    raw = [rack_kw - amp * (1 - a / n) for a in act]
    smooth, y, al = [], raw[0], dt / (tau + dt)
    for r in raw:
        y += al * (r - y)
        smooth.append(y)
    return dict(ts=ts, act=act, raw=raw, smooth=smooth, states=states, n=n, rack_kw=rack_kw, amp=amp, swing_pct=swing_pct, tau=tau, store_j=store_j, store_pct=store_pct)


def anim4():
    r = rack_series()
    ts, n = r["ts"], r["n"]
    lo, hi = r["rack_kw"] - r["amp"] * 1.15, r["rack_kw"] + r["amp"] * 0.15
    gx0, gx1, gy0, gy1 = 44, 408, 236, 100

    def px(i):
        return gx0 + (gx1 - gx0) * ts[i] / ts[-1]

    def py(v):
        return gy0 - (gy0 - gy1) * (v - lo) / (hi - lo)

    frames = []
    idx = sorted(set(list(range(0, len(ts), 4)) + [len(ts) - 1]))                  # a frame every 2 s
    for k, i in enumerate(idx):
        o = [T(20, 16, f"{n} sessions on a speed-first 70B rack ({r['rack_kw']:.1f} kW)", "mut", "start", 12)]
        for j in range(n):
            o.append(f'<circle cx="{32 + j * 32}" cy="38" r="10" class="{"sess busy" if r["states"][i][j] else "sess wait"}"/>')
        o.append(T(20, 66, f"{r['act'][i]} of {n} working, {n - r['act'][i]} waiting on a tool (t = {ts[i]:.0f} s)", "ink", "start", 12))
        o.append(L(gx0, gy0, gx1, gy0, "axis"))
        o.append(L(gx0, gy0, gx0, gy1 - 8, "axis"))
        for v in (r["rack_kw"] - r["amp"], r["rack_kw"]):
            o.append(L(gx0 - 3, py(v), gx0, py(v), "axis"))
            o.append(T(gx0 - 5, py(v) + 4, f"{v:.1f}", "mut", "end", 10))
        o.append(T(gx0 + 4, gy1 - 6, "rack power, kW", "mut", "start", 10))
        o.append(T(gx0, gy0 + 14, "0 s", "mut", "start", 10))
        o.append(T(gx1, gy0 + 14, f"{ts[-1]:.0f} s", "mut", "end", 10))
        upto = list(range(i + 1))
        if len(upto) > 1:
            o.append(PL([(px(j), py(r["raw"][j])) for j in upto], "line-raw"))
            o.append(PL([(px(j), py(r["smooth"][j])) for j in upto], "line-acc"))
        o.append(L(px(i), gy1 - 2, px(i), gy0, "marker"))
        o.append(L(20, 268, 40, 268, "line-raw"))
        o.append(T(46, 272, "rack power as sessions start and stop waiting", "mut", "start", 11))
        o.append(L(20, 286, 40, 286, "line-acc"))
        o.append(T(46, 290, f"behind an energy store ({r['store_j']:.0f} J, {r['tau']:.1f} s time constant)", "mut", "start", 11))
        if k == 0:
            cap = "Twelve sessions on one rack. While a session waits on a tool its chips draw less, so the rack's power follows how many are working."
        elif k == len(idx) - 1:
            cap = (f"The simulator's swing is {r['swing_pct']:.1f}% of the rack's {r['rack_kw']:.1f} kW in a second; a {r['store_j']:.0f} J store brings it to "
                   f"{r['store_pct']:.1f}%. The supply sees the smooth line. (Session timing here is drawn from the trace means.)")
        else:
            cap = f"{ts[i]:.0f} s: {r['act'][i]} sessions working. Rack power {r['raw'][i]:.1f} kW; behind an energy store {r['smooth'][i]:.1f} kW."
        frames.append({"s": "".join(o), "c": cap, "l": f"{ts[i]:.0f} s"})
    return dict(id="rackswing", title="Tool waits and the rack's power swing", frames=frames, still=len(frames) - 1,
                alt=f"Rack power over 60 seconds with twelve sessions starting and stopping tool waits: the raw trace swings {r['swing_pct']:.1f}% of {r['rack_kw']:.1f} kW; behind an energy store the swing is {r['store_pct']:.1f}%.",
                sources=[J46, J03], facts=dict(rack_kw=r["rack_kw"], swing_pct=r["swing_pct"], store_pct=r["store_pct"], store_j=r["store_j"], tau=r["tau"], series=r))


# ------------------------------------------------------------------------------------------------ 5. splitting a model across chips


def anim5():
    layers, hidden, bytes_el = 80, 8192, 2
    assert layers * 8 * 128 * 2 * 2 == S["kv_b"], "layers x kv heads x head dim x K,V x 2 bytes must equal INV-16's KV bytes per token"
    tp = S["v47"]["meta"]["designs"]["70b"]["capacity"]["tp_force"]
    stages = 40
    per_stage = S["v46"]["sizing"]["70b"]["chips_per_instance"] // stages
    msg = hidden * bytes_el                                   # bytes of one all-reduce message at one token
    ring = lambda p: 2 * (p - 1) / p * msg                    # bytes each chip sends in a ring all-reduce
    target_ms = 30.0
    n_ar = 2 * layers                                         # two all-reduces a layer (after attention, after the MLP)
    budget_us = 0.10 * target_ms * 1000 / n_ar                # 10% of the token budget shared by every all-reduce
    hop_us = 0.10 * target_ms * 1000 / (stages - 1)
    frames = []
    for k in range(0, layers + 1, 4):
        cur = min(stages, (k + 1) // 2) if k else 0
        o = [T(14, 16, f"Top: {tp} chips share every layer.", "mut", "start", 11)]
        for i in range(tp):
            cx = 62 + i * 118
            o += [R(cx - 38, 24, 76, 34, "box"), T(cx, 46, f"chip {i + 1}", "ink", "middle", 12)]
        for i in range(tp - 1):
            o.append(L(100 + i * 118, 41, 142 + i * 118, 41, "link on" if k else "link"))
        o.append(T(180, 80, f"layer {k} of {layers}: {2 * k} all-reduces, {num(2 * k * ring(tp) / 1024)} KiB sent per chip", "ink", "middle", 11))
        o.append(T(14, 106, f"Bottom: {stages} stages of {per_stage} chips; one stage per 2 layers.", "mut", "start", 11))
        for s in range(stages):
            row, col = divmod(s, 20)
            o.append(R(14 + col * 17, 114 + row * 22, 14, 16, "stg cur" if s + 1 == cur else ("stg done" if s + 1 < cur else "stg"), 1))
        o.append(T(180, 172, f"{max(cur - 1, 0)} stage hops, {num(max(cur - 1, 0) * msg / 1024)} KiB across them", "ink", "middle", 11))
        o.append(T(14, 202, f"A message: {msg:,} bytes ({hidden} values x {bytes_el} bytes).", "mut", "start", 11))
        o.append(T(14, 220, f"Per token: {n_ar} all-reduces on split layers,", "ink", "start", 11))
        o.append(T(14, 236, f"or {stages - 1} stage hops in a pipeline.", "ink", "start", 11))
        o.append(T(14, 258, f"Links held to 10% of a {target_ms:.0f} ms token:", "mut", "start", 11))
        o.append(T(14, 274, f"an all-reduce may take {budget_us:.1f} microseconds at most,", "mut", "start", 11))
        o.append(T(14, 290, f"a stage hop {hop_us:.0f} microseconds.", "mut", "start", 11))
        if k == 0:
            cap = f"One token of a 70B model must pass all {layers} layers. Split over {tp} chips, each layer ends with two all-reduces; split into {stages} stages, the token hops from stage to stage."
        elif k == layers:
            cap = (f"One token done: {n_ar} all-reduces of {msg:,} bytes on the split layers, or {stages - 1} hops in the pipeline. To keep links under 10% of {target_ms:.0f} ms, an all-reduce must "
                   f"finish in {budget_us:.1f} microseconds and a hop in {hop_us:.0f} (lab arithmetic).")
        else:
            cap = f"Layer {k}: {2 * k} all-reduces so far on the {tp}-chip split; on the pipeline the token is in stage {cur} of {stages}."
        frames.append({"s": "".join(o), "c": cap, "l": f"layer {k}"})
    return dict(id="splitting", title="Splitting a model across chips", frames=frames, still=0, auto=False, play_label="Play one token", w=360,
                note="Dataflow sketch, not a hardware block diagram. Each step is computed from the lab's results files.",
                alt=f"A token crosses {layers} layers: {n_ar} all-reduces of {msg:,} bytes on a {tp}-chip split, or {stages - 1} stage hops in a {stages}-stage pipeline.",
                sources=[J47, J46, J16], facts=dict(layers=layers, hidden=hidden, msg=msg, n_ar=n_ar, tp=tp, stages=stages, per_stage=per_stage, budget_us=budget_us, hop_us=hop_us, ring3=ring(tp), ring7=ring(per_stage), target_ms=target_ms))


def anim6():
    """The prefill-to-decode hand-off (brief APPEAL-FIX-3): the KV cache of a first call is built on the prefill chips, streamed to the decode chips, and each
    later tool result is a small prefill appended where the KV already sits. Sizes are the lab's own arithmetic (links_arithmetic.json: KV of a 70B session,
    the streamed rate) and the INV-03 trace medians (first call, tokens a tool result adds); the asserts stop the build if those stop agreeing.
    Not in ANIMS: it is drawn on /many-chips only, and the story demo and its tests stay at five."""
    D = J(f"{INV}/links_arithmetic.json")["disagg"]
    kv70 = D["kv_gb"]["70b"]
    per_tok = kv70["65000"] * 1e9 / 65000
    assert abs(per_tok - kv70["27000"] * 1e9 / 27000) < 1, "links_arithmetic: KV bytes a token differ between the 27,000 and 65,000 token rows"
    tr = J(J03)["classes"]["interactive"]
    first_tok, new_tok = tr["first_step_total_input"]["p50"], tr["new_input_tokens_per_step"]["p50"]
    assert abs(first_tok - 65000) / 65000 < 0.01, "INV-03: the median first call is no longer about 65,000 tokens"
    kv_first, kv_new = kv70["65000"], new_tok * per_tok / 1e9
    row = D["rows"][0]
    assert row["method"].startswith("Streamed layer by layer") and abs(row["rate_gbs"] * row["budget_s"] - kv_first) < 0.05, "links_arithmetic: the streamed row no longer carries the 65,000-token KV"
    first_r = round(first_tok, -3)                              # "about 65,000": the median is 64,831
    top = kv_first + kv_new
    BW = 120
    frames = []

    def frame(pre, dec, pkt, tool, busy, cap, lab):
        o = []
        for x, name, gb, hot in ((10, "Prefill chips", pre, busy == "pre"), (210, "Decode chips", dec, busy == "dec")):
            o += [T(x + 70, 28, name, "ink", "middle", 13), R(x, 36, 140, 110, "box strong" if hot else "box")]
            o += [R(x + 10 + c * 20, 48, 14, 16, "chip busy" if hot else "chip", 2) for c in range(6)]
            o += [R(x + 10, 96, BW, 14, "seg-none", 2), R(x + 10, 96, BW * gb / top, 14, "kvfill", 2), T(x + 70, 130, f"KV here: {gb:.1f} GB", "ink", "middle", 12)]
        on = pkt is not None
        o += [L(150, 91, 210, 91, "link on" if on else "link"), T(180, 76, "hand-off", "mut", "middle", 12), T(180, 112, "link", "mut", "middle", 12)]
        if on:
            o += [R(150 + (210 - 150 - 14) * pkt, 84, 14, 14, "busy", 2)]
        if tool:
            o += [R(241, 168, 78, 22, "box strong"), T(280, 183, "tool result", "ink", "middle", 12)]
            if tool == 2:
                o += [L(280, 168, 280, 148, "link on")]
        o += [T(10, 222, f"First call: about {first_r:,.0f} tokens (median).", "ink", "start", 12),
              T(10, 240, f"Each tool result: about {new_tok:,.0f} tokens (median).", "ink", "start", 12),
              T(10, 258, "KV sizes: lab arithmetic, 70B model.", "mut", "start", 12),
              T(10, 276, "Dataflow sketch, not a hardware block diagram.", "mut", "start", 12)]
        frames.append({"s": "".join(o), "c": cap, "l": lab})

    frame(0, 0, None, 0, "pre", f"A new task arrives. Its first call carries about {first_r:,.0f} tokens. The prefill chips read it.", "task arrives")
    for j in range(1, 6):
        pre, dec = kv_first * j / 5, kv_first * (j - 1) / 5
        cap = ("The prefill chips build the KV cache layer by layer and send each finished slice on at once." if j == 1
               else f"Streamed this way over a {row['budget_s']:.1f} s prefill, the link carries {row['rate_gbs']:.1f} GB a second for the instance." if j == 3
               else f"{pre:.1f} GB of KV built, {dec:.1f} GB handed over.")
        frame(pre, dec, None if j == 1 else (j - 1) / 5 * 0.8 + 0.1, 0, "pre", cap, f"prefill {j} of 5")
    frame(0, kv_first, 0.95, 0, "dec", f"The last slice lands. The decode chips hold all {kv_first:.1f} GB; the prefill chips are free for the next task.", "hand-off done")
    frame(0, kv_first, None, 0, "dec", "The decode chips write the answer one token at a time from that KV cache. The hand-off link is idle.", "decoding")
    frame(0, kv_first, None, 1, "dec", f"The agent calls a tool and its result comes back: about {new_tok:,.0f} tokens.", "tool result arrives")
    frame(0, top, None, 2, "dec", f"It is prefilled where the KV already sits: {kv_new:.2f} GB is appended and the hand-off link is not used.", "tool result added")
    frame(0, top, None, 0, "dec", f"Apart, only the first call's {kv_first:.1f} GB crosses the link; each later tool result adds {kv_new:.2f} GB on the decode chips.", "summary")
    return dict(id="handoff", title="Prefill to decode hand-off", frames=frames, still=0, auto=False, play_label="Play the hand-off", w=360,
                note="Dataflow sketch, not a hardware block diagram. Sizes are the lab's arithmetic and the trace medians.",
                alt=f"The KV cache of a {first_r:,.0f}-token first call ({kv_first:.1f} GB) is built on the prefill chips, streamed to the decode chips, and each tool result of about {new_tok:,.0f} tokens is then added where the KV already sits.",
                sources=[f"{INV}/links_arithmetic.json", J03],
                facts=dict(first_tok=first_tok, new_tok=new_tok, kv_first=kv_first, kv_new=kv_new, rate=row["rate_gbs"], budget_s=row["budget_s"]))


# ------------------------------------------------------------------------------------------------ brief ANIM-C: speculative, two pools, token walk
# Drawn on /levers/speculative, /levers/disaggregation and /instrument. Not in ANIMS (scripts/test_site_anim.py asserts exactly five); build() writes a draft page
# for each (speculative.html, pools.html, tokenwalk.html) that the frame test opens. Every figure opens on its first step, paused, and says "Dataflow sketch".

J22, J22B, JPROBE, JAF = f"{INV}/inv22_ngram_drafter.json", f"{INV}/inv22b_respec_score.json", f"{INV}/inv01_probe_stages.json", "results/agent_features_2026-12-04.json"


def anim7():
    """Speculative decoding: a cheap drafter guesses k tokens, the big model checks them in one pass, the kept ones stay and the first wrong one is replaced.
    k and the averages are read from the GPU run on the page (INV-22, INV-22b); the single case drawn (3 of 4 kept) is one illustrative draw near that average."""
    n22, n22b = J(J22), J(J22B)
    k = n22["assumptions"]["gamma_lookup"]
    acc = n22b["mean"]["acceptance"]
    passes, tok_out, drafted, accepted = acc["verify_steps"], acc["tokens_out"], acc["drafted"], acc["accepted"]
    per_pass = tok_out / passes
    assert k == 4 and abs(drafted / passes - k) < 0.01, "INV-22b: the run no longer drafts k = 4 tokens a pass"
    assert abs(per_pass - acc["mean_acceptance_length"]) < 1e-9 and abs((accepted + passes) / passes - per_pass) < 0.01, "INV-22b: tokens a pass is no longer kept tokens plus the model's own"
    pred_up = n22["l4_check"][0]["variants"]["head_alpha_0.5"]["j_per_task_pct"]
    meas = n22["l4_check"][0]["measured"]["j_per_task_pct"]
    assert n22["l4_check"][0]["concurrency"] == 2 and round(pred_up, 1) == 6.6 and round(-meas, 1) == 33.1, "INV-22: the GPU energy figures on the page changed"
    kept = 3                                                          # the drawn case: 3 of 4 kept, near the measured 2.81 kept a pass
    assert 0 < kept < k and abs(kept - (per_pass - 1)) < 0.5, "the drawn case is no longer near the measured average"
    X0, BW, GAP = 8, 50, 6                                            # draft boxes; the context box is 100 wide
    bx = lambda i: 118 + i * (BW + GAP)

    def frame(stage, cap, lab):
        o = [T(8, 18, "Drafter (cheap): guesses the next 4 tokens", "mut", "start", 11.5), R(X0, 28, 100, 30, "box"), T(X0 + 50, 47, "text so far", "mut", "middle", 11.5)]
        for i in range(k):
            if stage == 0:
                o.append(f'<rect x="{bx(i)}" y="28" width="{BW}" height="30" rx="3" class="seg-none" stroke-dasharray="3 3"/>')
            else:
                o += [R(bx(i), 28, BW, 30, "waitfill" if stage in (1, 2) else "box", 3), T(bx(i) + BW / 2, 47, f"guess {i + 1}", "ink", "middle", 11.5)]
        o.append(T(8, 100, "Big model: checks all 4 in one pass", "mut", "start", 11.5))
        o.append(R(X0, 110, bx(k - 1) + BW - X0, 28, "busy" if stage == 2 else "box", 3))
        o.append(T((X0 + bx(k - 1) + BW) / 2, 129, "one pass over text so far and the 4 guesses" if stage >= 2 else "waiting", "onacc" if stage == 2 else "mut", "middle", 11.5))
        if stage >= 3:
            for i in range(k):
                ok = i < kept
                o += [R(bx(i), 148, BW, 22, "busy" if ok else "waitfill", 3), T(bx(i) + BW / 2, 163, "kept" if ok else "wrong", "onacc" if ok else "ink", "middle", 11.5)]
        o.append(T(8, 202, "Written by this pass", "mut", "start", 11.5))
        if stage >= 3:
            o.append(R(X0, 210, 100, 30, "box"))
            o.append(T(X0 + 50, 229, "text so far", "mut", "middle", 11.5))
            for i in range(kept):
                o += [R(bx(i), 210, BW, 30, "busy", 3), T(bx(i) + BW / 2, 229, f"token {i + 1}", "onacc", "middle", 11.5)]
        if stage >= 4:
            o += [R(bx(kept), 210, BW + 12, 30, "box strong", 3), T(bx(kept) + BW / 2 + 6, 229, "own token", "ink", "middle", 11.5)]
            o.append(T(8, 264, f"{kept + 1} tokens in one pass instead of 1 (drawn case)", "ink", "start", 12))
        if stage >= 5:
            o.append(T(8, 284, f"Measured: {per_pass:.2f} tokens a pass on average", "ink", "start", 12))
        return {"s": "".join(o), "c": cap, "l": lab}

    caps = [
        (f"The model has written some text. To write the next tokens faster, a cheap drafter guesses the next {k} and the big model checks them all at once.", "start"),
        (f"The drafter guesses {k} tokens. In the GPU run it copied earlier text, which agent output such as JSON and code often repeats.", "drafter guesses"),
        ("The big model checks all of them in one pass. This pays only when that costs much less than writing the tokens one at a time.", "one pass"),
        (f"Tokens 1 to {kept} match what the model would have written, so they are kept. Token {kept + 1} does not match.", "verdict"),
        (f"The model's own token replaces the first wrong one, and nothing after it is kept. One pass has written {kept + 1} tokens instead of 1 (one drawn case).", "first wrong replaced"),
        (f"Measured on one L4 GPU, 8 sessions, 3 repeats: {int(passes):,} passes wrote {int(tok_out):,} tokens, {per_pass:.2f} a pass with {k} drafted each time.", "measured"),
    ]
    frames = [frame(i, c, l) for i, (c, l) in enumerate(caps)]
    return dict(id="speculative", title="Speculative decoding: draft, check, keep", frames=frames, still=0, auto=False, play_label="Play the check", w=360, src_in_note=True,
                note=f"Dataflow sketch, not a hardware block diagram. The drawn case ({kept} of {k} kept) is illustrative; the average is measured.",
                alt=f"A cheap drafter guesses {k} tokens, the big model checks them in one pass, the first {kept} are kept and the fourth is replaced by the model's own token; measured on a GPU, a pass writes {per_pass:.2f} tokens on average.",
                sources=[J22B],
                facts=dict(k=k, kept=kept, passes=passes, tok_out=tok_out, per_pass=per_pass, drafted=drafted, accepted=accepted))


def anim8():
    """Prefill and decode on two pools (the hand-off drawing of anim6, with two tasks): the prefill pool reads task B's prompt while the decode pool writes task A's answer;
    each first call's KV crosses the link once. Sizes: the same links_arithmetic.json and INV-03 numbers, with the same asserts, as anim6. The sketch carries no result."""
    D = J(f"{INV}/links_arithmetic.json")["disagg"]
    kv70 = D["kv_gb"]["70b"]
    per_tok = kv70["65000"] * 1e9 / 65000
    assert abs(per_tok - kv70["27000"] * 1e9 / 27000) < 1, "links_arithmetic: KV bytes a token differ between the 27,000 and 65,000 token rows"
    first_tok = J(J03)["classes"]["interactive"]["first_step_total_input"]["p50"]
    assert abs(first_tok - 65000) / 65000 < 0.01, "INV-03: the median first call is no longer about 65,000 tokens"
    kv_first = kv70["65000"]
    first_r = round(first_tok, -3)
    BW = 108

    def lane(x, y, name, gb, cls):
        return [T(x + 8, y + 11, name, "ink", "start", 12), R(x + 22, y, BW, 14, "seg-none", 2)] + ([R(x + 22, y, BW * gb / kv_first, 14, cls, 2)] if gb else [])

    def frame(a_pre, a_dec, a_run, b_pre, b_dec, b_run, pkt, cap, lab, hot_pre, hot_dec, idle=False):
        o = []
        for x, name, hot, sub in ((10, "Prefill pool", hot_pre, "reads prompts"), (210, "Decode pool", hot_dec, "writes answers")):
            o += [T(x + 70, 22, name, "ink", "middle", 13), R(x, 28, 140, 118, "box strong" if hot else "box")]
            o += [R(x + 10 + c * 20, 38, 14, 12, "chip busy" if hot else "chip", 2) for c in range(6)]
            o.append(T(x + 70, 140, sub, "mut", "middle", 12))
        o += lane(10, 62, "A", a_pre, "kvfill") + lane(10, 92, "B", b_pre, "kvfill")
        o += lane(210, 62, "A", a_dec, "busy" if a_run else "kvfill") + lane(210, 92, "B", b_dec, "busy" if b_run else "kvfill")
        o.append(T(80, 126, "prefilling this prompt" if hot_pre else ("free for the next prompt" if idle else "waiting"), "mut", "middle", 12))
        o.append(T(280, 126, "decoding" if hot_dec else "nothing to decode yet", "mut", "middle", 12))
        on = pkt is not None
        o += [L(150, 87, 210, 87, "link on" if on else "link"), T(180, 72, "hand-off", "mut", "middle", 12), T(180, 108, "link", "mut", "middle", 12)]
        if on:
            o.append(R(150 + (210 - 150 - 14) * pkt, 80, 14, 14, "busy", 2))
        o += [T(10, 176, "Bar: the task's KV cache held in that pool.", "mut", "start", 12),
              T(10, 214, f"First call: about {first_r:,.0f} tokens (median).", "ink", "start", 12),
              T(10, 232, f"KV of one first call: {kv_first:.1f} GB, sent once.", "ink", "start", 12),
              T(10, 250, "KV size: lab arithmetic, 70B model.", "mut", "start", 12),
              T(10, 276, "Dataflow sketch, not a hardware block diagram.", "mut", "start", 12)]
        return {"s": "".join(o), "c": cap, "l": lab}

    fr = [frame(0, 0, 0, 0, 0, 0, None, f"Two tasks, A and B, each start with a long first prompt (about {first_r:,.0f} tokens). The prefill pool reads task A's prompt; the decode pool has nothing to do yet.", "tasks arrive", True, False),
          frame(kv_first * .5, 0, 0, 0, 0, 0, None, "The prefill pool builds task A's KV cache, layer by layer. Reading a prompt is compute-bound work.", "A prefilling", True, False),
          frame(kv_first, kv_first * .4, 0, 0, 0, 0, .5, "Task A's KV cache is streamed over the hand-off link to the decode pool.", "A handed over", True, False),
          frame(0, kv_first, 1, kv_first * .4, 0, 0, None, "Task A starts to decode. The prefill pool is free, so it reads task B's prompt at the same time: both pools are busy.", "A decodes, B prefills", True, True),
          frame(0, kv_first, 1, kv_first, kv_first * .5, 0, .5, "Task B's prompt is read and its KV cache is on the link. Task A's tokens keep coming meanwhile; a long prompt does not stop them.", "B handed over", True, True),
          frame(0, kv_first, 1, 0, kv_first, 1, None, "Both tasks decode on the decode pool. The prefill pool is idle and ready for the next prompt.", "both decode", False, True, True),
          frame(0, kv_first, 1, 0, kv_first, 1, None, f"Separate pools let prompts and answers proceed in parallel, at the price of moving each first call's {kv_first:.1f} GB across the link. Whether that pays is what this page measures.", "summary", False, True, True)]
    return dict(id="pools", title="Prefill and decode on two pools", frames=fr, still=0, auto=False, play_label="Play the two pools", w=360, src_in_note=True,
                note="Dataflow sketch, not a hardware block diagram. It shows the mechanism and carries no result.",
                alt=f"Two pools of chips: the prefill pool reads task B's prompt while the decode pool writes task A's answer; each first call's KV cache ({kv_first:.1f} GB at about {first_r:,.0f} tokens) crosses the hand-off link once.",
                sources=[f"{INV}/links_arithmetic.json", J03], facts=dict(first_tok=first_tok, kv_first=kv_first))


def tokenwalk_blocks():
    """(name, plain words, cycles) of the first token of a context from the RTL stage probe, and the asserts that tie it to the page's figures."""
    pr, af = J(JPROBE), J(JAF)
    tok = [t for r in pr["runs"].values() for t in r["tokens"] if t["pos"] == 0 and t["kind"] == "G"][0]
    st = tok["stages"]
    c = af["cycles"]
    assert tok["cycles"] == c["full_token_pos0"] == 119626 and sum(st.values()) == tok["cycles"], "INV-01 stage probe: the stages no longer add up to the first token's cycles"
    grp = lambda *ks: sum(st[k] for k in ks)
    lay = lambda i: (grp(*(f"l{i}_{k}" for k in ("handoff", "ln1", "qkv", "kv_write", "score", "softmax", "wsum", "oproj", "res1"))),
                     grp(*(f"l{i}_{k}" for k in ("ln2", "ffn", "res2", "other"))))
    blocks = [("Embed", "Embedding: look up the token's vector.", grp("start_done", "embedding")),
              ("Attn 1", "Layer 1 attention: which earlier tokens matter.", lay(0)[0]), ("FFN 1", "Layer 1 feed-forward: the big matrix products.", lay(0)[1]),
              ("Attn 2", "Layer 2 attention: the same again.", lay(1)[0]), ("FFN 2", "Layer 2 feed-forward.", lay(1)[1]),
              ("LM head", "Output layer: a score for each of the 512 words.", grp("final_ln", "lmhead_row", "lmhead_masked")),
              ("Sample", "Sampler: pick the next token (greedy: no extra cycles).", grp("topk_softmax", "sample_tail"))]
    assert sum(b[2] for b in blocks) == c["full_token_pos0"], "the walk's blocks no longer add up to the first token"
    assert c["prefill_token_pos0"] == c["full_token_pos0"] - blocks[5][2] - blocks[6][2], "prefill mode no longer skips exactly the LM head and sampler"
    assert c["prefill_saving"] == c["full_token_pos0"] - c["prefill_token_pos0"] and round(100 * c["prefill_saving"] / c["full_token_pos0"], 1) == 28.0, "the 28% of the page changed"
    return blocks, c


def anim9():
    """A token through the engine, timed by the recorded cycle counts of the RTL stage probe (INV-01), first token of a context (position 0, greedy). The bar is drawn to scale."""
    blocks, c = tokenwalk_blocks()
    total, pre = c["full_token_pos0"], c["prefill_token_pos0"]
    X0, WD = 8, 344
    sx = lambda v: WD * v / total
    ends = [sum(b[2] for b in blocks[:i + 1]) for i in range(len(blocks))]
    bw, gap = 47, 2

    def frame(step, cap, lab, prefill=False):
        done = ends[step - 1] if 1 <= step <= len(blocks) else (total if step > len(blocks) else 0)
        o = [T(X0, 16, "One token, first of a context, through the engine", "mut", "start", 11.5)]
        for i, (nm, _w, cy) in enumerate(blocks):
            x = X0 + i * (bw + gap)
            cls = "stg cur" if step == i + 1 else ("stg done" if (i + 1 < step or step > len(blocks)) else "stg")
            skipped = prefill and i >= 5
            o += [R(x, 26, bw, 34, "box" if skipped else cls, 3), T(x + bw / 2, 47, nm, "mut" if skipped else ("onacc" if step == i + 1 else "ink"), "middle", 11.5)]
        o.append(T(X0, 84, "Cycles so far, drawn to scale", "mut", "start", 11.5))
        o.append(R(X0, 92, WD, 22, "seg-none", 2))
        x = X0
        for i, (nm, _w, cy) in enumerate(blocks):
            w = sx(cy)
            part = max(0.0, min(done - (ends[i] - cy), cy))
            if part > 0:
                o.append(R(x, 92, max(sx(part), 1.2), 22, "busy" if step == i + 1 else "kvfill", 1))
            x += w
            if i < len(blocks) - 1 and sx(cy) > 3:
                o.append(L(x, 92, x, 114, "ln"))
        o.append(T(X0, 140, f"{done:,} of {total:,} cycles", "ink", "start", 15))
        if 1 <= step <= len(blocks):
            nm, words, cy = blocks[step - 1]
            o += [T(X0, 168, f"{cy:,} cycles, {100 * cy / total:.1f}% of the token" if cy else f"{cy:,} cycles", "ink", "start", 13), T(X0, 188, words, "mut", "start", 12)]
        if prefill:
            o.append(T(X0, 214, "Full token", "mut", "start", 11.5))
            o.append(R(X0, 220, sx(total), 14, "kvfill", 1))
            o.append(T(X0, 258, "Prefill token", "mut", "start", 11.5))
            o.append(R(X0, 264, sx(pre), 14, "busy", 1))
            o.append(R(X0 + sx(pre), 264, sx(total - pre), 14, "seg-none", 1))
            o.append(T(X0 + sx(total), 250, f"{total:,}", "ink", "end", 11.5))
            o.append(T(X0 + sx(pre), 292, f"{pre:,}", "ink", "end", 11.5))
        elif step > len(blocks):
            o.append(T(X0, 214, f"Each later position adds {c['per_position']} cycles: attention reads more KV cache.", "mut", "start", 11.5))
        return {"s": "".join(o), "c": cap, "l": lab}

    fr = [frame(0, f"The first token of a context. Its path through the engine takes {total:,} clock cycles at 50 MHz; the bar will show where they go, to scale.", "start")]
    for i, (nm, words, cy) in enumerate(blocks):
        fr.append(frame(i + 1, f"{words} {cy:,} cycles ({100 * cy / total:.1f}% of the token).", nm.lower()))
    fr.append(frame(len(blocks) + 1, f"One token done: {total:,} cycles. The feed-forward blocks and the LM head take most of them. Each later position adds {c['per_position']} cycles.", "done"))
    fr.append(frame(len(blocks) + 1, f"A prompt token only needs its KV cache filled, so prefill mode skips the final normalisation, the LM head and the sampler: {pre:,} cycles, {100 * c['prefill_saving'] / total:.0f}% fewer.", "prefill mode", True))
    return dict(id="tokenwalk", title="A token through the engine, cycle by cycle", frames=fr, still=0, auto=False, play_label="Play one token", w=360, src_in_note=True,
                note="Dataflow sketch, not a hardware block diagram. The bars are to scale; the cycle counts are recorded from the RTL simulation.",
                alt=f"A token passes the embedding, two attention and two feed-forward blocks, the LM head and the sampler in {total:,} cycles; prefill mode skips the last two and takes {pre:,}.",
                sources=[JPROBE, JAF], facts=dict(total=total, pre=pre, blocks=[(b[0], b[2]) for b in blocks], per_position=c["per_position"]))


PAGE_ANIMS = {"levers/speculative.html": anim7, "levers/disaggregation.html": anim8, "instrument.html": anim9}
DRAFT_PAGES = {"speculative.html": anim7, "pools.html": anim8, "tokenwalk.html": anim9}
CSS_LINK = '<link rel="stylesheet" href="/anim/anim.css">'


TIMELINES = {"park-resume": ("anim-park", "Blue: processing prompt tokens. Green: generating output. Orange: moving the KV cache over the link. Hatched grey: waiting for a tool."),
             "prefix-reuse": ("anim-prefix", "Blue: processing prompt tokens. Green: generating output. Orange: moving the KV cache over the link. Hatched grey: waiting for a tool.")}


def surface(slug, fig, rest):
    """(figure html, rest) for a lever page's top figure area (brief ANIM-C). speculative and disaggregation get a new animation under their figure; park-resume and
    prefix-reuse have their existing timeline animation (the test engine's, drawn by lab.js) lifted out of its closed drawer, opening on step 0, paused."""
    path = f"levers/{slug}.html"
    if path in PAGE_ANIMS:
        return fig + page_figure(PAGE_ANIMS[path]()), rest
    if slug in TIMELINES:
        aid, key = TIMELINES[slug]
        m = re.search(r'<div class="anim" id="' + aid + r'"[^>]*>.*?</noscript></div>', rest, re.S)
        if not m:
            raise SystemExit(f"anim.py: no timeline animation #{aid} on {path}")
        note = '<p class="src animnote">The animation of one agent task moved to the top of this page; its key is under it.</p>'
        return fig + f'<figure class="fig lvanim">{m.group(0)}<figcaption class="src">{e(key)} Test-engine model, not a system-level result.</figcaption></figure>', rest[:m.start()] + note + rest[m.end():]
    return fig, rest


def page_figure(a):
    """The figure for a page of the site: its stylesheet link, then the figure with a one-line note and its source in the caption."""
    return CSS_LINK + figure(a, paths=False)


ANIMS = [anim1, anim2, anim3, anim4, anim5]

# ------------------------------------------------------------------------------------------------ figure HTML

DEFS = ('<defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        '<rect width="6" height="6" class="hbg"/><line x1="0" y1="0" x2="0" y2="6" class="hln"/></pattern></defs>')


def figure(a, paths=True):
    """One figure. `paths=False` (the /many-chips page) swaps the file list in the caption for the figure's own one-line note; the page lists the files in its Source drawer.
    A figure with `auto` False never starts by itself (it opens on its first step, paused); `play_label` is the visible words on its play button."""
    i, fr = a["id"], a["frames"]
    still = fr[a["still"]]
    data = json.dumps({"frames": fr, "still": a["still"]}, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    src = ", ".join(f"<code>{e(s)}</code>" for s in a["sources"])
    cap = (f'{e(a["title"])}. Source: {src}. Each step is computed from those files.' if paths or not a.get("note")
           else e(a["note"]) + (f" Source: {src}." if a.get("src_in_note") else ""))
    extra = (' data-auto="0"' if not a.get("auto", True) else "") + (f' data-play-label="{e(a["play_label"])}"' if a.get("play_label") else "")
    play = "&#9654;" + (f' {e(a["play_label"])}' if a.get("play_label") else "")
    return (f'<figure class="anim" id="anim-{i}" data-anim="{i}" data-frames="{len(fr)}" data-still="{a["still"]}"{extra} role="group" aria-label="{e(a["title"])}">\n'
            f'<div class="anim-stage"><svg viewBox="0 0 {a.get("w", W)} {H}" role="img" aria-label="{e(a["alt"])}" focusable="false">{DEFS}<g class="dyn">{still["s"]}</g></svg></div>\n'
            f'<p class="anim-cap" aria-live="polite">{e(still["c"])}</p>\n'
            f'<div class="anim-ctl" hidden>'
            f'<button type="button" class="a-prev" aria-label="Previous step">&#9664;</button>'
            f'<button type="button" class="a-play" aria-label="Play">{play}</button>'
            f'<button type="button" class="a-next" aria-label="Next step">&#9654;&#124;</button>'
            f'<input type="range" class="a-scrub" min="0" max="{len(fr) - 1}" value="{a["still"]}" aria-label="{e(a["title"])}: step">'
            f'<label class="a-spd">Speed <select class="a-speed"><option value="0.5">0.5x</option><option value="1" selected>1x</option><option value="2">2x</option><option value="4">4x</option></select></label>'
            f'<button type="button" class="a-reset" aria-label="Back to the first step">Replay</button></div>\n'
            f'<figcaption class="anim-src">{cap}</figcaption>\n'
            f'<script type="application/json" class="anim-frames">{data}</script>\n</figure>\n')


# ------------------------------------------------------------------------------------------------ the Start-here draft


def _knee_speed(f):
    return [c for c in f["curve"] if c[0] == f["knee_n"]][0][2]


CHAPTERS = [
    ("the-shift", "1. The shift", "task",
     lambda f: ["Chat was one question and one answer, but an agent works for minutes: it thinks, calls a tool, waits for the result and thinks again, many times over.",
                f"In the lab's measured agent traces, {f['share'] * 100:.0f}% of a task's time is the agent waiting on tools, not the model working (a call averages {f['model_s']:.1f} s of model time and {f['wait_s']:.1f} s of tool wait).",
                "So a chip serving agents is not busy all the time on one session; it serves many sessions whose pauses interleave."],
     [("/method", "How the traces were measured")]),
    ("the-catch", "2. The catch", "batching",
     lambda f: [f"Producing a token means reading every weight of the model from memory, and sessions share each read, so more sessions in flight give more total tokens a second, but each user is served more slowly: {f['curve'][0][2]:.0f} tokens a second alone, {_knee_speed(f):.0f} at the knee.",
                "While a session waits on a tool its working memory, the KV cache, is still held: about 20 GB per session at 70B for a typical prompt.",
                "A chip built for fast chat answers quickly but has little room for waiting sessions."],
     [("/levers/speed-vs-capacity", "Speed against capacity")]),
    ("the-question", "3. The question", "families",
     lambda f: ["What should a chip built for agents look like? The lab judges a design on three things: cost and energy per finished task, latency with many sessions in flight, and how much fits in a rack.",
                f"Two families are compared: capacity-first (weights and KV in HBM, {f['cap_chips']:.0f} chips here) and speed-first (weights spread over SRAM chips, {f['spd_chips']:.0f} here).",
                f"At each design's knee a finished task costs ${f['cap_usd']:.4f} on capacity-first and ${f['spd_usd']:.4f} on speed-first (70B, interactive turns, simulation)."],
     [("/architect", "The design the lab recommends"), ("/levers/speed-vs-capacity", "Speed against capacity")]),
    ("how-tested", "4. How the lab tested it", None,
     lambda f: ["Three kinds of evidence, in order of trust: measured agent traces, a system simulator checked against a GPU and a small desktop system, and the published literature.",
                "Every figure carries a tag for the rung of evidence it rests on, so a simulation result is never read as a measurement.",
                "The method page shows the evidence ladder and how each figure is obtained."],
     [("/method", "The evidence ladder"), ("/instrument", "The test engine")]),
    ("what-found", "5. What it found", "rackswing",
     lambda f: ["Capacity-first is cheaper per finished task than speed-first in the lab's simulations; speed-first holds many more sessions and answers sooner, at several times the cost per task.",
                f"Power swings and chip-to-chip links are engineering problems with known costs: an energy store of {f['store_j']:.0f} J brings the rack's swing from {f['swing_pct']:.1f}% to {f['store_pct']:.1f}% in the simulator.",
                "Parking waiting sessions and reusing shared prompt prefixes are the large levers; each has its own page with the evidence."],
     [("/hardware", "Racks, power and links"), ("/what-pays", "What pays")]),
    ("what-proposes", "6. What it proposes, and what is still open", "splitting",
     lambda f: ["The proposals page lists the designs and techniques the lab would build first, and the tests that would change the answer.",
                f"One open item is the chip-to-chip budget: per token a 70B model needs {f['n_ar']} all-reduces on split layers or {f['stages'] - 1} stage hops in a pipeline, and each must finish within {f['budget_us']:.0f} to {f['hop_us']:.0f} us to leave the 30 ms token target intact.",
                "Everything here is simulation or arithmetic until a chip or board is measured."],
     [("/proposals", "Proposals and open tests"), ("/questions", "Research questions")]),
]


def method_picture():
    """Chapter 4's one picture: three kinds of evidence, in order of trust. A still diagram, no frames."""
    rows = [("Measured agent traces", "real sessions: the foundation"), ("Simulator", "checked against a GPU and a desktop system"), ("Published work", "papers and datasheets")]
    o = [f'<figure class="anim still" id="anim-method"><div class="anim-stage"><svg viewBox="0 0 {W} 190" role="img" aria-label="Three kinds of evidence: measured agent traces, a system simulator checked on hardware, and the published literature." focusable="false">']
    for i, (a, b) in enumerate(rows):
        y = 14 + i * 56
        o += [R(20 + i * 18, y, 380 - i * 36, 44, "box strong" if i == 0 else "box"), T(210, y + 19, a, "ink", "middle", 14), T(210, y + 35, b, "mut", "middle", 11)]
    o.append('</svg></div><figcaption class="anim-src">Evidence, most trusted first. See the method page for the rungs.</figcaption></figure>\n')
    return "".join(o)


def chapters(anims):
    by = {a["id"]: a for a in anims}
    out = []
    for cid, title, aid, text, links in CHAPTERS:
        a = by.get(aid)
        o = [f'<section class="chapter" id="{cid}"><h2>{e(title)}</h2>\n', figure(a) if a else method_picture()]
        o.append("<p>" + " ".join(e(s) for s in text(a["facts"] if a else {})) + "</p>\n")
        o.append('<p class="onward">' + " &middot; ".join(f'<a href="{e(h)}">{e(t)}</a>' for h, t in links) + "</p></section>\n")
        out.append("".join(o))
    return out


def glossary():
    import yaml
    with open(os.path.join(HERE, "glossary.yaml"), encoding="utf-8") as f:
        g = yaml.safe_load(f)
    terms = []
    for grp in g["groups"]:
        for t in grp["terms"]:
            d = " ".join(str(t["def"]).split())
            first = d.split(". ")[0].rstrip(".") + "."
            raw = str(t["term"])
            names = [p.strip() for p in raw.replace("(", ",").replace(")", ",").replace("/", ",").split(",") if len(p.strip()) >= 3]
            terms.append({"id": t["id"], "term": raw, "names": names, "def": first})
    return terms


# ------------------------------------------------------------------------------------------------ pages

HEAD = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>{title}</title><link rel="stylesheet" href="../style.css"><link rel="stylesheet" href="anim.css"></head><body>'
        '<header class="top"><div class="wrap"><b>Inference Architecture Lab</b></div></header><main id="main"><div class="wrap">\n')
TAIL = '\n</div></main><script src="anim.js"></script><script src="terms.js"></script></body></html>\n'


def build():
    anims = [f() for f in ANIMS]
    files = {f"{a['id']}.html": figure(a) for a in anims}
    files["handoff.html"] = HEAD.format(title="Prefill to decode hand-off (draft)") + '<h1>Prefill to decode hand-off</h1>\n' + figure(anim6()) + TAIL     # drawn on /many-chips; this page is the draft the frame test opens
    for name, fn in DRAFT_PAGES.items():
        a = fn()
        files[name] = HEAD.format(title=a["title"] + " (draft)") + f'<h1>{e(a["title"])}</h1>\n' + figure(a, paths=False) + TAIL     # drawn on a lever page or /instrument; these drafts are what the frame test opens
    files["glossary.json"] = json.dumps(glossary(), indent=1, ensure_ascii=False) + "\n"
    demo = HEAD.format(title="Story animations (draft)") + '<h1>Story animations</h1><p class="lead">The five animations in story order. Each is computed from the lab\'s results files.</p>\n'
    demo += "".join(f'<section><h2>{e(a["title"])}</h2>{figure(a)}</section>\n' for a in anims) + TAIL
    files["demo.html"] = demo
    start = HEAD.format(title="Start here (draft)")
    start += ('<p class="kicker">Start here, five minutes</p><h1>Agents need a different chip</h1>'
              '<p class="lead">Six short chapters: what an agent asks of a chip, what the catch is, what the lab asked, how it tested, what it found and what it proposes. Each has one picture, three sentences and a link onward.</p>\n')
    start += "".join(chapters(anims)) + TAIL
    files["start_draft.html"] = start
    return files


def main():
    files = build()
    os.makedirs(OUT, exist_ok=True)
    if "--check" in sys.argv:
        bad = [n for n, t in files.items() if not os.path.exists(os.path.join(OUT, n)) or open(os.path.join(OUT, n), encoding="utf-8").read() != t]
        if bad:
            sys.exit("site/anim is stale: " + ", ".join(bad) + "; run python3 site/anim.py")
        return
    for n, t in files.items():
        with open(os.path.join(OUT, n), "w", encoding="utf-8") as f:
            f.write(t)
    print(f"wrote {len(files)} files to site/anim/")


if __name__ == "__main__":
    main()
