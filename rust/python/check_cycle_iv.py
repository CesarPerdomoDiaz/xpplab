"""Run against the installed package on each platform."""
import csv
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
import tempfile

import numpy as np
import xpplab as xs
from xpplab.mcp.session import Session

SOURCE = "par mu=1\nx'=mu*x-y-(x*x+y*y)*x\ny'=x+mu*y-(x*x+y*y)*y\ninit x=1,y=0\ndone\n"
EVENT = "x'=1\nglobal 1 x-.37 {arret=1}\n@ dt=.1,total=1\ndone\n"


TABLE = "par a=2,b=1\nf(z)=sqrt(a-b)+z\ntable tab % 3 0 2 f(t)\nx'=a+tab(0)\ninit x=1\nset move {a=-1,b=-5}\n@ dt=.1,total=.2\ndone"


def check_tables(transport, frozen):
    source = TABLE.replace("@ dt=", "@ autoeval=0,dt=") if frozen else TABLE
    with xs.Model.from_text(source, backend="rust", transport=transport) as model, model.fork() as original:
        assert model.rhs()[0] == 3
        # Changing a alone is outside sqrt's domain, but the complete set is valid.
        model.apply_set("move")
        expected = 0 if frozen else 1
        assert model.get("a") == -1 and model.get("b") == -5 and model.rhs()[0] == expected
        with model.fork() as snapshot:
            if frozen:
                model.set(a=-10, b=1)
                assert model.rhs()[0] == -9
            else:
                try:
                    model.set(x=33, a=-10, b=1, total=55)
                except xs.EngineError:
                    pass
                else:
                    raise AssertionError("invalid active table update succeeded")
                assert [model.get(k) for k in ("x", "a", "b", "total")] == [1, -1, -5, .2]
                assert model.rhs()[0] == expected
            assert snapshot.rhs()[0] == expected
            assert abs(snapshot.run()["X"][-1] - (1 + .2 * expected)) < 1e-12
            assert original.rhs()[0] == 3 and snapshot.source_sha256 == original.source_sha256


def main():
    qualrk_source = "x'=-x\ninit x=1\n@ meth=q,dt=.25,total=1,tol=1e-8,dtmin=1e-11,nout=3\ndone"
    reports = []
    summaries = []
    for transport in ("native", "cli"):
        with xs.Model.from_text(qualrk_source, backend="rust", transport=transport) as model:
            assert model.get("meth")=="qualrk" and model.get("nout")==1
            for options, tol in (({}, 1e-8), ({"method":"qualrk4","tol":1e-9,"dtmin":1e-10,"nout":4}, 1e-9)):
                sol = model.run(**options)
                report = sol.diagnostics
                assert report["method"]=="qualrk" and report["nout"]==1 and report["tol"]==tol
                assert report["dtmin"]==(1e-10 if options else 1e-11)
                assert np.max(np.abs(sol["X"]-np.exp(-sol.t))) < 2e-8 and len(sol)==5
            for options in ({"rtol":1e-6}, {"method":"rk4","tol":1e-7}):
                try:
                    model.run(**options)
                except ValueError:
                    pass
                else:
                    raise AssertionError("method-incompatible tolerance accepted")
        for frozen in (False, True):
            check_tables(transport, frozen)
        with xs.Model.from_text(SOURCE, backend="rust", transport=transport) as model:
            orbit = model.periodic_orbit(6.28)
            assert orbit["backend"] == "rust" and orbit["source_sha256"] == hashlib.sha256(SOURCE.encode()).hexdigest()
            assert orbit["transport"] == transport and orbit["method"] == "phase_fixed_single_shooting_rk4"
            assert orbit["stability"] == "stable" and abs(orbit["period"]-2*math.pi) < 1e-6
            assert orbit["residual"] < 1e-9 and orbit["neutral_error"] < 1e-6
            assert abs(orbit["multipliers"][1-orbit["neutral_index"]][0] - math.exp(-4*math.pi)) < 1e-9
            assert len(orbit["times"]) == len(orbit["samples"]) == 257
            branch = model.periodic_branch("mu", 6.28, .05, 5)
            assert branch["method"] == "pseudo_arclength_single_shooting_rk4"
            assert branch["termination"] == "completed" and len(branch["points"]) == 5
            for point in branch["points"]:
                assert abs(point["maxima"][0]**2-point["parameter"]) < 1e-6
            reports.append([{k:v for k,v in obj.items() if k != "transport"} for obj in [orbit, branch]])
        ui_source='"Note with original Case\npar mu=1\nset view {mu=4,xplot=x}\nx\'=mu\ndone'
        with xs.Model.from_text(ui_source,backend="rust",transport=transport) as model:
            assert model.interactive_sets == {"view": "mu=4,xplot=x"}
            assert model.interactive_notes == ('"Note with original Case',)
            assert model.rhs()[0] == 1
        with xs.Model.from_text(EVENT, backend="rust", transport=transport) as model:
            result = model.run(method="dopri5")
            d = result.diagnostics
            assert d["event_mode"] == "dopri5_dense"
            assert d["status"] == "event" and d["event_count"] == 1 and d["accepted_steps"] > 0
            assert abs(d["achieved_time"]-.37) < 1e-7 and result.t[-1] <= d["achieved_time"]
            summaries.append((d["event"], d["event_count"], d["achieved_time"], list(result.t)))
            try:
                model.run(method="bs32")
            except xs.EngineError:
                pass
            else:
                raise AssertionError("unqualified hybrid method accepted")
        with xs.Model.from_text(EVENT.replace("arret=1","x=0"),backend="rust",transport=transport) as model:
            hist=model.run(event_mode="xppaut8")
            assert hist.diagnostics["event_mode"]=="xppaut8_secant" and hist.diagnostics["event_count"]==2
            assert len(hist)==11 and abs(hist["X"][-1]-.26)<1e-7
            refined=model.run(event_mode="refined")
            assert refined.diagnostics["event_mode"]=="rk4_refined"
        with xs.Model.from_text("x'=1\n@ dt=.1,total=1,maxstor=3\ndone",backend="rust",transport=transport) as model:
            try:
                model.run()
            except xs.EngineError as e:
                assert e.diagnostics["status"] == "storage_limit"
            else:
                raise AssertionError("bounded model unexpectedly completed")
            sol=model.run(storage="grow")
            assert len(sol) == 11 and sol.diagnostics["storage"]=="grow"
            try:
                model.run(storage="grow", maxstor=20)
            except ValueError:
                pass
            else:
                raise AssertionError("conflicting storage policies accepted")
    assert reports[0] == reports[1] and summaries[0] == summaries[1]
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/"edited.ode"
        original=b"par k=2\r\nx'=k*x\r\ninit x=1\r\ndone\r\n"
        with xs.SourceDocument(original) as doc:
            assert doc.revision == 0 and doc.references("k") and doc.items()[0]["kind"] == "Parameter"
            with doc.compile() as old:
                doc.expression("x","-k*x",expected_revision=0)
                expected=original.replace(b"'=k", b"'=-k")
                assert doc.snapshot() == expected
                try:
                    doc.rename("k","q",expected_revision=0)
                except xs.EngineError:
                    pass
                else:
                    raise AssertionError("stale edit accepted")
                assert doc.undo()["revision"] == 2 and doc.snapshot() == original
                doc.redo()
                doc.rename("k","rate")
                doc.save(path)
                assert path.read_bytes() == expected.replace(b"k",b"rate")
                with doc.compile() as current:
                    assert old.rhs()[0] == 2 and current.rhs()[0] == -2
                    assert current.source_sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
                try:
                    doc.expression("x","undefined")
                except xs.EngineError:
                    assert doc.snapshot() == path.read_bytes()
                else:
                    raise AssertionError("uncompilable expression committed")
        with xs.SourceDocument(b"done\r\n") as new:
            new.insert("x'=0")
            new.insert("par k=2")
            new.insert("aux rate=k*x")
            new.expression("x","k")
            assert new.snapshot().count(b"\r\n") == 4
            with new.compile() as model:
                assert model.rhs()[0] == 2 and model.columns[-1] == "RATE"
        opaque=original.replace(b"done", b"special unsupported stuff\r\ndone") + b"\xff\x00"
        with xs.SourceDocument(opaque) as doc:
            doc.set_number("parameter","k",3)
            assert doc.snapshot() == opaque.replace(b"k=2",b"k=3")
            doc.undo()
            assert doc.snapshot() == opaque
        with closing(Session()) as session:
            orbit=session.limit_cycle(SOURCE,backend="rust",period=6.28)
            branch=session.continuation(SOURCE,backend="rust",action="periodic",parameter="mu",
                                        settings={"period":6.28,"ds":.05,"nmax":5})
            assert orbit["period"] == reports[0][0]["period"] and orbit["points"]==257
            with open(orbit["csv"], newline="") as stream:
                assert len(list(csv.reader(stream)))==258
            assert branch["points"]==reports[0][1]["points"]
            for obj in (orbit,branch):
                scope={}
                exec(obj["python"],scope)
                try:
                    assert scope["report"]["source_sha256"]==obj["source_sha256"]
                finally:
                    scope["m"].close()
            q = session.simulate(qualrk_source, values={"meth":"qualrk4","tol":2e-8}, backend="rust")
            assert q["diagnostics"]["method"]=="qualrk" and q["diagnostics"]["tol"]==2e-8
            coupled = session.simulate(TABLE, values={"a": -1, "b": -5}, backend="rust")
            baseline = session.simulate(TABLE, backend="rust")
            for run, endpoint in ((coupled, 1.2), (baseline, 1.6)):
                with open(run["csv"], newline="") as stream:
                    assert abs(float(list(csv.reader(stream))[-1][1]) - endpoint) < 1e-12
            event=session.simulate(EVENT,values={"meth":"dopri5"},backend="rust",storage="grow")
            assert event["diagnostics"]["event_count"] == 1 and event["termination"]=="event"
    print(json.dumps({"period":reports[0][0]["period"],"branch_points":len(reports[0][1]["points"]),
                      "event_time":summaries[0][2],"dynamic_tables":"native, CLI and MCP coupled updates and frozen samples","source_editor":"revision, history and independent model verified"}))


if __name__ == "__main__":
    main()
