#!/usr/bin/env python3
"""Brief RTL-X: Verilator against iverilog (and the golden model at the built size) at the resized configurations.

    python3 scripts/rtlx_configs.py [--configs built,ffn128,...] [--tokens 24] [--long] [--inits 0,u1,u2] [--vflags "..."]
                                    [--no-iverilog] [--work DIR] [--out results/rtlx_configs.json]

For each configuration the size localparams of transformer_pkg.sv are changed in a copy (as in the course's
labs/p7_verilator_scaled/measure.py), tb/decoder/tb_engine_compare.sv is built with iverilog and with Verilator, and the
same command list runs in both. Compared per token: the whole dump (output token, cycles, embedding, layer outputs, final
LayerNorm, logits, top-k lists). At the built size the golden model is compared as well (engine_vs_rtl.compare);
--long runs one token per position 0..127 (scripts/inv01_probe.py make_long_commands, the course's 92 compared tokens).
Inits: 0 = --x-initial 0; uN = --x-initial unique with +verilator+rand+reset+2 +verilator+seed+N.
Run it inside a heavy slot; every build and run is wrapped in systemd-run -p MemoryMax=5G nice -n 15.
"""
import argparse
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "model"))
import engine_vs_rtl as evr  # noqa: E402
import inv01_probe as ip  # noqa: E402

VROOT = os.environ.get("VERILATOR_ROOT_DIR", os.path.expanduser("~/.local/opt/verilator-deb/root/usr/share/verilator"))
SCOPE = ["systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=5G", "nice", "-n", "15"]
CONFIGS = {
    "built":        dict(D_MODEL=64, N_HEADS=4, D_FF=256, MAX_SEQ_LEN=128),
    "ffn128":       dict(D_MODEL=64, N_HEADS=4, D_FF=128, MAX_SEQ_LEN=128),
    "d32_h2_ff128": dict(D_MODEL=32, N_HEADS=2, D_FF=128, MAX_SEQ_LEN=128),
    "d32_h4_ff128": dict(D_MODEL=32, N_HEADS=4, D_FF=128, MAX_SEQ_LEN=128),
    "h2":           dict(D_MODEL=64, N_HEADS=2, D_FF=256, MAX_SEQ_LEN=128),
    "h8":           dict(D_MODEL=64, N_HEADS=8, D_FF=256, MAX_SEQ_LEN=128),
    "ffn512":       dict(D_MODEL=64, N_HEADS=4, D_FF=512, MAX_SEQ_LEN=128),
    "ctx64":        dict(D_MODEL=64, N_HEADS=4, D_FF=256, MAX_SEQ_LEN=64),
}
VFLAGS_FIXED = "--unroll-count 1024 --unroll-stmts 1000000"


def run(cmd, env=None):
    return subprocess.run(SCOPE + cmd, capture_output=True, text=True, env=env)


def patch_pkg(d, params):
    s = open(os.path.join(ROOT, "rtl", "decoder", "transformer_pkg.sv")).read()
    for k, v in params.items():
        s, n = re.subn(r"(localparam int %s\s*=\s*)\d+;" % k, r"\g<1>%d;" % v, s)
        assert n == 1, k
    p = os.path.join(d, "transformer_pkg.sv")
    open(p, "w").write(s)
    return p


def delay_tb(d):
    s = open(os.path.join(ROOT, "tb", "decoder", "tb_engine_compare.sv")).read()
    head, tail = s.split("initial begin", 1)
    p = os.path.join(d, "tb_engine_compare_vl.sv")
    open(p, "w").write(head + "initial begin" + tail.replace(" <= ", " <= #1 "))
    return p


def write_inputs(d, eng, cmds):
    for name, img in zip(("w0", "w1", "wg"), evr.images(eng)):
        open(os.path.join(d, name + ".hex"), "w").write("\n".join("%04x" % (v & 0xFFFF) for v in img) + "\n")
    with open(os.path.join(d, "cmds.txt"), "w") as f:
        for c in cmds:
            f.write(c[0] if c[0] in ("R", "A") else ("S %08x" % c[1]) if c[0] == "S" else
                    ("M %d %08x" % c[1:]) if c[0] == "M" else ("P %d" % c[1]) if c[0] == "P" else "T %d %d %d" % c[1:])
            f.write("\n")


def args_for(d, out):
    return ["+W0=%s/w0.hex" % d, "+W1=%s/w1.hex" % d, "+WG=%s/wg.hex" % d, "+CFILE=%s/cmds.txt" % d, "+OFILE=" + out]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--configs", default=",".join(CONFIGS))
    ap.add_argument("--tokens", type=int, default=24)
    ap.add_argument("--long", action="store_true")
    ap.add_argument("--inits", default="0,u1,u2")
    ap.add_argument("--vflags", default=VFLAGS_FIXED)
    ap.add_argument("--no-iverilog", action="store_true")
    ap.add_argument("--work", default=os.path.join(ROOT, "build", "rtlx_configs"))
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "rtlx_configs.json"))
    a = ap.parse_args()
    env = dict(os.environ, VERILATOR_ROOT=VROOT, PATH=VROOT + "/bin:" + os.environ["PATH"])
    eng = evr.rand_engine(1)
    if a.long:
        cmds, _ = ip.make_long_commands()
    else:
        cmds = evr.make_commands(1, a.tokens, False, True)
    res = {"commands": "long (one token per position)" if a.long else "agent, %d tokens" % a.tokens, "vflags": a.vflags, "runs": {}}
    for name in a.configs.split(","):
        d = os.path.join(a.work, name + ("_long" if a.long else ""))
        os.makedirs(d, exist_ok=True)
        pkg = patch_pkg(d, CONFIGS[name])
        rtl = [pkg] + [os.path.join(ROOT, "rtl", "decoder", m + ".sv") for m in evr.RTL[1:]]
        write_inputs(d, eng, cmds)
        rec = {"params": CONFIGS[name]}
        ref = None
        if not a.no_iverilog:
            exe = os.path.join(d, "iv")
            r = subprocess.run(["iverilog", "-g2012", "-o", exe] + rtl + [os.path.join(ROOT, "tb", "decoder", "tb_engine_compare.sv")],
                               capture_output=True, text=True)
            assert r.returncode == 0, r.stderr[-2000:]
            out = os.path.join(d, "dump_iv.txt")
            t0 = time.time()
            r = run(["vvp", "-n", exe] + args_for(d, out))
            rec["iverilog_s"] = round(time.time() - t0, 1)
            ref = evr.parse(out)
        r = run(["verilator", "--binary", "--timing", "-j", "2", "-Wno-fatal", "-Wno-lint", "-Wno-style", "-Wno-INITIALDLY"] + a.vflags.split() +
                ["--x-initial", "unique", "--x-assign", "unique", "--top-module", "tb_engine_compare", "--Mdir", d + "/obj", "-o", "Vtb"] +
                rtl + [delay_tb(d)], env=env)
        open(os.path.join(d, "build.log"), "w").write(r.stdout + r.stderr)
        assert r.returncode == 0, r.stderr[-3000:]
        rec["verilator_build_warnings"] = sorted(set(re.findall(r"%Warning-([A-Z0-9]+)", r.stderr)) | set(re.findall(r"%Error-([A-Z0-9]+)", r.stderr)))
        rec["inits"] = {}
        for init in a.inits.split(","):
            out = os.path.join(d, "dump_vl_%s.txt" % init)
            extra = [] if init == "0" else ["+verilator+rand+reset+2", "+verilator+seed+" + init[1:]]
            t0 = time.time()
            r = run([d + "/obj/Vtb"] + args_for(d, out) + extra, env=env)
            got = evr.parse(out) if os.path.exists(out) else []
            e = {"sim_s": round(time.time() - t0, 1), "tokens": len(got)}
            if ref is not None:
                e["identical_to_iverilog"] = sum(1 for x, y in zip(ref, got) if x == y)
                e["tokens_iverilog"] = len(ref)
                e["out_equal_to_iverilog"] = sum(1 for x, y in zip(ref, got) if x.get("out") == y.get("out"))
                e["cycles_equal_to_iverilog"] = sum(1 for x, y in zip(ref, got) if x.get("cycles") == y.get("cycles"))
            if name == "built":
                exp = evr.golden_run(evr.rand_engine(1), cmds)  # fresh engine: golden_run leaves state behind
                with contextlib.redirect_stdout(io.StringIO()):
                    n, bad = evr.compare(1, exp, got)
                pairs = [(x["out"], y["out"]) for x, y in zip(exp, got) if "out" in x and "out" in y]
                e["golden_tokens"] = n
                e["golden_mismatched_tokens"] = bad
                e["golden_out_equal"] = "%d/%d" % (sum(p == q for p, q in pairs), len(pairs))
            rec["inits"][init] = e
            print(name, init, e, flush=True)
        if name == "built" and ref is not None:
            exp = evr.golden_run(evr.rand_engine(1), cmds)  # fresh engine: golden_run leaves state behind
            with contextlib.redirect_stdout(io.StringIO()):
                n, bad = evr.compare(1, exp, ref)
            pairs = [(x["out"], y["out"]) for x, y in zip(exp, ref) if "out" in x and "out" in y]
            rec["iverilog_golden"] = {"tokens": n, "mismatched_tokens": bad, "out_equal": "%d/%d" % (sum(p == q for p, q in pairs), len(pairs))}
            print("iverilog vs golden", rec["iverilog_golden"], flush=True)
        res["runs"][name] = rec
        json.dump(res, open(a.out, "w"), indent=1)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
