"""Use the loaded XPPAUT parser and RHS, including function and fixed-variable scope."""
from pathlib import Path
import subprocess
import sys
import tempfile


probe, lecar = sys.argv[1:]
subprocess.run([probe, lecar, "1"], check=True)
cases = {
    "polynomial": (1, "x'=y\ny'=a*x-x^3"),
    "nested": (1, "f(t)=t*t\ng(z)=f(z)+1\ns=g(x)\nx'=y\ny'=a*s"),
    "auxiliary_time": (1, "x'=y\ny'=-x\naux clock=t"),
    "neutral_center": (1, "x'=y\ny'=-x"),
    "third_state": (0, "x'=y\ny'=-x\nz'=0"),
    "forced": (0, "x'=y\ny'=a*x+sin(t)"),
    "hidden_time": (0, "f(z)=z+t\ns=f(x)\nx'=y\ny'=a*s"),
    "external_input": (0, "x'=y+mouse_x\ny'=-x"),
    "reset": (0, "x'=y\ny'=-x\nglobal -1 x {y=2*y}"),
    "history": (0, "x'=y\ny'=delay(x,1)\n@ delay=1"),
    "map": (0, "x(t+1)=y\ny(t+1)=a*x"),
    "noise": (0, "wiener eta\nx'=y+eta\ny'=-x"),
    "conditional": (0, "x'=y\ny'=if(x>0)then(-x)else(x)"),
    "cusp": (0, "f(z)=abs(z)\nx'=y\ny'=f(x)"),
    "fractional_power": (0, "x'=y\ny'=x^1.5"),
    "variable_denominator": (0, "x'=a/y\ny'=-x"),
}
with tempfile.TemporaryDirectory() as work:
    for name, (expected, equations) in cases.items():
        path = Path(work, name + ".ode")
        path.write_text(f"par a=1\n{equations}\ndone\n", encoding="ascii")
        subprocess.run([probe, str(path), str(expected)], cwd=work, check=True)
