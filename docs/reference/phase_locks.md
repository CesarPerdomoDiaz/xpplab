# phase_locks

Find the phase differences at which two weakly coupled oscillators can lock
when their natural frequencies differ.

## Syntax

```
phase_locks STRENGTH DETUNING
```

In the desktop **Analysis** window, select **Detuned phase locks**.
In Python, call `m.phase_locks(reduced, strength=..., detuning=...)`.

## Description

Start with the model of one oscillator. Store one period and its adjoint,
then enter the coupling expressions as for [phase reduction](phase_model.md).
The command uses those expressions and plots the predicted rate of change of
the phase difference. Where the curve meets zero, the phase difference
is stationary.

## Examples

For the [coupled clocks](../learn/phase.md), a frequency difference of
0.018 radians per unit time is about 0.002865 cycles per unit time. After
preparing the single clock's cycle and running `prc stored`, enter

```
phase_model X'-X; Y'-Y
phase_locks 0.015 0.002864788975654116
export locks.csv analysis
```

The stable lag is about 0.102 cycles. The other lock, near 0.398 cycles,
is unstable. Hold the strength fixed and double the detuning to see the
entire drift curve move above zero.

```python
import math
import numpy as np

reduced = m.phase_model({"X": "X'-X", "Y": "Y'-Y"})
locks = m.phase_locks(reduced, strength=0.015, detuning=0.018 / math.tau)
isolated = np.isfinite(locks["locked"])
print(locks["locked"][isolated], locks["stability"][isolated])
```

## Settings

| Setting | Meaning |
| --- | --- |
| Strength | Signed coefficient multiplying the coupling. |
| Detuning | Natural frequency of oscillator two minus that of oscillator one, in cycles per unit time. Divide an angular frequency difference by `2*pi`. |

## Results

The `phase` and `drift` columns give the sampled curve over one cycle.
The markers show the interpolated locks, including roots between samples.
`locked` lists the isolated roots in increasing order from zero up to one
cycle. `stability` is +1 for stable, −1 for unstable, and 0 for a root with
zero linear slope, including a tangency at the locking threshold.
The lock list and the sampled curve occupy independent columns of the
same CSV. Unused cells contain NaN.

The table stores phases as binary64 values in `[0, 1)`. Two distinct
crossings extremely close to half a cycle can both round to 0.5. Their
separate rows retain their stability signs. A crossing just below one
cycle that would round to 1 is reported at the largest value below 1.

## More about

A negative drift slope at a lock draws nearby phases toward it. A positive
slope drives them away. When the curve stays entirely above or below zero,
the pair drifts through all relative phases. When the drift vanishes
everywhere, every initial phase difference is stationary.

## Tips

Near a locking threshold, repeat the calculation with more samples per
period. The height of an extremum in the computed interaction sets the
critical detuning.

## Algorithms

The engine uses the periodic cubic interaction from [phase comparison](phase_compare.md).
For phase difference `p` in cycles and period `T`, the drift is
`detuning - 2*strength*H_odd(p*T)/T`. The classifier examines the
extrema between stored samples as well as the samples themselves.
The integrator and classifier use the same cubic. The engine aligns the
binary exponents of the detuning and interaction terms before subtracting
them, then scales each segment before forming its slopes. Root positions
and stability therefore remain available even when all sampled physical
velocities round to zero in the exported table.
Phase comparison measures elapsed integration time in a power-of-two unit
chosen from the requested time span. Its exported times retain their
original units.

## When it fails

Prepare a uniformly sampled cycle and supply finite strength and detuning.
A drift that vanishes identically over only part of the period contains a
continuous interval of locks. The classifier reports that case as an error.
A nonzero drift with no isolated locks and no representable nonzero sample
also gives a range error. A table with zero sampled drift and an empty lock
list then unambiguously identifies an all-neutral result. Phase comparison
reports a range error if a nonzero derivative required by the integrator
lies outside its numerical range in the scaled time units.

## References

The [phase lesson](../learn/phase.md#measure-the-threshold) compares the
predicted locking threshold with a full four-state integration.

## See also

Use [phase_compare](phase_compare.md) to compare a predicted lag with an
observable from the full model.

## Version history

Added during development of XPP Lab 0.3.0.
