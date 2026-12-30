#!/usr/bin/env python3
"""Check that a desktop session saved as Python repeats it, number for number.

Each case starts the app with a model and command-window commands, some of
which export data as CSV or MATLAB .mat: the last run, the bifurcation diagram, a Range, an
Analysis result. The app then saves the session as a Python script (script
FILE.py). The case runs that script with the xpplab package from this
repository and the app's own engine library: the script writes the same CSV
files from its own results, and every number must equal the app's, bit for
bit (a .mat file must be the same bytes).

    python tests/replay.py --app build/app/xpplab.exe
    python3 tests/replay.py --app build/app/xpplab.app/Contents/MacOS/xpplab
    python tests/replay.py --only auto,range      # some cases

Each case opens a window for a few seconds. The scripts need numpy.
"""
import argparse
import ast
import csv
import math
import os
import re
import shutil
import subprocess
import sys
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


def engine_of(app):
    """The engine library the app loads, so that the script uses the same."""
    for name in ("libxppe.dll", "libxppe.dylib", "libxppe.so"):
        for d in (app.parent, app.parent.parent / "Frameworks",
                  app.parent.parent / "lib"):
            if (d / name).exists():
                return d / name
    return None


# A folder with non-ASCII characters in its name, made in every case (no
# space: the command window splits words at spaces).
UNICODE_DIR = "\u00f1and\u00fa_\u00e9"

# Each case: a model and the commands; {out} is the case's folder. Every
# CSV the commands export is compared with the script's.
CASES = [
    ("equilibrium_check", "examples/classics/wilson_cowan.ode", [
        "set drive=0 bias=0 u=.25 v=.25", "run", "export {out}/onset.csv",
        "eq", "eq inspect", "show phase", "then:export {out}/neutral.svg phase",
        "then:set drive=.08", "then:eq inspect 1", "then:export {out}/earlier.svg phase",
        "then:set drive=0", "then:eq inspect 1"]),
    ("study_compare", "examples/classics/oscillator.ode", [
        "study open {out}/two axes.json", "study compare {out}/later.json", "study cell 1 1",
        "study export {out}/comparison-cells.csv", "then:show study"]),
    ("study_basins", "examples/classics/oscillator.ode", [
        "study open {out}/two sinks.json", "study cell 5 1", "study cell 5 9",
        "study export {out}/basin-cells.csv", "then:show study"]),
    ("study", "examples/classics/oscillator.ode", [
        "study open {out}/two axes.json", "study cell 2 1",
        "study export {out}/study-cells.csv", "then:show study"]),
    ("lyapunov_spectrum", "tests/models/radial_clock.ode", [
        "lyap_spectrum 12.5 8 0.4 1e-9", "export {out}/spectrum.csv analysis"]),
    ("runs", "lecar.ode", [
        "set iapp=0.1 total=300", "run", "export {out}/run.csv",
        "continue 50", "export {out}/continued.csv",
        "eq", "ic last", "run", "export {out}/from_end.csv",
        "set meth=stiff dt=0.1", "run", "export {out}/stiff.csv",
        "set meth=5dp", "run", "export {out}/dopri.csv",
        "set meth=discrete", "set meth=euler dt=0.05", "run",
        "export {out}/euler.csv"]),
    ("sets_poincare", "lecar.ode", [
        "use hopf", "run", "export {out}/hopf.csv",
        "set total=400 poimap=section poivar=W poipln=0.2", "run",
        "export {out}/section.csv"]),
    ("section_continue", "tests/models/radial_clock.ode", [
        "set total=21 poimap=section poivar=Y poisgn=1 poipln=0", "run",
        "export {out}/first.csv", "continue 10", "export {out}/extended.csv",
        "set poimap=max poivar=X", "run", "continue 10", "export {out}/extrema.csv"]),
    ("range_trials", "tests/models/bounded_sweep.ode", [
        "range k 2 1 3 x 1 0 2 X", "range inspect 5", "range x 0 1 2 x 0 1 2 X",
        "range inspect 5", "export {out}/descending.csv range",
        "range k 1 2 2 x 0 4 3 X", "range inspect 3", "range inspect 4",
        "range inspect 5", "range inspect 6", "range inspect 4", "export {out}/accepted.csv range",
        "then:show range"]),
    ("range_partial", "tests/models/bounded_sweep.ode", [
        "range k 1 2 2 x 0 2 2 X", "export {out}/accepted.csv range",
        "export {out}/failed.csv", "run", "export {out}/recovered.csv"]),
    ("saddle", "lecar.ode", [
        "eq", "run", "export {out}/run.csv"]),
    ("auto", "lecar.ode", [
        "use hopf", "auto set parmax=0.6 nmax=220", "auto steady iapp",
        "auto from 2 periodic", "export {out}/diagram.csv auto",
        "auto reset", "auto steady iapp", "export {out}/again.csv auto"]),
    # Counts are echoed as integers (nmax=600, not 600.0).
    ("builder_history", "tests/models/logistic-builder.ode", [
        "export {out}/first.csv", "builder par rate 1.25", "save", "export {out}/second.csv",
        "builder par rate 2", "save", "export {out}/third.csv", "then:show editor"]),
    ("builder_save", "tests/models/logistic-builder.ode", [
        "set rate=1.5", "run", "export {out}/before.csv", "builder par rate 2",
        "builder check", "export {out}/unchanged.csv", "save {out}/replacement.ode",
        "export {out}/saved.csv", "then:show editor"]),
    ("builder_source", "tests/models/logistic-builder.ode", [
        "builder par RATE 1.25", "builder init x .75",
        "builder option DT .025", "builder option TOTAL 3",
        "builder expression 4 rate * x * (1 - x/carrying) - .1*x",
        "builder undo", "builder redo",
        "builder write {out}/edited.ode", "open {out}/edited.ode", "export {out}/trajectory.csv"]),
    ("builder_inline", "tests/models/logistic-builder.ode", [
        "builder remove par RATE", "builder inline RATE", "builder undo", "builder redo",
        "builder write {out}/edited.ode", "open {out}/edited.ode", "export {out}/trajectory.csv"]),
    ("builder_template", "lecar.ode", [
        "new oscillator", "export {out}/original.csv", "new oscillator",
        "builder expression 6 -(1.1*k*x+c*v)/m", "builder write {out}/edited.ode",
        "open {out}/edited.ode", "export {out}/trajectory.csv"]),
    ("builder_continuation", "lecar.ode", [
        "new blank", "builder insert par a=1", "builder insert par b=1",
        "builder insert x'=a-(b+1)*x+x^2*y", "builder insert y'=b*x-x^2*y",
        "builder insert init x=1", "builder insert init y=1",
        "builder insert @ xp=x", "builder insert @ yp=y",
        "builder insert @ xlo=0", "builder insert @ xhi=4",
        "builder insert @ ylo=0", "builder insert @ yhi=5",
        "builder write {out}/edited.ode", "open {out}/edited.ode",
        "nullclines freeze", "export {out}/nullclines.csv nullclines",
        "auto set ds=.02 dsmax=.05 parmax=3 nmax=100", "auto steady b",
        "export {out}/diagram.csv auto", "new brusselator", "export {out}/cycle.csv",
        "new logistic-map", "export {out}/iterates.csv"]),
    ("wc_periodic", "examples/classics/wilson_cowan.ode", [
        "auto set nmax=100 dsmax=0.012 parmax=0.084 ntst=30 ncol=7 iad=0 npr=500 "
        "epsl=1e-9 epsu=1e-9 epss=1e-9 itmx=20 itnw=12 ds=0.002",
        "set drive=-0.08", "auto steady drive", "auto set ntst=60", "auto from 2 periodic", "auto orbit 4",
        "export {out}/periodic.csv", "export {out}/curves.csv auto"]),
    ("auto_fixed", "tests/models/fixed_auto.ode", [
        "auto set nmax=15 npr=100 ds=.05 dsmax=.1 parmin=-5 parmax=5",
        "auto steady a", "set k=10", "auto steady a", "auto save {out}/fixed.auto",
        "auto reset", "auto load {out}/fixed.auto", "auto view 15 only", "set k=9",
        "auto set nmax=6", "auto from 2 extend", "set k=10", "auto from 4 extend",
        "export {out}/fixed.csv auto-evidence", "then:auto view 15 only"]),
    ("auto_resume", "examples/classics/wilson_cowan.ode", [
        "set drive=-0.08", "auto set epsu=1e-9 epsl=1e-9 epss=1e-9 npr=500 itmx=20 itnw=12",
        "auto steady drive", "auto set ds=-0.02 dsmax=0.08 nmax=36 parmin=-1.05 parmax=1",
        "auto from 2 two bias", "export {out}/before.csv auto-evidence", "auto save {out}/rates.auto",
        "auto reset", "auto load {out}/rates.auto", "auto set nmax=12",
        "auto from 4 resume", "export {out}/after.csv auto-evidence", "then:auto view 92 only"]),
    ("auto_crossing", "examples/studies/sheared-floquet/sheared.ode", [
        "set sense=-.03", "auto set ds=.013 dsmax=.013 iads=0 nmax=17 npr=6",
        "auto set epsu=1e-9 epsl=1e-9 epss=1e-9 itmx=20 itnw=12", "auto steady a",
        "auto crossing", "auto crossing 8", "export {out}/crossings.csv auto-evidence",
        "then:show auto", "at:3:export {out}/crossing.svg auto", "at:3:figure from auto",
        "at:4:show auto"]),
    ("doublezero", "examples/classics/wilson_cowan.ode", [
        "set drive=-0.08", "auto set epsu=1e-9 epsl=1e-9 epss=1e-9 npr=500 itmx=20 itnw=12",
        "auto steady drive", "auto set ds=-0.02 dsmax=0.08 nmax=160 parmin=-1.05 parmax=1",
        "auto from 2 two bias", "auto doublezero 4", "export {out}/diagram.csv auto",
        "then:show auto", "at:3:export {out}/local.svg auto2", "at:3:figure from auto2",
        "at:4:show auto"]),
    ("auto_traversals", "engine/xppaut/tstauto/pf.ode", [
        "auto set ds=.031 dsmax=.05 parmin=-2 parmax=2 nmax=160", "auto steady r",
        "auto view", "export {out}/all.csv auto", "export {out}/evidence.csv auto-evidence",
        "then:auto view 75 only", "at:3:export {out}/arm.svg auto", "at:3:figure from auto",
        "at:4:show auto"]),
    ("hopf_criticality", "examples/studies/hopf-criticality/bautin.ode", [
        "auto steady a", "auto criticality 2", "auto from 2 periodic",
        "export {out}/diagram.csv auto"]),
    ("builder_blank", "lecar.ode", [
        "new blank", "builder insert x'=-k*x", "builder insert par k=2", "builder insert init x=3",
        "builder insert @ total=1", "builder insert aux square=x*x", "builder undo", "builder redo",
        "builder insert z'=-z", "builder insert init z=1", "builder remove ode Z", "builder undo", "builder redo",
        "builder rename ode X statex", "builder undo", "builder redo",
        "builder write {out}/edited.ode", "open {out}/edited.ode", "export {out}/trajectory.csv"]),
    ("builder_function", "lecar.ode", [
        "new blank", "builder insert number k=1", "builder insert rate(q)=-k*q",
        "builder insert x'=r ate(x)", "builder insert init x=1", "builder insert @ total=1",
        "builder number k 2", "builder expression 2 -2*k*q", "builder rename number k gain",
        "builder rename function rate decay",
        "builder undo", "builder redo",
        "builder write {out}/edited.ode", "open {out}/edited.ode", "export {out}/trajectory.csv"]),
    ("synchronization", "tests/models/sync_clock.ode", [
        "set total=4.1887902047863905 dt=0.010471975511965976", "run", "prc stored",
        "phase_model X'-X; Y'-Y",
        "phase_compare 0.015 0.002864788975654116 LAG RADIUS1 RADIUS2 ../../docs/learn/files/coupled-clocks.ode",
        "export {out}/synchronization.csv analysis"]),
    ("detuned_locks", "tests/models/sync_clock.ode", [
        "set total=4.1887902047863905 dt=0.010471975511965976", "run", "prc stored",
        "phase_model X'-X; Y'-Y",
        "phase_locks 0.015 0.002864788975654116", "export {out}/locked.csv analysis",
        "phase_locks 0.015 -0.006", "export {out}/drifting.csv analysis",
        "phase_locks 0 0", "export {out}/neutral.csv analysis",
        "phase_locks 5e-324 0", "export {out}/subnormal.csv analysis"]),
    ("auto_counts", "lecar.ode", [
        "use hopf", "auto set parmax=0.6 nmax=600 npr=50 ntst=25",
        "auto steady iapp", "export {out}/diagram.csv auto"]),
    ("auto_cycle", "examples/classics/vanderpol.ode", [
        "set x=2.00862 y=0 mu=1", "set option t0=0 trans=0 total=6.663296 dt=.01301425 nout=1",
        "auto set ds=.02 dsmax=.02 parmin=.5 parmax=3 nmax=10 npr=3",
        "auto set ntst=64 ncol=4 epsl=1e-9 epsu=1e-9 epss=1e-9 itnw=12 itmx=20",
        "auto cycle mu", "export {out}/seed.csv", "export {out}/cycles.csv auto-evidence",
        "then:auto view 10"]),
    ("auto_floquet", "lecar.ode", [
        "use hopf", "auto steady iapp", "auto set nmax=50 npr=10", "auto from 2 periodic",
        "auto save {out}/phases.auto", "auto reset", "auto load {out}/phases.auto",
        "auto view 59", "auto view 79", "export {out}/evidence.csv auto-evidence",
        "then:show auto"]),
    ("auto_phase", "lecar.ode", [
        "use hopf", "auto steady iapp", "auto set nmax=50 npr=10",
        "auto from 2 periodic", "auto prepare 8", "export {out}/cycle.csv",
        "prc stored", "phase_model V'-V; 0", "export {out}/locks.csv analysis"]),
    ("auto_files", "lecar.ode", [
        "use hopf", "auto set parmax=0.6 nmax=220", "auto steady iapp",
        "auto from 2 periodic", "auto save {out}/d.auto", "auto reset",
        "auto load {out}/d.auto", "export {out}/loaded.csv auto",
        "auto orbit 6", "export {out}/orbit.csv",
        "auto from 17 extend", "export {out}/continued.csv auto"]),
    ("auto_two", "lecar.ode", [
        "use hopf", "auto set parmax=0.6 nmax=220", "auto steady iapp",
        "auto from 2 two", "export {out}/diagram.csv auto"]),
    ("range", "lecar.ode", [
        "range iapp 0 0.5 20 V", "export {out}/maxmin.csv range",
        "export {out}/after_maxmin.csv",
        "range iapp 0 0.5 6 lyap", "export {out}/lyap.csv range",
        "range iapp 0.05 0.3 4 V continue", "export {out}/followed.csv range",
        "range iapp 0 0.3 4", "export {out}/last_of_kept.csv"]),
    ("range_two", "lecar.ode", [
        "range iapp 0 0.5 6 gca 0.8 1.2 5 V", "export {out}/grid.csv range",
        "range iapp 0 0.5 6 gca 0.8 1.2 lyap", "export {out}/line.csv range",
        "range iapp 0.05 0.3 4 gca 0.9 1.1 3 V continue",
        "export {out}/grid_continued.csv range",
        "range iapp 0 0.3 3 V -0.2 0.2 2", "export {out}/last_of_kept.csv"]),
    ("initial_values", "lecar.ode", [
        "set iapp=0.1 total=40", "run", "ic shift", "run",
        "export {out}/shifted.csv", "ic write {out}/ics.dat", "set V=0 W=0",
        "ic read {out}/ics.dat", "run", "export {out}/from_file.csv",
        "ic V = vk + 0.1*gca", "run", "export {out}/formula.csv",
        "click keep", "click -0.3 0.0", "click 0.2 0.3",
        "export {out}/clicked.csv"]),
    ("initial_array", "amari.ode", [
        "set total=5", "ic u[0..199] = 0.8*exp(-([j]-100)^2/50)", "run",
        "export {out}/bump.csv"]),
    ("nullclines", "lecar.ode", [
        "nullclines freeze", "nullclines freeze iapp 0 0.3 4", "set gca=1.2",
        "export {out}/all.csv nullclines", "nullclines off",
        "export {out}/frozen.csv nullclines", "nullclines unfreeze",
        "nullclines freeze gk 1 3 3", "export {out}/again.csv nullclines"]),
    ("ensemble", "fhn_noise.ode", [
        "set total=50", "run", "ensemble 20", "export {out}/ens.csv analysis",
        "export {out}/last.csv", "run", "export {out}/after.csv"]),
    ("analysis", "lecar.ode", [
        "set iapp=0.1 total=400", "run",
        "spectrum V 256", "export {out}/spectrum.csv analysis",
        "spectrum V W coherence 128", "export {out}/coherence.csv analysis",
        "fourier V", "export {out}/fourier.csv analysis",
        "power V", "export {out}/power.csv analysis",
        "hist V 30", "export {out}/hist.csv analysis",
        "hist V 20 -0.4 0.2", "export {out}/hist_range.csv analysis",
        "hist2d V W 20", "export {out}/hist2d.csv analysis",
        "xcorr V W 50", "export {out}/xcorr.csv analysis",
        "xcorr V", "export {out}/autocorr.csv analysis",
        "mean V", "run", "export {out}/run.csv"]),
    ("prc", "lecar.ode", [
        "set iapp=0.1", "prc 200", "export {out}/prc.csv analysis",
        "export {out}/period.csv", "continue 10", "export {out}/continued.csv"]),
    ("hfun", "lecar.ode", [
        "set iapp=0.1", "hfun V'-V; 0", "export {out}/h.csv analysis"]),
    ("planar_phase", "tests/models/radial_clock.ode", [
        "set total=6.283185307179586 dt=0.015707963267948967", "run",
        "prc stored", "export {out}/adjoint.csv analysis",
        "phase 0 0.8", "isochrons 4 0.25", "export {out}/curves.csv analysis",
        "export {out}/orbit.csv"]),
    ("learn_phase", "learn:phase.md:lambda.ode", [
        "set x=1 y=0 total=4.1887902047863905 dt=0.0069813170079773175 nout=1 trans=0",
        "run", "prc stored", "phase 0.7 0.5",
        "isochrons 8 0.5", "export {out}/curves.csv analysis"]),
    ("phase_reduction", "tests/models/radial_clock.ode", [
        "set total=6.283185307179586 dt=0.015707963267948967", "run",
        "prc stored", "phase_model X'-X; Y'-Y", "export {out}/attractive.csv analysis",
        "phase_model X-X'; Y-Y'", "export {out}/repulsive.csv analysis"]),
    ("bvp", "dumbbvp.ode", ["bvp", "export {out}/bvp.csv"]),
    ("fit_csv", "lecar.ode", [
        "set iapp=0.1", "run", "export {out}/data.csv", "set gca=1.2 gk=1.8",
        "fitdata {out}/data.csv V 2 gca,gk", "run", "export {out}/fitted.csv"]),

    ("bvp_tol", "cable.ode", [
        "set total=1 dt=0.01 a=0 b=1", "bvp tol=1e-8 maxit=40",
        "export {out}/bvp.csv"]),
    ("solver_names", "tests/models/solver_names.ode", [
        "set dt=3", "set option meth=euler dt=.0625 nout=1 maxstor=64",
        "run", "export {out}/solver.csv", "set option dt=.125 nout=2",
        "set meth=2.5", "run", "export {out}/second.csv"]),
    ("range_column_names", "tests/models/column_names.ode", [
        "range eq_flags .2 .4 3 eq stable", "export {out}/raw.csv range",
        "export {out}/data.csv range-evidence", "export {out}/data.mat range-evidence",
        "locus par re1 .5 .7 3", "export {out}/locus.csv locus", "export {out}/locus.mat locus"]),
    ("equilibrium_range", "tests/models/rotating_equilibrium.ode", [
        "range a -.1 .1 3 eq x", "range inspect 2", "export {out}/raw.csv range",
        "export {out}/checked.csv range-evidence", "export {out}/checked.mat range-evidence",
        "then:show range"]),
    ("equilibria", "lecar.ode", [
        "range iapp 0 0.3 31 eq V", "export {out}/sweep.csv range",
        "eq all", "export {out}/all.csv equilibria",
        "set iapp=0.2", "eq all 300", "export {out}/more.csv equilibria",
        "run", "export {out}/run.csv"]),
    ("equilibria_3d", "lorenz.ode", [
        "eq all 200", "export {out}/all.csv equilibria",
        "range r 0.5 30 30 eq z", "export {out}/sweep.csv range"]),
    ("linearize", "lecar.ode", [
        "linearize at eq inputs iapp gca", "export {out}/at_eq.csv analysis",
        "set V=-0.1 W=0.2", "linearize at ic iapp",
        "export {out}/at_ic.csv analysis",
        "set iapp=0.08", "linearise", "export {out}/no_inputs.csv analysis",
        "run", "export {out}/run.csv"]),
    ("linearize_map", "del_log.ode", [
        "linearize eps r", "export {out}/map.csv analysis"]),
    # Pole placement: the gain from the engine, the closed loop written as a
    # model, opened with the session's values and run; then the closed loop
    # linearised (its eigenvalues are the poles) and two inputs at once.
    ("pole_placement", "lecar.ode", [
        "set iapp=0.08 phi=0.3 total=60", "linearize inputs iapp",
        "poles -0.5+0.3i -0.5-0.3i", "closedloop {out}/closed.ode",
        "export {out}/closed.csv", "set V=-0.1", "run",
        "export {out}/kicked.csv", "linearize",
        "export {out}/closed_lin.csv analysis"]),
    ("pole_placement_2", "lecar.ode", [
        "linearize inputs gca gk", "poles -0.3 -0.7",
        "closedloop {out}/closed2.ode", "export {out}/run.csv"]),
    # The command sequences of the control tutorial (docs/learn/control.md),
    # on the models of the page: a renamed command fails here.
    ("learn_control_pendulum", "learn:control.md:pend.ode", [
        "set th=0 w=0", "linearize at ic inputs u",
        "export {out}/linear.csv analysis", "poles -2+1i -2-1i",
        "lqr Q 10 1 R 1", "closedloop {out}/closed.ode",
        "export {out}/run.csv"]),
    ("learn_control_reactor", "learn:control.md:cstr.ode", [
        "set x1=0.45 x2=2.7", "eq", "linearize at eq inputs uc",
        "export {out}/linear.csv analysis", "lqr Q 10 1 R 1",
        "closedloop {out}/closed.ode", "export {out}/run.csv"]),
    # Root loci: over the gain from pole placement, over one state fed
    # back, and over a parameter with the equilibrium followed.
    ("root_locus", "lecar.ode", [
        "set iapp=0.08", "linearize inputs iapp", "poles -0.5+0.3i -0.5-0.3i",
        "locus gain 0 2 51", "export {out}/gain.csv locus",
        "locus feedback iapp V -1 1 41", "export {out}/feedback.csv locus",
        "locus par phi 0.1 1 31", "export {out}/phi.csv locus"]),
    # LQR: the continuous Riccati equation (Morris-Lecar, the closed loop
    # run) and the discrete one (a map, its gain locus).
    ("lqr", "lecar.ode", [
        "set iapp=0.08", "linearize inputs iapp gca", "lqr Q 10 1 R 0.5 2",
        "closedloop {out}/lqr.ode", "set V=-0.1", "run", "export {out}/run.csv"]),
    ("lqr_map", "del_log.ode", [
        "linearize eps r", "lqr Q 1 R 2", "locus gain 0 1 21",
        "export {out}/locus.csv locus"]),
    # Many runs with their stopping flags, shooting along eigenvectors, and
    # a figure built from them (the script must draw and save it too).
    ("map_contours", "tests/models/affine_map.ode", [
        "run", "nullclines", "nullclines freeze", "set bias=.5",
        "export {out}/map.csv nullclines", "show phase"]),
    ("saddle_right", "tests/models/tilted_saddle.ode", [
        "eq", "shoot eps .125 both", "export {out}/checks.csv many"]),
    ("saddle_map", "tests/models/flip_saddle.ode", [
        "eq", "shoot eps .125 unstable", "export {out}/checks.csv many"]),
    ("many_shoot", "tests/models/kite.ode", [
        "set VW=2.1",
        "many 30 seed 3 gam 0 1.5707963 om -1.3 1.3 keep tens 0 inf",
        "export {out}/many.csv many",
        "figure new 120 60 1 2", "figure many GAM OM split",
        "figure style 1 scale 57.29577951308232 1 label Ground",
        "figure xlabel $\\Gamma$ [deg]",
        "set VW=2.5 gam=0.3 om=0", "shoot time 20",
        "export {out}/shoot.csv many",
        "figure panel 2", "figure many T GAM", "figure function 1/sqrt(x) 0.1 10",
        "figure ylim 0 2", "figure export {out}/fig.pdf",
        "set VW=8", "shoot eps 1e-4 both", "export {out}/both.csv many",
        "run", "export {out}/run.csv"]),
    # MATLAB .mat files: the app's and the script's must be the same bytes.
    ("mat", "lecar.ode", [
        "set iapp=0.1 total=200", "run", "export {out}/run.mat",
        "set gca=1.1", "continue 40", "export {out}/continued.mat",
        "export {out}/same.csv",
        "range iapp 0 0.5 12 V", "export {out}/maxmin.mat range",
        "range iapp 0 0.5 4 gca 0.8 1.2 3 V", "export {out}/grid.mat range",
        "range iapp 0 0.5 4 gca 0.8 1.2 lyap", "export {out}/line.mat range",
        "range iapp 0 0.3 11 eq V", "export {out}/eqsweep.mat range",
        "eq all", "export {out}/all.mat equilibria",
        "use hopf", "auto set parmax=0.6 nmax=220", "auto steady iapp",
        "auto from 2 periodic", "export {out}/diagram.mat auto",
        "run", "export {out}/last.mat"]),
    ("mat_analysis", "lecar.ode", [
        "nullclines freeze", "nullclines freeze iapp 0 0.3 3",
        "export {out}/nc.mat nullclines",
        "set total=50", "ensemble 10", "export {out}/ens.mat analysis",
        "spectrum V 128", "export {out}/spectrum.mat analysis",
        "set iapp=0.08", "linearize inputs iapp", "poles -0.5+0.3i -0.5-0.3i",
        "locus gain 0 2 21", "export {out}/gain.mat locus",
        "locus par phi 0.1 1 11", "export {out}/phi.mat locus"]),
    # A path with accents: the app and the script both write there.
    ("mat_unicode", "lecar.ode", [
        "set iapp=0.1 total=100", "run",
        "export {out}/" + UNICODE_DIR + "/run.mat",
        "range iapp 0 0.5 6 V", "export {out}/" + UNICODE_DIR + "/range.mat range"]),
    # The model, the exports, the session's files and the script all live in
    # a folder with accents ("unicode_load" copies the model there).
    ("unicode_load", "lecar.ode", [
        "set iapp=0.1 total=100", "run",
        "export {out}/" + UNICODE_DIR + "/run.csv",
        "ic write {out}/" + UNICODE_DIR + "/ics.dat", "set V=0 W=0",
        "ic read {out}/" + UNICODE_DIR + "/ics.dat", "run",
        "export {out}/" + UNICODE_DIR + "/from_file.csv",
        "use hopf", "auto set parmax=0.6 nmax=60", "auto steady iapp",
        "auto save {out}/" + UNICODE_DIR + "/d.auto",
        "auto reset", "auto load {out}/" + UNICODE_DIR + "/d.auto",
        "export {out}/" + UNICODE_DIR + "/diagram.csv auto"]),
    # Entries of the command palette run what the menu items and commands
    # run, and the script says the same.
    ("palette", "lecar.ode", [
        "palette run integrate", "export {out}/run.csv",
        "palette run continue", "export {out}/continued.csv",
        "palette run ic last", "palette run integrate",
        "export {out}/from_end.csv",
        "palette type null", "palette run find all equilibria",
        "export {out}/equilibria.csv equilibria",
        "palette run nullclines"]),
    # The window's own path: the text typed in the palette, Enter pressed in
    # its next frame ("then:" commands run after the first frames).
    ("palette_enter", "lecar.ode", [
        "palette type integrate", "palette enter", "then:export {out}/run.csv"]),
    ("palette_enter_command", "lecar.ode", [
        "run", "palette type ic last", "palette enter", "then:run",
        "then:export {out}/from_end.csv"]),
    # A greyed entry (AUTO's, with no branch yet) is refused, with its
    # reason in the command window; nothing else changes.
    ("palette_refused", "lecar.ode", [
        "run", "palette type auto from label", "palette enter",
        "then:export {out}/run.csv"]),
    ("mat_many", "tests/models/kite.ode", [
        "set VW=2.1",
        "many 6 seed 3 gam 0 1.5707963 om -1.3 1.3 keep tens 0 inf",
        "export {out}/many.mat many", "export {out}/many.csv many",
        "run", "export {out}/run.mat"]),
    # Grab points in the animator: the first point of itoy.ani runs the
    # model (runnow=1), the second only sets t2, which the next run uses.
    # The press coordinates are the arm ends of the initial values (t1 = 0,
    # t2 = 0, a = 0.05, d = 0.1): point 1 is (cos(t1 + a), sin(t1 + a)) =
    # (0.99875, 0.04998), point 2 is (2 + d + cos(t2 - a), sin(t2 - a)) =
    # (3.09875, -0.04998). Both lie within the tolerance 0.05 of the press.
    # The second press is on the initial values the first grab set, where t1
    # has moved but t2 has not, so point 2 stays where it was.
    ("ani_grab", "itoy.ode", [
        "set total=3", "run", "ani itoy.ani",
        "ani grab 0.9987 0.05 -0.3 0.9", "export {out}/first.csv",
        "ani grab 3.0987 -0.05 2.5 0.5", "run", "export {out}/second.csv"]),
    # Annotations: text, an arrow and a marker on the phase plane, one on
    # the time series, copied to a figure panel with it, more added there,
    # one deleted, and the phase plane exported (the script draws them too).
    ("annotate", "lecar.ode", [
        "run", "export {out}/run.csv",
        "annotate phase text -0.2 0.2 size 14 color #d62728 saddle $V_W$",
        "annotate phase arrow -0.4 0 -0.2 0.2",
        "annotate phase marker 0 0.1 s",
        "annotate time text 12 0.1 spike",
        "figure from phase",
        "annotate figure text 0 0 hello",
        "annotate figure arrow 0 0 0.1 0.1",
        "annotate figure marker 0.1 0.1 ^",
        "annotate figure clear 1",
        "figure export {out}/fig.pdf",
        "annotate phase clear 3", "show phase",
        "then:export {out}/phase.png phase"]),
]

# What a case's script must contain, line by line in this order (regular
# expressions): the lines of the action that the case is about, so that the
# case fails when the action is skipped.
SCRIPT_LINES = {
    "auto_cycle": [r"^seed = m\.auto\.cycle_seed\(\)", r'^m\.auto\.start\("periodic", "mu"\)',
                   r"^m\.auto\.diagram\.to_csv\(.*evidence=True\)", r"^auto_point = m\.auto\.diagram\[9\]"],
    "auto_floquet": [r"^auto_point = m\.auto\.diagram\[58\]", r"^floquet = auto_point\.floquet",
                     r"^auto_point = m\.auto\.diagram\[78\]", r"^floquet = auto_point\.floquet",
                     r"^m\.auto\.diagram\.to_csv\(.*evidence=True\)"],
    "solver_names": [r'^m\.set_options\(maxstor="64"\)', r'^m\.set_options\(meth="euler"\)',
                     r'^m\.set_options\(dt=0\.0625, nout=1\.0\)', r'^m\.parameters\["dt"\] = 3\.0',
                     r'^sol = m\.run\(\)', r'^m\.set_options\(dt=0\.125, nout=2\.0\)',
                     r'^m\.parameters\["meth"\] = 2\.5', r'^sol = m\.run\(\)'],
    "detuned_locks": [r"^adj = m\.adjoint\(\)", r"^reduced = m\.phase_model\(phase_coupling\)",
                     r"^locks = m\.phase_locks\(reduced, strength=.*?, detuning=.*?\)",
                     r"^locks\.to_csv\(", r"^locks = m\.phase_locks\(reduced, strength=.*?, detuning=-",
                     r"^locks\.to_csv\(", r"^locks = m\.phase_locks\(reduced, strength=0\.0, detuning=0\.0\)",
                     r"^locks\.to_csv\(", r"^locks = m\.phase_locks\(reduced, strength=.*?e-324, detuning=0\.0\)",
                     r"^locks\.to_csv\("],
    "planar_phase": [r"^adj = m\.adjoint\(\)",
                     r"^phase, elapsed = m\.asymptotic_phase\(",
                     r"^curves = m\.isochrons\(count=4, length=0\.25\)"],
    "auto_phase": [r"^sol = m\.auto\.prepare_cycle\(8, intervals=400\)",
                   r"^adj = m\.adjoint\(\)", r"^reduced = m\.phase_model\(phase_coupling\)"],
    "phase_reduction": [r"^adj = m\.adjoint\(\)",
                        r"^reduced = m\.phase_model\(phase_coupling\)",
                        r"^reduced = m\.phase_model\(phase_coupling\)"],
    "ani_grab": [r"(?i)initial_conditions.*\"t1\"", r"^sol = m\.run\(\)",
                 r"(?i)initial_conditions.*\"t2\"", r"^sol = m\.run\(\)"],
    # Each action's own line: the notes of the plot windows, then the same
    # notes carried to the figure panel, the figure's own, the deletions, and
    # the drawing of the notes with the exported plot.
    "annotate": [r"^notes = xs\.Annotations\(\)",
                 r"^notes\[\"phase\"\]\.text\(-0\.2, 0\.2, \"saddle \$V_W\$\", size=14\.0, "
                 r"color=\"#d62728\"\)",
                 r"^notes\[\"phase\"\]\.arrow\(-0\.4, 0\.0, -0\.2, 0\.2\)",
                 r"^notes\[\"phase\"\]\.marker\(0\.0, 0\.1, \"s\"\)",
                 r"^notes\[\"time\"\]\.text\(12\.0, 0\.1, \"spike\"\)",
                 r"^fig\[0\]\.text\(-0\.2, 0\.2, \"saddle",
                 r"^fig\[0\]\.arrow\(-0\.4, 0\.0, -0\.2, 0\.2\)",
                 r"^fig\[0\]\.marker\(0\.0, 0\.1, \"s\"\)",
                 r"^fig\[0\]\.text\(0\.0, 0\.0, \"hello\"\)",
                 r"^fig\[0\]\.arrow\(0\.0, 0\.0, 0\.1, 0\.1\)",
                 r"^fig\[0\]\.marker\(0\.1, 0\.1, \"\^\"\)",
                 r"^fig\[0\]\.clear_annotations\(0\)",
                 r"^fig\.save\(",
                 r"^notes\[\"phase\"\]\.clear_annotations\(2\)",
                 r"^notes\[\"phase\"\]\.draw\(ax\)",
                 r"^ax\.figure\.savefig\("],
}


def missing_lines(script, patterns):
    """The patterns that no line of the script matches after the previous
    pattern's line."""
    import re
    lines = script.read_text(encoding="utf-8").splitlines()
    out, at = [], 0
    for pat in patterns:
        for i in range(at, len(lines)):
            if re.search(pat, lines[i]):
                at = i + 1
                break
        else:
            out.append("the script has no line like %s after line %d" % (pat, at))
    return out


def cells_equal(x, y):
    if x == y:
        return True
    try:
        a, b = float(x), float(y)
    except ValueError:
        return False
    return a == b or (math.isnan(a) and math.isnan(b))


def compare(app_csv, py_csv):
    """None if the files hold the same numbers, else what differs."""
    if py_csv.suffix in (".mat", ".ode") or py_csv.name in (
            "study-cells.csv", "basin-cells.csv", "comparison-cells.csv"):
        if not py_csv.exists():
            return "%s: the script did not write it" % py_csv.name
        if py_csv.read_bytes() != app_csv.read_bytes():
            return "%s: the app's file and the script's differ" % py_csv.name
        return None
    if not py_csv.exists():
        return "the script did not write %s" % py_csv.name
    a = app_csv.read_text().splitlines()
    b = py_csv.read_text().splitlines()
    if a[:1] != b[:1]:
        return "%s: headers differ: %r / %r" % (py_csv.name, a[:1], b[:1])
    if len(a) != len(b):
        return "%s: %d rows in the app, %d from the script" % (
            py_csv.name, len(a) - 1, len(b) - 1)
    bad, first = 0, None
    for i, (ra, rb) in enumerate(zip(a[1:], b[1:]), start=1):
        ca, cb = ra.split(","), rb.split(",")
        if len(ca) != len(cb):
            return "%s: row %d has %d values in the app, %d from the script" % (
                py_csv.name, i, len(ca), len(cb))
        for j, (x, y) in enumerate(zip(ca, cb)):
            if not cells_equal(x, y):
                bad += 1
                if first is None:
                    first = "row %d, column %s: app %s, script %s" % (
                        i, a[0].split(",")[j], x, y)
    if bad:
        return "%s: %d values differ, first at %s" % (py_csv.name, bad, first)
    return None


COUNTS = ("nmax", "npr", "ntst", "itmx", "itnw", "ncol")


def count_problems(script):
    """Each count given to <...>.auto.set() in the script must be an int literal."""
    tree = ast.parse(script.read_text(encoding="utf-8"))
    bad = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "set"
                and isinstance(node.func.value, ast.Attribute)
                and node.func.value.attr == "auto"):
            for kw in node.keywords:
                if kw.arg in COUNTS and not (
                        isinstance(kw.value, ast.Constant)
                        and type(kw.value.value) is int):
                    bad.append("auto.set(%s=...) is not an integer literal" % kw.arg)
    return bad


def auto_set_counts(script):
    """The count keywords of the script's auto.set() calls, as {name: value}."""
    found = {}
    for node in ast.walk(ast.parse(script.read_text(encoding="utf-8"))):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "set"
                and isinstance(node.func.value, ast.Attribute)
                and node.func.value.attr == "auto"):
            for kw in node.keywords:
                if kw.arg in COUNTS and isinstance(kw.value, ast.Constant):
                    found[kw.arg] = kw.value.value
    return found


# A case that runs an action through the palette must fail if the action was
# skipped: its line must be in the saved script, as often as the case runs it.
SCRIPT_HAS = {
    "wc_periodic": [("iad=0", 1), ("ncol=7", 1), ("ntst=30", 1), ("ntst=60", 1)],
    "auto_fixed": [('m.auto.continue_from(2, "extend")', 1), ('m.auto.continue_from(4, "extend")', 1),
                   ("auto_point = m.auto.diagram[14]", 2), ("evidence=True", 1)],
    "auto_resume": [('m.auto.continue_from(4, "resume", parameter="drive", second="bias")', 1),
                    ("evidence=True", 2), ("auto_point = m.auto.diagram[91]", 1)],
    "auto_crossing": [("brackets = m.auto.diagram.hopf_brackets()", 1),
                      ("crossing = m.auto.refine_hopf(m.auto.diagram[7])", 1),
                      ("ax.scatter([crossing.value]", 1), ("fig[0].line([crossing.value]", 1)],
    "doublezero": [("estimate = m.auto.double_zero(4)", 1), ("itmx=20", 1), ("itnw=12", 1),
                   ("ax.scatter([estimate.parameters", 1), ("fig[0].line([estimate.parameters", 1)],
    "auto_traversals": [("auto_point = m.auto.diagram[74]", 1), ("evidence=True", 1),
                        ("auto_view = m.auto.diagram.traversals()[1]", 1)],
    "builder_history": [("m = xs.Model.from_snapshot(", 3), ("sol = m.run()", 3)],
    "builder_inline": [('b.inline_parameter("RATE")', 1), ('b.remove(', 0)],
    "palette_enter": ("sol = m.run()", 2),
    "palette_enter_command": ("m.initial_conditions.update(", 1),
    "palette_refused": ("sol = m.run()", 2),
    "palette": ("m.initial_conditions.update(", 1),
}
# The tutorial's sequences leave their own lines in the script.
for _name in ("learn_control_pendulum", "learn_control_reactor"):
    SCRIPT_HAS[_name] = [("lin = m.linearize(", 1), ("K = lin.lqr(", 1),
                         ("m = lin.closed_loop(K", 1)]
SCRIPT_HAS["learn_control_pendulum"].append(("K = lin.place_poles(", 1))


def run_case(app, engine, out, name, model, cmds, timeout):
    d = out / name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    (d / UNICODE_DIR).mkdir()
    script, log, shot = d / "session.py", d / "app.log", d / "shot.png"
    if name in ("study", "study_compare"):
        from study_check import check_comparison, check_table, fixture
        fixture(d / "two axes.json")
        if name == "study_compare":
            fixture(d / "later.json", later=True)
    if name == "study_basins":
        from study_check import basin_fixture, check_basins
        basin_fixture(d / "two sinks.json", engine_of(app))
    if model.startswith("learn:"):
        # a model of a Learn page, taken from the page itself
        _, page, ode = model.split(":")
        text = (ROOT / "docs" / "learn" / page).read_text(encoding="utf-8")
        body = [b for b in re.findall(r"^```ode\n(.*?)^```", text, re.S | re.M)
                if b.startswith("# " + ode + "\n")]
        model_file = d / ode
        model_file.write_text(body[0], encoding="utf-8")
    else:
        model_file = ROOT / model if model.startswith(("tests/", "examples/", "engine/")) else EXAMPLES / model
    if name == "builder_history":
        model_file = Path(shutil.copy(model_file, d / "working.ode"))
    if name == "unicode_load":
        script = d / UNICODE_DIR / "séssion.py"
        shutil.copy(model_file, d / UNICODE_DIR / ("lécar" + model_file.suffix))
        model_file = d / UNICODE_DIR / ("lécar" + model_file.suffix)
    args = [str(app), str(model_file)]
    for c in cmds:
        if not c.startswith(("then:", "at:")):
            args += ["--cmd", c.replace("{out}", d.as_posix())]
    for c in cmds:
        if c.startswith("then:"):
            args += ["--then", c[5:].replace("{out}", d.as_posix())]
    timed = [c.split(":", 2) for c in cmds if c.startswith("at:")]
    for _, frame, command in timed:
        args += ["--at", frame, command.replace("{out}", d.as_posix())]
    if timed:
        last = max(int(frame) for _, frame, _ in timed)
        args += ["--at", str(last + 1), "script " + script.as_posix()]
        frames = last + 11  # six warm-up frames and four after the last command
    else:
        args += ["--then", "script " + script.as_posix()]
        frames = 8
    args += ["--screenshot", str(shot), "--frames", str(frames), "--log", str(log)]
    problems = []
    try:
        env = dict(os.environ, XPPLAB_DOCUMENTS=str(d))
        if name in ("study", "study_basins", "study_compare"):
            env["XPPLAB_PYTHON"] = sys.executable
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                           errors="replace", env=env)
        if r.returncode != 0:
            problems.append("the app exited with %s: %s" % (
                r.returncode, (r.stderr or "").strip()[-300:]))
    except subprocess.TimeoutExpired:
        return ["the app did not exit within %d s" % timeout]
    text = log.read_text(errors="replace") if log.exists() else ""
    errors = [l for l in text.splitlines() if l.startswith("error")]
    if name in ("auto_traversals", "doublezero", "auto_crossing"):
        filename = {"doublezero": "local.svg", "auto_traversals": "arm.svg",
                    "auto_crossing": "crossing.svg"}[name]
        svg = d / filename
        if not svg.exists():
            problems.append(f"missing active plot {filename}")
        else:
            drawing = svg.read_text(encoding="utf-8")
            required = {"doublezero": ["BT candidate (local estimate)", ">drive</text>", ">bias</text>"],
                        "auto_traversals": [">r</text>", "stability unknown"],
                        "auto_crossing": ["Linear crossing (local estimate)", ">a</text>"]}[name]
            if any(attr not in drawing for attr in required):
                problems.append(f"incorrect axes or missing scientific evidence in {filename}")
            svg.replace(d / ("desktop-" + filename))
        if name == "auto_crossing":
            detail = d / "crossings.csv"
            rows = list(csv.DictReader(detail.read_text().splitlines())) if detail.exists() else []
            if (len(rows) != 17 or any(p["type"] == "HB" for p in rows)
                    or "no HB label" not in text or "Other modes: 2 unstable" not in text
                    or "Linear crossing at a=" not in text):
                problems.append("expected an independent crossing between two unstable unlabelled rows")
        if name == "auto_traversals":
            detail = d / "evidence.csv"
            rows = list(csv.DictReader(detail.read_text().splitlines())) if detail.exists() else []
            stops = [r for r in rows if r["auto_termination"]]
            if (not rows or len(stops) != 3 or {r["auto_traversal"] for r in rows} != {"1", "2", "3"}
                    or rows[0]["auto_stability"] != "unknown"
                    or float(stops[1]["X_max"]) * float(stops[2]["X_max"]) >= 0):
                problems.append("expected the parent and both opposite pitchfork arms with separate stops")
    if name == "auto_cycle":
        def samples(file):
            return list(csv.DictReader(file.read_text().splitlines())) if file.exists() else []
        seed = samples(d / "seed.csv")
        rows = samples(d / "cycles.csv")
        if (len(seed) != 513 or len(rows) != 10 or rows[0]["auto_stability"] != "unknown"
                or float(seed[-1]["T"]) != float(rows[0]["period"])
                or rows[-1]["auto_termination"] != "step_limit"
                or rows[-1]["auto_stability"] != "stable"
                or abs(float(rows[-1]["value"]) - 1.15785612) > 1e-7
                or abs(float(rows[-1]["period"]) - 6.78608826) > 1e-7):
            problems.append("expected a fresh van der Pol trajectory and nine corrected cycle samples")
    if name == "auto_fixed":
        path = d / "fixed.csv"
        rows = list(csv.DictReader(path.read_text().splitlines())) if path.exists() else []
        if (len(rows) != 42 or {int(r["branch"]) for r in rows} != {1, 2}
                or not all(abs(float(r["X_max"]) - float(r["value"]) + int(r["branch"])) < 1e-8
                           for r in rows)):
            problems.append("expected both starts and both restarts at their own fixed parameter")
    if name == "auto_resume":
        def saved_rows(file):
            return list(csv.DictReader(file.read_text().splitlines())) if file.exists() else []
        original = saved_rows(d / "before.csv")
        rows = saved_rows(d / "after.csv")
        if (len(original) != 80 or len(rows) != 92 or rows[:80] != original or
                original[0]["two_parameter"] != "0" or rows[-1]["auto_termination"] != "step_limit" or
                any(t["auto_traversal"] != "3" or t["parameter2"] != "bias"
                    or t["auto_stability"] != "unknown" for t in rows[80:]) or
                abs(float(rows[-1]["value"]) + .7407978924) >= 1e-7):
            problems.append("expected the original 80 rows followed by 12 Wilson-Cowan Hopf points")
    if name == "wc_periodic":
        file = d / "periodic.csv"
        samples = list(csv.DictReader(file.read_text().splitlines())) if file.exists() else []
        if len(samples) != 421 or any(abs(float(samples[0][k]) - float(samples[-1][k])) >= 2e-6
                                      for k in ("U", "V")):
            problems.append("expected a closed 421-point Wilson-Cowan cycle on the updated mesh")
    if name == "equilibrium_check":
        if "Equilibrium (unresolved)" not in text or "too close to the stability boundary" not in text:
            problems.append("neutral onset was classified")
        for svg, title in (("neutral.svg", "Stability unresolved"),
                           ("earlier.svg", "Earlier parameter values or map setting")):
            path = d / svg
            if not path.exists() or f"<title>{title}</title>" not in path.read_text(encoding="utf-8"):
                problems.append(f"{svg} did not distinguish {title}")
    if name == "study":
        if "Study [2,1] drive=3 X=0.125 failed" not in text:
            problems.append("the failed cell and its coordinates must be identifiable")
        try:
            check_table(d / "study-cells.csv")
        except (AssertionError, OSError, ValueError) as error:
            problems.append(f"unexpected grid export: {error}")
    if name == "study_compare":
        if "1 equal pairs, 1 changed values" not in text or "B minus A: 0.5" not in text:
            problems.append("the comparison must keep measured changes distinct from status changes")
        try:
            check_comparison(d / "comparison-cells.csv")
        except (AssertionError, KeyError, OSError, ValueError) as error:
            problems.append(f"unexpected comparison export {error}")
    if name == "study_basins":
        if "140 consistent, 13 unresolved" not in text or "Study [5,9] X=0 Y=0 unresolved" not in text:
            problems.append("the finite-time basin study must keep its unresolved cells")
        try:
            check_basins(d / "basin-cells.csv")
        except (AssertionError, KeyError, OSError, ValueError) as error:
            problems.append(f"unexpected basin export: {error}")
    # These automatic previews reach BOUND before the requested integration.
    # Match the triggering action too. The explicit runs, the BVP and all
    # exported values below must still succeed and replay bit for bit.
    preview_stops = {
        "runs": (">> set meth=discrete", "error: Integration incomplete at t=37: W out of bounds (37 retained points)"),
        "bvp_tol": ("Loaded cable.ode: 2 variables, 4 parameters.",
                    "error: Integration incomplete at t=5.3: V out of bounds (106 retained points)"),
    }
    if name in preview_stops:
        action, stop = preview_stops[name]
        if action + "\n" + stop in text:
            errors.remove(stop)
        else:
            problems.append(f"expected the bounded preview after {action}")
    if name == "map_contours":
        table = d / "map.csv"
        contours = list(csv.DictReader(table.read_text().splitlines())) if table.is_file() else []
        for index, value in ((0, 1.), (1, 2.)):
            for nc, col, want in ((1, "x", value), (2, "y", -1.)):
                points = [float(row[col + end]) for row in contours
                          if float(row["set"]) == index and float(row["nullcline"]) == nc
                          for end in ("1", "2")]
                if not points or not all(abs(v - want) < 1e-6 for v in points):
                    problems.append(f"incorrect map displacement contour {index}, {col}={want}")
    if name in ("saddle_right", "saddle_map"):
        from saddle_check import verify_shots
        try:
            verify_shots(d / "checks.csv", name == "saddle_map")
        except (ValueError, KeyError, OSError) as exc:
            problems.append(f"incorrect analytical shooting result: {exc}")
    if name == "range_trials":
        expected = ["error: choose two different range axes.",
                    "error: Integration incomplete at t=1.625: X out of bounds (13 retained points)",
                    "error: Range over k completed 3 of 6 trials."]
        if errors != expected:
            problems.append(f"unexpected grid errors: {errors}")
        errors = [line for line in errors if line not in expected]
        if (text.count("Range row 5, k=1.5, X=0: measured.") != 2 or
                text.count("Range row 4, k=2, X=2: failed.") != 2 or
                "Range row 6, k=2, X=4: not run." not in text):
            problems.append("wrong axes or statuses after the interrupted grid")
        for filename, values in (("descending.csv", [(k, x) for x in (1, 0) for k in (2, 1.5, 1)]),
                                 ("accepted.csv", [(1, 0), (2, 0), (1, 2)])):
            path = d / filename
            records = list(csv.reader(path.read_text().splitlines())) if path.exists() else []
            if not records or records[0] != ["k", "X", "X_max", "X_min"] or [
                list(map(float, row)) for row in records[1:]
            ] != [[k, x, x + 2*k, x + k] for k, x in values]:
                problems.append(f"incorrect analytical grid in {filename}")
    if name == "range_partial":
        expected = ["error: Integration incomplete at t=1.625: X out of bounds (13 retained points)",
                    "error: Range over k completed 3 of 4 trials."]
        if errors != expected:
            problems.append(f"unexpected grid termination: {errors}")
        errors = [line for line in errors if line not in expected]
        for filename, rows, endpoint in (("accepted.csv", 3, 4), ("failed.csv", 13, 5),
                                         ("recovered.csv", 17, 2)):
            path = d / filename
            if path.exists():
                with path.open(newline="") as stream:
                    records = list(csv.DictReader(stream))
                if len(records) != rows or float(records[-1].get("X_max", records[-1].get("X"))) != endpoint:
                    problems.append(f"wrong analytical range result in {filename}")
    if name == "builder_inline":
        refusal = "error: line 4 (another formula or setting refers to this declaration)"
        if errors.count(refusal) != 1:
            problems.append("expected the dependency refusal on source line 4")
        errors = [line for line in errors if line != refusal]
    if name == "palette_refused":
        # The refusal is what the case is for: it must be there, with a reason.
        refusal = [l for l in errors if "is not available: " in l and "branch" in l]
        if not refusal:
            problems.append("the greyed entry was not refused with its reason")
        errors = [l for l in errors if l not in refusal]
    if name in ("planar_phase", "learn_phase"):
        got = re.search(r"Asymptotic phase ([0-9.eE+-]+) cycles", text)
        expected = (0.25 if name == "planar_phase" else
                    (math.atan2(0.5, 0.7) - 1.5 * math.log(math.hypot(0.7, 0.5))) / math.tau)
        if not got or abs(float(got[1]) - expected) > 2e-4:
            problems.append("the asymptotic phase should be %.6f cycles" % expected)
    if name == "detuned_locks":
        for expected in ("2 isolated phase locks.", "drifts backward", "All phases are neutrally locked."):
            if expected not in text:
                problems.append(f"missing phase-lock classification: {expected}")
    if name == "phase_reduction":
        for filename, expected in (("attractive.csv", [1.0, 0.0]),
                                   ("repulsive.csv", [0.0, 1.0])):
            try:
                with (d / filename).open(newline="", encoding="utf-8") as stream:
                    rows = list(csv.DictReader(stream))
                locks = [(float(row["locked"]), float(row["stable"])) for row in rows
                         if math.isfinite(float(row["locked"]))]
                period = float(rows[-1]["phase"])
                if (len(locks) != 2 or period <= 0 or
                        any(abs(lock / period - 0.5 * i) > 2e-4 or stable != expected[i]
                            for i, (lock, stable) in enumerate(locks))):
                    problems.append(f"{filename} should have the in-phase and antiphase locks")
            except (OSError, IndexError, KeyError, ValueError) as exc:
                problems.append(f"{filename} has no valid locked-state table: {exc}")
    problems += ["app: " + l for l in errors]
    if not script.exists():
        return problems + ["the app saved no script"]
    problems += count_problems(script)
    problems += missing_lines(script, SCRIPT_LINES.get(name, []))
    if name in SCRIPT_HAS:
        wanted = SCRIPT_HAS[name]
        for line, times in [wanted] if isinstance(wanted, tuple) else wanted:
            found = script.read_text(encoding="utf-8").count(line)
            if found != times:
                problems.append("the script has %d line(s) with %r, not %d: the "
                                "action did not run" % (found, line, times))
    if name == "doublezero":
        if "Double zero from #4: BT candidate" not in text or "AUTO termination: step_limit" not in text:
            problems.append("the estimate and the separate AUTO stop must both be reported")
    if name == "auto_counts" and auto_set_counts(script) != {
            "nmax": 600, "npr": 50, "ntst": 25}:
        problems.append("auto.set() counts in the script: %r" % auto_set_counts(script))
    exported = sorted(list(d.glob("*.csv")) + list(d.glob("*.mat"))
                      + list(d.glob(UNICODE_DIR + "/*.mat"))
                      + list(d.glob(UNICODE_DIR + "/*.csv")))
    if name == "builder_history":
        original = (ROOT / model).read_bytes()
        if model_file.read_bytes() != original.replace(b".5,", b"2,"):
            problems.append("the last in-place edit should be on disk")
        # A later revision must survive replay and cannot supply its equations.
        replacement = b"x'=-x\ndone\n"
        model_file.write_bytes(replacement)
        for file, rate in (("first.csv", .5), ("second.csv", 1.25), ("third.csv", 2.)):
            path = d / file
            rows = list(csv.DictReader(path.read_text().splitlines())) if path.exists() else []
            expected = 3 / (1 + 2 * math.exp(-rate * 2))
            if len(rows) != 201 or abs(float(rows[-1]["X"]) - expected) > 2e-7:
                problems.append(f"missing or incorrect logistic revision at rate={rate}")
    if name == "builder_source":
        edited = d / "edited.ode"
        expected = model_file.read_bytes().replace(b".5,", b"1.25,").replace(b"x=1", b"x=.75")
        expected = expected.replace(b"dt=.01,total=2", b"dt=.025,total=3")
        expected = expected.replace(b"rate*x*(1-x/carrying)", b"rate * x * (1 - x/carrying) - .1*x")
        if not edited.is_file() or edited.read_bytes() != expected:
            problems.append("the builder should change only the selected source spans")
        if edited.is_file():
            exported.append(edited)
    if name == "builder_inline":
        edited = d / "edited.ode"
        expected = model_file.read_bytes().replace(b"rate = .5, ", b"").replace(b"rate*x", b"(.5)*x")
        if not edited.is_file() or edited.read_bytes() != expected:
            problems.append("the parameter and its expression uses should change together")
        if edited.is_file():
            exported.append(edited)
    if name == "builder_template":
        source = (ROOT / "examples" / "classics" / "oscillator.ode").read_bytes()
        drafts = sorted((d / "XPP Lab").glob("oscillator-untitled-*.ode"))
        if len(drafts) != 2 or any(p.read_bytes() != source for p in drafts):
            problems.append("both new drafts should be independent copies of the shipped source")
        edited = d / "edited.ode"
        if not edited.is_file() or edited.read_bytes() != source.replace(b"-(k*x+c*v)/m", b"-(1.1*k*x+c*v)/m"):
            problems.append("the new template's edited copy is incorrect")
        if edited.is_file():
            exported.append(edited)
    if name in {"builder_blank", "builder_function"}:
        drafts = list((d / "XPP Lab").glob("blank-untitled-*.ode"))
        if len(drafts) != 1 or drafts[0].read_bytes() != b"done\n":
            problems.append("the original blank draft must be created in this session's documents")
    if name == "builder_blank":
        edited = d / "edited.ode"
        expected = b"statex'=-k*statex\npar k=2\ninit statex=3\n@ total=1\naux square=statex*statex\ndone\n"
        if not edited.is_file() or edited.read_bytes() != expected:
            problems.append("the inserted declarations must precede the original terminator")
        if edited.is_file():
            exported.append(edited)
    if not exported:
        problems.append("the commands exported nothing")
    renamed = []
    for p in exported:
        q = p.with_name(p.stem + ".app" + p.suffix)
        p.replace(q)
        renamed.append((q, p))
    env = dict(os.environ, XPPLAB_DOCUMENTS=str(d), PYTHONPATH=str(ROOT / "python" / "src"),
               MPLBACKEND="Agg")
    if engine:
        env["XPPLAB_ENGINE"] = str(engine)
    try:
        r = subprocess.run([sys.executable, str(script)], cwd=d, env=env,
                           capture_output=True, text=True, timeout=timeout,
                           errors="replace")
        if name in ("auto_traversals", "doublezero", "auto_crossing") and not (d / filename).is_file():
            problems.append("the Python replay failed to write the selected plot")
        if name == "builder_history" and model_file.read_bytes() != replacement:
            problems.append("replaying the earlier edits changed the current source")
        if name == "range_trials" and ("Range row 6 not run" not in r.stdout or
                                        "failed {'k': 2.0, 'X': 2.0}" not in r.stdout):
            problems.append("the Python replay lost the failed or unvisited trial")
        if name == "equilibrium_range" and "unresolved ('near_neutral',)" not in r.stdout:
            problems.append("the Python replay lost the unresolved row or its reason")
        if name == "equilibrium_check" and "unresolved EquilibriumEvidence(" not in r.stdout:
            problems.append("the Python replay failed to report the unresolved spectrum")
        if r.returncode != 0:
            tail = "\n    ".join((r.stderr or "").strip().splitlines()[-6:])
            problems.append("the script failed (exit %s):\n    %s" % (r.returncode, tail))
    except subprocess.TimeoutExpired:
        problems.append("the script did not finish within %d s" % timeout)
    for app_csv, py_csv in renamed:
        why = compare(app_csv, py_csv)
        if why:
            problems.append(why)
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--app", type=Path, default=default_app())
    ap.add_argument("--out", type=Path, default=ROOT / "build" / "replay")
    ap.add_argument("--only", help="comma-separated case names")
    ap.add_argument("--timeout", type=int, default=120)
    args = ap.parse_args()
    # Absolute: each script runs in its own case folder.
    args.app, args.out = args.app.resolve(), args.out.resolve()
    if not args.app.exists():
        sys.exit("no app at %s (build it, or give --app)" % args.app)
    engine = engine_of(args.app)
    only = set(args.only.split(",")) if args.only else None
    failed = 0
    for name, model, cmds in CASES:
        if only and name not in only:
            continue
        problems = run_case(args.app, engine, args.out, name, model, cmds,
                            args.timeout)
        print("%-14s %s" % (name, "ok" if not problems else "FAILED"))
        for p in problems:
            print("    " + p)
        failed += bool(problems)
    print("%d case(s) failed" % failed if failed else "all cases repeat exactly")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
