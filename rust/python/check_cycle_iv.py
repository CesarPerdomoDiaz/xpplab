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


def main():
    reports = []
    summaries = []
    for transport in ("native", "cli"):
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
        with xs.Model.from_text(EVENT, backend="rust", transport=transport) as model:
            result = model.run(method="dopri5")
            d = result.diagnostics
            assert d["status"] == "event" and d["event_count"] == 1 and d["accepted_steps"] > 0
            assert abs(d["achieved_time"]-.37) < 1e-7 and result.t[-1] <= d["achieved_time"]
            summaries.append((d["event"], d["event_count"], d["achieved_time"], list(result.t)))
            try:
                model.run(method="bs32")
            except xs.EngineError:
                pass
            else:
                raise AssertionError("unqualified hybrid method accepted")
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
            event=session.simulate(EVENT,values={"meth":"dopri5"},backend="rust",storage="grow")
            assert event["diagnostics"]["event_count"] == 1 and event["termination"]=="event"
    print(json.dumps({"period":reports[0][0]["period"],"branch_points":len(reports[0][1]["points"]),
                      "event_time":summaries[0][2],"source_editor":"revision, history and independent model verified"}))


if __name__ == "__main__":
    main()
