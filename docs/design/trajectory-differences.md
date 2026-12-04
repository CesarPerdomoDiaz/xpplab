# Native and WebAssembly trajectory differences

Seventeen of the 197 shipped examples produced different numerical output in the
Linux and Emscripten 4.0.20 batch engines. Both built the same XPPAUT source.
The remaining 180 fixtures agreed in output or in their shared no-output
status. The controls below operate on temporary copies of the 17 models.
The original native golden tests still use their original models and tolerances.
[Full inventory and controlled experiments](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152981814)

**Reading the numbers.** The scaled discrepancy is
$|a-b|/\max(1,|a|,|b|)$ at the same stored physical time. XPPAUT stores the
output in single precision before the batch command prints it. Two engines
can take different internal steps before the first difference becomes
visible in the file. The report records the number of rows, final times,
common samples, first observable difference and first crossing of three error
thresholds. For unequal output clocks it interpolates the second trace onto
the first trace's times inside their common interval and counts the
interpolations. For a Poincaré sweep it pairs successive returns separately
at each parameter.

## Representation and arithmetic

| Model | Controlled experiment | Acceptance for this fixture |
| --- | --- | --- |
| `ode/cuplamdif` | All four physical state columns agree. The largest apparent difference compares zero with a stored value of $2\pi$. The wrapped phase distance stays below $1.93\times10^{-7}$ radians. Exporting the phase difference before the modulo operation reduces the largest absolute discrepancy to $2\times10^{-15}$. | Compare every state sample and the circular phase. One float32 spacing at $2\pi$ is about $4.77\times10^{-7}$ radians. A one-turn difference in the printed coordinate can fit inside this angular budget. |
| `ode/r3b` | The default restricted three-body run differs in three of 4,001 rows. Replacing $s^{1.5}$ by $s\sqrt{s}$ in both distance denominators produces identical stored traces. The Jacobi integral drifts by $3.40\times10^{-8}$ in both default runs. | Check all four coordinates over the full 200 time units and monitor the Jacobi integral. The measured maximum scaled state error is $5\times10^{-10}$. A comparison at the precision of the stored coordinates and a $10^{-6}$ Jacobi-drift ceiling both resolve errors larger than the rounding in these runs. |
| `ode/nf3` | Replacing the sole power $x^2$ by $x\,x$ makes all 8,644 stored returns agree, including their times. In the original sweep all 201 parameter values produce the same return counts, yet the maximum scaled return-state difference reaches 0.873. A displacement of $10^{-10}$ in the native initial condition also changes individual returns. | Compare counts by parameter and trajectories within an explicitly tested time window. The common-arithmetic sweep is a positive control for reproducibility. Point-by-point equality of long returns is sensitive to rounding of the square. |
| `ode/wcring` | The largest absolute difference in the 20-neuron ring is $6\times10^{-14}$, at most two float32 steps. A shared table of the cosine weights still leaves a two-step difference. A shared arithmetic approximation to the saturating activation alone makes all 401 Linux/WebAssembly samples agree. The Windows comparison requires both controls for exact agreement. | Use a four-float32-step budget across all states, allowing for storage and decimal serialization. The comparison with both common evaluations must agree in all stored states. |
| `ode/sine-circel`, `canonical/sine-circle` | The 100-oscillator delayed rings agree through the first eleven untrimmed samples. Removing coupling gives identical full runs from the randomized histories. The coupled Linux runs differ in 133 of 4,000 retained rows. Maximum circular phase distance is $5.01\times10^{-7}$ radians and maximum absolute coherence error is $4.34\times10^{-9}$. | Allow two float32 steps at $2\pi$ for the phase field. The coherence difference is bounded by the maximum angular distance because $e^{i\theta}$ is 1-Lipschitz. A short common history tests initialization. The first differing internal delayed-coupling evaluation is unresolved. |

XPPAUT's power operator calls the C math library. A separate scalar control
uses exactly representable binary inputs in $[1,2)$. It scales the residual
between the power call and the multiplication formula before storing it.
Among 65,536 inputs the Linux and WebAssembly square residuals differed at
61 inputs. The $3/2$-power residuals differed at 34. This isolates an
arithmetic mechanism independently of a time integrator. Only the two
named model substitutions establish its effect on their trajectories.

## Integration, events and sensitivity

| Model | Controlled experiment | Acceptance for this fixture |
| --- | --- | --- |
| `ode/duck`, `ode/duckx` | The hybrid drinking duck resets its mass and angular velocity at a dip. Both engines put the three resets in the same one-unit sample bins, ending at 94, 459 and 812. Suppressing the reset makes the traces identical. Tighter adaptive tolerance reduces the cross-runtime scaled discrepancy from $1.20\times10^{-5}$ to $9.84\times10^{-8}$, but moves the later dips to 447 and 799 in both engines. | Compare the number and order of events, their sample bins, and state values between events. Absolute event-time accuracy at the default tolerance remains unresolved because the within-engine shifts exceed one output interval. |
| `ode/hhred` | The reduced Hodgkin–Huxley model has five upward voltage crossings of 50. Default Gear traces reach a scaled voltage discrepancy of 0.816. With `toler=1e-8,atoler=1e-9`, both Linux and WebAssembly Gear traces end at $t=9.5$ after 39 of 161 expected samples, even though all retained values agree. Fixed RK4 steps of 0.0025 and 0.00125 each produce 161 cross-runtime-identical samples. | Require all 161 samples through $t=40$. Compare the five threshold-crossing times at both refinements, using the same 0.25 output grid and linear interpolation. The largest change from halving the RK4 step is below $10^{-5}$ time units. The truncated Gear run fails the coverage requirement. |
| `ode/doubpend`, `ode/idoubpend` | The damped double pendulum first exceeds a cross-runtime scaled error of $10^{-3}$ at $t=80.1$. A native initial-angle displacement of $10^{-10}$ crosses that error at $t=32.85$. Halving the time step reduces the maximum residual in the mechanical energy balance from 1.38 to 0.032 or less across the engines. Long trajectories then diverge by order one. | For time-domain comparison use only an interval on which step refinement also agrees. The native full-step and half-step traces already exceed $10^{-3}$ at $t=3.4$. For long runs report dissipated energy by integrating the damping power $2\mu K$, with $K$ the kinetic energy. Individual late angles remain unqualified. |
| `ode/geisel` | A $10^{-10}$ shift in the native initial position yields a scaled discrepancy above $10^{-3}$ by $t=93.75$. The default cross-runtime pair reaches that threshold at $t=384$. Tighter tolerance reduces energy drift from 0.075–0.079 to 0.00092–0.00106 while long coordinates still diverge. | Check constancy of $(u^2+v^2)/2+a(\cos x+\cos y)+b\cos x\cos y$ and short-time convergence. The measured drift supports an absolute energy budget of 0.002 at the tested tight tolerances. Transport or spectral statistics over 8,000 time units need an ensemble study. |
| `ode/fr`, `canonical/fp` | These delay–Volterra cavity models have the same evolution equations and use steps of 0.025 and 0.05. Halving the coarser step reduces the scaled disagreement from 1.95 to 0.000778 on its retained grid. Halving again in `fr` increases it to 0.297. At $t=50$, the transient cutoff is already too late for the default and refined native trajectories to agree to $10^{-3}$. | Require convergence of a common pre-transient history and a named optical observable under successive step halvings. A single pair of matching step sizes gives insufficient evidence for the late optical trajectory. The relative contributions of delay interpolation and accumulation in the Volterra solve remain unresolved. |
| `ode/itoy`, `ode/toy_ok` | The rotary-force models use CVODE with different seeds and output intervals. Tightening tolerances reduces `itoy`'s cross-runtime maximum from 1.44 to 0.00279. `toy_ok` remains near 2. A native $10^{-10}$ displacement crosses $10^{-3}$ by $t=14.5$ in `itoy` and $t=1.75$ in `toy_ok`. | Verify both angles and both angular velocities across refinements on a stated short interval. Long-time orientation and the sequence of turns remain unqualified. These controls demonstrate sensitivity and tolerance dependence. They do not identify the first differing force evaluation. |
| `ode/waterwheel` | With switching bucket inflow the two runtimes first exceed $10^{-3}$ at $t=6.35$. Tighter CVODE tolerances leave order-one late differences. Uniform inflow removes switching and gives a maximum scaled discrepancy below $8\times10^{-8}$. Both runtimes match the analytic fill $0.5(1-e^{-0.1t})$ to within 0.000140. | Require each bucket to stay within 0.05% of the steady fill (absolute error 0.00025) in the uniform-flow control. The original switched system needs event-resolved comparisons of fill and wheel speed before accepting a reversal sequence. Removing a switch changes the trajectory, so the control alone cannot assign a unique causal rounding event. |

## Reduced Hodgkin–Huxley termination

The independent DOP853 and implicit Radau integrations start at
`(V,n)=(20,0)` and use the analytic limits of the activation rates at
`V=10` and `25`. Both reach 40 and cross `V=50` upwards at 0.01602047,
9.48459199, 18.39282167, 27.30105134 and 36.20928102. Their voltages
agree to within 3e-7 on the 0.25 output grid. The RK4 control at
`dt=.00125` also agrees within .005 voltage units on that grid.

On Windows UCRT64, Gear completes at `toler=1e-8` and `1e-9`.
At `1e-6` its last stored time is 9.25. Internally it rejects a step of
1.309e-5 at 9.47056077 with a scaled local-error estimate 8.04 times
its acceptance limit. At `1e-7` the corresponding figures are 1.5,
3.790e-5, 1.72798449 and 15.63. In both cases the solver returns
`kflag=-4` after repeated local-error rejection at order one, with
`dtmin=1e-12`. The three-iteration corrector has passed before this
test. Corrector exhaustion at minimum step has a different code, −3.
Linux and WebAssembly both reject the `1e-8` case at internal time
9.50180215751 with a step of 1.9595e-6 and an error 22.31 times the
limit. Their last stored time is 9.5. Decreasing `dtmin` to 1e-14 adds
one sample before rejection. Increasing it to 1e-10 allows all 161 rows.
Gear uses the minimum as its starting step, so changing it also changes
the adaptive history. [Native and WebAssembly probe](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47317331351)

Gear uses the maximum component magnitude seen so far, floored at one,
to weight its local error. Its finite-difference Jacobian also uses
`toler` to choose each variable's perturbation. Raising `atoler` from
1e-9 to .01 changes no sample, because this Gear routine receives only
`toler`. In equivalent voltage units `u=V/100`, the Windows `1e-7`
case completes. That experiment changes both Jacobian perturbations and
error weights. It cannot attribute the difference to either alone. The
reference integrations resolve the rapid spike and slow recovery, so a
failed Gear trace does not establish a singularity of the model.

Run `python tools/wasm_probe/check_gear_termination.py PATH_TO_XPPAUT`
with NumPy and SciPy installed to reproduce the measurements. The native
and WebAssembly probe artifacts include the last retained time, actual
failure time, rejected step size and scaled error when the order-one
test fails.

## Reproduce the experiments

The WebAssembly engine probe with **full_corpus** enabled produces
`corpus-qualification.json` for the whole inventory and
`corpus-controls.json` for the controlled comparisons. For a local run,
build the native headless executable and pinned Node wrapper, install NumPy
in the reporting environment, then run

```sh
python tools/wasm_probe/corpus_controls.py \
  --native build/native-cli/cli/xppaut-headless \
  --node build/web/xppaut-node.mjs --report build/corpus-controls.json
python tools/wasm_probe/check_corpus_observables.py build/corpus-controls.json
```

Append `--case ode/hhred` to run a single model and the scalar arithmetic
control. Where the scientific criterion depends on a refinement or a
different physical model, the report lists that result separately from
the shipped fixture.
