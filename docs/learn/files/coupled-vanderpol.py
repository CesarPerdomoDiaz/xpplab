"""Compare weak and strong diffusion of two van der Pol oscillators."""

import numpy as np

import xpplab as xs


with xs.load(xs.example("classics/vanderpol.ode")) as clock:
    period, orbit = clock.limit_cycle(total=120, transient=120, align=True)
    clock.adjoint()
    reduction = clock.phase_model({"y": "Y'-Y"})
    later = len(orbit["X"]) // 5
    x1, y1 = (orbit[name][0] for name in ("X", "Y"))
    x2, y2 = (orbit[name][later] for name in ("X", "Y"))
    source = f"""x1'=y1
y1'=mu*(1-x1*x1)*y1-x1+strength*(y2-y1)
x2'=y2
y2'=mu*(1-x2*x2)*y2-x2+strength*(y1-y2)
par mu=1,strength=.03
init x1={x1:.16g},y1={y1:.16g},x2={x2:.16g},y2={y2:.16g}
@ meth=rungekutta,total=90,dt=.01,nout=30
done
"""
    print(f"Uncoupled period {period:.7f}")
    with xs.Model.from_text(source) as pair:
        for strength in (0.03, 0.3):
            full = pair.run(strength=strength)
            states = zip(*(full[name] for name in ("X1", "Y1", "X2", "Y2")))
            lag = np.array([
                clock.asymptotic_phase([x2, y2], delta=0.005)[0]
                - clock.asymptotic_phase([x1, y1], delta=0.005)[0]
                for x1, y1, x2, y2 in states
            ])
            result = clock.phase_comparison(
                reduction, {"T": full["T"], "lag": lag}, strength=strength, lag="lag",
            )
            error = np.max(np.abs(result["phase_error"]))
            print(f"Strength {strength:g}, largest circular error {error:.7f} cycles")
