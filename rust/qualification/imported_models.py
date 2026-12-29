"""Run unchanged SBML translations against official data and NeuroML point cells against C."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

import numpy as np
from compare import ROOT,sha,xpplab
sys.path.insert(0,str(ROOT/"tools"))
from import_observations import require_trajectory
from sbml_scope import inventory
from sbml_conformance import compare_case
from xpplab.rust import RustModel
from xpplab.sbml import _compile_sbml


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ["suite","library","engine","output"]:
        parser.add_argument("--"+key,type=Path,required=True)
    args=parser.parse_args()
    os.environ["XPPLAB_ENGINE"]=str(args.engine.resolve())
    os.environ["XPPLAB_RUST_LIBRARY"]=str(args.library.resolve())
    report=dict(binaries={k:sha(getattr(args,k)) for k in ("engine","library")},
                suite_revision="cf38585fac5de8e0e90112febb62851ee2181816", sbml={},neuroml={})
    for case,record in inventory(args.suite).items():
        if record["refusals"]:
            continue
        path=args.suite/case/f"{case}-sbml-l3v2.xml"
        translation=_compile_sbml(path)
        res=report["sbml"][case]=dict(translation="accepted",xml_sha256=sha(path),
                source_sha256=hashlib.sha256(translation.source.encode()).hexdigest())
        try:
            model=RustModel.from_text(translation.source,transport="native",rust_library=args.library)
        except (ValueError,xpplab.EngineError) as exc:
            res.update(result="source-refusal",error=str(exc))
            continue
        with model:
            def simulate(source,dt,end,capacity):
                return model.run(meth="dopri5",rtol=1e-10,atol=1e-12,bound=1e30,
                                 dt=dt,total=end,maxstor=capacity)
            try:
                error=compare_case(path.parent,case,translation,simulate,backend="rust",report=res)
                res.update(result="official-tolerance-pass",max_absolute_error=error)
            except (ValueError,KeyError,xpplab.EngineError) as exc:
                res.update(result="trajectory-failure",error=str(exc))
    report["sbml_counts"]=dict(Counter(r["result"] for r in report["sbml"].values()))
    # Use the same XML fixtures as the qualified dimensional C tests.
    sys.path.insert(0,str(ROOT/"python/tests"))
    from test_neuroml_point_cells import document,REF,RS,IB
    with tempfile.TemporaryDirectory() as work:
        for label,kind,params,current in [("iaf-ref","iafRefCell",REF,250),
                    ("iz2007-rs","izhikevich2007Cell",RS,200),("iz2007-ib","izhikevich2007Cell",IB,500)]:
            xml=document(Path(work)/(label+".nml"),kind,params)
            path=xml.with_suffix(".ode")
            with xpplab.import_model(xml,format="neuroml-point-cell",current_pa=current,out=path,
                                     backend="rust") as native, xpplab.load(path) as reference:
                c=reference.run()
                y=native.run(event_mode="xppaut8")
                times=np.arange(10001)*0.01
                require_trajectory(c,times,backend="native",method="rungekutta",atol=1e-5)
                require_trajectory(y,times,backend="rust",method="rk4",atol=1e-5)
                if c.columns!=y.columns:
                    raise ValueError(f"{label}: C/Rust columns differ")
                a=np.column_stack([y[k] for k in c.columns])
                b=np.column_stack([c[k] for k in c.columns])
                equal=np.array_equal(a.astype("f4"),b.astype("f4"))
                report["neuroml"][label]=dict(xml_sha256=sha(xml),source_sha256=sha(path),
                    rows=len(a),columns=c.columns,observations=int(a.size),
                    spikes=float(y["spikes"][-1]),binary32_equal=bool(equal))
                if not equal:
                    raise ValueError(f"{label}: C/Rust trajectory regression")
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")
    print(report["sbml_counts"],report["neuroml"].keys())
    if report["sbml_counts"]!={"official-tolerance-pass":292}:
        raise ValueError("the original SBML reference inventory or its native execution changed")


if __name__=="__main__":
    main()
