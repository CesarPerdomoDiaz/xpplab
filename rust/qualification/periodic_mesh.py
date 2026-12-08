"""Cross-check periodic meshes and localized special points against analytical models, DOP853 and C AUTO."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np
import scipy
from scipy.integrate import solve_ivp
import xpplab

ROOT = Path(__file__).resolve().parents[2]
PRISM = ROOT / "examples/studies/square-prism-galloping/prism.ode"
VDP = ROOT / "examples/classics/vanderpol.ode"
TAU = 2 * math.pi


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def command(cli, name, path, *flags, partial=False):
    p = subprocess.run([cli,name,path,*map(str,flags)], capture_output=True, timeout=100)
    if p.returncode and not partial:
        raise RuntimeError(f"{name} {path.name}: {p.stderr.decode()} {p.stdout[:350]!r}")
    return json.loads(p.stdout or p.stderr)


def seed_option(nodes):
    return ";".join(",".join(format(x,".17g") for x in row) for row in nodes)


def mesh_summary(r):
    o=r["orbit"]
    return dict(period=r["period"], max_defect=r["residual"], phase_residual=r["phase_residual"],
                iterations=r["iterations"], scaled_condition=r["scaled_condition"], rhs_calls=r["evaluations"],
                residual_history=r["residual_history"], step_factors=r["step_factors"],
                stability=o["stability"], transverse=r["transverse"], final_nodes=len(r["nodes"]),
                source_sha256=r["source_sha256"], jacobian_nonzeros=r["jacobian_nonzeros"])


def radial(cli, temp):
    source=temp/"radial.ode"
    source.write_text("par a=1\ng=a*(x*x+y*y-1)\nx'=g*x-y\ny'=x+g*y\ninit x=1.001,y=0\ndone\n",encoding="ascii")
    cases=[]
    for a in [-25.,-.2,.25,2.5]:
        common=["--param",f"a={a}","--period",6.24,"--tol",1e-10]
        single=command(cli,"periodic",source,*common,"--grid",1024,partial=True)
        record=dict(a=a,analytical_period=TAU,analytical_log_multiplier=2*a*TAU,
                    single={k:single[k] for k in ("error","period","stability","bordered_condition","residual","neutral_flow_error") if k in single},meshes=[])
        for grid,m in [(512,8),(1024,16)]:
            theta=TAU*np.arange(m)/m
            nodes=1.001*np.column_stack((np.cos(theta),np.sin(theta)))
            r=command(cli,"periodic-multiple",source,*common,"--segments",m,"--grid",grid,"--nodes",seed_option(nodes))
            v=mesh_summary(r)
            v.update(grid=grid,segments=m)
            assert abs(v["period"]-TAU)<1e-7
            assert v["max_defect"]<=1e-10
            assert abs(v["transverse"]["log_moduli"][0]-2*a*TAU)<1e-5
            assert v["stability"]==("stable" if a<0 else "unstable")
            record["meshes"].append(v)
        if a==2.5:
            assert "error" in single and record["meshes"][-1]["scaled_condition"]<1000
        cases.append(record)
    m=8
    nodes=1.001*np.column_stack((np.cos(TAU*np.arange(m)/m),np.sin(TAU*np.arange(m)/m)))
    r=command(cli,"periodic-collocation",source,"--param","a=-.2","--period",6.2,"--grid",512,
        "--segments",m,"--refinements",3,"--nodes",seed_option(nodes),"--tol",1e-11)
    assert r["termination"]=="completed"
    levels=r["refinement"]
    for a,b in zip(levels,levels[1:]):
        assert abs(a["period"]-TAU)>12*abs(b["period"]-TAU)
        assert a["off_node_defect"]>6*b["off_node_defect"]
    return dict(source_sha256=sha(source),cases=cases,collocation=dict(levels=levels,integrated_defect=r["integrated_defect"]))


def relaxation(cli):
    cases=[]
    for mu,m,grid in [(1.,8,512),(5.,16,2048),(12.,32,4096),(12.,32,8192)]:
        def rhs(t,state):
            x,y=state
            return [y,mu*(1-x*x)*y-x]
        def maximum(t,state):
            return state[1]
        maximum.direction=-1
        ref=solve_ivp(rhs,[0,320],[2,0],method="DOP853",events=maximum,rtol=3e-12,atol=2e-13)
        assert ref.success
        times=ref.t_events[0]
        T=times[-1]-times[-2]
        seed=ref.y_events[0][-2]
        def extended(t,z):
            return [*rhs(t,z[:2]),mu*(1-z[0]**2)]
        exact=solve_ivp(extended,[0,T],np.r_[seed,0.],method="DOP853",dense_output=True,rtol=2e-12,atol=1e-13)
        assert exact.success
        nodes=exact.sol(np.arange(m)*T/m)[:2].T
        base=["--period",T*1.001,"--param",f"mu={mu}","--grid",grid,"--tol",1e-9,
              "--initial",f"x={seed[0]}","--initial",f"y={seed[1]}"]
        single=command(cli,"periodic",VDP,*base,partial=True)
        multi=command(cli,"periodic-multiple",VDP,*base,"--segments",m,"--nodes",seed_option(nodes))
        assert multi["termination"]=="completed" and abs(multi["period"]-T)<3e-5
        samples=np.array(multi["orbit"]["samples"])
        # Alignment uses the reported first state; the phase plane is fixed at that node.
        independent=solve_ivp(rhs,[0,multi["period"]],multi["nodes"][0],method="DOP853",
            t_eval=multi["orbit"]["times"],rtol=2e-12,atol=1e-13)
        assert independent.success
        error=float(np.max(abs(independent.y.T-samples)))
        logmu=float(exact.y[2,-1])
        if mu == 12 and grid == 4096:
            assert error < .003 and abs(multi["transverse"]["log_moduli"][0]-logmu) < .001
        else:
            assert error<3e-4 and abs(multi["transverse"]["log_moduli"][0]-logmu)<2e-4, (mu,error,multi["transverse"]["log_moduli"][0],logmu)
        if mu == 12 and grid == 8192:
            assert error < cases[-1]["full_grid_error"]/10
        case=dict(mu=mu,source_sha256=sha(VDP),dop853_period=T,dop853_log_multiplier=logmu,
                  full_grid_error=error,grid=grid,multiple=mesh_summary(multi),
                  single={k:single[k] for k in ("error","period","residual","multipliers","neutral_error","stability") if k in single})
        if mu<=5:
            cells=16 if mu==1 else 32
            nodes=exact.sol(np.arange(cells)*T/cells)[:2].T
            coll=command(cli,"periodic-collocation",VDP,*base,"--segments",cells,
                "--refinements",2,"--nodes",seed_option(nodes),partial=True)
            assert coll["termination"]=="completed" and len(coll["refinement"])==3
            # The sharper relaxation orbit has a larger uniform-mesh defect.
            assert abs(coll["period"]-T)<(1e-4 if mu==1 else .015)
            case["collocation"]=dict(refinement=coll["refinement"],integrated_defect=coll["integrated_defect"])
        cases.append(case)
    return cases


def transverse_controls(cli,temp):
    family=temp/"neutral_family.ode"
    family.write_text("g=1-x*x-y*y\nx'=g*x-y\ny'=g*y+x\nz'=0\ninit x=1,z=.2\ndone\n",encoding="ascii")
    theta=TAU*np.arange(8)/8
    data=[]
    for path,a,extra,expected in [
        (family,1.,np.full((8,1),.2),[1.,math.exp(-2*TAU)]),
        (ROOT/"tools/wasm_probe/fixtures/torus.ode",.2,np.zeros((8,2)),
         [math.exp(-.4*TAU),np.exp(1j*TAU*(math.sqrt(2)-1)),np.exp(-1j*TAU*(math.sqrt(2)-1))])]:
        pars=[] if path==family else ["--param","a=.2","--initial",f"x={math.sqrt(a)}"]
        nodes=np.column_stack((math.sqrt(a)*np.cos(theta),math.sqrt(a)*np.sin(theta),extra))
        r=command(cli,"periodic-multiple",path,*pars,"--period",TAU,"--segments",8,
                  "--grid",1024,"--tol",1e-8,"--nodes",seed_option(nodes))
        v=mesh_summary(r)
        modes=[complex(*pair) for pair in v["transverse"]["multipliers"]]
        assert len(modes)==len(expected) and v["stability"]=="unresolved"
        assert max(min(abs(x-y) for y in modes) for x in expected)<2e-7
        if path==family: assert v["scaled_condition"] is None
        data.append(dict(name=path.stem,reference=[[float(x.real),float(x.imag)] for x in expected],native=v))
    return data


def special_points(cli,temp):
    radial=temp/"cycle-fold.ode"
    radial.write_text("par a=.09\ng=a-(x*x+y*y-1)^2\nx'=g*x-y\ny'=x+g*y\ninit x=.8366600265,y=0\ndone\n",encoding="ascii")
    configs=[
        ("radial_fold",radial,"a",.09,"x",math.sqrt(.7),-.02,30,"fold",[0.]),
        ("square_prism",PRISM,"wind",45.,"q",4.5,.25,170,"fold",None),
        ("period_doubling",ROOT/"tools/wasm_probe/fixtures/period_doubling.ode","a",.12,"x",math.sqrt(.12),.007,25,"period_doubling",[.16]),
        ("torus",ROOT/"tools/wasm_probe/fixtures/torus.ode","a",.15,"x",math.sqrt(.15),.009,25,"torus",[.2])]
    result=[]
    for name,path,par,val,x,initial,ds,count,kind,analytical in configs:
        auto=[]
        if name!="radial_fold":
            with xpplab.load(path) as model:
                hb=model.auto.equilibria(par).first("HB")
                branch=model.auto.continue_from(hb,"periodic",**({"normmax":45} if name=="square_prism" else {}))
                auto=[dict(parameter=p.value,period=p.period) for p in branch.special(
                    {"fold":"LP","period_doubling":"PD","torus":"TR"}[kind])]
        r=command(cli,"periodic-branch",path,"--period",TAU,"--param",f"{par}={val}","--initial",f"{x}={initial}",
                  "--vary",par,"--ds",ds,"--steps",count,"--grid",128)
        points=r["special_points"]; ref=analytical if analytical is not None else [p["parameter"] for p in auto]
        assert r["termination"]=="completed" and len(points)==len(ref)
        for i,(p,want) in enumerate(zip(points,ref)):
            assert p["status"]=="localized" and p["kind"]==kind
            q=p["refined"]
            assert abs(q["parameter"]-want)<(4e-5 if name=="square_prism" else 2e-8)
            assert abs(q["test_value"])<1e-6 and q["residual"]<2e-9
            if auto: assert abs(q["period"]-auto[i]["period"])<1e-5
        result.append(dict(name=name,source_sha256=sha(path),stock_auto=auto,analytical=analytical,
                           base_grid=128,refined_grid=256,arclength=ds,point_count=count,special_points=points))
    return result


def main():
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("--cli",type=Path,required=True)
    args.add_argument("--engine",type=Path,required=True)
    args.add_argument("--out",type=Path,required=True)
    a=args.parse_args()
    os.environ["XPPLAB_ENGINE"]=str(a.engine.resolve())
    with tempfile.TemporaryDirectory() as work:
        result=dict(schema=1,rust_cli_sha256=sha(a.cli),c_engine_sha256=sha(a.engine),scipy=scipy.__version__,
                    radial=radial(a.cli,Path(work)),relaxation=relaxation(a.cli),
                    transverse_controls=transverse_controls(a.cli,Path(work)),special_points=special_points(a.cli,Path(work)))
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print("Verified analytical cycles, relaxed DOP853 orbits and localized C AUTO crossings.")


if __name__=="__main__":
    main()

