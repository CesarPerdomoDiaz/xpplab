---
template: parameter-map.html
---

# Parameter maps

How does an observation change when you vary two inputs together? Choose
an experiment and press **Run one row**. Each cell starts a fresh XPPAUT
integration. Inspect a cell to see the trajectory and the measured sample.

<!-- parameter map panel -->

## Predict the displacement

[Open the oscillator](parameter-maps.md?lesson=harmonic). A spring without
friction obeys $\ddot X=-\omega^2 X$. Release it from $X(0)=a$ at rest.
Its position after eight time units is $X(8)=a\cos(8\omega)$.

1. Before computing all 35 cells, predict the middle row. What happens if
   you change the sign of $a$? Press **Resume map** and check your prediction.
2. Select $\omega=1$ and $a=1$. The mass has completed one revolution of
   its phase portrait and part of another. Read its final position and the
   absolute error. Compare the row for $a=1/2$.
3. Scroll through a row with the arrow keys. A small final displacement
   can be a zero crossing. Check the full trajectory before drawing a
   conclusion about damping.

## Compare excitation and inhibition

[Open the Wilson–Cowan map](parameter-maps.md?lesson=wilson_cowan).
Every trial starts at $U=0.27$, $V=0.25$. The first 64 time units are
shaded. Each cell gives the largest sampled excitatory rate $U$ on
$64\le t\le128$, including both endpoints. The marker shows the first
stored occurrence of that value in the window. Several nearly equal peaks
can round to the same stored number.

1. In the middle row, compare columns −3, 0 and 3. Their drives are
   $-3/32$, $0$ and $3/32$ at zero bias. Which trajectories keep oscillating
   over the observed interval?
2. Keep the drive fixed and increase the inhibitory bias by moving up one
   row at a time. Compare both the maximum and the shape of the trajectory.
3. At zero bias [locate the Hopf point with AUTO](continuation.md?lesson=wilson_cowan).
   A finite maximum cannot establish the stability or existence of a
   periodic orbit. Use the [population lesson](../learn/neuroscience.md#where-does-each-population-stop-changing)
   to examine the corresponding phase portrait.

## Keep the evidence

- **Cell model** downloads the selected coordinates and integration
  settings. [Open it locally](index.md#open-your-own-model), apply the file
  settings and simulate to recover both state variables.
- **Export CSV** includes all 35 cells in trial order. The first coordinate
  varies fastest. A blank measurement has an explicit status. **Cancel**
  retains completed trials. Later cells remain unrun. A failed trial or
  incomplete trajectory stops the study at its own coordinate.
- **Save map** preserves the model, settings, engine identifier, selection
  and trial diagnostics. Reopening checks the same WebAssembly engine and
  recomputes every attempted cell. Only a verified interruption can resume.
  A failed or unresolved trial requires a fresh run.
- **Download Python replay** uses an XPP Lab build with
  [`run_grid`](../python/simulation.md) to repeat the measured prefix and
  compare every cell. It prints the path of a native study archive for
  [desktop inspection](../reference/study.md) and MCP. A partial export
  produces a partial native study. Its stop reason is the requested trial
  budget. The browser JSON retains the original reason.

[Video Library](../videos.md#study-wilson-cowan) ·
[Strange Lab on YouTube](https://www.youtube.com/channel/UCnzxBLkkjnatAy6deQ9wr2Q)
