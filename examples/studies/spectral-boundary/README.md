# Can an exact equilibrium hide a growing oscillation?

A zero residual establishes that the origin satisfies both models. It tells
us little about the sign of a sensitive eigenvalue. In both examples here
even the agreement of several computed spectra proved misleading.

Run from the repository root with the integrated native engine and Python
package, using a fresh output directory.

```sh
python examples/studies/spectral-boundary/study.py --output results/boundary
```

`record.json` contains every input, the raw XPPAUT and checked spectra,
equilibrium and boundary conditioning, counts, decisions, interpreter and
NumPy versions and hashes of the three copied sources and the engine.
`tests/experiment_workflow.py` rechecks that evidence in integration CI.

## Independent answers

Let $S=I+e_n e_1^T$ and let $T$ be upper bidiagonal with the constant
`feed` on its superdiagonal. Put $r_j=\alpha+j\beta$ for $j=0,\ldots,n-1$.
Write the equations in the mixed coordinates $A=STS^{-1}$.

| Model | $n$ | Diagonal of $T$ | Default $\alpha$ | $\beta$ |
|---|---:|---|---:|---:|
| [Flow](flow.ode) | 4 complex oscillators | $r_j+2i$ | $2^{-17}$ | $-2^{-12}$ |
| [Map](map.ode) | 6 real states | $-(1+r_j)$ | $2^{-12}$ | $-2^{-9}$ |

The flow file interleaves real and imaginary parts. For any coupling,
$Se_1=e_1+e_n$ selects a solution growing as $\exp(\alpha t)$ while
rotating at angular frequency 2. In the map the corresponding vector
is multiplied by $-1-\alpha$ at every step. Thus both default systems
are unstable. All diagonal entries in each system are distinct.

The script queries `Model.rhs` on every coordinate vector, verifies
$AS=ST$ **exactly** with dyadic coefficients, and applies the stored
equations directly to the invariant direction or plane. Counts follow
from the diagonal of $T$. NumPy only supplies an independent estimate
of the shifted matrix condition number. No computed eigenvalue supplies
the reference sign.

## Results and limitations

For `feed=1` the previous integrated C build (`a81d4b9`) reported both
origins stable. Its largest flow real part was $-5.62\times10^{-6}$ and
its largest map modulus was $0.999979394$. The exact values are
$+7.62939453125\times10^{-6}$ and $1.000244140625$. Reciprocal condition
numbers of the *root* equations were 0.250 and 0.249. With the new
spectral check both default signs were withheld.

The scan varies `feed` over eight values from 0 to 4, and $\alpha$ over
seven multiples of its default from −4 to 4, including zero. Every single
solve must agree with the corresponding row of a checked sweep. All six
nonneutral cases at zero coupling per family must resolve. The other
rows may be withheld, but any returned sign and count must be correct.
The 16 axis and unit-circle controls must remain unresolved.

| Windows x64, C API 37 | Checked and correct | Withheld | Incorrect verdicts | Growing cases with zero raw unstable count |
|---|---:|---:|---:|---:|
| Flow | 20 | 36 | 0 | 1 |
| Map | 26 | 30 | 0 | 4 |

The split can change with floating-point evaluation. Raw counts and
spectra remain available. A withheld sign calls for checking state units,
analyzing invariant directions or using an independent higher-precision
method. The check tests selected boundary shifts and one change of units.
It cannot exclude a sensitive frequency between samples or prove stability.

For the relation between spectral sensitivity and shifted inverses see
[Trefethen on pseudospectra](https://people.maths.ox.ac.uk/trefethen/publication/PDF/1997_72.pdf)
and [Mengi and Overton on the pseudospectral radius](https://cs.nyu.edu/overton/papers/pdffiles/pseudoradius.pdf).
The [LAPACK guide to balancing](https://netlib.org/lapack/lug/node94.html)
explains similarity transformations and the interpretation of condition numbers.
