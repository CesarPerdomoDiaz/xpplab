# auto crossing

Check whether a complex pair of equilibrium eigenvalues crosses the
imaginary axis, even if AUTO placed no Hopf label.

## Syntax

```text
auto crossing
auto crossing ROW
```

- **In the app** open **Bifurcation**, then **Check crossings**.
  On a small display first open **Settings and points**.
- **In Python** inspect `d.hopf_brackets()` and use
  `m.auto.refine_hopf(bracket)` or pass the point at its final row.

## Description

A change from decay to growth in one oscillatory mode can be easy to
miss. A second mode may already be growing, so both nearby equilibria
are unstable. AUTO's test follows the complex pair nearest the imaginary
axis at each step. That pair can change as a parameter varies.

The first command lists candidate intervals. The second uses the
**ending row** of one interval in the full diagram, counting from one.
The `auto_row` column in `export FILE.csv auto-evidence` uses the same
numbers. An AUTO restart label has its own numbering.

## Examples

### At what drive does rhythmic activity begin?

The Wilson–Cowan teaching model has excitatory and inhibitory rates
$u$ and $v$. With zero bias, increasing the drive through zero gives
an analytically known crossing. Check it with two independent ways of
estimating the rate slope.

```text
open classics/wilson_cowan.ode
set drive=-.08
auto set ds=.002 dsmax=.008 nmax=240 npr=500
auto set epsu=1e-9 epsl=1e-9 epss=1e-9 itmx=20 itnw=12
auto steady drive
auto crossing
auto crossing 17
export states.csv auto-evidence
```

```python
import xpplab as xs

with xs.load(xs.example("classics/wilson_cowan.ode")) as m:
    m.set(drive=-.08)
    d = m.auto.equilibria("drive", ds=.002, dsmax=.008, nmax=240, npr=500,
                          epsu=1e-9, epsl=1e-9, epss=1e-9, itmx=20, itnw=12)
    b, = d.hopf_brackets()
    print(b.first + 1, b.last + 1, b.label)
    h = m.auto.refine_hopf(b)
    print(abs(h.value) < 1e-9, round(h.frequency, 6), round(h.state["U"], 6))
    print(round(h.slope, 6), round(h.local_slope, 6), h.unstable_others)
    d.to_csv("states.csv", evidence=True)
```

## Settings

Try smaller absolute `DS` and `DSMAX` to separate nearby events.
Tighten `EPSL` and `EPSU` to improve the parameter and state corrections.
`EPSS` controls AUTO's search for special points. It does not bound
the error of a reported label. Always read the current row numbers
after changing settings.

## Results

The interval ends at row 17 for this run. Both rates at the corrected
equilibrium are $1/4$. The estimate is within $10^{-9}$ of zero drive.
The angular frequency is about 0.829156 per time unit and the growth
rate rises by about 0.886364 per unit drive.

A diamond shows the local result in the current plot and figure exports.
The branch data, original labels and restart choices stay unchanged.
In Python, `first` and `last` are zero-based indices for the full diagram.
`label` is `None` if the interval contains no native HB label.

## More about

For this model, set $a=u(1-u)$ and $b=v(1-v)$. The Jacobian trace is
$12a-4b/3-2$. At the crossing it vanishes and the determinant is $11/16$.
The frequency is therefore $\sqrt{11}/4$. Differentiating the equilibrium
equations gives the trace derivative $39/22$ along this branch. Half that
derivative is the growth-rate slope $39/44$.

A transverse linear crossing alone cannot establish the existence or
stability of emerging cycles. Check the nonlinear terms, then follow
and verify the orbits. The [four-state example](https://github.com/CesarPerdomoDiaz/xpplab/tree/53c3959/examples/studies/sheared-floquet)
shows how a second pair can mask an event.

## Tips

Check the angular frequency, both slopes and the other modes. Follow
the parameter in reverse and compare estimates on finer steps. An
empty list leaves open the possibility of crossings between samples.

## Algorithms

On one-parameter steady traversals with 2 to 32 variables, API 37
reads $\exp(\lambda)$ from XPPAUT. The logarithm of its modulus is
the growth rate. The phase folds into $[0,\pi]$. Match positive phases
in both directions with a unique nearest partner and a conjugate.
An interval spans at most four adjacent steps. Each interior rate
must be within $8\sqrt{\epsilon}$ of zero in binary64, and the two
outer rates must clear that floor with opposite signs.

For a single changing pair on a supported smooth flow, correct the
equilibrium with XPPAUT. Recheck both ends and 31 interior locations.
Reject large state excursions, a possible change of mode, another
near-neutral mode or extra observed crossings. A safeguarded secant
inside the bracket localizes the rate zero. The initial slope check
uses the compiled equations. If $f(x,p)=0$ and $J=f_x$, solve

$$
Jx_p=-f_p,\qquad J_p^\mathrm{total}=f_{xp}+f_{xx}x_p .
$$

Propagate mixed derivatives through the model expressions. In two
dimensions take half the trace derivative. In higher dimensions
compare the selected eigenvalue of $J+tJ_p^\mathrm{total}$ at opposite
offsets and again at half the spacing. The two slopes must agree to
0.1% and the mode must remain separated.

As a second check, solve the full equilibrium equations at decreasing
symmetric parameter offsets. Require the two finest resolved slopes
to agree within 10% and the finer slope to agree with the local
derivative within 1%. Its spacing must reach within four times the
estimated resolution. `scale` divides the empirical spectral warning
band by the absolute local slope, with a roundoff floor. These tests
can withhold a genuine crossing. They cannot certify the connection
between finite observations, uniqueness, or nonlinear criticality.

## When it fails

A nearly real or aliased mode, a map, multiple changing pairs, an
unknown parameter record or a poorly resolved correction can prevent
a check. Restore any fixed parameters recorded outside AUTO's slots.
For nearly simultaneous crossings inspect all the modes and vary a
second parameter. A missing label cannot be used for `auto from`.

## References

The [Hopf conditions](https://www.scholarpedia.org/article/Andronov-Hopf)
separate the crossing and the nonlinear test. See also the
[AUTO manual](https://webspace.science.uu.nl/~kouzn101/AUTO/auto97man.pdf#page=32)
on special-point tolerances and [Fike and Alonso](https://link.springer.com/chapter/10.1007/978-3-642-30023-3_15)
on mixed derivatives. The sampling and rejection thresholds here are
specific to XPP Lab.

## See also

- [auto view](auto-view.md) selects the original row.
- [auto criticality](auto-criticality.md) checks a labelled planar Hopf point.
- [auto doublezero](auto-doublezero.md) checks a falling-frequency Hopf curve.

## Version history

Added in development with engine API 37.
