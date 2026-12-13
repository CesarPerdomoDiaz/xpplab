"""Compare native Goodwin criticality and its switched orbit with analytic derivatives and SciPy."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp
from scipy.linalg import eig

from periodic import ROOT, run, sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rust", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    path = ROOT / "examples/classics/goodwin.ode"
    s = 4**0.1
    a = 5*s
    # Series division for f(s+z) = a/(1+(s+z)^10).
    den = [1+s**10, 10*s**9, 45*s**8, 120*s**7]
    f = [a/den[0]]
    for i in range(1, 4):
        f.append(-sum(den[j]*f[i-j] for j in range(1, i+1))/den[0])
    jac = np.array([[-1., 0, f[1]], [1, -1, 0], [0, 1, -1]])
    vals, left, right = eig(jac, left=True, right=True)
    i = vals.imag.argmax()
    w = vals[i].imag
    q = right[:, i]
    row = left[:, i].conj()
    row /= row @ q
    def bilinear(x, y):
        return np.array([2*f[2]*x[2]*y[2], 0, 0])
    cubic = np.array([6*f[3]*q[2]**2*q[2].conj(), 0, 0])
    bc = bilinear(q, np.linalg.solve(jac, bilinear(q, q.conj())))
    bq = bilinear(q.conj(), np.linalg.solve(2j*w*np.eye(3)-jac, bilinear(q,q)))
    exact = (row @ (cubic-2*bc+bq)).real/(2*w)
    options = ["--param", f"a={a:.17g}", "--vary", "a"]
    for state in "xyz":
        options.extend(["--initial", f"{state}={s:.17g}"])
    hb = run(args.rust, "hopf", path, *options)
    orbit = run(args.rust, "hopf-orbit", path, *options, "--amplitude", .025, "--grid", 512, "--tol", 1e-11)
    assert hb["classification"] == "supercritical" and abs(hb["coefficient"]-exact) < 2e-5
    param = orbit["orbit_parameter"]
    def rhs(t, state):
        x, y, z = state
        return [param/(1+z**10)-x, x-y, y-z]
    check = solve_ivp(rhs, [0, orbit["period"]], orbit["state"], method="DOP853", rtol=2e-12, atol=1e-13)
    closure = max(abs(check.y[:, -1]-check.y[:, 0]))
    assert check.success and closure < 1e-8 and param > a
    report = dict(source_sha256=sha(path), rust_sha256=sha(args.rust), parameter=a,
                  reference_coefficient=exact, native=hb, initialized=orbit, independent_closure=closure)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8", newline="\n")
    print(f"Goodwin l1 {hb['coefficient']:.10g}, reference {exact:.10g}, orbit closure {closure:.3g}")


if __name__ == "__main__":
    main()
