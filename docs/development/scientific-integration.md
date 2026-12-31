# Scientific integration for 0.4.0 and later

This is a development and validation record. Keep the C engine as the production
default. Leave [the frozen candidate](https://github.com/CesarPerdomoDiaz/xpplab/pull/343),
published packages and deployment unchanged.

## Starting revision

The 15 December 2026 inspection found [#357](https://github.com/CesarPerdomoDiaz/xpplab/pull/357)
open and mergeable. Its head `fb3e665f532d18ca98d3491e51a2dec3ef232975`
contains 72 commits beyond main `27cc3a89a09fef91790b1f419d1acbee2477e6bb`.
Git ancestry confirms #346, #352, #353, #354, #355 and #356. These contain
the existing spruce budworm, bilingual lessons, two-axis Range, scalar
localization and Rust Cycle V work. Preserve their history. All nine pull
request workflows succeeded at that head. The manual Miri job was skipped.
The [earlier measurements](handover.md) are baseline evidence only.

## Acceptance matrix

The entries below define the gates for this iteration. A measurement is
pending until a dated result identifies its source. Distinguish a missing
capability, an unrun test, a dependency skip and an infrastructure failure.
A successful CI workflow can include skipped cases.

| Area | Acceptance test | Starting gap |
| --- | --- | --- |
| 1. Numerical reliability | Keep all 187 XPPAUT trajectories and ten expected empty results. Check analytical equilibria, complex eigenvalues, time integration and failed or partial output independently. | A missing spectrum can still appear as a stability decision in a client. |
| 2. Bifurcations | Follow both directions through a branch point. Match each endpoint to the native stopping condition, including MX. Test a periodic restart after a change of mesh against independent orbits and reject incompatible checkpoints. | API 31 reports one reason for all branches. Rust stores full nodes in memory at a fixed count. |
| 3. Computational experiments | Run, interrupt, reopen and resume the same two-axis study. Compare against a fresh run, retain failed, unresolved and unrun cells, and refuse mismatched inputs. | No interruption checkpoint for Python grids. |
| 4. Desktop | Inspect a saved grid and AUTO endpoint from the app. Preserve coordinates and missing values through data export and Python replay. Exercise the enlarged desktop on hosted Windows and Linux. | Desktop Range and archived Python grids have different representations. |
| 5. Python and MCP | Replay a multi-branch investigation and a partially completed grid from the generated scripts. Check the transport and full-precision values. | MCP estimates endpoint causes from coordinates and drops all but two. |
| 6. Browser and education | Open the continuation lab in English and Spanish, select points by keyboard, exercise diagnostics, restore a saved experiment and check exports in Chrome and Firefox. Derive and verify the Wilson–Cowan Hopf example from [#348](https://github.com/CesarPerdomoDiaz/xpplab/issues/348). | The continuation controls are English only. The video catalogue must use verified published recordings. |
| 7. Experimental Rust | Run the pinned workspace, both restart transports, C worker and cross-backend checks. Report refinement, cost and stability evidence without changing defaults. | The effect of fixed-count mesh redistribution depends on the system. |
| 8. Interoperability | Validate supported amounts, concentrations and units, guard ambiguous imports and retain the independent SBML and NeuroML comparisons. | Restricted model profiles require explicit diagnostics. |
| 9. Engineering | Build from a path with spaces. Check native tests, docs, notebooks, replay, memory tools, installed artifacts and recovery on the integration revision. | Previous platform jobs omit different optional tests. |

## Development log

### 15 December 2026

- Verified the remote main and integration refs, restored missing local Git
  history for stock comparisons and checked the open issues and branches.
  The original contributor branches remain intact. The weekly dependency
  review, intermittent uninstall report and upstream version comparison
  are separate from adoption or release decisions.
- Started the integration branch from #357. Isolated the periodic mesh,
  browser and computational study work. Use the original reference corpus,
  hosted desktop sessions and isolated test environments.
- Opened [draft #359](https://github.com/CesarPerdomoDiaz/xpplab/pull/359).
  API 32 adds per-point AUTO stops and stability availability without changing
  the older point structure. Branch endpoints now survive save and reopen.
  The original ABI 31 wheel still opens with explicit unknowns. Run the
  [continuation reference](../manual/auto.md) and check every branch,
  including a failed correction.
- The [first hosted run at 9e44a5f](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/49662035918)
  passed the native Windows, macOS and Linux jobs, ASan and four Valgrind
  partitions. Separate Python runs skipped 69, 47 and 48 cases respectively.
  The [Rust run](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/49662035938)
  identified a formatting failure and an omitted browser module. Commits
  `a394085` and `5727ed3` address those two failures. Require a new run.
- Integrated the resizable mesh and full-node periodic checkpoint, the
  crash-recoverable parameter grid with optional isolated workers, the
  [desktop archive reader](../reference/study.md), bilingual continuation
  and stricter import handling. The grid viewer verifies an archive digest
  on replay. A moved or changed input cannot silently produce a different
  table. Desktop help now recompiles only edited pages.
- A scalar `ymp` run previously returned success and 101 copies of its initial
  value despite a unit derivative. With `b631342` it returns exit 3 and the
  initial row. The old two-variable Morris–Lecar bound still occurs at 7.55
  with 151 rows in the legacy driver. The API checks the equation structure
  before stepping. The Windows check still reports 187 identical trajectories
  and 10 expected no-output cases. No reference file changed.
- Replayed 28 classic and 141 upstream gallery notebooks against a fixed copy
  of the DLL. Reproduced 90 reference summaries and 13 desktop or session
  outcomes. In local headless Chrome and Firefox, both languages reproduced
  both Wilson–Cowan drive settings. Each 6,401-row table agreed with native
  C within `6e-8` in both rates, with equal time coordinates.
- Added a combined virtual-display job that fails if the native or Python
  result file contains skipped tests. The hosted Windows build now selects
  the interpreter with its installed scientific dependencies and builds a
  test installer before CTest. The Linux native oracle remains the unmodified
  XPPAUT source built on the runner. These checks await integrated results.

### 16 December 2026 · first combined desktop investigation

- At `eaf1479`, the [Linux combined run](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/49668214147)
  executed 31 native tests and 1,695 Python tests without skips. The
  unmodified XPPAUT comparison, every session replay and opening 153 models
  completed. Full desktop parity failed on the Volterra case. The supplied
  model crosses its bound at 8.35 and retains 167 samples through 8.30.
  Test that exact diagnostic and prefix. Independently test a complete
  129-row integral equation against the hyperbolic cosine.
- [Windows](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/49668214055)
  passed 31 of 33 native tests. Corrected how the test locates a virtual
  environment interpreter and passes an NSIS path under MSYS2. The
  [isolated installer recovery test](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/49668390366)
  and the [Miri and C memory checks](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/49668433459)
  passed at this revision.
- The [SBML checkout](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/49668213967)
  used LF where the archived XML used CRLF. Verified the exact Git blobs
  and all 292 generated model hashes before accepting that sole conversion.
  Preserve the observed raw digest and reject other byte changes. Fixed
  missing assets in the [Rust comparison](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/49668213959)
  and the [browser reference](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/49668214032).
  Each hosted failure needs another run.
- Added fixed-horizon uncertainty and explicit seed replay checks, including
  the spare normal draw, partial results and independent WebAssembly streams.
  Combined the recoverable grid, equilibrium basin, sensitivity and
  identifiability workflows. On Windows, 149 tests of the combined MCP
  session, calibration and double-zero calculation passed with three
  warnings about retained trajectories.
- The [Wilson–Cowan investigation](../reference/auto-doublezero.md)
  uncovered missing precision controls in the desktop command. Validating
  the complete group before applying settings prevents a malformed later
  assignment from changing the first. The batch investigation and Python
  replay gave equal numeric values for all 204 diagram rows. A separate
  local calculation gave drive −0.827253522757 and bias −0.799085045583.
  The original endpoint retained its step limit. A completed branch and
  numerical evidence for a double zero are separate observations.
- Both headless browsers matched the native output across 47,770 samples
  per browser for nine additional documented teaching grids and the
  Wilson–Cowan download. The importer identifies omitted display hints
  and continues to reject unsupported model settings.
- Rechecked the [independent Wilson–Cowan investigation](https://github.com/CesarPerdomoDiaz/xpplab/tree/codex/xpp-scientific-integration/examples/studies/wilson-cowan).
  At 60 mesh intervals the transverse multiplier differed from the
  divergence integral by 1.81e-11. The peak errors did not improve
  monotonically. Require separate checks for period, stability and extrema.
  The Linux combined workflow now also verifies the experimental planar
  Rust diagnostics against 342 independently closed prism orbits and
  stiff controls. The 27 local non-interactive native checks succeeded,
  including the original trajectories. The 49 focused Python tests and
  four desktop command and documentation checks passed after adding the
  regularity threshold to the estimate.

### 16 December 2026 · archive comparisons and independent validation

- At `c962fd3`, all 33 [Windows native checks](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/49674274331)
  passed, including installation and creation of a Python environment.
  The combined Linux run reached 1,936 passing tests, one failed command
  index lookup and no skips. Registered the new command. Windows also
  exposed mixed separators in directory comparisons and a missing SciPy
  dependency for the published calibration examples. Check exact directory
  entries and install SciPy in the scientific and memory test jobs.
- A [browser download](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/49674274212)
  timed out at the language change. A local stress run reproduced all
  228 downloads without the failure. Isolate each language in a separate
  context. Keep the existing timeout and capture event, file and click
  evidence on failure. A successful local rerun cannot identify the
  original cause.
- The desktop viewer now opens finite-time basin evidence and compares
  two grids or basin studies. Batch replay reproduced a 153-cell basin
  table, a comparison with an unfinished stage, grid status changes and
  the original table after returning from the comparison. Changing
  either record blocked replay even with Python assertions disabled.
  The 13 unresolved cells in the curved example remain unresolved.
- The paired load experiment distinguishes algebraic rank from useful
  information. With a 1.2 N calibrated load, 24 noise draws placed the
  inferred 1.25 kg mass between 1.24941 and 1.25082 kg. At 1.2 mN the
  derivative matrix retained rank three, yet the estimates spanned
  roughly 0.88 to 2.10 kg. See the saved study for design and units.
- Sampled periodic starts now retain their phase knots. On twelve test
  orbits, the independent DOP853 and Radau reference periods differed by
  at most 3.1e-12. One 64-node orbit passed a local defect test despite a
  nodal discrepancy of 0.0664. Keep independent and refined solutions in
  the acceptance test. The complete Linux job now runs each scientific,
  replay and parity step after a successful build, even if an earlier
  test failed. The earlier failure still fails the job.

### 16 December 2026 · stability checks and mesh accuracy

- At [8f41a68](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/49677724295),
  Linux passed all 31 combined CTest cases, the 197 stock XPPAUT comparisons,
  1,975 Python tests without skips, desktop session replay, 45 parity cases
  and all 153 example opens. Eight examples refused to load and none crashed.
  These numbers describe that revision. The overall workflow **failed**.
- The Wilson–Cowan periodic study missed three accuracy targets on Linux.
  At NTST 15, NCOL 4 with mesh adaptation, the neutral multiplier error
  was 1.10e−7, the transverse error was 2.33e−7 and the sampled extrema
  missed by 1.54e−4. Keep each original measurement and report misses.
  Recompute at all four interval counts using a uniform phase grid and
  NCOL 7. Require the same limits, the same branch length, nearby drive
  and an improvement for every missed target. The refined calculation
  passed locally. A finer mesh need not improve a sampled maximum.
- The engine now checks equilibrium residuals, scaled Newton corrections,
  conditioning and spectra at several difference scales. The check is
  separate from the original XPPAUT point. At onset the Wilson–Cowan
  spectrum changed from a small positive real part to within 4e−15 of
  zero. Stability remains unresolved there. The Hindmarsh–Rose slow
  pair illustrates a different case. Its type is uncertain but it
  clears the stability boundary. The original measurements and cluster
  warning remain available. All 314 focused checks passed locally.
- Integrated signed experimental equilibrium switches, transverse
  projection checks and the ordered sweep study. A positive sweep on
  a moving parent failed to switch in C even after two step refinements.
  Preserve the MX and compare the opposite direction. A change of sign
  in one spectral component alone does not establish a new branch.
- The saved-study map now opens in the plot area and accepts keyboard
  navigation. Parameter planes and continuous AUTO traversals have
  separate Python selectors. A parameter change or a gap in the
  original rows breaks the line. The MCP summary exposes the original
  row range and the number of unclassified points on each traversal.
  The Windows build passed 27 non-interactive checks. The hosted
  enlarged-display tests remain to be run.

### 29 December 2026 · resumed integration

- Checked main, #357 and development draft [#359](https://github.com/CesarPerdomoDiaz/xpplab/pull/359)
  after the interruption. The remote baselines had not changed. Preserved
  the pending work in all three development checkouts.
- [CI on 8f41a68](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/49677724128)
  passed the platform and AddressSanitizer jobs. Three Valgrind partitions
  passed. The fourth [reported zero XPP Lab memory errors](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/49677724128/job/153018625039)
  but failed its overflow test. The difference between two opposite values
  of magnitude 1e308 overflowed without a NumPy exception. Inspect each
  computed difference for finiteness. All five focused tests passed
  locally, including an explicit simulation of missing exception flags.
- An experiment with ten parameters exposed incorrect relabelling of saved
  continuation values when the active set changed. Reject changes to an
  occupied slot while a diagram exists. Validate both names before
  committing either change. Existing active parameters can still be
  switched. Tested the original data after refusal and after saving,
  resetting and reopening. The 54 AUTO checks and four native checks
  passed, including the 421-sample Wilson–Cowan periodic export.

### 29 December 2026 · cross-client checks and recovery

- The [combined run on e3d0703](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52536988494)
  passed the native suite, 187 trajectory comparisons, ten expected empty
  cases and all 45 desktop parity checks. The higher-order Wilson–Cowan
  mesh test passed. The original adaptive mesh missed at least one target
  at 15, 30 and 60 intervals. Retain those misses in the report.
- Five Python checks failed out of 2,187. The kite's stop condition was
  disabling checks even far from the surface. The native checker now
  distinguishes a pure stop from a reset, and requires a neighbourhood
  clear of the stopping surface. The ecology example has a repeated
  positive eigenvalue. Its sign is clear but the numerical node or focus
  distinction is unreliable. The conservative pendulum is linearly
  neutral. Both language versions and the MATLAB guide now explain the
  evidence. The [platform runs](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52536988450)
  include two failing Valgrind partitions with the same tests.
- The periodic desktop replay had tried to detect an edit of NTST to
  the value the model already used. Exercise an actual 30 to 60 change
  and check both edits and all 421 orbit samples. The
  [Rust qualification](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52536988602)
  exposed a fixture without explicit time settings. Use a one-unit
  interval with 128 RK4 steps and require all 129 rows of the known
  parent solution.
- Added a traversal selector and `auto view ROW [only]`. Keep row
  selection separate from a restart label, and use the recorded axes in
  the plot, figure and exported Python. Preserve the original CSV and
  provide `auto-evidence` for row, traversal, stability and stop metadata.
  Replayed both opposite arms, a mixed-axis example and the two-parameter
  Wilson–Cowan trace with the Windows batch client.
- In the [Linux 200% capture](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52536988450)
  the time-series data occupied about 120 pixels vertically at 1024 × 768.
  Fit the default layout to the available text widths, keep saved layouts
  intact, and measure visible plot interiors directly on Windows and Linux.
- Verified positive and negative period-doubling controls against physical
  section returns, analytic solutions and C AUTO. The 64-interval
  collocation waveform missed the 5e-8 node target by about a factor of
  20 even when separation passed. A fresh multiple-shooting calculation
  at the same parameters brought the largest error below 8.5e-9. See the
  [independent switch study](https://github.com/CesarPerdomoDiaz/xpplab/blob/codex/xpp-scientific-integration/rust/qualification/verify-doubling.md).
- Integrated interrupted multistart calibration, signed validation errors,
  passive comparisons and a measured relaxation experiment. A new
  importer driver verifies the individual held-out observations and
  source digests as well as model counts. The acceptance run now needs
  to repeat these checks with one build.

### 29 December 2026 · Integrated checks and a second pass through the workflows

- [Combined run on 281eedf](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52546545302)
  passed all 31 native tests and 2,292 Python tests with zero skips, exact
  desktop session replay, 45 parity cases and the complete 153-model
  application inventory. It retained 187 matching XPPAUT trajectories and
  10 expected no-output cases. Both independent Wilson–Cowan studies and
  the two period-doubling controls passed.
- [Browser and documentation evidence](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52546545176)
  on that revision includes 169 reproduced gallery notebooks, 23 subject
  notebooks, 92 reference summaries, 13 desktop outcomes and both
  languages in Chrome and Firefox. The parameter maps agreed with native
  calculations in 140 cells. The [Windows instrumented event comparison](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52546545405)
  rejected the new input file hash. Reviewed the change and added two
  independent requirements for the complete file and the exact historic
  evaluator with only the new stop-condition query removed.
- The [Linux 35-cell timings](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52546545302)
  gave serial/two-worker median seconds of 0.033/0.226, 3.227/1.893 and
  12.776/6.891 for 512, 524,288 and 2,097,152 steps respectively. All
  1,260 observations agreed. Two-worker initialization took 0.152 s at
  the median. Compare the [separate Windows measurements](https://github.com/CesarPerdomoDiaz/xpplab/blob/b55c17fed89893be6096a97f873ef23da2270f46/examples/studies/recoverable-grid/README.md)
  before choosing worker counts.
- Added the checked Range in API 34 with isolated numerical evidence per
  row, preserving the original Newton sequence and columns. The
  Morris–Lecar trace changes at about 0.2624534452 and 0.4568391781 stayed
  unresolved on both visits. The nearby signs matched the analytical
  Jacobian. A harvest model retained uncertain Newton candidates just
  beyond the fold and recovered after three failed searches. A second
  review found `eq_flags`, `stable`, `re1` and other legal names could
  displace a column. Keep user names and qualify conflicting computed
  labels. Include late cluster warnings even when signs are conclusive.
- The [equilibrium search example](https://github.com/CesarPerdomoDiaz/xpplab/blob/b55c17fed89893be6096a97f873ef23da2270f46/examples/studies/equilibrium-search/README.md)
  compares Newton outcomes with independent physical trajectories.
  Across 64 off-axis starts the Newton solution was the physical sink 16
  times, a different sink 20 times and a non-sink 28 times. All 243
  physical dwell comparisons matched, including 17 invariant-axis cases
  at each horizon. The six-study Windows reproduction passed on the
  updated C engine. Automatic checks verify the archive hashes.
- On Windows, each rejected source left one more input stream open.
  After the parser cleanup, twelve failed loads held the handle count at
  181 and allowed immediate file removal. The editor now checks a draft
  separately before saving. A bad expression at line 4 preserved the
  original bytes, live parameter and all 201 trajectory rows through
  Check, Save, Save As and Undo. The focused run passed 526 Python tests
  with 24 desktop examples deferred to the hosted display.
- Retained C and the existing Rust stack evaluator as defaults. The
  [opt-in Rust measurements](https://github.com/CesarPerdomoDiaz/xpplab/blob/b55c17fed89893be6096a97f873ef23da2270f46/rust/bench/checked.md) include all
  106 eligible original sources and Goodwin. The 1,000-state advection
  instruction and output storage fell from 80,032 to 16,008 bytes. The
  loaded 64-state reaction–diffusion case was slower. Validate both the
  paired timings and a same-binary control on a second platform.
- With API 34 and the new native Rust library the offline import
  qualification again checked 41,415 SBML observations, 27 jLEMS runs,
  79 spikes and 160,016 Rust/C NeuroML entries. Repeat after final
  integration. No hosting or release changes are part of these checks.

### 29 December 2026 · Restart, editor and integration checks

- [Integration at 46dc0ac](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52556514035)
  matched the 197 stock outcomes. All 2,383 Python cases ran without
  skips. The desktop script replays, 45 parity cases (153 example opens),
  six computational investigations and independent periodic studies ran.
  Native CTest failed two cases. The new builder subsection occupied a
  required heading level. A Linux device write now stopped before the
  expected diagnostic. [Windows and macOS](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52556514360)
  confirmed the heading problem. Nest the subsection, refuse devices
  explicitly, and also exercise a real buffered write to a full device
  in a separate Linux test. The next revision must pass these gates.
- [Browser acceptance](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52556514142)
  and [the corrected Rust observer](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52556514057)
  passed. The Linux timing job in the integration run measured a 1.317
  paired median ratio on advection derivatives and 1.158 on trajectories
  (20 of 20 faster for both). Parsing took longer, with a ratio of 0.953.
  The corresponding same-binary ratios were 1.001, 1.001 and 1.002.
  The native library result for the 64-state reaction–diffusion case was
  1.007 here. Its Windows slowdown remains relevant.
- The Wilson–Cowan endpoint with AUTO type 39 was offered the wrong
  problem in the interface. Use the curve flag and both digits, with
  labelled, supported restarts through API 35. The desktop bridge loaded
  actual libraries 31 through 35. On a local Windows build four curve
  families passed from a regular label, an endpoint and a reopened file.
  On the neural model, 12 new rows satisfied the independent equations
  to within 1.6e-9. A first-point curve flag inherited from a previous
  run split the original diagram on reload. Restoring that row from
  disk preserves all 80 earlier rows and the 12 additional points.
- The opt-in shooting path now verifies an entire saved prefix and its
  stability and tangent before extending it. An unrepresentable step
  can no longer produce repeated points under a completed status.
  On an independent radial control the 64 to 8 interval coarsening
  withheld stability and the return to 64 recovered it.
- Replayed three revisions of the same logistic file, even after an
  unrelated model replaced it. All 1,206 exported numbers agreed. The
  Windows test also found and corrected ANSI bytes in relative paths
  in UTF-8 scripts. Only the main source is embedded. Keep the original
  includes and tables available. An unvalidated draft can be written to
  another file, with the live model and its input protected.
- Further review reproduced two unresolved issues on the earlier
  build. Equal variable names hid different model equations in saved
  diagrams. An unstable root between two sinks separated by only 2e-8
  also appeared stable under all the original finite differences.
  Test the corrections on the combined revision.

### 29 December 2026, tests of restart identity and spectrum coverage

- The final memory job on [46dc0ac](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52556514360)
  also passed. All four partitions checked the engine. Wall times ranged
  from 25 to 66 minutes despite similar test counts. The FitzHugh–Nagumo
  phase experiment alone took 820 seconds on the same runner as AUTO.
  Account for the measured cost when assigning whole modules. A local
  collection audit placed all 2,402 selected tests in exactly one of
  four groups and kept every module intact. The Windows and macOS documentation failures and Linux device-write failure
  on that revision still need a clean hosted run on the corrections.
- On the Windows API 35 build, the per-direction derivative of the
  compiled equations vetoed the false sign for the tightly spaced roots.
  In the isolated development comparison, 142 of 448 coupled cases had
  incorrect resolved signs before the change. The new check removed
  those signs and also withheld 41 previously correct ones. The raw
  sweep values stayed byte-identical. On the integrated build 112
  equilibrium and range checks passed. The independent XPPAUT comparison
  retained 187 matching trajectories and ten expected empty results.
- New diagrams record the source and restart fingerprints, axis order,
  problem type, collocation order and tolerances. Staged writes protect
  the previous file. A missing restart file, a read-only destination, an
  inaccessible work directory, a changed included equation and a long
  scratch path all produced recoverable failures. A repeated save no
  longer appends a copy of the last restart line. Legacy files can lack
  model and parameter evidence. External table contents remain outside
  the source check.
- Changing the tenth parameter after computing a branch gave a residual
  of 1 on restart. The first proposed check also blocked legitimate new
  starts with a different value. Store the extra parameters for each
  run. Keep AUTO's internal variable 12 separate from the model axes
  during a periodic fold start. The combined continuation selection
  passed 186 tests, with one intentional bound warning. The independent
  desktop batch and Python session agreed on 42 rows for two starts
  and two restarts, and on 92 rows for the reopened neural Hopf curve.
- The [constant-delay study](../python/analysis.md#can-two-negative-roots-hide-an-unstable-pair)
  found nine of 15 controls with two well-resolved negative roots but
  no native positive candidate despite the fast unstable pair. This
  occurred even at 40 intervals. The separate argument-principle check
  counted two unstable modes on 14 controls, using up to 423 sampled
  frequencies. It withheld the count under extreme nonnormal coupling.
  All seven study programs passed on the local C engine. Twenty focused
  checks passed, including a real MCP client, coverage, CSV and replay.
  No zero count certifies stability.
- The first 13 Spanish learner notebooks retain all 64 executable cells
  of the English originals. All 14 figure pairs agreed pixel for pixel in
  the isolated browser worktree. The ongoing translation review includes
  the remaining subject pages. No recording was added.

### 2026-12-29 · Preserving trajectories, testing individual modes

- All 11 pull request workflows completed successfully at
  [c81b769](https://github.com/CesarPerdomoDiaz/xpplab/commit/c81b769cfe89510637d05f2808d0f68ff739a01a).
  [Combined validation](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52570031454)
  recorded 2,500 Python passes without skips, 23 warnings, 187 matching
  trajectories and ten expected empty results. Every scripted desktop
  session reproduced, and all 45 parity cases passed, including the 153
  upstream models. [Platform tests](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52570030776)
  covered Windows, Linux, macOS, ASan and four Valgrind partitions.
  The automatic workflow omits the optional Miri job. Repeat it by
  explicit dispatch on the final revision. On Windows the pinned
  importer check reproduced 41,415 SBML observations and 27 jLEMS runs.
- The next build rejects partial AUTO restart records and altered
  diagram coordinates, and preserves earlier data on a failed orbit
  import. Twelve restart files from six local engines loaded. A
  one-slot trajectory previously ended at the initial condition with a
  successful status. Growth now keeps all 33 samples of the unit-time
  control and lowering a limit retains stored results. Engine APIs 31
  through 36 loaded with the new client.
- API 36 can address numerical controls separately from same-named
  model parameters and states. Selecting a cycle used to change a
  coefficient named NOUT. With seven simultaneous name collisions,
  preparation preserved the coefficients and returned 401 samples
  over a period of π. Parameter maps and ordered paths record override
  order. Recovery exercises include a real interrupted optimization.
- The [Floquet investigation](floquet-screen.md) exposed 18 wrong
  resolved signs in 81 stressed samples on a preliminary phase and
  gap check. Seventeen of those wrong signs also passed a determinant
  check at 10⁻⁸. After independent integration and individual mode
  matching, 33 signs agreed with the analytical predictions and 48
  were withheld. No resolved sign was wrong in that set. A separate
  390-row comparison preserved the raw numerical summaries. The
  desktop, Python, MCP and bilingual web lesson distinguish the signed
  output from the evaluated evidence.
- All ten archived scientific investigations completed on Windows.
  All 29 local non-graphical CTests passed, including the original
  regression suite. The strict documentation build passed. Graphical
  validation and the rest of the platform matrix run on hosted systems.
  The Spanish learner collection now has 25 paired pages and 35 paired
  notebook downloads. Their 223 executable cells are shared. Some
  generated figure labels remain in English.
- The four-state control revealed that AUTO missed 20 of 42
  simple Hopf crossings over three step sizes. The stability sign of
  the entire equilibrium can remain unstable across a genuine crossing.
  Preserve the measured eigenvalues and distinguish a candidate interval
  from an actual AUTO label when evaluating this case.

### 2026-12-29 · Measured cycles and oscillatory crossings

- The [integrated workflow at a81d4b9](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52586171774)
  passed all 33 native cases in the combined job, 197 original
  comparisons, all desktop replays, 45 parity cases and ten archived
  investigations. Of the 153 shipped example imports 145 loaded, eight
  were refused and none crashed. The Python suite had one failure,
  2,588 passes, zero skips and 23 warnings. The [platform runs](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52586171819)
  showed the same legacy-delay failure on Windows, Linux, macOS and
  Valgrind part four. The other three partitions, ASan and the enlarged
  Linux desktop passed. Nine separate workflows passed, including
  [Rust](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52586171766)
  and the [browser](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52586171780).
  The optional Miri job still needs a separate run.
- The legacy test had hidden the history option through the old
  general getter while leaving the API 36 solver getter active. Exercise
  both old and current dispatch paths and retain the original warning
  and trajectory checks. Build ten real pinned libraries for the C
  loader and Python client. Two API 28 commits distinguish a capability
  change within the same ABI. On Windows seven builds refused incomplete
  delay history. Three warned and restarted. All ten recovered the
  expected uninterrupted history.
- API 37 checks the clock, excursions and scaled closure of a fresh
  [cycle guess](../reference/auto-cycle.md) before handing it to AUTO.
  With van der Pol, 513 samples gave a 6.6632962-unit trial. For nine
  corrected points at each of 16, 32 and 64 intervals, independent
  full-period return gaps decreased from 2.01 × 10⁻⁶ to 4.51 × 10⁻¹¹
  or less. The finest period and transverse multiplier discrepancies
  were below 3.74 × 10⁻¹¹ and 2.18 × 10⁻¹². The EN and ES browser
  trials also ran in Chrome and Firefox. Six exported batch sessions
  reproduced the row diagnostics and the 65, 129 and 257 orbit samples
  within 3.73 × 10⁻⁹. An input may still span several turns.
- Fixed high-resolution AUTO restart records, cross-platform line
  endings and five-digit branches. The 2,500-interval, four-point
  collocation case returned 10,001 samples after coarsening and
  refinement. The largest error in squared radius was 3.09 × 10⁻⁸.
  A short record or ambiguous header cannot replace the active diagram.
- The [oscillatory crossing check](../reference/auto-crossing.md)
  reads measured sign changes independently of the AUTO labels.
  On the four-state control, all 1,020 original spectra and the raw
  labels were preserved in 45 runs. Of 42 simple crossings, AUTO missed
  20 labels. The new check resolved 36, including 14 without an HB.
  Six simple cases and three with a neutral companion remained
  unresolved. All 45 saved diagrams reproduced their checks. No
  estimate is inserted into a branch or used as a restart.
- Testing exposed a false positive with two agreeing coarse
  slopes for `a*tanh(a/d)^2` at `d=1e-5`, a reversed slope for
  `a*(1-2*exp(-a*a/(d*d)))`, an exchange of modes within one step
  and an intervening excursion to another root. Add mixed equation
  derivatives along the moving equilibrium, inspect 31 interior
  locations and halve parameter offsets down to the spectral band.
  These counterexamples are now withheld. For the 36 resolved controls
  the two measured slopes differed from 1 by at most 1.8 × 10⁻¹² over
  6 to 16 spacings. Finite probes cannot guarantee global branch
  identity. On Wilson–Cowan the observed slope was 0.886363634882,
  compared with 39/44. Both that 44-row run and the 17-row unlabelled
  example reproduced their full CSV exports in desktop batch replay.

- A branch switch with a Newton iteration alternating between zero
  and one exposed an unbounded loop. Correct the counter and release the
  workspace on each successful return. A second loop retried failed
  one- or two-iteration corrections at the same maximum step. Limit a
  retry to a finite, strictly smaller magnitude. On the exact parabola
  a = x² the two directions now stop with MX at the specified minimum
  or converge at a smaller step when allowed. On x′ = −x the same six
  successive parameter values in each direction agreed exactly between
  the archived API 36 engine and the corrected build for ITNW 1, 2 and 8.
- The combined Windows Python selection passed 692 cases with nine
  expected warnings. The 24 desktop examples skipped locally require
  the hosted display. The subsequent 78 AUTO, restart and crossing
  cases passed with the expected ALPHA_DEG bound warning. The 187
  original trajectories and ten empty results still match. All five
  targeted Newton budget cases and all four selected native tests passed.
- Independent controls found two remaining false stable classifications.
  An eight-dimensional flow has a growing eigenvector with rate
  2⁻¹⁷, and a six-dimensional map has multiplier −1 − 2⁻¹². Both
  spectra are simple but highly sensitive. Checking the conditioning
  of the equilibrium equations alone did not expose these failures.
  Keep stability acceptance open for this family.

### 2026-12-29 · Stability, phase-plane directions and replay

- [Combined run at bc7efcd](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52599265102)
  passed all 33 CTests, the same 187 trajectories and ten empty results,
  2,670 Python tests with zero skips and 23 warnings, every desktop replay,
  45 parity cases and all 153 model attempts (145 loaded, eight refused).
  The release-build historical check passed for all ten pinned libraries,
  including both API 28 variants. The separate study and timing job passed.
  The [Rust workflow](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52599265216)
  passed. The [platform suite](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52599265323)
  passed Windows including installer checks, macOS, Linux, enlarged
  desktop layouts and AddressSanitizer. Memory partitions need their own
  conclusions. The dispatch-only Miri check is still outstanding here.
- The [browser run](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52599265104)
  failed waiting for a classroom download. An unchanged retry passed
  that step and timed out inside the van der Pol exports. In isolated
  Chrome, 12 trusted activations in 496 ms produced only ten actual
  files on that same page. At 300 ms spacing all 12 arrived with exact
  bytes in 3.5 s. A separate static-link control reproduced 10/12 and
  12/12. The hosted logs do not establish which exact download failed
  in the first run. Keep both unsuccessful attempts in the record.
  Exercise each original Enter or click once with spacing, focus
  verification and event diagnostics. No timeout or comparison changed.
  Chrome and Firefox locally delivered 154 continuation and 69 classroom
  downloads apiece. All 214 distinct saved continuation files matched.
  A further 52 map downloads and 76 simulator axis activations passed
  across both browsers. Twenty-seven corrected cycles and 451 mesh rows
  per browser agreed with the independent checks.
- A new bilingual exercise compares oscillatory crossings with the
  original AUTO records. A point close to zero can land on opposite
  sides of the axis in native and browser builds. Both Wilson–Cowan
  estimates agreed with zero within 5 × 10⁻¹⁵, with slope 39/44 and
  angular frequency √11/4. The four-state control recovered an
  unlabelled crossing with two other growing modes. An additional
  neutral pair prevented a decision. Separately, a full 20-element
  native branch queue now advances without reading past its end.
  The 41 traversals and all 217 numerical rows survived the correction.
- The desktop Range results panel separates the completed experiment
  from settings for the next one. It distinguishes a failed trial from
  later unvisited cells and supports reversed axes and row inspection.
  A descending six-cell control and the successful three-row prefix
  before a fourth-cell bound reproduced every exported number in
  Python. The hosted 200% views and the new capture need a fresh run.
- The [112-case exact matrix study](https://github.com/CesarPerdomoDiaz/xpplab/tree/237fbcb1580eca3036170320b0be2ab36d822f55/examples/studies/spectral-boundary)
  now withholds both erroneous stable verdicts recorded above. Changing
  state units by reversible powers of two and checking shifted inverses
  near the boundary flagged some sensitive modes even with an excellent
  root residual. Windows classified 46 cases correctly and withheld 66.
  Five growing systems had zero raw unstable count. The check samples
  selected shifts. It does not exclude other sensitive frequencies.
- In the opt-in Rust evaluator, the [independent stability audit](https://github.com/CesarPerdomoDiaz/xpplab/blob/64a3566cf110d6e308312cc833b33ce8cbd7f286/rust/qualification/equilibrium-stability.md)
  found 138 erroneous classifications and 27 further wrong counts in
  803 controls. There were 297 resolved results after the correction,
  all correct. A second 324-case dense change of basis retained 138
  correct signs and withheld the rest. Raw states, Jacobians, spectra
  and residuals matched in 422,864 bytes. All 84 valid switch trials
  retained their results. Work counts changed, so older switch reports
  need recomputation before extension. Five sets of 17 paired Windows
  measurements showed 10–33% median overhead with substantial host
  variation. All 272 default-duration runs in both evaluators agreed
  with the earlier build, including refusals. The C engine remains the
  default.
- The native direction solver had reused the transpose and overwritten
  diagonal after the eigenvalue calculation. Restoring the original
  Jacobian changed an outgoing direction from (3, 4) to (1, 0) in the
  tilted saddle. A three-state control reduced the positive mode's
  relative residual from 0.536 to about 1.2 × 10⁻¹⁶. A failed
  optional direction no longer erases a converged root. Branch
  diagnostics preserve the signed step, end request, solver time,
  retained sample time and stopping condition. A map with multipliers
  0.5 and −2 now yields the two forward alternating paths only.
  All 10,399 samples in the existing kite test reproduced exactly.
  The MCP tool verifies the root, checks, directions, outcomes and
  binary64 sample hashes. A Morris–Lecar backward branch now reaches
  the IK bound at −13.35, retaining 267 samples.
- The strict site build and all 94 numerical summaries and 13 desktop
  or session outcomes passed without changing expected values. During
  development a Windows test opened a library during relinking and
  returned WinError 193. Using an immutable copy, 191 selected tests
  and a separate 421 reference and API cases passed. The latter skipped
  24 desktop examples, which remain required on hosted runners.
  A separate 46-case native/Python/MCP selection passed, including
  real stdio. Of 29 local non-graphical CTests, the embedded math renderer
  alone rejected the new double-bar notation. Writing out the norm
  definitions and rebuilding fixed it. The affected renderer, help,
  documentation and batch checks passed on rerun. The original 197
  comparisons passed again. After rebuilding the opt-in Rust library,
  a combined 311 cases passed with 14 warnings.
- Further independent controls keep the phase-plane work open.
  A nonlinear shear about x = 100 tilted the nominal incoming direction
  by 50° even with correct eigenvalues. The original Newton point could
  also lie beyond the requested offset. In a third case binary32 hid
  the important component while tiny orthogonal noise still differed.
  A one-row branch or repeated output times need a separate warning.
  A discrete affine map whose fixed point is (2, −1) returned the zero
  contours of the next state at (−2, 3). The field arrows already used
  displacement. Resolve these cases before closing the cycle.

### 30 December 2026 · Phase-plane validation and integration

- [Combined run 52752307545](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52752307545)
  recorded source `bc79636890da122d83b34183106776c1c0b9988b` and tree
  `94314762e498220dfaafa7e074c8661b3f7399de`. Both XML files report
  zero skips and failures for 33 CTests and 2,699 Python cases. The
  separate XPPAUT comparison had 197 matches, including ten expected
  empty outputs. All 45 parity cases passed. Inspecting the actual
  desktop captures showed three measured cells, a crossed failure and
  two blank cells for the interrupted Range. The neutral row in the
  equilibrium Range carried a diamond, a zero margin and a 1.19e−7 band.
  The [browser run](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52752307576)
  passed after spacing the real downloads. The previous failure could
  be reproduced with 12 keyboard activations in 496 ms and only ten
  saved files. Spacing them 300 ms apart retained all 12 byte for byte.
  Windows, Linux, macOS, ASan and the enlarged Linux desktop passed on
  that source. The four Valgrind partitions were still running at review.
- Commits `b92761c` and `471eb2b` share the checked shooting starts
  through API 38. Re-evaluate the residual and tangent at the corrected
  point. Distinguish the working displacement from what survives in
  the binary32 output. On x′ = x + x² from 0.001 the Newton result
  near 9.99e−7 placed both starts on the positive side for an offset
  of 1e−7. The checked point is within 2e−22 of zero and the two
  starts straddle it. An offset below the correction budget is refused.
  A lost component, a single output or a repeated time cannot establish
  a complete branch. An older client can still read the original point.
- Commit `61b145d` corrects discrete contours and draws phase samples
  separately. In the affine regression, the previous intersection had
  displacement (2, −3). The corrected intersection is (2, −1). Testing
  every endpoint also covers a coupled map with the axes reversed. For
  x next = 0.25x + 0.5y² − 0.1, the largest absolute displacement along
  its interpolated zero contour fell from 0.002194 to 0.0005493 and
  0.0001376 on 31, 62 and 124 cells per axis. The first batch fixture
  wrote results beside the source model. Copying that fixture to the
  private test directory isolated the outputs. A failed second component
  now preserves the existing export, earlier frozen sets and parameter.
  Twelve selected Python and MCP tests passed. All 29 non-graphical
  Windows CTests passed, including the unchanged reference corpus.
- Merged `1aab216` and `72c848d` into `64e2285`. The 12-study workflow
  passed on Windows. The saddle study checked 58,312 samples, 150 dwell
  windows and 13 manifest entries. The exact boundary cases remain
  unresolved. The translated incoming tangent now has sine error
  2.492e−21 on this build. The separate convergence experiments are
  in the [study report](https://github.com/CesarPerdomoDiaz/xpplab/tree/1aab21622118d3fa3368778a63b5028227aa8d34/examples/studies/saddle-boundary).
  The strict site build passed. With the integrated API 38 WebAssembly
  engines, Chrome and Firefox each checked four bilingual scenarios,
  keyboard access, accessibility and downloads. The local Firefox
  bundle was in a second installation directory. After selecting that
  existing bundle both complete browser groups ran. Each browser
  reproduced 380 samples within 4.721e−8 of the branch peak, 21 native
  solves and one expected failure. The largest spectral difference was
  2.196e−11. BOUND prefixes and the unavailable inverse stayed explicit.
  Commit `bf8561a` makes these studies, map controls and additional
  historical engine checks part of the integration evidence.
- Four local historical build attempts selected MSVC and failed before
  either client ran. A separate reproduction traced this to unsupported
  C99 complex arithmetic in `xppe_design.c`. The old attempt was stopped.
  Commit `4ee7828` selects Ninja by default on Windows, respecting
  explicit generator selection. With MinGW-w64 the first unchanged
  API 28 source passed both clients, including the refusal of legacy
  map contours and the independent one-step map trajectory.
  Require the complete eleven-library report for acceptance.

### 30 December 2026 · Checks on the combined browser engines

- The [Rust browser comparison](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52756180553)
  at `4960607` failed before running the production worker. The separate
  test server omitted `saddle-engine.mjs` and `equilibrium.mjs`. The
  server now checks both files and can serve the checked-out sources
  alongside the compiled engine without duplicating the module list
  in CI. Chrome 159 passed the separate directories and Firefox 146
  passed the assembled site. The original two 201-row comparisons
  still require equality at every stored binary32 value.
- The [full WebAssembly inventory](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52756363426)
  exposed an inaccurate uniform-inflow control. The original 0.00025
  limit was exceeded on both engines with the current solver inputs.
  The [waterwheel measurements](../design/trajectory-differences.md#uniform-waterwheel-inflow)
  identify the change in CVODE semantics. The original inputs remain
  outside budget. The historical control and two stricter corrected
  integrations meet the physical limit. The comparison also rejects
  a partial trace, a bad clock, an unreported miss or a failure to
  converge. Exercise the full inventory on pull requests.
- Windows installation of the local test wheel from `4960607` checked
  the packaged library and example path without development overrides.
  All 117 selected cases passed. The pinned import investigation
  reproduced the 292 supported SBML models and 27 jLEMS trials with
  the same counts as the earlier report. The eleven-library hosted
  check passed on this head. Neither of the two failed browser jobs
  counts toward acceptance of the next revision.
- [Combined verification](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52756180568)
  at `4960607` passed 33 CTests and 2,721 Python tests without skips
  (22 warnings), all 197 XPPAUT comparisons, all 79 session replays,
  all 45 parity cases and all 12 studies. The import inventory loaded
  145 of 153 upstream examples, refused eight and had no crashes.
  [Browser acceptance](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52756180506)
  separately reproduced 28 gallery, 141 upstream and 23 worked
  notebooks, 94 summaries and 13 desktop or session outcomes.
  Installer recovery, packaged update, stock XPPAUT on three operating
  systems and the separate Miri run passed. The full-corpus checks
  and Rust worker comparison still require fresh integrated runs.

### 30 December 2026, following the video lessons into the lab

- Checked the [Strange Lab channel](https://www.youtube.com/channel/UCnzxBLkkjnatAy6deQ9wr2Q/videos)
  and four public watch pages. All four use English audio. The first
  lists automatic English captions. The other three also list English
  caption tracks. The site stores local summaries and original exercises.
  YouTube serves the recordings on demand.
- Added a [four-part course](../learn/video-course.md){ hreflang="en" } and
  [Spanish counterpart](../learn/es/curso-en-video.md){ hreflang="es" }. The language
  selector covers 26 paired routes. It keeps `#part-N` and the selected
  bilingual recording. Other pages identify missing translations.
- For the prediction lesson, compare two fixed-step Lorenz runs at
  time 20. For the pencil lesson, verify the signs and eigendirections of
  a linear saddle. These are companion examples. Neither is a numerical
  reconstruction of the pendulum or the pencil.
- In the switching exercise compare the second endpoint with
  $(-4e^{-\pi/20},0)$, approximately $(-3.41854,0)$. In the oscillator
  exercise compare the measured crossing spacings from two initial
  states. Both give 13.37 at step 0.01 despite different crossing times.
  The executable checks use tracked models so a fresh checkout can run
  them before the documentation gallery has been generated.
- Build the site in strict mode. Exercise direct links with scripts
  disabled and player insertion with external media requests blocked.
  Check the anchors after language changes on phones and desktops.
  The branch preview is separate from the deployed site.

### 30 December 2026, full site navigation and exercise replay

- The focused browser checks passed on `e3cc72f`. The
  [complete index check](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52760941318)
  then found a second route to the other language inside each course
  article. It jumped to the start of the course. Removed these duplicate
  links, constrained the lesson links to the current language and kept
  the page selector that preserves the exercise. Stacked the matrices
  so both can be read on a narrow phone.
- Downloaded each model from the course, opened it in the browser lab,
  applied its settings and ran both starts or modes in Chrome and Firefox
  in both languages. The 16 exports had 58,416 rows. All four versions of
  each run agreed sample for sample. The largest absolute state error in
  the switched system was 1.20e−7 or less using the displayed initial
  conditions. The oscillator differed by at most 1.65e−6 from an independent
  DOP853 integration. Its final crossing intervals were 13.36976864 by
  event location and 13.37 on the exercise grid.

### 30 December 2026, external model replay

- The combined scientific and browser checks at `f178d7e` passed. The
  [external comparison](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52756355277)
  on the same engine found eight unexplained differences and four
  apparent failures outside the bundled examples. Investigated each file
  separately. The [ModelDB report](modeldb.md) describes the controls.
- The focused Windows run used an independently built stock 8.0 binary.
  Eight unequal-tolerance CVODE trajectories matched in both directions
  across 859,008 rows and 11,951,085 reported values per direction.
  Three partial outcomes remain explicit. A rejected storage request
  was verified with two bounded copies and the original stock run.
- Added negative tests for a changed value in either direction, incorrect
  mode, mismatched tolerances, a truncated run, invalid output and an
  unverified capacity replacement. Added four workers and checks for
  missing, duplicate and inconsistent reports. Preserved the original
  data, error budgets, complete manifest and 600-second per-process limit.
  The final platform and scientific checks must cover the revised tools.

### 30 December 2026, Windows report collection

The [MinGW job](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/52779359917/job/163364009003)
failed the three synthetic ModelDB merge checks. Reproduced the issue
with the same UCRT64 Python 3.14.11 package. With `MSYSTEM=UCRT64`,
`Path.iterdir()` used a backslash for the last separator in a path
otherwise written with forward slashes. The constructed and enumerated
paths had matching components but different hashes. Checking the exact
directory entry names avoids comparing differently spelled parents and
detects case changes even on Windows. The isolated test produced a full
250-file report for the matching fixture and preserved failure status for
both mismatch fixtures. All 59 focused catalogue, course and ModelDB
tests passed. The Linux browser and combined suites also passed before
this correction. Recheck all platforms on the new revision.
