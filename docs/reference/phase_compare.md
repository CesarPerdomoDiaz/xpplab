# phase_compare

Compare the phase difference predicted for a pair of weakly coupled
oscillators with an observable from a full model. If the full model also
outputs amplitudes, view them alongside the phase error.

## Syntax

```
phase_compare STRENGTH DETUNING LAG AMP1 AMP2 FILE
```

Use `- -` to omit the amplitudes. `FILE` occupies the rest of the line.
In Python, call `m.phase_comparison(reduction, full, strength=...)`.

## Description

1. Load the single oscillator and run exactly one period of a stable orbit.
   Open **Analysis → Synchronization comparison** and enter the coupling
   expression for each equation. A prime denotes the other oscillator's
   coordinate, as in `X'-X`.
2. Choose the full, coupled `.ode` model. It runs in a separate engine with
   the initial conditions, parameters and integration settings in its file.
   Enter the same signed coupling strength as in that file. Enter the
   uncoupled frequency of oscillator two minus the frequency of oscillator
   one, in cycles per unit time. Divide an angular-frequency difference by
   `2*pi` to convert it to cycles per unit time.
3. Enter the full model's lag column. It must give the phase of oscillator
   two minus that of oscillator one, in cycles. Give both amplitude column
   names to include them. Run the comparison to overlay the two phase
   curves and use **Show** to inspect the signed circular error or either
   amplitude.

## Examples

After `run` and `prc stored`, use `phase_model` to record the coupling
expressions. The coupled clocks in the [phase lesson](../learn/phase.md)
use a default coupling strength of 0.015 and detuning of 0.018 radians
per time unit.

```
phase_model X'-X; Y'-Y
phase_compare 0.015 0.002864788975654116 LAG RADIUS1 RADIUS2 coupled-clocks.ode
export comparison.csv analysis
```

## Settings

The full model sets the time range and sampling. Provide both amplitude
columns or leave both empty.

## Results

The phase curves wrap at half a cycle. The signed circular error is the
observed lag minus the reduced lag, also wrapped to half a cycle. The CSV
uses `time`, `reduced`, `observed`, `phase_error` and, when requested,
`amplitude_1` and `amplitude_2`. Amplitudes retain their original units.

## More about

The full model defines the observable being compared. For a system with
amplitude-dependent angular speed, a geometric angle can differ from
asymptotic phase.

## Tips

Compare both lag and amplitude at several strengths. Large excursions
from the unperturbed orbit can make the first-order approximation less
accurate.

## Algorithms

The first full-model lag sets the initial condition of the reduced run.
XPPAUT's CVODE integrates the phase equation on the full model's saved time
grid.

## When it fails

| Problem | What to do |
| --- | --- |
| Missing phase interaction or unsuitable oscillator | Store one period and compute its adjoint. Use a deterministic ODE oscillator. |
| Full model output lacks a requested column | Check the names and ensure the file saves those observables. |
| Full model times are repeated or run backwards | Use an output trajectory with strictly increasing times. |

## References

See the [phase-reduction design](../design/isochrons.md).

## See also

In Python, use [`Model.phase_model`][xpplab.Model.phase_model] and
[`Model.phase_comparison`][xpplab.Model.phase_comparison].

[Phase reduction](phase_model.md) reports fixed points and their stability
for identical oscillators.

## Version history

Added during development of XPP Lab 0.3.0.
