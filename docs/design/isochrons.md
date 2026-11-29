# Design: isochrons and phase reduction

The C API implements asymptotic phase, planar isochrons and a
phase-reduced model for two weakly coupled oscillators. The Python and
MCP interfaces call this API. The desktop and batch command windows expose
planar phase and isochrons of a stored cycle.
The roadmap entry is *Isochrons and phase reduction* under M7.


## Conventions

Fixed here once; every formula below and every piece of code uses them. They
are XPPAUT's, because Z and H come from `adjoint` and `make_h` in
`engine/xppaut/adj2.c`.

- **The phase θ is in time units**, 0 ≤ θ < T, where T is the period. The
  cycle is γ(θ), and a point of the cycle moves as dθ/dt = 1.
- **The iPRC Z(θ)** is the gradient of the asymptotic phase on the cycle,
  normalised so that Z(θ) · f(γ(θ)) = 1 (XPPAUT's adjoint). It is in time
  units per unit of state.
- **One oscillator with a weak input p** obeys dθ/dt = 1 + ε Z(θ) · p(θ, t).
- **Weak coupling.** For the coupling term G(x_i, x_j) that the user writes
  (unprimed names are oscillator i, primed names oscillator j, as in
  `xppe_hfunction`), N identical oscillators obey
  dθ_i/dt = 1 + ε Σ_j H(θ_j − θ_i), with
  H(φ) = (1/T) ∫_0^T Z(t) · G(γ(t), γ(t + φ)) dt, and φ in time units, as
  `make_h` computes it (a mean over the stored points of the cycle).
- **H_odd and H_even:** H_odd(φ) = (H(φ) − H(−φ))/2 and
  H_even(φ) = (H(φ) + H(−φ))/2. XPPAUT returns them as the columns `Hodd`
  and `Heven` only when the model has more than two equations (NEQ > 2:
  `new_h_fun` sets `HODD_EV` only then, and `xppe_hfunction` returns four
  columns instead of two). For these models the phase model takes the
  columns from `xppe_hfunction`. For a model with two equations and no
  auxiliary variables, such as the lambda-omega pair, only φ and H come back
  (`lecar.ode` has `aux` lines, so its NEQ is 6 and it does return the
  columns), and the
  phase model computes H_odd and H_even from H by XPPAUT's own rule in
  `make_h`: on the n stored points, 0.5 (H[k] ∓ H[n−1−k]) (the last stored
  point repeats the first, so index n−1−k is −φ_k). The two paths give the
  same numbers by construction.
- **A pair.** With φ = θ_2 − θ_1, dφ/dt = ε (H(−φ) − H(φ)) = −2ε H_odd(φ).
  A zero of H_odd is a locked state; it is stable if H_odd'(φ) > 0 (for
  ε > 0). Zeros at 0 and T/2 always exist, by symmetry.
- **What users see as the asymptotic phase is θ/T in [0, 1).** To convert to
  radians, use 2πθ/T, and ω = 2π/T; this is the only place radians appear
  (except in models, such as the lambda-omega system, whose own equations use
  an angle).

## What users get

A stable limit cycle has a period T. Every point in its basin of attraction
has an *asymptotic phase*: the point of the cycle that the trajectory from it
ends up synchronised with. A level set of the asymptotic phase is an
*isochron*. Isochrons let a researcher read off, for any perturbation of any
size, how far the oscillator is shifted in phase.

XPP Lab already computes the adjoint along a cycle (`xppe_adjoint`,
`Model.adjoint`, `Model.phase_response`): its columns are the infinitesimal
phase response curves (iPRC) Z. It also computes the averaged interaction
function H for two coupled oscillators (`xppe_hfunction`, `Model.h_function`).
This note adds three things:

1. **Asymptotic phase of a point.** Given a state x, the phase of the cycle
   point it converges to, and the time it takes to get close.
2. **Isochrons in the phase plane.** For a two-variable model, curves of equal
   phase drawn with the cycle and the nullclines, a chosen number of them
   (for example 12 or 24 equally spaced in phase).
3. **The phase-reduced model.** The period T, the iPRC Z(θ) and the functions
   H, H_odd and H_even, put together as one object, with the equations they
   stand for (see Conventions): one oscillator with an input, N coupled
   oscillators, and for a pair the locked states and their stability.

The textbook background is Ermentrout & Terman, *Mathematical Foundations of
Neuroscience* (chapters on phase response curves and on weakly coupled
oscillators), and Izhikevich, *Dynamical Systems in Neuroscience* (chapter 10,
phase models and isochrons).

## Methods and their limits

Throughout, the cycle must be a **stable** hyperbolic limit cycle of an
ordinary differential equation, with the other Floquet multipliers inside the
unit circle. Delays, Volterra integrals, maps and noise are refused, as for
`xppe_lyapunov_integrate`. Phase reduction is a first-order theory in the
size of the perturbation: it says nothing about perturbations that throw the
state to another attractor, and it is not a replacement for simulating the
full model when the coupling is strong.

### A. Asymptotic phase by forward integration

For a point x, integrate forward with the current method until the state
φ_s(x) (the flow for the time s) is within a tolerance δ of the cycle. Let
γ(θ_c) be the nearest cycle point (nearest stored point, refined along the
cycle). Then, with θ_c in time units and the result mod 1,

    phase(x) = θ_c/T − s/T,   with error of order δ.

With the iPRC the error is of order δ². The correction belongs to the *end
state* φ_s(x), which is within δ of the cycle, not to the starting state x,
which can be far from it:

    phase(x) = θ_c/T + Z(θ_c) · (φ_s(x) − γ(θ_c))/T − s/T   (mod 1).

Z is the adjoint with the normalisation above, so Z · δx is a time shift.

*As built (`xppe_asymptotic_phase`).* The state is stepped one output step (DT
times NOUT) at a time, so the elapsed time s is a multiple of that step; the
correction removes the effect of stopping between steps. The distance to the
cycle is measured to the polyline through the stored points, and the nearest
point on it gives θ_c and γ(θ_c); Z is interpolated linearly along the same
segment. Phase 0 is the first stored point of the run. XPPAUT stores a point
once |t| ≥ TRANS, so that is the first output time with |t| ≥ TRANS.
Fixed-step methods take NJMP steps of DT per output step, as `integrate()`
does, and the adaptive ones run without a restart between output steps. A
model with global flags or `@ fold` is refused. θ_c is counted in output
steps, with T = (stored points − 1) times the step, so the run must be the
period on that grid. The call refuses a run whose length is not the adjoint's,
but it cannot tell a different run of the same length from the original.

*Limits.* It is the most robust method, because it only integrates forward
and uses whatever method and tolerances the model has, stiff solvers
included. It costs one integration per point. Near the boundary of the basin
(a saddle or an unstable focus inside the cycle) the time s grows without
bound; the call stops at a time limit and reports that the phase is
undefined. Where the cycle is only weakly attracting, s is long and the
result is expensive.

### B. Isochrons by integrating backward from the cycle

In the plane (n = 2) the cycle has one nontrivial Floquet multiplier λ, with
0 < |λ| < 1. It follows from the divergence of the vector field along the
cycle:

    λ = exp(∫_0^T div f(γ(t)) dt),

which is computed from the stored orbit by the trapezoid rule on the points
the adjoint already uses. (`adjoint` returns no multipliers, so the
divergence integral is the only source of λ.) A single backward trajectory
from a point near the cycle is *not* an isochron: it crosses every isochron
as it goes, because its phase falls by s/T after the backward time s. The
construction below uses backward times that are whole periods, which keep the
phase exactly.

For each requested phase θ (in time units):

1. At γ(θ), the *linear isochron* is the line {v : Z(θ) · v = 0}, with
   direction v (a unit vector). Take a segment of starting points
   γ(θ) + d v with d running from ε to ε/|λ|, and the same on the other side
   (d from −ε to −ε/|λ|), one segment on each side.
2. Integrate every starting point *backward for exactly T, 2T, …, kT*. The
   backward flow for a whole period keeps the phase, so every image lies on
   the isochron of phase θ. Backward in time the transverse distance grows
   by 1/|λ| per period, so the image of the segment for the time T is the
   segment from ε/|λ| to ε/|λ|², which continues the first one. Joined in
   order, the segment and its images for T, 2T, … make up the isochron.
3. Where neighbouring images separate by more than a set arc length, add
   starting points to the segment (by integrating from the interpolated
   starting distance), and repeat until the arc length is respected.
4. Stop at a maximum arc length, at a bound on the variables, and at a
   maximum number of periods k.

*Table layout (fixed by `xppe_isochrons`).* Columns `phase`, then the two
ODE variables in their order (n = 2, so there is no choice). `phase` is θ/T
in [0, 1) for `count` phases equally spaced from the first stored point
(j/count), as `xppe_asymptotic_phase` returns it. One polyline for each
phase: the outer end of the side with negative d (d along v = (−Z₂, Z₁)/|Z|),
in to the cycle point, then out along the side with positive d. A row of NaN
in all three columns separates polylines. The Floquet multiplier is returned
apart from the table.

*As built (method B).* `xppe_isochrons` steps the backward flow with the
model's own method: the fixed-step ones as `integrate()` does, NJMP·(stored
points − 1) steps of DT per period in one `solver()` call, and the adaptive
ones with `one_step_int()`, one start per trajectory and no restart between
periods. Gear and Rosenbrock (2rb) are refused: XPPAUT's Gear stepper returns
at once when asked to go backward, and its Rosenbrock one does not finish.
Checked against the closed forms (`python/tests/test_isochrons.py`):

- the radial clock's rays, within 1e-6 rad;
- the lambda-omega spirals (w = q = 1.5, 400 stored points), within 4.2e-5
  rad for Runge-Kutta, Adams, CVODE, stiff, qualrk, 5dp and 83dp (the
  adaptive ones at TOL = 1e-9), 2.1e-4 for backward Euler and 5.6e-4 for
  modified Euler;
- the asymptotic phase (method A) of points on each curve, which equals the
  curve's phase within 1e-3.

*Limits of the method as built.*

- **One period:** each backward "whole period" lasts the stored run's
  length, so a run that is not one period would shift every level of a
  curve a little further in phase. The call therefore refuses a run whose
  two ends are more than 1e-3 of the cycle's extent apart.
- **Reach:** a curve reaches at most about ε·λ^(−k) from the cycle, for an
  offset ε and k periods. With the defaults (ε = 1e-4, k = 100) that is
  about 0.017 for λ = 0.95, so a weakly attracting cycle needs a larger
  offset or more periods.
- **Autonomous models only:** like XPPAUT's adjoint, the multiplier and
  the backward flow use the right-hand side as if time started at T0 for
  every phase.
- **At least 5 points:** each side starts from 5 points on the linear
  isochron, so `max_points` must be at least 5.

Repeat for each θ. The method uses the Floquet multiplier only to choose the
segment; the phase of a start point on the linear isochron is exact up to
O(ε²), and that error does not grow in the backward integration. The error
*along* the isochron is stretched by 1/|λ| every period, so ε must be
small, and the refinement of step 3 is essential, not cosmetic.

*Limits.* (1) In the plane this gives curves. For n > 2 an isochron is an
(n − 1)-dimensional surface; the first version refuses n > 2 (the asymptotic
phase of a point, method A, works in any dimension). (2) The backward flow
can blow up or run to the unstable equilibrium in finite time, so the
integration stops at a bound and at a maximum arc length. (3) If the cycle
is strongly contracting (|λ| small), the isochrons wind up tightly and
spiral near the cycle, and the segment and the refinement must follow them.
(4) Backward integration of a stiff model is itself stiff in the other
sense: the fast stable direction becomes the fast unstable one, so a stiff
model needs small steps and may fail. Method A can estimate phase at
individual points. Method C would add an optional grid-based fallback.

### C. Isochrons as level sets of the phase on a grid

Method A applied on a grid in a window of the phase plane, then contours of
the phase at the chosen levels. It needs no backward integration, so it is
safe for stiff models, and it also shows where the phase is undefined. It is
slower (a grid of 100 by 100 is 10 000 integrations) and the contours are
only as sharp as the grid. It serves as an independent check of method B and
as the fallback, not as the default.

### D. The phase-reduced model

Z comes from `xppe_adjoint`, and H (and for NEQ > 2 also H_odd and H_even)
from `xppe_hfunction`; both exist and are tested against XPPAUT. For two
equations H_odd and H_even are computed from H as in Conventions. The new
part is to collect them:
the period T, the tables Z, H, H_odd and H_even on a common phase grid in
time units, and the roots of H_odd with their stability. For the roots, the C
routine finds sign changes of H_odd and refines each by a
few secant steps on a periodic cubic interpolation of it, so the app and
Python print the same numbers. The interpolation is the only new numerics;
the integration and the averages are XPPAUT's.

*As built (`xppe_phase_model`).* It calls `xppe_hfunction` for H and keeps
its columns. The result table has one row for each stored point of the
cycle, m = NSTEP + 1 rows, the last the first point again, with the columns

    phase, Z_<var> (one for each ODE variable), H, H_odd, H_even, locked, stable

`phase` is θ = k·DT·NOUT in time units, from 0 to T, so T is its last value.
`Z_<var>` is the adjoint (time per unit of state); `H`, `H_odd` and `H_even`
are in the unit of Z times the coupling term. `locked` and `stable` list the
locked states in the first rows and are NaN below: `locked` is φ in [0, T),
in time units, in increasing order, and `stable` is 1 for a state that is
stable for ε > 0 (H_odd′(φ) > 0) and 0 for an unstable one.

The roots are found on the m − 1 distinct points of the cycle, with the
symmetric form 0.5 (H[k] − H[(m − 1 − k) mod (m − 1)]) of H_odd, which is
exactly zero at 0 (and at T/2 on an even grid), so that the two zeros that
exist by symmetry are found as nodes and not as rounding noise. An exact
zero counts when the values on its two sides differ in sign. Between nodes,
a sign change brackets a root, refined by up to 12 false-position (secant)
steps on a Catmull-Rom cubic of the periodic grid. The table's columns
`H_odd` and `H_even` are those of the Conventions (XPPAUT's own for
NEQ > 2). The accuracy of a locked phase is that of H_odd: an error e in
H_odd moves a root by e / |H_odd′|. The call refuses delays, Volterra
integrals, noise, maps, a missing adjoint (an unstable cycle has none: the
adjoint does not converge), a run that is not the adjoint's, and DT or NOUT
changed since it, and leaves the run, the parameters and the initial
conditions as it found them.

*Limits.* H is the first-order average. It is valid for weak coupling (small
ε compared with the attraction rate to the cycle) and for oscillators with
close frequencies; with strong coupling, the locked states and their
stability can differ from the full model. The documentation says so, and the
tests compare the locked phase with the full model for small ε.

### Not in the first version

Second-order phase reduction (phase-dependent corrections to Z), isochrons
of non-smooth models and of cycles with a nearly neutral second multiplier,
and periodically forced oscillators with a general input. They can be
added after the pieces below, on the same API.

## Where each part goes

AGENTS.md requires that numbers the app and Python share are computed in the
C API; the app commands and the Python they echo call the same functions.

### C API (`engine/api/xppe_data.c`, declared in `xppe.h` and `xpp_instance.h`)

Following `xppe_adjoint` and `xppe_hfunction`, the new functions work on the
cycle and adjoint of the last run (one period of a stable cycle), and
return their results in the result table (`xppe_result_*`) or through
output arguments:

- `xppe_asymptotic_phase(const double *x, double delta, double tmax,
  double *phase, double *elapsed)`: method A for one state. `phase` is
  θ/T in [0, 1), as users see it. For the correction, Z is evaluated
  between the stored points of the adjoint by linear interpolation in θ,
  which is enough for the O(δ²) error.
- `xppe_isochrons(int count, double length, int max_points, int max_periods,
  double offset, double spacing, double *lambda)`: method B; a table with
  columns `phase` (θ/T in [0, 1), the same unit as above), then the plotted
  pair of variables, one polyline per phase separated by a row of NaN (the
  layout is fixed under method B). Method C as an option (`xppe_phase_grid`)
  in a later piece.
- `xppe_phase_model(int n, const char *const *coupling)`: the phase
  column in time units from 0 to T, Z for each variable, H, H_odd,
  H_even, and the locked states with their stability. It takes the odd
  and even columns from `xppe_hfunction` when available and otherwise
  computes them from H as in Conventions.

Each function that integrates calls XPPAUT's own step routines for the
current method, as `xppe_lyapunov_integrate` does, and does not copy the
numerics. Each addition bumps `XPPE_API_VERSION` and `API_VERSION` in
`python/src/xpplab/_engine.py`. No file is opened by these functions, so
no new UTF-8 path handling is needed.

### Python (`python/src/xpplab/analysis.py`)

`Model.asymptotic_phase(point)` returns the phase and approach time.
`Model.isochrons(count=12, ...)` returns a `Table` with a
`floquet_multiplier` attribute. `Model.phase_model(coupling)` returns a
`Table` with a `period` attribute and the C API columns.
Use `Model.phase_response(align=True)` to prepare a cycle with both
endpoints stored and compute its adjoint. The three matching MCP tools
prepare the cycle per call and return Python code to reproduce it.

### App (`app/src/app_analysis.c`, `ui_analysis.c`)

The commands [phase](../reference/phase.md) and
[isochrons](../reference/isochrons.md) use the current run and adjoint.
A user with a known period can integrate one full period and use
`prc stored` before either command. Analysis shows the isochrons on the
state axes with the plotted run and can export them as CSV. The
commands emit Python and the replay tests compare exported numbers.

Planned controls:

- *Averaging* gains **Isochrons**: draws the curves over the phase plane
  in the same plot as the cycle, with a count and a time limit;
  the command is `isochrons`. The asymptotic phase of a point is the
  command `phase x y`, and a separate tool mode in the plot (off by
  default) lets the user click a point to read its phase. A click in the
  phase plane already starts a trajectory from that point (XPPAUT's mouse
  initial conditions, `app/src/ui_plots.c`); that behaviour does not
  change, and the tool mode is a different, explicit choice.
- *Averaging > Phase model* shows T, Z, H, H_odd and the locked states; the
  command is `phasemodel`.

Each action is wrapped in `echo_begin()`/`echo_end()` and writes the line
(`m.isochrons(count=12)`, `m.asymptotic_phase([x, y])`,
`m.phase_model({...})`) when it succeeds, so `tests/replay.py` can check
that the saved script writes the same CSV bit for bit.

### Documentation

The [analysis guide](../python/analysis.md), API reference and
[phase tutorial](../learn/phase.md) cover the Python methods. The
tutorial and notebook use the lambda-omega oscillator, with radial
isochrons at zero shear and spiral ones at nonzero shear.

## How it will be tested

Goldens must not change: `golden.py check` still reports
`{"nooutput": 10, "ok": 187}`, since all the work adds functions and touches
no existing numerics, and no file in `engine/xppaut/` needs an edit.

### Models with a closed-form answer

All in `tests/models/`, with tolerances written in the test. The accuracy of Z
and H is set by XPPAUT's adjoint and `make_h`, not by the integrator's
tolerance: by the time step and the number of stored points of the cycle, and
by the `float` storage in `adj2.c`. Tests of Z, H, H_odd and the locked states
use tolerances for that error (found by running, and written down in the
test); tests of the asymptotic phase and the isochron curves use the
integration tolerance and δ.

1. **The radial isochron clock**, r' = r(1 − r), θ' = 1 (in Cartesian
   coordinates x = r cos θ, y = r sin θ). The cycle is r = 1, T = 2π, so the
   phase in time units is Θ = θ (mod 2π) and the asymptotic phase seen by
   the user is θ/2π. The isochrons are the rays θ = const. The Floquet
   multiplier is λ = exp(−2π) (at r = 1, div f = −1 along the cycle). Z on
   the cycle is (−sin θ, cos θ), with Z · f = 1. The test checks the
   asymptotic phase at points inside and outside the cycle, that every point
   of an isochron curve has the phase of its ray, and Z.
2. **A lambda-omega system**, r' = r(1 − r²), θ' = ω_0 + q(1 − r²), so the
   cycle is r = 1 and T = 2π/ω_0. Derivation: if r' = r g(r) and θ' = w(r),
   then Θ = θ − ∫_1^r (w(ρ) − ω_0)/(ρ g(ρ)) dρ has dΘ/dt = ω_0 along every
   trajectory. Here (w − ω_0)/(ρ g) = q/ρ, so Θ = θ − q ln r. In time units
   the phase is Θ/ω_0, and the user's asymptotic phase is
   (θ − q ln r)/2π (mod 1). The isochrons are the logarithmic spirals
   θ = Θ_0 + q ln r. The gradient of Θ at r = 1 is −q r̂ + θ̂, and f = ω_0 θ̂
   there, so Z = (−q r̂ + θ̂)/ω_0, with Z · f = 1. The Floquet multiplier is
   λ = exp(−2T) = exp(−4π/ω_0) (div f = −2 at r = 1). The test checks phases
   at several radii (the curved isochrons are what the radial clock cannot
   show), the curves of method B, and Z.
3. **Weak coupling of two lambda-omega systems**, coupled through both
   variables, G = x_j − x_i (primed names are oscillator j, so the coupling
   formulas are `x'-x` and `y'-y`). On the cycle γ(t) = (cos ω_0 t,
   sin ω_0 t), with a = ω_0 t and ψ = ω_0 φ,

       ω_0 Z · G = −q [cos a (cos(a+ψ) − cos a) + sin a (sin(a+ψ) − sin a)]
                   + [−sin a (cos(a+ψ) − cos a) + cos a (sin(a+ψ) − sin a)]
                 = −q (cos ψ − 1) + sin ψ,

   which does not depend on a, so the mean over the period is the same:

       H(φ) = [sin(ω_0 φ) − q (cos(ω_0 φ) − 1)] / ω_0,
       H_odd(φ) = sin(ω_0 φ) / ω_0,  H_even(φ) = −q (cos(ω_0 φ) − 1)/ω_0.

   H_odd has zeros at 0 and T/2. H_odd'(0) = 1 > 0, so synchrony is stable
   for ε > 0; H_odd'(T/2) = −1, so antiphase is unstable. The test checks H,
   H_odd, the locked states, and that a full simulation of the coupled pair
   with small ε settles at φ = 0. These two locked states are only
   synchrony and antiphase, which exist by symmetry in any model, so they do
   not show that the roots are found in general.
4. **A pair of Morris-Lecar cells** (`engine/xppaut/ode/lecar.ode`), the test
   of a locked state that is neither 0 nor T/2. The cases were searched for by
   computing H_odd (with `xppe_phase_model`, which is `xppe_hfunction` plus
   the roots) on cycles of `lecar.ode` for several `phi`, `iapp`, `v3`, `v4`
   and `gca`, and on couplings of V of the form (1/(1 + exp(−(V′ − θ)/k))) (E
   − V), with W uncoupled, or the diffusive V′ − V. On the sets tried first
   (the default parameters with `phi` = 0.15 to 0.6, the `hopf`-like set, and
   `iapp` = 0.08 to 0.4), the diffusive coupling and a soft synapse (k = 0.05)
   gave only the zeros 0 and T/2. A random search of 3 runs of 5 minutes over
   `phi`, `iapp`, `v3`, `v4`, `gca`, θ, k and E found extra zeros in few
   cases, all with a steep synapse (k = 0.02) and a low `phi`; the search was
   not exhaustive. The case used:

   - parameters: `phi=0.15, v3=0.05, v4=0.2, gca=1, iapp=0.25`, the rest as in
     `lecar.ode`; the period is T = 14.474;
   - coupling: G_V = (1/(1 + exp(−(V′ − 0.3)/0.02))) (1 − V), G_W = 0, that
     is, the formulas `(1/(1+exp(-(V'-0.3)/0.02)))*(1-V)` and `0`;
   - H_odd has four zeros: 0 (unstable), φ\* = 0.884 (stable), T/2 = 7.237
     (unstable) and T − φ\* (stable). H_odd′(φ\*) = 0.096, so the pair locks
     slowly (dφ/dt = −2ε H_odd). A pair with a phase difference between 0
     and T/2 goes to φ\*, and between T/2 and T to T − φ\*.

   The full pair is two copies of the model with ε s(V_j)(1 − V_i) added to
   the V equation, integrated with Dormand-Prince at TOL = 1e-9; the phase
   difference is read from the upward crossings of V = 0. Started on both
   sides of each unstable state, it ends within 0.009 of φ\* at ε = 0.01,
   0.005 at ε = 0.005 and 0.003 at ε = 0.0025 (first order in ε). With
   fourth-order Runge-Kutta at DT = 0.05 the same simulation is off by about
   0.01 more (the upstroke is steep), so the test uses the adaptive method.

### Consistency with the engine

- Z from `xppe_adjoint` agrees with the gradient of the asymptotic phase
  from method A, by finite differences across the cycle, on Morris-Lecar
  and on the lambda-omega model.
- The phase advances by the time elapsed: for a point x and its flow
  φ_t(x), the phase of φ_t(x) equals the phase of x plus t/T, modulo 1.
- The phase model's H equals the `xppe_hfunction` column for the same
  coupling, bit for bit. For NEQ > 2 (a model with an auxiliary variable),
  H_odd and H_even equal the `xppe_hfunction` columns bit for bit; for two
  equations there is no such column, so they are tested against the closed
  forms of test 3 and against 0.5 (H[k] ∓ H[n−1−k]) computed in the test from
  the H column. The locked-state stability agrees with a simulation of the
  pair.
- Refusals: delays, noise, a run that is not one period, and an unstable
  cycle give an error and not a number.

### Python, app and replay

The tests in `python/tests` call the C API via ctypes. They check the
phase against analytical solutions, the isochron curves against the
closed forms and forward phase estimates, and the phase model against
closed forms and full simulations. When public Python methods land,
exercise them against the same benchmarks. When the app commands land,
add `isochrons`, `phase` and `phasemodel` to the command tests and use
`tests/replay.py` to compare the echo against Python.

## The pieces, one pull request each

1. **Asymptotic phase is implemented in the C API.**
   `xppe_asymptotic_phase` has radial clock and lambda-omega tests and a
   ctypes signature.
2. **Planar isochrons are implemented in the C API.**
   `xppe_isochrons` uses method B and accepts the solvers that integrate
   backward. Tests compare with closed forms and `xppe_asymptotic_phase`.
   Gear and Rosenbrock are refused.
3. **The phase model is implemented in the C API.**
   `xppe_phase_model` has a coupled lambda-omega test and comparison
   against full simulations.
4. **Python and MCP are implemented.** Both expose `asymptotic_phase`,
   `isochrons` and `phase_model` with reference documentation.
5. **The planar commands are implemented.** The desktop phase-plane
   controls and phase model remain planned.
6. **The phase tutorial is implemented.** It includes the Python guide,
   a notebook and examples of the desktop's adjoint and H function.
7. **Later, optional**: isochrons on a grid (method C) as the stiff-model
   fallback, with the test that methods B and C draw the same curves where both
   work, to within the grid spacing; and isochrons of cycles in more than two
   variables.

Piece 1 returns scalars and has no table. The isochron table (`phase`, then
the plotted pair, one polyline per phase separated by a row of NaN) is fixed
by piece 2, and the phase-model table by piece 3. The C calls share the
adjoint of the current run. The Python layer uses the three C functions,
and the app's session echo uses the Python methods.
