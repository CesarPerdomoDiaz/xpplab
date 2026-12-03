# new

Start a new model from a template, ready to edit.

## Syntax

```
new
new blank
new TEMPLATE
```

- **In the app:** File > **New model** (Ctrl+N; ⌘N on a Mac).
- **Choose a system:** File > **New from template**.
- **In Python:** `m = xs.Model.from_text("...")`, with the model's text.

## Description

`new` opens a small working model, the FitzHugh-Nagumo neuron, as
`untitled.ode`, and shows it in the editor. Change its equations into your
own, apply them with **Apply** (Ctrl+Enter) or [save](save.md), and save it
under a name of yours. Starting from a model
that already runs saves looking up the format.

The named templates copy a shipped model to **Documents/XPP Lab** and
open that draft in the Editor. Each copy gets its own file name. Use the
form to edit parameters, initial conditions and recognized equations.
**Blank model** creates a separate file with only `done` and opens it
in the Editor. Use [Model builder](builder.md) to add equations and
other declarations before applying the draft.

## Examples

### The template

1. Start a new model with `new`, and list it with `whos`.

```
new
whos
```

```python
import xpplab as xs

m = xs.Model.from_text("""
v' = v - v^3/3 - w + I
w' = eps*(v + a - b*w)
par I=0.5, a=0.7, b=0.8, eps=0.08
init v=-1, w=1
@ total=200, dt=0.05, xp=v, yp=w
@ xlo=-2.5, xhi=2.5, ylo=-1, yhi=2.5
done
""")
print(m.variables, dict(m.parameters))
```

The command window answers:

```
Loaded untitled.ode: 2 variables, 4 parameters.
Variables (initial value): V=-1 W=1
Parameters: I=0.5 a=0.7 b=0.8 eps=0.08
Output columns: 3. Method rungekutta, total 200, dt 0.05.
```

How to read it. The template has every part a model needs: equations,
parameters, initial values, options and `done`. The Python block writes
the same model as text.

## Settings

Template names are `oscillator`, `pendulum`, `vanderpol`, `fhn`, `lorenz`,
`brusselator` and `logistic-map`. The latter two open editable copies of
the systems used in the gallery. With no name the FitzHugh–Nagumo starter opens.

To follow a Hopf bifurcation, choose the **Brusselator** template. Its
shipped parameters give a stable limit cycle. Set `b=1`, use the
**Phase Plane** to examine the nullclines, then enter the commands below.
The equilibrium is `x=1, y=b`. Its Jacobian has determinant 1 and trace
`b-2`, so the Hopf point occurs at `b=2`.

```
set b=1
auto set ds=.02 dsmax=.05 parmax=3 nmax=100
auto steady b
```

To build the same system from scratch, start with **Blank model**. Insert
parameters `a=1,b=1`, equations `x'=a-(b+1)*x+x^2*y` and
`y'=b*x-x^2*y`, and initial values `x=1,y=1`. Apply, run, and use the
same continuation commands. Choose **Logistic map** to edit a discrete
system instead. Run it at `r=3.2` and inspect the alternating late iterates.

## Results

- **The model** `untitled.ode` is open and in the editor.
- **In Python** `xs.Model.from_text()` loads a model from its text.

## More about

**Where it is kept.** Until saved under another name, `untitled.ode`
lives in the app's own settings folder; [save](save.md) without a name
writes it there.

## Tips

- Save the new model under its own name, in its own folder, before
  building on it.
- [The ODE file](../manual/odefile.md) lists everything a model file can
  hold.

## Algorithms

The template is written and opened as any model; nothing is computed
beyond its first run.

## When it fails

Save or revert unsaved source before opening a named template. If the
template is missing, check the application's installed examples folder.

## References

- Ermentrout, B. (2002). *Simulating, Analyzing, and Animating Dynamical
  Systems: A Guide to XPPAUT for Researchers and Students*. SIAM.

## See also

- [save](save.md): save it under a name.
- [open](open.md): open an existing model.

## Version history

Introduced in 0.1.0.
