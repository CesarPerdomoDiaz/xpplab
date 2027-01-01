# Development handover

## Desktop investigations

Start with [the spring project](../learn/projects.md) and [the numerical methods lab](../learn/methods.md).
The [acceptance matrix](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/ROADMAP.md)
lists the checks for each workflow. Use the development app with its matching Python package.
The numerical engine, published packages and frozen candidate are unchanged.

## Scientific integration, 30 December 2026

See [integration #359](https://github.com/CesarPerdomoDiaz/xpplab/pull/359)
from `codex/xpp-scientific-integration`. It includes the full #357 history.
It landed on main without changing the frozen candidate or public packages.
The C engine remains the default. See the [acceptance matrix and scientific
report](scientific-validation.md) and [dated engineering log](scientific-integration.md).
The sections below this entry describe earlier baselines.

### What changed for a researcher

- Check sampled trajectories and equilibrium evidence before comparing
  summary values. Retain the native AUTO label and the separately
  evaluated stability. The [crossing check](../reference/auto-crossing.md)
  can recover a measured interval even without an HB label.
- A [cycle guess](../reference/auto-cycle.md) needs a closed excursion.
  A saved restart also needs compatible equations, axes, problem type,
  mesh data and solver controls. Rust and AUTO have separate formats.
- Use API 38 for checked [saddle starts](../reference/shoot.md) and
  [map contours](../reference/nullclines.md). Read the termination and
  output precision evidence. The map implementation follows forward
  iterates only. A negative expanding multiplier can alternate sides.
- Save the original source, includes and tables with the experiment.
  A generated Python session can replay main-file edits. External
  dependencies still need their original relative locations.
  Reopen a [study](../reference/study.md) and compare the failed,
  unresolved and unsampled entries as well as completed values.
- The [English](../lab/index.md#saddle){ hreflang="en" } and
  [Spanish](../learn/es/laboratorio.md#saddle){ hreflang="es" } browser exercises compare
  full trajectories, bounded prefixes and unresolved spectra.
- Follow **Video course** or **Curso en vídeo** on the home page.
  Switch **English | Español** on [part 3](../learn/video-course.md#part-3)
  and check that the switching exercise stays selected. The
  [Video Library](../videos.md){ hreflang="en" } and [Videoteca](../learn/es/videoteca.md){ hreflang="es" }
  share four public Strange Lab recordings, English audio and captions,
  localized summaries and paired exercises. Check the direct links with
  scripts disabled. The player should load only after a deliberate click.
  Check a command page in both languages. The heading must keep the literal
  command and the language link must preserve a shared section.
- The current manual pairs 188 pages and 292 notebooks. In the
  [fish population investigation](../learn/explore.md), compare the
  prediction with the exported trajectory and locate the fold with AUTO.
  The browser test checks all 1201 samples against the exact solution.
  Use `python tools/check_spanish_site.py build/site` before adding the
  historical release snapshots. See `tools/spanish/README.md` for updates.
- In the [damping lesson](../learn/damping.md), test a release from rest
  and then change the initial velocity. In the [pitchfork lesson](../learn/pitchfork.md),
  test the algebraic decay at the bifurcation and the two attracting branches. In both
  languages, check the selected settings, downloaded model, editor and
  all 769 samples of each run against the exact solution.

### Acceptance on one commit

1. Confirm the tested commit and tree against the `revision` and `tree`
   files in both integration artifacts. A later source or documentation
   change requires fresh evidence. Inspect skipped jobs and individual
   test counts even when the workflow is green.
2. In `integrated-measurements` check the native and Python XML, original
   XPPAUT comparison, independent orbit and branch checks, parity report
   and desktop captures. The Linux display is virtual. Use hosted workers
   for installer and display tests. Keep the primary desktop untouched.
3. In `experiment-measurements` check all 12 studies in `science/index.json`,
   the separate grid timing record, register corpus and paired and
   same-binary controls. In `engine-history` require both clients on
   eleven libraries from API 28 through 37, including both API 28 variants.
   On Windows use the MinGW-w64 compiler and Ninja on PATH.
4. Verify the browser and notebook checks, all native platforms, ASan and
   four Valgrind partitions, Rust workspace, wheels, optional solver,
   imports, compiled evaluator and WebAssembly. A skipped Miri job on a
   push needs a separate manual run. Include the full WebAssembly corpus,
   AUTO probe, upstream qualification, ModelDB, installer recovery,
   packaged updater and build-only packaging checks on the same head.
5. Inspect the [ModelDB comparison](modeldb.md) separately. Require all
   250 files from 143 entries. Read the original outcomes as well as the
   reciprocal controls. Keep timeouts, shared failures, partial traces and
   the refused capacity distinct from completed simulations.
6. The [integration record](https://github.com/CesarPerdomoDiaz/xpplab/pull/359)
   carries the revision-specific run ledger. The workflow named
   `Release` builds and tests candidate artifacts with read permissions.
   The documentation workflow deploys from main. Publishing a package,
   tagging a version or updating PyPI still needs separate authorization.

## Learning and numerical integration, 13 December 2026

Review [#357](https://github.com/CesarPerdomoDiaz/xpplab/pull/357) on
`agent/learning-cycle-v` for 0.4.0 or later. C is still the default.
Main was `27cc3a89a09fef91790b1f419d1acbee2477e6bb` at review.
The [#356](https://github.com/CesarPerdomoDiaz/xpplab/pull/356) head
`fbab658c9e56385cdb7306c96a509dc14de6f22e` passed 30 checks. Its history
contains #352–355. Merge `3c9cbf9` includes the
[Cycle V](https://github.com/CesarPerdomoDiaz/xpplab/pull/346) head
`f5762dc`. Review the combined history once. Do not separately reapply
the component diffs. The [frozen candidate](https://github.com/CesarPerdomoDiaz/xpplab/pull/343),
published packages and production deployment remain separate.

### Reproduce the learning paths

1. Follow the [Video Library](../videos.md){ hreflang="en" } or [Videoteca](../learn/es/videoteca.md){ hreflang="es" }
   from the home page. The eleven topic headings and three experiments
   are independent of publication. No video was registered on 13 December. Follow
   the [catalogue instructions](https://github.com/CesarPerdomoDiaz/xpplab/blob/agent/learning-cycle-v/CONTRIBUTING.md)
   after verifying a recording. The same study key supplies the guide,
   model, notebook and lab. Keep external requests out of page load.
2. Try a Lorenz search in each language, then switch languages at
   `#study-lorenz` and in the simulation. The site then had 15 paired routes.
   The search workers filter the Material index by page path. Check worker
   loading and suggestions on every theme upgrade. Continuation controls
   and some engine diagnostics still use English.
3. Use the [spruce budworm lesson](../learn/ecology.md) to compare 1.99,
   2 and 2.01 at growth rate 0.5. The browser uses the physical field for
   trajectories. The rescaled continuation polynomial is only for zeros
   and their stability signs. Analytical thresholds are recorded below.
4. The [rotating hoop](../learn/hoop.md) has positive, negative and exactly
   symmetric starts. Compare all 4,097 samples with SciPy DOP853. Across
   nine Rust CLI trials at spin 0.5, 1 and 2, the largest state discrepancy
   was 5.93e-10 or less and the energy balance error was below 2.07e-10.
   At the threshold the bead released at 0.1 still has angle 0.07461
   at time 64. A finite-time endpoint alone does not classify the branch.

### Qualification record and limits

- At `67299ee`, the combined API 31 build passed all 13 Linux native
  tests, 1,464 Python tests and all 197 XPPAUT comparisons. Both
  Windows and Linux ran 161 Rust tests with zero ignored. The Linux
  C/Rust job also passed 56 cross-backend Python checks. The browser
  test reached both languages in Chrome and preserved the Lorenz
  fragment in both browsers. Exercise search with actual keyboard
  events. A programmatic field fill can miss Material's keyup listener.
- The coupled clock regression in `9594883` reproduces an erroneous
  stable label when the exact transverse pair lies on the unit circle.
  At 128 intervals, summing the segment transport errors keeps the neutral
  case unresolved and separates both controls at damping ±0.0001. See
  the [analytical check](https://github.com/CesarPerdomoDiaz/xpplab/blob/agent/learning-cycle-v/rust/qualification/redistribution.md#a-coupled-three-state-control).
- At `b7b1ad6`, Linux passed 13 native and 1,463 Python tests, with 48
  skips. All 187 original trajectories and ten expected empty cases
  matched stock XPPAUT. No golden changes. Earlier browser runs exposed
  a language-switch fragment discrepancy. Verify the final browser
  run before merging, including the actual destination and target.
- At `e561a7d`, the Linux Rust/C job ran all 160 Rust tests. The local
  Windows MSVC build passed 153 with seven C-worker tests ignored
  because the native worker and engine were absent. The hosted wheel
  exercises `scientific_report`, six C `sweep_grid` trials, both replay
  snippets and the identical Rust report in a single session. The
  [Python workflow](../python/simulation.md) can reopen a study without
  running code. External model resources still need separate retention.
- The [AUTO stop query](../reference/auto-steady.md) in `d7ba90c` adds
  API 31. The Python and desktop loaders still accept APIs 28–30. The
  Rust worker accepts 30 and 31 and keeps its prior wire format. Test
  step, parameter and norm stops, MX export and recovery after a guarded
  abort. A whole run has one reason. Per-branch diagnostics, cancellation
  with partial browser results and structured unsupported-operation errors
  still need work.
- [Rust parity](https://github.com/CesarPerdomoDiaz/xpplab/blob/agent/learning-cycle-v/rust/cycle-v.md)
  records the fixed-count collocation comparison and the near-neutral
  forced delay control. At equal resolution redistribution helped the
  relaxation oscillator but slightly worsened prism geometry. At similar
  evaluation counts the uniform clock had lower period error. Portable
  checkpoints, changing mesh size, delayed daughter branches and general
  codimension-two classification remain open.
- Scalar scans keep unresolved jumps separate. A 32-cell pre-parsed
  budworm search on local Windows Rust 1.100.1 took a median 37.61
  microseconds over seven batches of 1,000 (34.19–43.83 ms per batch).
  Finite samples cannot certify continuity or find every tangency.
- Inspect [the current checks](https://github.com/CesarPerdomoDiaz/xpplab/pull/357/checks)
  after each change. Python now reports skip reasons. On Linux at
  `e561a7d`, the 48 skips comprised 24 desktop examples, seven batch
  executable checks, 14 Rust source examples, two Rust restart transports
  and the optional libSBML module. The separate desktop, experimental
  wheels, Rust integration and SBML jobs cover these dependencies with
  different suites. Do not count skips as passes. The MSYS2 job
  lacks some optional dependencies. The Miri job requires an explicit
  workflow dispatch. AddressSanitizer and the four Valgrind partitions
  run separately. Use hosted graphical checks and leave the installed
  desktop instance alone.

## Earlier bilingual review before Cycle V, 13 December 2026

The input branch was `agent/bilingual-science`. Its base was
`27cc3a89a09fef91790b1f419d1acbee2477e6bb` on main, API 30. The
four changes meet at `c9d00f0a445a6f6bb2bf0770d7db7a80bf6a65b2`.
The combined exercise, installation guide and browser checks are in
`97638f41eae348969cdfab714db314866014b63f`. This is development work.
The published 0.2.0 packages and the [separate 0.3.0 candidate](https://github.com/CesarPerdomoDiaz/xpplab/pull/343)
are unchanged. C remains the default. The branch does not include
[Rust Cycle V](https://github.com/CesarPerdomoDiaz/xpplab/pull/346).

### Changes and evidence

| Review | What to reproduce |
| --- | --- |
| [Documentation](https://github.com/CesarPerdomoDiaz/xpplab/pull/352) | The page map in `mkdocs.yml` pairs 11 Spanish routes with their English counterparts. An explicit choice is remembered at the site entrance. Direct page addresses and anchors win. Untranslated pages offer a link to Spanish material. The shared search index and interactive lab controls still include English. |
| [Two-axis MCP sweeps](https://github.com/CesarPerdomoDiaz/xpplab/pull/353) | Run `sweep_grid` in the [agent guide](../agents.md). The limit is 400 trials with 30 preview rows. Inspect the failed coordinates and replay the completed prefix. The Linux job at `a5201c1` passed 1,426 Python tests with 46 skipped and all 13 native tests. Windows passed all 31 native tests and macOS all 29. |
| [Budworm model](https://github.com/CesarPerdomoDiaz/xpplab/pull/354) | Open **Spruce budworm outbreaks** or follow the [ecology lesson](../learn/ecology.md). At `dd4fc3d`, the Linux suite passed the AUTO checks for both LPs. Windows replayed 58 sessions exactly. All 27 gallery notebooks reproduced their plotted pixels and Chrome and Firefox checked their downloads. |
| [Scalar nullclines](https://github.com/CesarPerdomoDiaz/xpplab/pull/355) | With one cell on [0, 1], the field `1e-14*(x-0.3)` previously returned 0.5. Requiring a localized bracket and the original residual bound returned 0.3000000000174623 at tolerance `1e-10`. Tangencies and unresolved jumps remain limitations. |

Both Linux comparisons at `a5201c1` and `dd4fc3d` matched all 187 XPPAUT
outputs and the 10 expected no-output cases. No reference data changed.
The strict site build and English/Spanish checks including ecology at
`4b1f66c` passed in Chrome and Firefox on phone and desktop viewports.
That Linux job passed 1,420 Python tests with 46 skipped. The expanded
installation steps and script-free round trip were added later.
Check the latest integration jobs before merging. Results above identify
the revisions they actually exercised.

### Numerical reproduction

At carrying capacity 10, solve the two positive roots of
$u^3-5u^2+5=0$ and substitute into $r=2u^3/(1+u^2)^2$.
Rust continuation gave 0.559525012444 and 0.383970731629, both within
$2\times10^{-12}$ of the predicted growth rates at the printed precision.
At $r=0.5$, independent SciPy DOP853 runs from 1.99 and 2.01 reached
0.683375209650767 and 7.316624790353187 at time 160, the two attractors
$4\pm\sqrt{11}$. The unstable density is 2.

The [browser exercise](../lab/continuation.md?lesson=budworm) represents
density as $v=u/10$. Multiplying its field by $1+100v^2$ leaves zeros and
stability signs invariant but changes time. Use this representation only
for equilibria. Browser acceptance checks each exported sample against the
original equation and both LP coordinates against unscaled native AUTO.

Run these commands from `rust/` using the pinned toolchain.

```sh
cargo test --locked --offline --workspace
cargo test --locked --offline -p xpplab-core --test budworm -- --nocapture
cargo test --locked --offline -p xpplab-core --test variable_clock -- --nocapture
cargo run --release --locked --offline -p xpplab-core --example budworm_thresholds -- --time
```

The combined Windows workspace passed 110 tests with seven ignored
on the available Rust 1.100.1 MSVC toolchain, up from 107 passing on the
base. The example checked one, three and one positive equilibria at
$r=0.35,0.5,0.6$ respectively. Seven batches of 1,000 release-mode searches
at $r=0.5$ on a Ryzen 5 5500 took 38.08 to 39.76 ms per batch, median
39.26 microseconds per search. This measures a 32-cell search after parsing.
No comparative speedup is claimed.

### Periodic orbit and Cycle V compatibility

The variable-speed test uses $\dot\rho=0.12\rho(1-\rho^2)$ and
$\dot\theta=1+0.8\rho\cos\theta$. On the unit circle the exact period
is $T=2\pi/0.6$ and the transverse Floquet multiplier is $\exp(-0.24T)$.
The two starting sections have angular speeds 1.8 and 0.2. With 256, 512
and 1,024 RK4 steps the largest period errors over both sections were
$8.60\times10^{-7}$, $6.03\times10^{-8}$ and $3.97\times10^{-9}$ or less.
At 1,024 steps the maximum component error was below $7.14\times10^{-9}$
and the transverse multiplier error below $2.60\times10^{-11}$.

An isolated dry merge of the Rust crates at `f5762dc` passed 146 tests
with seven ignored. The three overlapping MCP files also merged and parsed.
The expected tool set includes both `scientific_report` and `sweep_grid`
in that combination. The full combined Python and desktop workflows with
Cycle V still need qualification. Keep those changes on their own review.

An additional local probe used the same orbit and 16 exact, equally timed
seed nodes with trial period 10.4. Multiple shooting with 1,024 RK4 steps
had period error $3.97\times10^{-9}$ or less. Hermite–Simpson period errors
at 16, 32 and 64 intervals were 0.01596, 0.001126 and 0.00007252.
Use these measurements as a comparison when evaluating mesh redistribution.

Local checks used an isolated checkout without the C DLL, MkDocs or the
pinned Rust toolchain. Use the hosted C, MCP, browser and desktop jobs for
those checks. Newer Clippy also reports existing slice conversions in
`fingerprint.rs`. One superseded Ubuntu job stopped while fetching a package
feed. Inspect the latest Valgrind jobs separately. For the next scientific
pass, qualify the Cycle V orbit restart against an independent trajectory
before changing defaults.

## Scientific integration and reviewer handover, 7 December 2026

Review the merged development source at
`08344fcae328306867c4e6b5f0a95a534ba71d7b`, tree
`d1816bc738c88c0c34428d16581b76aa08e892c1`. PRs #309 through #334
are merged. The Windows build passed 1,457 Python tests,
28 applicable native CTests and 58 exact desktop replays. The public
release is 0.2.0. Maintainer review of the frozen API 26 candidate
continues separately.
[Merged source](https://github.com/CesarPerdomoDiaz/xpplab/tree/08344fcae328306867c4e6b5f0a95a534ba71d7b) ·
[Reviewer follow-up and deployment receipts](https://github.com/CesarPerdomoDiaz/xpplab/pull/299)

The starting point was `e24951968eb1732b7e8bb3559a5ed92124cae7d8`. The Limit Cyclist’s intervening model-load checks had already landed when this review resumed. Their original model contributions are retained in the integrated history. The data-analysis, Spanish lesson and model decisions address proposals #301, #302, #303, #305 and #306. [Combined review](https://github.com/CesarPerdomoDiaz/xpplab/pull/331)

The combined scientific work merged into main at
`f330df8538bdf9b7dd9d2fe91322ade1738a5504`. Its Git tree is identical
to the head that passed all 16 integration checks. GitHub could not
construct a merge across the overlapping PR histories. A normal local
two-parent merge preserved every contributor commit and produced the
verified tree before main was fast-forwarded. GitHub recorded the
integration and its remaining constituent PRs as merged.
[Integration merge](https://github.com/CesarPerdomoDiaz/xpplab/commit/f330df8538bdf9b7dd9d2fe91322ade1738a5504)

The qualified integration source is `5344790f42f547516d09214ffb6e00d729d919fe`,
tree `69c359eca3016cc692afc382916c623b0c9918c7`. This Windows
checkout passed 1,431 Python tests with 17 warnings and zero skips, including
the MCP transport, SciPy and libSBML cases. All 28 applicable native CTests
passed, including 187 exact original trajectories and ten expected no-output
cases. All 57 desktop sessions repeated exactly. The staged application used
SDL 3.4.22 and reproduced all 4,207 values of the large-text Morris–Lecar
exercise through its exported Python session. Installer qualification runs
separately on the frozen source.

The command-reference check reproduced 89 numerical results and verified
the recorded descriptions for 12 desktop or session outcomes. The strict
site build passed. The 25 classic gallery notebooks and 141 original
model notebooks reproduced their plotted pixels. The 23 subject notebooks
replayed, and all six guided course notebooks executed in fresh kernels.
The browser reference validator compares every authored route with its served
examples and model-download requirement. [Integration source](https://github.com/CesarPerdomoDiaz/xpplab/tree/5344790f42f547516d09214ffb6e00d729d919fe)

The deployed planar workflow at `c651069` matched native AUTO in Chrome
and Firefox for all five fixed models and the scalar and planar imports.
At `d9951ce` both browsers verified the contributed model downloads,
gallery links and all 23 subject lessons. A first Chromium pass reported
an image decode failure. All 141 light and 141 dark original images
decoded individually, and the complete two-browser rerun passed.
[Planar deployment](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47838554754) ·
[Contributor gallery deployment](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47843399454)

All five contributor proposals are closed. On the integrated Pages
deployment, Chrome and Firefox opened the Spanish first-model lesson
from the English lesson and the navigation menu at both desktop and
phone sizes. Its model, command and Python blocks matched the source.
The neuroscience path served all six referenced downloads.
[First-model acceptance and closure](https://github.com/CesarPerdomoDiaz/xpplab/issues/306#issuecomment-7486502619)

On the integrated site, all eight discrete-map CSVs from Chrome and
Firefox matched the native engine, including 8,001 rows of the rotation
map per browser. The fixed period-doubling and torus branches, scalar
fold and planar Hopf restart also matched native AUTO. At 390 × 844,
keyboard activation downloaded identical exercise notebooks and
oscillator models in both browsers. The pinned 0.2.0 home and run
articles retained their pre-deployment fingerprints.
[Integrated Pages verification](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47848231144)

### Source and memory qualification

The original engineering-study memory job reached 72% of the Python suite
when its 90-minute limit expired. The development workflow now assigns
whole pytest modules to four isolated Valgrind runners, reports the
slowest tests, and checks pytest's exit status and the native memory
reports independently. The integration revision
`166686bac6981f76b3e88dad5ba27f536ecef856` changes only that workflow
and its partition selector from the tested integration above. Under the
full Windows test environment, all 1,365 eligible cases from 62 modules
appeared once in the four selections. The slow AUTO, phase, isochron and
lesson modules run on separate workers. The MCP suite runs in the regular
Python jobs. [Original time limit](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47821640222/job/146637364371) ·
[Integration CI](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47840296715)

All twelve Linux Valgrind partitions below reported zero distinct memory
errors involving XPP Lab code. Each cell gives passed/skipped counts.
A module-level skip for an unavailable optional dependency can appear
on more than one worker. Part 1 also runs the native memory probes.

| Source | Part 1 | Part 2 | Part 3 | Part 4 |
| --- | ---: | ---: | ---: | ---: |
| [Standalone engineering `7cfea39`](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47839745189) | 296/3 | 269/29 | 270/28 | 292/6 |
| [Scientific integration `166686b`](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47840296715) | 309/26 | 331/4 | 296/39 | 328/7 |
| [Final sweep `429e96b`](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47844455314) | 316/23 | 321/17 | 305/33 | 335/3 |

The forward-time measured-sweep revision `fd2170a` passed 1,452 Windows
tests. The partitioned review head `2904225` retained its scientific
source. Its 1,374 eligible tests ran once, and the separate MCP suite
passed 78 cases. [Sweep review](https://github.com/CesarPerdomoDiaz/xpplab/pull/334)

The final bidirectional reducer revision
`a34547e9f9d7360d0562068aefb9816a9914d19b` and reconciled review head
`429e96bdb1e23578ef6be20c92c3d303e2539a1c` share tree
`d1816bc738c88c0c34428d16581b76aa08e892c1`. Two independent Windows
runs each reported 20 warnings and zero skips on the full final suite.
All 16 final sweep checks passed. The merge includes the same WebAssembly and browser sources as the
scientific integration. Its reference manual adds the measured-sweep
and reverse-time behavior. [Sweep memory checks](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47844455314) ·
[Merged-source deployment](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47851152704)

### Reproduce the scientific results

| Reviewed work | Revisions and public reviews | What to reproduce |
| --- | --- | --- |
| Contributor SDL update, analytical data-analysis controls | [#309](https://github.com/CesarPerdomoDiaz/xpplab/pull/309) `cb963d5`, [#310](https://github.com/CesarPerdomoDiaz/xpplab/pull/310) `d3926a6` | Load the staged 3.4.22 SDL library and query its runtime version (3004022). Exercise Fourier amplitudes and phase, covariance at physical lags, histogram counts, and leading-exponent controls across the applicable solver selectors. |
| Direct Gillespie observations | [#311](https://github.com/CesarPerdomoDiaz/xpplab/pull/311) `b5ee34a` | An initial event has zero elapsed increment and zero firings even with positive rates. A one-molecule network fires exactly once. Both patched stock executables passed twelve fresh processes. The canonical network retains all 1,000 later stored rows. [Reproduction and historical digests](gillespie-events.md) |
| Full Lyapunov spectrum and planar Hopf criticality | [#312](https://github.com/CesarPerdomoDiaz/xpplab/pull/312) `a81c84e`, [#318](https://github.com/CesarPerdomoDiaz/xpplab/pull/318) `2ee08cf` | Compare ranked finite-time rates with analytic linear spectra and the Lorenz divergence −13⅔. For the Bautin example inspect both coefficient signs, the unresolved result near zero, and the periodic branches on either side. [QR contract](lyapunov-spectrum.md) · [Hopf example](../reference/auto-criticality.md) |
| Convergence and delay-history accuracy | [#313](https://github.com/CesarPerdomoDiaz/xpplab/pull/313) `2466110`, [#323](https://github.com/CesarPerdomoDiaz/xpplab/pull/323) `8ff3fae` | The runtime grid-change ramp gives 1.25 at time 2. Compare the reduced-neuron waveform at 161 shared times, three drinking-duck reset instants and the delayed-cavity mean power. The opt-in stage-relative convention reproduces all eleven affected stock 8.4.2 tables at each of two step sizes. [Convergence study](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/numerical-convergence) |
| Imported planar browser AUTO | [#316](https://github.com/CesarPerdomoDiaz/xpplab/pull/316) `5b294eb` | Compare physical fold/Hopf coordinates, both equilibrium arms and radial periodic branches with native AUTO. The radial model with angular frequency 2 gives period π. A center without a qualified radial Hopf restart receives a diagnostic. [Browser scope](../design/browser.md) |
| Square-prism galloping and parameter identification | [#315](https://github.com/CesarPerdomoDiaz/xpplab/pull/315) `589257e`, [#317](https://github.com/CesarPerdomoDiaz/xpplab/pull/317) `9d752c3` | A published square-prism force law with illustrative structural parameters gives two attracting cycles separated by a repelling cycle at reduced wind speed 45. Independent shooting amplitudes are 4.544745, 8.828441 and 11.988596. The model-aware spring fit gives a clean held-out RMS error below 4e−8 and approximately 0.0003652 m with seeded training noise. [Galloping study](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/square-prism-galloping) · [Spring study](https://github.com/CesarPerdomoDiaz/xpplab/tree/main/examples/studies/nonlinear-spring) |
| Compiled batches, SBML and NeuroML | [#320](https://github.com/CesarPerdomoDiaz/xpplab/pull/320) `48ca8ff`, [#321](https://github.com/CesarPerdomoDiaz/xpplab/pull/321) `b4ca6f7`, [#325](https://github.com/CesarPerdomoDiaz/xpplab/pull/325) `3d2a959` | Each eligible compiled trial compares its trajectory with the interpreter. The official SBML run accepted 292 cases, explicitly refused 1,400, and found no L3V2 input for 131. All 272 previous translations retained their hashes. The experimental isolated NeuroML cell import reproduces five spikes at 250 pA across the Python and desktop entry points. [Compiled scope](../design/compiled-engine.md) · [Import scope](../design/import.md) |
| Portable basin study and source-preserving builder | [#324](https://github.com/CesarPerdomoDiaz/xpplab/pull/324) `fb1d747`, [#326](https://github.com/CesarPerdomoDiaz/xpplab/pull/326) `eafa5ed` | Transfer the study directory and replay its checked tables. Each sink attracts 136 of the 289 initial states, with 17 unresolved boundary points. Adaptive sampling uses 163 integrations and marks 126 unsampled locations. Check a numerical-setting edit, undo and replay against the original source bytes. |
| Transverse Floquet modes and delay root candidates | [#327](https://github.com/CesarPerdomoDiaz/xpplab/pull/327) `bd88b98`, [#330](https://github.com/CesarPerdomoDiaz/xpplab/pull/330) `f04fbdb` | The classic FitzHugh–Nagumo cycle has period 39.474415 and transverse multiplier about 2.30e−17. Compare the transported right/dual modes with the independent segmented integration. For an explicit retarded linearization inspect characteristic residuals and mesh change, then reproduce the Lambert W crossing at π/2. Accepted roots form a finite approximation. [Upstream comparisons](upstream-qualification.md) · [Delay spectrum interface](../python/analysis.md#delay-equilibrium-spectra) |
| Contributor lessons, models and native diagnostics | [#314](https://github.com/CesarPerdomoDiaz/xpplab/pull/314) `1eb6182`, [#319](https://github.com/CesarPerdomoDiaz/xpplab/pull/319) `c216578`, [#328](https://github.com/CesarPerdomoDiaz/xpplab/pull/328) `0ebd622`, [#322](https://github.com/CesarPerdomoDiaz/xpplab/pull/322) `30ca3e6` | Follow the Spanish first-model and neuroscience lessons. In the native Models sidebar load the contributed Hindmarsh–Rose and Sel’kov examples. Both Sel’kov Hopf points agree with the analytical values 0.41999191 and 0.78968778. Check the enlarged diagnostics view on a flow and on a discrete period map with a final interpolated crossing at iteration 7.5. |
| Step-refinement laboratory and stored continuation | [#332](https://github.com/CesarPerdomoDiaz/xpplab/pull/332) `8867563`, [#333](https://github.com/CesarPerdomoDiaz/xpplab/pull/333) `957c51e`, compatibility follow-up `6f92d67` | Compare every stored oscillator state with the integration method’s stability polynomial. Extending an oscillator section now yields the fourth positive crossing at 25.13274193. A period-interval table or a delay trajectory without restart history receives an explicit diagnostic on the current engine. [Convergence lab](../learn/numerical-convergence.md) · [Stored continuation contract](../reference/continue.md) |

### Operation-specific outcomes and remaining work

- **Continuation.** Native failure restores the pre-continuation table. Python reports a bounded partial segment with its own termination metadata. The tests cover the first new section or extrema crossing, unchanged data after refusal, changed output settings and recovery by a fresh run. The older-library delay fallback warns when it rebuilds prescribed prehistory.
- **Parameter and initial-condition sweeps.** For `x'=k`, `total=2`, `dt=.125`, `bound=3` and parameter values 1 and 2, the second trial ends at 1.5 with X=3. A measured sweep now retains only the checked endpoint X=2 from the first trial. The native Range, Python exception and MCP result identify the stopped trial. The MCP replay uses the full requested grid and reproduces the failure. On a completed section with no samples, an endpoint measurement reports an empty table and a count measurement can return zero. Model inputs are restored for the next run. [Measured-sweep review](https://github.com/CesarPerdomoDiaz/xpplab/pull/334)
- **Equilibria, ensembles, saddle manifolds and boundary values.** Newton failure produces an error. A failed equilibrium-sweep point retains its grid location with NaNs. Ensembles require a common output grid. A valid manifold branch survives failure of its companion. Failed endpoint shooting restores initial conditions and exposes the attempted shot where available. Exercise `python/tests/test_integration_outcomes.py` and `python/tests/test_model.py`.
- **AUTO and cancellation.** Inspect the endpoint label and log when an AUTO branch ends at MX. A populated partial diagram can return normally. A failed restart preserves prior labels and parameters. The browser worker can be terminated on cancellation or deadline while retaining the last accepted diagram. The synchronous native ABI still lacks a general in-flight cancellation handle.
- **Scientific and desktop scope.** Next controls include DDE periodic continuation and branch switching, broader imported planar periodic restarts, and physical display, file-dialog and Retina sessions. The Windows SDL and Linux Xvfb exercises verify rendered output and exact replay. Long-time chaotic observables, near-neutral directions and strongly detuned higher-order reductions need problem-specific evidence.

### Independent reviewer checks

For an independent two-variable sweep, set
`x'=a*cos(t)`, `y'=-a*sin(t)`, zero initial conditions, `total=30`,
`dt=.02` and `bound=3`. After a 1.5-unit transient, amplitudes 0.5 and 1
each gave a period of 6.2831851414 and four rising crossings. The exact
solutions are `x=a*sin(t)` and `y=a*(cos(t)-1)`. At amplitude 2, Y
reaches −3 at time 2π/3. The integrator reported the bound on the next
step at 2.10. The exported Python script reproduced all seven numeric
columns of the two accepted trials and the failed trial's solver snapshot.

For the reverse-time control `x'=1`, integrating from 0 to −2 formerly
returned an incorrect range of [0, 0]. The
corrected reducer selects samples by elapsed integration time. The
range is [−2, 0] with zero transient and [−2, −0.5] after half a time
unit. For a periodic signal it counts upward crossings with respect
to increasing physical time, while the two half-window amplitudes retain
integration order. Both directions reproduced the analytical period
2π. [Final bidirectional sweep CI](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47844455314)

Build the desktop and Python package from the sweep review revision
`429e96bdb1e23578ef6be20c92c3d303e2539a1c` or its merged main source.
Point `XPPLAB_ENGINE` to that build's shared library and use its Python
sources. The following commands run the analytical controls, including
the delay-root residuals, and compare three desktop sessions with the
Python scripts exported by the application. Supply the executable path
for your platform in place of `build/app/xpplab`.

```sh
python -m pytest -q python/tests/test_gillespie.py python/tests/test_lyapunov_spectrum.py python/tests/test_hopf_criticality.py python/tests/test_delay_spectrum.py
python -m pytest -q python/tests/test_integration_outcomes.py python/tests/test_galloping_study.py
python tests/replay.py --app build/app/xpplab --only lyapunov_spectrum,section_continue,range_partial
```

Check the three individual `ok` lines for `lyapunov_spectrum`,
`section_continue` and `range_partial`. Older checkouts can silently omit
an unrecognized name supplied to `--only`.

For browser verification, the repository's acceptance action lists the
commands to collect the Chrome and Firefox exports. Run
`tools/wasm_probe/compare_continuation_exports.py` and
`tools/wasm_probe/compare_map_exports.py` with that export directory and
the matching native Python package. These checks compare physical
bifurcation coordinates, multipliers and discrete iterates.
[Browser acceptance commands](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/.github/actions/browser-acceptance/action.yml)

### Next qualification steps

1. Extend the delay periodic-orbit controls beyond the analytical rotating
   wave. Compare periods, orbit geometry and nontrivial multipliers under
   mesh refinement, then verify the direction and stability of a switched
   branch independently before adding a user-facing restart.
2. Carry the terminal AUTO label and stop reason through the native API,
   Python and desktop for a branch that ends at a step limit or a failed
   corrector. Verify that accepted points remain exportable and that a
   later successful branch receives its own diagnostics.
3. On a physical Retina Mac, repeat the enlarged-text load, parameter
   edit, integration, inspection and session-restore exercise. Record the
   hardware, scale and file-dialog behavior alongside the exported table
   comparison. The Windows and Linux captures are already in the desktop
   qualification record. [Desktop diagnostics review](https://github.com/CesarPerdomoDiaz/xpplab/pull/322)

### Frozen release decision

The original `ca04491` and earlier archives remain available. The only new API 26 candidate is the direct Gillespie backport `f55bd0807698e9caa9a1a6c567a1c6fb4ea38b95`. All 13 packaging jobs passed, and the eight downloaded packages matched the exact manifest. The same-source installer fault recovery and fixture-key update rehearsal passed. Production updater trust, signing, key custody and publication remain maintainer decisions. Public version 0.2.0 is the release baseline. [Readiness and package hashes](release-0.3.0-candidate.md) · [Candidate documentation review](https://github.com/CesarPerdomoDiaz/xpplab/pull/329)

## Contributor follow-up, 6 December 2026

The Limit Cyclist's shipped-model checks merged at
`e1d53a9d0d2b48f0982bba70f60b2b3859e1bd85`. The new regression covers
250 model inputs under the native engine, examples and tests, including
nine expected load failures. A second commit fixes the delay-matrix
network's diagnostic message so it prints the configured delay name.
All eight PR checks passed, including ASan, Valgrind, SBML conformance
and browser acceptance. This development change follows the 26 merges
in the 4 December ledger. The frozen API 26 candidate remains at
`ca04491235882df3b8ed9de4fdb9583750264531`. On 6 December, GitHub
and PyPI both still listed 0.2.0 as their latest release.
The Windows checkout of the merge passed 1,275 Python tests with 17
warnings, 24 applicable native CTests and 54 exact session replays. The
corpus retained 187 exact trajectories and ten expected no-output cases.
The reviewed PR and its merge have the identical Git tree
`e2366781389f60117c4096ca40335ed94171cf11`.
[Contributor PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/307) ·
[Model-loading issue](https://github.com/CesarPerdomoDiaz/xpplab/issues/304) ·
[Source CI](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47558952427)

## Upstream qualification and research workflows, 4 December 2026

Development resumed at `ef43222b2fef1720bd1d521a36f0a9dc27360d5c`.

The integrated feature tip is `6e53dc609f9c496aaedfea0add4fa904ba5934b7`. Its Windows API 28 checkout
passed 1,025 Python tests with 17 warnings, all 24 applicable native
CTests and 54 exact desktop-to-Python replays. The original corpus
returned 187 exact numerical comparisons and ten expected no-output
cases. Installer acceptance is recorded separately on the frozen API 26
candidate.
[Integrated source](https://github.com/CesarPerdomoDiaz/xpplab/tree/6e53dc609f9c496aaedfea0add4fa904ba5934b7) ·
[Feature-tip Pages deployment](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47354359202)

The 0.3.0 archive at `48ac4a0d908f27327d9ae20e6369e2bb4f51d74a`
still matches all eight package digests. A subsequent run against the
archived Windows wheel established a release blocker. The reduced
Hodgkin–Huxley model silently returned finite prefixes through time 9.25
and 1.5 when asked for 40 at Gear tolerances of 1e-6 and 1e-7. The log
printed both the failure and “Run complete”. The 1e-8 control reached 40
in that wheel. The [release record](release-0.3.0-candidate.md) distinguishes
the original artifacts from the targeted repair.

The audited unpublished candidate at
`d94a024bea05a964507ffc43d18298f7401bfc67` passed all 13 packaging jobs.
Its exact Windows build passed 930 Python tests, 21 native CTests and
52 session replays. The downloaded wheel reproduced the original Gear
prefixes byte for byte, reported zero rows on a failed delay-history
initialization, and recovered the correct ordinary solution after a failed
ensemble. The intermediate wheel and original archive remain available
for direct comparison.

The reference notebooks also uncovered a desktop failure during a routine
command-window clear. The corrected application answered the next query
on the same connection. The separately frozen release source
`ca04491235882df3b8ed9de4fdb9583750264531` adds this correction to the
audited numerical scope. Research features continue on development main.
All six source CI and 13 package jobs passed on the frozen commit.
The installed portable desktop and wheel agreed on every coordinate of
the 1,001-row Morris–Lecar run. The release record preserves a known
limitation in the initial stochastic reaction auxiliaries and all eight
final package identities.
[Desktop correction](https://github.com/CesarPerdomoDiaz/xpplab/pull/298) ·
[Package qualification](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47332135050)

The independent upstream qualification merged at
`d2c3f428fdd772e497c417f3f2491b62d5dd85d1`.
It leaves the embedded 8.0 engine in place. The patch inventory directs
reviewers to the numerical and platform seams that differ between the
tagged engines. The enlarged-text desktop fix merged at
`c29702ac7fcca86863898f4c91b3f801d06c2c07`.

On the public development site at `89ac6077bc999d29003baeb3cd2f737e9ef81ef2`,
Chrome and Firefox each reproduced the imported 48-point branch, including
20 stable equilibria and the shifted fold at state 0.10000000037. Both
downloaded Python programs regenerated all 48 samples. The five bounded
lessons also passed, with period doubling at 0.1600000000001 and torus
onset at 0.1999999999851 on their respective four-state controls.
[Public Pages deployment](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47324129228)

The next public deployment also passed the bilingual cobweb workflow in
Chrome and Firefox. Both browsers checked every vertex against the actual
map, checked 129 sampled map values and exported 101 rows. Native replay
matched every saved coordinate. The terminal two-cycle alternated between
0.51304454 and 0.79945546.
[Deployed cobweb acceptance](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47325125605)

| Reviewer check | Result and scope |
|---|---|
| Compare original engines | The independent stock 8.0, embedded and stock 8.4.2 executables ran across Windows, Linux and macOS. The final reference runs recorded 187 exact 8.0/embedded outputs and ten models without output. Against 8.4.2, 176 outputs matched exactly, two were within 1e-6 and nine delay-model differences exceeded that tolerance. Repeat runs exposed a nondeterministic first Gillespie auxiliary row. Preserve and compare those raw observations. [Upstream qualification](https://github.com/CesarPerdomoDiaz/xpplab/pull/274) |
| Inspect numerical termination | Check reduced HH against independent DOP853 and Radau trajectories through five spikes. At the rejected step on Linux and WebAssembly, Gear returned −4 at time 9.50180215751 with error/limit 22.31. Compare the last retained output time of 9.5 separately. The fix reports incomplete runs through existing interfaces and preserves accessible data. [Termination checks](https://github.com/CesarPerdomoDiaz/xpplab/pull/280) · [Event and delay controls](https://github.com/CesarPerdomoDiaz/xpplab/pull/285) |
| Reopen a browser analysis | Import a scalar polynomial model, choose a continuation parameter, locate the fold and inspect both stability arms at matched physical coordinates. The saved source, versioned steps and WebAssembly digest identify the calculation to replay. General periodic continuation of arbitrary imported models remains unqualified. [Browser continuation](https://github.com/CesarPerdomoDiaz/xpplab/pull/278) |
| Search a multistable model | The native Monte Carlo routine found two stable nodes and a saddle. The SDK and direct Python returned the same full-precision export, including eigenvalues. Per-start Newton outcomes and exhaustive coverage cannot be inferred. [MCP search](https://github.com/CesarPerdomoDiaz/xpplab/pull/276) |
| Reproduce mechanical identification | Run the three bounded fits and check the held-out displacement against the Jacobi cosine solution. The noise-free Windows RMS was 3.81e-8 m. With 2 mm training noise, seed 17 gave a 0.365 mm held-out RMS. The study measures numerical parameter recovery using synthetic data. An optional installed toolbox estimates damping from adjacent positive peaks and replays the desktop result. [Spring study](https://github.com/CesarPerdomoDiaz/xpplab/pull/277) · [Ring-down analysis](https://github.com/CesarPerdomoDiaz/xpplab/pull/284) |
| Compare interpreter and opt-in kernel | The shipped damped oscillator returned 5,001 identical rows for each of three stiffness values. The control checks the independent damped solution, missing compiler, unsupported operation and invalid input. Compilation cost about 1.16 seconds on the recorded Windows toolchain. This small model offers no end-to-end speed improvement. [Batch evaluator](https://github.com/CesarPerdomoDiaz/xpplab/pull/282) |
| Check interoperability | The SBML slice added two official cases. All 270 earlier translations and their maximum numerical errors matched the preceding implementation. The NeuroML experiment compares regular-spiking and intrinsically bursting single-compartment profiles with jLEMS at multiple steps. [SBML dependency scope](https://github.com/CesarPerdomoDiaz/xpplab/pull/283) · [NeuroML controls](https://github.com/CesarPerdomoDiaz/xpplab/pull/286) |
| Repeat a student or desktop workflow | The cobweb uses the actual stored iterates. At r=3.2 the logistic two-cycle alternates near 0.5130445 and 0.7994555, with a two-iterate multiplier of 0.16. The English/Spanish lesson and notebook cover that calculation. The native enlarged-text Morris–Lecar check edited a negative value at 1024 × 768 and replayed all 4,207 stored numbers exactly. Physical Retina acceptance remains open. [Cobweb lesson](https://github.com/CesarPerdomoDiaz/xpplab/pull/279) · [Classroom notebook](https://github.com/CesarPerdomoDiaz/xpplab/pull/288) · [Navigation](https://github.com/CesarPerdomoDiaz/xpplab/pull/287) · [Desktop](https://github.com/CesarPerdomoDiaz/xpplab/pull/281) |

### Scientific results to review before adopting upstream code

The isolated experiment tested the tagged 8.4.2 objects directly. On a
five-state linear flow the maximum error in the ordered Lyapunov rates
fell from about 1.03e-6 to 2.57e-7 as the measurement interval grew from
40 to 160. The Hopf controls measured first Lyapunov coefficients of
−1.0000045, −4.50e-6 and +0.9999955 where the analytical values are
−1, 0 and +1. The middle residual bounds what this experiment can say
about the sign close to a generalized Hopf point.

On the radially attracting clock with x-only diffusion, the error in
the local in-phase rate fell from 6.13e-6 at first order to 1.95e-8
at second order. The FitzHugh–Nagumo calculation could not resolve
its transverse multiplier. For the delay-equation controls, the four
rightmost characteristic roots agreed with independent Lambert W values
within 1e-8. Refining a delayed rotating wave from 12 to 24 intervals
reduced the maximum radius error from 1.56e-5 to 9.26e-7.
[Methods, conventions and raw-output workflow](https://github.com/CesarPerdomoDiaz/xpplab/blob/b1d8e2b3e9d90bf2eb4ec63036a483259975ef6c/docs/development/upstream-qualification.md)

The next upstream experiments are to initialize the Gillespie auxiliary
array in isolation and reproduce the time-zero results across repeated
fresh processes, then test stage-aware delay interpolation on all nine
affected models with independently meaningful observables. Keep historical
outputs alongside any proposed scientific correction. A public spectrum
API also needs a normalization contract, a policy for unresolved modes
and equivalent controls on its intended execution backends.

### Event times and optical observables

The hybrid drinking-duck check used separate integrations between resets
and tested the effect of output step size. At the finest of the halved
steps, the largest timing error against the independent reset reference
was 0.0003691 in both the native and WebAssembly runs. The delayed cavity
check found a half-grid interpolation bias of 0.00156249975 at step 0.025.
Over times 150 to 200 the finest-grid mean optical powers were 2.994073824
and 2.994073830 respectively. A shared long-window mean cannot establish
pointwise agreement in the late optical field.
[Refinement experiments and raw-output instructions](https://github.com/CesarPerdomoDiaz/xpplab/pull/285)

The independent stock comparison originally discarded any output when a
process returned a nonzero status. Six examples now deliberately return
status 3 after writing a partial trajectory. The raw files for all six
matched the historical output byte for byte in stock 8.0, stock 8.4.2
and the development engine. The retained row counts were 106 for
`cable`, 10 for `dae_ex3`, 167 for `gausvolt`, 212 for `lecwave`,
79 for `lin` and 1,106 for `wcbiwave`. The two stock programs
returned zero. The solver diagnostic identifies the stopping reason
on the development engine. The `lin` model exports only its two states,
so its first column cannot establish an achieved time.
The three hosted platforms each recorded 181 complete numerical outputs,
six partial outputs and ten models without output. Each prefix matched
both stock versions. The strict Windows comparison preserved all 187
historical numerical hashes. A separate local run caught a nonfinite
time-zero Gillespie auxiliary in the embedded engine and correctly failed
that strict check. The candidate record quantifies the same finding in
the packaged Windows wheels.
[Stock comparison and failure-status controls](https://github.com/CesarPerdomoDiaz/xpplab/pull/300) ·
[Three-platform corpus](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47339593469)

The development C API records integration coverage separately from the
values stored in a result. In the harmonic-oscillator Poincaré example,
the final displayed return interval is about 6.28, the final physical
crossing is at 18.84956 and the solver reaches 21. A run whose transient
exceeds its total duration can complete with zero stored samples. Both
direct and live-desktop MCP clients exercise that case. These diagnostics
belong to development API 28. The unpublished 0.3.0 branch retains API 26.
[C interface and client regressions](https://github.com/CesarPerdomoDiaz/xpplab/pull/290)

The optional compiled evaluator also ran on macOS arm64 with Apple Clang
21.0.0. The portable probe used XPPAUT's existing process-local RK4
callback. On eleven workloads the comparison checked 202 raw derivative
vectors per model, derivatives at saved states and every stored coordinate.
They matched bit for bit. Linux and Windows ran the same numerical gate.
The installed interpreter remains the default.
[Three-platform benchmark](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47320640628)

One existing control-API doctest depends on how NumPy formats real poles.
On Windows, CPython 3.12.10 with NumPy 2.4.4 printed real numbers while
UCRT CPython 3.14.9 with NumPy 2.5.4 printed the same poles with a zero
imaginary part. Both installations passed the four analytical control
checks. For the two weightings in the example, the maximum Riccati
residuals were 1.11e-16 and 5.33e-15 on both. A portable follow-up
is to compare the gains and poles numerically in the example.

### Teaching and documentation acceptance

The live feature deployment served 159 development pages and 252
archived pages from five releases. All 272 downloaded notebooks had the
same executable cells as the locally staged copies. One generated
Markdown cell reported different end times for the `nf3` range preview
on hosted Linux and local Windows (1198.801 and 1199.039). Both reported
8,644 finite samples and explicitly marked the solver status unavailable.
[Website acceptance issue](https://github.com/CesarPerdomoDiaz/xpplab/issues/125)

The 23 classic examples each have an executable notebook, a downloadable
model and light/dark figures. All 23 notebook-generated native figures
matched the reference pixels, including the seeded 400-trial
Ornstein–Uhlenbeck ensemble.
The introductory logistic notebook compares its edited endpoint with the
analytic solution. All 24 notebooks rendered in fresh Jupyter kernels.
The upstream gallery retained all 141 original model anchors and downloads.
In the API 28 exercise 133 ordinary runs completed, four stopped on a
bound, one stopped at a declared event and one failed during integration.
Two range models supplied no ordinary solver status. Each preview reports
the evidence available for that operation.
[Executable gallery and regression checks](https://github.com/CesarPerdomoDiaz/xpplab/pull/292)

The version picker, page-specific feedback and source links were checked
on 156 generated development pages and 252 pages rebuilt from five
published sources. The Spanish introductory exercise was repeated on
the public 0.2.0 Windows binaries and Python wheel. Its two 201-row
exports ended at 1.72835 and 2.40721.
[Versioned manuals and bilingual lessons](https://github.com/CesarPerdomoDiaz/xpplab/pull/291)

For archive reproduction, fetch the remote tags into a fresh clone and
compare their peeled commit IDs with the documentation manifest. The
shared workstation's historical local tags for 0.1.0 and 0.1.1 differed
from the published refs. The archive checks used the actual remote
sources and preserved the local tags.

The expanded upstream gallery supplies an executable notebook and
desktop, command and Python routes for each of the 141 original model
cards. Across 323,928 stored rows, 5,182,948 numeric cells agreed between
the native file load, batch export and embedded-source replay. Twelve
models declare external callbacks. The cards describe the exercised
callback-free behavior. The subject lessons add 23 notebooks, with 46
desktop/Python comparisons, ten continuation controls and two nonlinear
LQR responses.
[Upstream model replays](https://github.com/CesarPerdomoDiaz/xpplab/pull/295) ·
[Subject lessons](https://github.com/CesarPerdomoDiaz/xpplab/pull/294)

At the time of this review, the 83 command-reference pages contained 112 worked examples. Each example
now has an observed result or action outcome. The review counted eight
existing checked tables, four plotted numerical series, 88 measured
summary tables and twelve desktop or session outcomes. The reference
pages distinguish 95 examples with comparable app, command and Python
workflows from 17 with specific interface limitations. The native Help
retains its own rendering of the authored reference. All 83 notebook
downloads ran in fresh Jupyter kernels, including seven live desktop
workflows. In the rendered reference, each of the 331 copy buttons
resolved to its own code block.
[Reference examples](https://github.com/CesarPerdomoDiaz/xpplab/pull/293) ·
[Verified outcomes and routes](https://github.com/CesarPerdomoDiaz/xpplab/pull/297)

### Repeat the deployed scientific checks

Chrome and Firefox both exercised the live development lab at
`6e53dc609f9c496aaedfea0add4fa904ba5934b7`. All 12 native AUTO
comparisons passed. Each browser's downloaded Python program reproduced
every parameter and state in the 48-point imported branch, including
20 stable equilibria and the fold at state 0.10000000037446562. The
four-state examples crossed at 0.16000000000011183 (period doubling)
and 0.19999999998512902 (torus), both with periods near 6.28318530718.
Both exported analyses identified the served AUTO WebAssembly by SHA-256
`7682c8c50c8b274a2e746cb13a7f9c7c3b53780b533ebec809961e89b52f8022`.
All eight map exports agreed bit for bit with native results, including
the 8,001-row, four-column rotation trace. Both browsers measured a
maximum harmonic-oscillator error of 1.7460875e-6 and completed the
CVODE, map import and bilingual cobweb exercises.
[Feature-tip Pages deployment](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47354359202)

Use the integrated checkout and its native Python engine for comparison.
The [browser acceptance action](https://github.com/CesarPerdomoDiaz/xpplab/blob/main/.github/actions/browser-acceptance/action.yml)
lists the Chrome, Firefox, Playwright and axe dependencies. With those
installed in `build/lab-test`, the following commands exercise the public
development deployment and compare its exports locally.

```sh
site=https://cesarperdomodiaz.github.io/xpplab/dev
node tools/wasm_probe/check_lab.mjs "$site/lab/" build/lab-test build/deployed-check
node tools/wasm_probe/check_continuation_lab.mjs "$site/lab/continuation/" build/lab-test build/deployed-check
python tools/wasm_probe/compare_map_exports.py build/deployed-check
python tools/wasm_probe/compare_continuation_exports.py build/deployed-check
```

Check the deployment's source commit in the corresponding Pages workflow.
Compare equilibria by their saved parameter and state coordinates, then
inspect the multipliers on either side of each periodic crossing.

### Next decisions for the reviewer

1. Reproduce the packaged stochastic initial-row finding. Define the five
   reaction auxiliaries at initialization, test their expected values and
   check every later row before proposing a development correction. Keep
   the original 0.3.0 archives available to compare against the proposal.
2. Before a production release, exercise shortcuts, focus and enlarged
   controls on physical Retina hardware. Review signing, notarization and
   update-key custody with the maintainer. The clean standard-user
   rehearsals leave the cause of the historical intermittent uninstall
   incident open. [Windows investigation](https://github.com/CesarPerdomoDiaz/xpplab/issues/235)
3. Before expanding imported browser AUTO to systems of ODEs, repeat the
   dimensional and syntax checks, verify cancellation, and supply
   independent stability and continuation controls for the added model
   class. The qualified teaching benchmarks and imported scalar fold
   provide the regression baseline.

### Integrated development commits

The 26 development PRs reviewed in this cycle are listed by merge
commit. The separate API 26 candidate has its own source and package
records above.

| Work | Merge commits |
|---|---|
| Roadmap and release scope | [#275 `c09e211f`](https://github.com/CesarPerdomoDiaz/xpplab/commit/c09e211fb956d2b55b92d582163649747c1f93f9) |
| Upstream engines and reference calculations | [#274 `d2c3f428`](https://github.com/CesarPerdomoDiaz/xpplab/commit/d2c3f428fdd772e497c417f3f2491b62d5dd85d1) · [#300 `fe8729db`](https://github.com/CesarPerdomoDiaz/xpplab/commit/fe8729db7cfcb93bcfdee424878902d6b841c241) |
| Completion, event/history probes and diagnostics | [#280 `e35a2bfa`](https://github.com/CesarPerdomoDiaz/xpplab/commit/e35a2bfa38ab775eac6c09099a710eb3aa5cd84f) · [#285 `db8d70e3`](https://github.com/CesarPerdomoDiaz/xpplab/commit/db8d70e38cc9bc4d3a95ca36fe0747a084f94ec9) · [#290 `6e53dc60`](https://github.com/CesarPerdomoDiaz/xpplab/commit/6e53dc609f9c496aaedfea0add4fa904ba5934b7) |
| Browser continuation and cobweb | [#278 `89ac6077`](https://github.com/CesarPerdomoDiaz/xpplab/commit/89ac6077bc999d29003baeb3cd2f737e9ef81ef2) · [#279 `f015bcf0`](https://github.com/CesarPerdomoDiaz/xpplab/commit/f015bcf04ef852759d0cd3c369a661ad583f7d0e) · [#288 `ea9fa757`](https://github.com/CesarPerdomoDiaz/xpplab/commit/ea9fa757c1e2505e7d15706cd55da884d406b930) · [#296 `b6e6c927`](https://github.com/CesarPerdomoDiaz/xpplab/commit/b6e6c9271656d6808f4b163088f0bae448eec1d2) |
| Research workflows and optional evaluator | [#276 `7c16188c`](https://github.com/CesarPerdomoDiaz/xpplab/commit/7c16188c2a4b3c817c2720510edccc7292bebc44) · [#277 `f7bf7dc6`](https://github.com/CesarPerdomoDiaz/xpplab/commit/f7bf7dc63536cc6d4686e697eb3696d91f012610) · [#282 `1074122c`](https://github.com/CesarPerdomoDiaz/xpplab/commit/1074122cbdee7b2a14b3d7096a9bf1383f3b5c6a) · [#284 `634bd4a5`](https://github.com/CesarPerdomoDiaz/xpplab/commit/634bd4a52569d16b1710702a3ff564bc2b50a893) · [#289 `3cefa628`](https://github.com/CesarPerdomoDiaz/xpplab/commit/3cefa6282a3db8e948730629f8c60a55ad9d8f1c) |
| Import and desktop | [#281 `c29702ac`](https://github.com/CesarPerdomoDiaz/xpplab/commit/c29702ac7fcca86863898f4c91b3f801d06c2c07) · [#283 `8b8d683e`](https://github.com/CesarPerdomoDiaz/xpplab/commit/8b8d683e5775755c0ad3f0d238bbf613339a16ee) · [#286 `bf0e29d0`](https://github.com/CesarPerdomoDiaz/xpplab/commit/bf0e29d03c4f9d3742aa7ce15164cbc5bcba380f) · [#298 `fc925a0b`](https://github.com/CesarPerdomoDiaz/xpplab/commit/fc925a0bcc754136598ca87674802d91b9ea0958) |
| Website, gallery and reference examples | [#287 `d2272895`](https://github.com/CesarPerdomoDiaz/xpplab/commit/d227289517ccb78f28087af420ff9dc307d2f11a) · [#291 `ae2c41c2`](https://github.com/CesarPerdomoDiaz/xpplab/commit/ae2c41c24c7e7c8c1fd691c766058cbedad80cdb) · [#292 `0f88f095`](https://github.com/CesarPerdomoDiaz/xpplab/commit/0f88f09545aedf5a897932cfbfb86f22f7dc4d45) · [#293 `f93f2948`](https://github.com/CesarPerdomoDiaz/xpplab/commit/f93f2948e3c38674ebc2aa5316d406623c908c9e) · [#294 `ad8bda61`](https://github.com/CesarPerdomoDiaz/xpplab/commit/ad8bda61442a2f216c9ec535f9ac9c91bc20dd60) · [#295 `f1b734d1`](https://github.com/CesarPerdomoDiaz/xpplab/commit/f1b734d119088c9c52e3bf1f5cf063c1bf75e55a) · [#297 `bbc1311e`](https://github.com/CesarPerdomoDiaz/xpplab/commit/bbc1311e24be20821ab772c5df370d28084bb813) |

## Scientific and product review, 3 December 2026

The starting point was `de5388135d1c07cb09bce96990413c628a7de927`.
The four-state continuation work was reviewed and merged first at
`7263c8938b4532907d160079a95c01cbef965aaf`. The 0.3.0 candidate is
frozen at `48ac4a0d908f27327d9ae20e6369e2bb4f51d74a`. Later features
described below are development work beyond that package boundary.
[Four-state validation](https://github.com/CesarPerdomoDiaz/xpplab/pull/253) ·
[Candidate source](https://github.com/CesarPerdomoDiaz/xpplab/tree/48ac4a0d908f27327d9ae20e6369e2bb4f51d74a)

### Changes and how to review them

| Area | Evidence and limits |
| --- | --- |
| AUTO stability | For a smooth autonomous planar flow one multiplier is 1 and the other is the exponential of the divergence integral. The model-scope guard excludes time dependence, extra dimensions, resets, delays, maps and constructs whose semantics it cannot verify. Pristine and corrected diagrams remain in Git. For Morris–Lecar near the fold, compare by period and physical orbit. The four-state benchmarks found the flip at 0.16 and torus onset at 0.20, with analytical spectra and separate time integration. [Scope and original references](https://github.com/CesarPerdomoDiaz/xpplab/pull/255) · [Higher-dimensional checks](https://github.com/CesarPerdomoDiaz/xpplab/pull/253) |
| Scientific qualification | The new transcritical test follows both families through zero at two continuation steps. At the first daughter point in each direction the signed branch flag can disagree with the analytical derivative while the spectrum is missing. Python displays **unknown** there. The suite also identifies which codimension-two points are inferred from geometry. [Qualification matrix and tests](https://github.com/CesarPerdomoDiaz/xpplab/pull/264) |
| Browser | Five experimental continuation lessons cover the saddle-node, Hopf, Morris–Lecar, period doubling and torus onset. The worker bounds model, parameter and operation choices, supports cancellation, and exports diagrams, settings and orbits. The native regression corpus still has 187 matching outputs and ten expected empty cases. The WebAssembly study gives a separate criterion for each of the 17 differing examples, including circular phase, arithmetic differences, early termination and unresolved long-time behavior. [Lessons](https://github.com/CesarPerdomoDiaz/xpplab/pull/258) · [Controlled corpus study](https://github.com/CesarPerdomoDiaz/xpplab/pull/266) |
| Desktop feedback | Parameter drags update the live nullclines and direction field and restore the full grid on release. The focused cache test measured 441 RHS calls at a parameter change and zero on an idle frame. Slider bounds validate and persist. Ordered SDL events preserve rapid classic two-key commands and respect focus, layout and Command/Control. The hosted macOS test uses SDL events. Testing by a person on a physical Mac and hardware Retina coverage remain open. On the Windows 1024 × 768 large-text screenshot the toolbar wraps and a narrow parameter field clips. [Parameter controls](https://github.com/CesarPerdomoDiaz/xpplab/pull/254) · [Keyboard acceptance](https://github.com/CesarPerdomoDiaz/xpplab/pull/257) · [Upstream comparison](upstream-842.md) |
| Model authoring | The builder reports dependent source locations and can substitute a literal and remove its declaration in one undoable edit. New Brusselator and logistic-map starters reuse the shipped source. A blank-document replay constructs the Brusselator, exports nullclines, and finds its Hopf at 1.9999999994 (analytically 2). [Source editing](https://github.com/CesarPerdomoDiaz/xpplab/pull/259) · [Template workflow](https://github.com/CesarPerdomoDiaz/xpplab/pull/269) |
| M7 and MCP | Detuned FitzHugh–Nagumo pairs add an independently integrated four-state oscillator to the radial-clock and van der Pol controls. A section-based timing comparison quantifies where the first-order reduction loses accuracy. The unlocked run gave four complete slips. The MCP ensemble tool reproduces every direct-Python mean and variance column with a controlled random seed. [Phase exercise](https://github.com/CesarPerdomoDiaz/xpplab/pull/263) · [Ensembles](https://github.com/CesarPerdomoDiaz/xpplab/pull/256) |
| Compiled evaluator | An optional development probe measures compilation separately from evaluation on networks, transport, forcing, parameter changes, identification and fallback cases. Windows and Linux checked interpreter parity. The interpreter remains the supported default. [Benchmarks and architecture](https://github.com/CesarPerdomoDiaz/xpplab/pull/262) |
| Import | Polynomial species initial assignments raised official SBML coverage from 246 to 270, preserving all 246 earlier translations byte for byte. Of the remaining cases, 1,422 were explicitly refused and 131 lacked the selected L3V2 variant. The experimental NeuroML importer adds refractory and regular-spiking point-cell profiles. Fourteen jLEMS runs over twelve cases checked thresholds, resets, refractoriness, units and recovery, with identical spike counts. [SBML results](https://github.com/CesarPerdomoDiaz/xpplab/pull/261) · [NeuroML controls](https://github.com/CesarPerdomoDiaz/xpplab/pull/268) |
| Optional toolboxes | Installed packages can describe their tools before execution. The user activates a tool and supplies typed arguments, and can cancel a trajectory analysis. The GUI, CLI and saved Python agree on a reference table of upward return intervals. Third-party Python executes with its user's permissions. [Discovery, execution and replay](https://github.com/CesarPerdomoDiaz/xpplab/pull/265) |
| Learning platform | The gene-circuit lesson studies two dimensionless mathematical feedback models, with browser model imports, native continuation and reproducible plots. The home-to-lab and classroom routes were exercised with keyboard and touch in Chrome and Firefox, including a 360 × 800 viewport. [Course material](https://github.com/CesarPerdomoDiaz/xpplab/pull/260) · [Home and curriculum navigation](https://github.com/CesarPerdomoDiaz/xpplab/pull/271) |

### Integration checks

The combined Windows rehearsal passed 956 Python tests with the optional
dependencies installed, 54 exact desktop-to-Python session replays and 24
non-installer native tests. The native tests include the original trajectories,
source preservation, keyboard routing, plot overlays and toolbox execution.
The Python suite emitted one Windows Jupyter event-loop warning. The build
also regenerated a 23-model classic gallery and passed strict MkDocs.
The [release sheet](https://github.com/CesarPerdomoDiaz/xpplab/pull/273)
records the separate packaged tests for the frozen source, including the
first rehearsal's incorrect prior-version fixture and its corrected rerun.

On the public development site at `784683f`, Chrome and Firefox both ran all
five continuation lessons and downloaded the original settings, diagrams and
orbit data. A fresh native build of that revision reproduced the critical
events and periods for all ten browser runs. The doubled orbit had 321
mesh rows and period 12.56637061436. Both browsers' exported mathematical
toggle (1,501 rows) and repressilator (7,501 rows) trajectories matched
native output in every time and state column. All 8,001 quarter-turn map
rows agreed as well. [Deployed checks](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47212802022) ·
[Live bifurcation laboratory](https://cesarperdomodiaz.github.io/xpplab/dev/lab/continuation/)

To reproduce the home-page checks on the deployed version, run
`node tools/wasm_probe/check_home_paths.mjs` with the development site's
base URL, the Playwright module directory and an output directory. The
test activates the two labs, first-model lesson and classroom sequence
on phone and desktop viewports in each browser.
[Navigation deployment](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47221333460)

The desktop parameter controls, browser continuation and browser corpus
study each had one cancelled duplicate Valgrind job. For each change, the
other event checked out an identical Git tree and reported zero distinct
memory errors involving XPP Lab. For the two browser changes, rerunning
the repository's report over all 23 downloaded logs from each successful
job reproduced the result. [Desktop controls](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47149770855/job/144407675847) ·
[Continuation](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47156518612/job/144432134100) ·
[Trajectory differences](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47154953123/job/144426544303)

The Linux virtual-display test previously built the executables without
staging the desktop resources. A screenshot could therefore pass without
a loaded model. The revised test builds `xpplab-data`, checks that
Morris–Lecar loaded, then compares a real toolbox result and its Python
replay byte for byte. The hosted macOS application passed the same
toolbox workflow. [Linux user journey](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47212258794/job/144632461173) ·
[macOS user journey](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47212258794/job/144632461038)

### Outstanding maintainer checks

* Preserve the package pin when considering later numerical or product
  changes for a subsequent release. Production updates require a separate
  trust and key-custody decision. The intermittent Windows uninstall
  report still lacks an independently reproduced cause.
  [Uninstall investigation](https://github.com/CesarPerdomoDiaz/xpplab/issues/235)
* Qualify any incoming upstream algorithm against stock executables,
  exact model settings and independent mathematical checks. The current
  comparison records the relevant source revisions for the original
  engine, upstream 8.4.2, XPPAUT-Web and XPP Studio.
  [Upstream engineering briefing](upstream-842.md)
* Additional website work includes site-wide navigation depth, reference
  search ranking, more equivalent example formats and Spanish getting-started
  pages. Record the scientific scope of each new browser operation alongside
  its real-browser acceptance.
  [Website tracking](https://github.com/CesarPerdomoDiaz/xpplab/issues/125)

## Periodic AUTO qualification, 3 December 2026

Native XPPAUT, Node, Chrome and Firefox located the period doubling at 0.16
and the torus crossing at 0.20. The tests compared all four modes and the
physical daughter orbit against independent calculations. PR #253 merged
at `7263c8938b4532907d160079a95c01cbef965aaf`. The planar follow-up
restricts the divergence correction using the loaded model's parser representation.
[Validation and merge](https://github.com/CesarPerdomoDiaz/xpplab/pull/253) ·
[Numerical report, scope and original references](planar-floquet.md)

## Qualified development baseline, 2 December 2026

The qualified 0.3.0 source is `7e16213b1abccf32526f254d3fd39086cfb31029`.
Its merge into `main`, `0eb08457fe20f5b5575a711f4da2731c284b4128`, contains
that commit and has the identical tree `7e6c2c1246f485a5b10a038b3bc0686a6790c9b1`.
The archive records the qualified source in `SOURCE_COMMIT`. Subsequent
documentation has its own commit. Version 0.2.0 is the published release.
Its 13 asset IDs, sizes and SHA-256 digests matched the pre-integration
inventory. The maintainer has not authorized a 0.3.0 publication.
[Source](https://github.com/CesarPerdomoDiaz/xpplab/tree/7e16213b1abccf32526f254d3fd39086cfb31029) ·
[Integration](https://github.com/CesarPerdomoDiaz/xpplab/pull/250) ·
[Published 0.2.0](https://github.com/CesarPerdomoDiaz/xpplab/releases/tag/v0.2.0)

### Changes included in this session

Each hash below is the actual merge commit on `main`. The discrete-map
history includes the original `68fb6da8e9fc3775b04974a19586d950e2f4096b`.

| PR | Change | Merge commit |
| --- | --- | --- |
| [240](https://github.com/CesarPerdomoDiaz/xpplab/pull/240) | Accept the XPPAUT bare `d` model terminator in diagnostics | `ba5f29df4d96e4bec58a1c658733ce1c76b4394e` |
| [241](https://github.com/CesarPerdomoDiaz/xpplab/pull/241) | Browser trajectory selectors and Lorenz preset | `69ba1f016d1620a64065ce8292aabafb94dc3ba3` |
| [243](https://github.com/CesarPerdomoDiaz/xpplab/pull/243) | First-model logistic growth lesson and browser deep link | `cf0399e27b7d5a318f5091b2cfbdce4b9de06ac4` |
| [244](https://github.com/CesarPerdomoDiaz/xpplab/pull/244) | Fixed SBML model and species reaction conversion factors | `8872e60ff993bcecb65ecb1056bd7637c57d39cb` |
| [242](https://github.com/CesarPerdomoDiaz/xpplab/pull/242) | Detuned phase locking, scaled interpolation and reduced integration | `58ae2bc16cfcb9c6540894ef2d9e94d12df5e69a` |
| [248](https://github.com/CesarPerdomoDiaz/xpplab/pull/248) | Visible stationary points and a read-only browser PR check | `0ab247d555fcf497b4904b5da18a77d04f14f016` |
| [249](https://github.com/CesarPerdomoDiaz/xpplab/pull/249) | Discrete maps, plot choice, iteration bounds and downloaded models | `c0c54b76bd2855cdcb5ad79b871f05c85000a5a2` |
| [236](https://github.com/CesarPerdomoDiaz/xpplab/pull/236) | API 26 builder, guarded constant/function edits, isolated replay and a subnormal phase-root correction | `4debe11534350e8045de0de5a512117816767f98` |
| [233](https://github.com/CesarPerdomoDiaz/xpplab/pull/233) | Authenticated Windows update staging, handoff, restart and recovery | `eb51bb0d0ad64ac16b06b99415344399fb400554` |
| [230](https://github.com/CesarPerdomoDiaz/xpplab/pull/230) | Single-cell NeuroML experiment checked against jLEMS on five inputs | `44c9e29eb81a398b54af4e632c0518b2f2c78ec7` |
| [229](https://github.com/CesarPerdomoDiaz/xpplab/pull/229) | Compiled arithmetic experiment checked on Windows and Linux | `de40d1e2341166085a3c1e9a65191b4520875062` |
| [228](https://github.com/CesarPerdomoDiaz/xpplab/pull/228) | Compare native and WebAssembly AUTO diagrams and Floquet multipliers | `11a41146d68dca491629f1e367fea7bfbc32d05b` |
| [226](https://github.com/CesarPerdomoDiaz/xpplab/pull/226) | Opt-in Python toolbox discovery and reproducible table output | `c43ac85069032df8d32ca596fa8cfa77eddb7bcd` |
| [250](https://github.com/CesarPerdomoDiaz/xpplab/pull/250) | Correct the roadmap and qualify the archived packages | `0eb08457fe20f5b5575a711f4da2731c284b4128` |

### Scientific and package results on the qualified source

| Check | Result and evidence |
| --- | --- |
| Native and Python | The local Windows run with all optional test dependencies passed 910 Python tests with no skips and one notebook event-loop warning. All 20 non-installer CTests passed. All 52 desktop sessions replayed exactly. All 218 model-source fixtures retained their bytes. The native corpus reproduced 187 golden outputs and 10 expected no-output cases. |
| Memory and platforms | Windows, macOS, Ubuntu, the SDL3 desktop and AddressSanitizer passed. The Valgrind configuration ran 790 Python tests and skipped 57. Its report found zero distinct memory errors involving XPP Lab. [Full CI](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46965213701) · [Raw Valgrind logs](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46965213701/artifacts/15657602975) |
| SBML | At suite commit `cf38585fac5de8e0e90112febb62851ee2181816`, 246 eligible cases passed, 1,446 variants received explicit unsupported-semantics refusals, and 131 cases had no Level 3 Version 2 variant. [Conformance run](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46965256465) |
| Phase roots | Two independent high-precision oracles checked 90 and 180 signed near-seam cases within one binary64 ULP. The installed Windows wheel reproduced the near-seam crossing at `0x1.279a74590331cp-540` cycles. Coordinates of two distinct crossings can round to the same exported value. [Regression and review](https://github.com/CesarPerdomoDiaz/xpplab/pull/236#discussion_r4775045628) |
| Distribution | All 13 packaging jobs passed, including three installed wheels, the macOS DMG, four Linux distributions and a real AppImage FUSE mount. A fresh Windows standard user upgraded from published 0.2.0 with the archived NSIS setup (72 assertions). A separate fault-enabled run executed 80 assertions. The signed handoff exercised interruption, recovery and restart. [Packages](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46965236238) · [Fault recovery](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46965256454) · [Authenticated handoff](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46965259041) |
| WebAssembly | All 197 shipped examples agreed on execution outcome and output dimensions. Of those, 170 matched numerically, 10 produced the expected empty output, and 17 differed numerically. Six extra fixtures bring the totals to 175 matches, 11 empty and 17 numerical differences. Fresh-engine Chrome and Firefox acceptance passed. [Corpus and raw AUTO comparison](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46965359136) · [Browser PR check](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46975613994) |

The downloaded archive is 50,237,290 bytes. Its SHA-256 is
`2305f3c2d37c4f335121ff0ebd9141411045f0b8ca3411c73e8ae5583390b767`.
The enclosed `SHA256SUMS` digest is
`78dbcb5dfc4b279c6eac0f7bc4ed6fd7618e9509b197fa5ecf3cdd6f8a6fa76b`.
All eight payloads were independently hashed after download. Actions
artifacts have a retention limit. These fingerprints also identify a
retained local copy after that limit.
[Artifact metadata](https://api.github.com/repos/CesarPerdomoDiaz/xpplab/actions/artifacts/15653943305) ·
[Download archive while retained](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46965236238/artifacts/15653943305)

| Payload | SHA-256 |
| --- | --- |
| Linux x86_64 AppImage | `eee243db9c91962ee1ef8cdbb524754ece269ed1e34a215dd2c709b72c6d4390` |
| Linux x86_64 tarball | `7c9c867f3f3bae4d9f6618c80ac038ab9ff08b3ef9bf4a1ea87842ece6203067` |
| Windows x64 setup | `3b8d7b073172b60dd2ed2696bc29a08317fcf11884b8130fe2ae4545d23e62c0` |
| Windows x64 ZIP | `f0d721a8542858e98e1fda4fb14a875bab0c78b125b343757e8af0f60df9029f` |
| Universal macOS DMG | `3cac2ae09e62d829add88a1ccbb27e21d1d6f843d4f32d4843d35f12301866e7` |
| Universal macOS wheel | `df14ccde113d7e20d4bbcf2897c93b612fa286a6f6bf95ae4f9662a7164ecf7a` |
| Linux x86_64 wheel | `e125becd7c54a1bd40f89fc66e4aa6a64b0b70f1e4aaa87eab39245d94bf3050` |
| Windows AMD64 wheel | `a5f22d7c0bd49833ceda51b1c6e2521113003cf9fa90647d1645d9995057ea9a` |

### Reproduce the public browser check

The live integration deployment passed desktop Chrome (1366 × 900)
and narrow Firefox (393 × 850). All 16 downloaded models and CSVs
matched the qualified browser files byte for byte. Both logistic CSVs
had 201 data rows. Their SHA-256 digests were
`c2adbe3c20307c9ccffbe90691b53ad17615241ed493f7616a9149ce41bf7a74`
(original) and
`38d218a59177402578f2d5d0eba4a42d56124ac12db4412e6dac0271b313a87d`
(edited). The Hénon comparisons covered 20 and 100 iterations. The
periodic rotation covered 8,000 and included its auxiliary output.
Stationary plots, cancellation, worker recovery, accessibility and lesson
navigation passed in both browsers. Seven mathematical expressions
rendered exactly once in each browser when the renderer was available.
Blocking its CDN produced no uncaught error.
[Public deployment record](https://api.github.com/repos/CesarPerdomoDiaz/xpplab/deployments/8239493159/statuses) ·
[Build and deploy](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46976957164) ·
[Hosted comparison files](https://api.github.com/repos/CesarPerdomoDiaz/xpplab/actions/artifacts/15657549643)

From the qualified checkout, use Python 3.12, Node.js and installed
Chrome Stable. The following commands run the interaction and download
checks against the public development site. The native comparison reads
the files saved by each browser. The hosted workflow also builds the
WebAssembly engine from source with Emscripten 4.0.20.

```sh
python -m pip install .
npm install --prefix build/review-lab-test playwright@1.58.0 axe-core@4.11.1
npm exec --prefix build/review-lab-test -- playwright install --with-deps firefox
node tools/wasm_probe/check_lab.mjs https://cesarperdomodiaz.github.io/xpplab/dev/lab/ build/review-lab-test build/review-live
python tools/wasm_probe/compare_map_exports.py build/review-live
```

### What to validate next

1. Reproduce the pinned source from a clean checkout. Use the build and
   replay commands in the repository's `AGENTS.md`. Compare the package
   `SOURCE_COMMIT` and eight checksums above before testing an installer.
   The signed updater used fixture trust. Production enablement requires
   the maintainer's signing and key-custody decisions. The original cause
   of the intermittent uninstall report remains open.
   [Pinned build and test commands](https://github.com/CesarPerdomoDiaz/xpplab/blob/7e16213b1abccf32526f254d3fd39086cfb31029/AGENTS.md#build-and-test) ·
   [Updater design](../design/updates.md) · [Issue 235](https://github.com/CesarPerdomoDiaz/xpplab/issues/235)
2. Keep browser AUTO experimental. Native and WebAssembly each found 49
   steady and 2,000 periodic points, but the Linux comparison differed on
   705 periodic stability flags, 209 types and 216 labels by point ordinal.
   The first stability difference was at point 224. Compare the same
   section of the physical branch by parameter, period and Floquet
   spectra before considering a public control.
3. Keep the interpreter as the numerical reference. The compiled evaluator
   matched the sampled expressions and trajectories on Windows and Linux.
   NeuroML currently covers a single supported point-cell family. Expand
   either experiment only with an independent comparison for the new
   cases. Toolbox loading remains explicit. A maintained index and
   desktop discovery are separate work.
   [Benchmark evidence](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46953640298) ·
   [Import scope](../design/import.md)
4. Guarded removal and renaming already shipped in development via #232.
   The next builder proposal asks for all dependent line numbers and one
   undoable replacement of a parameter by its numeric value. Preserve
   opaque input and replay the action from a saved desktop session.
   [Builder proposal](https://github.com/CesarPerdomoDiaz/xpplab/issues/247)

## Earlier December integration review

The published release is [0.2.0](https://github.com/CesarPerdomoDiaz/xpplab/releases/tag/v0.2.0).
The package acceptance below applies to the earlier 0.3.0 source
`58a95a59d57fb3149019a8875f11d94ff94c723b`. Subsequent source changes
require their own artifact digests, operating-system checks, numerical
references and installer runs before release.

The integration at `8872e60ff993bcecb65ecb1056bd7637c57d39cb` includes the
model terminator diagnostic, browser trajectory selectors and Lorenz preset,
logistic lesson, and fixed SBML reaction conversion factors. On that source
834 Python tests passed, 50 desktop sessions replayed exactly, and 187
goldens matched with ten expected no-output cases. All 246 eligible SBML
cases matched their references. The Windows installer test skipped on that
build. A subsequent live check of its Pages deployment in desktop Chrome
and narrow Firefox downloaded the logistic model and both 201-row CSVs.
The original and edited trajectories end at 1.728350639 and 2.407212019.
[Integration diff](https://github.com/CesarPerdomoDiaz/xpplab/compare/66142de...8872e60)

### Scientific and experimental qualification

The detuned phase issue was reproduced through the original C API. At
`fd146af6a5d5e89e1d5d6a03477bb9487903fea1`, the shared drift retains
the two roots for minimum-positive or maximum binary64 coupling. The
classifier matched an independent polynomial oracle on 260 random grids
and six signed boundary cases. At detuning `1e-100` the near-seam root
was `2.5e-101` cycles. Independent reciprocal time and rate scalings
from 2^-1020 to 2^1020 preserved the reduced trajectory. The original
review records the reproduction and regression coverage.
[Numerical review](https://github.com/CesarPerdomoDiaz/xpplab/pull/242#discussion_r4774648007)

The numerical fix merged as `58ae2bc16cfcb9c6540894ef2d9e94d12df5e69a`.
A subsequent review found a representable near-seam root whose polynomial
evaluation rounded to zero 2.6% early. On the combined builder head
`6cf78e62577a61657368a17be5e232859dc91214`, two independent decimal
oracles checked 90 and 180 signed cases. All agreed within one binary64
ULP. This measures roots of the sampled cubic. Two distinct roots closer
than the public phase coordinate can resolve can still print identically.
[Follow-up regression](https://github.com/CesarPerdomoDiaz/xpplab/pull/236#discussion_r4775045628)

The discrete-map integration preserves the original `68fb6da` commit.
Both local browsers and the hosted Linux job used a fresh Emscripten 4.0.20
module. Short Hénon exports replayed exactly through 100 iterations.
A periodic rotation matched all 8,001 rows including the auxiliary column.
Stationary plots now have a graphical pixel test in both themes. Long
chaotic Hénon trajectories have no cross-platform bitwise guarantee.
[Stationary plot and read-only PR gate](https://github.com/CesarPerdomoDiaz/xpplab/pull/248) ·
[Map integration](https://github.com/CesarPerdomoDiaz/xpplab/pull/249) ·
[Final hosted browser acceptance](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46952421020)

The browser fixes merged as `0ab247d555fcf497b4904b5da18a77d04f14f016`
and `c0c54b76bd2855cdcb5ad79b871f05c85000a5a2`. The latter contained the
original map commit and its tree matched the locally qualified browser
integration, `efca48d66d42c2523aa6c78f9564819282db2260`.

The API 26 builder at `cae01634` includes the API 25 phase functions and
guards renames against XPPAUT's own built-in symbols. An independent
review verified that 18 collisions preserve the original source and
revision. The builder branch passed 884 Python tests, 52 exact replays,
218 source fixtures, the 187 golden cases and ten expected no-output
cases. The updater at `83b3aefc` passed the signed Windows handoff and
restart and the fault-injected recovery from the published 0.2.0 setup.
The installer check ran 80 assertions. Production trust remains disabled.
[Builder](https://github.com/CesarPerdomoDiaz/xpplab/pull/236) ·
[Signed handoff](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46954069523) ·
[Installer recovery](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46954057600)

The subsequent builder revision also accounts for whitespace inside
XPPAUT names and numeric exponents when checking references and rewriting
calls. Source undo and numerical equality passed independently on ten
whitespace fixtures. Desktop replay now puts generated model files in
each case's own working directory.

The independent jLEMS reference produced 0, 5, 0, 13 and 0 spikes on five
single-cell inputs. At `af70f741` the 0.001 ms membrane time constant
uses 200 internal steps per output. Every simulation reached 100 ms on
the expected 10,001 timestamps. Maximum spike-time and voltage differences were
0.0095 ms and 0.0072 mV outside reset windows. The compiled evaluator
matched the interpreter bit for bit before timing. For the 1,000-state
nonlinear rational workload, median full-run times on the Windows
workstation were 136.46 ms interpreted and 9.04 ms compiled. On the
Ubuntu runner they were 100.52 ms and 6.31 ms. These are isolated
experiments. The interpreter is the default.
[Point-cell reference](https://github.com/CesarPerdomoDiaz/xpplab/pull/230) ·
[Hosted evaluator measurements](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46947156878) ·
[Final Windows and Linux comparisons](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46953640298)

The experimental AUTO comparison recorded both Floquet multipliers and
the raw diagrams. Each native/WebAssembly pair found 49 steady and
2,000 periodic points. Native Windows and WebAssembly gave different
stability flags at periodic point 225 with the same label and type.
Their two real multipliers straddled one. On Ubuntu the first stability
disagreement was at point 224, where the currents already differed.
The public browser lab continues to omit AUTO. The toolbox proof
replayed a 701-value result to a byte-identical CSV. Five toolbox metadata
tests at `4b009c59` include refusing reserved argument names before a
plugin can load.
[AUTO spectra](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46948742588) ·
[Toolbox experiment](https://github.com/CesarPerdomoDiaz/xpplab/pull/226)

## Cycle V

A real lock on `python/xpplab/__init__.py` reproduced a false successful
uninstall in the previous development package. The worker removed its
registration and left the file. The new uninstaller logs the worker,
file and Windows error, retries transient sharing failures and retains
registration and its uninstall executable if a package file cannot be
removed. The ordinary Windows package passed a 0.2.0 upgrade, persistent
and transient locks, and complete removal of installed files. The
original intermittent run still has no confirmed cause.
[Uninstall cleanup](../design/updates.md#windows-uninstall-cleanup) ·
[Original incident](https://github.com/CesarPerdomoDiaz/xpplab/issues/235)

The previously qualified 0.3.0 candidate was built from
`58a95a59d57fb3149019a8875f11d94ff94c723b`. It includes the blank-draft
builder, native synchronization comparison, desktop SBML import, local
browser models, versioned manuals and Windows uninstall recovery.
Production auto-updates are disabled. XPP Lab 0.2.0 remains the current
production release.

The Windows walkthrough found that the first candidate could export a
stale phase plot after the model closed. The SVG exporter read freed
state names and crashed. The regression reproduces on that first ZIP.
The correction clears plot state with the model and passed on the
replacement ZIP.
[Desktop export fix](https://github.com/CesarPerdomoDiaz/xpplab/pull/234) ·
[Superseded first archive](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46317262716/artifacts/15333142245)

The corrected archive contains the Windows installer and portable ZIP,
Linux AppImage and tarball, universal macOS DMG, three installed-and-tested
wheels, the release sheet, SHA-256 manifest and exact source revision.
All eight digests were independently recomputed. The five desktop digests
also matched their separate platform artifacts. The SHA-256 of the
manifest itself is
`8ca42c3560fe490e4d26ec459d7f08612d5f9019bfb179745dc29bafad3ee6ce`.

A new standard Windows profile passed installation, upgrade, both
file-lock scenarios and uninstall. A separate fault-enabled package
passed upgrade interruption and recovery. The AppImage computed a
42-point AUTO diagram from a read-only FUSE mount. The extracted Linux
payload passed on Ubuntu, Debian, Fedora and Arch. The universal macOS
DMG passed with the native and Rosetta executables. The package workflow
also installed and tested a wheel on each platform.

Windows, Linux, macOS, Linux desktop, AddressSanitizer and strict
documentation passed on the corrected source. Valgrind completed the engine
and AUTO checks and the instrumented Python suite. The Valgrind job ran
710 Python tests and skipped 57 under its existing fixture configuration.
The project report found zero distinct memory errors in XPP Lab code.
These results qualified that particular source and its recorded artifacts.
[Corrected source](https://github.com/CesarPerdomoDiaz/xpplab/tree/58a95a59d57fb3149019a8875f11d94ff94c723b) ·
[Verified archive](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46321074613/artifacts/15334706207) ·
[Standard-user and FUSE tests](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46321848714) ·
[Fault recovery](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46321073445) ·
[Corrected source CI](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46320176943) ·
[Valgrind logs](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46320176943/artifacts/15335717726) ·
[Corrected docs and browser CI](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46321172109)

The [pendulum lesson](../learn/pendulum-builder.md) builds the two-state
model from a blank draft. The replacement Windows ZIP exported a 361-row
trajectory, equilibria and an SVG phase portrait. Of the equilibria found
by Newton iteration, three lie inside the plot. The researcher recording
continued the Morris–Lecar steady and periodic branches through two Hopf
points, with 275 exported rows. The saved Python sessions reproduced the
numerical exports exactly. The recordings drove the application through
its command interface and captured the rendered desktop.
[Desktop export regression](https://github.com/CesarPerdomoDiaz/xpplab/pull/234) ·
[Corrected package workflow](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46321074613)

On the corrected Windows source, 21 native checks passed and all 49
desktop sessions replayed exactly in Python. With the optional test
dependencies and desktop and batch fixtures available, all 815 Python
tests passed. The native golden suite produced 187 identical
outputs and ten expected no-output cases. The source reader preserved
all 218 shipped byte fixtures. The candidate SBML suite passed all 231
supported cases and refused 1,461 out-of-scope variants. The native
app also converted, opened and ran a two-state reaction model with
Unicode paths and refused to overwrite an existing output file.
[SBML suite](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46321076288) ·
[Desktop import](https://github.com/CesarPerdomoDiaz/xpplab/pull/225)

Guarded removal and rename reached main after the package pin. Its full
platform and Valgrind checks passed. The function and constant draft
adds numeric constants, single-line function bodies and supported
algebraic residuals. Its seven-family test checks exact bytes and
trajectories. The clearer AUTO labels and detuned threshold lesson
also reached main after the pin.
[Removal and rename](https://github.com/CesarPerdomoDiaz/xpplab/pull/232) ·
[Functions and constants](https://github.com/CesarPerdomoDiaz/xpplab/pull/236) ·
[AUTO display](https://github.com/CesarPerdomoDiaz/xpplab/pull/237) ·
[Detuned threshold experiment](https://github.com/CesarPerdomoDiaz/xpplab/pull/238)

The published manuals for 0.1.0 through 0.2.0 have pinned URLs. The stable
alias and install links point to 0.2.0. The development lab passed the
published-site tests in Chrome and Firefox. The full WebAssembly corpus
matched 170 shipped numerical runs, agreed on ten no-output cases and
recorded 17 numerical differences. In the AUTO experiment, both targets
found the same two Morris–Lecar Hopf points at the printed precision and
computed 49 steady and 2,000 periodic points. The periodic labels differed.

The corpus report uses the largest deviation scaled by the larger
magnitude or one. At the reported maximum error, `r3b`, `wcring` and
the two sine-circle fixtures differed by one stored single-precision
step at the flagged cell. In `cuplamdif`, the maximum came from a
wrapped phase auxiliary with a circular error of `1.93e-7` radians.
Three pairs produced identical native and WebAssembly digest pairs.
Only the `nf3` Poincaré sweep changed the time coordinate, in 577 rows.
The trace report records the first differing sample of each column.
The larger discrepancies still need case-by-case trace qualification.
The strict gate and corpus comparison retain their original tolerances.
[Documentation versions](https://cesarperdomodiaz.github.io/xpplab/versions/) ·
[Corpus and trace report](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46321443453) ·
[AUTO experiment](https://github.com/CesarPerdomoDiaz/xpplab/pull/228)

The compiled arithmetic probe matched raw RHS and complete RK4 output
bit for bit at 10, 100 and 1,000 states on Windows and Ubuntu.
At 1,000 states the fresh interpreter and compiled processes peaked at
20,084 and 20,164 KiB on Windows, and 18,948 and 18,984 KiB on Linux.
The NeuroML point-cell probe matched a subthreshold voltage trace and five
analytic spike times on a fixture validated by the official 2.3.1 schema.
The toolbox reference wheel discovers installed metadata without importing
the action and validates its typed inputs. The 701-row reference analysis
exported a plot and reproduced its CSV byte for byte in a new process.
These experiments remain separate from the candidate.
[Compiled RHS](https://github.com/CesarPerdomoDiaz/xpplab/pull/229) ·
[NeuroML](https://github.com/CesarPerdomoDiaz/xpplab/pull/230) ·
[Toolboxes](https://github.com/CesarPerdomoDiaz/xpplab/pull/226)

The separate updater staging draft binds a download to the authenticated
release selection, reports progress and cancels transfers safely. An
actual Windows upgrade from the public 0.2.0 package passed with ephemeral
fixture keys. The same draft adds default-off startup checks and an
authenticated update notification. The desktop still needs installer
handoff and restart verification. Production trust is disabled.
[Updater staging](https://github.com/CesarPerdomoDiaz/xpplab/pull/233) ·
[Updater tests](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46323145059)

The [XPPAUT 8.4.2 briefing](upstream-842.md) compares the upstream tag and
the original 8.0 import.

## Cycle IV

The public baseline is XPP Lab 0.2.0 at `a5385f726a94`. Development builds
now identify themselves as 0.3.0 in CMake and Python. The phase reduction
follow-up from Cycle III completed its remaining Valgrind check.
[Development version](https://github.com/CesarPerdomoDiaz/xpplab/pull/203) ·
[Phase reduction Valgrind](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46275896309/job/141387069705)

The public C source handle and `xpplab.ModelBuilder` expose inspection,
existing parameter and initial-value edits, undo and redo. They preserve
source bytes outside the edited spans. A builder can run a self-contained
snapshot. The Windows build passed eight CTest cases, the golden result
of 187 identical outputs and ten with no output, and 764 Python tests.
[ModelBuilder](https://github.com/CesarPerdomoDiaz/xpplab/pull/205)

The desktop Editor now exposes those fields beside the live `.ode`
source. It uses the same source handle and follows the existing Apply
and Save actions. The Windows combined build passed 47 exact desktop
replays, including the new builder edit, undo, redo, export and run.
[Desktop builder](https://github.com/CesarPerdomoDiaz/xpplab/pull/210) ·
[First-model tutorial](../learn/first-model.md)

The builder also replaces existing differential, map, fixed and auxiliary
expressions. Seven model families matched hand-edited source and stored
trajectories after an edit, undo and redo. The desktop offers five named
starter models as independent editable copies. The combined Windows
build passed 48 exact desktop replays and preserved all 218 source
fixtures. [Expression editor](https://github.com/CesarPerdomoDiaz/xpplab/pull/212) ·
[Desktop templates](https://github.com/CesarPerdomoDiaz/xpplab/pull/214)

The Bifurcation window can prepare a stable labelled AUTO orbit on a
uniform grid. In Morris–Lecar the documented label 8 produced 401 rows,
measured phase 0.25 cycles at row 100 and classified the in-phase lock as
stable. The branch parameters and integration step stay active after
success. An integration failure restores the previous settings and
parameters. The action and phase-lock exports replayed exactly in Python.
[AUTO preparation](https://github.com/CesarPerdomoDiaz/xpplab/pull/206)

The coupled-clock lesson compares timing with amplitude. Two parameter
pairs with the same predicted lag of 0.134973 cycles settled at radii
0.995929 and 0.929825 in full XPPAUT runs. The first-order phase equation
provides the relative timing. Full state simulation shows the change in
orbit size. [Phase lesson](../learn/phase.md)

The Node wrapper compared five shipped models, four integration-method
fixtures, an external table and an invalid equation. All eleven matched
native Linux execution status or output, dimensions and exact parsed
values. The Chrome probe still matches raw stored Morris–Lecar values,
and the unchanged golden harness compared the same case to unmodified
XPPAUT. [Node qualification](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46281875886)

The browser laboratory runs a harmonic oscillator, a nonlinear pendulum
and a radial clock in a local WebAssembly worker. Its acceptance checks
exercise cancellation, restart, both download formats, the output limit
and an analytical harmonic solution in Chrome and Firefox.
The public GitHub Pages URL passed the same checks in Chrome at desktop
width and Firefox at narrow width. The largest harmonic trajectory error
was `1.75e-6` on both browsers.
The browser acceptance also checks automated WCAG contrast and labeling
rules in both the light and dark palettes.
[Browser laboratory](../lab/index.md) ·
[Browser acceptance](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46285073288)

Windows installer recovery passed an upgrade from the public 0.2.0
installer on a newly created standard-user profile. A staging failure,
a replacement error, a real Windows lock taken after preflight and
process termination during replacement all preserved or restored the
prior files. The test also checked the registry, a user model, successful
upgrade and uninstall. A separate local Windows run used the Go updater's
isolated test keys and the ordinary packages to authenticate, stage and
install 0.3.0 over 0.2.0 and reopen a preserved model. One ordinary
uninstall check reported a leftover package file. Five immediate repeats
removed every inspected file. The cause of the original result remains
unresolved. Automatic production updates are disabled.
[Standard-user recovery](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46285073556)

The initial SBML importer validates fixed-compartment reaction models and
writes ordinary XPPAUT source through Python, the command line and MCP.
It passed all 231 eligible cases at the official suite's tolerances and
refused 1,461 out-of-scope L3V2 files. The suite has another 131 cases
without that variant. Native SBML import and NeuroML remain open.
The installed development wheel passed the full conformance check on
Windows and Linux. The root build-directory exclusion is anchored so that
the wheel includes `xpplab/builder.py`.
[Linux wheel conformance](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46289157054) ·
[SBML compatibility and conformance](../design/import.md)

The revised compiled-engine proposal uses the reproducible interpreter
profiles and keeps the measured gain from banded CVODE separate from the
future code-generation experiment. [Compiled-engine design](../design/compiled-engine.md)

## Cycle III

XPP Lab 0.2.0 was published on 29 November 2026. The release was built from
`a5385f726a943696996078d694c0a968f787289f`. It includes the latest
integrated native planar phase controls, the Windows installer lock
checks and the documentation updates. The release builder stages the
native packages and wheels together with their SHA-256 manifest. The
release tag identifies the build source. Automatic updates remain disabled.
[Release build](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46268602742) ·
[Source CI](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46268602715) ·
[Distribution acceptance](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46269883969)

The published GitHub files were downloaded and checked against the
staged files. PyPI used the same three wheel digests via its trusted
publisher. The public Windows installer passed the upgrade, file-lock
and uninstall checks again. The public portable ZIP reproduced AUTO
and both phase sessions exactly. The release sheet records the exact source and package
checksums. [GitHub release](https://github.com/CesarPerdomoDiaz/xpplab/releases/tag/v0.2.0) ·
[SHA-256 manifest](https://github.com/CesarPerdomoDiaz/xpplab/releases/download/v0.2.0/SHA256SUMS) ·
[PyPI](https://pypi.org/project/xpplab/0.2.0/) ·
[PyPI publication](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46274163754)

Public desktop smoke tests opened the downloaded dmg on macOS natively
and under Rosetta, the AppImage under FUSE and the unpacked Linux tarball.
All three computed 42 AUTO points on Morris–Lecar. The same run installed
the public Windows executable as a standard user and reopened a Unicode
model through the registered association. A clean PyPI install ran the
radial clock and measured its expected quarter cycle.
[Public desktop downloads check](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46274826704)

The Windows development checkout passed 21 CTest cases, 783 Python
tests and 44 exact desktop replay cases. The XPPAUT example regression
returned `{"nooutput": 10, "ok": 187}`. The packaged app ran phase and
isochron examples on Windows. A fresh standard-user profile opened a
Unicode model through the installed association, and the app produced
42 Morris–Lecar AUTO points. Explorer on Windows 11 listed XPP Lab in
**Open with**. The AppImage passed a FUSE launch on Ubuntu 22.04 and
the release workflow checked the universal DMG on Apple silicon and
under Rosetta.

Follow-up work includes
[reversible numerical source edits](https://github.com/CesarPerdomoDiaz/xpplab/pull/192),
[interpreter and CVODE benchmarks](https://github.com/CesarPerdomoDiaz/xpplab/pull/193),
[desktop phase tools](https://github.com/CesarPerdomoDiaz/xpplab/pull/194),
[authenticated staging](https://github.com/CesarPerdomoDiaz/xpplab/pull/195),
[a coupled-clock lesson](https://github.com/CesarPerdomoDiaz/xpplab/pull/196),
[a WebAssembly probe](https://github.com/CesarPerdomoDiaz/xpplab/pull/197) and
[native phase reduction](https://github.com/CesarPerdomoDiaz/xpplab/pull/198).
The browser probe and native Linux engine agreed on all 601 rows of
the seven Morris–Lecar columns. The [browser design](../design/browser.md)
sets out the Node comparison and the first worker-backed lesson. The
native phase reduction replay verifies phase-lock classification under
both signs of coupling and reproduces its CSV exactly in Python.
The revised [SBML design](https://github.com/CesarPerdomoDiaz/xpplab/pull/151)
restricts the first importer to a testable subset. Key custody,
installer recovery, graphical cycle selection and a complete editable
model builder remain open.

For graphical cycle selection, use a stable labelled AUTO point and its
model parameters to prepare a uniformly sampled one-period simulation.
The existing orbit display imports AUTO's adaptive mesh and leaves the
model parameters in place. For Morris–Lecar label 8, preparing the cycle
at the branch current with `phase_response(period=point.period,
transient=200, align=True)` gave a 720-row coupling result and the
in-phase and antiphase locks.

## Cycle II

The original `AUTO/xppstudio` checkout and Claude worktrees were preserved.
The then-untagged **0.2.0** candidate
at `b823271` aligned the desktop, Python and citation versions. It included
distribution, Windows version information, the compact layout, M7 Python
and MCP, and the gallery changes below. It uses the manual update path.
[Candidate branch](https://github.com/CesarPerdomoDiaz/xpplab/tree/codex/release-preview-0.2.0) ·
[Release dry run](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46261874244) ·
[Verified download bundle](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46261874244/artifacts/15311178220)

The release dry run passed desktop and wheel jobs for all three platforms,
plus Ubuntu 24.04, Debian 12, Fedora 41 and Arch Linux package smoke tests.
All eight downloaded package hashes matched, the notes identify 0.2.0, and
the Windows installer bytes match the TUF upgrade fixture. The publishing
job was skipped and 0.1.3 remains the public release.

The exact 0.2.0 installer and AppImage also passed the fresh Windows
standard-user shell-association and Ubuntu 22.04 FUSE checks. The release
notes generator now links dry-run packages within the extracted bundle.
Rendering the corrected preview notes against the verified assets preserved
the entire checksum manifest. Tagged rendering still uses release URLs and
the exact version for PyPI.
[0.2.0 Windows and FUSE acceptance](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46266259785) ·
[Release notes correction](https://github.com/CesarPerdomoDiaz/xpplab/pull/188)

The integrated Windows candidate passed all 20 CTest checks, including a
separate required execution of the NSIS installer check, and 783 Python
tests with one notebook runtime warning. All 42 candidate desktop replays
matched exactly. The golden result remains `{"nooutput": 10, "ok": 187}`,
and Windows reports 0.2.0 for both executable version fields.

### Distribution and updates

- **Installer and AppImage.** Distribution reached main in `81ee447`
  with the original Windows commits and the authored AppImage patches. The
  0.1.3 artifact passed installation, upgrade and removal in a fresh,
  non-admin Windows Server 2025 account with a Windows-only PATH.
  `ShellExecuteExW` opened an external Unicode model with the registered
  `.ode` handler and AUTO returned 42 points. The harness temporarily added
  screenshot arguments to the handler and restored it. The graphical
  Windows 10/11 Open with picker remains a separate check. On Ubuntu 22.04,
  the AppImage launched from a read-only FUSE mount and ran AUTO, embedded
  Help and the Python fetch. Valgrind passed on the same source and test
  inputs with zero distinct XPP Lab memory errors. Issues #103 and #104
  are closed. The original Windows PR was merged by ancestry and the
  superseded AppImage PR closed.
  [Distribution PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/173) ·
  [Valgrind results](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46257599990/job/141329779089) ·
  [Windows acceptance](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46260485587/job/141338775863) ·
  [Linux acceptance](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46260485587/job/141338776122)
- **Windows resource versions.** The change reached main in `291d069`.
  The executable resource reads the CMake project version. Windows builds
  verified 0.1.3, a distinct 9.8.7 probe and the 0.2.0 candidate.
  [Version resource PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/175)
- **Automatic updates.** The disabled helper reached main in `80a9f8e`.
  It uses Go TUF to verify role
  signatures, expiry, rollback protection, lengths and digests before
  staging an installer. A Windows test used isolated Ed25519 keys and
  local TLS to upgrade an installed 0.1.3 copy with a real 0.1.4 installer,
  then repeated the upgrade to 0.2.0 with the candidate's CI installer.
  The upgraded app opened the preserved model, and the updater reported no
  newer version after installation. Tests cover signature, TLS, stale
  metadata, downgrades, prereleases, corruption, truncation, cancellation
  and inaccessible storage. Cached root rotations are checked against
  the embedded anchor and metadata reads are bounded independently of
  signed length declarations. Staging refuses a changed installer or notes
  even when the version number is unchanged. The production helper returns
  `unconfigured` before network access, and packages do not bundle it.
  Background scheduling, preferences, desktop
  handoff, disk exhaustion, locked files and transactional installer
  recovery remain open. Stable service needs offline TUF root and targets
  custody, separate online snapshot and timestamp credentials, an HTTPS
  origin and a protected signing workflow. Authenticode and Apple Developer
  ID are separate distribution identities.
  [Updater prototype](https://github.com/CesarPerdomoDiaz/xpplab/pull/177) ·
  [Helper CI](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46266099134)
- **Installer lock preflight.** The change reached main in `5fa7eb7` and
  detects existing locks on packaged executables and DLLs before writing
  to the install folder. Real Windows deny-write locks on both executables
  and SDL3 blocked an upgrade
  while preserving installed file hashes and registry values. Releasing the
  locks allowed the upgrade. A concurrent lock acquired after preflight
  and a later copy failure still need installer recovery.
  [Installer preflight PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/185)

### Science, desktop and website

- **M7.** The design correction reached main in `0ebc93e` and the Python
  and MCP interfaces in `ec90eff`. The methods call the C engine, with
  direct API, radial-clock and lambda–omega comparisons, reproducible
  Python and CSV exports, a
  tutorial, a scientific figure and an executed notebook. The Windows branch
  ran 783 Python tests, 19 CTest cases, all 42 existing session replays and
  the goldens. The hosted Valgrind job passed with zero distinct XPP Lab
  memory errors. Native analysis reached main in `0fbee8c` with
  `prc stored`, `phase` and `isochrons`,
  phase-level and point-entry controls, plots with the stored run, CSV
  export and all 44 session replays checked. Light and dark screenshots
  are in the native worktree's `build/replay/learn_phase` and
  `build/phase-controls-proof` folders. Direct Phase Plane
  controls, graphical cycle selection and desktop phase-reduction and
  coupling workflows remain open.
  [Design PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/174) ·
  [Python and MCP PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/178) ·
  [M7 Valgrind results](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46261381039/job/141341631800) ·
  [Native analysis PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/182) ·
  [M7 issue](https://github.com/CesarPerdomoDiaz/xpplab/issues/163)
- **Desktop.** The compact layout reached main in `6b69f77`. The toolbar
  wraps and the Workspace uses full section names.
  The Phase Plane changes reached main in `9c9a0d8`. Its controls wrap, a
  Plot options popup fits narrow layouts, and nullclines differ by hue and
  stroke width, including in SVG. Both passed 19 Windows CTest cases, exact
  session replay and the XPPAUT goldens. Screenshots cover 800×600, 1024×700,
  both themes and enlarged type. The desktop worktree's `build-gui/gui-proof`
  contains `before-laptop-light.png`, `after-laptop-light.png`,
  `phase-before-dark.png` and `phase-after-dark.png`, plus a popup recording.
  [Toolbar and Workspace PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/176) ·
  [Phase Plane PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/180)
- **Website.** Page feedback reached main in `88d9295`. The searchable
  gallery reached main in `6000050` with the original contributor commit
  and all 167 prior heading and section IDs. A browser verified search,
  empty state, reset and an existing Lorenz link. Strict MkDocs generated
  21 classics and 141 upstream entries. Platform links, classroom exercises
  and reduced-motion screenshots reached main in `ee1d2af`.
  [Feedback PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/161) ·
  [Gallery PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/179) ·
  [Homepage and classroom PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/184)
- **Interactive teaching.** The radial-clock lesson reached main in
  `df3b798` and lets readers vary shear, the starting point and elapsed
  periods without installing the application. Its exact solution agreed
  with the C-backed phase calculation
  to within `4.71e-5` cycles at the two tested shears. Keyboard controls,
  the dark and light palettes and a 390-pixel viewport were exercised in
  the browser. This addition follows the original candidate.
  [Teaching demo PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/183)

### Contributor coordination

- The model-builder design covers the ten-character symbol limit,
  contiguous `0=` residuals and reversible byte-span edits that preserve
  opaque source. Live XPPAUT fixtures verified the boundary, DAE behavior
  and analytic decay and logistic solutions. The combined design reached
  main in `e795589` and preserves the original proposal commits. The first
  implementation reached main in `2b9bb79` and adds a private read-only C
  source reader. It reproduced 218 shipped files byte for byte and passed
  all eight Windows headless tests. Editable byte-span patches, the public
  API and form remain open.
  [Original proposal](https://github.com/CesarPerdomoDiaz/xpplab/pull/172) ·
  [Design follow-up](https://github.com/CesarPerdomoDiaz/xpplab/pull/181) ·
  [Source reader PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/186)
- The SBML review requests explicit conversion-factor and varying-volume
  concentration semantics. The compiled-engine review requests reproducible
  fixtures and raw stored-state comparisons. The identifiable 100-oscillator
  reference model ran in 0.650 s median over three interpreter runs. The
  compiled speedups remain unverified because the prototype, generated models
  and timing harness are absent. The superseded Figure command PR was closed.
  [SBML review](https://github.com/CesarPerdomoDiaz/xpplab/pull/151) ·
  [Benchmark review](https://github.com/CesarPerdomoDiaz/xpplab/pull/152) ·
  [Figure commands](https://github.com/CesarPerdomoDiaz/xpplab/pull/147)

### Integration sequence

Advance the candidate to integrated main and repeat the release dry run
and checksum verification before publishing the newer package inputs.
Production publishing requires explicit authorization. The updater needs
installer recovery and safe desktop handoff tests with real packages before
stable activation. Next on the scientific side are cycle selection and the
native phase-reduction workflow. The next model-builder increment should
introduce reversible scalar patches with duplicate and alias resolution.

---

## 29 November 2026

The first Codex cycle covered the inherited checkout, package distribution
and manual updates. The Windows workspace root is `AUTO/xppstudio`.
Its local `main` was at `1ba9828`, 27 commits behind the live
`origin/main` at `c59a648`. The tracked working tree was clean.
The separate Claude worktrees and their branches remain in place,
including the nested documentation worktree at `8ae080c`. Several
local branch tips predate squash merges on GitHub. Compare patches and
their tests before deciding whether they need further integration.

`codex/distribution-release` starts from the current GitHub main through
the installer proposal. It incorporates the AppImage proposal with its
original authorship. The Limit Cyclist's branches remain available for
normal maintainer review. [Distribution integration draft](https://github.com/CesarPerdomoDiaz/xpplab/pull/173)

## Changes and validation

- **Windows.** CPack stages the same desktop component for the ZIP and
  per-user NSIS installer. The installer reuses the installed path,
  rejects downgrades, offers Open with registration and a desktop
  shortcut, and removes its packaged files on uninstall. The strict
  release smoke test installs, upgrades and uninstalls, launches AUTO
  from an external path with spaces and accented characters under a
  Windows-only PATH, and checks for preserved user data. The test
  passed locally and on the hosted Windows runner. A local installer
  fixture labelled 0.1.2 also upgraded to 0.1.3 in the same folder and
  was rejected when run again. A clean Windows VM and Explorer's
  Open with UI still need manual acceptance testing.
  [Windows integration commit](https://github.com/CesarPerdomoDiaz/xpplab/commit/6e90ac3)
- **Linux.** The release workflow builds the AppImage beside the
  tarball and tests the extracted payload across distributions. Tool
  and runtime downloads are versioned and verified by SHA-256. The
  first dry run exposed a missing desktop-file validator. With it
  installed, the release job built and ran the AppImage, and the
  downloaded artifact passed its launch smoke test on Ubuntu 24.04,
  Debian 12, Fedora 41 and Arch Linux. The runner used extraction mode.
  [AppImage integration commit](https://github.com/CesarPerdomoDiaz/xpplab/commit/929415c) ·
  [Validator fix](https://github.com/CesarPerdomoDiaz/xpplab/commit/c27424a) ·
  [Linux package and distribution tests](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46257097785)
- **Release preparation.** A dry run stages packages, notes and checksums
  without publishing. Stable tags must match CMake and Python versions
  and the release's section in `docs/whats-new.md`. The publish job runs
  for a tag push. Start a dry run with `gh workflow run release.yml --ref BRANCH`.
  Check the resulting `release-assets` artifact and all platform jobs.
  The wheel job uncovered README example tests that imported from the
  checkout even when run against a wheel. Both examples now pass with
  the locally built Windows wheel and its packaged engine.
  [Wheel test fix](https://github.com/CesarPerdomoDiaz/xpplab/commit/34e9227) ·
  [Combined dry run](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46257600604)

  The combined dry run passed for all three desktop platforms and
  all three wheels, and skipped publication. Its release sheet and
  eight package hashes were verified after downloading the bundle.
  The universal DMG launched on Apple silicon and under Rosetta.
  [Release assets](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46257600604/artifacts/15308708772)
- **Manual updates.** Help > Check for updates shows the installed
  version and the same release history as the website. The stable link
  opens in the browser when selected. The GUI page was inspected on
  Windows in light and dark mode at 1000×700 and 1600×1000 pixels. The
  Help search field now fits the narrow panel. The Help, palette and
  documentation tests passed.
  [Manual updates commit](https://github.com/CesarPerdomoDiaz/xpplab/commit/3dadef2) ·
  [Desktop update design](../design/updates.md)

The inherited Windows checkout passed 18 CTest cases and 441 Python
cases, with 10 skips. The distribution baseline passed 20 CTest cases
including the installer, and all 770 Python tests with the desktop app
and optional dependencies. Both baselines returned
`{"nooutput": 10, "ok": 187}` and reproduced the session replay exports
exactly. The site passed strict MkDocs after regenerating its 21 classic
and 141 XPPAUT gallery entries. The published v0.1.3 ZIP was also tested
against its published checksum and ran the Morris–Lecar AUTO example
from an external Unicode path. The Windows runs use MSYS2 UCRT64 and a
CPython 3.12 test environment.

At this checkpoint the source CI checks for Windows, Linux, macOS,
the Linux desktop app and AddressSanitizer had passed on the
distribution code. The longer Valgrind jobs were still running.

## Maintainer pull requests

The live PRs were compared with `c59a648`. The packaging PRs' source CI
was green. The Windows job skipped its installer test without NSIS, and
the AppImage job had no packaged artifact test. The table records review
of the original PRs before the integration changes above.

| PR | Review outcome |
| --- | --- |
| [#166 Windows installer](https://github.com/CesarPerdomoDiaz/xpplab/pull/166) | Its core NSIS implementation was reused. On upgrades the proposal could leave the old custom installation stranded, and uninstall could delete a user's files under `python`. The integration branch fixes those cases and adds release CI coverage. |
| [#170 AppImage](https://github.com/CesarPerdomoDiaz/xpplab/pull/170) | Its AppDir layout and desktop files were reused. The integration pins the separate AppImage runtime and adds actual build and launch tests. |
| [#172 Model builder](https://github.com/CesarPerdomoDiaz/xpplab/pull/172) | Revise before implementation. The parser truncates symbols at ten characters, versus the proposed 32. Define what happens to references in opaque source and how algebraic declarations and reversible edits work. |
| [#152 Compiled engine](https://github.com/CesarPerdomoDiaz/xpplab/pull/152) | Reproduce measurements with committed fixtures. `BANDUP` and `BANDLO` already select CVODE's banded solver. Compare raw stored states as well as formatted golden output for a future compiler. |
| [#151 SBML and NeuroML](https://github.com/CesarPerdomoDiaz/xpplab/pull/151) | Revise the SBML scope to specify conversion factors and concentration assignments in changing compartments, or explicitly refuse them. Base the conformance target on supported cases. |
| [#160 Gallery cards](https://github.com/CesarPerdomoDiaz/xpplab/pull/160) | Preserve existing anchors before merging. Rendering the PR's card headings changes all 21 classic anchors and duplicates IDs for several upstream conflicted copies. |
| [#161 Documentation feedback](https://github.com/CesarPerdomoDiaz/xpplab/pull/161) | Ready for maintainer review. Independently rendered and decoded the links for home and reference pages, including Unicode and URL punctuation. |
| [#147 Figure commands](https://github.com/CesarPerdomoDiaz/xpplab/pull/147) | Superseded. The current figure reference covers all six commands and the PR diff against main is empty. |

The design proposals share one MkDocs navigation location and may need
conflict resolution when integrated. The Limit Cyclist works on
maintainer-approved issues and leaves merges to the maintainer. Check
the [maintainer agent log](https://github.com/CesarPerdomoDiaz/xpplab/issues/2)
for ownership before taking another task.

## Next work

1. Verify a normal FUSE launch on a Linux desktop and the installer in
   a clean Windows account, including choosing XPP Lab in Open with.
2. Establish private update key custody, a Windows signing identity and
   an Apple Developer ID before enabling unattended updates. Plan
   installer recovery, version channels and controlled update fixtures.
3. At smaller window sizes, the toolbar clips controls and the
   Workspace tabs abbreviate their labels. Check those controls and
   phase-plane color distinguishability in a desktop usability pass.
4. For M7, the design and roadmap correction is ready for review.
   All 93 analytical and numerical tests for asymptotic phase,
   planar isochrons and phase reduction passed on Windows. Next are
   the public Python methods in [#163](https://github.com/CesarPerdomoDiaz/xpplab/issues/163).
   [M7 documentation PR](https://github.com/CesarPerdomoDiaz/xpplab/pull/174)
