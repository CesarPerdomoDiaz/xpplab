# Design: importing SBML and NeuroML models

The 0.3.0 development build supports the first SBML subset through the
desktop app, Python, the `xpplab-import` command and MCP. Later development
also provides an experimental import for isolated NeuroML point cells.

In the desktop app, choose **File → Import SBML**. Select the SBML XML
and a new `.ode` file for the result. The converter uses the Python
selected in XPP Lab. Install `xpplab[sbml]` in that environment and use
`python use PATH` in the command window to select it if needed. The app
opens the generated source for inspection before running it. Conversion
errors appear in the log. The original XML is kept and an existing ODE
file is refused. The desktop can also start the same workflow with
`xpplab --import-sbml model.xml converted.ode`.

Systems biology shares models as SBML, computational neuroscience as
NeuroML. Importing them gives the models people already have to XPP Lab's
analysis (phase plane, AUTO, control design) without retyping them. The
result of an import is an ordinary `.ode` file that opens in the editor,
as `docs/vision.md` asks: the researcher reads it, edits it and keeps it.

This note was written after trying the riskiest assumption, that a generated
`.ode` file can carry real models. The trial (a throwaway converter, not
committed) is reported in [What the trial found](#what-the-trial-found), and
the limits it hit are in the sections that deal with them.

## First SBML implementation

Start with SBML Level 3 Version 2 Core reaction systems. Require fixed
positive compartment sizes with explicit spatial dimensions 1–3, literal
or supported assigned initial species values, fixed parameters and literal constant
stoichiometries. Kinetic laws can refer to species, compartments, constant
global or local parameters, and time. The MathML subset is arithmetic,
power, exp, ln, sin and cos. The first implementation validates SBML
structure and references, then applies the subset checks before producing
any `.ode` output. The tables below describe later expansion.

| Feature | Initial support |
| --- | --- |
| SBML Level 3 Version 2 Core | Fixed-compartment reaction models in UTF-8. libSBML checks structure and references. |
| Species amounts and concentrations | Amounts are integrated. Requested concentrations are exposed separately, including for boundary and constant species. |
| Compartments and stoichiometry | Literal positive size, constant dimensions 1–3, literal finite nonnegative coefficients. |
| Reaction conversion factors | A model or species `conversionFactor` can name a fixed global parameter with a finite literal or assigned value. A species setting overrides the model default. |
| Parameters and time | Fixed globals, global parameters governed by explicit rate rules, reaction-local literals, local shadowing, and the SBML time symbol in rate rules and kinetic laws. Units and time scale are preserved. |
| MathML | Literal integers and reals, arithmetic, power, exponential, natural logarithm, sine and cosine. |
| Identifiers | Case-sensitive SBML IDs map to distinct generated XPPAUT names, including native reserved names and case-only differences. The `.ode` header records the mapping. |
| Units | Source units are recorded as comments. libSBML unit consistency checks and unit conversion are outside this subset. |
| Initial assignments | Species and global parameters accept real or integer literals and global parameter initial-value references with addition, subtraction and multiplication. Forward dependencies are resolved before dependent values. A concentration-valued species scales by its compartment size. An assignment overrides a declared initial value. |
| Changing values and extensions | Other initial assignments, assignment or algebraic rules, rate rules on other targets, events, constraints, function definitions, packages and other MathML constructs are refused. |
| Desktop | Choose **File → Import SBML** to convert a model and open the generated `.ode` in the Editor. |

For a species amount \(A\) in a compartment of size \(V\), an initial
concentration \(C_0\) gives \(A_0 = V C_0\). In formulas the species
identifier is \(A\) if `hasOnlySubstanceUnits` is true and \(A/V\)
otherwise. Keep the amount as the integrated state and export concentration
as a separate column where needed. Test-suite settings can request either
quantity independently of how that identifier appears in formulas.

### Numerical range and initial values

The converter rejects a nonzero number or initial product that becomes
zero in binary64, and any initial concentration outside the binary64
range. For example, a concentration of `1e-200` in a volume of `1e-150`
would initialize the integrated amount to zero. Import stops before
writing a file. An actual zero, including exact cancellation in a
supported initial assignment, is allowed.

The C solver holds binary64 state and exports binary32 samples. An amount
of `1e-100` survives in the state and in the generated source, while the
initial trajectory sample rounds to zero. In that case the Python C
backend emits a `RuntimeWarning` and the generated file identifies the
affected quantities. Check the original units and rescale the model
consistently before interpreting those columns. This check covers the
initial amounts, concentrations, compartment sizes and global parameters.
It cannot predict the later trajectory or remove ordinary rounding error.

Supported initial assignments are evaluated once, at import time,
in binary64 by traversing the validated polynomial MathML in operand order. Dependencies
can refer to the initial value of another supported global parameter. Parameter
results must be finite and may be negative. Species amounts must be finite
and nonnegative. The importer refuses cycles, compartment or stoichiometry
targets, references to species or time in initial assignments, and rules that would change the compartment volume. Editing a parameter in the translated ODE
leaves the generated initial value at its imported value. To recompute it,
edit the source SBML and import again. The subset accepts at most 255
assignments and 64 MathML elements per expression, subject to the model's
other limits. [SBML Level 3 Version 2 Core specification](https://sbml.org/documents/specifications/level-3/version-2/core/)

The SBML reaction law gives an extent rate \(r_j\). The general amount
equation is \(\dot A_i = f_i \sum_j \nu_{ij} r_j\), where species
`conversionFactor` takes precedence over the model factor and the absence
of both gives \(f_i=1\). For example, take a reaction \(A\to B\) with
unit stoichiometry and rate 3. A model factor of 2 and a species factor
of 4 on \(B\) give amount derivatives of −6 and +12. The factor scales
the reaction contribution after XPPAUT evaluates the rate. Initial amounts
still come from the species declaration, and concentration is still amount
divided by compartment size. [SBML Level 3 Version 2 Core, §§4.2, 4.6 and 4.11](https://sbml.org/specifications/sbml-level-3/version-2/core/release-2/sbml-level-3-version-2-release-2-core.pdf)

A rate rule on a global parameter generates a native state for that quantity.
Its finite initial value comes from the declaration or a supported initial
assignment. The right-hand side may reference time, other global states,
fixed compartments and species in their declared amount or concentration
units. A reaction-local parameter shadows a global only in that kinetic law.
A model containing only coupled parameter rate rules has no dummy chemistry.
Conversion factors must remain fixed.

Later support for concentration rate rules with changing size needs
\(\dot A = V\dot C+C\dot V\). Concentration assignments need the applicable
compartment size. A reaction-defined amount is preserved across an event
that only changes its compartment. An event assigning both size and
concentration requires the assigned size for the amount conversion, and
the SBML trigger and assignment evaluation semantics still apply. Keep
these combinations disabled until those cases have independent tests.
[SBML Level 3 Version 2 Core, §§4.6.5 and 4.12.5](https://sbml.org/specifications/sbml-level-3/version-2/core/release-2/sbml-level-3-version-2-release-2-core.pdf)

### Conformance target

`tools/sbml_scope.py` inventories the official suite at the pinned
revision. It records a reason for each excluded case, including cases
without a Level 3 Version 2 Core variant, and a SHA-256 for each XML file
read. The counts describe coverage of the supported subset. Numerical
conformance requires successful conversion and comparison with the
suite's reference outputs.

```sh
git init build/sbml-test-suite
git -C build/sbml-test-suite remote add origin https://github.com/sbmlteam/sbml-test-suite.git
git -C build/sbml-test-suite sparse-checkout set cases/semantic
git -C build/sbml-test-suite fetch --depth=1 --filter=blob:none origin cf38585fac5de8e0e90112febb62851ee2181816
git -C build/sbml-test-suite checkout --detach FETCH_HEAD
git -C build/sbml-test-suite rev-parse HEAD
python tools/sbml_scope.py build/sbml-test-suite/cases/semantic build/sbml-scope.json
```

On revision `cf38585fac5de8e0e90112febb62851ee2181816`, 292 of 1,823
cases fit the supported subset. Fixed conversion factors added 15 cases to
the original 231. Species initial assignments added another 24. Their largest
absolute discrepancy was \(2.97\times 10^{-8}\) or less across all reference
samples. Global parameter rates add 20 cases and reproduce all 272 earlier
translations byte for byte. The largest new absolute discrepancy was
`5.50e-7` or less, within the official tolerances. The added cases include
time-driven parameter states, coupled rates and mixed reaction kinetics.
For case `00893`, the exact third state is `0.001 + 0.25*t^2`.
At the final time 8 its value 16.001 rounds to 16.000999450683594 in
the stored trajectory. The published double-precision reference agrees
with the formula within `4.3e-14` over the grid.
The harness compares every eligible case at the suite's
tolerances and checks that the importer refuses each excluded L3V2 file.
[Official test-case format](https://sbml.org/software/sbml-test-suite/docs/test-case-details/)

Manual XPPAUT translations of cases `00001` (amounts) and `00586`
(concentrations, compartment size 1.5) matched both reference species at
all 51 times. Maximum absolute differences were `6.3e-10` in amount and
`7.1e-8` in concentration. In case `00586`, the state starts at amount
2.25 for a concentration of 1.5. The kinetic law reads concentration
and the exported concentration divides the integrated amount by 1.5.

The importer matched all 292 eligible cases at the published tolerances
on the pinned revision. It refused all 1,400 out-of-scope files that
provide an L3V2 variant. Another 131 cases lack that variant. Imported
cases `00001` and `00586` had maximum absolute errors of `6.27e-10` and
`7.04e-8`. Cases `01807` and `01808` exercised IDs differing only by
case. The new factor cases cover three-step reactions (`00975`–`00977`),
boundary species (`01730`–`01732`) and kinetic laws whose local parameters
share names with global factors (`01739`–`01741`). Their largest absolute
error was below `1.15e-7`. All original 231 cases generated byte-identical
`.ode` source when compared with the earlier importer.
A separate two-compartment analytic fixture checks non-unit
stoichiometry, global and local parameter shadowing, a boundary species,
and a time-dependent source.

Fixed global parameter initial assignments add `01184` (an omitted literal)
and `01185` (an overridden literal). Their maximum absolute discrepancy was
$9.54\times10^{-8}$ in each case. The conformance report records each eligible
model's generated ODE SHA-256. All 270 earlier ODEs remained byte-identical
and their maximum numerical discrepancies were unchanged. An independent
two-compartment test reverses declaration order across three parameters,
feeds the result into a model conversion factor, and initializes one species
by amount and another by concentration.

```sh
python -m pip install ".[sbml]"
xpplab-import model.xml --out model.ode
PYTHONPATH=python/src python tools/sbml_conformance.py --check-pinned \
    build/sbml-test-suite/cases/semantic build/sbml-conformance.json
```

The pinned check requires 292 passes, 1,400 documented refusals and
131 missing variants. It compares all 292 qualifying XML and generated
ODE SHA-256 values with the archived
`rust/qualification/cycle-iv-imports.json`. A changed model cannot
compensate for a missing one by keeping the same total count. The numeric
comparison rejects nonfinite reference values, invalid tolerances and
duplicate or missing output times. For local subsets, omit
`--check-pinned` and report the subset separately.

Use a development build containing the importer for these commands. From
Python, `xs.import_model("model.xml", out="model.ode")` opens the generated
file. For MCP, install `xpplab[mcp,sbml]` and pass the local path to
`import_sbml`. The returned `.ode` path works in the desktop Editor and in
the other MCP model tools. An existing output file is preserved.

### Offline replay of both importers

This optional check runs from a source checkout. It needs NumPy,
`python-libsbml==5.21.2`, Java on the path, a built C engine, the local
[semantic suite](#conformance-target) and the [pinned jNeuroML JAR](#neuroml-point-cell-comparison).
It does not download data. When testing the Rust ABI as well, install
pytest for its shared cell fixtures and supply `--rust-library` as shown.
Omit that option for the default C comparison. On Windows, substitute
the paths to `libxppe.dll` and `xpplab_native.dll`.

```sh
python tools/qualify_imports.py \
    --suite build/sbml-test-suite/cases/semantic \
    --jar build/jNeuroML.jar \
    --engine build/engine/libxppe.so \
    --rust-library rust/target/release/libxpplab_native.so \
    --output build/import-replay.json
```

Choose a **new output file**. Only a successful replay writes the combined
report. It includes binary and source digests, dependency versions, the
individual case reports and these checks.

- **SBML** compares 41,415 requested state values at 13,562 output times
  across the 292 supported models. The other cases require 1,400 documented
  refusals and 131 missing variants. A single SHA-256 covers all 1,823
  settings files, all reference tables and all 1,692 L3V2 inputs.
  The digest treats CRLF and LF as the same line ending. The separate
  archived XML and translation checks still apply.
- **NeuroML** compares 439,536 state values outside reset windows,
  79 spike times and 14,094 refractory samples over 27 runs. It checks all
  270,027 native timestamps and all 15,000,027 jLEMS timestamps before
  interpolation. These totals count repeated profiles at different steps.
- **Optional Rust ABI** repeats the same 41,415 SBML comparisons against
  the official references with DOPRI5. It compares all 160,016 table values
  including time and auxiliary columns for three point cells with C at
  the C output table's binary32 precision. The spike counts are 4, 4 and 2.
  These are separate comparisons from the 27 jLEMS runs.

The native checks require successful termination, the expected engine,
solver and full output grid, finite columns and the configured solver
tolerances for SBML. A stopped run with a plausible prefix fails.
The experiment does not expand the subset of supported model formats.

### NeuroML point-cell comparison

Run `python tools/compare_neuroml_iaf.py JAR --report reference.json`
with the JAR from jNeuroML 0.14.0. The comparison verifies its SHA-256
and checks all 22 accepted unit symbols and conversion factors against
`NeuroMLCoreDimensions.xml` in that JAR. The 21 cases cover 27 runs,
including six step refinements. Each run uses the original LEMS cell
definitions, a constant input and a spike event recorder. Every case covers 100 ms and all 10,001 XPPAUT output times.
Spike counts must agree exactly. Times are compared within 0.02 ms, and
continuous states are compared outside ±0.02 ms of the reference resets.
The finest jLEMS step used here is 0.0001 ms. The CI artifact records the
step, spike times, errors, sample counts and reference digest for every case.
[jNeuroML reference distribution](https://github.com/NeuroML/jNeuroML/releases/tag/v0.14.0)

| Cell model | Cases and spike counts | Maximum discrepancy at the finest reference step |
| --- | --- | --- |
| `iafCell` | Slow depolarization and firing, fast hyperpolarization and deep reset, short membrane time constant (0, 5, 0, 13, 0) | 0.0072 mV and 0.0095 ms |
| `iafRefCell` | Subthreshold, repetitive with a 5 ms hold, a 120 ms hold extending beyond the simulation (0, 4, 1) | 0.00086 mV and 0.0090 ms |
| `izhikevich2007Cell`, regular-spiking profile | Equilibrium, hyperpolarization, single spike and four spikes (0, 0, 1, 4) | 0.0556 mV, 0.0058 pA and 0.0094 ms |
| `izhikevich2007Cell`, one-compartment intrinsically bursting profile | Constant currents of 0, 300, 350 and 550 pA (0, 0, 1 and 3 spikes in 100 ms) | 0.1053 mV, 0.0042 pA and 0.0072 ms |
| Regular-spiking profile at stronger currents | 225 pA and 250 pA from two starting voltages (4, 5, 5) | 0.0369 mV, 0.0042 pA and 0.0088 ms |
| Equivalent units | Refractory cell with V, F and pS, regular-spiking cell with V, nF, S/V, reciprocal seconds, µS and nA (4, 4) | 0.0556 mV, 0.0058 pA and 0.0090 ms |

Repetitive spiking and the three-spike burst run at two reference resolutions. Halving the jLEMS
step from 0.0004 to 0.0002 ms reduced the largest Izhikevich voltage error
from 0.1132 to 0.0556 mV and the recovery-current error from 0.0117 to
0.0058 pA. The refractory voltage error fell from 0.0020 to 0.00086 mV.
Both simulators held the reset voltage at all 1,976 interior samples of
the four 5 ms holds and at all 8,166 interior samples of the long hold.
The four-spike regression also compares against independently computed
DOP853 event times. A separate analytic check covers the exponential
rise after each refractory interval.

At 550 pA the bursting profile exceeded the 0.25 mV voltage tolerance with a
0.0004 ms jLEMS step (0.443 mV). At 0.0002 and 0.0001 ms the error fell to
0.245 and 0.105 mV. The maximum recovery-current error fell from 0.00931 to
0.00412 pA. Each reference returned three spikes. An independent DOP853
calculation located them at 18.24908, 31.63256 and 59.02580 ms. The unit test
also checks the 130 pA recovery-current increments and the −56 mV reset.

The leaky models take at least 20 internal RK4 steps per membrane time
constant, the shortest rise to threshold and any refractory interval.
Inputs requiring over 256 steps per 0.01 ms output interval receive a
diagnostic. The 1 pF, 1 µS case uses 200 internal steps per output interval
and matched jLEMS within 0.00000055 mV.


## Conventions

Fixed here once; the converter, its tests and the app use them.

- **The state variable of a species is its amount** (substance). The
  kinetic law of a reaction is an extent rate, and `d(amount)/dt` is the
  stoichiometric sum scaled by the applicable conversion factor. A species
  written in the model's math as a concentration
  `hasOnlySubstanceUnits="false"`) stands for `amount / compartment size`
  wherever it appears. This keeps a compartment that changes size correct
  without extra terms. When the size is 1 the two coincide. For every
  species whose concentration differs from its amount the file adds an
  `aux` with the concentration, so that plots and tables can show either.
- **Time and units are not converted.** The generated model runs in the
  time unit of the source. SBML units are not checked, only carried over as
  comments. NeuroML units are converted, once, to the fixed system below.
- **NeuroML units** are mV for voltage, ms for time, µF/cm² for specific
  capacitance, mS/cm² for conductance density, µA/cm² for current density,
  and nA for the current of a pulse generator, which is divided by the
  cell's area to give µA/cm² (a worked example is under
  [NeuroML](#neuroml-what-is-realistic)).
- **Test tolerance.** Where a reference set gives one, a result agrees when
  `|sim − ref| ≤ absolute + relative · |ref|` at every reference time and
  for every listed variable. The SBML test suite gives `absolute` and
  `relative` per case in its `*-settings.txt` (for case 00001: 1e-7 and
  1e-4). The accuracy of the XPPAUT side is then limited by the integrator
  and `TOLER`, not by the converter: the tests run with CVODE at
  `TOLER=1e-10`, `ATOL=1e-12` (or fixed-step Runge-Kutta with a small `DT`
  when the model has events; see the events section).
- **Imported ids and names.** The initial importer assigns short XPPAUT
  names to SBML identifiers. The header of the generated `.ode` file
  records each mapping, including renamed amount and concentration columns.


## What users get

1. **A model from a file.** `xs.import_model("model.xml")` (SBML) or
   `xs.import_model("cell.nml")` (NeuroML) writes `model.ode` next to the
   source (or to `out=`), loads it, and returns the `Model`. Simulation,
   phase plane, AUTO, sweeps, the control-design tools and the fit all
   work on it as on any model.
2. **Refusals that say why.** A model with an element that XPP Lab cannot
   represent is refused with the element, its id and the reason, and no
   file is written. A model is never imported with part of its meaning
   silently dropped.
3. **A file to read.** The generated `.ode` is plain XPPAUT text with a
   comment header that names the source, the converter's version and the
   renamed ids, one comment per species and parameter with the source id.
   In the app it opens in the editor.


## What is imported and what is refused

### SBML

**Possible expansion.** Level 1 version 2, Level 2 versions 1 to 5 and
Level 3 version 1 each need their own interpretation of the source
features and initial values. The first implementation targets Level 3
Version 2 Core exclusively.
The trial read the Level 3 file of each test case where there was one
(version 2, else version 1), so the older levels are *not yet tested*; the
conformance harness (piece 3) runs every level of every case.

**Imported**, with the `.ode` form each takes:

| SBML | `.ode` |
|---|---|
| compartment, constant | `par` |
| compartment with a rate rule | state variable |
| species (not boundary, not constant) | state variable (the amount); `d/dt` = sum of stoichiometry × rate |
| species with `boundaryCondition` or `constant` and no rule | `par` (the amount) |
| parameter, constant | `par` |
| parameter with a rate rule | state variable |
| assignment rule (any symbol) | a fixed variable `name=expression`, in dependency order |
| rate rule | the right-hand side of the state variable's equation. With concentration, use the product rule for the amount equation |
| reaction | a fixed variable `r_id` with the kinetic law, and its stoichiometry terms in the species' equations |
| local parameter of a kinetic law | the number, written into the law |
| function definition | substituted into each use (see the end of the mapping section) |
| initial assignment, initial amount, initial concentration | the number of the `init` and `par` lines; see the next paragraph |
| event without delay or priority | `global` (see Events) |
| `time`, `avogadro` | `t`, and the number |
| `piecewise`, `and`, `or`, `not`, comparisons | `if(c)then(a)else(b)` and the operators `& | < >` (see the end of the mapping section) |

*Initial values are numbers.* XPPAUT's `init x=a*2` and `par` lines do not
evaluate expressions: the trial wrote `init x=a*2` with `par a=2` and the
run started from 0, without a message. An initial assignment that depends on
other symbols therefore cannot stay a formula. The converter needs its
value. The importer evaluates the supported polynomial MathML in dependency
order and writes finite binary64 values into the generated source. Reimport
the SBML file after changing a parameter that determines an initial assignment.

**Refused, with a message:**

| SBML | reason given |
|---|---|
| algebraic rule | XPPAUT has no implicit algebraic constraint among the SBML kinds (`0=` lines exist for DAEs, but a general SBML algebraic rule needs index analysis) |
| event with a delay or a priority, or a non-persistent trigger | `global` fires at the step where the trigger changes sign, with no queue |
| `delay` (the `csymbol`), `rateOf` | no delay differential equations from SBML in the first version |
| reaction with `fast="true"` | no quasi-steady-state reduction |
| stoichiometry given by an id or by `stoichiometryMath` | species references with a variable stoichiometry; later |
| event that assigns a symbol that is neither a state variable nor a constant parameter | `global` assigns only to those |
| event whose assignments read what an earlier assignment of the same event wrote | `global` assigns in order, not at once (see Events) |
| trigger that is not a comparison, `and`, `or` or `not` of comparisons, or is an equality or `xor` | no sign change to detect |
| trigger true at t = 0 with `initialValue="false"` | SBML fires at 0; `global` does not |
| rate rule on a species in a compartment that also has a rate rule | later |
| `rational` numbers, `quotient`, `rem`, `xor`, `lambda` outside a function definition | no operator for them (see the end of the mapping section) |
| any package (`comp`, `fbc`, `qual`, `arrays`, `layout`, `multi`, ...) that changes the model's meaning | the package is named. `layout`, `render` and annotations only add drawing and are ignored |
| more than 5000 state variables | XPPAUT's `MAXODE` (below) |
| missing MathML, a symbol with no initial value, a circular rule | the model is not valid SBML |

*Packages* that add things the converter ignores would be wrong to ignore:
`comp` adds submodels, `fbc` a flux-balance problem (which is not a time
course at all), `qual` a logic model. All three are refused by name. The
trial counted them in the SBML test suite: 116 `comp` cases and 34 `fbc`
cases (which are not time courses).

### NeuroML: what is realistic

Choose **File → Import NeuroML point cell (experimental)** to open one
supported cell in the desktop Editor. The desktop import initializes constant
injected current to zero. To apply a stimulus in the generated model, set
`stim` in pA within the qualified range for that cell. The equivalent
desktop startup option is `--import-neuroml INPUT OUTPUT`.

```sh
xpplab-import cell.nml --format neuroml-point-cell --current-pa 225 --out cell.ode
```

```python
with xs.import_model("cell.nml", format="neuroml-point-cell", current_pa=225) as model:
    trace = model.run()
```

The generated XPPAUT source uses mV, ms and pA. The caller supplies the constant injected current. An upward
threshold event resets voltage and counts spikes. The NeuroML component
definition determines the refractory hold or the recovery-current jump.
[NeuroML cell definitions](https://docs.neuroml.org/Userdocs/Schemas/Cells.html)
and [pinned 2.3.1 schema](https://github.com/NeuroML/NeuroML2/blob/a5f5dadccd23606e683eaa0dd58dd2c3b2a7ed58/Schemas/NeuroML2/NeuroML_v2.3.1.xsd).

Write voltages in `V` or `mV` and capacitances in `F`, `uF`, `nF` or
`pF`. The reference library rejects `uV` and `mF`. To preserve the
physical values, convert `-65000uV` to `-65mV` and `2e-7mF` to
`200pF`. When expressing the latter in farads, use `2e-10 F` with a
space so jLEMS reads the unit. The converter rejects a nonzero input
that becomes zero during numeric conversion, including a CLI current
such as `--current-pa=1e-500`.

| NeuroML 2.3.1 construct | Experimental result |
| --- | --- |
| Isolated `iafCell` with finite electrical quantities and initial and reset voltages below threshold | Converted and checked against analytic voltage and spike times. |
| Initial voltage at or above threshold | Refused because this requires matching the semantics of an event at initialization. |
| Isolated `iafRefCell` | Positive, resolvable `refract` in ms or s. Holds voltage at reset, then resumes integration. The reported membrane current includes the applied current during the hold. |
| Isolated `izhikevich2007Cell` | Core `iz2007RS` parameters, initial voltage −65 to −55 mV, constant current −50 to 250 pA. RK4 uses a 0.001 ms internal step. Reports voltage, recovery current, spikes and membrane current. |
| Isolated `izhikevich2007Cell`, one-compartment IB | Izhikevich's figure 8.19 parameter set, initial voltage −75 mV, constant current 0–550 pA. Uses the same two state equations and event reset with a 0.001 ms RK4 step. |
| Other Izhikevich parameter sets, `izhikevichCell`, `iafTauCell`, morphology, synapses, networks, includes or custom LEMS definitions | Refused. |
| Files over 64 KiB, invalid XML, DTDs, entity definitions or duplicate identifiers | Refused. Schema location metadata is inert. |

The `tools/compare_neuroml_iaf.py` reference script exercises the three
supported forms. The regular-spiking parameters come from the NeuroML schema
example. The one-compartment IB parameters come from figure 8.19 of
Izhikevich's *Dynamical Systems in Neuroscience*. [NeuroML example](https://docs.neuroml.org/Userdocs/Schemas/Cells.html#izhikevich2007cell) · [Author's book and errata](https://izhikevich.org/publications/dsn/index.htm)
Additional cell types require their own reference models.
At 225 pA the regular-spiking example produced four spikes in 100 ms.
At 250 pA, initial voltages of −65 and −55 mV each produced five.
The finer 0.0001 ms jLEMS reference gave maximum absolute differences
below 0.037 mV away from resets, 0.0042 pA in recovery current and
0.0089 ms in sampled spike time across the three tests.

NeuroML 2 is the XML layer; the behaviour of its components is defined in
LEMS, a second language in which each *ComponentType* has parameters, state
variables, derived variables and `OnCondition` events. The question is how
much of this to take on.

**Do not write a LEMS interpreter.** jLEMS is one, and a general
interpretation (nested component types, structure, event ports between
components) is a project of its own. The core component types that matter
for single neurons are a short, fixed list defined in
`NeuroML2CoreTypes/Cells.xml` and `Channels.xml` of the NeuroML2 repository.
In `Cells.xml` the types that are neurons (and not drawing or
morphology parts) are `iafCell`, `iafTauCell`, `iafRefCell`,
`iafTauRefCell`, `izhikevichCell`, `izhikevich2007Cell`, `adExIaFCell`,
`fitzHughNagumoCell`, `hindmarshRose1984Cell` and `pinskyRinzelCA3Cell`, and
the conductance-based `cell` with `channelDensity` over `ionChannelHH`
channels. A future converter could implement these by name using a template
for each LEMS definition. The current converter accepts the three forms
in the table above and refuses user-defined component types.

**Proposed future point-cell scope**

- the abstract cells above: their equations, and for those with a reset
  (`OnCondition v > thresh`) a `global` line (see Events);
- a `cell` with a single segment (a point neuron) with `channelDensity` of
  `ionChannelHH` channels whose gates are `gateHHrates`, `gateHHtauInf` or
  `gateHHratesInf` with the rate types `HHExpRate`, `HHSigmoidRate`,
  `HHExpLinearRate`; `specificCapacitance`, `initMembPotential`,
  `spikeThresh`;
- the inputs `pulseGenerator` and `pulseGeneratorDL` (a `heav` window);
- a `network` of one population of size 1 with an `explicitInput`, which is
  what the NeuroML2 single-cell examples have.

**Refused:** multi-compartment cells (more than one segment), cable
equations, ion concentration pools, `ionChannelKS` (kinetic scheme)
channels, synapses and projections, and networks of more than one cell.
The message names the element: `network: 2 populations, 1 projection`.
Networks of point cells are the natural *next* step, as XPPAUT arrays (a
population of N identical cells with its connection matrix), but they are a
design of their own (what the `[0..N-1]` array syntax and `shift` can
express, how projections' weights and delays map) and they stay out of the
first version.

*A hand check.* `NML2_SingleCompHHCell.nml` (NeuroML2 `examples/`) is a
Hodgkin-Huxley cell. Converted by hand, with the unit system above, its
model is the classic HH equations with conductances 0.3, 120 and
36 mS/cm², reversal potentials −54.3, 50 and −77 mV and `Cm` = 1 µF/cm².
The soma is one segment of diameter 17.841242 µm with equal proximal and
distal points, a sphere of area π d² = 1000.00009 µm² (the file's comment
says 1000). The pulse is 0.08 nA for 100 ms from 100 ms, so
0.08 nA / 1000 µm² = 8 · 10⁻⁶ A/cm² = 8 µA/cm². Run in XPPAUT (fourth-order
Runge-Kutta, `DT = 0.01`) it gives 7 spikes at 102.1, 118.3 and 134.3 ms
(the first three), and an independent fourth-order Runge-Kutta of the same
equations in NumPy gives 7 spikes at 102.18, 118.38 and 134.37 ms: the
engine and the equations agree; the *conversion* was not checked against
a NeuroML simulator (jNeuroML and a Java runtime were not used). What
the check showed about the mapping:

- `HHExpLinearRate`, `r = rate · x / (1 − exp(−x))` with
  `x = (v − midpoint)/scale`, is 0/0 at `x = 0`. XPPAUT gives NaN there. The
  template writes `if(abs(x)<1e-9)then(1)else(x/(1-exp(-x)))`, as the
  hand conversion did.
- The pulse generator's attribute `delay` is a **reserved name** in XPPAUT
  (see Names). A parameter called `delay` is refused by the parser with
  `delay is a duplicate name`.

**SBML first, NeuroML later.** Recommended. Reasons:

1. SBML is a closed set of elements with a full conformance suite (1823
   semantic cases with reference results); NeuroML has no equivalent set
   of reference trajectories that can be fetched and compared in a script,
   so there is nothing to state a pass criterion against.
2. SBML's reaction networks are the case where retyping hurts most
   (dozens to hundreds of species), and the trial already converts 45 % of
   the suite with a throwaway.
3. The NeuroML work is a *library of templates plus unit handling*, which
   can reuse the SBML piece's name, line-splitting and `global` machinery.
   It is cheaper and safer built second.


## Mapping onto what XPPAUT can read

Each limit below was checked in the parser, then tried with a small
`.ode` file through `xppaut-headless -silent`. "Trial" means that run.

### Line length

XPPAUT reads each model line with `fgets(bob, MAXEXPLEN, fptr)`
(`engine/xppaut/form_ode.c`, lines 406 and 444; `read_a_line` at 2641,
fgets at 2654), `MAXEXPLEN` being 1024 (`engine/xppaut/newpars.h:43`), so a
line holds at most 1023 characters. A longer line is not refused: `fgets`
returns the first 1023 characters, and the rest is read as the next line.
In the trial a 1104-character line crashed the run (access violation) and,
in the BioModels trial, cut expressions gave `Illegal syntax` and
`illegal expression: 1.` (a truncated number). *The converter must
never write a line over the limit.* Backslash continuation exists
(`read_a_line` joins lines that end in a backslash) but worked in the
trial only for an ODE line and not for a fixed variable or `aux` line, so
the converter does not use it.

The converter follows `xppe_closed_loop` (`engine/api/xppe_design.c`,
`LAW_LINE` 900, `TERMS_PER_PART` 8, `NAMES_PER_SUM` 48, lines 797–801):

- a sum of many terms (the equation of a species used in many reactions)
  is split into partial sums of at most 8 terms, each a fixed variable
  `dxdt_k_1`, ...; sums of those follow if there are more than 48, and the
  equation is the last sum. The fixed variables stand before the equation,
  because XPPAUT evaluates fixed variables in the order they are written
  (the comment in `xppe_closed_loop`);
- a single expression over 900 characters (a long kinetic law) is split at
  its operands: the largest sub-expressions are bound to fixed variables
  `q_1`, `q_2`, ... defined earlier, until each line fits;
- a `par` line holds a few parameters at most, and the converter writes one
  per line.

In the BioModels trial 5 of 40 models would have written a line longer than
1000 characters with no splitting (the longest was 1866).

### Names: length and characters

A name is at most **10 characters**: `MXLEN` is 10
(`engine/xppaut/parser.h:52`) and `NAMLEN` is 10 (`newpars.h:41`);
`add_constant` truncates to `MXLEN` (`parserslow2.c`, `len>MXLEN`). In the
trial a parameter of 10 characters (`_k123456`) was accepted, one of 11 was
refused (`Illegal syntax`). Underscores are allowed, also as the first
character. SBML ids are letters, digits and underscore, so characters are
not a problem; length is: `compartment` (11 characters), the id the SBML
test suite itself uses, is too long.

### Upper-casing

`parse_a_string` upper-cases the whole line: `strupr(s1)`
(`form_ode.c:2270`). XPPAUT names are case-insensitive, and the trial
showed `par A=1, a=2` gives `a is a duplicate name`. SBML ids are case
sensitive, so `S` and `s` are two species. They must not collide.

### Reserved names

The symbol table (`engine/xppaut/parserslow2.c`, from line 99) holds the
operators and these names, which cannot be used as parameters or variables
(trial: `delay`, `sin`, `shift`, `ran`, `normal`, `sum`, `flr`, `mod`,
`max`, `t` and `pi` were refused as `... is a duplicate name`):

    START END ATAN2 MAX MIN SIN COS TAN ASIN ACOS ATAN SINH TANH COSH ABS
    EXP LN LOG LOG10 SQRT HEAV SIGN FLR MOD DELAY RAN IF THEN ELSE NOT
    NORMAL BESSELJ BESSELY ERF ERFC SUM OF SHIFT DEL_SHFT HOM_BCS ISHIFT
    POISSON SET ARG1 ... ARG20 BESSELI LGAMMA BESSELIS

plus the constants `PI` (`parserslow2.c:275`), `I'` (277, the index of
`sum(...)of(...)`), `mouse_x`, `mouse_y`, and `t`. `I'` matters: the derivative
of a state variable `i` is also named `I'`, and a model with a species `I`
failed in the BioModels trial with `I' is a duplicate name`. So `i` is
reserved too. SBML names that collide are common (`I`, `S`, `E`, `delay`,
`max`, `time`): in the BioModels trial two of 40 models failed on `I`.
(`e` and `ceil` are not reserved; `ceil` is not a function either, see
Limits.)

**The rule.** The converter keeps an id as its name when it has at most 10
characters, matches `[A-Za-z_][A-Za-z0-9_]*`, is not reserved, and its
upper-case form is not taken. Otherwise the name is the first 7 characters
(non-word characters turned to `_`) plus `_` and the smallest number `n`
for which the upper-case name is free: `compartment` → `compart_1`, `a` (when
`A` exists) → `a_1`, `delay` → `delay_1`, `i` → `i_1`. Ids are processed
in document order, so the result is the same on every run. Every renamed id
gets a comment (`# delay -> delay_1`) and appears in the mapping the Python
call returns (`Model.import_info.names`, `{id: name}`) and the app prints.

### Counts

| Limit | Value | Source | Behaviour |
|---|---|---|---|
| state variables | 5000 | `xpplim.h:4` `MAXODE` | the trial ran 4990 |
| parameters (`par`) | 400 minus the built-in constants = 393 (measured) | `xpplim.h:8` `MAXPAR`; `parserslow2.c:330` | past it: `too many constants !!`, and the line's parameters after it are not defined; the trial ran 390, failed at 395 |
| fixed variables | no limit found; 2000 ran | | symbols in all: `MAX_SYMBS` 10000 (`xpplim.h`) |
| `aux` | no limit found; 1000 ran | | |
| user functions (`f(x)=`) | 50 | `xpplim.h:11` `MAXUFUN` | not used: function definitions are substituted |
| `global` lines | 2000 | `flags.c:107` `MAXFLAG` | refused beyond |
| assignments per `global` | 20 | `flags.c:85` `MAX_EVENTS` | refused beyond |
| a `global` assignment list | 255 characters | `flags.c:120` `char temp[256]`, not bounds-checked | refused beyond 200 |

A model with more than 393 constants has its extra constants written as
numbers inside the formulas, with a warning that lists them, since refusing
a large model for a count that has a way round would be a worse outcome. A
model with more than 5000 states is refused.

A model with **no differential equation** (every species is boundary or
constant) is refused by XPPAUT (`form_ode.c:456`: `Must have at least one
equation`). The converter adds `dummy'=0` and `init dummy=0` and says so.

### Other places where the `.ode` language differs

Found in the trial and checked by running them; each has its handling in
the converter, tested in piece 1 (below):

- **Syntax.** `2^-1` and `2*-3` are `Illegal syntax`, and `a--b` too;
  `2^3^2` is 64 (left to right). The converter writes every operation
  fully parenthesised and every negative number in parentheses, so it
  never depends on precedence. `-2^2` is −4 as usual.
- **Missing functions.** XPPAUT has no `ceil` (use `-flr(-x)`), no
  `asinh`, `acosh`, `atanh`, `sec`, `csc`, `cot` (write them with the
  others), no `%`, no `&&`; `factorial(x)` is `exp(lgamma(x+1))`.
  Comparisons give 1 or 0, `&`, `|`, `not(...)` work on them, and
  `if(c)then(a)else(b)` accepts any non-zero number as true.
- **Function definitions are substituted** into each use, so they have
  no limit of 50 and no limit of argument names; the cost is that the
  text grows with each use, which is why lines are split as above.
- **The run stops at `BOUND`.** XPPAUT's `BOUND` defaults to 100
  (`load_eqn.c:599`); when a variable's absolute value passes it,
  integration stops (`integrate.c:2216`). A concentration of 280 or an
  amount of 10²³ (Avogadro) stops the run after the first step, with no
  error. The converter writes `@ bound=1e30` in the header, or larger if an
  initial value is larger.
- **Output precision.** In the trial the batch output file carried about
  eight digits (1e-05 was written 9.9999997e-06). The tests read the
  values through the Python package; the suite's tolerance (1e-4) is far
  above that either way.
- **Constants.** `pi` is defined; `e` is not (use `exp(1)`). Avogadro's
  number is written as `6.02214179e23`, the value of SBML Level 3
  Version 1: of the 23 suite cases that use it, 9 pass with it and 7 with
  the 2019 SI value 6.02214076e23.

### Events and `global`

An SBML event `trigger → assignments` maps to XPPAUT's
`global sign condition {name=expression; ...}`
(`docs/manual/odefile.md`, line 44; parsed at `form_ode.c:680`,
`add_global` at `flags.c:115`). The condition is a number: XPPAUT sees an
event when it changes sign between two steps, with `sign` = 1 for
negative to positive (`flags.c`, from line 307: `f0<0 && f1>0`).

| SBML trigger | `global` condition (positive when true) |
|---|---|
| `gt(a, b)`, `geq(a, b)` | `a-b` |
| `lt(a, b)`, `leq(a, b)` | `b-a` |
| `and(c1, c2)` | `min(m1, m2)` |
| `or(c1, c2)` | `max(m1, m2)` |
| `not(c)` | `-(m)` |

What `global` **cannot express**, from the source and from the trial:

1. **A delay, a priority, a non-persistent trigger.** There is no event
   queue. The 220 suite cases with a delay or a priority are the largest
   single block of refusals.
2. **A trigger that is true at the start and has `initialValue="false"`.**
   SBML fires at t = 0; `global` fires on a sign change between steps, so
   it cannot. Refused (the converter evaluates the trigger at 0 with the
   engine, as for initial values).
3. **Equality and `xor`.** No sign change. Refused.
4. **Simultaneous assignment.** SBML evaluates every assignment of an
   event with the values before the event. `one_flag_step` assigns in
   sequence (`flags.c:364–366`: `SETVAR` inside the evaluation loop): the
   trial `{y=z;z=y}` from y=1, z=2 gave y=2, z=2, not a swap. The converter
   orders the assignments so that none reads a symbol written earlier in the
   same event, and refuses the event when that is impossible (10 suite
   cases).
5. **A crossing that lands exactly on zero.** The test is strict
   (`f0<0 && f1>0`), so a value that is exactly 0 at a step boundary and
   positive after is missed: the trial `x'=1`, `global 1 x-0.55 {...}`
   missed the event with `DT=0.01` (the sum of steps hits 0.55 exactly) and
   fired with 0.555. SBML's `gt` is also strict, so the effect is a
   floating-point coincidence that SBML models with round numbers meet
   often (`time > 5` with `DT=0.1`).
6. **Two crossings inside one step.** The condition is evaluated at the end
   of each step, so a trigger that goes true and false inside one step is
   missed.
7. **Event time.** The time of the event is a linear interpolation within
   the step (`tstar = f0/(f0-f1)`). With CVODE and an output step of 0.1
   the trial gave 0.9332 where the exact value is 0.9095 (SBML case
   00026), a 2.6 % error; fourth-order Runge-Kutta with `DT = 0.001`
   gave 0.90952779 against the reference 0.909528. So a model with events
   is run with a fixed step method and a small `DT`: the importer writes
   `@ meth=rk4, dt=<span/steps/200>, nout=200` for these and says so in the
   header, and the user can change it. A model with events is not a
   stiff-solver model in the first version.
8. **Assigned symbols.** Only state variables and `par` parameters can be
   assigned (`flags.c`, `compile_flags`: other names give `Error in
   compiling a flag`). A fixed variable made by an assignment rule cannot be
   an event target (SBML forbids it too), and a species or compartment that
   is a `par` can, because `set_val` changes it.

For NeuroML the reset of an abstract cell is the same: Izhikevich's
`OnCondition v > thresh` with `v = c; u = u + d` is `global 1 v-thresh
{v=c; u=u+d}`; `u=u+d` reads `u` itself, not a symbol written before, so it
is allowed.


## Where the converter lives

Three places were compared.

**A. Pure Python, standard library only.** `xml.etree.ElementTree` for the
XML, a recursive converter for MathML, in `python/src/xpplab/importers/`.
The throwaway used exactly this. *Costs:* the app needs the console's
Python for File > Import (it has `pyconsole.c`, an optional Python that
`python fetch` installs on request: `docs/manual/commands.md`). Without
Python the app says so and shows the command. We own SBML's semantics (the
trial shows how many corners there are, 53 wrong results at the third
iteration). XML bombs: `ElementTree` expands entities; the converter
refuses any document with a `<!DOCTYPE` or `<!ENTITY`, and limits file
size.

**B. An optional dependency, `python-libsbml`.** LGPL, wheels of 5.5 to
8.1 MB for Windows, macOS and Linux on Python 3.10 to 3.15 (PyPI:
`python-libsbml` 5.21.2, including a WebAssembly build), which would
parse every level, validate, expand function definitions and initial
assignments, and convert Level 1/2 to 3 (`SBMLDocument.setLevelAndVersion`,
`SBMLLevelVersionConverter`). It makes the semantics safer. *Costs:* a
compiled dependency that the app's console Python would also have to
install, a licence to track (LGPL as a dependency is compatible with
GPL-2.0-or-later, but must be mentioned), and a second code path for
people who do not install it. It does not help with the XPPAUT side,
which is where the trial's problems were (names, lines, events, bounds).

**C. C in `engine/api/`.** One implementation, no Python, the same in the
app, the package, the MCP server and (later) the browser build; it follows
the project's rule for numbers the app and Python share. *Costs:* an XML
parser (vendored: expat is MIT, or a small one written for the SBML subset),
a MathML reader, name and line handling, the event logic, and the NeuroML
templates, all in C that reads untrusted input, under the sanitizer and
valgrind jobs. It is several times the work of A, and the converter will
change often while coverage grows (the trial's 327 gaps).

**Recommendation: A, with the app calling it through the console's
Python; decide on C after piece 3.** An import is a one-way translation
whose output is text, so it does not have to match bit for bit between
the app and Python, and the numbers it needs from the engine (initial
values) come from the engine. The converter will change quickly while the
gaps close, and Python is where that is cheap to do and to test. B is a
fallback if the trial's wrong results turn out to come from the corners of
SBML we have not read (the older levels): it can be added behind the same
function (`xs.import_model(..., parser="libsbml")`) without changing
anything else. C becomes worth its cost if users of the app without Python
matter: the measure is how often the message "import needs Python" is
the end of the road, and a port to C would be tested against the Python
output, file for file. Until then the app shows, when no Python is found:
`Import needs Python: type  python fetch`.

### Existing tools

- **SBFC (Systems Biology Format Converter)**, Java, has an SBML-to-XPP
  converter (SourceForge `sbfc`, `sbml2xpp`, last dated 2014-11-24).
  Its licence is stated differently by sbml.org (LGPL) and by the
  SourceForge project page (GPL 2.0): unresolved. *Ignore:* Java, old, and it
  would be a second runtime; its output was not examined. We did not read
  its code, so as not to have to argue about derivation.
- **jNeuroML / `org.neuroml.export`**, an XPP exporter for LEMS
  (`org/neuroml/export/xpp/XppWriter.java`, LGPL-3.0; jLEMS, MIT). Its
  own support table gives XPP the level LOW for abstract cells,
  single-compartment cells and HH channels, and NONE for populations,
  projections, inputs and kinetic-scheme channels; the file it writes
  says it is "a work in progress and only works for a limited subset". It
  substitutes the keyword `compartment` with `compart`, the same problem
  met here. *Learn from it* (what it maps and what it gives up); do not
  copy its code. The project is GPL-2.0-or-later, and LGPL-3.0 code can
  only join it under GPL-3.0, which would take the choice of version away
  from users. Running jNeuroML to compare results would be fine, as a tool
  in a test environment and not a dependency.
- **`sbmlutils`** (MIT) has `xpp2sbml`, the other direction. It is a
  useful list of what XPPAUT files contain; not used.
- **COPASI** reads and writes SBML but does not write XPPAUT files (the
  search found no such export).

None is used in the build.


## What users see

**Python**

    import xpplab as xs
    m = xs.import_model("BIOMD0000000012.xml")        # writes BIOMD0000000012.ode
    m = xs.import_model("cell.nml", out="cell.ode")
    m.path                                             # the .ode file
    m.import_info.names                                # {"delay": "delay_1", ...}
    m.import_info.warnings                             # constants written as numbers, ...

`import_model` chooses the reader from the root element (`sbml`, `neuroml`);
`xs.ImportRefused` (a `ValueError`) carries the element id and the reason
for a refusal. The return is the same `Model` as `xs.load`, so everything
else is unchanged. The MCP server gets an `import_model` tool with the same
arguments, which returns the `.ode` text, the mapping, the warnings and the
refusal message.

**App.** File > Import SBML or NeuroML... opens a file chooser, and the
command is `import FILE [OUT]` (listed in the command table with the others
and in `docs/manual/commands.md`; a `?` button opens its reference page).
It writes the `.ode`, opens it in the editor with the model loaded, and
prints in the command window the number of species, parameters and
reactions, the renamed ids and the warnings. A refusal prints the message
and opens nothing. The editor shows the file as text, editable: after an
import the user edits the file as any other model.

**Echo.** The session script records the import and the loaded file, in
the same way as `open`:

    # imported from BIOMD0000000012.xml: xs.import_model("BIOMD0000000012.xml")
    m = xs.load("BIOMD0000000012.ode")

The `.ode` is what the session used and what the user may have edited, so
the script loads it (the line the echo writes for `open`, `echo.c:338`);
the comment line records where it came from. An action added to the app needs its
line in the echo; `tests/replay.py` checks for it (piece 4).

**What the file says.** A header and one comment per rename:

    # imported from BIOMD0000000012.xml by xpplab 0.x (SBML level 2 version 3)
    # model: Elowitz2000 - Repressilator
    # compartment -> compart_1
    # reaction Reaction1 -> r_React_1
    # a time-course option block follows; events need a fixed step (see ...)

The mapping is in the comments, in `Import.names`, and printed by the
command. Nothing is written beside the `.ode`.


## How it will be tested

### Models with a closed-form answer (the normal test suite)

Small SBML models, and one NeuroML cell, written in the test. Their answers
are derived here and checked at `abs 1e-9 + rel 1e-6` (CVODE,
`TOLER=1e-10`) unless stated.

1. **Decay in a compartment of size 2.** One compartment of size 2, species
   S with initial concentration 3, reaction S → nothing with the law
   `k · S · compartment`, k = 0.5. The amount is n = 6 e^(−t/2) and the
   concentration 3 e^(−t/2). At t = 2: amount 2 · 3/e = 2.2072766,
   concentration 3/e = 1.1036383. (Checks amount versus concentration, the
   rename `compartment` → `compart_1`, and the equation form.)
2. **A reversible pair with the ids that collide.** Species `A` and `a`
   (amounts 1 and 0), parameters `delay` = 2 (forward) and `i` = 1
   (backward), reactions A → a with `delay · A` and a → A with `i · a`, and
   an assignment rule `total = A + a`. With kf = 2, kr = 1, A_eq = 1/3 and
   A(t) = 1/3 + (2/3) e^(−3t). At t = 1: 0.3665247, and `total` = 1 at all
   times. The names must come out as `A`, `a_1`, `delay_1`, `i_1`, and the
   header must list them. (Checks upper-casing, reserved names, rules.)
3. **A saw-tooth from an event.** One parameter x, initial value 1, rate
   rule dx/dt = −x, one event with trigger `x < 0.5` and assignment
   `x = 1`. Then x(t) = e^(−t) up to t₁ = ln 2 = 0.6931, then
   x(t) = e^(−(t − t₁)) up to 2 ln 2, so x(1) = e^(−(1 − ln 2)) = 0.7357589
   and x(2) = e^(−(2 − 2 ln 2)) = 0.5413411. Run with `rk4`, `DT = 0.001`:
   tolerance 1e-5 (the throwaway gave 0.54134125 at t = 2, an error of
   1.2e-7). (Checks the trigger margin, `global`, and the fixed step.)
4. **Many reactions on one species.** 60 reactions A → B with rate
   `k_j · A`, so that the equation of A is over 1024 characters if not
   split; the answer is A(t) = A₀ e^(−Σk_j t). Checks that no line passes
   900 characters and the result.
5. **Refusals.** A model with an algebraic rule, one with an event delay, a
   `comp` package model and one with 5001 species each fail with a message
   that names the element (a test of the exception's fields, not of its
   wording).
6. **Hand-checkable NeuroML.** An `izhikevichCell` with a constant current:
   the spike times for given a, b, c, d and I compared, to 1e-6 relative,
   with a run of a hand-written Izhikevich `.ode` file with the same
   numbers and options; and the HH example above, 7 spikes in 300 ms,
   each within 0.2 ms of a fourth-order Runge-Kutta of the same equations
   written in the test.

Each test runs with the two methods the converter writes (`cvode`, and
`rk4` for models with events), and each import twice in a row in one
session. (A probe of `dopri5` with an event ran to a wrong time and
state; it was not diagnosed, and the converter does not write it.)

### Public sets with reference results

**SBML test suite** (`sbmlteam/sbml-test-suite`, branch `release`, licence
LGPL 2.1 or later: compatible, and not committed because of its size: its
`cases/semantic` is 69 MB). A script `tools/fetch_sbml_suite.py`, in the
manner of `tools/fetch_modeldb.py`, fetches `cases/semantic` by a
sparse, partial `git clone` of a pinned commit (the trial used
`cf38585fac5de8e0e90112febb62851ee2181816`), records the commit and a
SHA-256 of every file it reads in `tests/sbml/manifest.json`, and checks
later runs against it. `tests/sbml_check.py` converts each case's model in
each level it exists in, runs it, and compares with `*-results.csv`
at the tolerances of `*-settings.txt` (the criterion in Conventions). Each
case has one of four outcomes: **pass**, **refused** (with the reason),
**wrong** (ran, disagrees) and **failed** (XPPAUT or the converter broke).
The check fails on any *wrong* or *failed*, and on a refusal that is not in
`tests/sbml/expected_refusals.json` (so a new refusal is a decision, and
a case that starts to pass has its entry removed). Cases of the suite that
are not time courses (the 34 `fbc` ones have no tolerances) count as
"not applicable".

**BioModels**, curated models, are the wider check, for what the suite
does not hold: real models with long names, many reactions and unusual
laws. `tools/fetch_biomodels.py` fetches a fixed list of identifiers from
`https://www.ebi.ac.uk/biomodels/model/download/<id>?filename=<id>_url.xml`
(the URL the trial used) and records SHA-256s. The models are not
committed: the two the trial fetched carry a CC0 statement, but the licence
of each model is its own, as for ModelDB. BioModels ships no reference
trajectories in the file, so the reference is an independent SBML
simulator run once in a separate environment: libroadrunner (the trial
could install it from PyPI but not import it on this Windows machine:
`DLL load failed`, so no BioModels result was compared yet), COPASI or
the model's own SED-ML where it has one. Pass: relative agreement 1e-4 plus
1e-9 absolute on every species at 100 times over the model's own
time scale. It runs by hand, as `modeldb.yml` does, not on every push.

### Historical converter trial

A throwaway converter of about 700 lines of Python (not committed) was
run on all 1823 semantic cases at the suite's pinned commit, converting
the highest-level file of each case (Level 3 version 2 where it exists), CVODE at `TOLER=1e-10`
(`rk4` with `DT = span/steps/200` when the model has events), and the
tolerances of each case:

| outcome | cases | share of the 1789 time courses |
|---|---|---|
| pass | 815 | 45.6 % |
| refused | 916 | 51.2 % |
| wrong (ran, disagrees) | 53 | 3.0 % |
| failed (XPPAUT or the throwaway broke) | 5 | 0.3 % |
| not time courses (`fbc`) | 34 | |

The refusals split into 589 that the first version refuses *by design*
(event delay or priority 220, algebraic rules 125, `comp` 116, `delay` 82,
fast reactions 34, missing MathML 12) and 327 that are gaps of the
throwaway (stoichiometry by id or math 169, a compartment with no size 27,
rational numbers 19, a species in a growing compartment 15, `arccos` and
other names 11, event assignments that depend on each other 10, `xor` 10,
and a tail). The first-subset target above uses the committed inventory.
Of the 53 wrong results, 23 are among the 105 event cases that ran (the
timing described above is one cause, not the only one), 12 among the 158 that
have an initial assignment (some already wrong at t = 0) and 5 among the 14
that use Avogadro's number. The groups overlap. They were not diagnosed
one by one; piece 3 is to understand them, not accept them.

The Level 1 and 2 files were not used where a Level 3 file existed, so these
numbers say nothing about those levels yet.

### What the trial found

Things that went wrong, in the order met, and where the note answers them:

- Species and compartment ids over 10 characters (`compartment` itself)
  broke at the first case (names).
- `S1'=+1.0*...` and `a--b`: XPPAUT has no unary plus and no double sign
  (syntax).
- A model with no ODE at all (all species boundary) is refused by XPPAUT
  (counts).
- Runs stopped at the first step when a value passed `BOUND` = 100:
  280 for an MKK in a MAPK cascade, 10²³ for an Avogadro model (the run).
- `init x=a*2` silently starts at 0 (initial values).
- Events: strict crossing, linear event times, sequential assignments
  (events).
- On BioModels: a species named `I`, and lines over 1000 characters
  (names; line length). Seven of the 40 curated models the trial took
  (`BIOMD0000000001` to `40`) failed in XPPAUT: two on `I`, at least three on
  long lines and two with `Illegal syntax` at a column that was not
  diagnosed; 28 ran (to the end of the time span, with no reference to
  compare against) and 5 were refused (3 delay, 1 event delay, 1 stoichiometry
  by id). `BIOMD0000000012` (the repressilator) ran, oscillating, with
  proteins peaking near 2000; `BIOMD0000000010` (a MAPK cascade)
  ran. None of these was compared with a reference yet.

### Golden tests

The import is new code: no file under `engine/xppaut/` changes, and
`python tests/golden.py check` must still report
`{"nooutput": 10, "ok": 187}`. The one place the engine may need an edit is
the unchecked `char temp[256]` in `add_global` (`flags.c:120`); that would
be a marked `XPP Lab fix:` and a row in `docs/upstream-issues.md`, and is
not required by this design because the converter keeps its lists short.


## The pieces, one pull request each

1. **SBML core, in Python.** Implement the first subset with compartments,
   species, parameters, reactions, kinetic laws, deterministic names and
   explicit refusals. Exercise long expressions and reserved names.
   Compare both species amounts and concentrations against the suite before
   exposing `import_model`.
2. **Later rules, initial assignments and events.** The scratch-model evaluation of
   initial values, `global` for events with its refusals and the ordering
   of assignments, the fixed-step choice; closed-form test 3; needs piece 1.
3. **The conformance harness.** Build with piece 1. `tools/fetch_sbml_suite.py`,
   `tests/sbml/manifest.json`, `tests/sbml_check.py` and the list of expected
   refusals; the first reported coverage and the fixes it asks for in
   pieces 1 and 2 as coverage expands.
4. **App.** File > Import, the `import` command, the echo comment and `load`
   lines, the message when no Python is found, the `?` reference page, and
   the replay and `tests/app_check.py` cases; the echo case must check for
   the import's own line in the saved script. Needs 1; the other pieces
   improve it.
5. **MCP and documentation.** The `import_model` tool, the manual page, the
   Python reference and a notebook that imports a BioModels model; the
   `skills/xpplab/SKILL.md` section; the BioModels fetch script and its
   manual check. Needs 1 to 3.
6. **NeuroML point cells.** The unit table (from `NeuroMLCoreDimensions.xml`),
   the templates for the abstract cells and HH channels, the pulse
   generator, refusals for networks and multi-compartment cells, tests 6.
   Reuses the names, the line splitting and `global` of pieces 1 and 2, so
   it follows them.
7. **Later, optional.** SBML event delays by an explicit pending-event
   state, stoichiometry by id, `delay` for models whose delays are
   constant (XPPAUT's `delay(x,tau)`), networks of identical NeuroML point
   cells as arrays, and the move to C if the Python dependency turns out to
   matter.

Pieces 1 to 3 are in order. Piece 4 can start after 1 (it only calls
`import_model`). Piece 6 can start after 2. Piece 7's items are each their
own pull request.
