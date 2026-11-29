# Synchronization comparison

Compare the phase difference predicted for a pair of weakly coupled
oscillators with an observable from a full model. If the full model also
outputs amplitudes, view them alongside the phase error.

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

The first full-model lag sets the initial condition of the reduced run.
XPPAUT's CVODE integrates the phase equation on the full model's saved time
grid. The phase curves wrap at half a cycle. The signed circular error is
the observed lag minus the reduced lag, also wrapped to half a cycle.
Amplitudes retain their original units. The full model defines the
observable being compared. For a system with amplitude-dependent angular
speed, a geometric angle can differ from asymptotic phase.

The [phase lesson](../learn/phase.md) compares symmetric diffusion and
coupling through a single coordinate. [Phase reduction](phase_model.md)
reports fixed points and their stability for identical oscillators.

## Commands and Python

After `run` and `prc stored`, use `phase_model` to record the coupling
expressions and then `phase_compare STRENGTH DETUNING LAG AMP1 AMP2 FILE`.
Use `- -` to omit the amplitudes. `FILE` occupies the rest of the line.
Export with `export comparison.csv analysis`.

In Python, use [`Model.phase_model`][xpplab.Model.phase_model] and
[`Model.phase_comparison`][xpplab.Model.phase_comparison].
