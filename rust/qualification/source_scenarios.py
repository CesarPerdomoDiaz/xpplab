"""Independent scientific controls for source-level events, stochastic processes, delay and tables."""
import argparse
from contextlib import contextmanager
import io
import json
import math
import os
from pathlib import Path
import tempfile

import numpy as np

from compare import ROOT, STOCK, command, sha, stock_rows, xpplab


@contextmanager
def working_directory(directory):
    previous = Path.cwd()
    try:
        os.chdir(directory)
        yield
    finally:
        os.chdir(previous)


def native(executable, model, options=(), **kwargs):
    p = command([executable, "run", model, *options], **kwargs)
    return np.loadtxt(io.StringIO(p.stdout), delimiter=",", skiprows=1, ndmin=2)


def stats(native, reference):
    if reference.shape != native.shape:
        return {"shape": [list(native.shape), list(reference.shape)]}
    delta = np.abs(native-reference)
    return dict(binary32_equal=bool(np.array_equal(native.astype("f4"), reference.astype("f4"))),
                max_time_abs=float(delta[:, 0].max()), max_state_aux_abs=float(delta[:, 1:].max()),
                endpoint_state_aux_abs=float(delta[-1, 1:].max()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ["rust", "engine", "stock80", "stock842", "output"]:
        p.add_argument("--"+arg, required=True, type=Path)
    args = p.parse_args()
    binaries = {k:v.resolve(strict=True) for k,v in vars(args).items() if k != "output"}
    report = dict(binary_sha256={k:sha(v) for k,v in binaries.items()}, upstream_revisions=STOCK, cases={})
    rust, engine = binaries["rust"], binaries["engine"]
    with tempfile.TemporaryDirectory() as work:
        directory = Path(work)

        def replay(label, source, analytical=None, resources=None):
            path = directory / (label + ".ode")
            path.write_text(source, encoding="utf-8", newline="\n")
            resources = resources or {}
            for name, value in resources.items():
                (directory / name).write_text(value, encoding="utf-8", newline="\n")
            environment = dict(os.environ, XPPLAB_RUST_RESOURCE_DIR=str(directory))
            table = native(rust, path, env=environment)
            with working_directory(directory), xpplab.load(path, engine_library=engine) as model:
                sol = model.run()
                c = np.column_stack([sol[name] for name in sol.columns])
            result = dict(source_sha256=sha(path), rows=len(table), c_status=sol.diagnostics["status"],
                          native_vs_c=stats(table,c), stock_vs_c={})
            for name in STOCK:
                reference = stock_rows(binaries[name], path, work, resources)
                result["stock_vs_c"][name] = stats(reference, c)
            if analytical:
                result.update(analytical(table))
            if resources:
                result["resource_sha256"] = {name:sha(directory/name) for name in resources}
            report["cases"][label] = result
            return table, c

        for stage in (0,1):
            for dt in (0.25,0.125,0.0625):
                source = f"x'=exp(1)*delay(x,1)\nx(0)=exp(t)\ninit x=1\n@ delay=2,ddehist={stage},dt={dt},total=3\ndone\n"
                replay(f"exponential_stage{stage}_dt{dt}", source,
                       lambda a:dict(max_abs_vs_exp=float(np.max(np.abs(a[:, 1]-np.exp(a[:, 0]))))))

        # A discontinuous initial history. The value at zero is one and negative times are zero.
        source = "x'=delay(x,1)\nx(0)=0\ninit x=1\n@ delay=2,ddehist=1,dt=.03125,total=2\ndone\n"
        replay("history_jump", source, lambda a:dict(max_abs_vs_method_of_steps=float(np.abs(
            a[:,1]-(1+np.maximum(0,a[:,0]-1))).max())))

        fixture = "table sample % 5 -1 1 (t*t)\nx'=sample(t)\n@ t0=-2,dt=.125,total=4\ndone\n"
        replay("uniform_table_extrapolation",fixture)
        replay("included_parameter_and_file_table",
               "#include rates.inc\ntable tab input.dat\nx'=gain*tab(t)\n@ t0=-2,dt=.125,total=4\ndone\n",
               resources={"rates.inc":"par gain=2\n#done\n", "input.dat":"3\n-1\n1\n-2\n0\n2\n"})
        path = ROOT/"examples/classics/bouncing_ball.ode"
        replay("bouncing_ball",path.read_text(encoding="utf-8"))
        clock = "x'=1\nn'=0\nglobal 1 x-.37 {x=0;n=n+1}\n@ dt=.03125,total=10\ndone\n"
        replay("clock",clock,lambda a:dict(resets=int(a[-1,2]),expected_resets=math.floor(10/.37),
                                            final_phase_error=abs(float(a[-1,1])-10%0.37)))

        # Change only controls and add an observational counter to the original duck equations.
        original = (ROOT/"engine/xppaut/ode/duck.ode").read_text(encoding="utf-8")
        for dt in (0.02,0.01):
            source = original.replace("global 1 x-xdip {xdot=0;mu=mutot}",
                                      "dips'=0\nglobal 1 x-xdip {xdot=0;mu=mutot;dips=dips+1}")
            source = source.replace("meth=qualrk,dt=1,total=1000",f"meth=rungekutta,dt={dt},total=1000,nout=10,maxstor=12000")
            label = f"duck_rk4_dt{dt}"
            a, c = replay(label,source)
            def observed(arr):
                return arr[1:,0][np.diff(arr[:,-1])>0]
            ar, cr = observed(a), observed(c)
            report["cases"][label].update(native_count=len(ar), c_count=len(cr), observation_interval=10*dt,
                                           first_recorded_dip=[float(ar[0]),float(cr[0])],
                                           last_recorded_dip=[float(ar[-1]),float(cr[-1])])

        # Use complete reaction observations to test count conservation and waiting-time variation.
        source = "r1=1\nr2=3\nspecial z=gill(0,r1,r2)\ntr'=tr+z(0)\na'=a+z(1)\nb'=b+z(2)\n@ meth=discrete,total=20000,maxstor=20001,bound=100000\ndone\n"
        def reactions(a):
            waits = np.diff(a[:,1])
            return dict(channel_one_fraction=float(a[-1,2]/20000), expected_channel_one_fraction=.25,
                        mean_wait=float(waits.mean()), variance_wait=float(waits.var(ddof=1)),
                        expected_mean_wait=.25, expected_variance_wait=.0625,
                        max_count_conservation_error=float(np.abs(a[:,2]+a[:,3]-a[:,0]).max()))
        replay("constant_propensities", source, reactions)

        ou = ROOT/"examples/classics/ornstein_uhlenbeck.ode"
        replay("ornstein_uhlenbeck",ou.read_text(encoding="utf-8"))
        # Use separate seeds and fresh processes. The Rust suite also checks reordered parallel replay.
        endpoints = np.array([native(rust,ou,["--seed",str(seed),"--nout","500"])[-1,1] for seed in range(1,513)])
        a = .99
        report["ou_ensemble"] = dict(seeds=[1,512],dt=.01,steps=500,mean=float(endpoints.mean()),
                                     variance=float(endpoints.var(ddof=1)),expected_euler_mean=2*a**500,
                                     expected_euler_variance=.25*.01*(1-a**1000)/(1-a*a))
    cases = report["cases"]
    for label in ["constant_propensities","ornstein_uhlenbeck","uniform_table_extrapolation","included_parameter_and_file_table"]:
        if not cases[label]["native_vs_c"]["binary32_equal"]:
            raise RuntimeError(f"{label} diverged at C storage precision")
    for stage in (0,1):
        errors = [cases[f"exponential_stage{stage}_dt{dt}"]["max_abs_vs_exp"] for dt in (.25,.125,.0625)]
        if not errors[0] > errors[1] > errors[2] or (stage and errors[2]>1e-5):
            raise RuntimeError(f"delay refinement regressed: {errors}")
    if cases["clock"]["final_phase_error"]>1e-11 or cases["clock"]["resets"]!=27:
        raise RuntimeError("analytical reset clock diverged")
    if any(cases[f"duck_rk4_dt{dt}"][k]!=3 for dt in (.02,.01) for k in ("native_count","c_count")):
        raise RuntimeError("drinking duck dip-count regression")
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")


if __name__ == "__main__":
    main()
