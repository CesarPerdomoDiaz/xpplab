# Two negative delay roots can hide an unstable pair

Run this offline with the development Python package, the C engine
(API 30 or later), NumPy and SciPy.

```sh
python examples/studies/delay-coverage/study.py --output results
```

Each run creates a fresh directory with `study.py` and `record.json`.
The record includes software versions, hashes, raw candidates, local
checks, independent reference roots and a count of right-half-plane
roots. `missed_pair_rows` indexes the zero-based rows where XPPAUT found
no positive candidate and both reported signs were negative.

## Two time scales

Consider the coupled system

$$
x'(t)=-2x(t-1), \qquad
y'(t)=g x(t)-\frac{0.1}{T}y(t-T).
$$

Its characteristic matrix is triangular. Its roots are $W_j(-2)$ and
$W_j(-0.1)/T$, independent of $g$. Here $W_j$ denotes branch $j$ of
Lambert W. In the first family, the leading pair is approximately
$0.172816\pm1.673686i$.

To check the count, set $z+k e^{-z}=0$. A root with nonnegative real
part has $|z|\leq k$. For $0<k<\pi/2$, the real part equation would
require $\cos(\operatorname{Im}z)\leq0$, which is impossible there.
Imaginary-axis crossings occur at $k=\pi/2+2\pi j$ for integers
$j\geq0$. The pair moves right at each crossing since
$d\operatorname{Re}z/dk=k/(1+k^2)>0$. Thus the fast family contributes
two positive-real-part roots, and the slow family contributes none.

A Windows API 34 run with $g=1$ gave these results. Both negative roots
at $T=1000$ pass the residual, conditioning and grid checks. Their
individual signs are correct.

| $T$ | Mesh | Native positive candidates | Signs of the two returned roots | Independent positive count |
|---:|---:|---:|---|---:|
| 10 | 16 | 2 | positive, positive | 2 |
| 100 | 16 | 0 | negative, negative | 2 |
| 100 | 30 | 2 | uncertain, uncertain | 2 |
| 100 | 40 | 2 | positive, positive | 2 |
| 1000 | 40 | 0 | negative, negative | 2 |

The script also tests $T=10^6$ and two changes of time unit. A rate
factor $q$ multiplies every coefficient and divides every lag by $q$.
It multiplies every root by $q$. The errors in the record compare
$\lambda/q$ or $T\lambda/q$ to the corresponding Lambert W value.
With $g=10^8$, a nearly singular boundary matrix makes the independent
count unresolved despite the unchanged analytical spectrum.

## Independent count

Write $\Delta(z)=zI-A_0-\sum A_k e^{-z\tau_k}$ and
$B=\sum_{k\geq0}\|A_k\|_2$. Any right-half-plane root satisfies
$|z|\leq B$. For $B>0$, the winding check uses
$F(z)=\det\Delta(z)/(z+B)^n$. On the outer right semicircle of radius
$4nB$, every eigenvalue of $\Delta(z)/(z+B)$ is within $1/(2n)$
of one. The determinant stays in its principal phase range there.
The positively oriented contour follows the imaginary axis downward.
By conjugate symmetry, the count is minus the upward phase change
from zero to positive imaginary infinity divided by $\pi$.

On each normalized frequency interval the check bounds matrix
variation from its midpoint, tests the least singular value and
compares endpoint and midpoint phase sums. The normalized singular
value must exceed $\sqrt{\epsilon}$ after allowances for variation
and roundoff. The check stops after at most 4097 frequencies or
48 bisections. Inspect `coverage.status` and `coverage.issues`.
`coverage.positive_roots` includes multiplicity and is `None` when
unresolved. Its numerical value is an independent diagnostic.
A zero count cannot certify stability.
