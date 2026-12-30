# Can we resolve the side of the unit circle?

A trajectory can draw the right orbit and give the wrong stability.
The [rotating pair](https://github.com/CesarPerdomoDiaz/xpplab/tree/a483dff38177a895c1590f64726fa3ff8ceec6df/examples/studies/floquet-cancellation)
has exactly the same circular orbit for every test below. With 32 mesh
intervals the numerical return was contracting in both transverse modes
of interest, even though one mode grows. Their product was accurate to
about eleven decimal places.

Use the signed AUTO point and `point.stable` to reproduce the original
flag. Use `point.stability_description` for the screened result. A
nonzero mask in `point.floquet` leaves the latter `unknown`. Inspect
**Floquet evidence** on the selected row or use [auto view](../reference/auto-view.md).
These checks add no AUTO label, change no continuation step and give
no proof of stability.

## The phase direction

For a smooth autonomous periodic solution $x_*(t)$ of period $T$, the
tangent $f(x_*(t))$ is a periodic solution of the variational equation.
A time shift therefore gives a multiplier of one. The other modes
determine transverse linear stability. A multiplier on the unit circle
requires further analysis. See the [variational equation and Liouville
identity](https://www.math.drexel.edu/~medvedev/classes/2012/math680-2/floquet.pdf#page=5)
and the [AUTO manual on Floquet accuracy](https://webspace.science.uu.nl/~kouzn101/AUTO/auto97man.pdf#page=44).

The C engine reads the first entry that `flowkm` sends to `send_mult`,
before AUTO reorders the list. Relabelling the mode closest to one can
hide an inaccurate phase direction when another multiplier is nearly
one. The engine retains the [planar trace calculation](planar-floquet.md)
on its established domain. API 36 also records missing spectra on
reported SVD or generalized eigenvalue failures.

The warning band in **modulus units** is
$8\max(\sqrt{\epsilon},|\mu_0-1|)$, with binary64 machine epsilon
$\epsilon$. The separate phase cutoff $10^{-4}$ retains the laboratory's
existing check. These are diagnostic rules chosen for XPP Lab. They
are distinct from AUTO's own event-detection thresholds and are not
error bounds.

| Mask bit | Reason to withhold the sign |
| ---: | --- |
| 1 | No supported single-parameter smooth autonomous orbit |
| 2 | Missing, failed or nonfinite spectrum, including a restart anchor before measurement |
| 4 | Phase estimate at least $10^{-4}$ from one |
| 8 | Another multiplier within the warning band of the unit circle |
| 16 | Transverse signs disagree with the raw point flag |
| 32 | Critical label on a cycle, including BP, LP, PD and TR |
| 64 | No resolved excursion in the saved state |
| 128 | Independent higher-dimensional check absent or unable to finish |
| 256 | The two variational integrations or their comparison with AUTO leave the sign unresolved |

Masks add. For example, 40 combines a critical label with a mode close
to the unit circle. A missing measurement has no numerical gap. A raw
negative point number at such a row cannot establish attraction.

## Compare individual complex modes

Liouville's identity constrains a product,
$\prod_i |\mu_i|=\exp(\int_0^T \operatorname{tr}J(x_*(t))\,dt)$.
Two modes can have opposite errors. In three through eight states the
engine therefore makes two additional passes over an eligible accepted
mesh. Each pass calls XPPAUT's DOP853 on the state, a fundamental
matrix $Y$ with $\dot Y=J(x)Y$, and the trace integral. The Jacobian
comes from differentiating XPPAUT's compiled expressions in the original
state order, with a value check against its RHS. No finite differences
of an almost closed orbit are needed.

1. Begin with $Y=I$. Integrate each mesh interval for its actual time
   span. Measure the state mismatch against the next knot, including
   the wrap to the first knot. Reset only the state to that knot.
   This limits drift along unstable trajectories. The largest defect is
   scaled by the largest of one and the two state magnitudes.
2. Repeat from the middle knot. The two relative tolerances are
   $2\times10^{-8}$ and $2\times10^{-10}$. Absolute tolerances are
   one hundredth of those. The second pass starts each interval with
   half the first trial step. Both passes use the same stored mesh.
3. Compute each return spectrum with XPPAUT's `eigen`. Minimize the
   maximum complex distance over one-to-one assignments, dividing each
   distance by $\max(1,|\mu_{\rm reference}|)$. Compare the two returns
   with each other and with the raw AUTO spectrum. In the independent
   returns alone, use the candidate nearest one to assess phase error.
4. Compare the smallest normalized transverse clearance to the
   **normalized** warning band. It is eight times the largest of the
   square-root roundoff floor, matched errors, scaled state mismatch,
   independent phase errors, a weighted determinant discrepancy and
   a numerical noise estimate. The determinant discrepancy is relative
   to the larger product magnitude, weighted by the smallest modulus
   capped at one and divided by the dimension. The noise estimate
   combines the tangent evaluation's scaled roundoff over a period and
   the peak fundamental-matrix entry times epsilon and the evaluation
   count. Disagreement in the number outside the unit circle vetoes
   the verdict. The independent phase cutoff is also $10^{-4}$.

The complete implementation is in `engine/api/xppe_variational.c`.
The work is capped at 1,024 mesh intervals, 60,000 RHS evaluations per
row and 1,000 DOP853 steps per interval. Budget exhaustion, unsupported
expressions or failure to compute both returns give no affirmative sign.
The cost grows with dimension and the required accuracy. Repeated
integrations around the same mesh can share a systematic error. Refine
the orbit, vary the starting phase and compare the complex modes at the
same physical parameter before drawing a scientific conclusion.

The checks travel with their original diagram rows, including unlabelled
ones. Format 3 fingerprints the added measurements as well as the
existing settings, diagram and fixed parameters. A missing or altered
record fails preflight. Older diagrams are readable. Earlier development
readers that only support formats 1 or 2 can reject the new metadata.
A legacy spectrum without the higher-dimensional checks is shown with
insufficient evidence. Fingerprints detect accidental changes only.

## Measured controls

Windows, 29 December 2026, C API 36. These are correlated stress cases
selected for numerical difficulty. Counts describe this experiment only.
The [two sheared-flow studies](https://github.com/CesarPerdomoDiaz/xpplab/tree/09d019a78aeab0b6ec51e32177df7c94b4a43cc6/examples/studies/sheared-floquet)
also include independent analytic equilibrium spectra.

| Experiment | What was observed |
| --- | --- |
| Four-dimensional moving shear, 20 runs at 8, 16, 32 and 64 intervals | The 390 non-anchor raw summaries matched API 35. All 84 exactly neutral and 168 very weak measurements were withheld. Of 138 strong measurements, 130 were classified correctly and eight critical rows withheld. |
| Balanced and rotating gains, 27 branches and 81 measured rows | The initial phase and gap checks alone gave 18 incorrect signs. In 17 of those rows the absolute log determinant error was below $10^{-8}$. With the independent integrations, 33 signs agreed with the analytical values and 48 were withheld. No incorrect sign was issued in this set. |
| Moving rotation, angle 0.37 and twist 1 | At 32 intervals the estimated radius was 0.99999372 versus 1.00000628 analytically. The mode discrepancy was about $3.34\times10^{-4}$ while the relative product discrepancy was about $5\times10^{-11}$. At 128 intervals the mode discrepancy fell below $2\times10^{-10}$. |
| Single modulated gain, rate −0.01 and bias 0.02 | The true radius is 1.0648478. At 32 intervals AUTO gave 0.9746987 and the screen withheld the sign. At 64 and 128 intervals it gave 1.0645911 and 1.0648471, both checked unstable. |
| Morris–Lecar label 8 in [auto prepare](../reference/auto-prepare.md) | The phase residual was 0.0002234. The diagram stays unclassified. The independent phase error was $1.32\times10^{-6}$ or less, with a transverse radius about $3.50\times10^{-5}$. A fresh integration over 400 uniform intervals passed the closure and phase checks. |

A labelled planar point can qualify for that separate integration
despite a phase warning alone. The raw phase error must be below 0.01.
Both independent passes must agree on attraction, with a normalized gap
above the band and independent phase, knot and repeat errors all below
$10^{-4}$. No near-critical, missing or disputed sign qualifies.
The fresh run must still pass the original endpoint and closure tests.

## Reproduction

Use an explicit `XPPLAB_ENGINE` built from the checkout, a matching
Python package, and fresh output directories. The experiment workflow
verifies the C library hash, copied scripts, model bytes, all 90 saved
diagrams across the three studies and numerical controls.

```sh
python examples/studies/sheared-floquet/study.py --output results
python examples/studies/sheared-floquet/hopf.py --output results
python examples/studies/floquet-cancellation/audit.py --output results
python -m pytest -q python/tests/test_floquet_evidence.py python/tests/test_floquet_cancellation_study.py
```
