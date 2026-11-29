# phase_model

Compute the averaged interaction functions and isolated locked phase
differences of two identical oscillators under weak coupling.

## Syntax

```
phase_model F1; F2; ...
```

In **Analysis**, use **Phase reduction**, enter the coupling functions and
press **Compute**. In Python, call `m.phase_model(coupling)`.

## Description

Prepare the stored limit cycle and its adjoint with [prc](prc.md).
Give one coupling expression per ODE variable in model order. A primed
name is the variable in the other oscillator. Use 0 for a variable with
no coupling. Existing numerical settings and the stored run are preserved.

## Examples

### In-phase locking

Use the [unit-circle model](../learn/phase.md). Store one period and use
[`prc stored`](cmd:prc stored). Then [compute diffusive coupling](cmd:phase_model X'-X; Y'-Y).

```
phase_model X'-X; Y'-Y
export reduced.csv analysis
```

```python
reduced = m.phase_model({"X": "X'-X", "Y": "Y'-Y"})
```

The in-phase solution near 0 cycles is stable. The antiphase solution
near 0.5 cycles is unstable.

### Antiphase locking

[Reverse both coupling expressions](cmd:phase_model X-X'; Y-Y').

```
phase_model X-X'; Y-Y'
```

```python
reduced = m.phase_model({"X": "X-X'", "Y": "Y-Y'"})
```

The same phase differences remain. The antiphase solution is stable
and the in-phase solution is unstable.

## Settings

| Setting | Meaning |
| --- | --- |
| Coupling formula per variable | Use the model variable order in the command. For example, `V'-V` couples a voltage toward its partner. |

## Results

The plot's **Show** menu includes the full interaction H, H_odd,
H_even and the adjoint columns. **Locked phase differences** reports
phase in cycles and stability for weak positive coupling.
The CSV and Python table store `phase` and `locked` in time units.
Divide a lock by the period, the final value in `phase`, to convert it
to cycles. Blank `locked` and `stable` slots are NaN.

## More about

The odd interaction gives the first-order phase-difference equation
\(d\phi/dt=-2\epsilon H_{\rm odd}(\phi)\). Its isolated zeros are the
locked solutions. A positive slope at a zero gives stability for
positive coupling strength \(\epsilon\).

## Tips

The approximation applies to identical oscillators close to their
stable cycles. Compare with a full pair simulation when coupling is
strong or zeros have very small slopes.

## Algorithms

The engine computes the interaction by averaging the coupling projected
on the adjoint along one period. It finds sign changes of the odd
component and refines the roots with secant steps on a periodic cubic.
See the [phase-reduction design](../design/isochrons.md).

## When it fails

| Problem | What to do |
| --- | --- |
| Missing or stale adjoint | Integrate one full period and compute the adjoint again after changing the model, time step or output sampling. |
| Wrong number of coupling formulas | Give one expression per ODE variable. |
| Unsupported model | Use a deterministic ODE without delays, noise, maps or Volterra integrals. |

## References

G. B. Ermentrout and D. H. Terman. *Mathematical Foundations of
Neuroscience*. Springer, 2010.

## See also

- [prc](prc.md), [hfun](hfun.md) and [isochrons](isochrons.md).
- [Python analysis](../python/analysis.md#asymptotic-phase-isochrons-and-phase-reduction)
  and the [phase lesson](../learn/phase.md).

## Version history

Added to the desktop after XPP Lab 0.2.0.
