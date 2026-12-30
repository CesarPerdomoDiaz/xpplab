# Welcome to XPP Lab

XPP Lab is a workbench for dynamical systems: you write the equations,
then simulate them, explore their phase plane and compute bifurcation
diagrams with AUTO. Under the hood it runs **XPPAUT 8.0**, the program by
Bard Ermentrout that a generation of scientists has used, with its own
numerical code. Open an XPPAUT `.ode` file directly. If a model needs
an external file or an unsupported feature, read the diagnostic in the
Command Window before using the results.

## A first look in one minute

1. [Open the Morris-Lecar neuron model](example:lecar.ode). It is a classic
   two-variable model of a nerve cell.
2. [Run it](cmd:run). The **Time Series** tab shows V and W over time.
3. Open the **Phase Plane** tab and [draw the nullclines](cmd:nullclines).
   Click anywhere in the plot to start a new trajectory from that point.
4. In **Workspace > Parameters**, drag the `iapp` slider (the injected
   current). The solution updates as you drag.
5. [Find the equilibrium](cmd:eq) near the current state. The command window
   reports the eigenvalues. Use `eq inspect` to see
   which stability checks passed. A diamond marks an unresolved result.

## The windows

| Window | What it is for |
|---|---|
| Models | Example models and recent files. Hover a name for a description. |
| Workspace | Parameters, initial values, numerics, sets, Range, Many runs, and Python. Use the section selector when the panel is narrow. |
| Range results | Inspect a measurement or an equilibrium row. Use [Range](../reference/range.md) to start a new calculation. |
| Editor | The `.ode` file. Press Ctrl+Enter to apply changes. |
| Time Series | Variables against time. |
| Phase Plane | One variable against another, with nullclines and flow. |
| Bifurcation | AUTO: follow equilibria and periodic orbits as a parameter varies. |
| Study map | Open a grid or a basin archive and inspect cells, missing values and comparisons. |
| Command Window | A log of what happened, and a command line that takes commands or Python. |
| Help | This manual. Press F1 any time. |

Every window can be dragged, docked, stacked in tabs or closed. Choose
**View > Text size** to enlarge the labels. To fit the panels to the
current text and window size, use **View > Reset window layout**.
Resetting replaces a custom arrangement. Changing the text size alone
keeps it.

On a small display, **Panels** brings a tab forward even if its title
is hidden. **Settings** holds the integration time, numerical method,
**Live** and **Keep curves**. **Tools** offers the analyses in the
**Run** menu. Press **F5** to run from any tab. In a short bifurcation
plot, use the row button to inspect a point or isolate a traversal.

## Finding an action: the command palette

Press **Ctrl+Shift+P** (**Cmd+Shift+P** on a Mac), or choose **View >
Command palette...**, and type part of what you want: `nullclines`,
`export mat`, `liapunov`. The palette lists every menu action and every
command of the command window that matches, each with a line about what it
does and its shortcut. Words may come in any order and in any case; they
are looked for in the name and in the description, and a match in the name
ranks first. With nothing typed, the actions you used last come first.

Move with the Up and Down keys and press Enter, or click, to run the
action. It does exactly what its menu item or command does, so the command
window and **Save session as Python script** show the same as if you had used the
menu. An action that cannot run now, for example `auto from` before AUTO
has a branch, is greyed out with the reason. A command that needs more than
its name (`set`, `export`) is put in the command line for you to complete.
Escape closes the palette.

![The command palette, searching for auto](../images/command-palette.png)

## Saving your work

- **Figures**: every plot has an **Export...** button. Choose *PNG* for an
  image exactly as shown, or *SVG* for a vector figure that stays sharp at
  any size, for papers and posters.
- **Data**: **File > Export data as CSV or MAT** saves the last run for
  spreadsheets, MATLAB or Python. A name ending in `.mat` gives a MATLAB
  file that `load` reads directly.
- **Models**: **File > Save** (Ctrl+S) writes the `.ode` file. Parameters
  you changed in the Workspace are not written into the file; put values you
  want to keep in the file, or in a named `set`. The examples that come with
  XPP Lab stay as they are: when you save an edited example, your version
  goes to a copy in the folder *XPP Lab* in your *Documents*, and you go
  on working with the copy.

## Where to go next

- [Tutorial: your first model](tutorial.md), from writing the equations to a
  bifurcation diagram, step by step.
- [Tutorial: why does a neuron fire?](neuron-tutorial.md), from a
  simulation to the bifurcations where the Morris-Lecar neuron starts to
  fire.
- [Bifurcation analysis with AUTO](auto.md).
- [The .ode file format](odefile.md), the complete reference.
- [Coming from XPPAUT](xppaut.md), if you already know XPPAUT.
- [Coming from MATLAB](matlab.md), if you know `ode45`, `fsolve` and `eig`.
- [Coming from AUTO-07p](auto07p.md), if you know `IPS`, `ICP`, `NMX` and the
  labels LP, HB, BP.
- [Codimension-two bifurcations](codim2.md), the curves of folds and of Hopf
  points in two parameters, with a worked example.

> Tip: if you know XPPAUT's keyboard commands, they still work: I G
> integrates, N N draws nullclines, S G finds an equilibrium. See
> [Commands and keyboard shortcuts](commands.md).
