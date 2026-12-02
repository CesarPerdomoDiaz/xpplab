# Development handover

## December integration review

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
