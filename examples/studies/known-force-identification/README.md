# Can we recover the mass of a damped oscillator?

A free release can identify the damping and stiffness **per unit mass**.
The mass itself needs another constraint. This experiment asks whether
a calibrated load supplies enough information to predict the response to
a different load. All measurements are synthetic.

Run from a checkout with the XPP Lab Python package, the C engine, NumPy
and SciPy. Add Matplotlib for the figure.

```sh
python examples/studies/known-force-identification/study.py --output results/force --seed 17 --replicates 24 --plot
```

Omit `--replicates 24` to run just seed 17. Omit `--plot` to skip the figure.
Each run creates a new directory. Its `record.json` contains every start,
the selected coefficients, [local rank and uncertainty checks](../../../docs/python/analysis.md#known-measurement-uncertainty),
software versions, hashes and a replay command to run from that directory.
It includes a copy of the exact study script and model. The observed and
predicted displacements are in `observations.csv`, in metres. Blank entries
identify records excluded from a fit or readings withheld for validation.
The first draw also has `scale.csv` for the scale experiment below.

## Model and experiment

For mass $m=1.25$ kg, damping $c=0.7$ N s/m and stiffness $k=18$ N/m,

$$
m x'' + c x' + k x = F.
$$

The constant input $F$ is a state with zero derivative, initialized
separately for each record. This keeps the fitted parameters common
across records. The engine integrates with RK4 at $h=1/256$ s and
stores every eighth step. Each record contains 161 displacements at
32 Hz from 0 to 5 s. The initial states are known exactly.

| Record | $x(0)$ in m | $x'(0)$ in m/s | Load in N | Purpose |
|---|---:|---:|---:|---|
| Free | 0.04 | 0 | 0 | Every fit |
| Weak | 0 | 0 | 0.0012 | Added to free in one experiment |
| Strong | 0 | 0 | 1.2 | Added to free in another experiment |
| Validation | −0.02 | 0.01 | −0.7 | Never used in selection or training |

Training errors are independent Gaussian draws with known standard
deviation 0.2 mm. Each seed uses the same additive noise for the weak
and strong traces to isolate load magnitude. They are never used
together in a single fit. Validation compares against the exact
noiseless displacement.

For $g=c/(2m)$, $\omega=\sqrt{k/m-g^2}$ and $z=x(0)-F/k$, the exact
response over the entire fitted parameter box is

$$
x(t)=F/k+e^{-gt}\left[z\cos(\omega t)
      +\frac{x'(0)+gz}{\omega}\sin(\omega t)\right].
$$

The script generates observations from this expression independently
of the solver. It fits within $[0.5,2.4]$, $[0.2,1.8]$ and $[8,48]$
for $m,c,k$, respectively. Two deliberately equivalent initial guesses
scale all true coefficients by 0.65 and 1.5. A third starts at
$(1.8,0.4,24)$. This synthetic design tests ambiguity directly.

## Why the experiment works

When $F=0$, multiplying $m,c,k$ by the same positive factor leaves the
trajectory unchanged. Thus infinitely many nearby triples can fit an
exact free release. The common-scale scan in `scale.csv` keeps the
ratios fixed and varies the scale from 0.6 to 1.5. It is a slice through
the objective with no further optimization.

For a load applied from rest at the origin the response changes inversely
with the common factor. Even if both ratios were known exactly, the
local standard error in mass for that one-parameter design would be
$m\sigma/\lVert x_\mathrm{load}\rVert_2$. The two loads differ by a
factor of 1,000. The weak load has a static displacement of only 0.067 mm,
below the 0.2 mm noise scale of one observation. Its information about
mass remains limited even though the exact tangent matrix has full rank.

The script checks the weighted, interval-scaled sensitivity matrix against
complex-step differentiation of the exact response. Each reported
covariance is checked with a separate QR solve on the exact derivative
in physical units. Validation predictions are checked against the exact
solution at the fitted values and repeated at half the integration
step with the same output times. The tests independently check the
closed form against a three-state matrix exponential.

## Windows development result

On integration baseline `fb3e665`, C API 31, 24 paired trials used seeds
17 through 40 with Python 3.12.10, NumPy 2.5.5 and SciPy 1.18.1. All
216 optimizer starts reported success. Repeating the full study from its
copied script and model reproduced the JSON record and every file hash.
Requesting uncertainty left all coefficients, CSVs and the figure unchanged.
The table shows the selected fit from each set of three starts.

| Training data | Resolved rank | Mass range (kg) | Median validation RMS (mm) |
|---|---:|---:|---:|
| Free | 2 | 0.8122–1.8821 | 22.16 |
| Free + 1.2 mN | 3 | 0.8810–2.0978 | 7.440 |
| Free + 1.2 N | 3 | 1.24941–1.25082 | 0.01004 |

For every free release, ordinary binary64 rank on the stored derivatives
was 3. Accounting for binary32 trajectory storage reduced it to 2,
agreeing with the exact symmetry. The chosen mass can depend on tiny
floating-point differences between almost equal training costs, so the
free-only range can vary across platforms.

With both ratios supplied exactly, the one-parameter design would give
mass standard errors of 0.2753 kg with 1.2 mN and 0.0002753 kg with 1.2 N.
The actual estimates used three unknown coefficients. The sample standard
deviation of the fitted mass across the weak-load trials was 0.3335 kg.
Every weak-load fit was interior, yet a bound fell within three estimated
standard errors of at least one fitted coefficient. The uncertainty report
withheld all 24 weak-load covariance matrices. It also withheld all 24
free-release matrices on rank grounds.

For the stronger load all 24 fits passed the local checks. The median
reported standard errors and sample standard deviations across seeds
were as follows.

| Parameter | Median local standard error | Sample standard deviation |
|---|---:|---:|
| Mass (kg) | 0.000354 | 0.000392 |
| Damping (N s/m) | 0.000641 | 0.000603 |
| Stiffness (N/m) | 0.004133 | 0.004322 |

The largest relative difference between reported covariance and the
independent QR calculation was below 2.03e−8 in operator norm. A sample
of 24 draws is a check on scale, too small to establish confidence
coverage.

The largest relative tangent error in operator norm was below 2.54e−8.
At either step the largest absolute validation integration error was below
3.76e−9 m. The largest change on halving the step was 7.46e−9 m or less.
These checks concern this particular experiment. Missing physics,
uncertain loads and correlated sensor errors would require a different
observation model.

Panels A–C of `predictions.png` show seed 17. The last panel shows
individual validation errors for all seeds on a logarithmic scale,
with horizontal bars at the medians. To test the effect of measurement
quality, change `SIGMA` in a copy of the script, repeat the same seeds
and compare both the fitted mass and the held-out prediction.
