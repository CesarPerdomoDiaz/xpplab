"""Independent NumPy and SciPy checks of the installed Rust scientific studies."""
import math
import numpy as np
from scipy import signal
import xpplab as xs


def verify(transport):
    src = "par k=1\nx'=y\ny'=-k*x\ninit x=1,y=0\ndone"
    with xs.Model.from_text(src, backend="rust", transport=transport) as model:
        # Binary64 physical samples are also independently checked against the exact ODE.
        r = model.trajectory_statistics("x","y",steps=512,dt=.03125,bins=13,max_lag=19,frequencies=[0,.125,.25])
        x, y, t = map(np.array,(r["x_samples"], r["y_samples"], r["times"]))
        np.testing.assert_allclose(x, np.cos(t),rtol=0,atol=2e-7)
        np.testing.assert_allclose(y,-np.sin(t),rtol=0,atol=2e-7)
        np.testing.assert_allclose(r["mean"],[x.mean(),y.mean()],rtol=0,atol=1e-14)
        np.testing.assert_allclose(r["population_variance"], [x.var(),y.var()],rtol=1e-12)
        np.testing.assert_allclose(r["population_covariance"], np.cov(x,y,bias=True)[0,1],rtol=1e-12)
        xc,yc = x-x.mean(),y-y.mean()
        n=len(x)
        reference=signal.correlate(yc,xc,method="direct")[n-1:n+19]/np.sqrt(np.dot(xc,xc)*np.dot(yc,yc))
        np.testing.assert_allclose(r["cross_correlation"], reference,atol=1e-14)
        ac=signal.correlate(xc,xc,method="direct")[n-1:n+19]/np.dot(xc,xc)
        np.testing.assert_allclose(r["autocorrelation"],ac,atol=1e-14)
        count,edges=np.histogram(x,bins=13)
        np.testing.assert_array_equal(r["histogram_counts"],count)
        np.testing.assert_allclose(r["histogram_edges"],edges,atol=1e-15)
        peaks=signal.find_peaks(x)[0]
        np.testing.assert_allclose(r["maxima"],np.column_stack((t[peaks],x[peaks])))
        np.testing.assert_allclose(r["peak_return_map"],np.column_stack((x[peaks[:-1]],x[peaks[1:]])))
        for v in r["fourier"]:
            ref=xc @ np.exp(-2j*np.pi*v["frequency"]*t)/n
            np.testing.assert_allclose(complex(v["real"],v["imaginary"]),ref,atol=1e-13)
        cv=model.convergence_study(steps=16,dt=.125,levels=4)
        assert all(3.9<level["observed_order"]<4.1 for level in cv["levels"][2:])
        for kind,name,samples in [("parameter","k",[.25,1,4]),("initial","x",[-2,0,1])]:
            result=model.trajectory_study(name,samples,kind=kind,steps=128,dt=1/128)
            assert result["termination"]=="completed"
            for v,trial in zip(samples,result["trials"]):
                ref=math.cos(math.sqrt(v)) if kind=="parameter" else v*math.cos(1)
                assert abs(trial["endpoint"][0]-ref)<3e-9 and trial["observations"]==129
        assert model.get("k")==1 and model.get("x")==1
        with model.fork() as configured:
            configured.set(dt=.125,t0=2,meth="euler",bound=7)
            actual=configured.trajectory_statistics("x",steps=4)
            assert actual["times"]==[2,2.125,2.25,2.375,2.5] and actual["method"]=="euler" and actual["bound"]==7
        const=model.trajectory_statistics("x",at={"x":0,"y":0},steps=4)
        assert const["autocorrelation"]==[None]*5 and const["histogram_counts"]==[5]
        try:
            model.convergence_study(steps=8000,levels=6)
        except xs.EngineError:
            pass
        else:
            raise AssertionError("oversized convergence request succeeded")
    with xs.Model.from_text("par r=0\nx'=r\n@ bound=2\ninit x=0\ndone",backend="rust",transport=transport) as stop:
        study=stop.trajectory_study("r",[.1,100,.2],dt=.1,steps=10)
        assert study["termination"]=="partial" and [v["termination"] for v in study["trials"]]==["completed","bound","completed"]
    print(transport,"moments, correlation, extrema, histogram, Fourier, convergence and independent trials passed")


if __name__=="__main__":
    for transport in ("native","cli"):
        verify(transport)
