# XPP Lab 0.3.0 candidate qualification

## Targeted reaction-initialization candidate, 7 December 2026

The frozen API 26 candidate for maintainer review is
`f55bd0807698e9caa9a1a6c567a1c6fb4ea38b95`, tree
`fd897151792308bc3956de6da26e259a2e324499`. It descends directly from the
preserved `ca04491` archive. The backport changes four upstream source files
and adds qualification controls. The developer-facing API and other
numerical methods have the same scope as the earlier frozen candidate.
[Source comparison](https://github.com/CesarPerdomoDiaz/xpplab/compare/ca04491235882df3b8ed9de4fdb9583750264531...f55bd0807698e9caa9a1a6c567a1c6fb4ea38b95)

The Gillespie `gill(0,...)` record holds the most recent waiting increment
and per-channel counts for that event. Before the first reaction, and on
an absorbing zero-rate step, the increment and counts are zero. The
propensities remain separate. On the archived Windows wheels some initial
cells were nonfinite. The new Windows wheel returned five zeros in each
of 12 fresh processes. All nine columns in all 1,000 later stored rows
matched the archived `ca04491` wheel. The SHA-256 of those 9,000 binary64
values in row-major order is
`e2581753d03147d8c314983687c4cc6b7dd728c48ebb60a6b83cd2f15bf9949b`.
[Development correction and stock comparisons](https://github.com/CesarPerdomoDiaz/xpplab/pull/311)

### Package and source verification

All six source CI jobs passed on the exact frozen revision. The Linux
Valgrind run recorded 815 Python tests passed, 57 skipped and 15 warnings.
The project stack-frame filter found zero distinct memory errors involving
XPP Lab code. The same-source installer fault-recovery and fixture-key
updater rehearsals also passed.
[Source memory check](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47820261900/job/146632651140)

The nonpublishing package rehearsal passed all 13 jobs. The published
0.2.0 installer was the Windows upgrade baseline. An earlier rehearsal
used another 0.3.0 fixture and failed the check for a change in installed
version. Linux FUSE and four distribution checks computed 42 Morris–Lecar
AUTO points. Installed Linux and Windows wheels each passed 872 tests with
51 skips. The universal macOS wheel passed 869 tests with 54 skips on
each architecture. Local frozen source passed 936 Python tests with
17 warnings, 23 native CTests and all 52 exact desktop session replays.
[Package rehearsal](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47821532461) ·
[First upgrade fixture](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47820274395) ·
[Source CI](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47820261900)

The downloaded staging ZIP is 50,286,667 bytes with SHA-256
`80c62254221dd90a875c08fc31f7fba206247d3a0163940f1b96e1412b328b01`.
Its embedded `SOURCE_COMMIT` identifies the revision above. The manifest
SHA-256 is `def7ea2fef05cbedf7f90ae3e108494a646c312f32aa78774e789b84fd99b0c7`.
Each of the eight files was hashed after extraction.
[GitHub Actions artifact](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47821532461/artifacts/16060947580)

| Qualified file | Bytes | SHA-256 |
| --- | ---: | --- |
| `XPPLab-Linux-x86_64.AppImage` | 7,903,736 | `c5f9a3521ba985f40d6f1d9913f71c8abc2b79920fce7744c9e059a6d416684d` |
| `XPPLab-Linux-x86_64.tar.gz` | 7,558,228 | `93efe4517a66d5a49ffd13395aeafb7c5aaec9045dd4c0df4c87387a2d70223d` |
| `XPPLab-Windows-x64.exe` | 6,818,650 | `da8ce4d5890424a855dbf10420dff89d7bdea9cd127c811919270eb804dc590e` |
| `XPPLab-Windows-x64.zip` | 8,894,407 | `c3b0c26ac5b26fe444a5bc785c97b7bfd90d42c96412303e7c8ec410b9d649a0` |
| `XPPLab-macOS.dmg` | 16,182,321 | `06b12ecd2957178a68a83706a852be25a2c16098ad76f36bc4361c23c86587ae` |
| `xpplab-0.3.0-py3-none-macosx_10_13_universal2.whl` | 1,863,961 | `626b7b6dd052faa1aa6f4d5da72f56879d6fad17a00df6061410ac3fcad95e50` |
| `xpplab-0.3.0-py3-none-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl` | 1,045,788 | `ea96a1dd720136502746bcc343b9e3aaba069752cf5fc6d50bc4a8787db3b791` |
| `xpplab-0.3.0-py3-none-win_amd64.whl` | 1,024,616 | `e83f38977023ba8ef4666a08b435ae6037cae1214b213ae8b2d6993cb95bd244` |

```sh
gh run download 47821532461 --repo CesarPerdomoDiaz/xpplab --name release-assets --dir candidate-f55bd08
cd candidate-f55bd08
test "$(cat SOURCE_COMMIT)" = "f55bd0807698e9caa9a1a6c567a1c6fb4ea38b95" &&
echo "def7ea2fef05cbedf7f90ae3e108494a646c312f32aa78774e789b84fd99b0c7  SHA256SUMS" | sha256sum --strict -c - &&
sha256sum --strict -c SHA256SUMS
```

The packaged Windows desktop and installed wheel exported all 1,001
Morris–Lecar rows identically. Clearing the live session preserved the
connection. Archived-wheel tests also confirmed empty output after a
failed delay initialization and correct BVP, manifold and ensemble
failure propagation. On reduced Hodgkin–Huxley, Gear stopped at 9.25
and 1.5 for tolerances of 1e-6 and 1e-7. The wheel exposed the failures
and preserved the historical finite prefixes. At 1e-8 it reached 40.
These measurements characterize the specified model and solver settings.

### Maintainer decision

Hold publication. The archived installer and fixture-key update rehearsals
are separate from production trust approval. Publishing the tested bytes,
promoting the manual, and approving production signing, key custody and
automatic updates require maintainer decisions. The default updater is
disabled. The stable GitHub release ID, publication date and all 13 asset
IDs, sizes and digests matched the preserved 0.2.0 record on 7 December.
[Installer recovery](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47826135033) ·
[Updater staging](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47826144716) ·
[Stable release](https://github.com/CesarPerdomoDiaz/xpplab/releases/tag/v0.2.0)

## Historical qualification baseline

The original unpublished candidate is commit `48ac4a0d908f27327d9ae20e6369e2bb4f51d74a`,
tree `a0fac5a7aa5f1b9e360390e05073f35e1dda8d0b`. The rehearsal built five desktop
packages and three wheels from this checkout. The baseline includes the
four-state periodic-orbit controls and restricts the planar stability correction
to eligible smooth autonomous models. Later development on main needs its own
qualification. A production release requires explicit maintainer approval.
[Candidate source](https://github.com/CesarPerdomoDiaz/xpplab/tree/48ac4a0d908f27327d9ae20e6369e2bb4f51d74a) ·
[Frozen change list](https://github.com/CesarPerdomoDiaz/xpplab/blob/48ac4a0d908f27327d9ae20e6369e2bb4f51d74a/docs/whats-new.md#030)

## Preserved desktop candidate

The frozen API 26 source is `ca04491235882df3b8ed9de4fdb9583750264531`. Its package rehearsal passed
all 13 jobs. A fresh Windows standard-user installation, upgrade and
uninstall preserved the user's models. The FUSE-mounted AppImage and four
Linux distribution checks each produced a 42-point Morris–Lecar AUTO
diagram. The installed Linux and Windows wheels each passed 866 tests
with 51 skips. The macOS universal wheel passed 863 tests with 54 skips
on each of arm64 and Rosetta x86_64.
[Standard-user installer](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47332135050/job/145048155853) ·
[Mounted AppImage](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47332135050/job/145048155832) ·
[macOS architectures](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47332135050/job/145038191888)

All six source CI jobs passed on the same commit, including Windows,
Linux, macOS, the separately built Linux desktop, AddressSanitizer and
Valgrind. The package and source workflows used independent jobs.
[AddressSanitizer](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47332101234/job/145038065541) ·
[Valgrind](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47332101234/job/145038065750)

At qualification on 4 December 2026, both GitHub and PyPI listed 0.2.0
as the latest public release. The 13 GitHub asset IDs, sizes and digests
matched the saved publication record. GitHub had no 0.3.0 tag, and the
PyPI project had no 0.3.0 entry.
[GitHub release](https://github.com/CesarPerdomoDiaz/xpplab/releases/tag/v0.2.0) ·
[PyPI release history](https://pypi.org/project/xpplab/#history)

The Windows source checkout passed 930 Python tests with 17 warnings, 21
native CTests and 52 exact desktop-to-Python replays. The corpus retained
187 exact trajectories and ten expected empty outputs. A client using
the downloaded Windows wheel ran the packaged portable desktop, cleared
the command window, read back its parameter on the same connection and
quit normally. All 1,001 Morris–Lecar rows matched the wheel directly.
The archived-wheel controls also confirmed the two Gear error endpoints,
empty output after failed history initialization, correct ensemble
recovery and boundary-value and manifold error propagation.

The first five reaction auxiliaries of the stochastic `canonical/gb_wnet`
example have no reliable time-zero value. Twelve fresh Windows processes
per wheel found a nonfinite initial auxiliary in four original-wheel
runs, five audited-wheel runs and seven final-wheel runs. Their initial
time and three initial state values agreed. All columns of all 1,000
subsequent rows matched across the 36 runs.
The frozen desktop correction has the identical numerical engine source
tree `d9b9af09c1bc1c274f60d012a03e9321b6e4f10a`. Exclude those five
initial auxiliary values from scientific interpretation pending a
separately qualified initialization fix. The historical corpus remains
available for comparison.
[Frozen canonical model](https://github.com/CesarPerdomoDiaz/xpplab/blob/ca04491235882df3b8ed9de4fdb9583750264531/engine/xppaut/canonical/gb_wnet.ode) ·
[Upstream findings](upstream-qualification.md)

The verified staging ZIP contains 50,284,205 bytes. Its GitHub
SHA-256 is `c70fd6653f96bbd789dafbf7913a9ae263b62ecf23a00f23017c41599521bfba`. The bundled
`SHA256SUMS` hashes to `888b50cbb8227d89398beadb49465503e262ad48070bf91fe86d8914042f7bf8`.
[Staging archive](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47332135050/artifacts/15841576781) ·
[Package checks](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47332135050) ·
[Exact source CI](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47332101234)

| Final artifact | Bytes | SHA-256 |
|---|---:|---|
| `XPPLab-Linux-x86_64.AppImage` | 7,903,736 | `d7a8ae4024aec5248d61e66d7616c434f7d4ab6eeea3981e5e21ec20ad1b2179` |
| `XPPLab-Linux-x86_64.tar.gz` | 7,557,980 | `99c17fd947fbd9eaeb39211b8bc99a02a01ba9a6c719887b14f2fc3bcf60695e` |
| `XPPLab-Windows-x64.exe` | 6,818,192 | `d6c6d7b47c55afc8194eafef5cfe3fd50c2e78012ada56048b8e01581c2ea167` |
| `XPPLab-Windows-x64.zip` | 8,894,257 | `6a8e892c34284165c9c02bbe910bb6ba3083ff20262fdcb791fcfe0472ac634f` |
| `XPPLab-macOS.dmg` | 16,181,341 | `8fe1be6cf384cab9e2f67e2fb8adc83069a14a4b5997ef73df64ce8abc0787cf` |
| `xpplab-0.3.0-py3-none-macosx_10_13_universal2.whl` | 1,863,149 | `4d5b25c035edb69111570fce3c374eebd58a74fad707ef23a1c6560ded5bfc36` |
| `xpplab-0.3.0-py3-none-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl` | 1,045,683 | `8ed3b72149123f48b702cabf14ac79a829b168df3a671fb3ff4a53c2fe318418` |
| `xpplab-0.3.0-py3-none-win_amd64.whl` | 1,024,503 | `0f647da8b8e78161a19bc39f290fc81e6b1292d3fe6dd34eff9bb7b075e9f7ec` |

To verify a fresh copy from a GNU/Linux checkout, download the named
rehearsal artifact into an empty directory and compare its embedded
source and package manifest.

```sh
gh run download 47332135050 --repo CesarPerdomoDiaz/xpplab --name release-assets --dir candidate-ca04491
cd candidate-ca04491
test "$(cat SOURCE_COMMIT)" = "ca04491235882df3b8ed9de4fdb9583750264531" &&
echo "888b50cbb8227d89398beadb49465503e262ad48070bf91fe86d8914042f7bf8  SHA256SUMS" | sha256sum --strict -c - &&
sha256sum --strict -c SHA256SUMS
```

## Solver completion follow-up

The original Windows wheel with SHA-256 `f166fffabb1b61466970de5907058a8f3eaed8fa519b8cdda09b23aa931261de`
returned normally for reduced Hodgkin–Huxley Gear simulations that stopped
before the requested time of 40. Adding `@ toler=1e-6` to `hhred.ode`
returned 38 stored points through 9.25. At `toler=1e-7` it returned seven
points through 1.5. Both printed “Run complete” after the solver failure.
At 1e-8 this Windows wheel reached 40. These measurements identify a
specific production blocker in the preserved archive.

The original wheel also returned normally after an invalid delay-history
expression, exposing the eleven backward-time rows from a preceding saddle
manifold. With a minimum Gear step larger than the requested step it
returned four one-sample manifold branches. A bounded boundary-value
problem returned three samples through 0.2 for a requested duration of
2. Raising the bound gave a complete trajectory through 2. A bounded
ensemble likewise returned normally; the following ordinary run on this
original wheel correctly reached 0.4. These controls distinguish the
status of each operation from the contents of the subsequent result.

The targeted replacement branch starts directly from the original frozen
commit. It includes numerical failure propagation, finite-prefix information,
transactional desktop continuation rollback, a finite event-based MAT
serialization fixture, and installed-wheel regressions for reduced HH.
The release branch retains API 26. The original source and packages remain
available for comparison. The first replacement rehearsal was stopped after
the serialization test's two starting voltages were shown to overflow before
its ragged-array assertions. [Stopped rehearsal](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47318706321)

The first assembled replacement was `08ba6205dbe1ed9a3752d9ef699198218ffcb337`.
The original 187 trajectory comparisons and ten no-output cases passed on
Windows without changes to the references. The targeted rollback regression
compares the trajectory exported before and after a deliberately failed
continuation. All 920 Python tests, 20 additional native tests and 52
desktop session replays passed locally. The replay check explicitly expects
two intermediate previews to reach the model bound before the requested
simulation. Their numerical exports still reproduced bit for bit. That
test-only change superseded a second staging run on the identical product
code. [Replacement source](https://github.com/CesarPerdomoDiaz/xpplab/tree/08ba6205dbe1ed9a3752d9ef699198218ffcb337) ·
[Intermediate source CI, Valgrind superseded](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47321280082) ·
[Superseded staging run](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47320291327) ·
[Intermediate package rehearsal](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47321341713)

All 13 intermediate package jobs passed. Its verified Windows wheel,
`c665fcbf79c94ed32a58dcea6e06b970c1edbb003842d87059ee0f44cb9b53ed`,
changed the two incomplete Gear runs to numerical errors while retaining
every output coordinate bit for bit. It also exposed three remaining
problems. After a failed delay-history initialization, the C row getter
still exposed the preceding eleven-row manifold. A failed ensemble
left its truncated mean selected for the next ordinary run, producing
0.2 where the analytic endpoint was 0.4. Manifold and boundary-value
calls could still return success on a solver failure or an unmet endpoint.
This intermediate archive is useful for reproducing the status transitions.

The audited replacement is `d94a024bea05a964507ffc43d18298f7401bfc67`.
It invalidates the previous table before failed initialization, clears
ensemble selection, checks the output time grids used for averaging, and
propagates the integration outcome through manifold construction and the
final boundary-value shot. A collection with both valid and failed
manifold branches retains its valid branches and reports the failures.
An event can terminate an initial-value problem successfully while leaving
a requested boundary-value endpoint unmet. The exact audited source passed
930 Windows Python tests, 21 native CTests and 52 exact desktop-to-Python
replays. The native suite includes 187 matching original trajectories and
ten matching no-output cases. The Python run reported 17 warnings,
including the newly explicit bounded trajectories.
[Audited source](https://github.com/CesarPerdomoDiaz/xpplab/tree/d94a024bea05a964507ffc43d18298f7401bfc67) ·
[Audited source CI](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47325328174) ·
[Audited package rehearsal](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47325363699)

All 13 audited packaging jobs passed, including upgrade from the genuine
0.2.0 installer under a standard Windows account, the FUSE-mounted
AppImage and four Linux distributions. The mounted image produced a
42-point Morris–Lecar AUTO diagram. The installed Linux and Windows
wheels each passed 866 tests with 51 skips. The macOS universal wheel
passed 863 tests with 54 skips on native arm64 and again under Rosetta
x86_64.
[Standard-user installation](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47325363699/job/145025763317) ·
[Mounted AppImage](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47325363699/job/145025763504) ·
[Two-architecture wheel](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47325363699/job/145015026097)

### Audited package identities

The downloaded staging ZIP contains 50,282,736 bytes and matches GitHub's
SHA-256 `9191ec26d14d5b121446542327fa384018513b4622d983aeda21a2a77b253399`.
Its `SOURCE_COMMIT` identifies `d94a024bea05a964507ffc43d18298f7401bfc67`.
The manifest itself hashes to
`de00125ad266ac6cae631bae1ffdc6d1bc563e809a6d29286015347eb60b1222`.
[Preserved rehearsal bundle](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47325363699/artifacts/15837938329)

| Audited artifact | Bytes | SHA-256 |
|---|---:|---|
| `XPPLab-Linux-x86_64.AppImage` | 7,903,736 | `4fc2223786c0ca880e526eb90d3e0aeec3e391c3dbd26cd49fbb6713e5ad8086` |
| `XPPLab-Linux-x86_64.tar.gz` | 7,558,143 | `41ce7d100a7c70b2e7f5cd126a15e411ac20a71dd53f5b89088f78a59bb52893` |
| `XPPLab-Windows-x64.exe` | 6,817,744 | `c4a91391591831680ae215a5651900a03c711e43e845d79d8f0e675092fa76eb` |
| `XPPLab-Windows-x64.zip` | 8,894,202 | `20e04ae2a0c9ca3952d6c2d35f9ebadbdd791a8dac185293a1330101ffe49d96` |
| `XPPLab-macOS.dmg` | 16,180,875 | `6b7ac3547f2c73cb7a8ff3abfdad99d7f9ed5bcd272117127f4e200c114b4843` |
| `xpplab-0.3.0-py3-none-macosx_10_13_universal2.whl` | 1,863,149 | `80c50763b36a2a3e8fec906c00639554750c4a8598d9d5e124407890c8ef5309` |
| `xpplab-0.3.0-py3-none-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl` | 1,045,683 | `832fb117db36991e9a38a13eed912d76861e0e236b952117e58e81870e74d14d` |
| `xpplab-0.3.0-py3-none-win_amd64.whl` | 1,024,503 | `db494e6d1c7c3d19db2287d50249da561476ddd9b6015fa99bc767f598d2eb6e` |

In an isolated check of the actual Windows wheel, Gear's two rejected
runs reported errors at the same retained endpoints as the original.
Their six-column numerical tables and the complete 161-row control
matched the original wheel byte for byte. Failed delay-history
initialization exposed zero rows. The new ordinary run after a bounded
ensemble reached its analytic endpoint of 0.4, and the impossible
manifold and under-length boundary-value problem both reported errors.
The admissible boundary-value control reached its requested time of 2.

To reproduce the Gear comparison, use a fresh environment for each
downloaded Windows wheel, check its digest above, and run this unchanged
script in each environment. The original source includes the same
bundled model. The [high-level analysis controls](https://github.com/CesarPerdomoDiaz/xpplab/blob/d94a024bea05a964507ffc43d18298f7401bfc67/python/tests/test_integration_outcomes.py)
give the separate recovery and boundary-value examples.

```python
from pathlib import Path
import xpplab as xs

source = Path(xs.example("hhred.ode")).read_text(encoding="ascii")
for tolerance in (1e-6, 1e-7, 1e-8):
    text = source.replace("\ndone", f"\n@ toler={tolerance}\ndone")
    with xs.Model.from_text(text) as model:
        try:
            result = model.run()
            status = "returned"
        except xs.EngineError as error:
            status, result = error.kind, model.last_run()
        print(tolerance, status, len(result), result.t[-1])
```

## Desktop requests and their release boundary

The reference notebook review found that a Python client could lose the
running desktop when clearing its command window. The audited candidate
contained the same command-reply implementation. The final API 26 source
is `ca04491235882df3b8ed9de4fdb9583750264531`. Its single commit on
top of the audited numerical branch repairs the reply and adds a
clear-and-continue test. Both earlier package sets remain available.
[Desktop correction](https://github.com/CesarPerdomoDiaz/xpplab/pull/298) ·
[Final source CI](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47332101234) ·
[Final package qualification](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47332135050)

Bard Ermentrout requested live nullclines and direction fields while
dragging a parameter, editable minimum and maximum slider bounds, and
working macOS shortcuts. The drag and bounds changes merged on development
main in #254. The focused cache check measured 441 field evaluations on a
parameter change and zero on an idle frame. Releasing the drag restores
the full grid. Slider bounds survive saving and reopening a session.
The ordered SDL keyboard handling merged in #257 and covers Command+R
on macOS, Control+R elsewhere, F5 and the classic I G sequence. Physical
Mac keyboard input and Retina rendering remain human acceptance items.
[Original requests](https://github.com/CesarPerdomoDiaz/xpplab/issues/168#issuecomment-7263564263) ·
[Drag and bounds evidence](https://github.com/CesarPerdomoDiaz/xpplab/pull/254) ·
[Keyboard evidence](https://github.com/CesarPerdomoDiaz/xpplab/pull/257)

Both implementation commits postdate the 0.3.0 boundary. The published
0.2.0 and original 0.3.0 Windows archives each rejected
`set slider iapp -0.5 0.5` when exercised on their packaged Morris–Lecar
model. The solver-only backport retains that earlier desktop scope.

## Original package acceptance

All thirteen jobs in the corrected rehearsal passed. The Windows job
installed NSIS, built the installer and ran the required install, upgrade
and uninstall checks. A second job ran the final downloaded installer in
a fresh, non-administrator account. It exercised locked files, the
preservation of user models, the custom install directory and shortcuts,
the Morris–Lecar AUTO workflow and complete package-file removal.
[Packaging run](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322) ·
[Windows package](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/job/144417681327) ·
[Standard-user installation](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/job/144432535125)

The earlier run on the identical source supplied the prior **0.3.0**
rehearsal as the previous installer. Its version-transition assertion
failed and the final asset jobs were skipped. The corrected Windows
build used the archived **0.2.0** installer from
`a5385f726a943696996078d694c0a968f787289f`. Its 6,730,732 bytes hash to
`6e34a5368f964cbd0907cf1885759210e194e3da5a898eddfc0089445dee7b8a`,
matching both the archived manifest and the unchanged published installer
used by the standard-user job. [First run](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150302349) ·
[Prior 0.3.0 staging bundle](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46965236238) ·
[Genuine 0.2.0 fixture](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46268602742)

The Linux package ran on Debian 12, Ubuntu 24.04, Fedora 41 and Arch.
A separate Ubuntu runner verified the final manifest and mounted the
AppImage with kernel FUSE. The mounted application loaded a model from a
Unicode directory, rendered a figure and computed 42 Morris–Lecar
equilibria along the branch. The macOS DMG supplied both arm64 and
x86_64 slices. The app launched natively and under Rosetta, and both
architectures exercised the packaged Python fetch.
[Linux FUSE acceptance](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/job/144432535296) ·
[macOS app acceptance](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/job/144417681744)

| Installed Python 3.12 wheel | Passed | Skipped |
| --- | ---: | ---: |
| [Linux x86-64](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/job/144417681177) | 850 | 51 |
| [Windows x86-64](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/job/144417681549) | 850 | 51 |
| [macOS universal2, native arm64](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/job/144417681329) | 847 | 54 |
| [Same macOS wheel, x86-64 under Rosetta](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/job/144417681329) | 847 | 54 |

The wheel jobs install the repaired wheel into a separate environment.
The macOS job omits the optional MCP client dependency. A further isolated
Windows installation of the downloaded candidate wheel matched the 25
packaged Python and DLL files byte for byte and reproduced the analytic
logistic solution at 401 sample times with maximum absolute error
2.66 × 10⁻⁸ (`x′ = x(1 − x)`, `x(0) = 0.1`, RK4, step 0.005, final time 2).

## Source and scientific acceptance

- Native CI built on Windows, Linux and macOS. A local Windows run recorded
  914 Python passes, 21 CTests, 52 exact desktop-to-Python replays and 187
  matching XPPAUT reference outputs plus ten expected no-output examples.
  The signed Windows periodic diagram is an intentional exception with
  preserved historical and corrected references.
  [Native CI](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150039741) ·
  [Periodic stability report and reference data](https://github.com/CesarPerdomoDiaz/xpplab/blob/48ac4a0d908f27327d9ae20e6369e2bb4f51d74a/docs/development/planar-floquet.md)
- The browser laboratory passed Chromium and Firefox acceptance. The
  scientific probe located the four-state period doubling at 0.16 and
  torus threshold at 0.20 across native, Node, Chromium and Firefox.
  The full WebAssembly corpus still has 17 numerical differences.
  [Browser acceptance](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150265190) ·
  [Scientific qualification](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150328665)
- The SBML Level 3 Version 2 reference corpus recorded 246 matches,
  1,446 explicit refusals and 131 cases with no corresponding variant.
  The documentation workflow built the versioned manuals.
  [SBML reference suite](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150343504) ·
  [Documentation build](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150336555)
- The separate Windows recovery workflow exercised interruption and retry
  with fault-injected installers. Authenticated discovery and a packaged
  upgrade built from the same source passed with fixture keys. Production
  automatic updating is disabled pending production trust and key custody approval.
  [Installer recovery](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150311680) ·
  [Authenticated updater](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150320585)
- Both AddressSanitizer jobs passed with address checking enabled and leak
  detection disabled. Push CI checked out the exact candidate commit. The
  PR check used GitHub merge commit `a5681cb304becd4ee9fbf845a7546a54af3f12b5`,
  which has the identical candidate tree. Each Valgrind job recorded 794
  Python passes, 57 skips and zero distinct memory errors involving XPP Lab
  code under the project's stack-frame filter.
  [Exact candidate Valgrind](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150039741/job/144408651066) ·
  [Identical-tree Valgrind](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47150264340/job/144409458033)

## Original rehearsal payload

The extracted `SOURCE_COMMIT` equals the candidate SHA above. All eight
downloaded files matched a fresh SHA-256 calculation, and the wheel archive
CRCs and distribution names and versions passed inspection.
`release-assets` is Actions artifact **15752145671**. GitHub reports the
compressed artifact digest as
`673e3ae121986550d51bf6cc1606adbda14b13c1a714f2f8b28271bccc7517ef`.
[Retained candidate bundle](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/47152551322/artifacts/15752145671)

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `XPPLab-Linux-x86_64.AppImage` | 7,899,640 | `7737d161536c501e31f0bfebccd4cc74324131edb035a433d2b53974909d1123` |
| `XPPLab-Linux-x86_64.tar.gz` | 7,557,225 | `bb5a6468ffbb14bcce3c3e65881a1022b4f52e40b99a018a0d545b5dda1458c0` |
| `XPPLab-Windows-x64.exe` | 6,816,532 | `6648a0e58bb3f062b3325ca03e42638add42f031e649ac3d9200579ea5dda405` |
| `XPPLab-Windows-x64.zip` | 8,892,511 | `b476a89c3001b5d6470254c40d5163b7837151e570fae24f67b40385eaec6168` |
| `XPPLab-macOS.dmg` | 16,172,837 | `49962087fe620820b57393278cb112a11dcb563ed0b4129ebd74baae60085634` |
| `xpplab-0.3.0-py3-none-macosx_10_13_universal2.whl` | 1,859,262 | `758c03ff1f1256ba5748c51e0d868cd36f8539d2be6e39377d0a3a531ec66b0b` |
| `xpplab-0.3.0-py3-none-manylinux_2_24_x86_64.manylinux_2_28_x86_64.whl` | 1,044,107 | `bc135ba53c9301af80899460c63dd693c94ed4fca133f4bd6dc938afc0f6ca69` |
| `xpplab-0.3.0-py3-none-win_amd64.whl` | 1,021,881 | `f166fffabb1b61466970de5907058a8f3eaed8fa519b8cdda09b23aa931261de` |

To verify an extracted copy on GNU/Linux, run the following in its directory.

```sh
test "$(cat SOURCE_COMMIT)" = "48ac4a0d908f27327d9ae20e6369e2bb4f51d74a" &&
sha256sum --strict -c SHA256SUMS
```

All eight public 0.2.0 binary assets also matched the separately downloaded
archive by size and checksum. The public stable release remains 0.2.0.
[Published 0.2.0 assets](https://github.com/CesarPerdomoDiaz/xpplab/releases/tag/v0.2.0)

For the published 0.2.0 Windows wheel, identify the software by the
distribution metadata and SHA-256
`2d865751d0223bf5235c108e0198a79402c23a3aa5330c29f70bd779b9585e45`.
That wheel's Python module constant still says 0.1.3, while its distribution
metadata says 0.2.0 and the native interface reports API 17. The source of
the 0.3.0 rehearsal reports 0.3.0.

Publishing these candidate bytes,
creating its version tag and promoting the versioned manual are separate
maintainer actions. [Release procedure](releases.md)
