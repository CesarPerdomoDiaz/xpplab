#!/usr/bin/env python3
"""Check the desktop app's features on this machine.

Each case starts the app with a model and command-window commands, takes a
screenshot and writes the command window to a log (--log). The case passes
when the app exits normally, the log has no "error:" line and holds what is
expected, the files the commands write exist, and the screenshot is as large
as the window in pixels. The same cases run on Windows, macOS and Linux, so
the result tables can be set side by side (docs/development/macos.md).

    python tests/parity.py --app build/app/xpplab.exe
    python3 tests/parity.py --app build/app/xpplab.app/Contents/MacOS/xpplab
    python3 tests/parity.py --app ... --all-examples   # also open every example

Each case opens a window for a few seconds. Only the standard library is
used; a C compiler (cc, gcc or clang) is needed for the user-library case.
"""
import argparse
import json
import math
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "engine" / "xppaut" / "ode"


def default_app():
    base = ROOT / "build" / "app"
    if sys.platform == "win32":
        return base / "xpplab.exe"
    if sys.platform == "darwin":
        return base / "xpplab.app" / "Contents" / "MacOS" / "xpplab"
    return base / "xpplab"


# ---- Checks on the files a case writes ------------------------------------

def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def csv_rows(min_rows, last_t=None):
    """A CSV export with at least min_rows numeric rows, all finite; with
    last_t, the first column of the last row equals it."""
    def check(path):
        lines = [l for l in path.read_text().splitlines() if l.strip()]
        rows = []
        for l in lines[1:]:
            try:
                rows.append([float(v) for v in l.split(",")])
            except ValueError:
                return "a row that is not numbers: %r" % l[:60]
        if len(rows) < min_rows:
            return "%d rows, expected at least %d" % (len(rows), min_rows)
        for r in rows:
            if any(v != v or v in (float("inf"), float("-inf")) for v in r):
                return "a value that is not finite"
        if last_t is not None and abs(rows[-1][0] - last_t) > 1e-6:
            return "ends at t = %g, expected %g" % (rows[-1][0], last_t)
        return None
    return check


def volterra_cosh(path):
    problem = csv_rows(129, 2)(path)
    if problem:
        return problem
    rows = [list(map(float, s.split(","))) for s in path.read_text().splitlines()[1:] if s.strip()]
    if len(rows) != 129 or any(len(row) != 2 or abs(row[0] - i/64) > 1e-7
                               for i, row in enumerate(rows)):
        return "unexpected Volterra output times"
    # x'=integral_0^t x(s) ds implies x''=x with x(0)=1 and x'(0)=0.
    # At h=1/64 the trapezoidal approximation to cosh(2) errs by 1.48e-4.
    if max(abs(x - math.cosh(t)) for t, x in rows) > 1.6e-4:
        return "Volterra solution differs from cosh(t)"


def volterra_prefix(path):
    problem = csv_rows(167, 8.3)(path)
    if problem:
        return problem
    if len([line for line in path.read_text().splitlines()[1:] if line.strip()]) != 167:
        return "expected only the 167 retained samples"


def svg_ok(path):
    text = path.read_text()
    if "<svg" not in text or "</svg>" not in text:
        return "not a complete SVG"
    if "<polyline" not in text and "<path" not in text:
        return "no curves in the SVG"
    return None


def gif_frames(at_least):
    """An animated GIF whose blocks parse to the end, with enough frames."""
    def check(path):
        b = path.read_bytes()
        if b[:6] not in (b"GIF89a", b"GIF87a"):
            return "not a GIF"
        i, frames = 13, 0
        if b[10] & 0x80:
            i += 3 * (2 << (b[10] & 7))
        while i < len(b) and b[i] != 0x3B:
            if b[i] == 0x21:            # an extension: its label, then blocks
                i += 2
            elif b[i] == 0x2C:          # an image
                frames += 1
                local = b[i + 9]
                i += 10 + (3 * (2 << (local & 7)) if local & 0x80 else 0) + 1
            else:
                return "a broken GIF at byte %d" % i
            while i < len(b) and b[i]:
                i += b[i] + 1
            i += 1
        if i >= len(b):
            return "a GIF without its end"
        if frames < at_least:
            return "%d frames, expected %d" % (frames, at_least)
        return None
    return check


def png_ok(path):
    size = png_size(path)
    if not size or size[0] < 100 or size[1] < 100:
        return "not a PNG of a figure"
    return None


# ---- Fixtures --------------------------------------------------------------

def find_cc():
    for cc in ("cc", "gcc", "clang"):
        if shutil.which(cc):
            return cc
    return None


def prepare(out):
    """Models copied out of the examples: under a path with spaces and
    accents, a user library to compile, a model to save."""
    fx = out / "fixtures"
    if fx.exists():
        shutil.rmtree(fx)
    odd = fx / "Mis modelos ñ"
    odd.mkdir(parents=True)
    shutil.copy(EXAMPLES / "lecar.ode", odd / "lecar copia.ode")
    shutil.copy(EXAMPLES / "lecar.ode", fx / "tosave.ode")
    (fx / "cosh.ode").write_text(
        "x'=int{x}\ninit x=1\n@ total=2,dt=.015625,meth=volterra\ndone\n", encoding="ascii")
    dll = fx / "dll"
    dll.mkdir()
    shutil.copy(EXAMPLES / "tstdll.ode", dll / "tstdll.ode")
    shutil.copy(EXAMPLES / "example.c", dll / "example.c")
    cc = find_cc()
    note = "no C compiler found"
    if cc:
        # example.c is old C (functions without a return type); clang 16
        # and later refuse that unless told which C it is.
        cmd = [cc, "-std=gnu89", "-shared", "-fPIC", "-o", "ex.so", "example.c"]
        if sys.platform == "darwin":
            cmd[2] = "-dynamiclib"
        r = subprocess.run(cmd, cwd=dll, capture_output=True, text=True)
        note = "compiled with %s" % " ".join(cmd) if r.returncode == 0 else \
            "compile failed: " + r.stderr.strip()[:300]
    return fx, note


# ---- The cases -------------------------------------------------------------
# model: a name in the examples, or a path; cmds: --cmd; then: --then (once
# the windows are drawn: figure exports); expect: regular expressions the
# log must contain; files: {name: checker} written into the output folder.
# {out} in a command is the output folder.

METHODS = ["rungekutta", "discrete", "euler", "modeuler", "adams", "gear",
           "volterra", "backeuler", "qualrk", "stiff", "cvode", "5dp", "83dp",
           "2rb", "ymp"]
# A discrete map has one row per step with dt=1.
MIN_ROWS = {"discrete": 25}


def app_examples(app):
    """The examples that come with the app: in the bundle on macOS, next to
    the program elsewhere."""
    if sys.platform == "darwin":
        return app.resolve().parents[1] / "Resources" / "examples"
    return app.resolve().parent / "examples"


def cases(fx, shipped):
    c = []

    # documents: the app's Documents folder is out/documents
    # (XPPLAB_DOCUMENTS); unchanged: files whose bytes must not change.
    def add(name, what, model, cmds=(), then=(), expect=(), files=None,
            frames=12, allow_errors=False, documents=False, unchanged=()):
        c.append(dict(name=name, what=what, model=str(model), cmds=list(cmds),
                      then=list(then), expect=list(expect), files=files or {},
                      frames=frames, allow_errors=allow_errors,
                      documents=documents, unchanged=[Path(u) for u in unchanged]))

    # Opening models and running them
    add("open_run", "open a model, run, export CSV", "lecar.ode",
        ["run", "export {out}/open_run.csv"],
        expect=[r"Loaded lecar\.ode: 2 variables, 12 parameters"],
        files={"open_run.csv": csv_rows(500, 30)})
    add("odd_path", "a model under a path with spaces and accents",
        fx / "Mis modelos ñ" / "lecar copia.ode",
        ["run", "export {out}/odd_path.csv"],
        expect=[r"Loaded lecar copia\.ode"], files={"odd_path.csv": csv_rows(500)})
    add("continue", "continue a run, start from its end", "lecar.ode",
        ["run", "continue 20", "export {out}/continue.csv", "ic last"],
        expect=[r"Initial values set to the end of the last run"],
        files={"continue.csv": csv_rows(500, 50)})
    add("set_get", "set, get, whos, sets, use", "lecar.ode",
        ["set iapp=0.3 total=40", "get iapp", "get total", "whos", "sets",
         "use hopf", "get iapp"],
        expect=[r"iapp = 0\.3\b", r"total = 40", r"Output columns", r"hopf",
                r"Applied set hopf"])
    add("new_model", "new model", "lecar.ode", ["new"])
    # Saving an example that comes with the app writes a copy in Documents
    # and leaves the app alone; the next time the copy gets a new name.
    copies = "documents/XPP Lab/"
    add("save_example", "save an example of the app: a copy in Documents",
        shipped / "lecar.ode", ["save", "save"], documents=True,
        expect=[r"your version of lecar\.ode is a copy in .*XPP Lab.lecar\.ode"],
        files={copies + "lecar.ode": lambda p: None if "params iapp" in p.read_text()
               else "not the model's text"},
        unchanged=[shipped / "lecar.ode"])
    add("save_example_again", "save it again: the earlier copy is kept",
        shipped / "lecar.ode", ["save"], documents=True,
        expect=[r"is a copy in .*XPP Lab.lecar 2\.ode"],
        files={copies + "lecar.ode": lambda p: None, copies + "lecar 2.ode": lambda p: None},
        unchanged=[shipped / "lecar.ode"])
    add("save_example_ani", "the copy of an example takes its animation along",
        shipped / "doubpend.ode", ["save"], documents=True,
        files={copies + "doubpend.ode": lambda p: None,
               copies + "doubpend.ani": lambda p: None},
        unchanged=[shipped / "doubpend.ode", shipped / "doubpend.ani"])
    add("save", "save a model, and a copy elsewhere", fx / "tosave.ode",
        ["save", "save {out}/saved_copy.ode"], expect=[r"Saved .*tosave\.ode"],
        files={"saved_copy.ode": lambda p: None if "params iapp" in p.read_text()
               else "not the model's text"})
    # XPPAUT sets dt=1 when the discrete method is chosen, so dt is set back
    # after each choice. Volterra has its own case, the last one.
    cmds = []
    for m in [m for m in METHODS if m not in ("volterra", "ymp")]:
        cmds += ["set meth=%s" % m, "set dt=0.05", "run", "export {out}/meth_%s.csv" % m]
    for i in range(0, len(cmds), 28):
        part = cmds[i:i + 28]
        names = [x.split("_", 1)[1][:-4] for x in part if x.startswith("export")]
        add("methods_%d" % (i // 28 + 1), "integrators: " + ", ".join(names),
            "lecar.ode", part,
            files={"meth_%s.csv" % n: csv_rows(MIN_ROWS.get(n, 500)) for n in names})
    # The original BOUND case is still covered exactly in symplectic_check.py.
    add("methods_ymp", "refuse the wrong drift on Morris-Lecar and recover",
        "lecar.ode", ["set meth=ymp", "set dt=0.05", "run", "set meth=rungekutta",
                      "run", "export {out}/recovered.csv"],
        expect=[r"error: ymp ignores the supplied position derivative"], allow_errors=True,
        files={"recovered.csv": csv_rows(601, 30)})
    add("methods_ymp_pairs", "symplectic integration of two position and velocity pairs",
        "henhei.ode", ["run", "export {out}/meth_ymp.csv"],
        files={"meth_ymp.csv": csv_rows(1201)})

    # Phase plane, equilibria, figures
    add("phase", "nullclines, direction field, equilibrium, figure export",
        "lecar.ode", ["nullclines", "dirfield", "eq", "show phase"],
        then=["export {out}/phase.svg phase", "export {out}/phase.png phase",
              "export {out}/time.svg time"],
        expect=[r"Equilibrium \(saddle\)", r"manifolds drawn"],
        files={"phase.svg": svg_ok, "phase.png": png_ok, "time.svg": svg_ok},
        frames=20)
    add("phase_export_blank", "a blank draft invalidates the previous phase plot",
        "lecar.ode", ["show phase"],
        then=["new blank", "export {out}/closed-phase.svg phase"],
        expect=[r"error: show the phase-plane first, then export it\."],
        allow_errors=True, documents=True)
    # A PNG is the figure as it is on the screen: the Time Series shares its
    # place with the Phase Plane, so it is brought forward first.
    add("time_png", "the time series as a PNG", "lecar.ode", ["run", "show time"],
        then=["export {out}/time.png time"], files={"time.png": png_ok}, frames=16)
    # The Kinescope: a picture of a figure, and a film of the Range
    add("kinescope_capture", "capture a figure, save it as a GIF", "lecar.ode",
        ["run", "show phase"],
        then=["kinescope capture phase", "kinescope save {out}/one.gif"],
        expect=[r"Saved .*one\.gif: 1 frame of"], files={"one.gif": gif_frames(1)},
        frames=16)
    add("kinescope_film", "film the Range: a GIF and PNG frames", "lecar.ode",
        ["nullclines", "show phase"],
        then=["range iapp 0 0.3 5 film phase", "kinescope save {out}/film.gif 200",
              "kinescope frames {out}/frame"],
        expect=[r"Filmed 5 runs over iapp: 5 frames", r"Saved .*film\.gif: 5 frames"],
        files={"film.gif": gif_frames(5), "frame_001.png": png_ok,
               "frame_005.png": png_ok}, frames=30)
    add("freeze_erase", "keep curves, erase", "lecar.ode",
        ["run", "freeze", "set iapp=0.2", "run", "erase"])

    # AUTO
    add("auto", "AUTO: steady states, periodic orbits, export", "lecar.ode",
        ["use hopf", "auto set parmax=0.6 nmax=220", "auto steady iapp",
         "auto from 2 periodic", "show auto"],
        then=["export {out}/auto.svg auto", "export {out}/auto.png auto"],
        expect=[r"HB #\d+", r"AUTO computed \d+ points", r"periodic orbit"],
        files={"auto.svg": svg_ok, "auto.png": png_ok}, frames=20)
    # No command shows the Two parameters tab, so its figure cannot be
    # exported from a script ("show the two-parameter first").
    add("auto_two", "AUTO: two-parameter curve of a Hopf point", "lecar.ode",
        ["use hopf", "auto set parmax=0.6 nmax=220", "auto steady iapp",
         "auto from 2 two", "show auto"],
        expect=[r"continuing from HB #2", r"AUTO computed \d+ points"], frames=20)
    add("auto_reset", "AUTO: extend and reset", "lecar.ode",
        ["use hopf", "auto set parmax=0.6 nmax=100", "auto steady iapp",
         "auto from 1 extend", "auto reset"],
        expect=[r"AUTO: diagram cleared"])

    # XPPAUT tools
    add("range", "Range: max/min over a parameter, Liapunov exponent", "lecar.ode",
        ["range iapp 0 0.5 20 V", "range iapp 0 0.5 6 lyap"],
        expect=[r"Range over iapp from 0 to 0\.5 in 20 runs",
                r"Range over iapp from 0 to 0\.5 in 6 runs"])
    add("bvp", "boundary-value problem", "dumbbvp.ode", ["bvp"],
        expect=[r"Solved the boundary-value problem"])
    add("view3d", "3D view, spin", "lorenz.ode",
        ["view3d x y z", "view3d angles 30 60", "view3d spin 45"])
    add("animator", "Animator", "doubpend.ode",
        ["ani doubpend.ani", "ani play"], expect=[r"Loaded the animation"], frames=30)
    add("array", "array plot", "amari.ode", ["show array"])

    # Analysis (XPPAUT's stocHastic and Averaging menus)
    add("analysis", "spectrum, Fourier, histograms, correlation, mean",
        "lecar.ode",
        ["set iapp=0.1 total=400", "run", "spectrum V 256", "fourier V",
         "power V", "hist V 30", "hist2d V W 20", "xcorr V W 50", "xcorr V",
         "mean V", "show analysis"],
        expect=[r"of V", r"mean"])
    add("prc", "phase response curve", "lecar.ode",
        ["set iapp=0.1", "prc 200", "show analysis"], expect=[r"over one period"])
    add("hfun", "H function for weak coupling", "lecar.ode",
        ["set iapp=0.1", "hfun V'-V; 0", "show analysis"], expect=[r"over one period"])
    add("linearize", "linearise: A, B, eigenvalues, controllability", "lecar.ode",
        ["linearize at eq inputs iapp gca", "show analysis",
         "export {out}/lin.csv analysis"],
        expect=[r"Linearised at the equilibrium", r"rank 2 of 2 \(controllable\)"],
        files={"lin.csv": lambda p: None if p.read_text().startswith(
            "state,at,A_V,A_W,B_iapp,B_gca,eig_re,eig_im,rank,residual")
            else "not the linearisation's columns"})

    # Keep both the shipped, bounded trajectory and a complete analytic run.
    # The model runs once on load and again on request. Only its exact
    # diagnostic is allowed, and all 167 retained samples must be exported.
    bound = r"error: Integration incomplete at t=8\.35: X out of bounds \(167 retained points\)"
    add("type_volterra", "Volterra bound and retained prefix", "gausvolt.ode",
        ["run", "export {out}/type_volterra.csv"], expect=[bound], allow_errors=bound,
        files={"type_volterra.csv": volterra_prefix})
    add("type_volterra_cosh", "complete Volterra integral with exact cosh solution",
        fx / "cosh.ode", ["run", "export {out}/type_volterra_cosh.csv"],
        files={"type_volterra_cosh.csv": volterra_cosh})

    # Model types
    for name, model, what in [
            ("dde", "delay.ode", "delay equation"),
            ("map", "cobweb2.ode", "map (discrete)"),
            ("sde", "fhn_noise.ode", "stochastic (wiener)"),
            ("dae", "dae_ex1.ode", "differential-algebraic"),
            ("table", "amari.ode", "tables from files"),
            ("markov", "kepler.ode", "Markov chain"),
            ("global", "iaf.ode", "global flags (integrate-and-fire)")]:
        add("type_" + name, what, model, ["run", "export {out}/type_%s.csv" % name],
            files={"type_%s.csv" % name: csv_rows(5)})

    # A library the user compiled (XPPAUT's export statement)
    add("user_library", "export: a function from a compiled library",
        fx / "dll" / "tstdll.ode",
        ["run", "export {out}/user_library.csv"],
        files={"user_library.csv": csv_rows(10)})

    # Windows, help, look
    add("windows", "show and hide every window, layouts, dark theme",
        "lecar.ode",
        ["show time", "show phase", "show auto", "show editor", "show data",
         "show analysis", "show 3d", "show animator", "show help",
         "show console", "show workspace", "show models", "hide help",
         "layout side", "layout tabs", "layout side", "theme dark"])
    add("help", "every manual page", "lecar.ode",
        ["help " + t for t in ("tutorial", "auto", "analysis", "odefile",
                               "numerics", "commands", "xppaut", "tools",
                               "about")] + ["show help"])
    # Last: on a model without integrals it crashed XPPAUT 8.0 (fixed in
    # volterra2.c), and after a crash macOS's report dialog slows the next
    # windows down for a minute.
    add("meth_volterra", "Volterra integrator on a model without integrals",
        "lecar.ode", ["set meth=volterra", "run", "export {out}/meth_volterra.csv"],
        files={"meth_volterra.csv": csv_rows(500)})
    return c


# ---- Running ---------------------------------------------------------------

LINE = re.compile(r"window (\d+)x(\d+) \((\d+)x(\d+) pixels\), display scale "
                  r"([\d.]+), pixel density ([\d.]+), interface scale ([\d.]+), "
                  r"renderer (\S+)")


def run_case(app, out, case, timeout):
    name = case["name"]
    shot, log = out / (name + ".png"), out / (name + ".log")
    for p in [shot, log] + [out / f for f in case["files"]]:
        if p.exists() and not case["documents"]:
            p.unlink()
    # A file rewritten with the same text has still been written: compare
    # the time it was last written too.
    def state(u):
        return u.read_bytes(), u.stat().st_mtime_ns
    before = {u: state(u) for u in case["unchanged"] if u.exists()}
    env = dict(os.environ)
    if case["documents"]:
        env["XPPLAB_DOCUMENTS"] = str(out / "documents")
    model = case["model"]
    if not os.path.isabs(model):
        model = str(EXAMPLES / model)
    args = [str(app), model]
    for cmd in case["cmds"]:
        args += ["--cmd", cmd.replace("{out}", out.as_posix())]
    for cmd in case["then"]:
        args += ["--then", cmd.replace("{out}", out.as_posix())]
    args += ["--screenshot", str(shot), "--frames", str(case["frames"]), "--log", str(log)]
    t0 = time.time()
    problems, info = [], {}
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                           errors="replace", env=env)
        code, err = r.returncode, r.stderr
    except subprocess.TimeoutExpired as e:
        code, err = "timeout", (e.stderr or b"").decode(errors="replace") \
            if isinstance(e.stderr, bytes) else (e.stderr or "")
        problems.append("did not exit within %d s" % timeout)
    dt = time.time() - t0
    if code not in (0, "timeout"):
        problems.append("exit code %s" % code)
    for u in case["unchanged"]:
        if not u.exists() or state(u) != before.get(u):
            problems.append("%s was written" % u.name)
    m = LINE.search(err or "")
    if m:
        info["window"] = "%sx%s" % m.group(1, 2)
        info["pixels"] = "%sx%s" % m.group(3, 4)
        info["scale"] = "display %s, density %s, interface %s, %s" % m.group(5, 6, 7, 8)
    if shot.exists():
        size = png_size(shot)
        info["screenshot"] = "%dx%d" % size if size else "?"
        if m and size and "%dx%d" % size != info["pixels"]:
            problems.append("screenshot %dx%d, window %s pixels" % (size + (info["pixels"],)))
    else:
        problems.append("no screenshot")
        e = Path(str(shot) + ".err")
        if e.exists():
            problems.append(e.read_text().strip())
    text = log.read_text(errors="replace") if log.exists() else ""
    if not log.exists():
        problems.append("no log")
    errors = [l for l in text.splitlines() if l.lstrip().startswith(("error:", "AUTO: error"))]
    if isinstance(case["allow_errors"], str):
        problems += [line for line in errors if not re.fullmatch(case["allow_errors"], line.strip())][:3]
    elif errors and not case["allow_errors"]:
        problems += errors[:3]
    for pat in case["expect"]:
        if not re.search(pat, text):
            problems.append("log lacks /%s/" % pat)
    for f, check in case["files"].items():
        p = out / f
        if not p.exists() or p.stat().st_size == 0:
            problems.append("no %s" % f)
        else:
            why = check(p)
            if why:
                problems.append("%s: %s" % (f, why))
    warnings = [l.strip() for l in text.splitlines() if l.lstrip().startswith(("warning:", "note:"))]
    return dict(name=name, what=case["what"], ok=not problems, problems=problems,
                warnings=warnings, seconds=round(dt, 1), **info)


def all_examples(app, out, timeout):
    """Open, run and show in 3D every example, one app run each, and sort
    them into loaded, not loaded (the log says why) and crashed."""
    models = sorted(p.name for p in EXAMPLES.glob("*.ode"))
    d = out / "examples"
    if d.exists():
        shutil.rmtree(d)
    d.mkdir()
    loaded, refused, crashed = [], {}, {}
    t0 = time.time()
    for i, m in enumerate(models):
        log, shot = d / ("%03d.log" % i), d / ("%03d.png" % i)
        args = [str(app), str(EXAMPLES / m), "--cmd", "run", "--cmd", "show 3d",
                "--screenshot", str(shot), "--frames", "4", "--size", "640x400",
                "--log", str(log)]
        try:
            code = subprocess.run(args, capture_output=True, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            code = "timeout"
        text = log.read_text(errors="replace") if log.exists() else ""
        if code != 0:
            crashed[m] = "exit code %s" % code
        elif re.search(r"^Loaded ", text, re.M):
            loaded.append(m)
        else:
            refused[m] = next((l for l in text.splitlines() if l.startswith("error:")), "?")
        if shot.exists():
            shot.unlink()
    dt = time.time() - t0
    problems = ["crashed: %s (%s)" % (m, why) for m, why in crashed.items()]
    return dict(name="all_examples", what="open, run and show in 3D every example",
                ok=not crashed, loaded=len(loaded), total=len(models),
                not_loaded=refused, crashed=crashed, seconds=round(dt, 1),
                problems=problems, warnings=[])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--app", type=Path, default=default_app())
    ap.add_argument("--out", type=Path, default=ROOT / "parity-out")
    ap.add_argument("--only", nargs="*", help="run only these cases")
    ap.add_argument("--all-examples", action="store_true")
    ap.add_argument("--timeout", type=int, default=120)
    a = ap.parse_args()
    if not a.app.exists():
        sys.exit("no app at %s; build it or pass --app" % a.app)
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    fx, cc_note = prepare(out)
    results = []
    docs = out / "documents"
    if docs.exists():
        shutil.rmtree(docs)
    for case in cases(fx, app_examples(a.app)):
        if a.only and case["name"] not in a.only:
            continue
        r = run_case(a.app.resolve(), out, case, a.timeout)
        results.append(r)
        print("%-4s %-16s %5.1fs  %s" % ("ok" if r["ok"] else "FAIL", r["name"],
                                         r["seconds"], "; ".join(r["problems"])[:200]),
              flush=True)
    if a.all_examples:
        r = all_examples(a.app.resolve(), out, a.timeout)
        results.append(r)
        print("%-4s %-16s %5.1fs  %d of %d loaded, %d refused, %d crashed" % (
              "ok" if r["ok"] else "FAIL", r["name"], r["seconds"], r["loaded"],
              r["total"], len(r["not_loaded"]), len(r["crashed"])), flush=True)
    summary = dict(system=platform.platform(), machine=platform.machine(),
                   app=str(a.app), compiler=cc_note,
                   passed=sum(r["ok"] for r in results), total=len(results),
                   results=results)
    (out / "parity.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    print("%d of %d cases passed; details in %s" % (summary["passed"], summary["total"],
                                                    out / "parity.json"))
    return 0 if summary["passed"] == summary["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
