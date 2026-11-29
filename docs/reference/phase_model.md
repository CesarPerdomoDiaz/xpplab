# phase_model

Compute the averaged interaction functions and isolated locked phase
differences of two identical oscillators under weak coupling.

## Syntax

```
phase_model F1; F2; ...
```

Prepare the stored limit cycle and its adjoint with [prc](prc.md).
Give one coupling expression per ODE variable in model order. A primed
name is the variable in the other oscillator. Use 0 for a variable with
no coupling. Existing numerical settings and the stored run are preserved.

In **Analysis**, use **Phase reduction**, enter the coupling functions and
press **Compute**. The plot's **Show** menu includes the full interaction
H, H_odd, H_even and adjoint columns. The **Locked phase differences**
table reports isolated locks in cycles and the stability for weak
positive coupling.

## Example

Use the [unit-circle model](../learn/phase.md). Store one period and use
`prc stored`. Then compute the diffusive coupling.

```
phase_model X'-X; Y'-Y
export reduced.csv analysis
```

The in-phase solution near 0 cycles is stable. The antiphase solution
near 0.5 cycles is unstable. Reversing both coupling expressions swaps
their stability. The saved Python session calls `m.phase_model`.

## Results

The odd interaction gives the first-order phase-difference equation
\(d\phi/dt=-2\epsilon H_{\rm odd}(\phi)\). Its isolated zeros are the
locked solutions. A positive slope at a zero gives stability for
positive coupling strength \(\epsilon\). The exported `phase` and `locked`
columns are in time units. Divide a lock by the period, the final value
in `phase`, to convert it to cycles. Blank `locked` and `stable`
slots are NaN.

The approximation applies to identical oscillators close to their
stable cycles. Compare with a full pair simulation when coupling is
strong or zeros have very small slopes.

See the [Python analysis guide](../python/analysis.md#asymptotic-phase-isochrons-and-phase-reduction)
and the [phase lesson](../learn/phase.md).
