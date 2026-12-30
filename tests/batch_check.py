"""The batch command-line tool, xpplab-batch.

usage: batch_check.py xpplab-batch xppaut-headless examples-folder

Without commands it is XPPAUT's -silent: its output.dat must hold the same
numbers as unmodified XPPAUT's batch mode, token for token. With commands it
runs the app's command language: a file of commands with a Range, AUTO and
exports must succeed; a failing command stops it with exit status 1.
"""
import csv
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

batch, headless, examples = sys.argv[1], sys.argv[2], Path(sys.argv[3])
failures = []


def check(ok, what):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        failures.append(what)


def run(args, cwd):
    return subprocess.run([batch, *args], cwd=cwd, capture_output=True, text=True,
                          timeout=300, stdin=subprocess.DEVNULL)


def tokens(path):
    return [line.split() for line in Path(path).read_text().splitlines() if line.strip()]


with tempfile.TemporaryDirectory() as t:
    tmp = Path(t)
    hopf_model = Path(__file__).resolve().parents[1] / "examples/studies/hopf-criticality/bautin.ode"
    inspected = run([str(hopf_model), "-c", "auto steady a", "-c", "auto criticality 2"], tmp)
    match = re.search(r"HB 2 supercritical, omega=([^,]+), l1=([^,]+),", inspected.stdout)
    check(inspected.returncode == 0 and match and abs(float(match[1])-2) < 1e-6
          and abs(float(match[2])+1) < 3e-6,
          "batch inspects the bifurcation at the AUTO label")
    # Exercise the real editor through the command layer. The failed
    # preflights must not replace either file, reset the parameter, discard
    # the current solution or prevent Undo from repairing the draft.
    editor = Path(shutil.copy(Path(__file__).parent.resolve() / "models/logistic-builder.ode", tmp))
    original = editor.read_bytes()
    protected = tmp / "protected.ode"
    protected.write_bytes(b"# keep this file\nz'=-z\ndone\n")
    saved_before = protected.read_bytes()
    attempts = ["set rate=1.5", "run", "export original.csv", "builder expression 4 rate*x + missing",
                "builder check", "save", "save protected.ode", "get rate", "export after.csv",
                "builder write diagnose.ode", "builder undo", "builder check c",
                "get rate", "export after-undo.csv", "script recovered-editor.py"]
    repaired = run([editor.name, "--keep-going",
                    *[arg for command in attempts for arg in ("-c", command)]], tmp)
    check(repaired.returncode == 1 and
          repaired.stdout.count("error: draft rejected near line 4:") == 3 and
          "RATE*X+MISSING" in repaired.stdout.upper() and "^" in repaired.stdout and
          repaired.stdout.count("rate = 1.5") == 2 and
          "XPPAUT loaded the draft: 1 variable, 2 parameters." in repaired.stdout and
          editor.read_bytes() == original and protected.read_bytes() == saved_before and
          "missing" in (tmp / "diagnose.ode").read_text().lower() and
          (tmp / "original.csv").read_bytes() == (tmp / "after.csv").read_bytes()
          == (tmp / "after-undo.csv").read_bytes() and
          not list(tmp.glob("xpplab_draft_*.ode")),
          "failed Check, Save and Save As keep files, live settings, Undo and trajectory")
    blocked_copy = run([editor.name, "--keep-going", "-c", "builder expression 4 missing",
                        "-c", "builder write ./" + editor.name,
                        "-c", "builder write scratch.ode", "-c", "get rate"], tmp)
    check(blocked_copy.returncode == 1 and "separate file" in blocked_copy.stdout
          and "rate = 0.5" in blocked_copy.stdout and editor.read_bytes() == original
          and "missing" in (tmp / "scratch.ode").read_text().lower()
          and not list(tmp.glob("xpplab_draft_*.ode")),
          "a raw draft copy can save a mistake without overwriting the open model")
    sub = tmp / "saving"
    sub.mkdir()
    second = run([editor.name, "-c", "builder par rate 2", "-c", "builder check",
                  "-c", "save saving/growth.ode", "-c", "get rate",
                  "-c", "export changed.csv", "-c", "script checked.py"], tmp)
    check(second.returncode == 0 and second.stdout.count("Reloaded growth.ode.") == 1 and
          "rate = 2" in second.stdout and editor.read_bytes() == original and
          (sub / "growth.ode").read_bytes() != original and
          (sub / "changed.csv").read_bytes() != (tmp / "original.csv").read_bytes() and
          "draft_info = b.check(" in (sub / "checked.py").read_text(encoding="utf-8") and
          not list(sub.glob("xpplab_draft_*.ode")),
          "Save As adopts the checked draft, working folder and script exactly once")
    historic = tmp / "historia á"
    historic.mkdir()
    model = Path(shutil.copy(editor, historic / "working.ode"))
    revisions = ["export first.csv", "builder par rate 1.25", "save", "export second.csv",
                 "builder par rate 2", "save", "export third.csv"]
    history = run([model.name, *[x for c in revisions for x in ("-c", c)],
                   "--script", "history.py"], historic)
    replay = (historic / "history.py").read_text(encoding="utf-8")
    compile(replay, "history.py", "exec")
    check(history.returncode == 0 and replay.count("m = xs.Model.from_snapshot(") == 3
          and "m = xs.load(" not in replay and replay.count("historia á") == 6
          and model.read_bytes() == original.replace(b".5,", b"2,")
          and len({(historic / name).read_bytes() for name in
                   ("first.csv", "second.csv", "third.csv")}) == 3,
          "each in-place save keeps the earlier source and UTF-8 paths in the script")
    editor.chmod(0o600)
    applied = run([editor.name, "-c", "builder par rate 1.25", "-c", "save", "-c", "get rate"], tmp)
    check(applied.returncode == 0 and "rate = 1.25" in applied.stdout and
          editor.read_bytes() != original and (sys.platform == "win32" or editor.stat().st_mode & 0o777 == 0o600),
          "an in-place save updates the equations and retains private Unix permissions")
    on_disk = editor.read_bytes()
    editor.chmod(0o400)
    try:
        blocked = run([editor.name, "--keep-going", "-c", "builder par rate 3", "-c",
                       "builder check", "-c", "save", "-c", "get rate"], tmp)
        check(blocked.returncode == 1 and "cannot write" in blocked.stdout and
              "rate = 1.25" in blocked.stdout and editor.read_bytes() == on_disk,
              "an unwritable target does not get replaced or invalidate the current model")
    finally:
        editor.chmod(0o600)
    external = run([editor.name, "--keep-going", "-c", "builder par rate 2",
                    "-c", "script " + editor.name, "-c", "save", "-c", "get rate"], tmp)
    check(external.returncode == 1 and "source changed on disk" in external.stdout and
          "rate = 1.25" in external.stdout and b"import xpplab" in editor.read_bytes(),
          "a changed disk version is preserved and the current model stays live")
    # Explicit #include is resolved relative to the *proposed* target.
    # An unused missing include can otherwise go unnoticed by XPPAUT.
    include = tmp / "with-include.ode"
    inc_text = b"# model\n#include r.inc\nx'=-x\ninit x=1\n@ total=1\ndone\n"
    include.write_bytes(inc_text)
    (tmp / "r.inc").write_bytes(b"par gain=1\n#done\n")
    missing = run([include.name, "--keep-going", "-c", "builder check",
                   "-c", "save saving/absent.ode", "-c", "get gain"], tmp)
    check(missing.returncode == 1 and "Cant open include file <r.inc>" in missing.stdout and
          "gain = 1" in missing.stdout and not (sub / "absent.ode").exists() and
          include.read_bytes() == inc_text, "missing dependency in the new folder prevents saving")
    (sub / "r.inc").write_bytes(b"par gain=2\n#done\n")
    moved = run([include.name, "-c", "save saving/moved.ode", "-c", "get gain"], tmp)
    check(moved.returncode == 0 and "gain = 2" in moved.stdout and
          (sub / "moved.ode").read_bytes() == inc_text and not list(sub.glob("xpplab_draft*")),
          "a valid new folder uses its own companion file")
    rotation = Path(shutil.copy(Path(__file__).parent.resolve() / "models/rotating_equilibrium.ode", tmp))
    from saddle_check import verify_shots
    for discrete in (False, True):
        sample = "flip_saddle.ode" if discrete else "tilted_saddle.ode"
        saddle = Path(shutil.copy(Path(__file__).parent.resolve() / "models" / sample, tmp))
        table = sample + ".csv"
        attempt = ["eq"] + (["shoot stable", "shoot both"] if discrete else [])
        attempt += ["shoot eps .125 " + ("unstable" if discrete else "both"),
                    f"export {table} many"]
        branch = run([saddle.name, "--keep-going",
                      *[word for command in attempt for word in ("-c", command)],
                      "--script", sample + ".py"], tmp)
        check(branch.returncode == int(discrete) and
              branch.stdout.count("error: stable shooting requires an inverse map") == 2*discrete
              and (tmp / (sample + ".py")).read_text().count("m.shoot(") == 1,
              f"{sample} records only the physically available directions")
        verify_shots(tmp / table, discrete)
    rejected = run([str(rotation), "--keep-going", "-c", "set a=0", "-c", "shoot",
                    "-c", "shoot eps nan", "-c", "shoot time -1", "-c", "run",
                    "--script", "no-shots.py"], tmp)
    check(rejected.returncode == 1 and
          "shooting requires resolved stability and separated eigenvalues" in rejected.stdout and
          "shoot eps requires a finite positive number" in rejected.stdout and
          "shoot time requires a finite nonnegative number" in rejected.stdout and
          "m.shoot(" not in (tmp / "no-shots.py").read_text() and
          "Integrated " in rejected.stdout,
          "uncertain directions and invalid offsets are refused before changing the run")
    checked_range = run([str(rotation), "-c", "range a -0.1 0.1 3 eq x", "-c", "range inspect 2",
                         "-c", "export raw-rows.csv range", "-c", "get a",
                         "-c", "export with-checks.csv range-evidence",
                         "-c", "script checked-rows.py"], tmp)
    check(checked_range.returncode == 0 and
          "1 stable, 1 unstable, 1 unresolved, none found at 0" in checked_range.stdout and
          "Range row 2, a=0: unresolved." in checked_range.stdout and
          "too close to the stability boundary" in checked_range.stdout,
          "a centre is unresolved even though its raw unstable count is zero")
    if checked_range.returncode == 0:
        with (tmp / "raw-rows.csv").open() as stream:
            raw = list(csv.reader(stream))
        with (tmp / "with-checks.csv").open() as stream:
            full = list(csv.reader(stream))
        header = full[0]
        check(raw[0] == ["a", "X", "Y", "unstable", "stable"] and
              len(full) == 4 and [row[:5] for row in full] == raw and
              float(full[2][header.index("eq_flags")]) == 16 and
              math.isnan(float(full[2][header.index("eq_unstable")])) and
              float(full[2][header.index("eq_margin")]) == 0,
              "original columns retained and checked count unavailable at the boundary")
        script = (tmp / "checked-rows.py").read_text(encoding="utf-8")
        check("checked=True" in script and "eq_sweep.raw.to_csv(" in script and
              "eq_sweep.to_csv(" in script and "eq_sweep.status[1]" in script,
              "range inspection and both exports replay from one calculation")
    for command, message in (("range inspect 4", "choose an equilibrium range row"),
                             ("range a .1 .2 3 x 0 1 4 eq", "varies one parameter"),
                             ("range a broken 1 3 eq", "finite numbers"),
                             ("range a 0 1 2.5 eq", "whole numbers"),
                             ("range a 0 1 nan eq", "whole numbers"),
                             ("range a -1e308 1e308 3 eq", "remain finite"),
                             ("range a 0 1 65536 x 0 1 65536 Y", "too many trials"),
                             ("range a 0 1 3 a 1 2 3 Y", "two different range axes"),
                             ("export no.svg range-evidence", ".csv or .mat")):
        bad_request = run([str(rotation), "-c", "range a -0.1 0.1 3 eq x", "-c", command], tmp)
        check(bad_request.returncode != 0 and message in bad_request.stdout + bad_request.stderr,
              f"refused invalid equilibrium request {command}")
    bounded = Path(shutil.copy(Path(__file__).parent.resolve() / "models/bounded_sweep.ode", tmp))
    inspected = run([str(bounded), "--keep-going",
                     "-c", "range k 2 1 3 x 1 0 2 X", "-c", "range inspect 1",
                     "-c", "range inspect 5", "-c", "range x 0 1 2 x 0 1 2 X",
                     "-c", "range inspect 5", "-c", "export descending.csv range",
                     "-c", "range k 1 2 2 x 0 4 3 X", "-c", "range inspect 3",
                     "-c", "range inspect 4", "-c", "range inspect 5", "-c", "range inspect 6",
                     "-c", "export measured.csv range", "-c", "script measured.py"], tmp)
    log = inspected.stdout.replace("\r\n", "\n")
    check(inspected.returncode == 1 and "choose two different range axes" in log
          and "Range row 1, k=2, X=1: measured.\n  X max=5 min=3" in log
          and log.count("Range row 5, k=1.5, X=0: measured.\n  X max=3 min=1.5") == 2,
          "a rejected replacement preserves the previous descending grid and variable")
    check("Range row 3, k=1, X=2: measured.\n  X max=4 min=3" in log
          and "Range row 4, k=2, X=2: failed." in log
          and "Range row 5, k=1, X=4: not run." in log
          and "Range row 6, k=2, X=4: not run." in log,
          "the stopped trial and unvisited tail are separate from accepted measurements")
    for filename, rows in (("descending.csv", [[k, x, x + 2*k, x + k] for x in (1, 0)
                                                 for k in (2, 1.5, 1)]),
                           ("measured.csv", [[1, 0, 2, 1], [2, 0, 4, 2], [1, 2, 4, 3]])):
        with (tmp / filename).open() as stream:
            header, *data = csv.reader(stream)
        check(header == ["k", "X", "X_max", "X_min"]
              and [list(map(float, r)) for r in data] == rows,
              f"{filename} preserves the original axis order and analytical extrema")
    script = (tmp / "measured.py").read_text(encoding="utf-8")
    check("sweep[1, 1]" in script and "len(stopped.measurements) != 3" in script
          and "print('failed', sweep_stop)" in script and "Range row 6 not run" in script,
          "the session replays the measured, failed and unvisited trials")
    line = run([str(bounded), "-c", "range k 1 2 3 x 1 0 X", "-c", "range inspect 2",
                "-c", "range k 1 1 3 X", "-c", "range inspect 3", "-c", "show range"], tmp)
    check(line.returncode == 0 and "Range row 2, k=1.5, X=0.5: measured." in line.stdout
          and "Range row 3, k=1: measured." in line.stdout,
          "linked axes and repeated trials can be inspected individually")
    hidden = run([str(bounded), "-c", "range k 1 2 2 X", "-c", "range k 1 2 2",
                  "-c", "range inspect 1"], tmp)
    check(hidden.returncode == 1 and "compute a measured range" in hidden.stdout,
          "kept trajectories do not expose a stale result from a previous measurement")
    controls = shutil.copy(Path(__file__).parent.resolve() / "models/solver_names.ode", tmp)
    separate = ["set dt=3", "set option meth=euler dt=.0625 nout=1 maxstor=64",
                "get dt", "get option dt", "get meth", "get option meth",
                "get nout", "get option nout", "run", "export control.csv"]
    result = run([str(controls), *[x for c in separate for x in ("-c", c)],
                  "--script", "settings.py"], tmp)
    rows = list(csv.DictReader((tmp / "control.csv").read_text().splitlines()))
    script = (tmp / "settings.py").read_text(encoding="utf-8")
    check(result.returncode == 0 and
          {"dt = 3", "dt = 0.0625", "meth = 0.4", "meth = euler", "nout = 0.125",
           "nout = 1"} <= set(result.stdout.splitlines()) and
          'm.set_options(meth="euler")' in script and 'm.parameters["dt"] = 3.0' in script and
          len(rows) == 17 and all([float(r[k]) for k in ("T", "X", "TWICE")] ==
                                  [j/16, 3*j/16, 6*j/16] for j, r in enumerate(rows)),
          "solve, inspect and replay parameters and settings with shared names")
    invalid = run([str(controls), "--keep-going", "-c", "set option X=1", "-c", "get X",
                   "-c", "set option nout=.5", "-c", "get option nout"], tmp)
    check(invalid.returncode != 0 and "unknown numerical option X" in invalid.stdout
          and "X = 0" in invalid.stdout and "NOUT must be a positive" in invalid.stdout
          and "nout = 2" in invalid.stdout, "invalid options leave the model and stride intact")
    labels = Path(shutil.copy(Path(__file__).parent.resolve() / "models/column_names.ode", tmp))
    named = run([str(labels), "-c", "range eq_flags .2 .4 3 eq stable",
                 "-c", "export labels.csv range-evidence", "-c", "locus par re1 .5 .7 3",
                 "-c", "export spectrum.csv locus"], tmp)
    check(named.returncode == 0, "models may use the same names as computed fields")
    if named.returncode == 0:
        with (tmp / "labels.csv").open() as stream:
            fields, *values = csv.reader(stream)
        check(len(fields) == len({s.lower() for s in fields}) == 25 and
              fields[:6] == ["eq_flags", "STABLE", "IM1", "unstable",
                             "xpplab_result_stable", "xpplab_result_eq_flags"] and
              all(math.isclose(float(row[0]), p) and float(row[4]) == 2 and
                  float(row[5]) == 64 for p, row in zip([.2, .3, .4], values)) and
              len(values) == 3, "desktop parameter, state, count and cluster flag are distinct")
        with (tmp / "spectrum.csv").open() as stream:
            fields, *values = csv.reader(stream)
        check(fields == ["re1", "STABLE", "IM1", "xpplab_result_re1",
                         "xpplab_result_im1", "re2", "im2"] and
              len(values) == 3 and math.isclose(float(values[-1][0]), .7),
              "desktop parameter locus retains all model and spectrum labels")

    # Reproduce the two-parameter investigation without writing beside the original.
    rates = "wilson_cowan.ode"
    shutil.copy(Path(__file__).resolve().parents[1] / "examples/classics" / rates, tmp)
    neutral = run([rates, "-c", "set drive=0 bias=0 u=.25 v=.25", "-c", "eq",
                   "-c", "eq inspect", "-c", "set drive=.08", "-c", "eq inspect 1"], tmp)
    check(neutral.returncode == 0 and "Equilibrium (unresolved)" in neutral.stdout
          and "too close to the stability boundary" in neutral.stdout
          and "at earlier parameter values" in neutral.stdout,
          "neutral fixed point retains its spectrum and earlier parameter setting")
    bad_index = run([rates, "-c", "eq inspect 1"], tmp)
    check(bad_index.returncode != 0 and "run eq first" in bad_index.stdout + bad_index.stderr,
          "inspection needs an existing equilibrium")
    commands = ["set drive=-0.08", "auto set epsu=1e-9 epsl=1e-9 epss=1e-9 npr=500",
                "auto steady drive", "auto set ds=-0.02 dsmax=0.08 nmax=160 parmin=-1.05 parmax=1",
                "auto from 2 two bias", "auto doublezero 4"]
    commands.extend(["export bt.svg auto2", "figure from auto2", "export branch.csv auto-evidence"])
    estimate = run([rates, *[x for c in commands for x in ("-c", c)], "--script", "bt.py"], tmp)
    candidate = (tmp / "bt.py").read_text(encoding="utf-8")
    compile(candidate, "bt.py", "exec")
    check("BT candidate (local estimate)" in (tmp / "bt.svg").read_text(encoding="utf-8")
          and 'fig[0].line([estimate.parameters["drive"]]' in candidate
          and "ax.scatter([estimate.parameters" in candidate, "the double zero is a separate estimate in figures")
    got = re.search(r"BT candidate, drive=([^,]+), bias=(\S+)", estimate.stdout, re.IGNORECASE)
    check(estimate.returncode == 0 and got and "AUTO termination: step_limit" in estimate.stdout
          and abs(float(got[1]) + .82725352276) < 1e-8
          and abs(float(got[2]) + .79908504559) < 1e-8
          and "estimate = m.auto.double_zero(4)" in (tmp / "bt.py").read_text(encoding="utf-8"),
          "double-zero refinement uses both settings and leaves the branch termination intact")
    sheared = shutil.copy(Path(__file__).resolve().parents[1] /
                          "examples/studies/sheared-floquet/sheared.ode", tmp)
    audit = ["set sense=-.03", "auto set ds=.013 dsmax=.013 iads=0 nmax=17 npr=6",
             "auto set epsu=1e-9 epsl=1e-9 epss=1e-9 itmx=20 itnw=12", "auto steady a",
             "auto crossing", "export original.csv auto-evidence", "auto crossing 8",
             "export local.svg auto", "figure from auto", "export checked.csv auto-evidence",
             "auto crossing 0", "auto crossing 7", "auto crossing 8x", "auto crossing 8 extra",
             "set sense=0", "auto steady a", "auto crossing 25", "export two.csv auto-evidence",
             "auto crossing 8", "export original.svg auto"]
    probe = run([str(sheared), "--keep-going", *[x for c in audit for x in ("-c", c)],
                 "--script", "crossing.py"], tmp)
    code = (tmp / "crossing.py").read_text(encoding="utf-8")
    compile(code, "crossing.py", "exec")
    found = re.findall(r"Linear crossing at a=([^,]+), angular frequency=([^,]+)", probe.stdout)
    check(probe.returncode != 0 and "no HB label" in probe.stdout and len(found) == 2
          and all(abs(float(p)) < 1e-10 and abs(float(w)-1) < 1e-10 for p, w in found)
          and "Other modes: 2 unstable" in probe.stdout
          and "another mode is too close" in probe.stdout
          and probe.stdout.count("auto crossing needs one ending row") == 3
          and "no oscillatory crossing interval ends at row 7" in probe.stdout,
          "distinguish an unlabelled crossing, a neutral companion pair and an invalid row")
    check(code.count("crossing = m.auto.refine_hopf(m.auto.diagram[7])") == 2
          and ".refine_hopf(m.auto.diagram[24])" not in code
          and "brackets = m.auto.diagram.hopf_brackets()" in code
          and "fig[0].line([crossing.value]" in code and "ax.scatter([crossing.value]" in code
          and "Linear crossing (local estimate)" in (tmp / "local.svg").read_text(encoding="utf-8")
          and (tmp / "original.csv").read_bytes() == (tmp / "checked.csv").read_bytes()
          and len((tmp / "two.csv").read_text().splitlines()) == 35,
          "the linear check overlays a diagnostic on the plot without appending data or labels")
    vdp = shutil.copy(Path(__file__).resolve().parents[1] / "examples/classics/vanderpol.ode", tmp)
    orbit = ["set x=2.00862 y=0 mu=1", "set option t0=0 trans=0 total=6.663296 dt=.01301425 nout=1",
             "auto set ds=.02 dsmax=.02 parmin=.5 parmax=3 nmax=10 npr=3",
             "auto set ntst=64 ncol=4 epsl=1e-9 epsu=1e-9 epss=1e-9 itnw=12 itmx=20",
             "auto cycle mu", "export orbit.csv auto-evidence",
             "set option t0=.5", "auto cycle mu", "set option t0=0 total=3.331648",
             "auto cycle mu", "set x=0 y=0", "auto cycle mu",
             "export kept.csv auto-evidence", "set x=2.00862 total=6.663296", "auto cycle",
             "export again.csv auto-evidence"]
    direct = run([str(vdp), "--keep-going", *[x for c in orbit for x in ("-c", c)],
                  "--script", "cycle.py"], tmp)
    code = (tmp / "cycle.py").read_text(encoding="utf-8")
    check(direct.returncode != 0 and direct.stdout.count("Initial guess: 513 samples") == 2
          and "time zero" in direct.stdout and "endpoints of" in direct.stdout
          and "stationary" in direct.stdout and code.count("seed = m.auto.cycle_seed()") == 2
          and code.count('m.auto.start("periodic", "mu")') == 2,
          "check a new orbit before appending any rows and record only successful AUTO starts")
    check((tmp / "orbit.csv").read_bytes() == (tmp / "kept.csv").read_bytes()
          and len((tmp / "again.csv").read_text().splitlines()) == 21,
          "recover a periodic continuation after offset, open and stationary trajectories")
    source = shutil.copy(examples / "lecar.ode", tmp / "filtered.ode")
    inspect = ["use hopf", "auto steady iapp", "auto set nmax=50 npr=10", "auto from 2 periodic",
               "auto save filtered.auto", "auto reset", "auto load filtered.auto",
               "auto view 59", "auto view 79", "export filtered.csv auto-evidence", "auto prepare 8"]
    screened = run([str(source), *[x for c in inspect for x in ("-c", c)],
                    "--script", "filtered.py"], tmp)
    script = (tmp / "filtered.py").read_text(encoding="utf-8")
    check(screened.returncode == 0 and "Phase error" in screened.stdout and
          script.count("floquet = auto_point.floquet") == 2 and
          "sol = m.auto.prepare_cycle(8" in script, "inspect the phase check before a fresh integration")
    if screened.returncode == 0:
        rows = list(csv.DictReader((tmp / "filtered.csv").read_text().splitlines()))
        lp = [p for p in rows if p["type"] == "LP" and p["periodic"] == "1"]
        check(len(rows) == 99 and len(lp) == 2 and all(p["auto_stability"] == "unknown" for p in lp)
              and rows[78]["stable"] == "1" and rows[78]["label"] == "8",
              "Floquet screen retains the raw AUTO flags and withholds fold signs")
    fixed = shutil.copy(Path(__file__).parent.resolve() / "models/fixed_auto.ode", tmp)
    starts = ["auto set nmax=15 npr=100 ds=.05 dsmax=.1 parmin=-5 parmax=5",
              "auto steady a", "set k=10", "auto steady a", "auto save fixed.auto",
              "auto reset", "auto load fixed.auto", "auto view 15 only",
              "auto from 2 extend", "set k=9", "auto set nmax=6", "auto from 2 extend",
              "set k=10", "auto from 4 extend", "export fixed.csv auto-evidence"]
    recovered = run([str(fixed), "--keep-going", *[x for c in starts for x in ("-c", c)],
                     "--script", "fixed.py"], tmp)
    script = (tmp / "fixed.py").read_text(encoding="utf-8")
    rows = list(csv.DictReader((tmp / "fixed.csv").read_text().splitlines()))
    check(recovered.returncode != 0 and "Fixed k=9 (restore before continuing)" in recovered.stdout
          and "AUTO requires k=9" in recovered.stdout and script.count("m.auto.continue_from(") == 2
          and len(rows) == 42 and {int(r["branch"]) for r in rows} == {1, 2}
          and all(abs(float(r["X_max"]) - float(r["value"]) + int(r["branch"])) < 1e-8
                  for r in rows), "check fixed values for each start and keep failed restarts out of replay")
    continued = ["set drive=-0.08", "auto set epsu=1e-9 epsl=1e-9 epss=1e-9 npr=500 itmx=20 itnw=12",
                 "auto steady drive", "auto set ds=-0.02 dsmax=0.08 nmax=36 parmin=-1.05 parmax=1",
                 "auto from 2 two bias", "export original.csv auto-evidence", "auto save rates.auto",
                 "auto reset", "auto load rates.auto", "auto set nmax=12",
                 "auto from 4 two drive", "auto from 4 periodic", "auto from 4",
                 "auto view", "export resumed.csv auto-evidence"]
    again = run([rates, "--keep-going", *[x for c in continued for x in ("-c", c)],
                 "--script", "restart.py"], tmp)
    script = (tmp / "restart.py").read_text(encoding="utf-8")
    before = (tmp / "original.csv").read_bytes().splitlines()
    after = (tmp / "resumed.csv").read_bytes().splitlines()
    check(again.returncode != 0 and "recorded axes" in again.stdout
          and "use auto from 4 resume" in again.stdout
          and 'm.auto.continue_from(4, "resume", parameter="drive", second="bias")' in script
          and script.count("m.auto.continue_from(4,") == 1,
          "reject an axis change and a periodic start, then resume on the stored pair")
    check(len(before) == 81 and len(after) == 93 and before == after[:len(before)]
          and "rows 81-92, branch 2, drive and bias" in again.stdout,
          "a saved Hopf curve resumes without changing the existing diagram")
    # Changing the next continuation's parameter must not relabel old data.
    (tmp / "axes.ode").write_text("par a=0,b=1\nx'=a+b-x\ninit x=1\ndone\n", encoding="ascii")
    axes = ["auto set nmax=6 parmin=-5 parmax=5", "auto steady a", "auto steady b",
            "auto view", "export latest.svg auto", "auto view 2 only", "export early.svg auto",
            "figure from auto", "export both.csv auto", "export details.csv auto-evidence"]
    views = run(["axes.ode", *[x for c in axes for x in ("-c", c)], "--script", "axes.py"], tmp)
    check(views.returncode == 0 and "Traversal 1, rows 1-6" in views.stdout
          and "Traversal 2, rows 7-12" in views.stdout and "AUTO row 2, traversal 1 only" in views.stdout,
          "each run keeps its original axes and row range")
    early, late = [(tmp / f).read_text(encoding="utf-8") for f in ("early.svg", "latest.svg")]
    check(">a</text>" in early and ">b</text>" not in early and ">b</text>" in late
          and ">a</text>" not in late and "stability unknown" in early,
          "the SVG uses the displayed parameter and includes unclassified rows")
    session = (tmp / "axes.py").read_text(encoding="utf-8")
    compile(session, "axes.py", "exec")
    check('auto_point = m.auto.diagram[1]' in session and 'auto_view = m.auto.diagram.traversals()[0]' in session
          and 'fig[0].diagram(m.auto.diagram.traversals()[0]' in session and 'stable="unknown"' in session
          and "evidence=True" in session, "selected arm, stability filter and export are reproducible")
    with (tmp / "both.csv").open(newline="") as stream:
        both = list(csv.reader(stream))
    with (tmp / "details.csv").open(newline="") as stream:
        details = list(csv.reader(stream))
    check(len(both) == 13 and [r[:-4] for r in details] == both and details[1][-4:] == ["1", "1", "unknown", ""]
          and details[6][-1] == details[12][-1] == "step_limit"
          and details[7][-4:] == ["7", "2", "unknown", ""],
          "legacy CSV stays complete and extended CSV keeps both stop reasons")
    bad_views = ["auto view 0", "auto view 10", "auto view 1.5", "auto view 1 only extra",
                 "auto view 2 bogus", "auto from 0", "auto from 2x", "auto from 2 two a",
                 "auto from 2 periodic", "auto orbit 1oops", "export no.mat auto-evidence"]
    recovery = run(["axes.ode", "--keep-going", "-c", axes[0], "-c", axes[1],
                    *[x for c in bad_views for x in ("-c", c)], "-c", "auto view 3 only",
                    "-c", "export one.csv auto"], tmp)
    check(recovery.returncode != 0 and recovery.stdout.count("error:") == len(bad_views)
          and "AUTO row 3, traversal 1 only" in recovery.stdout and not (tmp / "no.mat").exists()
          and (tmp / "one.csv").read_text().splitlines() == (tmp / "both.csv").read_text().splitlines()[:7],
          "invalid and inapplicable actions leave the first run usable and unchanged")
    orbit_commands = [
        "auto set nmax=100 dsmax=0.012 parmax=0.084 ntst=60 ncol=7 iad=0 npr=500 "
        "epsl=1e-9 epsu=1e-9 epss=1e-9 itmx=20 itnw=12 ds=0.002",
        "set drive=-0.08", "auto steady drive", "auto from 2 periodic",
        "auto orbit 4", "export periodic.csv"]
    cycle = run([rates, *[x for c in orbit_commands for x in ("-c", c)], "--script", "cycle.py"], tmp)
    check(cycle.returncode == 0 and "iad=0" in (tmp / "cycle.py").read_text(encoding="utf-8")
          and (tmp / "periodic.csv").is_file(), "the uniform-mesh orbit and its settings are saved")
    with (tmp / "periodic.csv").open(newline="") as stream:
        samples = list(csv.DictReader(stream))
    check(len(samples) == 421 and all(abs(float(samples[0][k]) - float(samples[-1][k])) < 2e-6
                                      for k in ("U", "V")),
          "60 intervals of order 7 recover a closed Wilson-Cowan orbit")
    for bad in ("nmax=1.5", "iad=3.5", "mxbf=-2147483648", "epss=nan", "ncol=8", "ds=bad", "npr", "itnw=0", "bogus=1"):
        invalid = run([rates, "--keep-going", "-c", "auto set parmax=11 " + bad,
                       "-c", "auto steady drive", "--script", "recovered.py"], tmp)
        check(invalid.returncode == 1 and "error:" in invalid.stdout
              and "AUTO computed" in invalid.stdout
              and "parmax=11" not in (tmp / "recovered.py").read_text(encoding="utf-8"),
              f"rejected the complete settings group containing {bad} and recovered")
    (tmp / "bounded.ode").write_text("x'=1\n@ total=2,dt=.1,bound=.25\ndone\n")
    stopped = run(["bounded.ode", "-c", "run"], tmp)
    check(stopped.returncode != 0 and "Integration incomplete" in stopped.stdout + stopped.stderr,
          "batch command reports failure with finite retained points")
    native = subprocess.run([headless, "bounded.ode", "-silent", "-outfile", "prefix.dat"],
                            cwd=tmp, capture_output=True, text=True, timeout=30)
    check(native.returncode == 3 and "X out of bounds" in native.stdout + native.stderr
          and len(tokens(tmp / "prefix.dat")) == 3,
          "headless solver preserves its finite prefix and returns incomplete status")
    (tmp / "continue.ode").write_text("x'=1\n@ total=.2,dt=.1,bound=.35\ndone\n")
    (tmp / "range.ode").write_text("par k=1\nx'=k\n@ total=2,dt=.125,bound=3\ndone\n")
    measured = run(["range.ode", "--keep-going", "-c", "range k 1 2 2 X",
                    "-c", "export accepted.csv range", "-c", "export failed.csv",
                    "-c", "run", "-c", "export recovered.csv"], tmp)
    with (tmp / "accepted.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    with (tmp / "failed.csv").open(newline="") as stream:
        failed = list(csv.DictReader(stream))
    with (tmp / "recovered.csv").open(newline="") as stream:
        recovered = list(csv.DictReader(stream))
    check(measured.returncode == 1 and "Range over k completed 1 of 2 trials." in measured.stdout
          and len(rows) == 1 and float(rows[0]["X_max"]) == 2
          and float(failed[-1]["T"]) == 1.5 and float(failed[-1]["X"]) == 3
          and float(recovered[-1]["T"]) == float(recovered[-1]["X"]) == 2,
          "a partial measured range retains only accepted measurements and preserves the failed trial")
    again = run(["continue.ode", "--keep-going", "-c", "run", "-c", "export before.csv",
                 "-c", "continue 1", "-c", "export after.csv"], tmp)
    check(again.returncode != 0 and "Integration incomplete" in again.stdout + again.stderr
          and (tmp / "before.csv").read_bytes() == (tmp / "after.csv").read_bytes(),
          "a failed continuation restores the complete prior trajectory")
    (tmp / "delayed.ode").write_text("x'=exp(1)*delay(x,1)\nx(0)=exp(t)\ninit x=1\n"
                                     "@ ddehist=1,delay=2,total=1,dt=.05\ndone\n")
    again = run(["delayed.ode", "--keep-going", "-c", "run", "-c", "export delay-before.csv",
                 "-c", "continue 1", "-c", "export delay-after.csv"], tmp)
    check(again.returncode != 0 and "history interval" in again.stdout + again.stderr
          and (tmp / "delay-before.csv").read_bytes() == (tmp / "delay-after.csv").read_bytes(),
          "an endpoint alone cannot continue the stage-aware delay trajectory")
    (tmp / "osc.ode").write_text("x'=y\ny'=-x\ninit x=0,y=1\n"
                                 "@ poimap=period,poivar=x,poisgn=1,total=21,dt=.01\ndone\n")
    refused = run(["osc.ode", "--keep-going", "-c", "run", "-c", "export intervals.csv",
                   "-c", "set poimap=off", "-c", "continue 10", "-c", "export retained.csv",
                   "-c", "run", "-c", "export recovered.csv"], tmp)
    check(refused.returncode != 0 and "physical clock" in refused.stdout + refused.stderr
          and (tmp / "intervals.csv").read_bytes() == (tmp / "retained.csv").read_bytes()
          and float((tmp / "recovered.csv").read_text().splitlines()[-1].split(",")[0]) == 21,
          "a period table survives refusal after a mode edit and a fresh ordinary run recovers")
    # The same control as the Workspace slider: preserve an out-of-range value,
    # refuse invalid bounds atomically, isolate models, and sample the newest
    # parameter without changing the saved reference contours.
    for model in ("first.ode", "second.ode"):
        (tmp / model).write_text("par gain=0.25\nx'=gain-x\ny'=-y-0.125\n"
                                 "@ xlo=-1,xhi=1,ylo=-1,yhi=1\ndone\n")
    r = run(["first.ode", "--keep-going",
             "-c", "set slider gain 1 2", "-c", "set slider gain 3 2",
             "-c", "set slider gain nan 2", "-c", "set slider gain 2 2",
             "-c", "set slider gain -1e308 1e308", "-c", "set slider gain",
             "-c", "open second.ode", "-c", "set slider gain",
             "-c", "open first.ode", "-c", "set slider gain",
             "-c", "nullclines freeze", "-c", "set gain=-0.75",
             "-c", "export overlays.csv nullclines",
             "-c", "set slider gain auto"], tmp)
    ranges = re.findall(r"Slider gain: ([^\r\n]+)", r.stdout, re.I)
    check(ranges == ["1 to 2 (custom), value 0.25", "1 to 2 (custom), value 0.25",
                     "0 to 0.5 (automatic), value 0.25", "1 to 2 (custom), value 0.25",
                     "-1.5 to 0 (automatic), value -0.75"], "slider bounds and model scope: " + str(ranges))
    with (tmp / "overlays.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    for index, expected in ((0, -0.75), (1, 0.25)):
        xs = [float(row[col]) for row in rows if float(row["set"]) == index and float(row["nullcline"]) == 1
              for col in ("x1", "x2")]
        check(xs and max(abs(x - expected) for x in xs) < 1e-6,
              "analytic nullcline x = %g in set %s" % (expected, index))
    if sys.platform.startswith("linux") and Path("/dev/full").exists():
        r = run([str(examples / "lecar.ode"), "-c", "save /dev/full"], tmp)
        check(r.returncode != 0 and "could not finish writing" in (r.stdout + r.stderr)
              and "regular file" in r.stdout + r.stderr and Path("/dev/full").is_char_device(),
              "a failed model write is reported before the editor marks the draft saved")

    # Map contours are zeros of F(x)-x. Frozen sets retain their own bias.
    mapped = Path(shutil.copy(Path(__file__).parent.resolve() / "models/affine_map.ode", tmp))
    r = run([str(mapped), "-c", "run", "-c", "freeze", "-c", "nullclines",
             "-c", "nullclines freeze", "-c", "set bias=.5", "-c", "run",
             "-c", "export map.csv nullclines", "-c", "export map.svg phase"], tmp)
    check(r.returncode == 0, "discrete phase export: " + r.stderr)
    with (tmp / "map.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    for index, value in ((0, 1.), (1, 2.)):
        for nc, col, want in ((1, "x", value), (2, "y", -1.)):
            coords = [float(row[col + end]) for row in rows
                      if float(row["set"]) == index and float(row["nullcline"]) == nc
                      for end in ("1", "2")]
            check(coords and max(abs(x - want) for x in coords) < 1e-6,
                  f"discrete displacement contour {index}, {col}={want}")
    svg = (tmp / "map.svg").read_text()
    check(svg.count("<circle clip-path='url(#plot)'") >= 12 and "<polyline" not in svg,
          "both discrete trajectories draw their six iterates without connecting lines")

    (tmp / "domain.ode").write_text("par bias=3\nx'=x-.1\ny'=sqrt(bias+x)-y\n"
                                    "@ xp=x,yp=y,xlo=-1,xhi=1,ylo=-1,yhi=1\ndone\n")
    target = tmp / "protected.csv"
    target.write_bytes(b"keep\n")
    r = run(["domain.ode", "-c", "nullclines", "-c", "set bias=0", "-c", "export protected.csv nullclines"], tmp)
    check(r.returncode != 0 and "nonfinite" in r.stdout + r.stderr and
          target.read_bytes() == b"keep\n", "a failed second contour preserves the old export")
    r = run(["domain.ode", "--keep-going", "-c", "nullclines", "-c", "nullclines freeze",
             "-c", "nullclines freeze bias 2 0 3", "-c", "export restored.csv nullclines"], tmp)
    with (tmp / "restored.csv").open() as stream:
        restored = list(csv.DictReader(stream))
    check(r.returncode != 0 and "nonfinite" in r.stdout + r.stderr
          and {float(row["set"]) for row in restored} == {0, 1},
          "failed contour sweep drops the new sets and restores the parameter")

    # XPPAUT's -silent, model by model
    for name in ("lecar", "lorenz", "fhn", "kepler"):
        model = examples / (name + ".ode")
        if not model.exists():
            continue
        mine, ref = tmp / ("mine_" + name), tmp / ("ref_" + name)
        mine.mkdir()
        ref.mkdir()
        shutil.copy(model, mine)
        shutil.copy(model, ref)
        r = run([model.name], mine)
        subprocess.run([headless, model.name, "-silent"], cwd=ref, capture_output=True,
                       timeout=300, stdin=subprocess.DEVNULL)
        same = (r.returncode == 0 and (mine / "output.dat").exists() and
                tokens(mine / "output.dat") == tokens(ref / "output.dat"))
        check(same, "%s: output.dat equals xppaut -silent's" % name)

    # The command language, from a file and from -c
    work = tmp / "commands"
    work.mkdir()
    shutil.copy(examples / "lecar.ode", work)
    shutil.copy(examples / "cable.ode", work)
    (work / "cmds.txt").write_text(
        "# a brute-force diagram, then AUTO\n"
        "use hopf\n"
        "range iapp 0 0.5 6 V\n"
        "export range.csv range\n"
        "auto set parmax=0.6 nmax=220\n"
        "auto steady iapp\n"
        "auto from 2 periodic\n"
        "export diagram.csv auto\n"
        "nullclines\n"
        "export phase.svg phase\n"
        "export auto.svg auto\n")
    r = run(["lecar.ode", "cmds.txt", "-c", "set iapp=0.1", "-c", "run",
             "-c", "export run.dat", "--script", "session.py"], work)
    check(r.returncode == 0, "a command file runs to the end (exit %d)" % r.returncode)
    check("HB #2" in r.stdout and "AUTO computed" in r.stdout,
          "AUTO's special points are printed")
    for f, rows in (("range.csv", 7), ("diagram.csv", 200), ("run.dat", 601)):
        p = work / f
        n = len(p.read_text().splitlines()) if p.exists() else 0
        check(n >= rows, "%s has %d lines (at least %d)" % (f, n, rows))
    for f in ("phase.svg", "auto.svg"):
        p = work / f
        text = p.read_text() if p.exists() else ""
        check("</svg>" in text and ("<path" in text or "<polyline" in text),
              "%s is a figure with curves" % f)
    s = work / "session.py"
    check(s.exists() and "m.auto" in s.read_text() and "sol.save(" in s.read_text(),
          "the session is saved as Python")

    # Window and file commands that did nothing, or the opposite, with a
    # wrong word; and quit, which a script went past
    r = run(["lecar.ode", "--keep-going", "-c", "show zz", "-c", "layout x",
             "-c", "theme x", "-c", "open", "-c", "show phase", "-c", "quit",
             "-c", "whos"], work)
    check("error: no window called zz; the windows are time, phase" in r.stdout,
          "show names its windows: " + r.stdout[-500:])
    check("error: write layout side or layout tabs" in r.stdout
          and "error: write theme dark or theme light" in r.stdout
          and "Write: open FILE.ode" in r.stdout, "layout, theme, open: " + r.stdout[-500:])
    check(">> whos" not in r.stdout, "quit ends the commands: " + r.stdout[-300:])

    r = run(["lecar.ode", "--keep-going", "-c", "run",
             "-c", "phase 0 0", "-c", "phase 0 nan",
             "-c", "isochrons 2.5 1", "-c", "isochrons 4"], work)
    check("error: write phase X Y" in r.stdout and
          "error: write isochrons" in r.stdout and
          "adjoint" in r.stdout, "phase commands refuse invalid inputs and a missing adjoint")

    # python with a wrong word said which Python was in use instead
    r = run(["lecar.ode", "--keep-going", "-c", "python bogus", "-c", "python",
             "-c", "serve x"], work)
    check("error: python takes use PATH, stop, fetch [stop] or install" in r.stdout
          and "Python is not running" in r.stdout, "python's words: " + r.stdout[-300:])
    check("error: write serve, serve on or serve off" in r.stdout,
          "serve's words: " + r.stdout[-300:])

    # figure took a wrong number as 0 and skipped wrong words
    r = run(["lecar.ode", "--keep-going", "-c", "figure new 0 65", "-c", "figure new 86 65 1 2",
             "-c", "figure panel x", "-c", "figure xlim a b", "-c", "figure xlim 2 2",
             "-c", "figure style 1 color #d62728", "-c", "figure run T V",
             "-c", "figure style 1 color red", "-c", "figure style 1 line ==",
             "-c", "figure style 1 width -1", "-c", "figure style 1 colour #d62728",
             "-c", "figure diagram V stabel", "-c", "figure from tim",
             "-c", "figure range mid", "-c", "figure function x a 1",
             "-c", "figure export f.png 7", "-c", "figure xlim 0 50",
             "-c", "figure style 1 color #d62728 line -- width 2 label V"], work)
    for want in ["error: figure new W H [ROWS COLS]: the page in millimetres",
                 "error: figure panel K, from 1 to 2",
                 "error: figure xlim LO HI, two different numbers, or figure xlim auto",
                 "error: figure style: the panel has no series yet",
                 "error: figure style: color is #rrggbb (six hex digits), not 'red'",
                 "error: figure style: line is -, --, :, -. or none, not '=='",
                 "error: figure style: width is a positive number of points",
                 "error: figure style takes color, line, width, marker, scale and label, not 'colour'",
                 "error: figure diagram takes x, min, max",
                 "error: write figure from time, phase, auto or auto2",
                 "error: write figure range, figure range max or figure range min",
                 "error: figure function FORMULA LO HI",
                 "error: figure export FILE.pdf|svg|eps|png [DPI], DPI a whole number from 50"]:
        check(want in r.stdout, "figure: %s\n%s" % (want, r.stdout[-1500:]))
    # the good ones still work, and are written as Python
    good = r.stdout.split(">> figure xlim 0 50")[1]
    check("error" not in good, "figure xlim 0 50 and a good style: " + good)

    # switch at a branch point of steady states retraced the branch it
    # started from: AUTO had followed the other one already (#131)
    pf = examples.parent / "tstauto" / "pf.ode"
    if pf.exists():
        shutil.copy(pf, work)
        r = run(["pf.ode", "--keep-going", "-c", "auto steady", "-c", "auto from 2 switch",
                 "-c", "auto from 2 extend"], work)
        check("error: BP #2 is a branch point of steady states" in r.stdout
              and "AUTO computed" in r.stdout.split(">> auto from 2 extend")[1],
              "switch at a steady branch point: " + r.stdout[-800:])

    # a second auto steady numbered its labels from 1 again, and the first
    # run's points could not be continued (#131)
    r = run(["lecar.ode", "--keep-going", "-c", "use hopf", "-c", "auto set parmax=0.6 nmax=200",
             "-c", "auto steady iapp", "-c", "set gk=2.4", "-c", "auto steady iapp",
             "-c", "set gk=2", "-c", "auto from 2 periodic"], work)
    second = r.stdout.split(">> set gk=2.4")[-1]
    check("HB #6 at iapp = 0.315" in second and "HB #2 at" not in second
          and "LP #12 at iapp = 0.248414" in second,
          "a second run goes on numbering, and label 2 continues the first's Hopf point: "
          + second[-800:])

    # auto load took a diagram of another model (#131)
    shutil.copy(examples / "fhn.ode", work)
    run(["lecar.ode", "-c", "use hopf", "-c", "auto steady iapp", "-c", "auto save lecar.auto"],
        work)
    r = run(["fhn.ode", "--keep-going", "-c", "auto load lecar.auto"], work)
    check("was not loaded: it is a diagram of a model with the variables V W and the "
          "parameters iapp" in r.stdout, "auto load refuses another model: " + r.stdout[-600:])

    # set took a name the model does not have without a word
    r = run(["lecar.ode", "--keep-going", "-c", "set gna=1"], work)
    check("error: unknown name gna" in r.stdout, "set refuses an unknown name: " + r.stdout[-400:])

    # fitdata reads the CSV that export writes (a header, commas)
    r = run(["lecar.ode", "--keep-going", "-c", "set iapp=0.1", "-c", "run",
             "-c", "export data.csv", "-c", "set gca=1.2 gk=1.8",
             "-c", "fitdata data.csv V 2 gca,gk", "-c", "get gca", "-c", "get gk"], work)
    check("Fitted: gca = 1 gk = 2" in r.stdout and "gca = 0.9999999999" in r.stdout,
          "fitdata on an exported CSV: " + r.stdout[-500:])

    # bvp tol=...: the shooting's tolerance, which only Python could set.
    # The sealed cable on [0, 1] has v'(0) = -tanh(1) = -0.761594156;
    # XPPAUT's tolerance of 1e-5 stops at -0.7615917.
    r = run(["cable.ode", "--keep-going", "-c", "set total=1 dt=0.01 a=0 b=1",
             "-c", "bvp", "-c", "get vx", "-c", "bvp tol=1e-8", "-c", "get vx",
             "-c", "bvp tol=abc"], work)
    check("vx = -0.761591676" in r.stdout and "vx = -0.761594155" in r.stdout,
          "bvp tol= tightens the shooting: " + r.stdout[-500:])
    check("error: write bvp [tol=T]" in r.stdout, "bvp refuses a bad setting: " + r.stdout[-300:])

    # freeze keeps a copy and leaves the run: ic last, continue and export
    # still have it (they said there was no run, or started a new one)
    r = run(["lecar.ode", "-c", "freeze", "-c", "ic last", "-c", "continue 10",
             "-c", "export frozen.csv"], work)
    check(r.returncode == 0 and "There is no run yet" not in r.stdout,
          "freeze leaves the run: " + r.stdout[-400:])
    check("Initial values set to the end of the last run." in r.stdout
          and "Continued to t = 40" in r.stdout and (work / "frozen.csv").exists(),
          "ic last, continue and export after freeze: " + r.stdout[-400:])

    # An analysis of two columns names both
    r = run(["lecar.ode", "-c", "xcorr V W 200", "-c", "xcorr V 200"], work)
    check("Correlation of V and W: 202 rows." in r.stdout
          and "Correlation of V: 202 rows." in r.stdout,
          "xcorr names its columns: " + r.stdout[-400:])

    # ic NAME = FORMULA: a variable in the formula is its initial value, not
    # the state the first run or the equilibrium left in XPPAUT's evaluator
    r = run(["lecar.ode", "-c", "eq", "-c", "ic w = v/10", "-c", "get w"], work)
    check("w = -0.0144" in r.stdout, "ic w = v/10 uses v's initial value: " + r.stdout[-300:])

    # set: a parameter's or a variable's value must be a number; a typo or a
    # formula is refused, not read as 0 or as its first number
    r = run(["lecar.ode", "--keep-going", "-c", "set iapp=abc", "-c", "get iapp",
             "-c", "set iapp=2*0.05", "-c", "get iapp", "-c", "set v=-0.3x",
             "-c", "get v", "-c", "set iapp=0.1 v=-0.2", "-c", "get iapp",
             "-c", "get v", "-c", "set meth=stiff", "-c", "get meth"], work)
    check(r.stdout.count("the value must be a number") == 3,
          "set refuses abc, 2*0.05 and -0.3x: " + r.stdout[-600:])
    check("iapp = 0.05" in r.stdout and "v = -0.144" in r.stdout,
          "a refused value leaves the old one: " + r.stdout[-600:])
    check("iapp = 0.1" in r.stdout and "v = -0.2" in r.stdout,
          "numbers are still set: " + r.stdout[-600:])
    check("meth = stiff" in r.stdout, "get meth names the method: " + r.stdout[-300:])

    # Options: a word for a number, and a method no first letter matches,
    # were taken without a word (total=abc made the total 0)
    r = run(["lecar.ode", "--keep-going", "-c", "set total=abc", "-c", "get total",
             "-c", "set meth=nope", "-c", "get meth"], work)
    check("error: total=abc: the value must be a number" in r.stdout
          and "total = 30" in r.stdout, "set total refuses a word: " + r.stdout[-400:])
    check("error: no method called nope" in r.stdout and "meth = rungekutta" in r.stdout,
          "set meth refuses an unknown method: " + r.stdout[-400:])

    # use without a set did nothing, without a word: it names the sets
    r = run(["lecar.ode", "--keep-going", "-c", "use"], work)
    check("write use SET, with one of: vvst pp snic hopf hom cool" in r.stdout,
          "use alone lists the sets: " + r.stdout[-300:])

    # Errors: the first one stops, with exit status 1
    r = run(["lecar.ode", "-c", "export x.png phase", "-c", "run"], work)
    check(r.returncode == 1 and "error:" in r.stdout and ">> run" not in r.stdout,
          "a failing command stops the run with exit status 1")
    r = run(["lecar.ode", "--keep-going", "--quiet", "-c", "kinescope capture",
             "-c", "export y.png time"], work)
    check(r.returncode == 1 and r.stderr.count("error:") == 2 and not r.stdout.strip(),
          "--keep-going goes on; --quiet prints only the errors")
    # Annotations: bad values are refused with a message and add nothing;
    # a plot window's SVG has the text, the arrow's line and head, and a
    # marker that is not a circle; copied to a figure panel, text with no
    # size takes the figure's size and lands on a panel with no notes.
    note = tmp / "notes"
    note.mkdir()
    shutil.copy(examples / "lecar.ode", note)
    r = run(["lecar.ode", "--keep-going", "-c", "run",
             "-c", "annotate phase text 0 0 color red hi",
             "-c", "annotate phase text 0 0 size abc hi",
             "-c", "annotate phase text 0 0 size -3 hi",
             "-c", "annotate phase text 0 0 color #12345 hi",
             "-c", "annotate phase arrow 0 0 1 1 color #12345678",
             "-c", "annotate phase text -0.2 0.2 color #1f77b4 size 14 saddle point",
             "-c", "annotate phase arrow -0.4 0 -0.2 0.2",
             "-c", "annotate phase marker 0 0.1 s",
             "-c", "annotate phase marker 0.1 0.1 ^",
             "-c", "annotate phase text 0.1 0.3 plain",
             "-c", "figure new 86 65 1 2",
             "-c", "annotate figure text 0 0 mine",
             "-c", "figure from phase",
             "-c", "export phase.svg phase", "--script", "notes.py"], note)
    errors = [l for l in (r.stdout + r.stderr).splitlines() if l.startswith("error")]
    for bad in ("'red'", "'abc'", "'-3'", "'#12345'", "'#12345678'"):
        check(any(bad in l for l in errors), "annotate refuses the value %s and says so" % bad)
    svg = (note / "phase.svg").read_text() if (note / "phase.svg").exists() else ""
    clipped = re.findall(r"<(text|line|polygon|rect|circle|path) clip-path='url\(#plot\)'", svg)
    check(re.search(r"<text clip-path='url\(#plot\)'[^>]*fill='#1f77b4'>saddle point</text>", svg),
          "the SVG has the text, in its colour")
    check(re.search(r"<line clip-path='url\(#plot\)'[^>]*stroke-width='1.5'/>", svg)
          and re.search(r"<polygon clip-path='url\(#plot\)' points='[-\d.]+,[-\d.]+ "
                        r"[-\d.]+,[-\d.]+ [-\d.]+,[-\d.]+' fill=", svg),
          "the SVG has the arrow's line and head")
    check("rect" in clipped and clipped.count("polygon") >= 2,
          "the SVG draws the square and triangle markers as such, clipped to the plot")
    check("circle" not in clipped, "no annotation became a circle")
    script = (note / "notes.py").read_text() if (note / "notes.py").exists() else ""
    check(script.count('notes["phase"].text(') == 2 and
          'notes["phase"].text(-0.2, 0.2, "saddle point", size=14.0, color="#1f77b4")' in script,
          "only the valid texts reached the script")
    check('notes["phase"].text(0.1, 0.3, "plain")' in script,
          "text with no size is written without one")
    check('fig[1].run(' in script and 'fig[0].text(0.0, 0.0, "mine")' in script and
          'fig[1].text(0.1, 0.3, "plain")' in script,
          "the plot's notes went to a panel with no notes, with no size added")

    # A full plot (16 annotations): the 17th is refused with one message,
    # and "figure from phase" copies all 16 with no error and no warning:
    # it picks a panel with no notes, so the copy always fits.
    full = tmp / "full"
    full.mkdir()
    shutil.copy(examples / "lecar.ode", full)
    cmds = ["run"] + ["annotate phase text 0.%d 0.1 note%d" % (i % 10, i) for i in range(17)]
    args = ["lecar.ode", "--keep-going"]
    for c in cmds + ["figure from phase"]:
        args += ["-c", c]
    r = run(args + ["--script", "full.py"], full)
    lines = (r.stdout + r.stderr).splitlines()
    refused = [l for l in lines if "annotations already" in l]
    check(len(refused) == 1 and "phase plot has 16" in refused[0],
          "the 17th annotation of a plot is refused once: %r" % refused)
    check(not [l for l in lines if "left out" in l or l.startswith("error: panel")],
          "copying 16 annotations to a figure reports nothing left out")
    script = (full / "full.py").read_text() if (full / "full.py").exists() else ""
    check(len(re.findall(r'^fig\[0\]\.text\(', script, re.M)) == 16 and
          'note16' not in script,
          "all 16 annotations reached the figure panel, and the refused one did not")

    r = run(["lecar.ode", "--no-such-option"], work)
    check(r.returncode == 2, "an unknown option gives exit status 2")

print("%d failure(s)" % len(failures) if failures else "all batch checks passed")
sys.exit(1 if failures else 0)
