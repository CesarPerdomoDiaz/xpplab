"""Reproduce the two dimensionless gene-circuit experiments in the lesson."""
import xpplab as xs

# --8<-- [start:toggle]
with xs.load(xs.example("classics/toggle_switch")) as toggle:
    low = toggle.run(x=.2, y=3)
    high = toggle.run(x=3, y=.2)
    saddle = toggle.equilibrium({"x": 1.4, "y": 1.4})
    toggle.set(a=.05, x=.01, y=4)
    toggle.equilibrium(set_initial=True)
    switch_branch = toggle.auto.equilibria(
        "a", ds=.04, dsmax=.08, nmax=350, parmin=0, parmax=8)
    folds = switch_branch.special("LP")
    print("Final X values:", low["X"][-1], high["X"][-1])
    print("Fold parameters:", [point.value for point in folds])
# --8<-- [end:toggle]

# --8<-- [start:ring]
with xs.load(xs.example("classics/repressilator")) as ring:
    ring.set(a=2, x=1, y=1, z=1)
    ring.equilibrium(set_initial=True)
    steady = ring.auto.equilibria(
        "a", ds=.04, dsmax=.08, nmax=100, parmin=1, parmax=6)
    hopf = steady.first("HB")
    cycles = ring.auto.continue_from(
        hopf, "periodic", ds=.02, dsmax=.04, nmax=60,
        parmin=1, parmax=5, ntst=40, ncol=4)
    cycle = min(cycles, key=lambda p: abs(p.value - 4.6))
    trajectory = ring.run(a=cycle.value, x=1.6, y=1, z=1, total=150)
    print("Hopf parameter and onset period:", hopf.value, cycles[0].period)
    print("A developed cycle:", cycle.value, cycle.period,
          cycle.umin["X"], cycle.umax["X"])
# --8<-- [end:ring]
