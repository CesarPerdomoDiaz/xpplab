# Design: a model builder that writes the .ode file

The private C source reader is in `engine/source/ode_source.c`. It keeps
an exact snapshot and locates supported statements and fields by byte
range. The edit operations, public API and form below are proposed. The
roadmap entry is *A model builder that writes the `.ode` file* under M11.


## Conventions

- **First editable model.** Scalar differential equations, literal parameters
  and initial values, named auxiliaries and a small set of literal integration
  options cover the first teaching examples. Start with `total`, `dt`,
  `trans`, `meth`, `xp` and `yp`, with an explicit choice list for `meth`
  and a known scalar variable for `xp` or `yp`. The form can show other
  recognized constructs read-only. The later sections describe additional
  forms and the checks needed before they become editable.

- **The text is the model.** The `.ode` text in the editor
  (`App.editor` in `app/src/ui_editor.c`) is the only copy. The builder
  reads a new view when the text revision changes. A form edit replaces
  a byte range in that revision. The bytes outside the range keep their
  original spelling, spacing, comments, order and line endings.
- **Items.** The reader splits the text into *items*, in file order. An item
  is a run of one or more lines: a statement, a group of comment lines, or
  blank lines. An item has a kind, a first line and a line count. The kinds
  are in the table below; the reader needs no more of the language than
  that table, and it is not a second parser of the numbers: whether the text
  is a valid model is decided by XPPAUT's own parser (`xppe_load`), as for
  every other file. A statement the reader does not recognise is an item of
  kind `other` (see "Files the builder cannot represent").
- **Names.** New scalar symbols use `[A-Za-z][A-Za-z0-9_]{0,9}`. This is
  the builder's supported spelling. `MXLEN = 10` in
  `engine/xppaut/parserslow.h` bounds the expression symbol table, and
  `add_var`, `add_constant` and `add_ufun_name` clip stored names to that
  length. `find_name` compares the length and the uppercased name after
  `convert`. `NAMLEN = 10` in `newpars.h` also sizes argument names.
  `MAXVNAM = 33` in `form_ode.h` sizes temporary name buffers.
  Refuse a new name before it can be clipped, and compare accepted names
  case-insensitively against the supported declarations and XPPAUT's
  reserved names (`sin`, `t`, `pi`, `done`, ...). The form keeps the
  original spelling of existing declarations, including long names and
  duplicate names. For example, `lecar.ode` has a fixed `ica` and
  `aux ica=ica`. An ambiguous, unsupported or potentially colliding name
  cannot be changed through the form.
- **Canonical form of what the builder writes.** One statement a line, one
  space on each side of `=` in equations and none in `par`, `init`, `number`
  and `@` lists: `x' = a*x - b*x*y`, `par a=1, b=0.5`, `init x=2, y=1`,
  `aux total = x + y`, `@ total=50, dt=0.02`. A differential equation is
  written with the prime (`x' = ...`). Existing fields are edited in place.
  For example, editing `A` in `PARAM A = 1 , B=.5` replaces only the
  bytes of `1`. An ambiguous field or delimiter makes the affected item
  read-only. A new list entry uses a new declaration line when an existing
  line would have to be reformatted.
- **Numbers.** Put the finite-number formatting used by
  `app_format_double` (`app/src/echo.c`) in the shared source-writing
  layer. Use locale-independent decimal text that reads back as the same
  double. Keep unedited values and initial-value expressions such as
  `x(0)=2*pi` as originally written.
- **Order of a new item.** Start new models from `done\n`. Insert complete
  statements at a known item boundary before `done`, following the last
  item of their kind when possible. With no `done`, use a known item
  boundary or a recognized end of file. Preserve an existing file's `done`,
  its absence, and any text after it. When the insertion point is
  uncertain, direct the user to the editor. See the line-ending rule in
  the C API.
- **Units.** XPPAUT has none, and the builder adds none. The panel can show
  a free-text note for a name, kept as a trailing comment (`par a=1  # per
  second`); it does not use it anywhere.
- **Errors.** Form edits check source ranges and declaration structure.
  Apply asks XPPAUT to load the draft and displays the engine's diagnostics.
  The user can keep editing an incomplete draft. Typing and form edits
  leave the loaded model and disk alone.


## What users get

A new user meets the `.ode` syntax before understanding the model. The
builder is a panel beside the editor that shows the model as a form and
changes the text when the form changes. The text stays visible and
editable, so the form teaches the language: a user adds a variable and sees
`x' = ...`, `init x=0` and `par` lines appear.

Use the editor for source outside the form's supported fields and the
existing analysis windows to run the model. XPPAUT reads the resulting
source and computes the results.

### The panel

A window *Builder* (`ui_builder`, in `app/src/ui_builder.c`; opened from
`View > Builder` and by the command `builder`), docked next to the editor.
Its sections follow the order of the table below:

1. **Variables.** A row per scalar differential equation, with its name,
   right-hand side and initial value. An add button creates a new variable
   with an unused name such as `x1`. A future map row uses the same fields
   and keeps its own equation kind. Algebraic constraints and solver
   variables appear separately in **Algebraic system**, initially read-only.
2. **Parameters.** Name and value; a row for each name of the `par` lines.
3. **Fixed quantities and auxiliaries.** Name and expression, in two tables
   (`s = ...` and `aux name = ...`).
4. **Functions and constants.** `f(u,v) = ...` and `number n=...` lines.
5. **Options.** The options of `docs/manual/odefile.md`, grouped as there:
   the integration (`total`, `dt`, `meth` as a menu, ...), the phase plane
   (`xp`, `yp`, the window), AUTO. A field shows the model's own value, or
   the default dimmed when the text has no such option, and writing in it
   updates the unique safe value span or adds a new `@` line.
6. **Parameter sets.** Each `set name {a=2, total=50}` shown as a row; a
   button copies the current parameter values into a new set.
7. **Not shown in the form.** The items of kind `other` listed in file
   order, each with its line number, read-only, with a button that puts the
   cursor on its line in the editor.

A declined edit shows the reason next to its field. Apply displays XPPAUT's
message and line number when a draft fails to load. A row identifies its
source line, and the form follows changes to the editor buffer.

### The data model

| Kind | Statement | Fields |
|---|---|---|
| `ode` | `x' = f`, `dx/dt = f` | name, right-hand side, kind (`ode`) |
| `map` | `x(t+1) = f` | name, right-hand side |
| `algebraic` | `0=f` | unnamed constraint, right-hand-side source |
| `solve` | `solv y`, `solve y = guess` | unknown name, starting guess source |
| `fixed` | `s = f` | name, right-hand side |
| `aux` | `aux name = f` | name, expression |
| `function` | `f(u,v) = g` | name, argument names, body |
| `par` | `par a=1, b=2` | entries: name, value text |
| `init` | `init x=0.1` or `x(0)=0.1` | entries: name, value text |
| `number` | `number pi2=6.28` | entries: name, value text |
| `derived` | `!d = 2*a` | name, expression |
| `option` | `@ total=50, dt=0.02` | entries: name, value text |
| `set` | `set name {a=2, total=50}` | name, entries |
| `comment` | `# text` | text, first comment lines are the description |
| `blank` | an empty line | |
| `done` | `done` | |
| `other` | everything else | the lines, verbatim |

Maps, fixed quantities, functions, constants and parameter sets can appear
read-only until their edit rules and replay cases land.

Entries (`par`, `init`, `number`, `option`, `set`) identify their own value
spans as well as the whole statement. An unrecognized entry remains in
place. The row for an `ode` or `map` can show a unique initial-value
declaration of the same name. With no such declaration it shows XPPAUT's
default of zero. If `init x=...` and `x(0)=...` both occur, list both source
locations and leave that field read-only. Preserve all values and their
order. The expression form `x(0)=...` is an initial-value declaration and
keeps its expression as text.

### Algebraic declarations

XPPAUT records `0=expression` as `DAE` and `solv`/`solve` statements as
`SOL_VAR` in `engine/xppaut/form_ode.c`. Keep `0=` together when writing a
constraint. The parser checks those two bytes before its generic assignment
case. A solve declaration introduces an
algebraic unknown and its optional expression supplies the solver's first
guess. The default guess is `0`. `compile_svars` in `dae_fun.c` requires
equal numbers of unknowns and constraints and compiles the residuals as
a system. A residual can involve several unknowns, so the form shows two
lists, each with its source locations. Source order identifies the
unnamed residuals. A differential state's initial condition remains a
separate field from any algebraic guess.

In the first slice, the user makes DAE changes in the editor. A later DAE
form must add or remove a complete set of unknown and residual statements
as one reversible patch, preserve both lists' order, and present count
errors independently of numerical convergence. Use XPPAUT to validate
the proposed system on Apply. Fixed quantities (`s = expression`) and
auxiliary outputs remain ordinary expressions.

### Round trip with the editor text

1. The reader (`xppe_model_parse`) takes the text and returns the items. It
   is a function of the text alone, needs no loaded model and does not change
   the engine's state.
2. Each form action creates a patch (`xppe_model_edit`) against the displayed
   revision. A patch carries `[start, end)` byte offsets, the expected
   original bytes and the replacement. Multi-field changes carry disjoint
   ranges and commit together. Check the revision and every expected span
   before writing anything. If the editor changed meanwhile, refresh the
   form and ask the user to retry the action on the new revision.
3. Re-read the edited source and verify that the resulting items reflect
   the action. Undo uses the inverse patch to restore the pre-edit bytes,
   including comments and delimiters, while the post-edit revision still
   matches. Manual text changes invalidate the form's pending inverse
   patches, so Undo cannot overwrite the user's typing. Implement Undo as
   a source operation shared by Python and the app's builder commands.
   A no-op, stale action or refusal leaves bytes, history and echo unchanged.
4. The form updates `App.editor` and marks it dirty. Apply is an explicit
   action and uses the existing editor's save and reload path
   (`app_apply_editor`). The source patch and its undo are independent of
   loading. A future live preview would need an isolated engine and the
   correct directory for external resources.
5. **New file.** *New* (`app_new_model`) now offers a blank form (an empty
   model with `done`) and the FitzHugh-Nagumo template as today. The blank
   form is the text `done\n`.

### Spellings the reader accepts

XPPAUT reads more spellings than `odefile.md` lists, and the shipped examples
use them, so the reader accepts them and keeps each as it was written:

- **Declaration words** without regard to case: `par`, `param`, `params` and
  `parameter` for parameters, `init` and `initial` for initial values.
  XPPAUT's `compile_em` accepts additional prefixes. The first reader
  recognizes only these explicit spellings and `x(0)=...`, which is
  recognized before ordinary function declarations. Entries are separated
  by commas or spaces where each value span is unambiguous.
- **Option names** are matched by XPPAUT by their first characters
  (`msc` in `engine/xppaut/load_eqn.c`: the name in the text only has to begin
  with the option's name), so `xplot=t` is `xp=t`, and the names are read
  without regard to case (`TOTAL=100`). The panel recognises an option when
  its name equals one of `odefile.md`, without regard to case; any other
  spelling (`xplot`) is an entry the builder does not know: it is kept as
  text, shown in section 7, and not turned into a field.
- **Entries separated by spaces** (`@ dsmin=1e-5,dsmax=.02,parmin=-.2
  parmax=.5`) are read as separate entries.

The rule for all of them: **a line the reader cannot split cleanly into
entries is not guessed at; it is one item of kind `other`.** A `set` line
whose body the reader cannot split (`lecar.ode` has `set pp
{xp=v,yp=w,xlo=-.6.xhi=1.2,...}`, where a comma is missing) is `other`, shown
read-only, and loaded or refused by XPPAUT as it is.

### Files the builder cannot represent

The form can display recognized fields and preserve the other source:

- Statements the reader has no kind for: `table`, `wiener`, `markov` (and its
  transition lines), `global`, `bdry`, `#include`, interactive `"` lines,
  and statements of XPPAUT that `odefile.md` does not list. The reader
  marks them as opaque, lists their source lines and preserves their bytes.
- Arrays (`x[1..10]' = ...`). The reader sees one item of kind `other`:
  the row it stands for is not one variable. The panel shows it as a
  single read-only row `x[1..10]`. The source reader has no expanded list
  of names. A separately loaded model may show its runtime names.
- The reader keeps a continued statement or a Markov table in one opaque
  range. `read_a_line` in `form_ode.c` recognizes backslashes while scanning
  physical lines, so a backslash in a candidate statement is enough for
  the first slice to withhold edits. When the end of a block is ambiguous,
  mark the uncertain remainder read-only instead of guessing a boundary.
- Interactive text. A line that begins with `"` is tutorial text. A run of
  such lines, and a quoted string whose closing `"` is on a later line, is
  one `other` item that runs to the last line it touches, so a continuation
  line is never read as a statement. The tail of `lecar.ode` (a title line
  and about ten `"` lines, with `{total=100,iapp=.1}` inside them) is one
  item, and the `{...}` inside it is not read as an entry.
- An opaque expression or statement may reference existing names, and an
  include, array, table or Markov declaration may introduce names. Recognizing
  a header does not establish what it defines or uses. The reader needs no
  engine state and performs no search-and-replace inside opaque text. An
  apparent identifier in a comment or a file path has no binding meaning.
  Tutorial commands, event resets, parameter sets and unrecognized option
  aliases can affect the running model and count as opaque when their
  contents were not resolved.

An opaque region with a possible semantic effect blocks adding declarations
and changing names, kind or order. The form gives the blocking source
location. A value edit in a separate, unambiguous existing field remains
available and changes only that field's bytes. Disable an option field when
an unrecognized alias or a duplicate may override it. Renaming, deleting
and moving declarations require a later whole-source reference analysis,
including references in recognized expressions and in related project
files. Until then those edits belong in the editor.

The reader never opens files named by the model. Preserve relative `#include`
and `table` paths verbatim, and keep the original model's base directory
when applying through the editor. A Python text snapshot can be edited and
saved without resolving its dependencies. With external references, the
first `ModelBuilder.model()` refuses to load a detached snapshot and directs
the caller to save it deliberately in the project and use `xpplab.load`.
`Model.from_text` uses a new temporary directory, which would change the
meaning of relative paths.

### Echo as Python

The echo (`app/src/echo.c`) writes accepted builder changes and Undo
through `echo_begin()`, `echo_line()` and `echo_end()`. Apply and Run
record their existing simulation steps separately. Replay checks the
resulting source bytes as well as the numerical output.

The package gets a class `xpplab.ModelBuilder`, which holds the text and
applies the same patches by the same C functions (`xppe_model_edit`), so the
text is the same in the app and in Python, bit for bit:

```python
import xpplab as xs
b = xs.ModelBuilder()                      # the blank form: "done\n"
b.ode("v", "v - v^3/3 - w + I", init=-1)   # add a differential equation
b.ode("w", "eps*(v + a - b*w)", init=1)
b.par(I=0.5, a=0.7, b=0.8, eps=0.08)       # one par line
b.option(total=200, dt=0.05, xp="v", yp="w")
m = b.model()                              # load the edited source
```

The first methods are `ode`, `aux`, `par`, `init`, `option`, `undo` and
`from_file(path)`. They wrap the same source operations used by the panel.
Each method can edit an existing unambiguous field or add a supported
statement, subject to the opaque-source rules. Read-only item properties
locate each declaration and its source spans. `b.text` exposes valid UTF-8
as text and `b.source_bytes` exposes the exact buffer. A self-contained
model loads from a temporary file written in binary mode so the loader
gets those same bytes on Windows and Unix.

The echo of the app writes a method of `b` for each action, and the
scripts begin the builder with its starting text:

- a new blank form: `b = xs.ModelBuilder()`;
- an existing draft: `b = xs.ModelBuilder(TEXT)` with the source as it was
  before the first builder action. Use a snapshot even when the file on
  disk matches the draft, since Apply can overwrite that file;
- *Apply* with the builder: `m = b.model()` and, as now, `sol = m.run()` when
  the run succeeds.

Manual text changes start a fresh source snapshot in the echo before the
next builder change or Apply. For editable drafts that have external files,
the first slice can replay the source edits. Running a detached snapshot
requires the original model's resource context, as described above.

## Where each part goes

Use the same C source-editing functions in both interfaces so a replay
applies the same patch and gives the same `.ode` bytes.

### C API (`engine/api/xppe_model.c`, declared in `xppe.h` and `xpp_instance.h`)

Use a source view separate from a loaded model. Give each caller ownership
of its views and inverse patches so two builders can edit independently.
Settle the exact C signatures with the first implementation:

- `xppe_model_parse` takes bytes and their length and returns the number
  of items or an `XPPE_ERR_*` code. Its result is a source view that belongs
  to that input, separate from the engine's active model.
- `xppe_model_item(int i, int *kind, int *first_line, int *nlines)` and
  `xppe_model_field(int i, int k)` (a string; `k` 0 is the name, 1 the
  expression, 2 the value text, ... as the table of kinds lists), and
  `xppe_model_entries(int i)`, the number of entries of a `par`-like item.
  Include the byte span of each item and resolved field in the source view.
- `xppe_model_edit` validates a supported action against the source view
  and its revision. It returns the new bytes and an inverse patch, or an
  error and the original source. Undo verifies the post-edit bytes or
  revision before applying that inverse.
- `xppe_model_text` gives the bytes and length of the last successful edit.

Choose the next `XPPE_API_VERSION` and matching Python `API_VERSION` when
the public API lands. The source reader works on supplied bytes and opens
no files. Allow lossless editing of UTF-8 without embedded NUL bytes.
Keep undecodable input or uncertain spans read-only and preserve the raw
bytes in the source view. The app's current editor stores a NUL-terminated
buffer, so files with embedded NUL bytes stay outside the editable form.

Treat `\n` and `\r\n` as physical line endings and preserve each line's
bytes. A lone `\r` remains in its physical line. Inserted lines use the
preceding line's ending when it has one, otherwise the following line's
ending, otherwise `\n`. An insertion after a final unterminated statement
needs an explicit delimiter as part of the patch. Undo removes that
delimiter with the inserted bytes. Cover mixed endings, a missing final
newline and the presence or absence of `done` in the source tests.

### Python (`python/src/xpplab/builder.py`)

`ModelBuilder` as above, exported from `xpplab/__init__.py`, with a reference
page in `docs/python/` (and an entry in `python/tests/api_pending.txt` until
the page exists, if the API check asks for one). `Model.from_text` already
exists (`python/src/xpplab/model.py`) and gives the model. The MCP server
gets a tool `edit_model` only if the maintainer wants it, in a later
piece: `check_model` and `describe_model` already read and check files.

### App (`app/src/ui_builder.c`, `app_builder.c`)

- `ui_builder.c` draws the panel and calls the source operations through
  `app_builder.c`. That layer owns the draft revision, Undo and echo. The
  commands in `commands.c` call the same operations as the form.
- The first editable commands are `builder ode NAME RHS`,
  `builder par NAME VALUE`, `builder init NAME VALUE`, `builder aux NAME EXPR`,
  `builder option NAME VALUE` and `builder undo`. An equation or auxiliary
  takes the rest of the command line as its expression. Keep initial
  values as a separate command so spaces in an equation remain part of its
  source. Each later editable kind adds its command and replay case with
  the form control.
- Each action is wrapped in `echo_begin()`/`echo_end()` and writes its line
  only when it succeeded (the patch was accepted), as AGENTS.md asks.

### Documentation

Add `docs/manual/builder.md` to MkDocs and the app's Help index. Link it
from `odefile.md` and teach the first model with both the form and source.
Use the working examples from the acceptance tests. Update the roadmap
when the agreed editable scope has passed the app and replay checks.

## How it will be tested

Goldens must not change: `golden.py check` still reports
`{"nooutput": 10, "ok": 187}`. The work adds functions and a window and
touches no file in `engine/xppaut/`.

### The generated file parses and gives the same numbers

The tests compare a file the builder wrote with a hand-written one, for
the same model:

1. **Text identity.** For every file in `engine/xppaut/ode/` and
   `examples/classics/` (about 200 files): `edit` with an action that
   changes nothing (set a value to the text it has) returns the input, byte
   for byte, and `parse` followed by writing every item's lines in order
   reproduces the file. This is the guarantee for the files the builder
   cannot represent. The list includes `lecar.ode`, whose tail has the
   duplicate name `ica`, the `parmin=-.2 parmax=.5` option line, the
   `xplot=` spelling, the `set pp` line with the missing comma, and the
   multi-line tutorial text; the test also checks that these are the items
   `parse` returns for them (the aux and the fixed quantity both listed, the
   `set pp` line and the tutorial each one `other`), and that
   `ModelBuilder.from_file` then `edit` of a parameter changes only that line.
2. **Generated equals hand-written.** Piece 2 adds
   `tests/models/builder_decay.ode` and `tests/models/builder_logistic.ode`.
   Compare them with the texts made by `ModelBuilder` in
   `python/tests/test_builder.py`. Require a clean load and an empty
   `check_model` warnings field. Match the variable, parameter and auxiliary
   metadata and use `numpy.array_equal` for the two output tables.
3. **Inverse patches.** On a file with mixed line endings and noncanonical
   spacing, edit a single value and compare every byte outside the span.
   Apply Undo and compare every original byte. Cover an insertion before
   `done` and one after an unterminated final statement, multiple fields
   committed together, a no-op, and an old action or undo attempted after
   direct editor input. Confirm stale operations leave source and echo
   unchanged.
4. **Names and opaque references.** An XPPAUT fixture loads a ten-character
   variable and parameter. A new eleven-character name and another long
   name with its first ten characters in common must both be refused by
   the form. A case-only duplicate or reserved function name is also
   refused. Preserve any original source spelling and refuse structural
   changes when an array, include or event has unresolved names. Cover a
   multi-line opaque block, an unknown option alias, duplicate initial
   values and the two `ica` declarations in `lecar.ode`. Check that a
   separate, unambiguous scalar value can still be edited without changing
   the opaque bytes.
5. **Non-ASCII text.** A model with a name in a comment and a description
   in UTF-8, and a path with a non-ASCII folder, round trips unchanged
   (`python/tests/test_unicode_paths.py` is the pattern).

### Models with a known answer

Unless a model says otherwise, run with `meth=rungekutta` and `dt=0.01`.
The analytic comparison allows for Runge–Kutta integration error and
XPPAUT's stored trajectory precision. The comparison of handwritten and
generated model results is exact. Record the observed analytic errors
beside the fixture when adding it.

1. **Exponential decay.** `x' = -a*x`, `par a=0.5`, `init x=2`, `@ total=4`.
   The solution is x(t) = 2 e^(−0.5 t), so x(4) = 2 e^(−2) = 0.2706705664.
   Compare the stored final value with an absolute tolerance of `1e-6`.
   It tests the smallest builder model: one `ode`, one `par`, one `init`, one
   `option`.
2. **Logistic growth with an auxiliary.** `x' = r*x*(1 - x/k)`,
   `par r=1, k=10`, `init x=1`, `aux half = x/2`, `@ total=5`. The solution
   is x(t) = k / (1 + (k/x₀ − 1) e^(−r t)), so x(5) = 10 / (1 + 9 e^(−5)) =
   9.428... (the test computes it from the formula, with `math.exp`, and does
   not store the digits), and the column `HALF` equals `X/2` in every row,
   exactly (the auxiliary is computed from the stored X). The closed-form check
   uses an absolute tolerance of `2e-6`. It tests `aux` and a second parameter.
3. **A map, when map editing lands.** `x(t+1) = r*x*(1-x)`, `par r=2`,
   `init x=0.5`, `@ meth=discrete,
   total=10`. The point x = 1/2 is a fixed point for r = 2 (r/2 · (1/2) = 1/2),
   so every row of X is 0.5, exactly. With `init x=0.25` and r = 2, x₁ = 0.375
   and the sequence tends to 0.5; the test checks the first three terms
   (0.25, 0.375, 0.46875). It tests the kind menu (`map`) and `meth`.
4. **The FitzHugh-Nagumo template** of `app_new_model` against the same model
   built with both sets of options. Compare the model fields and runs bit
   for bit. The expected equilibrium is the solution of
   `v − v³/3 − w + I = 0` and `v + a − b w = 0`, which the test solves with a
   root finder to 1e-13 and compares with `m.equilibria()`; the accuracy is
   that of XPPAUT's Newton iteration, so the tolerance is 10 times `NEWT_TOL`,
   read with `m.get`, not a number typed in the test.
5. **An example with an `other` item.** `lecar.ode` with a parameter edited
   through the builder: the run equals that of `xs.load` of the same file with
   the same parameter set through `m.run(iapp=...)` (bit for bit), and every
   line except the one edited is unchanged in the text.
6. **A coupled algebraic system.** Use `x'=-y`, `init x=3`, `solv y=1`,
   `solve z=0`, `0=y+z-2` and `0=y-z`. Add `aux yout=y` and `aux zout=z`,
   and use `total=2, dt=0.01, meth=rungekutta, newt_tol=1e-9`. The two
   residuals yield `y=z=1`, and the final `x` is `1`. Check absolute
   tolerances of `1e-6` for `x` and `1e-8` for both auxiliaries after the
   first stored row. Removing a residual or separating the `0=` in a
   residual triggers XPPAUT's solve/constraint count error. The first
   source-only test checks the exact read-only round trip of this case and
   the spelling variants in the shipped `dae*.ode` examples.

### API, Python and app

- `tests/api_check.py` (or a C test next to `tests/api_smoke.c`) calls the
  `xppe_model_*` functions on the cases above, including an empty text, a
  text with no `done`, a text ending without a line end, `\r\n` text, a
  100,000-byte opaque line submitted only to the source reader, and
  undecodable source whose original bytes are returned read-only.
  The sanitizer and valgrind jobs run it as before.
- `python/tests/test_builder.py` runs the five groups above.
- `tests/app_check.py` runs the `builder` commands, then reads `editor` text
  back and `xppe_load`s it.
- `tests/replay.py` gets one case per action (the case table has a list of
  line patterns per case, as `missing_lines` uses). A case checks that the
  saved script contains **that action's own line**, so a case where the
  action is skipped fails:

  | Action | Pattern the script must have, after the previous one |
  |---|---|
  | start from a blank form | `^b = xs\.ModelBuilder\(\)` |
  | add an equation | `^b\.ode\("w",` |
  | add parameters | `^b\.par\(` |
  | set an initial value | `^b\.init\(` |
  | add an auxiliary | `^b\.aux\("` |
  | set an option | `^b\.option\(` |
  | undo an accepted source edit | `^b\.undo\(\)` |
  | apply | `^m = b\.model\(\)`, then `^sol = m\.run\(\)` |

  Each case saves the resulting `.ode` bytes, applies the model and exports
  its CSV. Replay must reproduce the source and the CSV byte for byte. A
  mixed-edit case sets the editor buffer through the app test harness and
  checks that the next recorded action starts from that edited snapshot.
- A failed action (a refused name) writes no line: the case checks that the
  script has no `b.ode("x",` after it.

## The pieces, one pull request each

1. **Source reader and patches.** The private reader supplies byte ranges
   and opaque boundaries with identity tests across the example files.
   The private scalar patch can replace one existing numeric parameter or
   initial value. Declaration aliases and case differences share one
   namespace. It refuses duplicates and opaque declarations or includes
   that could override the selected field. Applying a patch checks the
   editor revision and old bytes and returns an inverse for the next
   revision. The independent public source handle in `xppe.h` owns its
   revision and history.
   Python's `ModelBuilder` exposes scalar edits and can load a snapshot
   from the edited bytes. A line-based edit replaces the right-hand side
   of a recognized single-line differential, map, fixed or auxiliary
   declaration. Insertion is a later step.
2. **Python: `xpplab.ModelBuilder`** (`python/src/xpplab/builder.py`,
   `__init__.py`, the reference page): the first editable scalar slice,
   comparison fixtures for decay and logistic growth, and source checks
   for `lecar.ode` and the DAE examples. Needs 1.
3. **App: the panel, read-only** (`app/src/ui_builder.c`, `ui_menu.c`,
   `app.h`): scalar fields, the algebraic system and the opaque source
   locations. Needs 1.
4. **App: editing, the commands and the echo** (`app_builder.c`,
   `commands.c`, `echo.c`, `tests/app_check.py`, `tests/replay.py`): scalar
   and expression edits in the existing Editor, with a shared Undo stack
   and tests for stale actions, byte identity and replay.
   Needs 2 and 3.
5. **App: new models and the first-model tutorial** (`app_new_model`,
   `app_new_template`, the *New* menu). Named templates make independent
   copies of shipped models. New declarations can be entered in the
   source editor.
6. **Documentation** (`docs/manual/builder.md`, `odefile.md`, `mkdocs.yml`,
   the Help index): cover the verified form and its source limits.
7. **Later slices:** add insertion and other declaration forms with their own
   fixtures and replay actions. DAE editing, arrays, whole-model renaming,
   removing or reordering declarations, and an MCP editing tool each need
   their own design review before implementation.

Pieces 1 and 2 are the library; 3 to 5 the app. Pieces 2 and 3 do not
depend on each other.

## Open design decisions

- The reader is a new piece of code that recognises statements. It does not
  evaluate, and the engine's parser stays the judge, but it is a second place
  where the syntax is written; piece 1 tests it against every example file
  for that reason. If the maintainer prefers that the engine's own parser
  report the statements (as items with line numbers), that is a change in
  `engine/xppaut/` and needs a marked upstream edit; this note does not
  propose it.
- Whether `Insert` in the editor (`snippets_menu`) stays beside the builder or
  is replaced by it.
