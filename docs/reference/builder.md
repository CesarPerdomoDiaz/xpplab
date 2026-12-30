# builder

Edit scalar declarations and expressions in the `.ode` source draft.

## Syntax

```
builder
builder par NAME VALUE
builder init NAME VALUE
builder number NAME VALUE
builder option NAME VALUE
builder expression LINE FORMULA
builder insert DECLARATION
builder remove KIND NAME
builder inline PARAMETER
builder rename KIND NAME NEW_NAME
builder undo
builder redo
builder check [c|rust]
builder write FILE.ode
```

In the **Editor**, open **Model builder**, enter a value and press Enter.
The source below the form shows the edit. Press **Check** to load the
draft in a separate XPPAUT engine. Press **Apply** to save it and start
a fresh simulation. **Undo source edit** and **Redo source edit** move
through the builder's changes.

## Description

The builder edits an existing parameter, constant or initial condition exactly
where it is declared. For a differential equation, map, fixed quantity,
auxiliary, function body or algebraic residual, it replaces the
expression at the displayed source line.
It keeps the rest of the source, including comments,
spacing and opaque statements. `builder write` writes a copy of the draft
and leaves the original file and loaded model in place. Choose a separate
path for that copy. To replace the open model, [save](save.md) checks
the equations before applying them.

Choose **Add declaration** to insert one equation, map, parameter, initial
value, constant, function, auxiliary, fixed expression, integration
setting, residual, or algebraic solver guess. The builder inserts before `done` or at the end
of a draft with a recognized final statement. Use `new blank` to start
with an empty model. The engine validates all declarations together when
you apply the draft.

In **Manage declarations**, **Remove** deletes an unused named declaration. Removing a
state also removes its initial value in the same undo step. Use `ode`,
`map`, `par`, `init`, `aux`, `fixed`, `option`, `solve`, `number` or `function` as `KIND`.
When removal is refused, the Editor lists each source line containing a
recognized use and each opaque statement that prevents a complete check.
A function argument of the same name is local to that function.

For a parameter, **Replace uses with value and remove** (`builder inline NAME`
or Python's `b.inline_parameter("name")`) substitutes its declared numeric value
in recognized formulas and removes the declaration in one undo step. For
example, `par gain=-2e-1` and `gain^2` become `(-2e-1)^2`. Other parameters in
the same list keep their spelling. This freezes the source value, including
when a loaded session has temporarily changed the parameter.
Name-valued settings, indirect symbol access or mutation, uncertain calls,
opaque statements, and edits exceeding XPPAUT's line limit require manual
source edits.
**Rename** changes a definition and its unambiguous references in one
undo step. A state rename also updates its initial value and recognized
axis settings. Name collisions, opaque statements and ambiguous call
syntax cause the rename to be refused.

Select **Function** and enter a name with its argument list, such as
`rate(q)`. The structured form accepts one to nine distinct argument
names. It preserves the signature when editing the body. A rename
refuses a matching local argument so it cannot change a function's
scope. Renaming a function updates the definition and its recognized calls.
Choose a name distinct from XPPAUT's built-in functions, constants, time
variable and argument slots. These names are checked before a structured
insert or rename changes the draft.
Use the source editor to change its arguments.

## Examples

### Change the growth rate of a logistic model

From a model with `par rate=.5, carrying=3` and `init x=1`, set the growth
rate and starting population before opening the exported model.

```
builder par rate 1.25
builder init x .75
builder write logistic-edited.ode
open logistic-edited.ode
```

```python
with xs.ModelBuilder.from_file("logistic.ode") as draft:
    draft.par(rate=1.25)
    draft.init(x=.75)
    with draft.model() as model:
        population = model.run()
```

## Settings

Names ignore case. Use a finite decimal value in the source form,
including scientific notation such as `1.25e-2`.
Edit an existing integration setting with its `@` field in the Editor,
`builder option DT .025`, or `b.option(dt=".025")` in Python. Supported
fields are DT, DTMIN, DTMAX, T0, TOTAL, TRANS, BOUND, TOL, ATOL and NOUT.
TOLER, ATOLER and NJMP share the TOL, ATOL and NOUT fields respectively.
NOUT accepts positive decimal digits. A repeated setting, including an
alias, or an opaque option line makes the edit ambiguous. The source keeps
its original option name, surrounding settings, spacing and line endings.
Apply the draft to use the new values in a simulation.
Use a single-line expression with no leading or trailing space. XPPAUT
checks the edited formula when the model is opened or applied.

## Results

The editor shows the modified draft and marks it as dirty. Each accepted
edit, undo, redo and export is written to the saved Python session.

### Checking a draft

`builder check` and `builder check c` ask XPPAUT to load the exact source
bytes. The current model, parameter values, results and files are left
in place. In Python, `draft.check(path)` returns the variable and parameter
names. Give the intended model path so relative includes and tables are
read from that folder. For a self-contained draft use `draft.check()`.
The optional `builder check rust` tests the experimental Rust compiler's
supported subset.

For an unknown name, look for the failing expression and caret. Select
**Show line** if the editor found a source location. Fix the text or use
`builder undo`, then check again. A successful load says nothing about
the time horizon, solver choice or stability. Run the model and inspect
the [integration report](run.md).

Checking loads a model with the same permissions as opening it, including
any external dependencies. Only check trusted sources. To keep unfinished
text without applying it, use `builder write` with a separate file name.

## More about

A manual source edit starts a new undo history when the builder next
reads it. Undo then operates only on changes made by the builder to that
source revision.

## Tips

Use the source editor for multiline edits and changes to function signatures.
To inspect another copy, export the current draft before opening a
different model.

## Algorithms

The source reader locates the selected value by byte span. The same C
patch implementation serves the editor and Python's `ModelBuilder`.
An inverse patch restores the original bytes.

## When it fails

| Problem | What to do |
| --- | --- |
| Duplicate declaration or opaque source may define the value | Resolve the declaration explicitly in the source editor. |
| Insertion reports a duplicate or opaque statement | Choose an unused name or add the declaration in the source editor after checking the surrounding code. |
| Expression used as an initial value | Edit the expression in the source editor. |
| No editable expression at this line | Check the line number. Use the source editor for continued lines and statements with inline comments or array notation. |
| Embedded NUL bytes | Read or export the original bytes in Python. The desktop text buffer shows only the prefix it can display. |

## References

See the [model-builder design](../design/model-builder.md) for the source
formats and edit rules.

## See also

- [new](new.md), [save](save.md) and the [ODE format](../manual/odefile.md).
- [Python API](../python/reference.md#model-source-editing).

## Version history

Added during XPP Lab 0.3.0 development.
