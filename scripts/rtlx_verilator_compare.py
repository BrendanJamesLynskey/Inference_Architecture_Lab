#!/usr/bin/env python3
"""Run the token engine RTL under Verilator and compare with model/golden_engine.py (same comparison as engine_vs_rtl.py).

    python3 scripts/rtlx_verilator_compare.py [--cases 1,2] [--tokens 24] [--agent] [--init unique|0] [--seeds 1,2]
                                              [--tb-fix none|delay] [--rtl-dir DIR] [--build DIR] [--vcd]

Brief RTL-X. Builds tb/decoder/tb_engine_compare.sv with Verilator 5.020 (--binary --timing) and runs it once per
(case, seed). --init unique uses --x-initial unique with +verilator+rand+reset+2 and +verilator+seed+N; --init 0 builds with
--x-initial 0. --tb-fix delay rewrites the stimulus `<=` of the testbench's initial block to `<= #1` (Verilator runs a
non-blocking assignment in an initial block as a blocking one). Prints the per-run line RTLX_RESULT.
Run it inside a heavy slot and a systemd-run scope (see the brief); it does not take a slot itself.
"""
import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "model"))
import engine_vs_rtl as evr  # noqa: E402

VROOT = os.environ.get("VERILATOR_ROOT_DIR", os.path.expanduser("~/.local/opt/verilator-deb/root/usr/share/verilator"))
SCOPE = ["systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=5G", "nice", "-n", "15"]


def tb_source(fix):
    s = open(os.path.join(ROOT, "tb", "decoder", "tb_engine_compare.sv")).read()
    if fix == "delay":
        head, tail = s.split("initial begin", 1)
        s = head + "initial begin" + tail.replace(" <= ", " <= #1 ")
    return s


def build(a):
    os.makedirs(a.build, exist_ok=True)
    tb = os.path.join(a.build, "tb_engine_compare_vl.sv")
    open(tb, "w").write(tb_source(a.tb_fix))
    exe = os.path.join(a.build, "obj", "Vtb")
    env = dict(os.environ, VERILATOR_ROOT=VROOT, PATH=VROOT + "/bin:" + os.environ["PATH"])
    rtl = [os.path.join(a.rtl_dir, m + ".sv") for m in evr.RTL]
    cmd = SCOPE + ["verilator", "--binary", "--timing", "-j", "2", "-Wno-fatal", "-Wno-lint", "-Wno-style", "-Wno-BLKLOOPINIT",
                   "-Wno-INITIALDLY", "--x-initial", "unique" if a.init == "unique" else "0", "--x-assign", "unique" if a.init == "unique" else "0",
                   "--top-module", "tb_engine_compare", "--Mdir", os.path.join(a.build, "obj"), "-o", "Vtb"] + a.vflags.split() + rtl + [tb]
    if a.vcd:
        cmd.insert(len(SCOPE) + 1, "--trace-fst")
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    open(os.path.join(a.build, "build.log"), "w").write(r.stdout + r.stderr)
    if r.returncode:
        print(r.stderr[-3000:]); sys.exit(1)
    return exe


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default="1,2")
    ap.add_argument("--tokens", type=int, default=24)
    ap.add_argument("--agent", action="store_true")
    ap.add_argument("--init", default="unique", choices=["unique", "0"])
    ap.add_argument("--seeds", default="1,2")
    ap.add_argument("--tb-fix", default="delay", choices=["none", "delay"])
    ap.add_argument("--rtl-dir", default=os.path.join(ROOT, "rtl", "decoder"))
    ap.add_argument("--build", default=os.path.join(ROOT, "build", "rtlx"))
    ap.add_argument("--vflags", default="")
    ap.add_argument("--vcd", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    exe = build(a)
    env = dict(os.environ, VERILATOR_ROOT=VROOT)
    total = bad = 0
    for case in [int(c) for c in a.cases.split(",")]:
        eng = evr.make_engine(case, None)
        cmds = evr.make_commands(case, a.tokens, False, a.agent)
        exp = evr.golden_run(eng, cmds)
        d = os.path.join(a.build, "case%d" % case)
        os.makedirs(d, exist_ok=True)
        for name, img in zip(("w0", "w1", "wg"), evr.images(eng)):
            open(os.path.join(d, name + ".hex"), "w").write("\n".join("%04x" % (v & 0xFFFF) for v in img) + "\n")
        with open(os.path.join(d, "cmds.txt"), "w") as f:
            for c in cmds:
                f.write(c[0] if c[0] in ("R", "A") else ("S %08x" % c[1]) if c[0] == "S" else
                        ("M %d %08x" % c[1:]) if c[0] == "M" else ("P %d" % c[1]) if c[0] == "P" else "T %d %d %d" % c[1:])
                f.write("\n")
        seeds = a.seeds.split(",") if a.init == "unique" else ["-"]
        for sd in seeds:
            out = os.path.join(d, "dump_%s_%s.txt" % (a.init, sd))
            extra = ["+verilator+rand+reset+2", "+verilator+seed+" + sd] if a.init == "unique" else []
            r = subprocess.run(SCOPE + [exe, "+W0=%s/w0.hex" % d, "+W1=%s/w1.hex" % d, "+WG=%s/wg.hex" % d,
                                        "+CFILE=%s/cmds.txt" % d, "+OFILE=" + out] + extra, capture_output=True, text=True, env=env)
            open(out + ".log", "w").write(r.stdout + r.stderr)
            got = evr.parse(out) if os.path.exists(out) else []
            import io, contextlib
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                n, b = evr.compare(case, exp, got)
            if not a.quiet:
                print(buf.getvalue())
            outs = sum(1 for e, g in zip(exp, got) if not e.get("refused") and not g.get("timeout") and not g.get("refused") and e.get("out") == g.get("out"))
            nout = sum(1 for e in exp if not e.get("refused") and "out" in e)
            print("RTLX_RESULT case=%d init=%s seed=%s tb_fix=%s tokens=%d mismatched_tokens=%d output_token_matches=%d/%d"
                  % (case, a.init, sd, a.tb_fix, n, b, outs, nout))
            total += n; bad += b
    print("RTLX_TOTAL tokens=%d mismatches=%d" % (total, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
