# Can AUTO resolve a moving transverse pair?

Run the study offline with the development Python package, NumPy and the C
engine (API 35 or later).

```sh
python examples/studies/sheared-floquet/study.py --output results
```

The command prints the raw signed-point counts, withheld signs, crossing
offsets and backward steps. Each run creates a separate directory with
`record.json`, the script, the exact model and 18 `.auto` diagrams. The record
includes versions, hashes, measured and analytical modes and sample errors.
Run the copied script to repeat the study.

## One cycle and two transverse directions

Write $w=x+iy$, $z=u-kxv+iv$, $k=\text{shear}$, $c=\text{crit}$,
$s=\text{sense}$ and $\nu=\sqrt{2}/4$. The moving change of coordinates
cancels the extra derivative terms in `sheared.ode`, giving

$$
\dot w=(a-|w|^2+i)w,\qquad
\dot z=(s(|w|^2-c)-|z|^2+i\nu)z.
$$

At $a=1/4$ the primary cycle is $w=e^{i(t+\phi)}/2$, $u=v=0$, with
period $T=2\pi$. Varying $c$ leaves every sample of that orbit unchanged.
The radial derivative at this circle is $-2a$. With $\rho=s(a-c)$,
the four Floquet multipliers in the record are ordered as

$$
1,\qquad e^{-2aT},\qquad e^{(\rho+i\nu)T},\qquad e^{(\rho-i\nu)T}.
$$

The transverse pair crosses the unit circle at $c=a$ for nonzero $s$.
Switching the sign of $s$ reverses the crossing. The pair attracts for
$\rho<0$ and repels for $\rho>0$. The radial mode always contracts.
For $s=0$ the linear pair stays on the circle for every $c$. The cubic
term gives algebraic decay in the transverse radius on the primary circle.
There is no isolated crossing in this control.

A second check measures the derivative of the return map in physical
$(u,v)$ coordinates by centered perturbations of $10^{-5}$ with XPPAUT
RK4, at $c=0.2$ and both $(x,y)=(0.5,0)$ and $(0,0.5)$. The exact matrix is

$$
S(x)e^{\rho T}R(\nu T)S(x)^{-1},\qquad
S(x)=\begin{pmatrix}1&kx\\0&1\end{pmatrix},
$$

where $R$ rotates by its argument. Changing phase changes the matrix and
leaves its eigenvalues unchanged. A Windows API 35 run gave maximum entry
errors below $6.76\times10^{-7}$ at 128 steps and $7.35\times10^{-8}$ at 256
steps. Errors in $\log|\mu|$ stayed below $7.7\times10^{-8}$. The finite
perturbation, time discretization and single-precision saved samples all
contribute to the error.

## Reading the evidence

Each scan seeds AUTO with one RK4 turn at 512 steps, starting at $x=0.5$,
$y=u=v=0$. This avoids dependence on finding a Hopf label at the origin.
It continues `crit` from 0.2 with `ds=dsmax=0.013`, 12 rows, four
collocation points per interval, and 16 or 32 intervals. The script checks
the initial state and period of each row. Each saved label also gets a
sample-by-sample comparison against the exact cycle at the measured phase.
The study tries all 24 assignments of the four modes and minimizes the
largest complex error. A duplicate replacing one conjugate would
fail that check.

`raw_stable` preserves `Point.stable`. The separate `diagnosis` uses
only the measured spectrum and the reference. An anchor without a spectrum
is `unmeasured`. A sign requires the reference and both measured values
of $\log|\mu|$ to lie on the same side of zero by more than $10^{-6}$.
Otherwise the pair is `unresolved`. The margin exceeds ten times the
observed log-radius errors of the independent return experiment. It is
specific to this study and gives no general error bound. Neither the raw
flag nor `stability_description` enters the comparison.

These results were measured on Windows with API 35. Errors use the
parameter at each computed point. The table excludes the initial anchor.

| `sense` | NTST | Raw stable / measured | Unresolved | TR offset from 0.25 | Mode error bound (observed) |
|---:|---:|---:|---:|---:|---:|
| +1 | 16 | 8 / 11 | 1 | +3.19e-13 | 1.60e-8 |
| −1 | 16 | 4 / 11 | 1 | −2.80e-13 | 1.81e-8 |
| 0 | 16 | 11 / 11 | 11 | none | 1.50e-10 |
| +1e-9 | 16 | 0 / 11 | 11 | −3.26e-5 | 2.11e-7 |
| −1e-9 | 16 | 3 / 11 | 11 | +3.26e-5 | 6.33e-8 |
| +1 | 32 | 8 / 11 | 1 | +1.80e-14 | 5.78e-11 |
| −1 | 32 | 4 / 11 | 1 | +2.49e-14 | 5.91e-11 |
| 0 | 32 | 11 / 11 | 11 | none | 5.48e-11 |
| +1e-9 | 32 | 7 / 11 | 11 | −3.23e-5 | 6.87e-11 |
| −1e-9 | 32 | 4 / 11 | 11 | +3.24e-5 | 9.12e-11 |

At $s=0$ the measured log radii were about $-2\times10^{-13}$ despite
the exact unit modulus. For $|s|=10^{-9}$ the slope of $\log|\mu|$ in
$c$ has magnitude $2\pi\times10^{-9}$. A bias of $2\times10^{-13}$ can shift
a crossing by about $3.2\times10^{-5}$. On 16 intervals the weak positive
scan even took seven backward steps after its TR label and ended near
`crit=0.15066`. The `reversed_at` array retains their row indices. Such
control labels and signs can vary across builds.

## Reopening a labelled orbit

The script reloads each archive into a fresh copy of the original model,
whose defaults include `a=-0.1`. It checks row identity, parameter values,
raw flags, state, period and spectra against the live branch. For $s=\pm1$
it extends the periodic branch from the saved TR label in both directions
on twice as many mesh intervals. Each child archive contains the unchanged
parent and the new segment. The script reloads both again. This tests
continuation of the primary orbit through a crossing. It does not compute
a branch of invariant tori.

In the same run all eight extensions moved to the expected sides. The
largest multiplier error on the 32 measured extension rows was below
$1.22\times10^{-10}$. Across 74 labelled orbits the largest sample error
in $w$ was below $4.03\times10^{-7}$ and $u=v=0$ throughout. Keep the
model with its diagrams. Changing $\nu$ alone would leave the orbit
identical while rotating the transverse pair. The regression test checks
that API 35 rejects the old diagram with this altered model.

## A separate check on the Hopf seed

```sh
python examples/studies/sheared-floquet/hopf.py --output results
```

This independent run starts from the zero equilibrium, varies `a` from
$-0.1$, keeps `crit=0.25` and tests 15 values of `sense` at each of
three step sizes. Each run stores the script, model, 45 diagrams and a
`record.json` with the matched eigenvalues, raw flags, labels, brackets
and AUTO settings.

At the origin the two eigenvalue pairs are $a\pm i$ and
$-s/4\pm i\sqrt{2}/4$. For $s\ne0$ the first pair has a simple Hopf
crossing at $a=0$. Both frequencies are below $\pi$, so the principal
logarithm recovers them from the stored exponentials. The script brackets
the crossing with rows where $a$ and both measured real parts of the
first pair are below $-10^{-9}$ and above $10^{-9}$, respectively.
`bracket` indexes these rows. `hb_a` lists each HB label's parameter,
which equals its signed location error here. `missed` means a bracketed
simple crossing had no HB label. For $s=0$ the second pair is exactly
imaginary throughout and the case is marked `degenerate`.

In the Windows API 35 run, the largest error over all four modes in 1,020
measured rows was below $1.02\times10^{-14}$. Label locations were more
sensitive to step size. These are observations so a future implementation
can find every crossing without failing the test.

| Initial and maximum step | Missed among 14 simple crossings | HB error for `sense=+0.03` | HB error for `sense=-0.03` |
|---:|---:|---:|---:|
| 0.020 | 6 | +1.69e-14 | missed |
| 0.013 | 9 | +2.98e-5 | missed |
| 0.005 | 5 | +9.00e-15 | +9.00e-15 |

At step 0.013 and `sense=-0.03` the first pair moved from real part
$-0.009$ to $+0.004$ while the second stayed at $+0.0075$. Both rows
were unstable. Counting changes of the raw stable flag would overlook
this crossing. The `sense=+0.03` label at the same step had a measured
real part near $+2.98\times10^{-5}$ with `epss=1e-9`. The requested
special-point tolerance alone cannot establish the location accuracy.

### Check the changing pair independently

With engine API 37 the same script also screens the saved spectra, then
repeats the calculation after reopening each diagram. For a short example
run the following beside `sheared.ode`.

```python
import xpplab as xs

with xs.load("sheared.ode") as m:
    m.set(sense=-.03)
    d = m.auto.equilibria("a", ds=.013, dsmax=.013, iads=0, npr=6,
                          nmax=17, epsl=1e-9, epsu=1e-9, epss=1e-9,
                          itmx=20, itnw=12)
    b, = d.hopf_brackets()
    print(b.values, b.rates, b.label)
    h = m.auto.refine_hopf(b)
    print(h.value, h.frequency, h.slope, h.unstable_others)
```

On Windows the endpoints were approximately $-0.009$ and $0.004$. The
local solves found $a=0$, angular frequency $1$, rate slope $1$ and two
other unstable eigenvalues. The original rows had no HB in that interval.
In `record.json`, `checked.bracket` describes the observed pair,
`checked.estimate` gives the independent result, and `checked.reason`
explains each withheld result. The existing `bracket` remains the
separate test against the exact spectrum.

All 45 runs retained the earlier raw spectra and labels. The check resolved
36 crossings, including 14 of the 20 missed by AUTO. The largest absolute
location error was $5.21\times10^{-18}$ or less. This is a linear test
with a known zero equilibrium. Six further simple crossings had a
companion pair only $2.5\times10^{-10}$ from the axis, inside the spectral
warning band. The three remaining runs had a neutral companion pair.
The estimate was withheld in all nine. See the [method and
limitations](../../../docs/reference/auto-crossing.md) before applying
this check to a new model.
